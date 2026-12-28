"""Aprova — estudo para concursos públicos.

Uso:
    python main.py                 abre o app no computador
    python main.py --web           abre no navegador (e libera o acesso pelo celular)
    python main.py aprova://grupo/CODIGO   abre (ou leva ao app já aberto) um convite de grupo
    python main.py aprova://atualizar      abre (ou traz para a frente) o app com a atualização
"""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from aprova import certificados  # noqa: E402

certificados.confiar_no_sistema()  # HTTPS verificado pelo sistema, como no navegador (antes do Flet baixar a janela)

import flet as ft  # noqa: E402

from aprova import config, convite, plataforma  # noqa: E402
from aprova.ui.app import App  # noqa: E402


def _fechar_abertura() -> None:
    """Fecha a telinha "Abrindo o Aprova…" (aberta pelo iniciar.pyw)."""
    pid = os.environ.pop("APROVA_ABERTURA_PID", "")
    if pid.isdigit():
        import signal

        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError:
            pass


def _tela_trancada(page: ft.Page) -> None:
    page.title = "Aprova"
    page.bgcolor = "#F4F6FA"
    page.vertical_alignment = ft.MainAxisAlignment.CENTER
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.add(
        ft.Container(
            ft.Column(
                [
                    ft.Icon(ft.Icons.LOCK_OUTLINE, size=48, color="#2340A8"),
                    ft.Text("Abra pelo QR code", size=24, weight=ft.FontWeight.W_700, color="#141C33"),
                    ft.Text(
                        "Este endereço precisa do código de acesso. No computador, abra o Aprova em Ajustes → Usar no celular "
                        "e aponte a câmera para o QR code (ou digite o endereço inteiro).",
                        size=16,
                        color="#586179",
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=12,
            ),
            width=420,
            padding=24,
        )
    )


def _voltar_versao_anterior(detalhe: str) -> bool:
    """O app não montou logo depois de uma atualização: volta para a versão anterior e abre ela."""
    from aprova import atualizar

    try:
        if not atualizar.em_teste(config.DATA_DIR):
            return False
        versao = atualizar.ultima(config.DATA_DIR).get("versao")
        de = atualizar.voltar(RAIZ, config.DATA_DIR)
        if not de:
            return False
        config.registrar(f"atualização: a versão {versao} não abriu; voltou para a {de}.\n{detalhe}")
        sem_janela = 0x08000000 if sys.platform == "win32" else 0
        subprocess.Popen([sys.executable, str(RAIZ / "iniciar.pyw")], cwd=str(RAIZ), creationflags=sem_janela)
        return True
    except Exception:  # noqa: BLE001 - se nem isso der, mostra o erro de sempre
        config.registrar("atualização: não conseguiu voltar para a versão anterior\n" + traceback.format_exc())
        return False


async def _confirmar_versao() -> None:
    """A janela apareceu e o app seguiu de pé: a versão nova (se acabou de chegar) fica."""
    await asyncio.sleep(5)
    from aprova import atualizar

    atualizar.confirmar(config.DATA_DIR)


def principal(modo_web: bool):
    async def main(page: ft.Page):
        if modo_web:
            from aprova import rede

            if not rede.acesso_liberado(page.client_ip, page.route, os.environ.get(rede.CHAVE_ENV, "")):
                _tela_trancada(page)
                return
        voltou = False
        try:
            App(page, modo_web=modo_web).iniciar()
        except Exception:
            voltou = not modo_web and _voltar_versao_anterior(traceback.format_exc())
            if not voltou:
                raise
        finally:
            if not modo_web and not voltou:
                # a janela nasce escondida (sem a tela preta do Flet) e aparece já com o app desenhado
                try:
                    await page.window.center()
                except Exception:  # noqa: BLE001
                    pass
                page.window.visible = True
                page.update()
                _fechar_abertura()
                if not os.environ.get("APROVA_JANELA") and not os.environ.get("APROVA_SEM_MAXIMIZAR"):
                    # tela cheia só depois que a janela já está à vista (como clicar no botão de maximizar)
                    try:
                        page.window.maximized = True
                        page.update()
                    except Exception:  # noqa: BLE001
                        pass
                try:
                    await page.window.to_front()
                except Exception:  # noqa: BLE001
                    pass
        if voltou:
            _fechar_abertura()
            await page.window.destroy()
        elif not modo_web:
            page.run_task(_confirmar_versao)

    return main


def principal_celular():
    """App instalado no Android ou no iPhone: sem janela para arrumar e sem servidor na rede de casa."""

    async def main(page: ft.Page):
        from aprova import android, atualizar

        if os.environ.get("APROVA_SIMULAR_CELULAR") and os.environ.get("APROVA_JANELA"):  # testes no computador
            page.window.width, page.window.height = (int(x) for x in os.environ["APROVA_JANELA"].split("x"))
            page.window.left = page.window.top = 0
        if atualizar.reabrir_para_entrar(config.DATA_DIR):
            # o Android guardou o app velho na memória e a versão nova já está baixada: entra nela antes de desenhar
            android.reiniciar()
        try:
            App(page).iniciar()
        except Exception:
            if plataforma.ANDROID and atualizar.em_teste(config.DATA_DIR) and atualizar.ultima(config.DATA_DIR).get("leve"):
                config.registrar("atualização leve: o app não montou; voltando\n" + traceback.format_exc())
                atualizar.recuar_leve(config.DATA_DIR)
                android.reiniciar()
            raise
        page.run_task(_confirmar_versao)

    return main


def run():
    if plataforma.CELULAR:
        # empacotado com `flet build apk` / `flet build ipa`: não há linha de comando nem outro Aprova aberto
        config.garantir_pastas()
        ft.run(principal_celular(), assets_dir="assets")
        return
    p = argparse.ArgumentParser(description="Aprova — estudo para concursos públicos")
    p.add_argument("--web", action="store_true", help="servir pelo navegador (computador e celular na mesma rede)")
    p.add_argument("--porta", type=int, default=8550)
    p.add_argument("--sem-navegador", action="store_true", help="no modo web, não abre o navegador do computador")
    p.add_argument("link", nargs="?", default="", help="convite de grupo (aprova://grupo/CODIGO ou o link da página)")
    args = p.parse_args()
    config.garantir_pastas()
    codigo = convite.extrair_codigo(args.link)
    acao = convite.acao_do_link(args.link)
    if acao:
        convite.guardar_acao(acao)  # clique na notificação de versão nova
    elif codigo:
        convite.guardar_pendente(codigo, "link")
    if acao or codigo:
        if not args.web and convite.outro_app_aberto():
            # o Aprova já está aberto: ele pega o convite e vem para a frente
            _fechar_abertura()
            return
    assets = str(config.ASSETS_DIR)
    if args.web:
        from aprova import rede

        if args.sem_navegador:
            os.environ["FLET_FORCE_WEB_SERVER"] = "1"
        # sem este código no endereço, só este computador abre (ninguém mais no Wi-Fi)
        chave = os.environ.get(rede.CHAVE_ENV) or rede.nova_chave()
        os.environ[rede.CHAVE_ENV] = chave
        print(f"\nAprova no navegador: http://localhost:{args.porta}")
        print(f"No celular (mesmo Wi-Fi): {rede.endereco_celular(args.porta, chave)}\n")
        ft.run(principal(True), view=ft.AppView.WEB_BROWSER, host="0.0.0.0", port=args.porta, assets_dir=assets)
    else:
        try:
            ft.run(principal(False), view=ft.AppView.FLET_APP_HIDDEN, assets_dir=assets)
        finally:
            convite.parar_vivo()


if __name__ == "__main__":
    run()
