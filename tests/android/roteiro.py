"""Usa o Aprova num Android de verdade (emulador do robô) e confere as atualizações.

    python tests/android/roteiro.py SAIDA

Passa por: primeira abertura, atualização leve baixada sozinha, entrar nela pelo botão, versão que não abre (volta
sozinha), app guardado na memória do Android, e o APK inteiro baixado e instalado por dentro do app.
As fotos e o registro ficam em SAIDA/fotos; as fotos também saem pequenas no registro da execução (linhas FOTO).
"""

from __future__ import annotations

import http.server
import json
import re
import subprocess
import sys
import threading
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

PACOTE = "io.github.natanaelsantz.aprova"
DADOS = f"/data/data/{PACOTE}/files/data/aprova"
SAIDA = Path(sys.argv[1]).resolve()
FOTOS = SAIDA / "fotos"
SITE = SAIDA / "site"
resultado: list[tuple[str, bool, str]] = []
numero = 0


def adb(*args: str, espera: float = 60) -> str:
    r = subprocess.run(["adb", *args], capture_output=True, timeout=espera)
    return (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r\n", "\n")


def shell(cmd: str, espera: float = 60) -> str:
    return adb("shell", cmd, espera=espera)


def foto(nome: str) -> None:
    global numero
    numero += 1
    png = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout
    (FOTOS / f"{numero:02d}-{nome}.png").write_bytes(png)
    try:
        import base64
        import io

        from PIL import Image

        im = Image.open(io.BytesIO(png)).convert("RGB")
        im.thumbnail((400, 900))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=70)
        print(f"FOTO {numero:02d}-{nome} {base64.b64encode(buf.getvalue()).decode()}", flush=True)
    except Exception as e:  # noqa: BLE001 - sem o Pillow, ficam só no artefato
        print(f"  foto {numero:02d}-{nome} ({e!r})", flush=True)


def itens() -> list[tuple[str, tuple[int, int]]]:
    """Textos da tela e onde ficam."""
    shell("rm -f /sdcard/tela.xml; uiautomator dump /sdcard/tela.xml")
    bruto = subprocess.run(["adb", "exec-out", "cat", "/sdcard/tela.xml"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
    achados = []
    try:
        for no in ET.fromstring(bruto[bruto.index("<?xml"):]).iter("node"):
            texto = (no.get("text") or no.get("content-desc") or "").strip()
            m = re.findall(r"\d+", no.get("bounds") or "")
            if texto and len(m) == 4:
                x0, y0, x1, y1 = map(int, m)
                achados.append((texto, ((x0 + x1) // 2, (y0 + y1) // 2)))
    except (ValueError, ET.ParseError):
        pass
    travou = next((p for t, p in achados if t in ("Close app", "Wait")), None)
    if travou and any("responding" in t for t, _ in achados):  # aviso do emulador lento, por cima do app
        shell(f"input tap {travou[0]} {travou[1]}")
        time.sleep(1.5)
        return []
    return achados


def tocar(*textos: str, espera: float = 30, exato: bool = False) -> bool:
    """Toca no primeiro destes textos que aparecer."""
    fim = time.time() + espera
    while time.time() < fim:
        tela = itens()
        for alvo in textos:
            for texto, (x, y) in tela:
                if texto == alvo or (not exato and alvo.lower() in texto.lower() and len(texto) < len(alvo) + 40):
                    print(f"  toque em {texto!r} ({x}, {y})", flush=True)
                    shell(f"input tap {x} {y}")
                    return True
        time.sleep(1.5)
    print("  não achei", textos, "na tela:", [t for t, _ in itens()][:40], flush=True)
    return False


def tem(texto: str, espera: float = 30) -> bool:
    fim = time.time() + espera
    while time.time() < fim:
        if any(texto.lower() in t.lower() for t, _ in itens()):
            return True
        time.sleep(1.5)
    print("  sem", repr(texto), "na tela:", [t for t, _ in itens()][:40], flush=True)
    return False


def ler(rel: str) -> str:
    return shell(f"cat {DADOS}/{rel} 2>/dev/null")


def ler_json(rel: str) -> dict:
    try:
        return json.loads(ler(rel))
    except ValueError:
        return {}


def ate(condicao, espera: float, passo: float = 1.5):
    fim = time.time() + espera
    while time.time() < fim:
        valor = condicao()
        if valor:
            return valor
        time.sleep(passo)
    return condicao()


def pid() -> str:
    return shell(f"pidof {PACOTE}").strip()


def abrir() -> None:
    shell(f"am start -W -n {PACOTE}/.MainActivity")


def fechar() -> None:
    shell(f"am force-stop {PACOTE}")
    time.sleep(1)


def site(**dados) -> None:
    base = {"data": "28/12/2026", "notas": ["Atualização leve: o app baixa só o que mudou", "Segunda novidade"]}
    (SITE / "versao.json").write_text(json.dumps({**base, **dados}), encoding="utf-8")


def conferir(nome: str, ok, detalhe: str = "") -> bool:
    resultado.append((nome, bool(ok), detalhe))
    print(("OK    " if ok else "FALHA ") + nome + (f"  [{detalhe}]" if detalhe else ""), flush=True)
    return bool(ok)


def confirmada(versao: str) -> bool:
    u = ler_json("atualizacao/ultima.json")
    return u.get("versao") == versao and u.get("confirmada") is True


def no_app(espera: float = 60) -> bool:
    """O app desenhou alguma tela dele (e não a de erro)?"""
    return bool(ate(lambda: len(itens()) >= 4, espera))


def passos() -> None:
    zip_ = "http://10.0.2.2:8123/leve-{}.zip"
    # 1) primeira abertura
    print(adb("install", str(SAIDA / "velho.apk"), espera=300).strip(), flush=True)
    site(versao="90.0.0", zip=zip_.format("90.0.0"), base_celular=1)
    t0 = time.time()
    abrir()
    conferir("abre pela primeira vez", no_app(150), f"{time.time() - t0:.0f} s")
    foto("primeira-abertura")
    for _ in range(4):  # o botão fica no fim da tela de entrada
        if tocar("Usar sem conta", espera=4):
            break
        shell("input swipe 540 1800 540 600 300")
        time.sleep(1.5)
    time.sleep(6)
    foto("depois-do-login")
    print("  tela:", [t for t, _ in itens()][:30], flush=True)

    # 2) atualização leve, sozinha
    fechar()
    site(versao="90.0.1", zip=zip_.format("90.0.1"), base_celular=1)
    abrir()
    pronta = ate(lambda: ler_json("atualizacao/pronta.json").get("versao") == "90.0.1", 90)
    conferir("baixa a atualização leve sozinho", pronta, ler("atualizacao/pronta.json").strip()[:120])
    achou = tem("Usar agora", 20)
    foto("versao-pronta")
    conferir("avisa que a versão nova está pronta", achou)
    antes = pid()
    t0 = time.time()
    tocou = tocar("Usar agora", "Reiniciar agora")
    conferir("reabre sozinho ao tocar", tocou and ate(lambda: pid() and pid() != antes, 30), f"processo {antes} -> {pid()}")
    conferir("entra na versão nova", ate(lambda: confirmada("90.0.1"), 60), f"{time.time() - t0:.0f} s; " + ler("atualizacao/ultima.json").strip()[:160])
    foto("versao-nova")
    conferir("conta as novidades", tocar("Ver novidades", espera=20))
    time.sleep(2)
    foto("novidades")
    tocar("Entendi", espera=10)

    # 3) versão que não abre: volta na mesma hora
    site(versao="90.0.2", zip=zip_.format("90.0.2"), base_celular=1)
    fechar()
    abrir()
    conferir("baixa a versão quebrada", ate(lambda: ler_json("atualizacao/pronta.json").get("versao") == "90.0.2", 90))
    fechar()
    abrir()
    conferir("a versão quebrada não impede o app de abrir", no_app(60))
    foto("voltou-sozinho")
    u, p = ler_json("atualizacao/ultima.json"), ler_json("atualizacao/pular.json")
    conferir("voltou para a anterior e pula a quebrada", u.get("voltou") and p.get("versao") == "90.0.2" and ler_json("atualizacao/leve/estado.json").get("ativa") == "90.0.1",
             f"{u} {p}"[:200])
    time.sleep(12)
    conferir("não insiste na versão quebrada", not ler_json("atualizacao/pronta.json"))

    # 4) versão que carrega, mas não monta a tela: o app reabre sozinho na anterior
    site(versao="90.0.3", zip=zip_.format("90.0.3"), base_celular=1)
    fechar()
    abrir()
    ate(lambda: ler_json("atualizacao/pronta.json").get("versao") == "90.0.3", 90)
    fechar()
    abrir()
    conferir("versão que não monta a tela: volta sozinho", ate(lambda: ler_json("atualizacao/pular.json").get("versao") == "90.0.3", 60) and no_app(60))
    foto("voltou-de-novo")

    # 5) o Android guardou o app na memória: ao abrir de novo, ele percebe e entra na versão nova
    site(versao="90.0.4", zip=zip_.format("90.0.4"), base_celular=1)
    fechar()
    abrir()
    ate(lambda: ler_json("atualizacao/pronta.json").get("versao") == "90.0.4", 90)
    time.sleep(3)
    antes = pid()
    for _ in range(3):
        shell("input keyevent KEYCODE_BACK")
        time.sleep(1.5)
        if PACOTE not in shell("dumpsys activity activities | grep topResumedActivity"):
            break
    print("  depois do Voltar: processo", pid(), shell("dumpsys activity activities | grep topResumedActivity").strip()[:120], flush=True)
    abrir()
    conferir("entra na versão nova ao abrir de novo", ate(lambda: confirmada("90.0.4"), 60), f"processo {antes} -> {pid()}")
    foto("versao-90-0-4")

    # 6) APK inteiro (a base mudou)
    site(versao="92.0.0", zip=zip_.format("92.0.0"), base_celular=2)
    fechar()
    abrir()
    conferir("avisa do APK inteiro", tem("Versão nova: 92.0.0", 60))
    foto("apk-janela")
    tocar("Baixar", exato=True)
    time.sleep(1)
    foto("apk-baixando")
    instalador = ate(lambda: "packageinstaller" in shell("dumpsys activity activities | grep -E 'ResumedActivity|topResumed'").lower(), 180)
    conferir("abre a tela de instalar sozinho", instalador, shell("dumpsys activity activities | grep -E 'topResumedActivity'").strip()[:160])
    time.sleep(2)
    foto("instalar-1")
    print("  tela:", [t for t, _ in itens()][:20], flush=True)
    if tocar("Settings", "Configurações", espera=6, exato=True):  # a primeira vez pede permissão
        time.sleep(3)
        foto("instalar-permissao")
        tocar("Allow from this source", "Permitir desta fonte", espera=15)
        time.sleep(3)
        foto("instalar-permitido")
        conferir("depois de permitir, já oferece atualizar", any(t in ("Update", "Install", "Atualizar") for t, _ in itens()))
        for _ in range(3):  # a pessoa se perde e volta para o app: o Instalar tem que funcionar de novo
            shell("input keyevent KEYCODE_BACK")
            time.sleep(1.5)
            if PACOTE + "/" in shell("dumpsys activity activities | grep topResumedActivity"):
                break
        abrir()
        time.sleep(4)
        foto("de-volta-no-app")
        tocar("Instalar", "Atualizar", espera=20, exato=True)
        conferir("o Instalar funciona de novo", tem("update this app", 30))
        foto("instalar-2")
    tocar("Update", "Install", "Atualizar", espera=30, exato=True)
    instalada = ate(lambda: "versionName=92.0.0" in shell(f"dumpsys package {PACOTE} | grep versionName"), 120)
    conferir("instala por cima", instalada, shell(f"dumpsys package {PACOTE} | grep versionName").strip())
    time.sleep(3)
    foto("instalado")
    conta = ler("sessao.json")
    abrir()
    conferir("abre a versão instalada", no_app(120))
    time.sleep(10)
    foto("versao-92")
    conferir("os dados continuaram e a versão leve antiga saiu", conta and not shell(f"ls {DADOS}/atualizacao/leve | grep 90").strip(),
             shell(f"ls {DADOS} {DADOS}/atualizacao/leve").replace("\n", " ")[:200])
    conferir("o APK baixado foi apagado", not shell(f"ls /data/data/{PACOTE}/cache/atualizacao 2>/dev/null").strip())


def main() -> int:
    FOTOS.mkdir(parents=True, exist_ok=True)
    SITE.mkdir(exist_ok=True)
    for arq in SAIDA.glob("*.zip"):
        (SITE / arq.name).write_bytes(arq.read_bytes())
    (SITE / "Aprova-android.apk").write_bytes((SAIDA / "Aprova-android.apk").read_bytes())

    class Site(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(SITE), **k)

        def log_message(self, f, *a):
            print("  site:", f % a, flush=True)

    srv = http.server.ThreadingHTTPServer(("0.0.0.0", 8123), Site)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    adb("root")
    time.sleep(3)
    adb("wait-for-device")
    shell("settings put global hide_error_dialogs 1")  # o emulador é lento: sem "o Pixel Launcher não responde" por cima do app
    ate(lambda: shell("getprop sys.boot_completed").strip() == "1", 120)
    time.sleep(20)
    adb("logcat", "-c")
    try:
        passos()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        conferir("o roteiro foi até o fim", False, traceback.format_exc()[-300:])
        foto("erro")
    (FOTOS / "aprova.log").write_text(ler("aprova.log"), encoding="utf-8")
    (FOTOS / "console.log").write_text(shell(f"cat /data/data/{PACOTE}/cache/console.log"), encoding="utf-8")
    (FOTOS / "logcat.txt").write_text(adb("logcat", "-d", espera=120), encoding="utf-8")
    print("\n--- aprova.log\n" + ler("aprova.log")[-6000:], flush=True)
    logcat = (FOTOS / "logcat.txt").read_text(encoding="utf-8")
    print("--- logcat\n" + "\n".join(x for x in logcat.splitlines() if re.search(r"FATAL|AndroidRuntime: (?!>>>>|Using|Leaving|Calling|Shutting)|jnius|Fatal signal|Traceback|ActivityTaskManager: (START|Force)", x))[-9000:], flush=True)
    ruins = [n for n, ok, _ in resultado if not ok]
    print(f"\n{len(resultado) - len(ruins)} de {len(resultado)} conferências passaram", flush=True)
    for n in ruins:
        print(f"::error title=Android::{n}", flush=True)
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
