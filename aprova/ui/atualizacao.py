"""Aviso de versão nova, janela de atualizar e reinício do app."""

from __future__ import annotations

import asyncio
import os
import platform
import subprocess
import sys
import time

import flet as ft

from .. import __version__, android, atualizar, config, convite
from . import comp
from .tema import FONTE_TITULO

INTERVALO = 3 * 3600  # procura versão nova a cada 3 horas com o app aberto (é um arquivinho de 1 KB)


def url_versao() -> str:
    return os.environ.get("APROVA_ATUALIZACAO_URL") or atualizar.URL_VERSAO


def disponivel(app) -> bool:
    """Só no app do computador. No navegador quem atualiza é o computador que serve o app; no app do celular,
    a versão nova vem pela loja (ou pelo APK novo do site)."""
    if not app.desktop:
        return False
    return not config.FIXTURES_DIR or bool(os.environ.get("APROVA_ATUALIZACAO_URL"))


# ---------------------------------------------------------------- app do celular (Android)
# Dois caminhos: a atualização leve (uns 2 MB, sozinha) quando a base do APK é a mesma, e o APK inteiro quando ela mudou.

# o APK de cada versão fica na página dela (o robô celular.yml põe lá uns 15 minutos depois da versão sair)
APK = "https://github.com/NatanaelSantz/aprova/releases/download/v{versao}/{arquivo}"
TAMANHO_APK = "uns 170 MB"
DE_NOVO = 15 * 60  # a atualização leve não baixou (internet ruim): tenta de novo em 15 minutos


def disponivel_celular(app) -> bool:
    """App instalado no Android: procura versão nova, baixa e entra nela."""
    if not app.celular or app.modo_web:
        return False
    return not config.FIXTURES_DIR or bool(os.environ.get("APROVA_ATUALIZACAO_URL"))


def base_apk() -> int:
    """Número da base do APK instalado (quem informa é o celular.py). 0 = APK antigo ou computador."""
    try:
        return int(os.environ.get("APROVA_BASE_CELULAR") or 0)
    except ValueError:
        return 0


def leve(app, info: dict | None) -> bool:
    """Esta versão entra pela atualização leve, sem baixar o APK?"""
    if not getattr(app, "celular", False) or not atualizar.leve_serve(info, base_apk()):
        return False
    return getattr(app, "_leve_nao_serve", None) != info["versao"]


def arquivo_apk(maquina: str | None = None) -> str:
    """O APK certo para o processador: o de 64 bits (celulares de hoje) ou o "antigo" (32 bits)."""
    m = (platform.machine() if maquina is None else maquina).lower()
    return "Aprova-android.apk" if "64" in m else "Aprova-android-antigo.apk"


def url_apk(versao: str, maquina: str | None = None) -> str:
    modelo = os.environ.get("APROVA_APK_URL") or APK  # testes: outro endereço
    return modelo.format(versao=versao, arquivo=arquivo_apk(maquina))


def apk_publicado(url: str, timeout: float = 10) -> bool:
    """O APK da versão já está na página dela? (logo depois da versão sair, ele ainda está sendo montado)"""
    import urllib.error
    import urllib.request

    class SemSeguir(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None  # o GitHub responde "está ali" (302 para o arquivo); não precisa ir até o arquivo

    try:
        pedido = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Aprova-atualizador"})
        with urllib.request.build_opener(SemSeguir).open(pedido, timeout=timeout) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        return e.code in (301, 302, 303, 307, 308)  # 404: o APK ainda está sendo montado
    except Exception:  # noqa: BLE001 - sem internet
        return False


def obrigatoria(info: dict | None) -> bool:
    """Quem mantém o app marcou que, abaixo de certa versão, o celular tem que atualizar para continuar."""
    minima = str((info or {}).get("celular_minima") or "")
    return bool(minima) and atualizar.mais_nova(minima, __version__)


async def verificar_celular(app, forcar: bool = False) -> dict | None:
    """Versão nova que já dá para pegar: a leve, ou o APK quando ele já está publicado."""
    info = await verificar(app, forcar)
    if not info or leve(app, info):
        return info
    url = url_apk(info["versao"])
    if not await app.em_segundo_plano(apk_publicado, url):
        app.atualizacao = None
        return None
    info = {**info, "apk": url}
    app.atualizacao = info
    return info


async def vigiar_celular(app) -> None:
    """No celular: ao abrir (e a cada 3 horas com o app aberto) procura versão nova.

    A leve baixa sozinha e entra ao reabrir; o APK inteiro só baixa quando a pessoa toca em Atualizar."""
    await asyncio.sleep(4)
    avisar_atualizado(app)
    await app.em_segundo_plano(atualizar.limpar_apks, android.pasta_apk(), __version__)
    primeira = True
    while True:
        info, espera = None, INTERVALO
        try:
            info = await verificar_celular(app, forcar=primeira)
            if leve(app, info) and app.atualizacao_pronta != info["versao"] and not await baixar_sozinho(app, info):
                if leve(app, info):
                    espera = DE_NOVO  # caiu a internet: tenta mais tarde, sem incomodar
                    info = info if obrigatoria(info) else None
                else:
                    info = await verificar_celular(app)  # não roda neste APK: vai pelo APK inteiro
        except atualizar.ErroAtualizacao:
            pass  # sem internet agora
        except Exception as e:  # noqa: BLE001
            config.registrar(f"atualização (celular): falhou ao verificar ({e!r})")
        primeira = False
        if info:
            # não interrompe uma prova nem o login: espera a pessoa sair deles
            while app.foco is not None or app.em_login:
                await asyncio.sleep(5)
            avisar_celular(app, info)
        await asyncio.sleep(espera)


def avisar_celular(app, info: dict) -> bool:
    """Avisa da versão nova, uma vez por versão a cada vez que o app abre (sempre, se for obrigatória).

    A leve, já baixada, só mostra uma faixa e o cartão no Início; o APK inteiro abre a janela."""
    if getattr(app, "_aviso_celular", None) == info["versao"] and not obrigatoria(info):
        return False
    app._aviso_celular = info["versao"]
    if app.secao == "inicio":
        try:
            app.recarregar_tela()  # o cartão "Nova versão" aparece no Início
        except Exception:  # noqa: BLE001
            pass
    if leve(app, info) and not obrigatoria(info):
        _faixa(app, f"A versão {info['versao']} já está no celular.", "Usar agora", lambda e: app.page.run_task(reiniciar, app))
    else:
        dialogo_atualizar(app, info)
    return True


class BaixaAPK:
    """O download do APK, que continua mesmo se a pessoa fechar a janela (o app só precisa ficar aberto)."""

    def __init__(self, versao: str, url: str):
        self.versao, self.url = versao, url
        self.feito = self.total = 0
        self.erro = ""
        self.rodando = False
        self.parar = False
        self.arquivo = atualizar.apk_baixado(android.pasta_apk(), versao)
        self._amostras: list[tuple[float, int]] = []

    def _progresso(self, feito: int, total: int) -> None:
        self.feito, self.total = feito, total
        agora = time.monotonic()
        if not self._amostras or agora - self._amostras[-1][0] >= 1:
            self._amostras = (self._amostras + [(agora, feito)])[-12:]  # velocidade dos últimos segundos

    def texto(self) -> str:
        mb = f"{self.feito / 1e6:.0f}" + (f" de {self.total / 1e6:.0f} MB" if self.total else " MB")
        if len(self._amostras) >= 3 and self.total:
            (t0, f0), (t1, f1) = self._amostras[0], self._amostras[-1]
            if f1 > f0:
                falta = (self.total - self.feito) * (t1 - t0) / (f1 - f0)
                mb += " · falta menos de 1 min" if falta < 55 else f" · faltam uns {round(falta / 60) or 1} min"
        return f"Baixando… {mb}"

    async def baixar(self, app) -> bool:
        if self.arquivo or self.rodando:
            return bool(self.arquivo)
        self.rodando, self.parar, self.erro = True, False, ""
        self._amostras = []
        try:
            self.arquivo = await app.em_segundo_plano(
                atualizar.baixar_apk, self.url, android.pasta_apk(), self.versao, self._progresso, lambda: self.parar
            )
        except atualizar.Cancelado:
            pass
        except atualizar.ErroAtualizacao as e:
            self.erro = str(e)
        except Exception as e:  # noqa: BLE001
            config.registrar(f"atualização: não baixou o APK ({e!r})")
            self.erro = "Não deu para baixar agora. Confira a internet e toque em Continuar."
        finally:
            self.rodando = False
        return bool(self.arquivo)


def _lista_notas(c: dict, notas: list[str]) -> ft.Control:
    return ft.Column(
        [ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=18, color=c["ok"]), ft.Text(n, size=14.5, color=c["texto"], expand=True)],
                spacing=8, vertical_alignment=ft.CrossAxisAlignment.START) for n in notas or ["Melhorias e correções."]],
        spacing=8,
    )


def _janela(app, titulo: str, corpo: list[ft.Control], acoes: list[ft.Control], forcada: bool = False, ao_sair=None) -> ft.AlertDialog:
    """Janela das atualizações. `forcada`: se fechar pelo Voltar do Android, ela abre de novo."""

    async def reabrir():
        await asyncio.sleep(0.3)
        app.page.show_dialog(dlg)

    def ao_fechar(e=None):
        if forcada:
            app.page.run_task(reabrir)
        elif ao_sair:
            ao_sair()

    dlg = ft.AlertDialog(
        modal=forcada,
        title=ft.Text(titulo, font_family=FONTE_TITULO, size=21),
        content=ft.Container(ft.Column(corpo, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                             width=min(480, (app.page.width or 520) - 48)),
        actions=acoes,
        scrollable=True,  # a janela rola só se não couber (uma coluna que rola ocuparia a tela toda)
        on_dismiss=ao_fechar,
    )
    return dlg


def _topo_janela(app, info: dict) -> ft.Control:
    if app.celular and obrigatoria(info):
        return comp.aviso("Esta versão é obrigatória: atualize para continuar usando o Aprova.", app.c, "alerta")
    return comp.apagado(f"Você está na {__version__}." + (f" A nova saiu em {info['data']}." if info.get("data") else ""), app.c, 13)


def dialogo_celular(app, info: dict) -> None:
    """Versão que precisa do APK inteiro: baixa dentro do app, com progresso, e abre a tela de instalar do Android.
    Os estudos ficam (o APK novo instala por cima do anterior)."""
    c = app.c
    forcada = obrigatoria(info)
    versao = info["versao"]
    url = info.get("apk") or url_apk(versao)
    baixa = getattr(app, "_baixa_apk", None)
    if baixa is None or baixa.versao != versao:
        baixa = app._baixa_apk = BaixaAPK(versao, url)
    aberta = {"sim": True}
    explica = comp.apagado("", c, 13.5)
    barra = ft.ProgressBar(value=0, color=c["tinta"], bgcolor=c["sup2"], border_radius=4)
    principal = ft.FilledButton("Baixar", icon=ft.Icons.DOWNLOAD)
    outra = ft.TextButton("Agora não")

    def fechar(e=None):
        aberta["sim"] = False
        app.page.pop_dialog()

    def pintar():
        barra.visible = baixa.rodando
        principal.visible = not baixa.rodando
        outra.visible = baixa.rodando or not forcada
        if baixa.rodando:
            barra.value = (baixa.feito / baixa.total) if baixa.total else None
            explica.value = baixa.texto() + "\nPode fechar esta janela e continuar estudando. Só não feche o app."
            outra.content, outra.on_click = "Parar", parar
            return
        outra.content, outra.on_click = "Agora não", fechar
        if baixa.arquivo:
            explica.value = ("Já baixou. Toque em Instalar e confirme em Atualizar. Na primeira vez, o Android pede para permitir que o "
                             "Aprova instale apps: ligue a chave e volte. Seus estudos continuam no celular.")
            principal.content, principal.icon, principal.on_click = "Instalar", ft.Icons.INSTALL_MOBILE, instalar
        else:
            explica.value = baixa.erro or aviso_tamanho
            principal.content = "Continuar" if baixa.erro or baixa.feito else "Baixar"
            principal.icon, principal.on_click = ft.Icons.DOWNLOAD, baixar

    def redesenhar():
        pintar()
        try:
            dlg.update()
        except Exception:  # noqa: BLE001 - a janela já fechou
            pass

    async def acompanhar():
        while aberta["sim"] and baixa.rodando:
            redesenhar()
            await asyncio.sleep(0.4)

    async def baixar(e=None):
        if not android.disponivel():  # não dá para instalar por aqui: do jeito antigo, pelo navegador
            await app.abrir_url(url)
            explica.value = "O download começou no navegador. Quando terminar, abra o arquivo baixado e toque em Instalar."
            dlg.update()
            return
        tarefa = asyncio.ensure_future(baixa.baixar(app))
        await asyncio.sleep(0.05)
        await acompanhar()
        pronto = await tarefa
        redesenhar()
        if pronto and aberta["sim"]:
            await instalar()
        elif pronto:
            while app.foco is not None:  # no meio de uma prova: avisa quando ela acabar
                await asyncio.sleep(5)
            _faixa(app, f"O Aprova {versao} já baixou.", "Instalar", lambda e: dialogo_celular(app, info))

    def parar(e=None):
        baixa.parar = True

    async def instalar(e=None):
        if not android.instalar(baixa.arquivo):  # aqui mesmo: o Android não gosta de chamadas de threads que somem
            await app.abrir_url(url)

    def ao_sair():
        aberta["sim"] = False

    aviso_tamanho = f"Esta versão mexe na base do app, então o download é maior: {TAMANHO_APK}. Depois é só confirmar a instalação. Seus estudos continuam no celular."
    if not baixa.arquivo and android.internet_do_chip():
        aviso_tamanho += " Você está nos dados móveis: se puder, espere um Wi-Fi."
    pintar()
    dlg = _janela(app, "Atualize o Aprova" if forcada else f"Versão nova: {versao}",
                  [_topo_janela(app, info), comp.texto("O que tem de novo", c, 15, peso=ft.FontWeight.W_700), _lista_notas(c, info.get("notas")), explica, barra],
                  [outra, principal], forcada, ao_sair)
    app.page.show_dialog(dlg)
    if baixa.rodando:
        app.page.run_task(acompanhar)


def ver_pronta(app) -> None:
    pronta = atualizar.pendente(config.DATA_DIR)
    if pronta and atualizar.mais_nova(str(pronta.get("versao") or ""), __version__):
        app.atualizacao_pronta = str(pronta["versao"])


async def verificar(app, forcar: bool = False) -> dict | None:
    """Procura versão nova. Lança atualizar.ErroAtualizacao se não der para consultar (sem internet)."""
    ver_pronta(app)
    agora = time.time()
    ultima = float(app.sessao.get("atualizacao_verificada_em") or 0)
    if not forcar and agora - ultima < INTERVALO:
        info = app.sessao.get("atualizacao_info") or None
    else:
        info = await app.em_segundo_plano(atualizar.verificar, __version__, url_versao(), 8, config.DATA_DIR)
        app.sessao.set("atualizacao_verificada_em", agora)
        app.sessao.set("atualizacao_info", info or {})
    if info and not atualizar.mais_nova(str(info.get("versao") or ""), __version__):
        info = None
    app.atualizacao = info
    return info


async def vigiar(app) -> None:
    """Roda em segundo plano enquanto o app está aberto."""
    await asyncio.sleep(3)
    avisar_atualizado(app)
    primeira = True
    while True:
        antes = (app.atualizacao or {}).get("versao")
        try:
            # ao abrir, sempre confere na hora (o iniciar.pyw já atualiza antes de abrir; aqui pega o resto)
            await verificar(app, forcar=primeira)
        except atualizar.ErroAtualizacao:
            pass  # sem internet agora: tenta de novo mais tarde
        except Exception as e:  # noqa: BLE001
            config.registrar(f"atualização: falhou ao verificar ({e!r})")
        primeira = False
        info = app.atualizacao
        if info and not app.atualizacao_pronta:
            # baixa sozinho em segundo plano: a versão nova entra ao reiniciar (ou na próxima vez que abrir)
            await baixar_sozinho(app, info)
        if app.atualizacao_pronta:
            notificar_pronta(app)
        elif info:
            notificar_versao(app, info)  # não deu para baixar agora: avisa para atualizar à mão
        novo = (info or {}).get("versao")
        if novo and novo != antes and app.foco is None and app.secao == "inicio" and not app.em_login:
            app.recarregar_tela()
        await asyncio.sleep(INTERVALO + 60)


def _preparador(app):
    """O celular guarda a versão nova numa pasta à parte; o computador prepara a troca dos arquivos."""
    return atualizar.preparar_leve if getattr(app, "celular", False) else atualizar.preparar


async def baixar_sozinho(app, info: dict) -> bool:
    """Baixa e prepara a versão nova sem perguntar (uns 2 MB). Ela entra quando o app reabrir."""
    if getattr(app, "_baixando_atualizacao", False):
        return False
    app._baixando_atualizacao = True
    try:
        versao = await app.em_segundo_plano(_preparador(app), info, config.DATA_DIR, __version__)
    except atualizar.NaoServeNesteCelular as e:
        app._leve_nao_serve = info["versao"]
        config.registrar(f"atualização leve: {info['versao']} precisa do APK ({e})")
        return False
    except Exception as e:  # noqa: BLE001 - sem internet, arquivo corrompido...: o aviso para atualizar à mão continua
        config.registrar(f"atualização: não baixou sozinho ({e!r})")
        return False
    finally:
        app._baixando_atualizacao = False
    app.atualizacao_pronta = versao
    return True


def notificar_pronta(app) -> bool:
    """A versão nova já foi baixada: avisa uma vez (notificação + faixa com "Reiniciar agora")."""
    versao = str(app.atualizacao_pronta or "")
    if not versao or app.sessao.get("atualizacao_pronta_avisada") == versao:
        return False
    app.sessao.set("atualizacao_pronta_avisada", versao)
    info = app.atualizacao or {}
    notas = info.get("notas") or []
    from .. import notificar

    notificar.mostrar(
        f"Aprova {versao} pronto para usar",
        (notas[0] + ". " if notas else "") + "Clique para reiniciar agora (ou ele entra na próxima vez que você abrir).",
        link="aprova://atualizar",
        botao="Reiniciar agora",
    )
    _faixa(app, f"A versão {versao} do Aprova já foi baixada.", "Reiniciar agora", lambda e: app.page.run_task(reiniciar, app))
    return True


def notificar_versao(app, info: dict) -> bool:
    """Avisa da versão nova uma vez: notificação do sistema (clicar leva para a atualização) e faixa no app.

    Devolve True se avisou agora (False se esta versão já tinha sido avisada)."""
    versao = str(info.get("versao") or "")
    if not versao or app.sessao.get("atualizacao_avisada") == versao:
        return False
    app.sessao.set("atualizacao_avisada", versao)
    notas = info.get("notas") or []
    from .. import notificar

    notificar.mostrar(
        f"Nova versão do Aprova: {versao}",
        (notas[0] if notas else "Melhorias e correções.") + " Clique para atualizar.",
        link="aprova://atualizar",
        botao="Atualizar agora",
    )
    _faixa(app, f"Nova versão do Aprova: {versao}", "Atualizar", lambda e: dialogo_atualizar(app, info))
    return True


def _faixa(app, texto: str, acao: str, ao_clicar) -> None:
    """Aviso na parte de baixo da tela, em qualquer tela do app (não só no Início)."""
    try:
        app.page.show_dialog(
            ft.SnackBar(
                ft.Text(texto),
                action=acao,
                on_action=ao_clicar,
                duration=ft.Duration(seconds=12),
                show_close_icon=True,
            )
        )
    except Exception:  # noqa: BLE001
        app.msg(texto)


async def abrir_pela_notificacao(app) -> None:
    """Clicou na notificação: mostra a versão nova (ou pede para reiniciar, se já baixou)."""
    if app.atualizacao_pronta:
        _faixa(app, f"A versão {app.atualizacao_pronta} já foi baixada.", "Reiniciar agora", lambda e: app.page.run_task(reiniciar, app))
        return
    info = app.atualizacao
    if not info:
        try:
            info = await (verificar_celular(app, forcar=True) if app.celular else verificar(app, forcar=True))
        except atualizar.ErroAtualizacao as ex:
            app.msg(str(ex))
            return
    if info:
        dialogo_atualizar(app, info)
    else:
        app.msg(f"Você já está na versão mais nova ({__version__}).")


def avisar_atualizado(app) -> None:
    """Primeira abertura depois de atualizar: conta o que mudou (uma vez)."""
    ultima = atualizar.ultima(config.DATA_DIR)
    if ultima.get("voltou") and app.sessao.get("volta_anunciada") != ultima.get("quando_voltou"):
        # a versão nova não abriu neste computador e o app voltou sozinho para a anterior
        app.sessao.set("volta_anunciada", ultima.get("quando_voltou"))
        app.sessao.set("versao_anunciada", __version__)
        aparelho = "celular" if getattr(app, "celular", False) else "computador"
        _faixa(app, f"A versão {ultima.get('versao')} não abriu direito no seu {aparelho}, então o Aprova voltou para a {__version__}. "
                    "Seus estudos estão intactos e a próxima versão chega sozinha.", "OK", lambda e: None)
        return
    if app.sessao.get("versao_anunciada") == __version__:
        return
    anterior = app.sessao.get("versao_anunciada")
    app.sessao.set("versao_anunciada", __version__)
    if not anterior and str(ultima.get("versao")) != __version__:
        return  # primeira vez com o app (ou instalado à mão): nada a anunciar
    info = app.sessao.get("atualizacao_info") or {}
    notas = info.get("notas") if str(info.get("versao")) == __version__ else None
    texto = f"Aprova atualizado para a versão {__version__}."
    if notas and getattr(app, "celular", False):
        _faixa(app, texto, "Ver novidades", lambda e: dialogo_novidades(app, notas))
        return
    if notas:
        texto += " Novidade: " + notas[0]
    _faixa(app, texto, "OK", lambda e: None)


def dialogo_novidades(app, notas: list[str]) -> None:
    """O que mudou na versão que acabou de entrar."""
    dlg = _janela(app, f"Novidades da {__version__}", [_lista_notas(app.c, notas)],
                  [ft.FilledButton("Entendi", on_click=lambda e: app.page.pop_dialog())])
    app.page.show_dialog(dlg)


def cartao_inicio(app) -> list[ft.Control]:
    """Cartão no Início: versão nova disponível ou já baixada esperando reiniciar."""
    c = app.c
    if app.atualizacao_pronta:
        icone, titulo, texto = ft.Icons.RESTART_ALT, f"Versão {app.atualizacao_pronta} pronta", "Reinicie o Aprova para começar a usar. Leva poucos segundos."
        if app.celular:
            texto = "Já está no celular. Entra sozinha na próxima vez que o app abrir, ou agora se você quiser."
        botao = comp.botao("Reiniciar agora", lambda e: app.page.run_task(reiniciar, app), ft.Icons.RESTART_ALT)
    elif app.atualizacao:
        info = app.atualizacao
        notas = info.get("notas") or []
        icone, titulo = ft.Icons.SYSTEM_UPDATE_ALT, f"Nova versão do Aprova: {info['versao']}"
        texto = notas[0] if notas else "Melhorias e correções."
        if len(notas) > 1:
            texto += f" (e mais {len(notas) - 1} novidade{'s' if len(notas) > 2 else ''})"
        botao = comp.botao("Atualizar", lambda e: dialogo_atualizar(app, info), ft.Icons.SYSTEM_UPDATE_ALT)
    else:
        return []
    corpo = ft.Column([ft.Text(titulo, size=16, weight=ft.FontWeight.W_700, color=c["texto"]), comp.apagado(texto, c, 14)], spacing=2, expand=True)
    linha = (
        ft.Row([ft.Icon(icone, color=c["ok"], size=26), corpo, botao], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        if app.largo
        else ft.Column([ft.Row([ft.Icon(icone, color=c["ok"], size=26), corpo], spacing=12), botao], spacing=10)
    )
    return [ft.Container(linha, bgcolor=c["ok_suave"], border_radius=14, padding=ft.Padding.only(left=18, right=12, top=12, bottom=12))]


def secao_ajustes(app, secao) -> ft.Control:
    """Bloco "Atualizações" dos Ajustes."""
    c = app.c
    status = comp.apagado("", c, 14)
    acoes = ft.Row(spacing=10, wrap=True, run_spacing=8)

    def desenhar():
        ultima = float(app.sessao.get("atualizacao_verificada_em") or 0)
        quando = time.strftime("%d/%m às %H:%M", time.localtime(ultima)) if ultima else ""
        if app.atualizacao_pronta:
            status.value = f"A versão {app.atualizacao_pronta} já foi baixada. Reinicie o Aprova para usar." + (
                " Se preferir, ela entra sozinha na próxima vez que o app abrir." if app.celular else "")
            acoes.controls = [comp.botao("Reiniciar agora", lambda e: app.page.run_task(reiniciar, app), ft.Icons.RESTART_ALT)]
        elif app.atualizacao:
            status.value = f"Tem versão nova: {app.atualizacao['versao']}."
            acoes.controls = [comp.botao("Ver novidades e atualizar", lambda e: dialogo_atualizar(app, app.atualizacao), ft.Icons.SYSTEM_UPDATE_ALT)]
        else:
            status.value = "Você está na versão mais nova." + (f" Última verificação: {quando}." if quando else "")
            acoes.controls = [comp.botao_contorno("Procurar atualização", procurar, ft.Icons.REFRESH)]

    async def procurar(e=None):
        acoes.controls = [comp.carregando("Procurando…", c)]
        acoes.update()
        try:
            info = await (verificar_celular(app, forcar=True) if app.celular else verificar(app, forcar=True))
        except atualizar.ErroAtualizacao as ex:
            desenhar()
            status.value = str(ex)
            app.page.update()
            return
        desenhar()
        app.page.update()
        if info:
            dialogo_atualizar(app, info)
        else:
            comp.mensagem(app.page, f"Você já está na versão mais nova ({__version__}).")

    desenhar()
    return secao._secao(
        "Atualizações",
        f"Você usa o Aprova {__version__}. O app procura versão nova sozinho e avisa no Início. Seus estudos, contas e PDFs marcados continuam como estão.",
        status,
        acoes,
    )


def dialogo_atualizar(app, info: dict) -> None:
    if app.celular and not leve(app, info):
        dialogo_celular(app, info)
        return
    c = app.c
    forcada = app.celular and obrigatoria(info)
    barra = ft.ProgressBar(value=0, color=c["tinta"], bgcolor=c["sup2"], visible=False, border_radius=4)
    estado = comp.apagado("Baixa uns 2 MB. " + ("Seus estudos continuam no celular." if app.celular else "Seus estudos, contas e PDFs marcados não mudam."), c, 13)
    agora_nao = ft.TextButton("Agora não", on_click=lambda e: app.page.pop_dialog(), visible=not forcada)
    atualizar_bt = ft.FilledButton("Atualizar", icon=ft.Icons.DOWNLOAD)
    dlg = _janela(app, "Atualize o Aprova" if forcada else f"Atualizar para a versão {info['versao']}",
                  [_topo_janela(app, info), comp.texto("O que tem de novo", c, 15, peso=ft.FontWeight.W_700), _lista_notas(c, info.get("notas")), barra, estado],
                  [agora_nao, atualizar_bt], forcada)

    async def baixar(e=None):
        progresso = {"feito": 0, "total": 0}
        atualizar_bt.disabled = agora_nao.disabled = True
        barra.visible = True
        barra.value = None
        estado.value = "Baixando…"
        dlg.update()

        def cb(feito, total):
            progresso["feito"], progresso["total"] = feito, total

        tarefa = asyncio.ensure_future(app.em_segundo_plano(_preparador(app), info, config.DATA_DIR, __version__, cb))
        while not tarefa.done():
            f, t = progresso["feito"], progresso["total"]
            barra.value = (f / t) if t else None
            estado.value = f"Baixando… {f / 1e6:.1f} MB" + (f" de {t / 1e6:.1f} MB" if t else "")
            try:
                dlg.update()
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(0.25)
        try:
            versao = tarefa.result()
        except atualizar.NaoServeNesteCelular:
            app._leve_nao_serve = info["versao"]
            app.page.pop_dialog()
            dialogo_celular(app, info)
            return
        except atualizar.ErroAtualizacao as ex:
            falhou(str(ex))
            return
        except Exception as ex:  # noqa: BLE001
            config.registrar(f"atualização: falhou ao baixar ({ex!r})")
            falhou("Não deu para baixar a atualização agora. Confira a internet e tente de novo.")
            return
        app.atualizacao_pronta = versao
        barra.value = 1
        ja_baixou(versao)
        dlg.update()

    def ja_baixou(versao: str):
        estado.value = f"Pronto! A versão {versao} entra quando o Aprova reiniciar."
        agora_nao.disabled = atualizar_bt.disabled = False
        agora_nao.content, agora_nao.on_click = "Depois", depois
        atualizar_bt.content, atualizar_bt.icon = "Reiniciar agora", ft.Icons.RESTART_ALT
        atualizar_bt.on_click = lambda e: app.page.run_task(reiniciar, app)

    def falhou(texto: str):
        barra.visible = False
        estado.value = texto
        atualizar_bt.disabled = agora_nao.disabled = False
        atualizar_bt.content = "Tentar de novo"
        dlg.update()

    def depois(e=None):
        app.page.pop_dialog()
        comp.mensagem(app.page, "A versão nova entra na próxima vez que você abrir o Aprova.")
        if app.foco is None and app.secao in ("inicio", "ajustes"):
            app.recarregar_tela()

    atualizar_bt.on_click = baixar
    if app.atualizacao_pronta == info["versao"]:
        ja_baixou(info["versao"])
    app.page.show_dialog(dlg)


async def reiniciar(app) -> None:
    """Fecha o app e abre de novo pelo iniciar.pyw, que aplica a versão baixada antes de abrir."""
    if config.FIXTURES_DIR:
        comp.mensagem(app.page, "(modo de teste: o app não reinicia)")
        return
    if app.celular:
        if not android.reiniciar():  # só volta se não deu certo
            comp.mensagem(app.page, "Feche o Aprova (tire ele dos apps recentes) e abra de novo para usar a versão nova.")
        return
    lancador = config.RAIZ / "iniciar.pyw"
    env = {k: v for k, v in os.environ.items() if k != "APROVA_ABERTURA_PID"}
    try:
        if sys.platform == "win32":
            flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            subprocess.Popen([sys.executable, str(lancador)], cwd=str(config.RAIZ), env=env, creationflags=flags, close_fds=True)
        else:
            subprocess.Popen([sys.executable, str(lancador)], cwd=str(config.RAIZ), env=env, start_new_session=True)
    except OSError as e:
        config.registrar(f"atualização: não reabriu ({e!r})")
        comp.mensagem(app.page, "Feche e abra o Aprova para usar a versão nova.")
        return
    convite.parar_vivo()
    try:
        await app.page.window.destroy()
    except Exception:  # noqa: BLE001
        os._exit(0)
