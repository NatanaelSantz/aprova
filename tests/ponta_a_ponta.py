"""Teste de ponta a ponta: abre o app de verdade numa tela virtual, segue um roteiro como uma pessoa faria e fotografa.

Cada fluxo ganha uma pasta de dados nova, um servidor de teste próprio (tests/servidor_falso.py, por HTTP) e uma tela
virtual (Xvfb). As páginas do PCI e da FGV vêm dos exemplos de tests/fixtures. Nada toca o servidor de verdade.

    [TEMA=escuro] python tests/ponta_a_ponta.py [filtro] [--pasta saida]

Precisa de Xvfb, do comando "import" (ImageMagick) e de: pip install python-xlib. Só roda no Linux.
As fotos ficam em <saida>/<fluxo>/*.png, e o resumo em <saida>/resultado.json. O pytest não roda este arquivo.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

D, C = "1440x900", "420x860"  # computador e celular
COD = "DATAPREV-7A2F"

# (nome, tela, quem entra, roteiro do APROVA_DEMO, passos). Quem: "natan" (aluno com personagem), "ana" (instrutora),
# "admin", "novo" (logado, sem personagem) ou "" (ninguém logado).
FLUXOS = [
    ("01-inicio", D, "natan", "", ["espera,3", "foto,inicio"]),
    ("03-concursos", D, "natan", "ir:concursos", ["espera,5", "foto,lista"]),
    ("04-concurso-cargos", D, "natan", "ir:concursos,edital", ["espera,7", "foto,cargos"]),
    ("05-provas", D, "natan", "buscar:Dataprev 2026", ["espera,6", "foto,resultados"]),
    ("06-estudar", D, "natan", "estudar:biblioteca", ["espera,3", "foto,biblioteca"]),
    ("07-prova", D, "natan", "prova:estudo,responder:C", ["espera,4", "foto,correcao"]),
    ("08-painel", D, "natan", "painel:desempenho", ["espera,4", "foto,desempenho"]),
    ("09-ranking", D, "natan", "painel:ranking", ["espera,6", "foto,ranking"]),
    ("10-grupo", D, "natan", f"grupos:conversa|{COD}", ["espera,7", "foto,conversa"]),
    ("11-criador-roupa", D, "natan", "espera:3,personagem:roupa", ["espera,6", "foto,roupa"]),
    ("12-criador-cabelo", D, "natan", "espera:3,personagem:cabelo", ["espera,6", "foto,cabelo"]),
    ("13-criador-acessorios", D, "natan", "espera:3,personagem:acessorios", ["espera,6", "foto,acessorios"]),
    ("13b-criador-rosto", D, "natan", "espera:3,personagem:rosto", ["espera,6", "foto,rosto"]),
    ("14-conquistas", D, "natan", "espera:3,personagem:conquistas", ["espera,6", "foto,conquistas"]),
    ("15-ajustes", D, "natan", "ir:ajustes", ["espera,3", "foto,ajustes"]),
    ("15b-atualizar-computador", D, "natan", "espera:2,atualizacao:99.1.0,dialogo_atualizacao", ["espera,4", "foto,janela"]),
    ("16-admin-usuarios", D, "admin", "espera:4,admin:usuarios", ["espera,6", "foto,usuarios"]),
    ("16b-admin-tornar-instrutor", D, "admin", "espera:4,admin:usuarios,espera:5,tornar_instrutor:Camila R",
     ["espera,9", "texto,Direito", "espera,1", "foto,janela", "clique,898,559", "espera,4", "foto,salvo", "servidor,inst_[a-p]+.*Direito"]),
    ("17-aluno-recomendados", D, "natan", "espera:2,ir:concursos,aba:recomendados", ["espera,6", "foto,recomendados"]),
    ("18-aluno-grupo-recomendado", D, "natan", f"grupos:conversa|{COD}", ["espera,7", "rolar,900,700,4", "espera,1", "foto,conversa"]),
    ("19-instrutora-aba", D, "ana", "espera:2,ir:concursos,aba:recomendados", ["espera,6", "foto,aba"]),
    ("20-instrutora-escolher", D, "ana", "espera:2,ir:concursos,espera:3,recomendar", ["espera,7", "foto,escolher"]),
    ("21-instrutora-enviar", D, "ana", "espera:2,ir:concursos,espera:3,recomendar:6",
     ["espera,8", "clique,648,318", "espera,1", "clique,746,390", "espera,1", "clique,720,496", "texto,prova boa para a turma", "espera,1", "foto,janela", "clique,945,766", "espera,5",
      "foto,enviada", "servidor,USP.*prova boa para a turma.*materia"]),
    ("22-visitante-recomendados", D, "", "ir:concursos,aba:recomendados", ["espera,4", "foto,vazio"]),
    ("30-celular-inicio", C, "natan", "", ["espera,5", "foto,inicio"]),
    ("31-celular-concursos", C, "natan", "ir:concursos", ["espera,5", "foto,lista"]),
    ("32-celular-grupo", C, "natan", f"espera:2,grupos:conversa|{COD}", ["espera,7", "foto,conversa"]),
    ("33-celular-criador", C, "natan", "espera:3,personagem:roupa", ["espera,6", "foto,roupa"]),
    ("34-celular-painel", C, "natan", "painel:desempenho", ["espera,4", "foto,desempenho"]),
    ("35-celular-estudar", C, "natan", "estudar:biblioteca", ["espera,4", "foto,biblioteca"]),
    ("37-celular-recomendados", C, "ana", "espera:2,ir:concursos,aba:recomendados", ["espera,6", "foto,recomendados"]),
    ("38-celular-recomendar", C, "ana", "espera:2,ir:concursos,espera:3,recomendar:6", ["espera,8", "foto,janela"]),
    ("36-celular-ajustes", C, "natan", "ir:ajustes", ["espera,4", "foto,ajustes"]),
    ("39-celular-versao-pronta", C, "natan", "espera:2,atualizacao:99.1.0,atualizacao_pronta:99.1.0",
     ["env,APROVA_SIMULAR_CELULAR=android", "env,APROVA_BASE_CELULAR=1", "env,APROVA_DEMO_BASE=1", "espera,4", "foto,cartao"]),
    ("40-celular-atualizar-leve", C, "natan", "espera:2,atualizacao:99.1.0,dialogo_atualizacao",
     ["env,APROVA_SIMULAR_CELULAR=android", "env,APROVA_BASE_CELULAR=1", "env,APROVA_DEMO_BASE=1", "espera,4", "foto,janela"]),
    ("41-celular-atualizar-apk", C, "natan", "espera:2,atualizacao:99.1.0,dialogo_atualizacao",
     ["env,APROVA_SIMULAR_CELULAR=android", "env,APROVA_BASE_CELULAR=1", "env,APROVA_DEMO_BASE=2", "espera,4", "foto,janela"]),
]

ABRIR = 14  # segundos até a janela estar pronta (Flet + Xvfb, sem placa de vídeo)
RUIDO = re.compile(r"libEGL|DRI3|MESA|tela \w+: montar|Gtk-|dbus|ATK|GLib|fontconfig|xdg-|libva|ScreenCast", re.I)
ERRO = re.compile(r"traceback|exception|error|erro\b|falhou|unhandled|encountered", re.I)


def montar_servidor():
    """Um servidor de teste com uma turma, conversa, ranking, uma instrutora e um administrador."""
    from servidor_falso import ServidorFalso

    from aprova import avatar as av
    from aprova.ranking import inicio_semana

    srv = ServidorFalso().iniciar()
    nums = lambda s, q, a, d: {"segundos": s, "questoes": q, "acertos": a, "dias": d, "sequencia": d}  # noqa: E731
    pessoas = [("Ana Paula", "Dataprev", nums(18200, 160, 121, 5)), ("Natan", "Dataprev", nums(15400, 142, 103, 4)), ("Bruno Rocha", "TJSP", nums(21000, 210, 150, 6)),
               ("Camila R", "Dataprev", nums(26000, 240, 197, 7)), ("Joao_TI", "INSS", nums(9800, 90, 58, 3)), ("Livia", "TRT", nums(6100, 60, 47, 2)),
               ("Pedro M", "Dataprev", nums(4300, 40, 22, 2)), ("Rafa", "TJSP", nums(2100, 25, 13, 1))]
    srv.semear(pessoas, inicio_semana().isoformat(), (COD, "Turma Dataprev"))
    srv.semear([("Chefe", "", nums(0, 0, 0, 0)), ("Novata", "", nums(0, 0, 0, 0))], inicio_semana().isoformat())
    srv.semear([("Turma TJ", "", nums(0, 0, 0, 0))], inicio_semana().isoformat(), ("TJSP-9KQ2", "Escrevente TJSP"))
    d = srv.dados
    d.tabelas["membros"].append({"codigo": "TJSP-9KQ2", "usuario_id": srv.uid_de("Ana Paula")})
    quando = int(time.time()) - 9000
    for p in d.tabelas["perfis"]:
        if p["apelido"] == "Chefe":
            p["papel"] = "admin"
        elif p["apelido"] not in ("Novata", "Rafa"):
            p["avatar"] = {**av.sortear(p["apelido"]), "t": quando}
        if p["apelido"] == "Natan":
            p["avatar"] = {**av.PADRAO, "cabelo": "degrade", "cor_cabelo": 0, "pele": 3, "barba": "cheia", "oculos": "quadrado", "roupa": "camiseta", "cor_roupa": 5, "item": "cafe", "t": quando}
        if p["apelido"] == "Ana Paula":
            p["avatar"] = {**av.PADRAO, "cabelo": "ondulado", "cor_cabelo": 1, "roupa": "camisa", "cor_roupa": 1, "item": "vade", "cenario": "sala", "t": quando}
    _conversa(srv)
    return srv


def _conversa(srv) -> None:
    """Conversa curta de exemplo, com um concurso recomendado pela instrutora."""
    from servidor_falso import agora_iso

    from aprova import instrutor
    from aprova.pci import parse_concursos

    ana = srv.uid_de("Ana Paula")
    srv.dados.tabelas["config"].append({"chave": instrutor.chave_de(ana), "valor": instrutor.valor_de("Português", "Instrutora")})

    d = srv.dados
    for apelido, minutos, tipo, texto, fixado in (
        ("Ana Paula", 3000, "conversa", "Simulado de sábado vai ter 16 questões. Quem não puder na hora faz até domingo!", True),
        ("Bruno Rocha", 190, "duvida", "Alguém entendeu a diferença entre remissão e isenção?", False),
        ("Camila R", 45, "conversa", "Fechei 7 dias seguidos de estudo. Bora!", False),
    ):
        d._seq += 1
        d.tabelas["forum_posts"].append({"id": d._seq, "codigo": COD, "autor": srv.uid_de(apelido), "tipo": tipo, "titulo": "", "texto": texto, "plano": None, "fixado": fixado,
                                         "criado_em": agora_iso(minutos), "editado_em": None, "anexos": None, "figurinha": None})
    hoje = date.today()
    abertos = [c for c in parse_concursos((RAIZ / "tests/fixtures/concursos-sudeste.html").read_text(encoding="utf-8")) if c.salario and c.cargos] if (RAIZ / "tests/fixtures/concursos-sudeste.html").exists() else []
    if abertos:
        c = abertos[0]
        c.prazo_fim, c.prazo = (hoje + timedelta(days=19)).isoformat(), "até " + (hoje + timedelta(days=19)).strftime("%d/%m/%Y")
        d._seq += 1
        d.tabelas["forum_posts"].append({"id": d._seq, "codigo": COD, "autor": ana, "tipo": "material", "fixado": False, "criado_em": agora_iso(20), "editado_em": None, "anexos": None, "figurinha": None,
                                         **instrutor.montar(c, "Gente, essa prova cobra a mesma parte de crase e concordância que fechamos ontem. Vale muito a pena!", ["materia", "salario"])})
        for quem in ("Bruno Rocha", "Camila R"):
            d.tabelas["forum_uteis"].append({"post_id": d._seq, "usuario_id": srv.uid_de(quem), "codigo": COD})


CONTAS = {"natan": "Natan", "ana": "Ana Paula", "admin": "Chefe", "novo": "Novata"}


def preparar_dados(pasta: Path, quem: str, srv, historico: Path) -> dict:
    """A pasta de dados do fluxo, já logada (como quem abriu o app ontem), e as variáveis para abrir o app."""
    from servidor_falso import CHAVE

    dados = pasta / "dados"
    dados.mkdir(parents=True)
    (pasta / "ranking.json").write_text(json.dumps({"url": srv.url, "chave": CHAVE}), encoding="utf-8")
    if quem:
        from aprova.config import Ajustes
        from aprova.ranking import Ranking

        sessao = Ajustes(dados / "sessao.json")
        rk = Ranking(sessao, {"url": srv.url, "chave": CHAVE})
        rk.entrar(srv.dados.usuarios[srv.uid_de(CONTAS[quem])]["email"], "123456")
        conta = dados / "contas" / rk.usuario_id
        conta.mkdir(parents=True)
        shutil.copy(historico, conta / "aprova.db")
        aj = Ajustes(conta / "ajustes.json")
        aj.set("regiao", "sudeste")
        if os.environ.get("TEMA"):  # TEMA=escuro ou sepia: as mesmas telas em outro tema
            aj.set("tema", os.environ["TEMA"])
        aj.set("pasta_downloads", str(pasta / "downloads"))
        perfil = rk.perfil() or {}
        if isinstance(perfil.get("avatar"), dict):
            aj.set("avatar", perfil["avatar"])
        if quem == "natan":
            aj.set("meu_concurso", {"nome": "Dataprev 2026", "filtro": "Dataprev", "data": (date.today() + timedelta(days=83)).isoformat(), "url": ""})
    (pasta / "downloads").mkdir()
    return dict(os.environ, APROVA_DATA=str(dados), APROVA_FIXTURES=str(RAIZ / "tests/fixtures"), APROVA_RANKING_ARQUIVO=str(pasta / "ranking.json"),
                APROVA_RANKING_TESTE="1", LIBGL_ALWAYS_SOFTWARE="1")


class Tela:
    """Xvfb com cliques, teclas e fotos de verdade."""

    def __init__(self, numero: int, tamanho: str):
        self.nome = f":{numero}"
        self.p = subprocess.Popen(["Xvfb", self.nome, "-screen", "0", f"{tamanho}x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.2)
        from Xlib import display

        self.d = display.Display(self.nome)

    def clicar(self, x: int, y: int, botao: int = 1) -> None:
        from Xlib import X
        from Xlib.ext import xtest

        xtest.fake_input(self.d, X.MotionNotify, x=x, y=y)
        self.d.sync()
        time.sleep(0.15)
        for tipo in (X.ButtonPress, X.ButtonRelease):
            xtest.fake_input(self.d, tipo, botao)
            self.d.sync()
            time.sleep(0.05)

    def escrever(self, texto: str) -> None:
        from Xlib import XK, X
        from Xlib.ext import xtest

        nomes = {" ": "space", "\n": "Return", ".": "period", ",": "comma", "-": "minus", "/": "slash", ":": "colon", "!": "exclam", "?": "question"}
        for ch in texto:
            sim = XK.string_to_keysym(nomes.get(ch, ch))
            cod = self.d.keysym_to_keycode(sim)
            if not cod:
                continue
            maiuscula = self.d.keycode_to_keysym(cod, 0) != sim
            if maiuscula:
                xtest.fake_input(self.d, X.KeyPress, self.d.keysym_to_keycode(XK.XK_Shift_L))
            xtest.fake_input(self.d, X.KeyPress, cod)
            xtest.fake_input(self.d, X.KeyRelease, cod)
            if maiuscula:
                xtest.fake_input(self.d, X.KeyRelease, self.d.keysym_to_keycode(XK.XK_Shift_L))
            self.d.sync()
            time.sleep(0.04)

    def foto(self, destino: Path) -> None:
        subprocess.run(["import", "-display", self.nome, "-window", "root", str(destino)], check=True, timeout=30)

    def fechar(self) -> None:
        try:
            self.d.close()
        except Exception:  # noqa: BLE001
            pass
        self.p.terminate()
        self.p.wait(timeout=10)


def rodar(fluxo: tuple, numero: int, saida: Path, historico: Path, tentativa: int = 1) -> dict:
    nome, tamanho, quem, roteiro, passos = fluxo
    pasta = saida / nome
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    ini, problemas = time.time(), []
    srv = montar_servidor()
    env = preparar_dados(pasta, quem, srv, historico)
    env.update(APROVA_JANELA=tamanho, APROVA_DEMO=roteiro, DISPLAY=f":{numero}")
    if tamanho == C:
        env["APROVA_TELA_INICIAL"] = "inicio"
    env.pop("WAYLAND_DISPLAY", None)
    env.update(p[4:].split("=", 1) for p in passos if p.startswith("env,"))
    tela = Tela(numero, tamanho)
    with (pasta / "app.log").open("w") as log:
        app = subprocess.Popen([sys.executable, str(RAIZ / "main.py")], env=env, cwd=RAIZ, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            time.sleep(ABRIR)
            for passo in passos:
                acao, _, arg = passo.partition(",")
                if acao == "env":  # já entrou no ambiente antes de abrir
                    continue
                if acao == "espera":
                    time.sleep(float(arg))
                elif acao == "foto":
                    tela.foto(pasta / f"{arg}.png")
                elif acao == "clique":
                    x, y = (int(v) for v in arg.split(","))
                    tela.clicar(x, y)
                elif acao == "rolar":
                    x, y, n = (int(v) for v in arg.split(","))
                    for _ in range(abs(n)):
                        tela.clicar(x, y, 5 if n > 0 else 4)
                elif acao == "texto":
                    tela.escrever(arg.replace("\\n", "\n"))
                elif acao == "servidor":  # o que a pessoa fez chegou no servidor? (expressão regular em cada linha gravada)
                    linhas = [json.dumps(l, ensure_ascii=False, default=str) for t in ("forum_posts", "config", "forum_uteis") for l in srv.dados.tabelas[t]]
                    if not any(re.search(arg, l, re.S) for l in linhas):
                        problemas.append(f"não chegou no servidor: {arg}")
            if app.poll() is not None:
                problemas.append("o app fechou sozinho")
        except Exception as e:  # noqa: BLE001
            problemas.append(f"o roteiro falhou: {e!r}")
        finally:
            import signal

            for sinal in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(app.pid, sinal)
                    app.wait(timeout=6)
                    break
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    continue
            tela.fechar()
    problemas += _conferir(pasta, passos)
    dados_srv = {k: v for k, v in srv.dados.tabelas.items() if k in ("forum_posts", "config", "forum_uteis")}
    (pasta / "servidor.json").write_text(json.dumps(dados_srv, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    srv.parar()
    # a janela às vezes não desenha o primeiro quadro no Xvfb (sem placa de vídeo): tenta mais uma vez numa tela nova
    if tentativa == 1 and any(p.startswith("tela preta") for p in problemas):
        return rodar(fluxo, numero + 200, saida, historico, 2)
    return {"fluxo": nome, "tela": tamanho, "segundos": round(time.time() - ini), "problemas": problemas, "tentativas": tentativa}


def _conferir(pasta: Path, passos: list[str]) -> list[str]:
    from PIL import Image, ImageStat

    problemas = []
    for log in [pasta / "app.log", *(pasta / "dados").rglob("aprova.log")]:
        for ln in log.read_text(errors="ignore").splitlines():
            if ERRO.search(ln) and not RUIDO.search(ln):
                problemas.append(f"{log.name}: {ln.strip()[:240]}")
    for passo in passos:
        if passo.startswith("foto,"):
            arq = pasta / f"{passo[5:]}.png"
            if not arq.exists():
                problemas.append(f"faltou a foto {arq.name}")
            elif ImageStat.Stat(Image.open(arq).convert("L")).stddev[0] < 4:  # tudo de uma cor só (o tema escuro não conta)
                problemas.append(f"tela preta em {arq.name}")
    return problemas


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    saida = Path(sys.argv[sys.argv.index("--pasta") + 1]) if "--pasta" in sys.argv else RAIZ.parent / "ponta-a-ponta"
    if "--pasta" in sys.argv:
        args = [a for a in args if a != str(sys.argv[sys.argv.index("--pasta") + 1])]
    saida.mkdir(parents=True, exist_ok=True)
    historico = saida / "_historico" / "aprova.db"
    if not historico.exists():  # dois meses de estudo de exemplo (o Painel não fica vazio)
        subprocess.run([sys.executable, str(RAIZ / "tests/semear_demo.py")], env=dict(os.environ, APROVA_DATA=str(historico.parent)), check=True, stdout=subprocess.DEVNULL)
    fluxos = [f for f in FLUXOS if not args or any(a in f[0] for a in args)]
    base = 300 + int(time.time()) % 400  # telas virtuais que ninguém está usando
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda par: rodar(par[1], base + par[0], saida, historico), enumerate(fluxos)))
    (saida / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for r in res if not r["problemas"])
    print(f"{ok} de {len(res)} fluxos sem problema")
    for r in res:
        print("ok   " if not r["problemas"] else "FALHA", r["fluxo"], f"{r['segundos']}s", *["\n      " + p for p in r["problemas"][:6]])
    return 0 if ok == len(res) else 1


if __name__ == "__main__":
    sys.exit(main())
