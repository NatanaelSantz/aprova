"""Contas do Aprova (aluno e administrador), ranking e fórum dos grupos, num projeto Supabase (grátis).

- O endereço e a chave pública do projeto ficam em `ranking.json`, na pasta do app
  (vão junto no .zip para os testadores). A chave "anon" é pública por natureza:
  quem protege os dados são as regras de acesso do arquivo supabase/ranking.sql.
- A senha nunca fica no computador: guardamos só o token de sessão.
- No ranking aparecem apenas o apelido e os números de estudo da semana.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import requests

from . import analise, config, instrutor

ARQUIVO = Path(os.environ.get("APROVA_RANKING_ARQUIVO") or config.RAIZ / "ranking.json")
# servidor que vai junto com o app (endereço e chave pública); ranking.json, se existir, vale mais
PADRAO = Path(__file__).resolve().parent / "servidor.json"
METRICAS = {
    "horas": ("segundos", "Horas"),
    "questoes": ("questoes", "Questões"),
    "acerto": ("taxa", "Acerto"),
    "sequencia": ("sequencia", "Sequência"),
}
MIN_QUESTOES_ACERTO = 30  # para entrar no ranking de acerto da semana
# 1.30: além da semana, o mês e desde o começo (somando as semanas)
PERIODOS = {"semana": "Esta semana", "passada": "Semana passada", "mes": "Este mês", "sempre": "Desde o começo"}
MIN_ACERTO = {"semana": MIN_QUESTOES_ACERTO, "passada": MIN_QUESTOES_ACERTO, "mes": 100, "sempre": 200}


# plano grátis do Supabase: banco de 500 MB e 1 GB de arquivos
LIMITE_BANCO = 500 * 1024 * 1024
LIMITE_ARQUIVOS = 1024 * 1024 * 1024


class ErroRanking(Exception):
    pass


# arquivos que dá para mandar nos grupos: extensão -> (tipo MIME, como aparece)
TIPOS_ARQUIVO = {
    "png": ("image/png", "imagem"), "jpg": ("image/jpeg", "imagem"), "jpeg": ("image/jpeg", "imagem"),
    "webp": ("image/webp", "imagem"), "gif": ("image/gif", "gif"),
    "pdf": ("application/pdf", "arquivo"), "txt": ("text/plain", "arquivo"), "csv": ("text/csv", "arquivo"),
    "rtf": ("application/rtf", "arquivo"), "zip": ("application/zip", "arquivo"),
    "doc": ("application/msword", "arquivo"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "arquivo"),
    "xls": ("application/vnd.ms-excel", "arquivo"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "arquivo"),
    "ppt": ("application/vnd.ms-powerpoint", "arquivo"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "arquivo"),
    "odt": ("application/vnd.oasis.opendocument.text", "arquivo"),
    "ods": ("application/vnd.oasis.opendocument.spreadsheet", "arquivo"),
    "odp": ("application/vnd.oasis.opendocument.presentation", "arquivo"),
    "mp3": ("audio/mpeg", "arquivo"), "m4a": ("audio/mp4", "arquivo"), "ogg": ("audio/ogg", "arquivo"),
    "wav": ("audio/wav", "arquivo"), "mp4": ("video/mp4", "arquivo"),
}
LIMITE_ARQUIVO = 20 * 1024 * 1024  # o mesmo do servidor (supabase/ranking.sql)
MAX_ANEXOS = 10
GIPHY = re.compile(r"^https://media[0-9]?\.giphy\.com/")
CODIGO_GRUPO = re.compile(r"[A-Z0-9][A-Z0-9-]{3,23}")
UUID = re.compile(r"[0-9a-fA-F-]{36}")
# código novo: 6 letras/números sem os que confundem (0/O, 1/I/L): 30^6 ≈ 729 milhões de combinações
LETRAS_CODIGO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _cod(codigo: str) -> str:
    """Código de grupo conferido antes de ir para o endereço da API (nada de filtros enfiados no código)."""
    c = (codigo or "").strip().upper()
    if not CODIGO_GRUPO.fullmatch(c):
        raise ErroRanking("Código de grupo inválido. Confira com quem te passou.")
    return c


def _uid(valor: str) -> str:
    v = str(valor or "")
    if not UUID.fullmatch(v):
        raise ErroRanking("Pessoa inválida.")
    return v


def nome_local_seguro(anexo: dict) -> tuple[str, bool]:
    """Nome para gravar um anexo no computador e se dá para abrir com segurança.

    O nome vem de quem mandou a mensagem, então só vale extensão da lista do app (PDF, Office, imagens...).
    "Resumo.pdf.bat" vira "Resumo.pdf" com a extensão (segura) do arquivo no servidor; se nenhuma for
    segura, fica ".bin" e o app não abre, só salva."""
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(anexo.get("nome") or "arquivo")).strip(" .")[:120] or "arquivo"
    base, _, ext = nome.rpartition(".")
    ext = ext.lower() if base else ""
    if ext in TIPOS_ARQUIVO:
        return nome, True
    ext_srv = Path(str(anexo.get("caminho") or "")).suffix.lower().lstrip(".")
    raiz = (base if base else nome).strip(" .") or "arquivo"
    if ext_srv in TIPOS_ARQUIVO:
        return f"{raiz}.{ext_srv}", True
    return f"{raiz}.bin", False


def tamanho_texto(n: int) -> str:
    if n < 1024 * 1024:
        return f"{max(1, round(n / 1024))} KB"
    return f"{n / (1024 * 1024):.1f} MB".replace(".", ",")


def _nome_seguro(nome: str) -> str:
    import unicodedata

    base = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-.") or "arquivo"
    stem, _, ext = base.rpartition(".")
    if not stem:
        stem, ext = ext, ""
    return (stem[:50] + ("." + ext.lower()[:5] if ext else "")).strip("-") or "arquivo"


def _imagem_leve(dados: bytes, ext: str) -> tuple[bytes, str, int, int]:
    """Foto grande demais (de celular, 4000 px) vira uma versão de até 1600 px. Devolve (dados, ext, largura, altura)."""
    import io

    from PIL import Image

    with Image.open(io.BytesIO(dados)) as im:
        largura, altura = im.size
        if ext == "gif" or (max(largura, altura) <= 1920 and len(dados) <= 1_500_000):
            return dados, ext, largura, altura
        im.thumbnail((1600, 1600))
        saida = io.BytesIO()
        if im.mode in ("RGBA", "LA", "P") and ext == "png":
            im.save(saida, "PNG", optimize=True)
            novo_ext = "png"
        else:
            im.convert("RGB").save(saida, "JPEG", quality=85, optimize=True)
            novo_ext = "jpg"
        return saida.getvalue(), novo_ext, im.size[0], im.size[1]


def _ler_config(caminho: Path) -> dict:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    url = str(dados.get("url") or "").strip().rstrip("/")
    chave = str(dados.get("chave") or "").strip()
    if not (url.startswith("http") and chave):
        return {}
    cfg = {"url": url, "chave": chave}
    if str(dados.get("convite") or "").startswith("http"):
        cfg["convite"] = str(dados["convite"]).strip()
    return cfg


def carregar_config(caminho: Path | None = None) -> dict:
    if caminho is not None:
        return _ler_config(caminho)
    cfg = _ler_config(ARQUIVO)
    if cfg or os.environ.get("APROVA_RANKING_ARQUIVO"):
        return cfg
    return _ler_config(PADRAO)


def salvar_config(url: str, chave: str, caminho: Path | None = None) -> None:
    url = url.strip().rstrip("/")
    if not re.match(r"^https?://", url):
        raise ErroRanking("O endereço do projeto deve começar com https://")
    chave = chave.strip()
    if len(chave) < 20:
        raise ErroRanking("A chave parece incompleta. Copie a chave 'anon public' inteira.")
    if chave.startswith("sb_secret_") or _papel_jwt(chave) == "service_role":
        raise ErroRanking("Essa é a chave secreta (service_role). Use a chave pública: 'anon public' ou 'publishable'.")
    (caminho or ARQUIVO).write_text(json.dumps({"url": url, "chave": chave.strip()}, indent=2), encoding="utf-8")


def _papel_jwt(chave: str) -> str:
    """Lê o campo 'role' de uma chave no formato JWT (sem validar a assinatura)."""
    import base64

    partes = chave.split(".")
    if len(partes) != 3:
        return ""
    try:
        meio = partes[1] + "=" * (-len(partes[1]) % 4)
        return str(json.loads(base64.urlsafe_b64decode(meio)).get("role", ""))
    except (ValueError, json.JSONDecodeError):
        return ""


def inicio_semana(d: date | None = None) -> date:
    d = d or date.today()
    return d - timedelta(days=d.weekday())


def inicio_periodo(periodo: str, hoje: date | None = None) -> date | None:
    """Primeira semana que conta no período. "mes": as semanas que passam por este mês
    (a do dia 1 também, para o mês nunca começar vazio); "sempre": None (todas)."""
    hoje = hoje or date.today()
    if periodo == "mes":
        return inicio_semana(hoje.replace(day=1))
    if periodo == "passada":
        return inicio_semana(hoje) - timedelta(days=7)
    if periodo == "semana":
        return inicio_semana(hoje)
    return None


def estatisticas_locais(banco, semana: date) -> dict:
    """Números de uma semana (segunda a domingo) para enviar ao ranking."""
    fim = semana + timedelta(days=7)
    tempo = banco.tempo_por_dia(semana)
    segundos = sum(s for d, s in tempo.items() if d < fim.isoformat())
    resp = [r for r in banco.respostas_corrigidas(semana) if r["dia"] < fim.isoformat()]
    questoes_dia = banco.dias_com_questoes(semana)
    dias = 0
    for i in range(7):
        k = (semana + timedelta(days=i)).isoformat()
        if tempo.get(k, 0) >= analise.MIN_SEGUNDOS_DIA or questoes_dia.get(k, 0) > 0:
            dias += 1
    seq = analise.resumo_tempo(banco)["sequencia"] if semana == inicio_semana() else 0
    return {
        "semana": semana.isoformat(),
        "segundos": min(int(segundos), 360000),
        "questoes": min(len(resp), 10000),
        "acertos": min(sum(1 for r in resp if r["correta"]), len(resp), 10000),
        "dias": dias,
        "sequencia": min(seq, 3650),
    }


def _mensagem(resp: requests.Response) -> str:
    try:
        d = resp.json()
    except ValueError:
        return f"erro {resp.status_code}"
    texto = d.get("msg") or d.get("error_description") or d.get("message") or d.get("error") or ""
    codigo = str(d.get("code") or d.get("error_code") or "")
    t = texto.lower()
    if "invalid login" in t or codigo == "invalid_credentials":
        return "E-mail ou senha incorretos."
    if "already registered" in t or "already been registered" in t or codigo == "user_already_exists":
        return "Já existe uma conta com esse e-mail. Use Entrar."
    if "password" in t and ("6" in t or "short" in t or "weak" in t):
        return "Use uma senha com pelo menos 6 caracteres."
    if "email not confirmed" in t or codigo == "email_not_confirmed":
        return "Confirme seu e-mail (veja a caixa de entrada) e depois entre."
    if "invalid" in t and "email" in t:
        return "Esse e-mail não parece válido."
    if codigo == "23505" or "duplicate key" in t:
        if "apelido" in t or "perfis" in t:
            return "Esse apelido já está em uso. Escolha outro."
        return "Esse registro já existe."
    if "rate limit" in t or resp.status_code == 429:
        return "Muitas tentativas seguidas. Espere um minuto e tente de novo."
    if "jwt" in t and "expired" in t:
        return "Sua sessão expirou. Entre de novo."
    if "avatar" in t and ("schema cache" in t or "does not exist" in t or codigo in ("PGRST204", "42703")):
        return "O servidor ainda não guarda o avatar (personagem e foto). O administrador precisa rodar o SQL novo (supabase/ranking.sql) no Supabase."
    if "bucket not found" in t:
        return "O servidor ainda não recebe arquivos. O administrador precisa rodar o SQL novo (supabase/ranking.sql)."
    if "schema cache" in t or codigo in ("PGRST205", "PGRST202", "42P01"):
        return ("O servidor está numa versão antiga. O administrador precisa rodar o SQL novo no Supabase "
                "(github.com/NatanaelSantz/aprova/blob/main/supabase/ranking.sql).")
    if resp.status_code == 413 or "maximum allowed size" in t or "too large" in t:
        return f"O arquivo passa do limite de {LIMITE_ARQUIVO // (1024 * 1024)} MB."
    if "mime type" in t:
        return "Esse tipo de arquivo não é aceito."
    return texto or f"erro {resp.status_code}"


class Ranking:
    """Cliente do ranking. Guarda a sessão nos ajustes do app."""

    def __init__(self, ajustes, cfg: dict | None = None):
        self.aj = ajustes
        self.cfg = cfg if cfg is not None else carregar_config()
        self._token = ""
        self._expira = 0.0
        self._lock = threading.Lock()
        self.servidor_sem_anexos = False  # servidor ainda sem o SQL da 1.10 (fotos, arquivos, figurinhas)
        self.servidor_sem_avatar = False  # servidor ainda sem o SQL da 1.14 (personagem e foto de perfil)
        self.servidor_sem_periodo = False  # servidor ainda sem o SQL da 1.30 (ranking do mês e de sempre)
        self._giphy: str | None = None
        self._instrutores: tuple[float, dict[str, dict]] = (0.0, {})  # quem pode recomendar concursos (e quando foi lido)
        self._admins: set[str] = set()
        self._admins_lidos: tuple[float, bool] = (0.0, False)
        self._gifs_buscados: dict[tuple, tuple[float, list]] = {}

    # ---- estado

    @property
    def configurado(self) -> bool:
        return bool(self.cfg.get("url") and self.cfg.get("chave"))

    @property
    def logado(self) -> bool:
        return bool(self.aj.get("ranking_refresh", "")) and bool(self.aj.get("ranking_usuario", ""))

    @property
    def apelido(self) -> str:
        return self.aj.get("ranking_apelido", "") or ""

    @property
    def usuario_id(self) -> str:
        return self.aj.get("ranking_usuario", "") or ""

    @property
    def papel(self) -> str:
        return self.aj.get("ranking_papel", "") or "aluno"

    @property
    def eh_admin(self) -> bool:
        return self.logado and self.papel == "admin"

    @property
    def eh_instrutor(self) -> bool:
        """Pode recomendar concursos para as turmas? (o admin libera; o admin também pode)"""
        return self.logado and (self.eh_admin or bool(self.aj.get("ranking_instrutor", "")))

    @property
    def nome_do_papel(self) -> str:
        titulo = self.aj.get("ranking_instrutor", "")
        return "Administrador" if self.eh_admin else titulo if self.eh_instrutor and titulo in instrutor.TITULOS else "Aluno"

    @property
    def email(self) -> str:
        return self.aj.get("ranking_email", "") or ""

    @property
    def eh_anonimo(self) -> bool:
        """Conta rápida (entrou só com apelido): vale só neste computador até ganhar e-mail e senha."""
        return self.logado and bool(self.aj.get("ranking_anonimo", False))

    def recarregar_config(self) -> None:
        self.cfg = carregar_config()

    # ---- http

    def _url(self, caminho: str) -> str:
        return self.cfg["url"] + caminho

    def _cab(self, autenticado: bool = True, extra: dict | None = None) -> dict:
        cab = {"apikey": self.cfg["chave"], "Content-Type": "application/json"}
        if autenticado:
            cab["Authorization"] = f"Bearer {self._sessao()}"
        if extra:
            cab.update(extra)
        return cab

    def _pedir(self, metodo: str, caminho: str, autenticado: bool = True, **kw) -> requests.Response:
        if not self.configurado:
            raise ErroRanking("O ranking ainda não foi configurado neste app.")
        extra = kw.pop("cabecalhos", None)
        espera = kw.pop("tempo", 20)
        try:
            resp = requests.request(metodo, self._url(caminho), headers=self._cab(autenticado, extra), timeout=espera, **kw)
        except requests.RequestException as e:
            raise ErroRanking("Sem conexão com o servidor do ranking. Confira a internet.") from e
        if resp.status_code == 401 and autenticado:
            # token venceu no meio do caminho: renova uma vez
            self._expira = 0
            resp = requests.request(metodo, self._url(caminho), headers=self._cab(True, extra), timeout=espera, **kw)
        if resp.status_code >= 400:
            raise ErroRanking(_mensagem(resp))
        return resp

    def _guardar_sessao(self, dados: dict) -> None:
        self._token = dados["access_token"]
        self._expira = time.time() + int(dados.get("expires_in") or 3600) - 60
        self.aj.set("ranking_refresh", dados.get("refresh_token", ""))
        usuario = dados.get("user") or {}
        if usuario.get("id"):
            self.aj.set("ranking_usuario", usuario["id"])
        if usuario.get("email"):
            self.aj.set("ranking_email", usuario["email"])
        if usuario:
            self.aj.set("ranking_anonimo", bool(usuario.get("is_anonymous")))

    def _sessao(self) -> str:
        with self._lock:
            if self._token and time.time() < self._expira:
                return self._token
            refresh = self.aj.get("ranking_refresh", "")
            if not refresh:
                raise ErroRanking("Entre na sua conta do ranking.")
            try:
                resp = requests.post(
                    self._url("/auth/v1/token?grant_type=refresh_token"),
                    headers={"apikey": self.cfg["chave"], "Content-Type": "application/json"},
                    json={"refresh_token": refresh},
                    timeout=20,
                )
            except requests.RequestException as e:
                raise ErroRanking("Sem conexão com o servidor do ranking. Confira a internet.") from e
            if resp.status_code >= 400:
                self._limpar()
                raise ErroRanking("Sua sessão expirou. Entre de novo.")
            self._guardar_sessao(resp.json())
            return self._token

    def _limpar(self) -> None:
        self._token = ""
        self._expira = 0
        for k in ("ranking_refresh", "ranking_usuario", "ranking_apelido", "ranking_email", "ranking_papel"):
            self.aj.set(k, "")
        self.aj.set("ranking_anonimo", False)
        self.aj.set("ranking_instrutor", "")
        self._instrutores = (0.0, {})

    # ---- conta

    def criar_conta(self, email: str, senha: str, apelido: str, concurso: str = "") -> str:
        """Cria a conta e o perfil. Devolve 'ok' ou 'confirmar' (quando o projeto exige confirmar o e-mail)."""
        apelido = validar_apelido(apelido)
        resp = self._pedir("POST", "/auth/v1/signup", autenticado=False, json={"email": email.strip(), "password": senha, "data": {"apelido": apelido}})
        dados = resp.json()
        if not dados.get("access_token"):
            self.aj.set("ranking_apelido_pendente", apelido)
            self.aj.set("ranking_concurso_pendente", concurso)
            return "confirmar"
        self._guardar_sessao(dados)
        self.salvar_perfil(apelido, concurso)
        self._depois_de_entrar()
        return "ok"

    def entrar_rapido(self, apelido: str = "") -> dict:
        """Conta rápida, sem e-mail e senha (login anônimo do Supabase): a pessoa só confirma o apelido."""
        apelido = validar_apelido(apelido or sugerir_apelido())
        try:
            resp = self._pedir("POST", "/auth/v1/signup", autenticado=False, json={"data": {"apelido": apelido}})
        except ErroRanking as e:
            t = str(e).lower()
            if "anonymous" in t or "disabled" in t or "signups not allowed" in t:
                raise ErroRanking("A entrada rápida está desligada no servidor. Crie a conta com e-mail e senha.") from e
            raise
        dados = resp.json()
        if not dados.get("access_token"):
            raise ErroRanking("O servidor não liberou a entrada rápida. Crie a conta com e-mail e senha.")
        self._guardar_sessao(dados)
        self.aj.set("ranking_anonimo", True)
        base, perfil = apelido, None
        for tentativa in range(6):
            try:
                perfil = self.salvar_perfil(apelido)
                break
            except ErroRanking as e:
                if "apelido já está em uso" not in str(e) or tentativa == 5:
                    raise
                apelido = f"{base[:19]} {secrets.randbelow(900) + 100}"
        self._depois_de_entrar()
        return perfil or {}

    def proteger_conta(self, email: str, senha: str) -> str:
        """Dá e-mail e senha à conta rápida (vira conta normal, que entra de qualquer computador).

        Devolve 'ok' ou 'confirmar' (o servidor mandou um e-mail para confirmar; depois a pessoa cria a senha)."""
        email = (email or "").strip()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise ErroRanking("Digite um e-mail válido.")
        if len(senha or "") < 6:
            raise ErroRanking("Use uma senha com pelo menos 6 caracteres.")
        usuario = self._pedir("PUT", "/auth/v1/user", json={"email": email}).json()
        if (usuario.get("email") or "").lower() != email.lower():
            self.aj.set("ranking_email_pendente", email)
            return "confirmar"
        self._pedir("PUT", "/auth/v1/user", json={"password": senha})
        self.aj.set("ranking_email", email)
        self.aj.set("ranking_anonimo", False)
        self.aj.set("ranking_email_pendente", "")
        return "ok"

    def criar_senha(self, senha: str) -> str:
        """Depois de confirmar o e-mail: cria a senha da conta rápida."""
        if len(senha or "") < 6:
            raise ErroRanking("Use uma senha com pelo menos 6 caracteres.")
        self._expira = 0  # pega um token novo, já com o e-mail confirmado
        usuario = self._pedir("PUT", "/auth/v1/user", json={"password": senha}).json()
        if usuario.get("email"):
            self.aj.set("ranking_email", usuario["email"])
            self.aj.set("ranking_anonimo", False)
            self.aj.set("ranking_email_pendente", "")
            return "ok"
        return "confirmar"

    def convite_info(self, codigo: str) -> dict | None:
        """Nome e número de membros de um grupo pelo código do convite (funciona mesmo sem conta)."""
        codigo = (codigo or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9-]{4,24}", codigo):
            return None
        linhas = self._pedir("POST", "/rest/v1/rpc/convite_info", autenticado=False, json={"cod": codigo}).json()
        if isinstance(linhas, dict):
            linhas = [linhas]
        if not linhas:
            return None
        g = linhas[0]
        return {"codigo": g.get("codigo") or codigo, "nome": g.get("nome") or codigo, "membros": int(g.get("membros") or 0)}

    def sou_membro(self, codigo: str) -> bool:
        linhas = self._pedir("GET", f"/rest/v1/membros?codigo=eq.{_cod(codigo)}&usuario_id=eq.{self.usuario_id}&select=codigo").json()
        return bool(linhas)

    def entrar(self, email: str, senha: str) -> dict | None:
        """Entra e devolve o perfil (None se a conta ainda não tem apelido)."""
        resp = self._pedir("POST", "/auth/v1/token?grant_type=password", autenticado=False, json={"email": email.strip(), "password": senha})
        self._guardar_sessao(resp.json())
        perfil = self.perfil()
        if perfil is None and self.aj.get("ranking_apelido_pendente", ""):
            perfil = self.salvar_perfil(self.aj.get("ranking_apelido_pendente", ""), self.aj.get("ranking_concurso_pendente", ""))
            self.aj.set("ranking_apelido_pendente", "")
        if perfil:
            self.aj.set("ranking_apelido", perfil["apelido"])
            perfil = self._depois_de_entrar() or perfil
        return perfil

    def _depois_de_entrar(self) -> dict | None:
        """O primeiro usuário do servidor vira administrador (nunca a conta rápida); depois atualiza o papel guardado."""
        if not self.eh_anonimo:
            try:
                self._pedir("POST", "/rest/v1/rpc/virar_primeiro_admin", json={})
            except ErroRanking:
                pass
        return self.atualizar_perfil()

    def atualizar_perfil(self) -> dict | None:
        """Relê apelido e papel no servidor (ex.: o admin mudou o seu papel)."""
        perfil = self.perfil()
        if perfil:
            self.aj.set("ranking_apelido", perfil.get("apelido", ""))
            self.aj.set("ranking_papel", perfil.get("papel") or "aluno")
        return perfil

    def recuperar_senha(self, email: str) -> None:
        self._pedir("POST", "/auth/v1/recover", autenticado=False, json={"email": email.strip()})

    def sair(self) -> None:
        try:
            if self.logado:
                self._pedir("POST", "/auth/v1/logout")
        except ErroRanking:
            pass
        self._limpar()

    def apagar_conta(self) -> None:
        self._pedir("POST", "/rest/v1/rpc/apagar_minha_conta", json={})
        self._limpar()

    def perfil(self) -> dict | None:
        linhas = self._com_avatar(f"/rest/v1/perfis?id=eq.{self.usuario_id}", "id,apelido,concurso,papel,bloqueado")
        return linhas[0] if linhas else None

    def _com_avatar(self, caminho: str, colunas: str) -> list[dict]:
        """Lê pedindo também o avatar; se o servidor ainda não tem a coluna, lê sem ele."""
        if not self.servidor_sem_avatar:
            try:
                return self._pedir("GET", f"{caminho}&select={colunas},avatar").json()
            except ErroRanking as e:
                if "avatar" not in str(e):
                    raise
                self.servidor_sem_avatar = True
        return self._pedir("GET", f"{caminho}&select={colunas}").json()

    # ---- avatar: personagem (só a configuração) e foto de perfil (pasta "avatares", <id>.webp)

    def salvar_avatar(self, cfg: dict) -> dict:
        from . import avatar as av

        cfg = av.validar(cfg)
        self._pedir("PATCH", f"/rest/v1/perfis?id=eq.{_uid(self.usuario_id)}", json={"avatar": cfg}, cabecalhos={"Prefer": "return=minimal"})
        self.servidor_sem_avatar = False
        return cfg

    def enviar_foto(self, dados: bytes) -> None:
        """Sobe a foto de perfil (já em WebP pequeno, ver avatar.preparar_foto). Troca a anterior."""
        if not dados or len(dados) > 300 * 1024 or dados[:4] != b"RIFF" or dados[8:12] != b"WEBP":
            raise ErroRanking("Foto em formato estranho. Escolha outra imagem.")
        self._pedir(
            "POST",
            f"/storage/v1/object/avatares/{_uid(self.usuario_id)}.webp",
            data=dados,
            cabecalhos={"Content-Type": "image/webp", "x-upsert": "true", "cache-control": "max-age=60"},
            tempo=60,
        )

    def apagar_foto(self) -> None:
        try:
            self._pedir("DELETE", f"/storage/v1/object/avatares/{_uid(self.usuario_id)}.webp")
        except ErroRanking:
            pass  # já não existe

    def baixar_foto(self, usuario_id: str, versao: int) -> bytes | None:
        """Foto de perfil de alguém (guardada no computador por versão). None se não tem."""
        uid, versao = _uid(usuario_id), int(versao or 0)
        if not versao:
            return None
        chave = f"avatares/{uid}-{versao}.webp"
        guardado = _ler_cache(chave)
        if guardado is not None:
            return guardado
        try:
            dados = self._pedir("GET", f"/storage/v1/object/authenticated/avatares/{uid}.webp", tempo=30).content
        except ErroRanking:
            return None
        if dados[:4] != b"RIFF" or dados[8:12] != b"WEBP" or len(dados) > 400 * 1024:
            return None
        _guardar_cache(chave, dados)
        return dados

    def salvar_perfil(self, apelido: str, concurso: str = "") -> dict:
        apelido = validar_apelido(apelido)
        dados = {"id": self.usuario_id, "apelido": apelido, "concurso": concurso.strip()[:60]}
        self._pedir(
            "POST",
            "/rest/v1/perfis?on_conflict=id",
            json=dados,
            cabecalhos={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        self.aj.set("ranking_apelido", apelido)
        return dados

    # ---- números

    def enviar(self, banco) -> None:
        """Manda os números desta semana e da anterior."""
        if not (self.configurado and self.logado and self.apelido):
            return
        hoje = inicio_semana()
        linhas = [estatisticas_locais(banco, hoje), estatisticas_locais(banco, hoje - timedelta(days=7))]
        self._pedir(
            "POST",
            "/rest/v1/estatisticas?on_conflict=usuario_id,semana",
            json=[{**l, "usuario_id": self.usuario_id} for l in linhas],
            cabecalhos={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        self.aj.set("ranking_enviado", time.time())

    def ranking(self, metrica: str = "horas", semana: date | None = None, grupo: str | None = None, limite: int = 100,
                periodo: str = "semana") -> list[dict]:
        """Ranking da semana ("semana"/"passada", ou a semana dada), do mês ("mes") ou de sempre ("sempre").
        No mês e em sempre os números são a soma das semanas e a sequência é a maior do período."""
        coluna = METRICAS.get(metrica, METRICAS["horas"])[0]
        colunas = "usuario_id,apelido,concurso,segundos,questoes,acertos,dias,sequencia,taxa"
        if periodo in ("mes", "sempre"):
            linhas = self._ranking_periodo(coluna, metrica == "acerto", inicio_periodo(periodo), grupo, limite, MIN_ACERTO[periodo])
        else:
            if semana is None:
                semana = inicio_semana() - (timedelta(days=7) if periodo == "passada" else timedelta(0))
            tabela = "ranking_grupo" if grupo else "ranking_semana"
            filtros = [f"semana=eq.{semana.isoformat()}"]
            if grupo:
                filtros.append(f"codigo=eq.{_cod(grupo)}")
            if metrica == "acerto":
                filtros.append(f"questoes=gte.{MIN_QUESTOES_ACERTO}")
            filtros.append(f"order={coluna}.desc.nullslast,questoes.desc")
            filtros.append(f"limit={limite}")
            linhas = self._com_avatar(f"/rest/v1/{tabela}?" + "&".join(filtros), colunas)
        for i, l in enumerate(linhas, start=1):
            l["posicao"] = i
            l["voce"] = l.get("usuario_id") == self.usuario_id
        return linhas

    def _ranking_periodo(self, coluna: str, so_com_minimo: bool, desde: date | None, grupo: str | None, limite: int, minimo: int) -> list[dict]:
        colunas = "usuario_id,apelido,concurso,segundos,questoes,acertos,dias,sequencia,semanas,taxa"
        if not self.servidor_sem_periodo:
            args = ([f"desde={desde.isoformat()}"] if desde else []) + ([f"cod={_cod(grupo)}"] if grupo else [])
            filtros = args + ([f"questoes=gte.{minimo}"] if so_com_minimo else [])
            filtros += [f"order={coluna}.desc.nullslast,questoes.desc", f"limit={limite}"]
            try:
                return self._com_avatar("/rest/v1/rpc/ranking_periodo?" + "&".join(filtros), colunas)
            except ErroRanking as e:
                if "SQL novo" not in str(e):
                    raise
                self.servidor_sem_periodo = True  # servidor sem o SQL da 1.30: soma as semanas aqui mesmo
        return self._somar_semanas(coluna, so_com_minimo, desde, grupo, limite, minimo)

    def _somar_semanas(self, coluna: str, so_com_minimo: bool, desde: date | None, grupo: str | None, limite: int, minimo: int) -> list[dict]:
        tabela = "ranking_grupo" if grupo else "ranking_semana"
        filtros = ([f"semana=gte.{desde.isoformat()}"] if desde else []) + ([f"codigo=eq.{_cod(grupo)}"] if grupo else [])
        filtros += ["order=semana.desc", "limit=1000"]
        semanas = self._com_avatar(f"/rest/v1/{tabela}?" + "&".join(filtros), "usuario_id,apelido,concurso,segundos,questoes,acertos,dias,sequencia")
        por_pessoa: dict[str, dict] = {}
        for s in semanas:
            p = por_pessoa.setdefault(s["usuario_id"], {
                "usuario_id": s["usuario_id"], "apelido": s.get("apelido"), "concurso": s.get("concurso") or "", "avatar": s.get("avatar"),
                "segundos": 0, "questoes": 0, "acertos": 0, "dias": 0, "sequencia": 0, "semanas": 0,
            })
            for k in ("segundos", "questoes", "acertos", "dias"):
                p[k] += int(s.get(k) or 0)
            p["sequencia"] = max(p["sequencia"], int(s.get("sequencia") or 0))
            p["semanas"] += 1
        linhas = list(por_pessoa.values())
        for p in linhas:
            p["taxa"] = round(p["acertos"] / p["questoes"], 4) if p["questoes"] else None
        if so_com_minimo:
            linhas = [p for p in linhas if p["questoes"] >= minimo]
        linhas.sort(key=lambda p: (p[coluna] is not None, p[coluna] or 0, p["questoes"]), reverse=True)
        return linhas[:limite]

    # ---- grupos

    def meus_grupos(self) -> list[dict]:
        cods = [m["codigo"] for m in self._pedir("GET", f"/rest/v1/membros?usuario_id=eq.{self.usuario_id}&select=codigo").json() if CODIGO_GRUPO.fullmatch(str(m.get("codigo") or ""))]
        if not cods:
            return []
        lista = ",".join(cods)
        grupos = self._pedir("GET", f"/rest/v1/grupos?codigo=in.({lista})&select=codigo,nome,criado_por&order=nome").json()
        for g in grupos:
            g["modero"] = self.eh_admin or g.get("criado_por") == self.usuario_id
        return grupos

    def criar_grupo(self, nome: str) -> str:
        nome = nome.strip()
        if not 3 <= len(nome) <= 40:
            raise ErroRanking("O nome do grupo deve ter de 3 a 40 letras.")
        base = re.sub(r"[^A-Z0-9]", "", analise_norm(nome).upper())[:8] or "GRUPO"
        codigo = f"{base}-{''.join(secrets.choice(LETRAS_CODIGO) for _ in range(6))}"
        self._pedir("POST", "/rest/v1/grupos", json={"codigo": codigo, "nome": nome, "criado_por": self.usuario_id}, cabecalhos={"Prefer": "return=minimal"})
        self.entrar_grupo(codigo)
        return codigo

    def entrar_grupo(self, codigo: str) -> dict:
        """Entra pelo código do convite. Desde a 1.12 o servidor só mostra os grupos de quem é membro,
        então a entrada passa pela função entrar_no_grupo (ninguém consegue listar os códigos)."""
        codigo = _cod(codigo)
        try:
            achados = self._pedir("POST", "/rest/v1/rpc/entrar_no_grupo", json={"cod": codigo}).json()
        except ErroRanking as e:
            if "SQL novo" not in str(e):
                raise
            achados = self._entrar_grupo_antigo(codigo)  # servidor ainda sem o SQL da 1.12
        if isinstance(achados, dict):
            achados = [achados]
        if not achados:
            raise ErroRanking("Não achei um grupo com esse código. Confira com quem te passou.")
        return {"codigo": achados[0].get("codigo") or codigo, "nome": achados[0].get("nome") or codigo}

    def _entrar_grupo_antigo(self, codigo: str) -> list[dict]:
        achados = self._pedir("GET", f"/rest/v1/grupos?codigo=eq.{codigo}&select=codigo,nome").json()
        if achados:
            try:
                self._pedir("POST", "/rest/v1/membros", json={"codigo": codigo, "usuario_id": self.usuario_id}, cabecalhos={"Prefer": "return=minimal"})
            except ErroRanking as e:
                if "já existe" not in str(e):
                    raise
        return achados

    def sair_grupo(self, codigo: str) -> None:
        self._pedir("DELETE", f"/rest/v1/membros?codigo=eq.{_cod(codigo)}&usuario_id=eq.{self.usuario_id}")

    # ---- simulado da turma (1.31)

    def simulados_turma(self, codigo: str) -> list[dict]:
        """Simulados do grupo, do mais novo ao mais velho, com "feito" (eu já entreguei) e "entregas"."""
        cod = _cod(codigo)
        sims = self._pedir("GET", f"/rest/v1/simulados_turma?codigo=eq.{cod}&select=id,codigo,autor,titulo,total,duracao_min,fecha_em,criado_em&order=criado_em.desc&limit=50").json()
        if not sims:
            return []
        ids = ",".join(str(x["id"]) for x in sims)
        resultados = self._pedir("GET", f"/rest/v1/resultados_turma?simulado_id=in.({ids})&select=simulado_id,usuario_id,acertos,total,segundos").json()
        for x in sims:
            meus = [r for r in resultados if r["simulado_id"] == x["id"] and r["usuario_id"] == self.usuario_id]
            x["meu"] = meus[0] if meus else None
            x["entregas"] = sum(1 for r in resultados if r["simulado_id"] == x["id"])
            x["sou_autor"] = x.get("autor") == self.usuario_id
            x["aberto"] = not x.get("fecha_em") or x["fecha_em"] > datetime.now(timezone.utc).isoformat()
        return sims

    def publicar_simulado(self, codigo: str, titulo: str, questoes: list[dict], duracao_min: int = 0, prazo_dias: int | None = 7) -> int:
        """Publica uma prova da biblioteca como simulado da turma. O gabarito vai numa tabela à parte
        (ninguém lê antes de entregar). Devolve o id do simulado."""
        cod = _cod(codigo)
        titulo = " ".join((titulo or "").split())[:80]
        if len(titulo) < 3:
            raise ErroRanking("Dê um nome ao simulado (pelo menos 3 letras).")
        limpas, gabarito = [], {}
        for q in questoes[:200]:
            n = int(q["numero"])
            gab = str(q.get("gabarito") or "").strip().upper()
            if not gab:
                continue  # sem gabarito não dá para corrigir
            gabarito[str(n)] = gab
            limpas.append({
                "numero": n,
                "enunciado": str(q.get("enunciado") or "")[:6000],
                "texto_base": str(q.get("texto_base") or "")[:8000] or None,
                "alternativas": {str(k)[:2]: str(v)[:2000] for k, v in (q.get("alternativas") or {}).items()},
                "disciplina": str(q.get("disciplina") or "")[:80],
                "tipo": q.get("tipo") or ("CE" if gab in ("C", "E") else "ME"),
            })
        if not limpas:
            raise ErroRanking("Essa prova não tem gabarito: escolha uma prova com gabarito.")
        fecha = (datetime.now(timezone.utc) + timedelta(days=prazo_dias)).isoformat() if prazo_dias else None
        corpo = {"codigo": cod, "titulo": titulo, "questoes": limpas, "total": len(limpas), "duracao_min": int(duracao_min or 0), "fecha_em": fecha}
        self._pedir("POST", "/rest/v1/simulados_turma", json=corpo, cabecalhos={"Prefer": "return=minimal"})
        sid = self._pedir("GET", f"/rest/v1/simulados_turma?codigo=eq.{cod}&autor=eq.{_uid(self.usuario_id)}&select=id&order=id.desc&limit=1").json()[0]["id"]
        self._pedir("POST", "/rest/v1/simulados_gabarito", json={"simulado_id": sid, "gabarito": gabarito}, cabecalhos={"Prefer": "return=minimal"})
        return int(sid)

    def questoes_simulado(self, sid: int) -> dict:
        """O simulado inteiro (sem gabarito) para montar a prova local."""
        linhas = self._pedir("GET", f"/rest/v1/simulados_turma?id=eq.{int(sid)}&select=id,codigo,titulo,questoes,total,duracao_min,fecha_em").json()
        if not linhas:
            raise ErroRanking("Esse simulado não existe mais.")
        return linhas[0]

    def entregar_simulado(self, sid: int, respostas: dict[int, str], segundos: int) -> dict:
        """Manda as respostas; o servidor corrige. Devolve {"acertos", "total", "gabarito": {numero: letra}}."""
        corpo = {"simulado_id": int(sid), "respostas": {str(k): str(v).upper() for k, v in respostas.items() if v}, "segundos": max(0, min(int(segundos), 86400))}
        self._pedir("POST", "/rest/v1/resultados_turma", json=corpo, cabecalhos={"Prefer": "return=minimal"})
        meu = self._pedir("GET", f"/rest/v1/resultados_turma?simulado_id=eq.{int(sid)}&usuario_id=eq.{_uid(self.usuario_id)}&select=acertos,total,segundos").json()
        gab = self.gabarito_simulado(sid)
        return {**(meu[0] if meu else {"acertos": 0, "total": 0}), "gabarito": gab}

    def gabarito_simulado(self, sid: int) -> dict[int, str]:
        linhas = self._pedir("GET", f"/rest/v1/simulados_gabarito?simulado_id=eq.{int(sid)}&select=gabarito").json()
        if not linhas:
            return {}
        return {int(k): str(v) for k, v in (linhas[0].get("gabarito") or {}).items() if str(k).isdigit()}

    def ranking_simulado(self, sid: int) -> list[dict]:
        linhas = self._com_avatar(f"/rest/v1/rpc/ranking_simulado?sid={int(sid)}", "usuario_id,apelido,acertos,total,segundos,enviado_em")
        for i, l in enumerate(linhas, start=1):
            l["posicao"] = i
            l["voce"] = l.get("usuario_id") == self.usuario_id
        return linhas

    def apagar_simulado(self, sid: int) -> None:
        self._pedir("DELETE", f"/rest/v1/simulados_turma?id=eq.{int(sid)}", cabecalhos={"Prefer": "return=minimal"})

    def membros_grupo(self, codigo: str) -> list[dict]:
        """Quem está no grupo (apelido e concurso), com quem criou o grupo marcado."""
        codigo = _cod(codigo)
        ids = [m["usuario_id"] for m in self._pedir("GET", f"/rest/v1/membros?codigo=eq.{codigo}&select=usuario_id&limit=1000").json() if UUID.fullmatch(str(m.get("usuario_id") or ""))]
        if not ids:
            return []
        grupo = self._pedir("GET", f"/rest/v1/grupos?codigo=eq.{codigo}&select=criado_por").json()
        criador = grupo[0].get("criado_por") if grupo else None
        perfis = self._com_avatar(f"/rest/v1/perfis?id=in.({','.join(ids)})", "id,apelido,concurso,bloqueado")
        saida = [
            {"usuario_id": p["id"], "apelido": p["apelido"], "concurso": p.get("concurso") or "", "criador": p["id"] == criador, "voce": p["id"] == self.usuario_id,
             "avatar": p.get("avatar") if isinstance(p.get("avatar"), dict) else None}
            for p in perfis
            if not p.get("bloqueado")
        ]
        return sorted(saida, key=lambda m: (not m["criador"], m["apelido"].lower()))

    # ---- fórum dos grupos (o servidor só mostra para quem é do grupo)

    def forum(self, codigo: str, tipo: str | None = None, limite: int = 60) -> list[dict]:
        """Mensagens do grupo, fixadas primeiro. tipo='plano' traz só os planos; 'conversa', o resto."""
        colunas = "id,codigo,autor,apelido,tipo,titulo,texto,plano,fixado,criado_em,editado_em,respostas,uteis"
        if tipo != "plano":
            try:
                self._conferir_autores()  # para saber quais recomendações de concurso valem
            except ErroRanking:
                pass
        filtros = [
            f"codigo=eq.{_cod(codigo)}",
            "order=fixado.desc,criado_em.desc",
            f"limit={limite}",
        ]
        if tipo == "plano":
            filtros.append("tipo=eq.plano")
        elif tipo == "conversa":
            filtros.append("tipo=neq.plano")
        posts = self._ler_com_anexos("/rest/v1/forum_feed?" + "&".join(filtros), colunas)
        meus: set[int] = set()
        if posts:
            ids = ",".join(str(p["id"]) for p in posts)
            meus = {u["post_id"] for u in self._pedir("GET", f"/rest/v1/forum_uteis?post_id=in.({ids})&usuario_id=eq.{self.usuario_id}&select=post_id").json()}
        for p in posts:
            if isinstance(p.get("plano"), str):
                try:
                    p["plano"] = json.loads(p["plano"])
                except ValueError:
                    p["plano"] = None
            p["meu"] = p.get("autor") == self.usuario_id
            p["recomendacao"] = instrutor.ler_plano(p.get("plano")) if p.get("tipo") == "material" else None
            if p["recomendacao"] is not None:
                p["plano"] = None
                if not self.pode_recomendar(p.get("autor")):
                    p["recomendacao"] = None  # o autor não é instrutor: fica só o texto da mensagem
            if p.get("plano") is not None:
                # plano vem de outra pessoa: só passa adiante se estiver dentro das regras do app
                try:
                    p["plano"] = validar_plano(p["plano"]) if isinstance(p["plano"], dict) else None
                except (ErroRanking, TypeError, ValueError, AttributeError):
                    p["plano"] = None
            p["util_meu"] = p["id"] in meus
            p["respostas"] = int(p.get("respostas") or 0)
            p["uteis"] = int(p.get("uteis") or 0)
            p["anexos"] = _lista_anexos(p.get("anexos"))
        return posts

    def _ler_com_anexos(self, caminho: str, colunas: str) -> list[dict]:
        """Lê pedindo as colunas novas (anexos, figurinha e avatar); se o servidor ainda não tem, lê sem elas."""
        while True:
            extras = ([] if self.servidor_sem_anexos else ["anexos", "figurinha"]) + ([] if self.servidor_sem_avatar else ["avatar"])
            try:
                return self._pedir("GET", f"{caminho}&select={','.join([colunas, *extras])}").json()
            except ErroRanking as e:
                msg = str(e)
                if "avatar" in msg and not self.servidor_sem_avatar:
                    self.servidor_sem_avatar = True
                elif ("anexos" in msg or "figurinha" in msg) and not self.servidor_sem_anexos:
                    self.servidor_sem_anexos = True
                else:
                    raise

    # ---- instrutores e concursos recomendados (1.36; ver instrutor.py)

    def instrutores(self, forcar: bool = False) -> dict[str, dict]:
        """{id: {"titulo", "area"}} de quem o admin liberou para recomendar (guardado por 10 minutos)."""
        if not self.logado:
            return {}
        quando, lista = self._instrutores
        if not forcar and quando and time.time() - quando < 600:
            return lista
        linhas = self._pedir("GET", f"/rest/v1/config?chave=like.{instrutor.PREFIXO}*&select=chave,valor&limit=1000").json()
        lista = instrutor.ler_lista(linhas)
        self._instrutores = (time.time(), lista)
        meu = (lista.get(self.usuario_id) or {}).get("titulo", "")
        if (self.aj.get("ranking_instrutor", "") or "") != meu:
            self.aj.set("ranking_instrutor", meu)
        return lista

    def instrutor_de(self, usuario_id: str | None) -> dict | None:
        """Os dados de instrutor de alguém, do que já foi lido (sem ir à internet)."""
        return self._instrutores[1].get(str(usuario_id or ""))

    def pode_recomendar(self, usuario_id: str | None) -> bool:
        """A recomendação desta pessoa vale? Instrutor na lista do admin, ou administrador."""
        uid = str(usuario_id or "")
        if uid == self.usuario_id:
            return self.eh_instrutor
        if uid in self._instrutores[1]:
            return True
        return uid in self._admins

    def _conferir_autores(self) -> None:
        """Lê os instrutores e os administradores (quem pode recomendar) antes de mostrar as recomendações."""
        self.instrutores()
        quando, _ = self._admins_lidos
        if not quando or time.time() - quando > 600:
            linhas = self._pedir("GET", "/rest/v1/perfis?papel=eq.admin&select=id&limit=50").json()
            self._admins = {str(l.get("id")) for l in linhas}
            self._admins_lidos = (time.time(), True)

    def definir_instrutor(self, usuario_id: str, area: str | None, titulo: str = instrutor.TITULOS[0]) -> None:
        """Admin: libera alguém como instrutor (area = matéria, opcional) ou tira (area = None)."""
        self._exigir_admin()
        chave = instrutor.chave_de(_uid(usuario_id))
        if area is None:
            self._pedir("DELETE", f"/rest/v1/config?chave=eq.{chave}")
        else:
            self.config_salvar(chave, instrutor.valor_de(area, titulo))
        self._instrutores = (0.0, self._instrutores[1])

    def recomendar(self, codigos: list[str], concurso, nota: str = "", motivos: list[str] | None = None) -> int:
        """Recomenda um concurso para uma ou mais turmas. Devolve em quantas entrou (pula onde você já tinha recomendado)."""
        if not self.eh_instrutor:
            raise ErroRanking("Só instrutores podem recomendar concursos. Peça ao administrador para liberar.")
        if not codigos:
            raise ErroRanking("Escolha pelo menos uma turma.")
        try:
            msg = instrutor.montar(concurso, nota, motivos)
        except ValueError as e:
            raise ErroRanking(str(e)) from None
        ja = {(p["codigo"], p["recomendacao"]["concurso"].url) for p in self.recomendacoes(codigos) if p["meu"]}
        feitas = 0
        for cod in codigos:
            if (cod, concurso.url) in ja:
                continue
            self._pedir("POST", "/rest/v1/forum_posts", json={"codigo": _cod(cod), "autor": self.usuario_id, "tipo": "material", **msg}, cabecalhos={"Prefer": "return=minimal"})
            feitas += 1
        if not feitas:
            raise ErroRanking("Você já recomendou este concurso para " + ("essa turma." if len(codigos) == 1 else "essas turmas."))
        return feitas

    def recomendacoes(self, codigos: list[str] | None = None) -> list[dict]:
        """As recomendações das minhas turmas (só as que vieram de instrutor ou administrador), das mais novas às mais antigas."""
        if codigos is None:
            codigos = [g["codigo"] for g in self.meus_grupos()]
        codigos = [c for c in codigos if CODIGO_GRUPO.fullmatch(str(c or ""))]
        if not codigos:
            return []
        self._conferir_autores()
        filtros = f"codigo=in.({','.join(codigos)})&tipo=eq.material&plano=not.is.null&order=criado_em.desc&limit=100"
        posts = self._ler_com_anexos(f"/rest/v1/forum_feed?{filtros}", "id,codigo,autor,apelido,tipo,titulo,texto,plano,criado_em,respostas,uteis")
        saida = []
        for p in posts:
            r = instrutor.ler_plano(p.get("plano"))
            if r is None or not self.pode_recomendar(p.get("autor")):
                continue
            p.update(recomendacao=r, meu=p.get("autor") == self.usuario_id, uteis=int(p.get("uteis") or 0), util_meu=False)
            saida.append(p)
        if saida:
            ids = ",".join(str(p["id"]) for p in saida)
            meus = {u["post_id"] for u in self._pedir("GET", f"/rest/v1/forum_uteis?post_id=in.({ids})&usuario_id=eq.{self.usuario_id}&select=post_id").json()}
            for p in saida:
                p["util_meu"] = p["id"] in meus
        return saida

    def interessados(self, post_ids: list[int]) -> list[str]:
        """Quem tocou em "Tenho interesse" (apelidos, sem repetir)."""
        ids = ",".join(str(int(i)) for i in post_ids)
        if not ids:
            return []
        uids = list(dict.fromkeys(u["usuario_id"] for u in self._pedir("GET", f"/rest/v1/forum_uteis?post_id=in.({ids})&select=usuario_id&limit=500").json()
                                  if UUID.fullmatch(str(u.get("usuario_id") or ""))))
        if not uids:
            return []
        perfis = self._pedir("GET", f"/rest/v1/perfis?id=in.({','.join(uids)})&select=id,apelido").json()
        return sorted((p["apelido"] for p in perfis), key=str.lower)

    def forum_publicar(self, codigo: str, texto: str, tipo: str = "conversa", titulo: str = "", plano: dict | None = None,
                       anexos: list[dict] | None = None, figurinha: str | None = None) -> None:
        if tipo not in TIPOS_FORUM:
            raise ErroRanking("Tipo de mensagem inválido.")
        texto, titulo = (texto or "").strip(), re.sub(r"\s+", " ", (titulo or "").strip())
        if len(texto) > 4000:
            raise ErroRanking("A mensagem pode ter até 4000 letras.")
        if len(titulo) > 120:
            raise ErroRanking("O título pode ter até 120 letras.")
        if tipo == "plano":
            plano = validar_plano(plano or {})
            if len(titulo) < 3:
                raise ErroRanking("Dê um nome ao plano (ex.: Plano 12h para a Dataprev).")
        else:
            plano = None
            if not texto and not anexos and not figurinha:
                raise ErroRanking("Escreva a mensagem.")
        corpo = {"codigo": codigo, "autor": self.usuario_id, "tipo": tipo, "titulo": titulo, "texto": texto, "plano": plano}
        corpo.update(self._extras(anexos, figurinha))
        self._pedir("POST", "/rest/v1/forum_posts", json=corpo, cabecalhos={"Prefer": "return=minimal"})

    def _extras(self, anexos: list[dict] | None, figurinha: str | None) -> dict:
        extra: dict = {}
        if anexos:
            if len(anexos) > MAX_ANEXOS:
                raise ErroRanking(f"Dá para mandar até {MAX_ANEXOS} arquivos por mensagem.")
            extra["anexos"] = anexos
        if figurinha:
            if not re.fullmatch(r"[a-z0-9-]{1,40}", figurinha):
                raise ErroRanking("Figurinha inválida.")
            extra["figurinha"] = figurinha
        if extra and self.servidor_sem_anexos:
            raise ErroRanking("O servidor do grupo ainda não recebe fotos, arquivos, GIFs e figurinhas. O administrador precisa rodar o SQL novo (supabase/ranking.sql).")
        return extra

    def forum_respostas(self, post_id: int) -> list[dict]:
        linhas = self._ler_com_anexos(f"/rest/v1/forum_respostas_v?post_id=eq.{int(post_id)}&order=criado_em.asc&limit=200", "id,post_id,autor,apelido,texto,criado_em")
        for l in linhas:
            l["meu"] = l.get("autor") == self.usuario_id
            l["anexos"] = _lista_anexos(l.get("anexos"))
        return linhas

    def forum_responder(self, post_id: int, texto: str, anexos: list[dict] | None = None, figurinha: str | None = None) -> None:
        texto = (texto or "").strip()
        if len(texto) > 2000:
            raise ErroRanking("A resposta pode ter até 2000 letras.")
        if not texto and not anexos and not figurinha:
            raise ErroRanking("Escreva a resposta.")
        corpo = {"post_id": int(post_id), "autor": self.usuario_id, "texto": texto, **self._extras(anexos, figurinha)}
        self._pedir("POST", "/rest/v1/forum_respostas", json=corpo, cabecalhos={"Prefer": "return=minimal"})

    # ---- arquivos dos grupos (Storage do Supabase, pasta privada "anexos")

    def enviar_anexo(self, codigo: str, caminho: Path | str) -> dict:
        """Envia um arquivo do computador para o grupo. Devolve o anexo para pôr na mensagem."""
        caminho = Path(caminho)
        ext = caminho.suffix.lower().lstrip(".")
        if ext not in TIPOS_ARQUIVO:
            raise ErroRanking(f"“{caminho.name}” não pode ser enviado. Dá para mandar PDF, Word, Excel, PowerPoint, fotos, GIF, áudio, vídeo MP4, TXT e ZIP.")
        try:
            dados = caminho.read_bytes()
        except OSError as e:
            raise ErroRanking(f"Não consegui ler “{caminho.name}”.") from e
        if not dados:
            raise ErroRanking(f"“{caminho.name}” está vazio.")
        mime, tipo = TIPOS_ARQUIVO[ext]
        anexo: dict = {"tipo": tipo, "nome": caminho.name[:120]}
        if tipo in ("imagem", "gif"):
            try:
                dados, ext, largura, altura = _imagem_leve(dados, ext)
                mime = TIPOS_ARQUIVO[ext][0]
                anexo.update(largura=largura, altura=altura)
            except ImportError:
                pass  # sem Pillow: manda como está
            except Exception as e:  # noqa: BLE001 - imagem quebrada
                raise ErroRanking(f"“{caminho.name}” não parece ser uma imagem válida.") from e
        if len(dados) > LIMITE_ARQUIVO:
            raise ErroRanking(f"“{caminho.name}” tem {tamanho_texto(len(dados))}; o limite é {LIMITE_ARQUIVO // (1024 * 1024)} MB.")
        nome = _nome_seguro(Path(caminho.stem + "." + ext).name)
        anexo.update(caminho=self._subir(codigo, dados, nome, mime), tamanho=len(dados), mime=mime)
        return anexo

    def _subir(self, codigo: str, dados: bytes, nome: str, mime: str) -> str:
        import uuid

        objeto = f"{codigo}/{self.usuario_id}/{uuid.uuid4().hex[:12]}-{nome}"
        self._pedir(
            "POST",
            f"/storage/v1/object/anexos/{quote(objeto)}",
            data=dados,
            cabecalhos={"Content-Type": mime, "x-upsert": "false", "cache-control": "max-age=31536000"},
            tempo=120,
        )
        _guardar_cache(objeto, dados)
        return objeto

    def enviar_figurinha(self, codigo: str, dados: bytes, item: dict) -> dict:
        """Sobe uma das "minhas figurinhas" para o grupo. Devolve o anexo (imagem marcada como figurinha)."""
        ext = Path(item.get("arquivo") or "x.webp").suffix.lower().lstrip(".")
        if ext not in ("webp", "png", "gif"):
            raise ErroRanking("Figurinha em formato estranho.")
        mime = TIPOS_ARQUIVO[ext][0]
        objeto = self._subir(codigo, dados, f"figurinha.{ext}", mime)
        return {
            "tipo": "gif" if ext == "gif" else "imagem",
            "figurinha": True,
            "nome": "Figurinha",
            "largura": int(item.get("largura") or 0),
            "altura": int(item.get("altura") or 0),
            "caminho": objeto,
            "tamanho": len(dados),
            "mime": mime,
        }

    def baixar_anexo(self, anexo: dict) -> bytes:
        """Bytes de um anexo (foto, arquivo ou GIF do GIPHY), guardados em cache no computador."""
        chave = anexo.get("caminho") or anexo.get("url") or ""
        guardado = _ler_cache(chave)
        if guardado is not None:
            return guardado
        if anexo.get("caminho"):
            dados = self._pedir("GET", f"/storage/v1/object/authenticated/anexos/{quote(anexo['caminho'])}", tempo=120).content
        elif GIPHY.match(anexo.get("url") or ""):
            try:
                resp = requests.get(anexo["url"], timeout=30)
                resp.raise_for_status()
            except requests.RequestException as e:
                raise ErroRanking("Não consegui baixar o GIF.") from e
            dados = resp.content
        else:
            raise ErroRanking("Anexo inválido.")
        _guardar_cache(chave, dados)
        return dados

    def apagar_anexos(self, anexos: list[dict], dono: str | None = None) -> None:
        """Apaga do servidor os arquivos de uma mensagem (melhor esforço).

        Só os que estão na pasta de quem mandou a mensagem (dono; por padrão, você): uma mensagem
        que aponte para o arquivo de outra pessoa não faz quem modera apagar o arquivo dela."""
        dono = str(dono or self.usuario_id or "")
        caminhos = [
            a["caminho"] for a in anexos or []
            if isinstance(a, dict) and a.get("caminho") and str(a["caminho"]).split("/")[1:2] == [dono] and ".." not in str(a["caminho"])
        ]
        if caminhos:
            try:
                self._pedir("DELETE", "/storage/v1/object/anexos", json={"prefixes": caminhos})
            except ErroRanking:
                pass

    # ---- configurações do app (admin) e GIFs

    def config_valor(self, chave: str) -> str:
        try:
            linhas = self._pedir("GET", f"/rest/v1/config?chave=eq.{quote(chave)}&select=valor").json()
        except ErroRanking:
            return ""
        return str(linhas[0].get("valor") or "") if linhas else ""

    def config_salvar(self, chave: str, valor: str) -> None:
        self._pedir(
            "POST",
            "/rest/v1/config?on_conflict=chave",
            json={"chave": chave, "valor": (valor or "").strip()},
            cabecalhos={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )

    # ---- relatórios de erro (quem deixou nos Ajustes)

    def reportar_erro(self, rel: dict) -> bool:
        """Manda um relatório de erro (já limpo de dados pessoais) para o admin ver. Sem conta também vai."""
        resp = self._pedir("POST", "/rest/v1/rpc/reportar_erro", autenticado=self.logado, json=rel, tempo=10)
        return bool(resp.json())

    def erros(self, limite: int = 500) -> list[dict] | None:
        """Relatórios de erro (admin), os mais novos primeiro. None se o servidor ainda não tem a tabela."""
        try:
            return self._pedir("GET", f"/rest/v1/erros?select=id,criado_em,versao,sistema,onde,mensagem,detalhe,assinatura&order=criado_em.desc&limit={limite}").json()
        except ErroRanking as e:
            if "SQL novo" in str(e):
                return None
            raise

    def apagar_erros(self, assinatura: str) -> None:
        self._pedir("DELETE", f"/rest/v1/erros?assinatura=eq.{quote(assinatura)}")

    # ---- espaço usado no servidor (admin)

    def uso_do_servidor(self) -> dict | None:
        """Quanto do plano grátis já foi usado: {"banco", "arquivos", "pastas": {pasta: (bytes, arquivos)}}.

        None se o servidor ainda não tem a função (o admin precisa rodar o SQL novo)."""
        try:
            linhas = self._pedir("POST", "/rest/v1/rpc/uso_do_servidor", json={}).json()
        except ErroRanking as e:
            if "SQL novo" in str(e):
                return None
            raise
        uso = {"banco": 0, "arquivos": 0, "pastas": {}}
        for ln in linhas or []:
            item, b = str(ln.get("item") or ""), int(ln.get("bytes") or 0)
            if item == "banco":
                uso["banco"] = b
            elif item.startswith("arquivos:"):
                uso["arquivos"] += b
                uso["pastas"][item.split(":", 1)[1]] = (b, int(ln.get("arquivos") or 0))
        return uso

    def chave_giphy(self) -> str:
        # vazia não fica guardada: o admin pode ligar os GIFs com o app de todo mundo aberto
        if not self._giphy:
            self._giphy = self.config_valor("giphy") or None
        return self._giphy or ""

    def buscar_gifs(self, termo: str = "", figurinhas: bool = False, limite: int = 24) -> list[dict]:
        """GIFs (ou figurinhas animadas) do GIPHY. Precisa da chave que o admin põe no app."""
        chave = self.chave_giphy()
        if not chave:
            raise ErroRanking("A busca de GIFs ainda não foi ligada. O administrador põe a chave do GIPHY em Admin → Configurações.")
        tipo = "stickers" if figurinhas else "gifs"
        termo = (termo or "").strip()
        # a chave grátis do GIPHY aceita 100 buscas por hora para o app todo: repete o que já veio
        lembranca = (tipo, termo.lower(), limite)
        guardado = self._gifs_buscados.get(lembranca)
        if guardado and time.time() - guardado[0] < 20 * 60:
            return guardado[1]
        url = f"https://api.giphy.com/v1/{tipo}/{'search' if termo else 'trending'}"
        params = {"api_key": chave, "limit": limite, "rating": "pg", "lang": "pt"}
        if termo:
            params["q"] = termo[:50]
        try:
            resp = requests.get(url, params=params, timeout=15)
        except requests.RequestException as e:
            raise ErroRanking("Sem conexão com o GIPHY. Confira a internet.") from e
        if resp.status_code in (401, 403):
            raise ErroRanking("A chave do GIPHY não funcionou. Confira em Admin → Configurações.")
        if resp.status_code == 429:
            raise ErroRanking("Muitas buscas de GIF nesta hora (a chave grátis do GIPHY aceita 100 por hora). Use as figurinhas ou tente mais tarde.")
        if resp.status_code >= 400:
            raise ErroRanking("O GIPHY não respondeu agora. Tente de novo daqui a pouco.")
        saida = []
        for g in resp.json().get("data") or []:
            imgs = g.get("images") or {}
            envio = imgs.get("fixed_height") or imgs.get("downsized") or {}
            previa = imgs.get("fixed_width_small") or imgs.get("fixed_height_small") or envio
            url_envio, url_previa = envio.get("url") or "", previa.get("url") or ""
            if GIPHY.match(url_envio) and GIPHY.match(url_previa):
                anexo = {"tipo": "gif", "url": url_envio, "largura": int(envio.get("width") or 0), "altura": int(envio.get("height") or 0), "nome": "GIF"}
                if figurinhas:  # figurinha animada (fundo transparente): aparece sem moldura, como as outras
                    anexo.update(figurinha=True, nome="Figurinha")
                saida.append({"id": g.get("id"), "titulo": g.get("title") or "", "previa": url_previa, "anexo": anexo})
        if resp.status_code == 200:
            if len(self._gifs_buscados) > 60:
                self._gifs_buscados.clear()
            self._gifs_buscados[lembranca] = (time.time(), saida)
        return saida

    def forum_util(self, post_id: int, marcar: bool) -> None:
        if marcar:
            try:
                self._pedir("POST", "/rest/v1/forum_uteis", json={"post_id": int(post_id), "usuario_id": self.usuario_id}, cabecalhos={"Prefer": "return=minimal"})
            except ErroRanking as e:
                if "já existe" not in str(e):
                    raise
        else:
            self._pedir("DELETE", f"/rest/v1/forum_uteis?post_id=eq.{int(post_id)}&usuario_id=eq.{self.usuario_id}")

    def forum_fixar(self, post_id: int, fixado: bool) -> None:
        self._pedir("PATCH", f"/rest/v1/forum_posts?id=eq.{int(post_id)}", json={"fixado": bool(fixado)}, cabecalhos={"Prefer": "return=minimal"})

    def forum_apagar(self, post_id: int) -> None:
        self._pedir("DELETE", f"/rest/v1/forum_posts?id=eq.{int(post_id)}")

    def forum_apagar_resposta(self, resposta_id: int) -> None:
        self._pedir("DELETE", f"/rest/v1/forum_respostas?id=eq.{int(resposta_id)}")

    def forum_novidades(self, codigos: list[str], vistos: dict[str, str]) -> dict[str, int]:
        """Quantas mensagens de outras pessoas chegaram em cada grupo desde a última visita."""
        codigos = [c for c in codigos if CODIGO_GRUPO.fullmatch(str(c or ""))]
        if not codigos:
            return {}
        marcas = {c: _quando(vistos.get(c)) for c in codigos}
        desde = min(marcas.values())
        filtros = [
            f"codigo=in.({','.join(codigos)})",
            f"autor=neq.{self.usuario_id}",
            f"criado_em=gt.{quote(desde.isoformat(), safe='')}",
            "select=codigo,criado_em",
            "order=criado_em.desc",
            "limit=300",
        ]
        cont = {c: 0 for c in codigos}
        for l in self._pedir("GET", "/rest/v1/forum_feed?" + "&".join(filtros)).json():
            if l["codigo"] in cont and _quando(l["criado_em"]) > marcas[l["codigo"]]:
                cont[l["codigo"]] += 1
        return cont

    # ---- comunicados (todos leem; admin escreve)

    def comunicados(self, todos: bool = False) -> list[dict]:
        filtro = "" if todos else "ativo=eq.true&"
        return self._pedir("GET", f"/rest/v1/comunicados?{filtro}select=id,titulo,texto,ativo,criado_em&order=criado_em.desc&limit=20").json()

    # ---- administração (o servidor confere se você é admin)

    def _exigir_admin(self) -> None:
        if not self.eh_admin:
            raise ErroRanking("Só administradores podem fazer isso.")

    def usuarios(self, semana: date | None = None) -> list[dict]:
        """Todos os perfis com os números da semana (para a área do admin)."""
        self._exigir_admin()
        semana = (semana or inicio_semana()).isoformat()
        perfis = self._com_avatar("/rest/v1/perfis?order=criado_em.desc&limit=1000", "id,apelido,concurso,papel,bloqueado,criado_em")
        nums = {
            e["usuario_id"]: e
            for e in self._pedir("GET", f"/rest/v1/estatisticas?semana=eq.{semana}&select=usuario_id,segundos,questoes,acertos,dias,sequencia,atualizado_em").json()
        }
        try:
            instrutores = self.instrutores(forcar=True)
        except ErroRanking:  # servidor sem a tabela config
            instrutores = {}
        for p in perfis:
            e = nums.get(p["id"], {})
            p.update(
                instrutor=instrutores.get(p["id"]),
                segundos=e.get("segundos", 0),
                questoes=e.get("questoes", 0),
                acertos=e.get("acertos", 0),
                dias=e.get("dias", 0),
                sequencia=e.get("sequencia", 0),
                atualizado_em=e.get("atualizado_em"),
                voce=p["id"] == self.usuario_id,
            )
        return perfis

    def visao_geral(self, usuarios: list[dict] | None = None) -> dict:
        usuarios = usuarios if usuarios is not None else self.usuarios()
        semana = inicio_semana().isoformat()
        ativos = [u for u in usuarios if u["segundos"] or u["questoes"]]
        questoes = sum(u["questoes"] for u in usuarios)
        acertos = sum(u["acertos"] for u in usuarios)
        concursos: dict[str, int] = {}
        for u in usuarios:
            nome = (u.get("concurso") or "").strip()
            if nome:
                concursos[nome] = concursos.get(nome, 0) + 1
        return {
            "usuarios": len(usuarios),
            "novos": sum(1 for u in usuarios if str(u.get("criado_em") or "")[:10] >= semana),
            "ativos": len(ativos),
            "segundos": sum(u["segundos"] for u in usuarios),
            "questoes": questoes,
            "taxa": acertos / questoes if questoes else None,
            "admins": sum(1 for u in usuarios if u.get("papel") == "admin"),
            "bloqueados": sum(1 for u in usuarios if u.get("bloqueado")),
            "concursos": sorted(concursos.items(), key=lambda x: -x[1])[:6],
        }

    def tirar_foto_de(self, usuario_id: str) -> None:
        """Admin: apaga a foto de perfil de alguém (foto imprópria). O personagem continua."""
        from . import avatar as av

        self._exigir_admin()
        uid = _uid(usuario_id)
        try:
            self._pedir("DELETE", f"/storage/v1/object/avatares/{uid}.webp")
        except ErroRanking:
            pass
        linhas = self._com_avatar(f"/rest/v1/perfis?id=eq.{uid}", "id")
        atual = linhas[0].get("avatar") if linhas else None
        if isinstance(atual, dict):
            novo = av.validar(atual)
            novo.update(usar_foto=False, foto=0)
            self._pedir("PATCH", f"/rest/v1/perfis?id=eq.{uid}", json={"avatar": novo}, cabecalhos={"Prefer": "return=minimal"})

    def definir_papel(self, usuario_id: str, papel: str) -> None:
        self._exigir_admin()
        if papel not in ("aluno", "admin"):
            raise ErroRanking("Papel inválido.")
        if usuario_id == self.usuario_id and papel != "admin":
            raise ErroRanking("Você não pode tirar o seu próprio acesso de administrador.")
        self._pedir("PATCH", f"/rest/v1/perfis?id=eq.{_uid(usuario_id)}", json={"papel": papel}, cabecalhos={"Prefer": "return=minimal"})

    def bloquear(self, usuario_id: str, bloqueado: bool) -> None:
        self._exigir_admin()
        if usuario_id == self.usuario_id:
            raise ErroRanking("Você não pode bloquear a si mesmo.")
        self._pedir("PATCH", f"/rest/v1/perfis?id=eq.{_uid(usuario_id)}", json={"bloqueado": bool(bloqueado)}, cabecalhos={"Prefer": "return=minimal"})

    def criar_comunicado(self, titulo: str, texto: str) -> None:
        self._exigir_admin()
        titulo, texto = titulo.strip(), texto.strip()
        if not 3 <= len(titulo) <= 80 or not 1 <= len(texto) <= 1000:
            raise ErroRanking("Título de 3 a 80 letras e texto de até 1000.")
        self._pedir("POST", "/rest/v1/comunicados", json={"titulo": titulo, "texto": texto, "criado_por": self.usuario_id}, cabecalhos={"Prefer": "return=minimal"})

    def ativar_comunicado(self, comunicado_id: int, ativo: bool) -> None:
        self._exigir_admin()
        self._pedir("PATCH", f"/rest/v1/comunicados?id=eq.{comunicado_id}", json={"ativo": bool(ativo)}, cabecalhos={"Prefer": "return=minimal"})

    def apagar_comunicado(self, comunicado_id: int) -> None:
        self._exigir_admin()
        self._pedir("DELETE", f"/rest/v1/comunicados?id=eq.{comunicado_id}")

    def todos_grupos(self) -> list[dict]:
        self._exigir_admin()
        grupos = self._pedir("GET", "/rest/v1/grupos?select=codigo,nome,criado_em&order=criado_em.desc&limit=500").json()
        membros = self._pedir("GET", "/rest/v1/membros?select=codigo&limit=10000").json()
        cont: dict[str, int] = {}
        for m in membros:
            cont[m["codigo"]] = cont.get(m["codigo"], 0) + 1
        for g in grupos:
            g["membros"] = cont.get(g["codigo"], 0)
        return grupos

    def apagar_grupo(self, codigo: str) -> None:
        self._pedir("DELETE", f"/rest/v1/grupos?codigo=eq.{_cod(codigo)}")


def _lista_anexos(valor) -> list[dict]:
    """Anexos de uma mensagem, limpos: vêm de outra pessoa, então nada de tipo estranho quebrar a tela."""
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except ValueError:
            return []
    if not isinstance(valor, list):
        return []

    def inteiro(v) -> int:
        try:
            return max(0, min(int(v or 0), 10**9))
        except (TypeError, ValueError):
            return 0

    saida = []
    for a in valor[:MAX_ANEXOS]:
        if not isinstance(a, dict) or a.get("tipo") not in ("imagem", "gif", "arquivo"):
            continue
        limpo = {"tipo": a["tipo"], "nome": str(a.get("nome") or "")[:120]}
        if a.get("caminho"):
            limpo["caminho"] = str(a["caminho"])[:300]
        if a.get("url") and a["tipo"] == "gif" and GIPHY.match(str(a["url"])):
            limpo["url"] = str(a["url"])[:500]
        for k in ("largura", "altura", "tamanho"):
            if a.get(k) is not None:
                limpo[k] = inteiro(a.get(k))
        if a.get("mime"):
            limpo["mime"] = str(a["mime"])[:100]
        if a.get("figurinha") is True:
            limpo["figurinha"] = True
        if limpo.get("caminho") or limpo.get("url"):
            saida.append(limpo)
    return saida


def _pasta_cache() -> Path:
    p = config.CACHE_DIR / "anexos"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _arquivo_cache(chave: str) -> Path:
    import hashlib

    return _pasta_cache() / hashlib.sha1(chave.encode("utf-8")).hexdigest()


def _ler_cache(chave: str) -> bytes | None:
    try:
        return _arquivo_cache(chave).read_bytes()
    except OSError:
        return None


def _guardar_cache(chave: str, dados: bytes) -> None:
    try:
        _arquivo_cache(chave).write_bytes(dados)
    except OSError:
        pass


TIPOS_FORUM = {
    "conversa": ("Conversa", "FORUM_OUTLINED"),
    "duvida": ("Dúvida", "HELP_OUTLINE"),
    "material": ("Material", "LINK"),
    "plano": ("Plano de estudo", "EVENT_NOTE_OUTLINED"),
}
DIAS_CURTOS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def _quando(iso: str | None) -> datetime:
    """Data e hora do servidor (ISO) como datetime com fuso; vazio = bem antigo."""
    if not iso:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def validar_plano(plano: dict) -> dict:
    """Confere e arruma um plano de estudo: horas por disciplina na semana e dias de estudo."""
    discs = []
    for d in plano.get("disciplinas") or []:
        nome = re.sub(r"\s+", " ", str(d.get("nome") or "")).strip()[:40]
        bruto = str(d.get("horas") if d.get("horas") is not None else "").replace(",", ".").strip()
        if not nome and not bruto:
            continue
        try:
            horas = round(float(bruto or 0), 1)
        except ValueError:
            raise ErroRanking(f"Horas inválidas em {nome or 'uma disciplina'}.") from None
        if not nome or horas <= 0:
            continue
        if horas > 40:
            raise ErroRanking("No máximo 40 horas por disciplina na semana.")
        if any(x["nome"].lower() == nome.lower() for x in discs):
            raise ErroRanking(f"{nome} aparece duas vezes no plano.")
        discs.append({"nome": nome, "horas": horas})
    if not discs:
        raise ErroRanking("Coloque pelo menos uma disciplina com as horas da semana.")
    if len(discs) > 15:
        raise ErroRanking("Use no máximo 15 disciplinas no plano.")
    dias = sorted({int(x) for x in plano.get("dias") or [] if str(x).lstrip("-").isdigit() and 0 <= int(x) <= 6})
    if not dias:
        raise ErroRanking("Escolha os dias da semana do plano.")
    meta = round(sum(d["horas"] for d in discs), 1)
    if meta > 80:
        raise ErroRanking("O plano passa de 80 horas por semana. Diminua as horas.")
    try:
        semanas = max(0, min(52, int(plano.get("semanas") or 0)))
    except (TypeError, ValueError):
        semanas = 0
    return {"meta_horas": meta, "dias": dias, "disciplinas": discs, "semanas": semanas, "concurso": str(plano.get("concurso") or "").strip()[:60]}


def analise_norm(texto: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()


def sugerir_apelido() -> str:
    return f"Estudante {secrets.randbelow(9000) + 1000}"


def validar_apelido(apelido: str) -> str:
    apelido = re.sub(r"\s+", " ", (apelido or "").strip())
    if not 3 <= len(apelido) <= 24:
        raise ErroRanking("O apelido deve ter de 3 a 24 caracteres.")
    if not re.fullmatch(r"[\wÀ-ÿ .\-]+", apelido):
        raise ErroRanking("Use só letras, números, espaço, ponto ou hífen no apelido.")
    return apelido
