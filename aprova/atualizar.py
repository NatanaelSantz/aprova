"""Atualização automática do Aprova.

1. O app consulta https://natanaelsantz.github.io/aprova/versao.json (uma vez a cada 12 horas).
2. Se houver versão nova, a pessoa toca em "Atualizar": o .zip é baixado do GitHub e preparado
   na pasta .aprova/atualizacao (nada do app muda enquanto ele está aberto).
3. Ao reabrir, o iniciar.pyw copia os arquivos novos por cima da pasta do app, guardando uma
   cópia dos antigos, e reinstala as bibliotecas só se o requirements.txt mudou.
4. Quando a janela do app aparece, ele confirma que a versão nova abriu (confirmar). Se ela não abrir
   (erro ao abrir ou duas tentativas sem confirmar), o iniciar.pyw volta para a versão anterior
   (voltar) e essa versão é pulada até sair outra mais nova.

No Android há dois caminhos (o app escolhe sozinho):
- atualização leve: baixa só o Aprova (uns 2 MB), deixa pronto em .../atualizacao/leve/<versão> e o celular.py
  abre essa pasta no lugar da que veio no APK. Serve enquanto a base do APK (Python, bibliotecas, permissões)
  for a mesma: o número dela está em aprova/base_celular.json e no versao.json ("base_celular").
- APK inteiro: quando a base muda. O app baixa o APK com progresso e abre a tela de instalar do Android.

Os estudos ficam na pasta .aprova do usuário e nunca são tocados. Este módulo usa só a biblioteca
padrão do Python, para o iniciar.pyw e o celular.py poderem usá-lo antes de o app abrir.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

URL_VERSAO = "https://natanaelsantz.github.io/aprova/versao.json"
# de onde o .zip da atualização pode vir (o repositório do Aprova no GitHub)
ZIP_PERMITIDO = re.compile(r"^https://(github\.com|codeload\.github\.com)/NatanaelSantz/aprova/", re.I)


def zip_confiavel(url: str) -> bool:
    if os.environ.get("APROVA_ATUALIZACAO_URL"):  # testes e servidor próprio de quem mantém o app
        return str(url).startswith(("https://", "http://127.0.0.1", "http://localhost"))
    return bool(ZIP_PERMITIDO.match(str(url or "")))
NAO_SUBSTITUIR = {".venv", ".git", "ranking.json", "__pycache__", ".pytest_cache"}
PASTA = "atualizacao"


class ErroAtualizacao(Exception):
    pass


def versao_tupla(v: str) -> tuple[int, ...]:
    partes = re.findall(r"\d+", str(v or ""))[:4]
    return tuple(int(p) for p in partes) or (0,)


def mais_nova(remota: str, local: str) -> bool:
    return versao_tupla(remota) > versao_tupla(local)


def _baixar(url: str, timeout: float, progresso=None, limite: int = 80 * 1024 * 1024) -> bytes:
    pedido = urllib.request.Request(url, headers={"User-Agent": "Aprova-atualizador", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(pedido, timeout=timeout) as resp:  # noqa: S310 - URL fixa do app
        total = int(resp.headers.get("Content-Length") or 0)
        buf = io.BytesIO()
        while True:
            pedaco = resp.read(64 * 1024)
            if not pedaco:
                break
            buf.write(pedaco)
            if buf.tell() > limite:
                raise ErroAtualizacao("O arquivo da atualização é grande demais.")
            if progresso:
                progresso(buf.tell(), total)
        return buf.getvalue()


def verificar(versao_atual: str, url: str = URL_VERSAO, timeout: float = 8, pasta: Path | None = None) -> dict | None:
    """Devolve os dados da versão nova ({versao, notas, zip, data}) ou None se já está na última.

    Com `pasta` (a pasta de dados), ignora a versão que não abriu neste computador (pulada) até sair uma mais nova."""
    try:
        dados = json.loads(_baixar(url + f"?t={int(time.time() // 600)}", timeout).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        raise ErroAtualizacao("Não deu para procurar atualização agora. Confira a internet.") from e
    if not isinstance(dados, dict) or not dados.get("versao") or not zip_confiavel(str(dados.get("zip", ""))):
        raise ErroAtualizacao("A informação de versão veio incompleta.")
    if not mais_nova(dados["versao"], versao_atual):
        return None
    if pasta is not None and str(dados["versao"]) == versao_pulada(pasta):
        return None
    notas = dados.get("notas") or []
    info = {"versao": str(dados["versao"]), "data": str(dados.get("data") or ""), "notas": [str(n) for n in notas][:12], "zip": dados["zip"]}
    minima = str(dados.get("celular_minima") or "")
    if re.fullmatch(r"\d+(\.\d+){0,3}", minima):
        info["celular_minima"] = minima  # app do celular abaixo disso: a atualização é obrigatória
    if isinstance(dados.get("base_celular"), int):
        info["base_celular"] = dados["base_celular"]  # base do APK para a qual esta versão foi feita
    return info


def _versao_no_zip(z: zipfile.ZipFile, raiz_zip: str) -> str:
    try:
        texto = z.read(raiz_zip + "aprova/__init__.py").decode("utf-8", "replace")
    except KeyError as e:
        raise ErroAtualizacao("O arquivo baixado não é o Aprova.") from e
    m = re.search(r'__version__\s*=\s*"([^"]+)"', texto)
    return m.group(1) if m else ""


def _abrir_zip(info: dict, versao_atual: str, progresso=None, conteudo: bytes | None = None) -> tuple[zipfile.ZipFile, str, str]:
    """Baixa o .zip da versão nova e confere se é o Aprova e se é mais nova. Devolve (zip, pasta dentro dele, versão)."""
    if conteudo is None and not zip_confiavel(str(info.get("zip") or "")):
        raise ErroAtualizacao("O endereço da atualização não é o do Aprova.")
    conteudo = conteudo if conteudo is not None else _baixar(info["zip"], 60, progresso)
    try:
        z = zipfile.ZipFile(io.BytesIO(conteudo))
    except zipfile.BadZipFile as e:
        raise ErroAtualizacao("O download veio corrompido. Tente de novo.") from e
    principais = [n for n in z.namelist() if n.endswith("main.py") and n.count("/") <= 1]
    if not principais:
        raise ErroAtualizacao("O arquivo baixado não é o Aprova.")
    raiz_zip = principais[0][: -len("main.py")]
    versao = _versao_no_zip(z, raiz_zip)
    if not mais_nova(versao, versao_atual):
        raise ErroAtualizacao(f"O arquivo baixado é da versão {versao or '?'}, que não é mais nova que a sua.")
    return z, raiz_zip, versao


def _extrair(z: zipfile.ZipFile, raiz_zip: str, novo: Path, partes: tuple[str, ...] | None = None) -> None:
    """Extrai o app para a pasta `novo` (limpa antes). Com `partes`, só essas pastas e arquivos da raiz."""
    if novo.exists():
        shutil.rmtree(novo)
    novo.mkdir(parents=True)
    alvo_resolvido = novo.resolve()
    for nome in z.namelist():
        if not nome.startswith(raiz_zip) or nome.endswith("/"):
            continue
        rel = nome[len(raiz_zip):]
        if not rel or rel.split("/")[0] in NAO_SUBSTITUIR or "__pycache__" in rel.split("/"):
            continue
        if partes is not None and rel.split("/")[0] not in partes:
            continue
        destino = (novo / rel).resolve()
        if alvo_resolvido not in destino.parents:  # nada de caminhos com ../
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(z.read(nome))


def preparar(info: dict, dados: Path, versao_atual: str, progresso=None, conteudo: bytes | None = None) -> str:
    """Baixa o .zip da versão nova e deixa os arquivos prontos em dados/atualizacao/novo.

    Devolve a versão preparada. A troca dos arquivos acontece ao reabrir o app (aplicar_pendente)."""
    base = dados / PASTA
    z, raiz_zip, versao = _abrir_zip(info, versao_atual, progresso, conteudo)
    _extrair(z, raiz_zip, base / "novo")
    (base / "pronta.json").write_text(json.dumps({"versao": versao, "de": versao_atual, "quando": time.time()}), encoding="utf-8")
    return versao


def pendente(dados: Path) -> dict | None:
    try:
        return json.loads((dados / PASTA / "pronta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def aplicar_pendente(raiz: Path, dados: Path) -> str | None:
    """Copia a versão preparada por cima da pasta do app (chamado pelo iniciar.pyw, com o app fechado)."""
    info = pendente(dados)
    base = dados / PASTA
    novo = base / "novo"
    if not info or not novo.is_dir():
        return None
    copia = base / "anterior" / str(info.get("de") or "antiga")
    if copia.exists():  # sobra de uma troca antiga para a mesma versão: começa limpa
        shutil.rmtree(copia, ignore_errors=True)
    criados: list[str] = []  # arquivos que não existiam (somem se precisar voltar)
    for arq in sorted(novo.rglob("*")):
        if not arq.is_file():
            continue
        rel = arq.relative_to(novo)
        destino = raiz / rel
        if destino.exists():
            (copia / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destino, copia / rel)
        else:
            criados.append(rel.as_posix())
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(arq, destino)
    shutil.rmtree(novo, ignore_errors=True)
    # guarda só as 2 cópias mais recentes das versões anteriores
    anteriores = sorted((d for d in (base / "anterior").iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True) if (base / "anterior").is_dir() else []
    for velha in anteriores[2:]:
        shutil.rmtree(velha, ignore_errors=True)
    try:
        (base / "pronta.json").unlink()
    except OSError:
        pass
    _gravar(base / "ultima.json", {"versao": info.get("versao"), "de": info.get("de"), "quando": time.time(),
                                   "confirmada": False, "tentativas": 0, "criados": criados})
    return str(info.get("versao") or "")


# ---------------------------------------------------------------- volta automática

TENTATIVAS = 2  # aberturas sem a janela aparecer antes de voltar para a versão anterior


def _gravar(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados), encoding="utf-8")
    tmp.replace(caminho)


def ultima(dados: Path) -> dict:
    try:
        d = json.loads((dados / PASTA / "ultima.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def em_teste(dados: Path) -> bool:
    """A última atualização ainda não abriu nenhuma vez? (as antigas, sem a marca, contam como confirmadas)"""
    u = ultima(dados)
    return bool(u) and u.get("confirmada") is False and not u.get("voltou")


def confirmar(dados: Path) -> None:
    """O app abriu na versão nova: ela fica (chamado quando a janela aparece)."""
    u = ultima(dados)
    if u and u.get("confirmada") is False:
        try:
            _gravar(dados / PASTA / "ultima.json", {**u, "confirmada": True})
        except OSError:
            pass


def contar_abertura(dados: Path, limite: int = TENTATIVAS) -> bool:
    """Chamado antes de abrir o app. True = a versão nova já falhou demais: hora de voltar."""
    u = ultima(dados)
    if not em_teste(dados):
        return False
    if int(u.get("tentativas") or 0) >= limite:
        return True
    _gravar(dados / PASTA / "ultima.json", {**u, "tentativas": int(u.get("tentativas") or 0) + 1})
    return False


def versao_pulada(dados: Path) -> str:
    try:
        return str(json.loads((dados / PASTA / "pular.json").read_text(encoding="utf-8")).get("versao") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def voltar(raiz: Path, dados: Path) -> str | None:
    """Desfaz a última atualização: devolve os arquivos da versão anterior e pula a versão que não abriu.

    Devolve a versão para a qual voltou (ou None se não há o que desfazer)."""
    u = ultima(dados)
    base = dados / PASTA
    de = str(u.get("de") or "")
    copia = base / "anterior" / (de or "antiga")
    if not em_teste(dados) or not copia.is_dir():
        return None
    raiz_resolvida = raiz.resolve()
    for rel in u.get("criados") or []:
        alvo = (raiz / rel).resolve()
        if raiz_resolvida in alvo.parents and alvo.is_file():
            try:
                alvo.unlink()
            except OSError:
                pass
    for arq in sorted(copia.rglob("*")):
        if arq.is_file():
            destino = raiz / arq.relative_to(copia)
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(arq, destino)
    _gravar(base / "pular.json", {"versao": u.get("versao"), "quando": time.time()})
    _gravar(base / "ultima.json", {**u, "voltou": True, "quando_voltou": time.time()})
    return de or None


# ---------------------------------------------------------------- atualização leve (Android)

LEVE = "leve"
PARTES_LEVE = ("aprova", "assets", "main.py")  # o que o celular usa (o resto do .zip é do computador)
TENTATIVAS_LEVE = 3  # no celular é comum abrir e fechar logo: uma chance a mais antes de desconfiar da versão
COMPLETA = ".completa"  # a pasta só vale com esta marca (o celular pode desligar no meio)
_uma_por_vez = threading.Lock()  # o app baixando sozinho e a pessoa tocando em Atualizar na mesma hora


class NaoServeNesteCelular(ErroAtualizacao):
    """A versão nova não roda na base deste APK: é preciso o APK inteiro."""


def base_da_pasta(raiz: Path) -> int:
    """Número da base (Python, bibliotecas e permissões) do APK que está em `raiz`. 0 = não informado."""
    try:
        return int(json.loads((raiz / "aprova" / "base_celular.json").read_text(encoding="utf-8")).get("base") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        return 0


def leve_serve(info: dict | None, base_apk: int) -> bool:
    """Dá para atualizar sem baixar o APK? Só quando a base dele é a mesma da versão nova."""
    return bool(info and base_apk and info.get("base_celular") == base_apk and info.get("zip"))


def preparar_leve(info: dict, dados: Path, versao_atual: str, progresso=None, conteudo: bytes | None = None) -> str:
    """Baixa só o Aprova (uns 2 MB) e deixa pronto em dados/atualizacao/leve/<versão>. Entra ao reabrir (escolher_leve)."""
    pasta = dados / PASTA / LEVE
    with _uma_por_vez:
        ja = pendente(dados) or {}
        if ja.get("leve") and ja.get("versao") == info.get("versao") and _leve_completa(pasta / str(ja["versao"])):
            return str(ja["versao"])
        z, raiz_zip, versao = _abrir_zip(info, versao_atual, progresso, conteudo)
        novo = pasta / ".novo"
        _extrair(z, raiz_zip, novo, PARTES_LEVE)
        _compilar(novo)
        (novo / COMPLETA).write_text(versao, encoding="utf-8")
        final = pasta / versao
        if final.exists():
            shutil.rmtree(final)
        novo.replace(final)
        _gravar(dados / PASTA / "pronta.json", {"versao": versao, "de": versao_atual, "quando": time.time(), "leve": True,
                                                "base": info.get("base_celular") or 0})
        return versao


def _compilar(pasta: Path) -> None:
    """Compila tudo antes de usar: abre mais rápido e já descobre se o Python deste APK não entende a versão nova."""
    import py_compile

    for arq in sorted(pasta.rglob("*.py")):
        try:
            py_compile.compile(str(arq), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        except py_compile.PyCompileError as e:
            shutil.rmtree(pasta, ignore_errors=True)
            raise NaoServeNesteCelular("Esta versão precisa do app completo.") from e


def _estado_leve(dados: Path) -> dict:
    try:
        d = json.loads((dados / PASTA / LEVE / "estado.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _leve_completa(pasta: Path) -> bool:
    return (pasta / COMPLETA).is_file() and (pasta / "main.py").is_file() and (pasta / "aprova" / "__init__.py").is_file()


def _limpar_leve(dados: Path, manter: set[str]) -> None:
    pasta = dados / PASTA / LEVE
    if pasta.is_dir():
        for d in pasta.iterdir():
            if d.is_dir() and d.name not in manter:
                shutil.rmtree(d, ignore_errors=True)


def escolher_leve(raiz_apk: Path, dados: Path, versao_apk: str) -> Path:
    """Chamado pelo celular.py antes de abrir: a pasta do Aprova que deve abrir (a baixada ou a do APK).

    - uma versão que acabou de ser baixada passa a valer agora;
    - se ela não abriu nas últimas vezes, volta para a anterior;
    - se um APK mais novo (ou de outra base) foi instalado, vale o que veio nele."""
    base_apk = base_da_pasta(raiz_apk)
    pasta = dados / PASTA / LEVE
    estado = _estado_leve(dados)
    pronta = pendente(dados)
    if pronta and pronta.get("leve"):
        nova = str(pronta.get("versao") or "")
        antiga = str(estado.get("ativa") or "")
        if _leve_completa(pasta / nova) and int(pronta.get("base") or 0) == base_apk and mais_nova(nova, antiga or versao_apk):
            # só serve de volta uma versão que já provou que abre
            anterior = antiga if antiga and not em_teste(dados) else str(estado.get("anterior") or "")
            estado = {"ativa": nova, "anterior": anterior, "base": base_apk}
            _gravar(pasta / "estado.json", estado)
            _gravar(dados / PASTA / "ultima.json", {"versao": nova, "de": pronta.get("de"), "quando": time.time(),
                                                    "confirmada": False, "tentativas": 0, "leve": True})
        try:
            (dados / PASTA / "pronta.json").unlink()
        except OSError:
            pass
    ativa = str(estado.get("ativa") or "")
    if ativa and contar_abertura(dados, TENTATIVAS_LEVE):
        ativa = recuar_leve(dados)
        estado = _estado_leve(dados)
    if not ativa or estado.get("base") != base_apk or not mais_nova(ativa, versao_apk) or not _leve_completa(pasta / ativa):
        _limpar_leve(dados, set())
        try:
            (pasta / "estado.json").unlink()
        except OSError:
            pass
        return raiz_apk
    _limpar_leve(dados, {ativa, str(estado.get("anterior") or "")})
    _levar_assets(pasta / ativa / "assets", raiz_apk / "assets", ativa)
    return pasta / ativa


def _levar_assets(origem: Path, destino: Path, versao: str) -> None:
    """A janela do app lê fontes e figurinhas da pasta do APK: leva para lá as que vieram na versão nova."""
    marca = destino / ".versao"
    try:
        if marca.is_file() and marca.read_text(encoding="utf-8") == versao:
            return
        for arq in origem.rglob("*"):
            if arq.is_file():
                alvo = destino / arq.relative_to(origem)
                alvo.parent.mkdir(parents=True, exist_ok=True)
                tmp = alvo.with_name(alvo.name + ".tmp")
                shutil.copyfile(arq, tmp)
                tmp.replace(alvo)
        marca.write_text(versao, encoding="utf-8")
    except OSError:
        pass  # sem uma figurinha nova o app abre do mesmo jeito


def recuar_leve(dados: Path) -> str:
    """A versão baixada não abriu: volta para a anterior (ou a do APK) e pula essa versão até sair outra.

    Devolve a versão que passa a valer ("" = a do APK)."""
    pasta = dados / PASTA / LEVE
    estado = _estado_leve(dados)
    ruim = str(estado.get("ativa") or "")
    if not ruim:
        return ""
    anterior = str(estado.get("anterior") or "")
    if anterior and not _leve_completa(pasta / anterior):
        anterior = ""
    _gravar(dados / PASTA / "pular.json", {"versao": ruim, "quando": time.time()})
    _gravar(dados / PASTA / "ultima.json", {**ultima(dados), "voltou": True, "quando_voltou": time.time()})
    _gravar(pasta / "estado.json", {"ativa": anterior, "anterior": "", "base": estado.get("base")})
    shutil.rmtree(pasta / ruim, ignore_errors=True)
    return anterior


def reabrir_para_entrar(dados: Path) -> bool:
    """Tem versão leve esperando e o app acabou de abrir? (o Android às vezes guarda o app velho na memória e só mostra a
    tela de novo). Responde sim uma vez por versão, para nunca ficar reabrindo sem parar."""
    pronta = pendente(dados)
    if not pronta or not pronta.get("leve") or pronta.get("reabriu"):
        return False
    try:
        _gravar(dados / PASTA / "pronta.json", {**pronta, "reabriu": True})
    except OSError:
        return False
    return True


# ---------------------------------------------------------------- APK inteiro (Android)


class Cancelado(Exception):
    """A pessoa tocou em Cancelar no meio do download."""


def apk_baixado(pasta: Path, versao: str) -> Path | None:
    arq = pasta / f"Aprova-{versao}.apk"
    return arq if arq.is_file() else None


def limpar_apks(pasta: Path, versao_atual: str) -> None:
    """Apaga os APKs de versões que já foram instaladas (cada um tem uns 170 MB)."""
    if not pasta.is_dir():
        return
    for arq in pasta.iterdir():
        m = re.match(r"Aprova-(\d+(?:\.\d+)*)\.apk", arq.name)
        if m and not mais_nova(m.group(1), versao_atual):
            try:
                arq.unlink()
            except OSError:
                pass


def baixar_apk(url: str, pasta: Path, versao: str, progresso=None, cancelar=None, esperas: tuple[float, ...] = (1, 2, 4, 8, 15)) -> Path:
    """Baixa o APK continuando de onde parou (internet que cai, app que fechou no meio). Devolve o arquivo pronto."""
    pronto = apk_baixado(pasta, versao)
    if pronto:
        return pronto
    pasta.mkdir(parents=True, exist_ok=True)
    parte = pasta / f"Aprova-{versao}.apk.parte"
    for sobra in pasta.glob("*.parte"):  # download pela metade de outra versão
        if sobra != parte:
            sobra.unlink(missing_ok=True)
    falhas = 0
    while True:
        antes = parte.stat().st_size if parte.exists() else 0
        try:
            total = _continuar_download(url, parte, progresso, cancelar)
            break
        except Cancelado:
            raise
        except Exception as e:  # noqa: BLE001 - caiu a internet: espera e continua de onde parou
            if isinstance(e, OSError) and getattr(e, "errno", None) == 28:
                raise ErroAtualizacao("Falta espaço no celular para baixar a atualização (uns 400 MB livres resolvem).") from e
            agora = parte.stat().st_size if parte.exists() else 0
            falhas = 0 if agora > antes else falhas + 1
            if falhas >= len(esperas):
                raise ErroAtualizacao("A internet caiu no meio do download. Toque em Continuar para seguir de onde parou.") from e
            time.sleep(esperas[falhas])
    if (total and parte.stat().st_size != total) or not zipfile.is_zipfile(parte):
        parte.unlink(missing_ok=True)
        raise ErroAtualizacao("O download veio corrompido. Tente de novo.")
    final = pasta / f"Aprova-{versao}.apk"
    parte.replace(final)
    return final


def _continuar_download(url: str, parte: Path, progresso, cancelar) -> int:
    """Um pedaço do download, do ponto em que o arquivo está. Devolve o tamanho total (0 se o site não disse)."""
    ja = parte.stat().st_size if parte.exists() else 0
    cabecalhos = {"User-Agent": "Aprova-atualizador"}
    if ja:
        cabecalhos["Range"] = f"bytes={ja}-"
    try:
        resp = urllib.request.urlopen(urllib.request.Request(url, headers=cabecalhos), timeout=30)  # noqa: S310 - endereço do Aprova no GitHub
    except urllib.error.HTTPError as e:
        if e.code == 416 and ja:  # já tinha tudo (ou o arquivo mudou): quem chamou confere
            return 0
        raise
    with resp:
        if ja and resp.status != 206:  # o site não continua: começa de novo
            ja = 0
        tamanho = int(resp.headers.get("Content-Length") or 0)
        total = ja + tamanho if tamanho else 0
        feito = ja
        if progresso:
            progresso(feito, total)
        with parte.open("ab" if ja else "wb") as f:
            while True:
                if cancelar and cancelar():
                    raise Cancelado
                pedaco = resp.read(256 * 1024)
                if not pedaco:
                    break
                f.write(pedaco)
                feito += len(pedaco)
                if progresso:
                    progresso(feito, total)
        if total and feito < total:
            raise ConnectionError("o download parou antes do fim")
        return total
