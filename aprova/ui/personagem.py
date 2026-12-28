"""Personagem e foto de perfil na tela.

- criador de personagem estilo RPG (pele, cabelo, olhos, roupa, acessório, item e cenário) ou foto;
- o "lobby": o boneco animado no cenário (respira, pisca, acena e pula);
- o busto redondo nas listas (grupos, mensagens, ranking), com a foto quando a pessoa escolheu foto;
- a sala da turma: os bonecos de todo mundo do grupo lado a lado, cada um com o seu gesto.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import flet as ft

from .. import avatar as av
from .. import config, conquistas
from .. import falas
from ..ranking import ErroRanking
from . import comp
from .tema import FONTE_TITULO

ARQ_FOTO = "avatar-foto.webp"
_CACHE: dict = {}
_FOTOS: dict[tuple[str, int], bytes | None] = {}  # fotos de outras pessoas já baixadas (uid, versão)


def _guardado(chave, fazer):
    if chave not in _CACHE:
        if len(_CACHE) > 900:
            _CACHE.clear()
        _CACHE[chave] = fazer()
    return _CACHE[chave]


def img_lobby(cfg: dict, anim: str = "lobby", escala: int = 2, largura: int = 64) -> bytes:
    """Boneco no cenário: (2 x largura x escala) por (80 x escala) pixels."""
    return _guardado(("lobby", av.chave_cache(cfg, anim, escala, largura)), lambda: av.animacao(cfg, anim, escala, largura=largura))


def img_sozinho(cfg: dict, anim: str = "parado", escala: int = 1) -> bytes:
    """Boneco sem cenário: 64 x 80 por escala."""
    return _guardado(("so", av.chave_cache(cfg, anim, escala)), lambda: av.animacao(cfg, anim, escala, cenario=False))


def img_rosto(cfg: dict, escala: int = 1) -> bytes:
    """Busto: 40 x 40 por escala."""
    return _guardado(("rosto", av.chave_cache(cfg, escala)), lambda: av.rosto(cfg, escala))


def img_membro(cfg: dict, semente: str, escala: int = 1) -> bytes:
    return _guardado(("membro", av.chave_cache(cfg, semente, escala)), lambda: av.membro(cfg, semente, escala))


def img_miniatura(cfg: dict, chave: str, valor: str) -> bytes:
    """Miniatura de uma opção do criador, com o boneco da pessoa: 80 x 80."""
    return _guardado(("mini", av.chave_cache({**cfg, chave: valor}, chave)), lambda: av.miniatura(cfg, chave, valor))


def img_cenario(nome: str, largura: int, escala: int) -> bytes:
    return _guardado(("cena", nome, largura, escala), lambda: av.cenario_png(nome, largura, escala, quadros=4))


VAZIA = bytes.fromhex(  # PNG transparente de 1 x 1: o lugar da miniatura enquanto ela é desenhada
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360606060000000050001a5f645400000000049454e44ae426082")


def _pixel(dados: bytes, largura: float, altura: float, ajuste=ft.BoxFit.NONE, **kw) -> ft.Image:
    """Imagem de pixel art: sem borrar e sem piscar quando troca."""
    return ft.Image(src=dados, width=largura, height=altura, fit=ajuste, filter_quality=ft.FilterQuality.NONE, gapless_playback=True, **kw)


# ---------------------------------------------------------------------- o meu personagem

def meu(app) -> dict:
    return av.validar(app.aj.get("avatar"))


def tenho_personagem(app) -> bool:
    return av.tem_personagem(app.aj.get("avatar"))


def minha_foto(app) -> bytes | None:
    try:
        caminho = Path(app.pasta_conta) / ARQ_FOTO
        return caminho.read_bytes() if caminho.exists() else None
    except OSError:
        return None


async def salvar_meu(app, cfg: dict, foto: bytes | None = None, apagar_foto: bool = False) -> dict:
    """Guarda neste computador e, se a pessoa está numa conta, manda para a turma ver."""
    cfg = av.validar(cfg)
    cfg["t"] = av.agora()
    pasta = Path(app.pasta_conta)
    try:
        if foto:
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / ARQ_FOTO).write_bytes(foto)
            cfg["foto"] = av.agora()
        elif apagar_foto:
            (pasta / ARQ_FOTO).unlink(missing_ok=True)
            cfg["foto"], cfg["usar_foto"] = 0, False
    except OSError as e:
        config.registrar(f"avatar: não salvou a foto ({e!r})")
    cfg = av.validar(cfg)
    app.aj.set("avatar", cfg)
    if app.ranking.configurado and app.ranking.logado:
        try:
            if foto:
                await app.em_segundo_plano(app.ranking.enviar_foto, foto)
            elif apagar_foto:
                await app.em_segundo_plano(app.ranking.apagar_foto)
            await app.em_segundo_plano(app.ranking.salvar_avatar, cfg)
            app.aj.set("avatar_enviado", cfg["t"])
        except ErroRanking as e:
            app.msg(f"Salvo neste {comp.aparelho()}. A turma ainda não vê: {e}")
    return cfg


async def sincronizar(app) -> None:
    """Depois de entrar: fica com o personagem mais novo (deste computador ou do servidor)."""
    r = app.ranking
    if not (r.configurado and r.logado):
        return
    try:
        perfil = await app.em_segundo_plano(r.perfil)
    except ErroRanking:
        return
    servidor = av.validar((perfil or {}).get("avatar"))
    local = meu(app)
    try:
        if servidor["t"] > local["t"]:
            if servidor["foto"] and servidor["foto"] != local["foto"]:
                dados = await app.em_segundo_plano(r.baixar_foto, r.usuario_id, servidor["foto"])
                if dados:
                    (Path(app.pasta_conta) / ARQ_FOTO).write_bytes(dados)
                else:
                    servidor["usar_foto"] = False
            app.aj.set("avatar", servidor)
            app.aj.set("avatar_enviado", servidor["t"])
            app.recarregar_tela()
        elif local["t"] > servidor["t"] and app.aj.get("avatar_enviado") != local["t"]:
            foto = minha_foto(app) if local["foto"] else None
            if foto:
                await app.em_segundo_plano(r.enviar_foto, foto)
            await app.em_segundo_plano(r.salvar_avatar, local)
            app.aj.set("avatar_enviado", local["t"])
    except (ErroRanking, OSError) as e:
        config.registrar(f"avatar: não sincronizou ({e})")


# ---------------------------------------------------------------------- busto redondo (listas)

def _iniciais(nome: str, tamanho: float) -> ft.Control:
    from .grupos import avatar as bolinha

    return bolinha(nome or "?", tamanho)


def _circulo(conteudo: ft.Control, tamanho: float, fundo: str, tooltip: str | None = None) -> ft.Container:
    return ft.Container(conteudo, width=tamanho, height=tamanho, border_radius=tamanho / 2, bgcolor=fundo, alignment=ft.Alignment.CENTER,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS, tooltip=tooltip)


def _busto_personagem(cfg: dict, tamanho: float) -> ft.Control:
    escala = max(1, round(tamanho / 34))
    return _circulo(_pixel(img_rosto(cfg, escala), tamanho, tamanho), tamanho, av.cor_fundo(cfg))


def _busto_foto(dados: bytes, tamanho: float) -> ft.Control:
    return _circulo(ft.Image(src=dados, width=tamanho, height=tamanho, fit=ft.BoxFit.COVER, gapless_playback=True), tamanho, "#DDE2EE")


def busto(app, cfg, nome: str, tamanho: float = 36, usuario_id: str | None = None) -> ft.Control:
    """Foto, personagem ou a inicial do nome, nessa ordem. cfg é o avatar que veio do servidor (pode ser None)."""
    if usuario_id and usuario_id == app.ranking.usuario_id:
        return meu_busto(app, tamanho) or _iniciais(nome, tamanho)
    cfg = av.validar(cfg) if isinstance(cfg, dict) else None
    if cfg and cfg["usar_foto"] and cfg["foto"] and usuario_id:
        chave = (usuario_id, cfg["foto"])
        if _FOTOS.get(chave):
            return _busto_foto(_FOTOS[chave], tamanho)
        reserva = _busto_personagem(cfg, tamanho) if av.tem_personagem(cfg) else _iniciais(nome, tamanho)
        caixa = ft.Container(reserva, width=tamanho, height=tamanho)
        if chave not in _FOTOS:
            _FOTOS[chave] = None
            app.page.run_task(_baixar_foto, app, caixa, usuario_id, cfg["foto"], tamanho)
        return caixa
    if cfg and av.tem_personagem(cfg):
        return _busto_personagem(cfg, tamanho)
    return _iniciais(nome, tamanho)


async def _baixar_foto(app, caixa: ft.Container, usuario_id: str, versao: int, tamanho: float) -> None:
    try:
        dados = await app.em_segundo_plano(app.ranking.baixar_foto, usuario_id, versao)
    except ErroRanking:
        dados = None
    _FOTOS[(usuario_id, versao)] = dados
    if dados:
        caixa.content = _busto_foto(dados, tamanho)
        try:
            caixa.update()
        except Exception:  # noqa: BLE001 - a tela já mudou
            pass


def meu_busto(app, tamanho: float = 38) -> ft.Control | None:
    cfg = meu(app)
    if cfg["usar_foto"]:
        foto = minha_foto(app)
        if foto:
            return _busto_foto(foto, tamanho)
    if av.tem_personagem(cfg):
        return _busto_personagem(cfg, tamanho)
    return None


# ---------------------------------------------------------------------- lobby (boneco no cenário)

def lobby(cfg: dict, largura: float, anim: str = "lobby", raio: int = 14, cena: int = 64) -> ft.Container:
    """cena = largura do cenário (64 = inteiro; menos = só o pedaço do meio)."""
    escala = max(1, min(4, int(largura // (2 * cena))))
    w, h = 2 * cena * escala, 80 * escala
    return ft.Container(_pixel(img_lobby(cfg, anim, escala, cena), w, h), border_radius=raio, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, width=w, height=h)


def cartao_inicio(app) -> ft.Control:
    """No Início: o seu boneco no cenário, ou o convite para criar um."""
    c = app.c
    if tenho_personagem(app):
        cfg = meu(app)
        quadro = lobby(cfg, 192, raio=12, cena=48)
        app._img_inicio = quadro.content  # para o boneco fazer o gesto da fala (acenar, pular, dançar)
        app._img_inicio_sozinho = False
        return ft.Container(
            quadro,
            on_click=lambda e: abrir_criador(app),
            tooltip="Seu personagem · clique para mudar",
            border_radius=12,
            ink=True,
        )
    exemplo = av.sortear(app.ranking.usuario_id or "visitante-aprova")
    return ft.Container(
        ft.Row(
            [
                _pixel(img_sozinho(exemplo, "aceno", 1), 64, 80),
                ft.Column(
                    [
                        ft.Text("Crie o seu personagem", size=14.5, weight=ft.FontWeight.W_700, color=c["texto"]),
                        comp.apagado("Um bonequinho estilo RPG que aparece para a sua turma.", c, 12.5),
                    ],
                    spacing=2,
                    width=170,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        on_click=lambda e: abrir_criador(app),
        ink=True,
        padding=ft.Padding.only(left=6, right=14, top=6, bottom=6),
        border_radius=14,
        bgcolor=c["sup"],
        border=ft.Border.all(1, c["borda"]),
    )


def comemoracao(app, pct: float) -> ft.Control | None:
    """No resultado do simulado: o seu boneco comemora (ou acena dando força)."""
    if not tenho_personagem(app):
        return None
    anim = "danca" if pct >= 0.9 else "pulo" if pct >= 0.7 else "aceno"  # mandou muito bem: ele dança
    dica = "Mandou muito bem!" if pct >= 0.9 else "Boa!" if pct >= 0.7 else "Bora pra próxima!"
    return _pixel(img_sozinho(meu(app), anim, 2), 128, 160, tooltip=dica)


# ---------------------------------------------------------------------- falas (o boneco conversa no Início)

def minhas_falas(app) -> dict:
    return falas.validar(app.aj.get("falas"))


def contexto_falas(app) -> dict:
    """O que o boneco sabe do seu dia: hora, revisão esperando, meta de hoje e sequência."""
    from datetime import datetime

    from . import metas

    ctx: dict = {"hora": datetime.now().hour}
    try:
        ctx["revisao"] = app.db.revisao_resumo()["pendentes"]
        r = metas.resumo(app)
        hoje = next(x for x in r["semana"] if x["hoje"])
        ctx.update(meta_hoje=hoje["meta"], feito_hoje=hoje["segundos"], sequencia=r["sequencia"])
    except Exception:  # noqa: BLE001 - sem esses dados, ele só não comenta o dia
        pass
    from . import meu_concurso

    dias = meu_concurso.dias_para_a_prova(app)
    if dias is not None:
        ctx.update(dias_prova=dias, concurso=meu_concurso.dados(app)["nome"])
    from . import recomendados

    quem = recomendados.quem_recomendou(app)
    if quem:
        ctx["recomendado"] = quem
    return ctx


async def comemorar_conquistas(app) -> None:
    """Avisa as conquistas que acabaram de sair (uma de cada vez) e o boneco do Início pula."""
    try:
        recentes = await app.em_segundo_plano(conquistas.novas, app.db, app.aj)
    except Exception:  # noqa: BLE001
        return
    for cq in recentes:
        app.msg(f"Conquista: {cq.nome}! Você destravou {cq.premio} para o personagem (toque no boneco → Conquistas).")
        gesto_no_inicio(app, "pulo")
        await asyncio.sleep(3.8)


def gesto_no_inicio(app, nome: str) -> None:
    """O boneco do Início faz um gesto (e depois volta ao normal).
    No computador é o boneco no cenário; no celular, o boneco da barra de cima."""
    img = getattr(app, "_img_inicio", None)
    if img is None or nome not in dict(av.GESTOS):
        return
    cfg = meu(app)
    no_cenario = not getattr(app, "_img_inicio_sozinho", False)

    def quadro(anim: str) -> bytes:
        return img_lobby(cfg, anim, 2, 48) if no_cenario else img_sozinho(cfg, anim, 2)

    async def fazer():
        try:
            img.src = quadro(nome)
            img.update()
            await asyncio.sleep(av.duracao(nome))
            img.src = quadro("lobby" if no_cenario else "parado")
            img.update()
        except Exception:  # noqa: BLE001 - a tela mudou
            pass

    app.page.run_task(fazer)


# ---------------------------------------------------------------------- celular: o boneco no alto de todas as telas

# o que ele diz em cada tela (no Início ele conversa com as falas do Personagem → Falas)
OI_TELAS = {
    "concursos": "Vamos achar o seu concurso?",
    "provas": "Qual prova vamos fazer hoje?",
    "estudar": "Bora estudar?",
    "grupos": "A sua turma está aqui.",
    "painel": "Olha como você está indo!",
    "ajustes": "Aqui você deixa o Aprova do seu jeito.",
    "admin": "Tudo certo por aqui?",
}
LARGURA_BONECO, ALTURA_BONECO = 51, 64  # o boneco de 64 x 80 (escala 2) um pouco menor: cabe na barra


def _boneco_barra(dados: bytes) -> tuple[ft.Control, ft.Image]:
    """O boneco inteiro, sem a sobra transparente dos lados. Sem corte em cima: quando pula, sai um pouco da barra."""
    img = _pixel(dados, LARGURA_BONECO, ALTURA_BONECO, ajuste=ft.BoxFit.CONTAIN, left=-7, top=0)
    return ft.Stack([img], width=37, height=ALTURA_BONECO, clip_behavior=ft.ClipBehavior.NONE), img


def nome_do_boneco(app) -> str:
    """Como o boneco chama a pessoa: o "Como ele te chama" (Falas do personagem), inteiro; senão o primeiro
    nome da saudação ("Seu nome" dos Ajustes ou, sem ele, o apelido da conta)."""
    proprio = minhas_falas(app)["nome"]
    if proprio:
        return proprio.strip()
    return (app.nome_saudacao or "").strip().split(" ")[0]


def frase_oi(app, secao: str) -> str:
    nome = nome_do_boneco(app)
    oi = f"Oi, {nome}!" if nome else "Oi!"
    resto = OI_TELAS.get(secao, "")
    return f"{oi} {resto}".strip()


def barra_celular(app, voltar=None) -> ft.Control:
    """No celular, em cima de todas as telas: o seu boneco dando oi (toque nele para o menu: personagem,
    ajustes e conta), o que ele diz naquela tela e o atalho dos Ajustes."""
    c = app.c
    secao = app.secao
    app._barra_vez = getattr(app, "_barra_vez", 0) + 1
    vez = app._barra_vez
    app._img_inicio = None
    meu_boneco = tenho_personagem(app)
    foto = minha_foto(app) if meu(app)["usar_foto"] and not meu_boneco else None
    convite = False
    if meu_boneco:
        cfg = meu(app)
        figura, img = _boneco_barra(img_sozinho(cfg, "aceno", 2))
    elif foto:
        cfg, img = None, None
        figura = ft.Container(_busto_foto(foto, 42), padding=ft.Padding.only(top=10, bottom=10))
    else:
        # ainda sem personagem: um boneco de exemplo acena e convida para criar o seu
        cfg = av.sortear(app.ranking.usuario_id or "visitante-aprova")
        figura, img = _boneco_barra(img_sozinho(cfg, "aceno", 2))
        convite = True

    if img is not None:
        if secao == "inicio" and meu_boneco:
            app._img_inicio, app._img_inicio_sozinho = img, True  # as falas fazem ele acenar, pular e dançar

        async def descansar():
            # acena ao chegar na tela e depois fica respirando e piscando
            await asyncio.sleep(av.duracao("aceno"))
            if getattr(app, "_barra_vez", 0) != vez:
                return
            try:
                img.src = img_sozinho(cfg, "parado", 2)
                img.update()
            except Exception:  # noqa: BLE001 - a tela mudou
                pass

        app.page.run_task(descansar)

    boneco = ft.Container(
        figura,
        on_click=lambda e: abrir_menu_celular(app),
        tooltip="Seu menu: personagem, ajustes e conta",
        border_radius=12,
        padding=ft.Padding.only(left=4, right=4),
        ink=True,
    )
    fala = None
    if convite:
        fala = balao(c, ft.Text("Oi! Toque em mim para criar o seu personagem.", size=13.5, color=c["texto"], weight=ft.FontWeight.W_500, max_lines=2),
                     lambda e: abrir_criador(app), "Criar o meu personagem")
    elif minhas_falas(app)["ligado"] or not meu_boneco:
        if secao == "inicio" and meu_boneco:
            fala = balao_de_fala(app)
        else:
            fala = balao(c, ft.Text(frase_oi(app, secao), size=13.5, color=c["texto"], weight=ft.FontWeight.W_500, max_lines=2))
    itens: list[ft.Control] = []
    if voltar is not None:
        itens.append(ft.IconButton(ft.Icons.ARROW_BACK, tooltip="Voltar", on_click=lambda e: voltar(), icon_color=c["texto"]))
    itens.append(boneco)
    itens.append(ft.Container(fala, expand=True, padding=ft.Padding.only(top=4)) if fala else ft.Container(expand=True))
    if secao != "ajustes":
        itens.append(ft.IconButton(ft.Icons.TUNE_OUTLINED, tooltip="Ajustes", on_click=lambda e: app.ir("ajustes"), icon_color=c["texto2"]))
    return ft.Container(
        ft.Row(itens, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.Padding.only(left=8, right=6, top=6, bottom=2),
    )


def abrir_menu_celular(app) -> None:
    """Menu do boneco no celular (de baixo para cima): personagem, ajustes e a conta."""
    from .login import dialogo_conta

    c = app.c
    logado = app.ranking.logado
    nome = app.nome_exibicao or "Visitante"
    papel = app.ranking.nome_do_papel if logado else "Sem conta"

    def item(rotulo: str, icone, acao) -> ft.Control:
        def tocar(e):
            app.page.pop_dialog()
            acao()

        return ft.ListTile(leading=ft.Icon(icone, color=c["tinta"]), title=ft.Text(rotulo, size=15.5, color=c["texto"]), on_click=tocar,
                           shape=comp.forma(12))

    itens = [item("Personagem e foto", ft.Icons.AUTO_FIX_HIGH, lambda: abrir_criador(app)),
             item("Ajustes", ft.Icons.TUNE_OUTLINED, lambda: app.ir("ajustes"))]
    if app.ranking.eh_admin:
        itens.append(item("Administração", ft.Icons.ADMIN_PANEL_SETTINGS_OUTLINED, lambda: app.ir("admin")))
    if logado:
        itens += [item("Minha conta", ft.Icons.MANAGE_ACCOUNTS_OUTLINED, lambda: dialogo_conta(app)),
                  item("Sair / trocar de conta", ft.Icons.LOGOUT, app.sair_da_conta)]
    else:
        itens.append(item("Entrar ou criar conta", ft.Icons.LOGIN, app.mostrar_login))
    topo = ft.Row(
        [meu_busto(app, 44) or _iniciais(nome, 44),
         ft.Column([ft.Text(nome, size=16, weight=ft.FontWeight.W_600, color=c["texto"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(papel, size=12.5, color=c["texto2"])], spacing=0, expand=True)],
        spacing=12,
    )
    app.page.show_dialog(
        ft.BottomSheet(
            ft.Container(
                ft.Column([topo, ft.Divider(height=14, color=c["borda"]), *itens], spacing=2, tight=True),
                padding=ft.Padding.only(left=16, right=16, top=18, bottom=16),
            ),
            bgcolor=c["sup"],
            show_drag_handle=True,
        )
    )


def _texto_digitando(frase: str, mostrados: int, c: dict, tamanho: float = 13.5) -> list[ft.TextSpan]:
    """Efeito de digitação sem o balão mudar de tamanho: o resto da frase já está lá, só que invisível."""
    estilo = ft.TextStyle(size=tamanho, color=c["texto"], weight=ft.FontWeight.W_500)
    escondido = ft.TextStyle(size=tamanho, color=ft.Colors.TRANSPARENT, weight=ft.FontWeight.W_500)
    return [ft.TextSpan(frase[:mostrados], estilo), ft.TextSpan(frase[mostrados:], escondido)]


def balao(c: dict, texto: ft.Text, ao_clicar=None, dica: str | None = None) -> ft.Container:
    """Balão de fala, com a pontinha do lado do boneco (em cima, à esquerda)."""
    return ft.Container(
        texto,
        bgcolor=c["sup"],
        border=ft.Border.all(1.4, c["borda"]),
        border_radius=ft.BorderRadius.only(top_left=3, top_right=16, bottom_left=16, bottom_right=16),
        padding=ft.Padding.symmetric(horizontal=14, vertical=8),
        on_click=ao_clicar,
        ink=ao_clicar is not None,
        tooltip=dica,
        shadow=ft.BoxShadow(blur_radius=10, spread_radius=0, color=ft.Colors.with_opacity(0.08, "#000000"), offset=ft.Offset(0, 2)),
    )


def balao_de_fala(app) -> ft.Control | None:
    """No Início: o boneco fala com você (digitando), troca de frase sozinho e, se você clicar, diz outra."""
    cfg = minhas_falas(app)
    if not cfg["ligado"] or not tenho_personagem(app):
        return None
    c = app.c
    texto = ft.Text(spans=_texto_digitando("…", 1, c), max_lines=3)
    app._falas_vez = getattr(app, "_falas_vez", 0) + 1
    vez = app._falas_vez  # quando o Início é redesenhado, o balão antigo para de falar
    estado: dict = {"atual": None, "falando": False}

    def ativo() -> bool:
        if vez != app._falas_vez or app.secao != "inicio":
            return False
        try:
            return texto.page is not None
        except Exception:  # noqa: BLE001 - saiu da tela
            return False

    async def falar(e=None):
        if estado["falando"]:
            return
        escolha = falas.escolher(cfg, contexto_falas(app), estado["atual"], nome_padrao=app.nome_saudacao or "")
        if not escolha:
            return
        frase, gesto = escolha
        estado.update(atual=frase, falando=True)
        try:
            for i in range(0, len(frase) + 1, 2):
                if not ativo():
                    return
                texto.spans = _texto_digitando(frase, i, c)
                texto.update()
                await asyncio.sleep(0.028)
            texto.spans = _texto_digitando(frase, len(frase), c)
            texto.update()
            if gesto:
                gesto_no_inicio(app, gesto)
        except Exception:  # noqa: BLE001 - a tela mudou no meio da frase
            return
        finally:
            estado["falando"] = False

    async def conversa():
        await asyncio.sleep(0.8)
        while ativo():
            await falar()
            if not cfg["intervalo"]:
                return
            await asyncio.sleep(cfg["intervalo"])

    app.page.run_task(conversa)
    return balao(c, texto, lambda e: app.page.run_task(falar), "Clique para ele dizer outra coisa")


# ---------------------------------------------------------------------- vitrine (o boneco de alguém, grande, com os gestos)

def img_retrato(cfg: dict, escala: int = 2, largura: int = 40) -> bytes:
    """O boneco parado no próprio cenário (imagem fixa, leve): (2 x largura) x 80 por escala."""
    return _guardado(("retrato", av.chave_cache(cfg, escala, largura)), lambda: av.retrato(cfg, escala, largura))


def vitrine(app, cfg: dict, largura: float = 384) -> ft.Column:
    """O boneco no cenário, grande e animado, com os botões Acenar, Pular e Dançar (para ver o personagem de alguém)."""
    escala = max(1, min(4, int(largura // 128)))
    tela = _pixel(img_lobby(cfg, "lobby", escala), 128 * escala, 80 * escala)
    estado = {"gesto": "lobby"}

    def mostrar(nome: str):
        estado["gesto"] = nome
        tela.src = img_lobby(cfg, nome, escala)
        try:
            tela.update()
        except Exception:  # noqa: BLE001 - a janela fechou
            pass

    async def gesto(nome: str):
        mostrar(nome)
        await asyncio.sleep(av.duracao(nome))
        if estado["gesto"] == nome:
            mostrar("lobby")

    icones = {"aceno": ft.Icons.WAVING_HAND_OUTLINED, "pulo": ft.Icons.CELEBRATION_OUTLINED, "danca": ft.Icons.MUSIC_NOTE_OUTLINED}
    botoes = ft.Row(
        [comp.botao_texto(rotulo, lambda e, n=nome: app.page.run_task(gesto, n), icones[nome]) for nome, rotulo in av.GESTOS],
        spacing=0,
        wrap=True,
        alignment=ft.MainAxisAlignment.CENTER,
    )
    return ft.Column(
        [ft.Container(tela, border_radius=14, clip_behavior=ft.ClipBehavior.ANTI_ALIAS), botoes],
        spacing=6,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        tight=True,
    )


def descricao(cfg: dict) -> list[tuple[str, str]]:
    """As escolhas do personagem em palavras (para o admin ver de relance)."""
    cfg = av.validar(cfg)

    def nome(lista, chave):
        return dict(lista).get(cfg[chave], cfg[chave])

    def cor(lista, chave):
        i = cfg[chave]
        return lista[i][1].lower() if 0 <= i < len(lista) else ""

    linhas = [
        ("Corpo", f"{nome(av.CORPOS, 'corpo')}, pele {cor(av.PELES, 'pele')}"),
        ("Cabelo", f"{nome(av.CABELOS, 'cabelo')}" + ("" if cfg["cabelo"] == "careca" else f", {cor(av.CORES_CABELO, 'cor_cabelo')}")
         + ("" if cfg["barba"] == "nenhuma" else f" · {nome(av.BARBAS, 'barba').lower()}")),
        ("Rosto", f"olhos {nome(av.OLHOS, 'olhos').lower()} {cor(av.CORES_OLHOS, 'cor_olhos')}, boca {nome(av.BOCAS, 'boca').lower()}"
         + ("" if cfg["marca"] == "nenhuma" else f", {nome(av.MARCAS, 'marca').lower()}")),
        ("Roupa", f"{nome(av.ROUPAS, 'roupa')} {cor(av.CORES_ROUPA, 'cor_roupa')}, calça {cor(av.CORES_CALCA, 'cor_calca')}"
         + ("" if cfg["calcado"] == "auto" else f", {nome(av.CALCADOS, 'calcado').lower()}")),
    ]
    extras = [nome(av.OCULOS, "oculos") if cfg["oculos"] != "nenhum" else "", nome(av.ACESSORIOS, "acessorio") if cfg["acessorio"] != "nenhum" else "",
              nome(av.EXTRAS, "extra") if cfg["extra"] != "nenhum" else "", nome(av.ITENS, "item") if cfg["item"] != "nenhum" else ""]
    if any(extras):
        linhas.append(("Acessórios", ", ".join(x for x in extras if x)))
    linhas.append(("Cenário", nome(av.CENARIOS, "cenario")))
    return linhas


# ---------------------------------------------------------------------- sala da turma

def sala_da_turma(app, membros: list[dict], cenario: str = "biblioteca", largura_max: float = 900) -> ft.Control | None:
    """Os bonecos do grupo lado a lado no cenário (até 10), cada um com o seu gesto."""
    if not membros:
        return None
    c = app.c
    lista = sorted(membros, key=lambda m: (not m.get("voce"), not m.get("criador"), (m.get("apelido") or "").lower()))[:10]
    n = len(lista)
    passo = 22  # largura de cada pessoa no cenário (grade de montagem; na tela é o dobro)
    minimo = max(64, passo * n + 20)
    escala = 2 if 2 * minimo * 2 <= largura_max else 1
    # o cenário ocupa a largura toda do cartão (sem faixas vazias dos lados), até um limite
    largura_px = max(minimo, min(int(largura_max / (2 * escala)) // 8 * 8, 440))
    vaga = min(2 * largura_px * escala / n, 2 * passo * escala * 1.6)  # as pessoas se espalham um pouco pela sala
    fundo = _pixel(img_cenario(cenario, largura_px, escala), 2 * largura_px * escala, 80 * escala)
    pessoas = []
    for m in lista:
        cfg = m.get("avatar") if isinstance(m.get("avatar"), dict) else None
        if m.get("voce"):
            cfg = meu(app) if tenho_personagem(app) else cfg
        cfg = av.validar(cfg) if cfg and av.tem_personagem(cfg) else av.sortear(m.get("usuario_id") or m.get("apelido") or "?")
        boneco = _pixel(img_membro(cfg, m.get("usuario_id") or m.get("apelido") or "?", escala), 64 * escala, 80 * escala)
        nome = ft.Container(
            ft.Text(m.get("apelido") or "?", size=11.5, weight=ft.FontWeight.W_700, color=c["sobre_tinta"] if m.get("voce") else c["texto"], max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER),
            bgcolor=c["tinta"] if m.get("voce") else None,
            border_radius=6,
            padding=ft.Padding.symmetric(horizontal=6 if m.get("voce") else 1, vertical=1),
        )
        pessoas.append(
            ft.Container(
                ft.Column([boneco, nome], spacing=3, horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                width=vaga,
                tooltip=m.get("apelido") or "",
            )
        )
    fila = ft.Row(pessoas, spacing=0, alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=ft.CrossAxisAlignment.START)
    # os nomes ficam embaixo do cenário: por cima, eles empurravam os bonecos e cortavam chapéu e cabelo alto
    cena = ft.Stack(
        [ft.Container(fundo, border_radius=12, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, left=0, top=0), ft.Container(fila, left=0, right=0, top=0)],
        width=2 * largura_px * escala,
        height=80 * escala + 23,
    )
    sem = sum(1 for m in lista if not (isinstance(m.get("avatar"), dict) and av.tem_personagem(m["avatar"])) and not m.get("voce"))
    rodape = []
    if not tenho_personagem(app):
        rodape.append(comp.botao_texto("Criar o meu personagem", lambda e: abrir_criador(app), ft.Icons.AUTO_FIX_HIGH))
    elif sem:
        rodape.append(comp.apagado("Quem ainda não criou o seu aparece com um personagem sorteado.", c, 12))
    return ft.Column(
        [
            ft.Row([cena], scroll=ft.ScrollMode.AUTO, alignment=ft.MainAxisAlignment.CENTER),
            *([ft.Row(rodape, wrap=True)] if rodape else []),
        ],
        spacing=4,
    )


# ---------------------------------------------------------------------- criador de personagem

ABAS_CRIADOR = [("corpo", "Corpo"), ("rosto", "Rosto"), ("cabelo", "Cabelo"), ("oculos", "Óculos"), ("roupa", "Roupa"), ("acessorios", "Acessórios"),
                ("cenario", "Cenário"), ("conquistas", "Conquistas"), ("falas", "Falas"), ("foto", "Foto")]


def abrir_criador(app, ao_salvar=None, aba: str = "corpo") -> None:
    c = app.c
    estado = {
        "cfg": dict(meu(app)) if tenho_personagem(app) else av.sortear(app.ranking.usuario_id or app.aj.get("nome") or None),
        "aba": aba if aba in dict(ABAS_CRIADOR) else "corpo",
        "foto": None,  # foto nova escolhida agora (bytes)
        "apagar_foto": False,
        "gesto": "lobby",
        "falas": minhas_falas(app),  # o que o boneco fala no Início (fica só neste computador)
        "exemplo": None,
    }
    try:  # itens que as conquistas já destravaram (1.31); quem já usava um item trancado continua com ele
        abertos = conquistas.destravados(app.db, app.aj)
    except Exception:  # noqa: BLE001 - sem banco (testes) ou erro: nada fica trancado
        abertos = set(conquistas.TRANCADOS)
    cfg_inicial = dict(estado["cfg"])
    foto_atual = minha_foto(app)
    largura_tela = app.largura or 900
    estreito = largura_tela < 820
    escala_previa = 2 if estreito else 3
    largura_previa = min(256, largura_tela - 24 - 32 - 44)  # no celular, o cenário é cortado dos lados para caber com os botões
    previa = _pixel(img_lobby(estado["cfg"], "lobby", escala_previa), 128 * escala_previa, 80 * escala_previa)
    altura_tela = (app.page.height or 760)
    largura_cartao = 92 if not estreito else max(92, (largura_tela - 24 - 32 - 2 * 7) // 3)  # no celular, três por linha, na largura toda
    cores_lado = ft.Column(spacing=12, tight=True)  # no computador, as cores ficam embaixo da prévia
    opcoes = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)  # só as opções rolam: a prévia e o Salvar ficam à vista
    a_desenhar: list[tuple[ft.Image, str, str]] = []  # miniaturas que faltam desenhar nesta aba
    abas = ft.Row(wrap=True, spacing=5, run_spacing=6)  # abas que quebram linha: todas sempre à vista

    def montar_abas():
        abas.controls = [
            ft.Container(
                ft.Text(rotulo, size=13, weight=ft.FontWeight.W_700 if k == estado["aba"] else ft.FontWeight.W_500,
                        color=c["tinta"] if k == estado["aba"] else c["texto2"]),
                bgcolor=c["tinta_suave"] if k == estado["aba"] else None,
                border=ft.Border.all(1.4, c["tinta"] if k == estado["aba"] else c["borda"]),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=7 if not estreito else 9, vertical=7),  # compactas: as 10 abas cabem numa linha
                on_click=lambda e, k=k: trocar_aba(k),
                ink=True,
            )
            for k, rotulo in ABAS_CRIADOR
        ]
        try:
            abas.update()
        except Exception:  # noqa: BLE001
            pass

    def atualizar_previa(gesto: str = "lobby"):
        estado["gesto"] = gesto
        previa.src = img_lobby(estado["cfg"], gesto, escala_previa)
        try:
            previa.update()
        except Exception:  # noqa: BLE001
            pass

    async def gesto(nome: str, segundos: float):
        atualizar_previa(nome)
        await asyncio.sleep(segundos)
        if estado["gesto"] == nome:
            atualizar_previa("lobby")

    def mudar(chave, valor):
        if (falta := conquistas.trancado(chave, valor, abertos, cfg_inicial)) is not None:
            app.msg(f"{falta.premio}: destrava com a conquista “{falta.nome}” ({falta.descricao.lower()}). Veja em Conquistas.")
            return
        estado["cfg"][chave] = valor
        atualizar_previa(estado["gesto"] if estado["gesto"] == "lobby" else "lobby")
        montar_opcoes()

    def chip(rotulo, marcado, ao_clicar, trancado=None):
        texto = ft.Text(rotulo, size=13, weight=ft.FontWeight.W_600, color=c["sobre_tinta"] if marcado else c["texto2"] if trancado else c["texto"])
        return ft.Container(
            ft.Row([ft.Icon(ft.Icons.LOCK_OUTLINE, size=13, color=c["texto2"]), texto], spacing=4, tight=True) if trancado else texto,
            tooltip=f"Conquista “{trancado.nome}”: {trancado.descricao.lower()}" if trancado else None,
            bgcolor=c["tinta"] if marcado else c["sup2"],
            border_radius=999,
            padding=ft.Padding.symmetric(horizontal=12, vertical=7),
            on_click=ao_clicar,
            ink=True,
        )

    def amostra(cor, nome, marcado, ao_clicar):
        return ft.Container(
            ft.Container(width=26, height=26, border_radius=13, bgcolor=cor, border=ft.Border.all(1, "#33000000")),
            padding=3,
            border_radius=17,
            border=ft.Border.all(2.5, c["tinta"] if marcado else "#00000000"),
            on_click=ao_clicar,
            tooltip=nome,
            ink=True,
        )

    def cartao_opcao(chave, valor, rotulo):
        """Uma opção com a miniatura do próprio boneco usando aquilo (dá para ver antes de escolher)."""
        marcado = estado["cfg"][chave] == valor
        falta = conquistas.trancado(chave, valor, abertos, cfg_inicial)
        img = _pixel(VAZIA, av.MINI, av.MINI)
        a_desenhar.append((img, chave, valor))
        figura: ft.Control = ft.Container(img, border_radius=9, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, opacity=0.4 if falta else 1)
        if falta:
            figura = ft.Stack([figura, ft.Container(ft.Icon(ft.Icons.LOCK_ROUNDED, size=14, color=c["texto"]), bgcolor=c["sup"], border_radius=99, padding=4, right=2, top=2)])
        return ft.Container(
            ft.Column(
                [
                    figura,
                    ft.Text(rotulo, size=11.5, weight=ft.FontWeight.W_700 if marcado else ft.FontWeight.W_500, color=c["tinta"] if marcado else c["texto2"] if falta else c["texto"],
                            text_align=ft.TextAlign.CENTER, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                ],
                spacing=3,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=largura_cartao,
            height=124,
            padding=ft.Padding.only(left=3, right=3, top=4, bottom=4),
            border_radius=13,
            bgcolor=c["tinta_suave"] if marcado else c["sup2"],
            border=ft.Border.all(2.4, c["tinta"] if marcado else "#00000000"),
            tooltip=f"Conquista “{falta.nome}”: {falta.descricao.lower()}" if falta else None,
            on_click=lambda e: mudar(chave, valor),
            ink=True,
        )

    async def desenhar_miniaturas():
        """Desenha as miniaturas fora da tela e mostra de seis em seis (a aba abre na hora)."""
        estado["rodada"] = rodada = estado.get("rodada", 0) + 1
        fila, cfg = list(a_desenhar), dict(estado["cfg"])
        for i in range(0, len(fila), 6):
            parte = fila[i : i + 6]
            dados = await app.em_segundo_plano(lambda p=parte: [img_miniatura(cfg, ch, v) for _, ch, v in p])
            if estado["rodada"] != rodada:
                return  # trocou de aba ou de opção: outra rodada cuida disso
            for (img, _, _), d in zip(parte, dados):
                img.src = d
            try:
                app.page.update(*[img for img, _, _ in parte])
            except Exception:  # noqa: BLE001 - a janela fechou
                return

    def linha_estilos(titulo, chave, lista):
        return ft.Column(
            [comp.apagado(titulo, c, 12.5),
             ft.Row([cartao_opcao(chave, v, r) for v, r in lista], wrap=True, spacing=7, run_spacing=7, vertical_alignment=ft.CrossAxisAlignment.START)],
            spacing=6,
        )

    def linha_cores(titulo, chave, lista):
        return ft.Column(
            [comp.apagado(titulo, c, 12.5),
             ft.Row([amostra(h, n, estado["cfg"][chave] == i, lambda e, i=i: mudar(chave, i)) for i, (h, n) in enumerate(lista)], wrap=True, spacing=2, run_spacing=2)],
            spacing=4,
            data="cores",
        )

    def montar_opcoes():
        aba = estado["aba"]
        a_desenhar.clear()
        if aba == "corpo":
            filhos = [linha_estilos("Tipo de corpo", "corpo", av.CORPOS), linha_cores("Pele", "pele", av.PELES),
                      comp.apagado("Toda roupa, capa e mochila se ajusta ao tipo de corpo.", c, 12)]
        elif aba == "rosto":
            filhos = [linha_estilos("Olhos", "olhos", av.OLHOS), linha_cores("Cor dos olhos", "cor_olhos", av.CORES_OLHOS),
                      linha_estilos("Boca", "boca", av.BOCAS), linha_estilos("Detalhes", "marca", av.MARCAS)]
        elif aba == "cabelo":
            filhos = [linha_estilos("Corte", "cabelo", av.CABELOS), linha_cores("Cor", "cor_cabelo", av.CORES_CABELO),
                      linha_estilos("Barba e bigode", "barba", av.BARBAS),
                      comp.apagado("A barba usa a cor do cabelo.", c, 12)]
        elif aba == "roupa":
            filhos = [linha_estilos("Roupa", "roupa", av.ROUPAS), linha_cores("Cor", "cor_roupa", av.CORES_ROUPA),
                      linha_cores("Cor da calça", "cor_calca", av.CORES_CALCA), linha_estilos("Nos pés", "calcado", av.CALCADOS)]
        elif aba == "oculos":
            filhos = [linha_estilos("Modelo", "oculos", av.OCULOS), linha_cores("Cor da armação", "cor_oculos", av.CORES_OCULOS),
                      comp.apagado("Os óculos combinam com qualquer chapéu ou acessório.", c, 12)]
        elif aba == "acessorios":
            filhos = [linha_estilos("Na cabeça", "acessorio", av.ACESSORIOS), linha_estilos("Pescoço e costas", "extra", av.EXTRAS),
                      linha_estilos("Na mão", "item", av.ITENS)]
        elif aba == "cenario":
            filhos = [linha_estilos("Onde o seu personagem fica", "cenario", av.CENARIOS),
                      comp.apagado("O cenário aparece no Início e quando você abre o personagem.", c, 12)]
        elif aba == "conquistas":
            filhos = parte_conquistas()
        elif aba == "falas":
            filhos = parte_falas()
        else:
            filhos = [parte_foto()]
        if not estreito:
            cores_lado.controls = [f for f in filhos if f.data == "cores"]
            filhos = [f for f in filhos if f.data != "cores"]
        opcoes.controls = filhos
        try:
            opcoes.update()
            if not estreito:
                cores_lado.update()
        except Exception:  # noqa: BLE001
            pass
        if a_desenhar:
            app.page.run_task(desenhar_miniaturas)

    def parte_conquistas() -> list[ft.Control]:
        try:
            lista = conquistas.avaliar(app.db, app.aj)
        except Exception:  # noqa: BLE001
            return [comp.apagado("Não consegui medir as conquistas agora.", c, 13)]
        feitas = sum(1 for a in lista if a["feita"])
        linhas: list[ft.Control] = [
            comp.apagado(f"{feitas} de {len(lista)} conquistas. Cada uma destrava uma roupa ou um acessório do personagem.", c, 12.5)
        ]
        for a in lista:
            cq, v = a["conquista"], a["valor"]
            cat, val = cq.destrava
            ok = a["feita"]
            progresso = f"{v}{cq.unidade} de {cq.meta}{cq.unidade}" if cq.meta > 1 else ("feita" if ok else "ainda não")
            linhas.append(ft.Container(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.EMOJI_EVENTS if ok else ft.Icons.LOCK_OUTLINE, size=22, color=c["marca"] if ok else c["texto2"]),
                        ft.Column(
                            [
                                ft.Text(cq.nome, size=14, weight=ft.FontWeight.W_700, color=c["texto"]),
                                comp.apagado(f"{cq.descricao} · {progresso}", c, 12.5),
                                comp.barra(v / cq.meta if cq.meta else 0, c, c["ok"] if ok else None, altura=5, animar=False),
                            ],
                            spacing=3,
                            expand=True,
                        ),
                        ft.Column(
                            [
                                _pixel(img_sozinho({**estado["cfg"], cat: val}, "parado", 1), 64, 80, ft.BoxFit.CONTAIN),
                                ft.Text(cq.premio, size=11, color=c["tinta"] if ok else c["texto2"], text_align=ft.TextAlign.CENTER, width=86, max_lines=2),
                            ],
                            spacing=2,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=ft.Padding.symmetric(vertical=6),
                border=ft.Border.only(top=ft.BorderSide(1, c["borda"])),
                on_click=(lambda e, cat=cat, val=val: (mudar(cat, val), trocar_aba("roupa" if cat == "roupa" else "acessorios"))) if ok else None,
                tooltip="Usar no personagem" if ok else None,
                ink=ok,
            ))
        # a lista rola dentro da janela: assim a prévia do boneco continua à vista
        altura = max(260, min(420, (app.page.height or 700) - 330))
        return [linhas[0], ft.Column(linhas[1:], spacing=0, scroll=ft.ScrollMode.AUTO, height=altura)]

    def parte_falas() -> list[ft.Control]:
        f = estado["falas"]

        def mudar_falas(chave, valor, redesenhar=True):
            f[chave] = valor
            if redesenhar:
                montar_opcoes()

        def alternar_tipo(t):
            tipos = [x for x in f["tipos"] if x != t] if t in f["tipos"] else f["tipos"] + [t]
            mudar_falas("tipos", [x for x, _ in falas.TIPOS if x in tipos])

        ligado = comp.interruptor("O personagem fala comigo", f["ligado"], lambda e: mudar_falas("ligado", bool(e.control.value)))
        nome = ft.TextField(
            label="Como ele te chama", value=f["nome"], hint_text=app.nome_saudacao or "Seu nome ou apelido", dense=True, max_length=30,
            border_radius=10, width=300, on_change=lambda e: mudar_falas("nome", e.control.value or "", False),
        )
        tipos = ft.Row([chip(rot, t in f["tipos"], lambda e, t=t: alternar_tipo(t)) for t, rot in falas.TIPOS], wrap=True, spacing=6, run_spacing=6)
        minhas = ft.TextField(
            label="Suas frases (uma por linha)", value="\n".join(f["minhas"]), multiline=True, min_lines=3, max_lines=5, border_radius=10,
            hint_text="Bora, {nome}, hoje é dia de lei seca!\nQuem estuda de manhã fica livre à noite.",
            on_change=lambda e: mudar_falas("minhas", falas.linhas_para_frases(e.control.value), False),
        )
        intervalo = ft.Row([chip(rot, f["intervalo"] == s, lambda e, s=s: mudar_falas("intervalo", s)) for s, rot in falas.INTERVALOS],
                           wrap=True, spacing=6, run_spacing=6)
        exemplo_txt = ft.Text(estado["exemplo"] or "Clique em Ouvir uma para ver como fica.", size=13.5, color=c["texto"], weight=ft.FontWeight.W_500)

        def ouvir(e=None):
            escolha = falas.escolher(f, contexto_falas(app), estado["exemplo"], nome_padrao=app.nome_saudacao or "")
            if not escolha:
                exemplo_txt.value = "Escolha um tipo de fala ou escreva uma frase sua."
            else:
                estado["exemplo"], gesto_ex = escolha
                exemplo_txt.value = estado["exemplo"]
                if gesto_ex:
                    app.page.run_task(gesto, gesto_ex, av.duracao(gesto_ex))
            try:
                exemplo_txt.update()
            except Exception:  # noqa: BLE001
                pass

        return [
            ligado,
            nome,
            ft.Column([comp.rotulo("O que ele fala", c), tipos], spacing=6),
            minhas,
            comp.apagado("Use {nome} para ele dizer o seu nome. Lembretes do dia: revisão esperando, meta de hoje, sequência e hora. "
                         f"As frases ficam só neste {comp.aparelho()}.", c, 12),
            ft.Column([comp.rotulo("Trocar de frase", c), intervalo], spacing=6),
            ft.Row([balao(c, exemplo_txt), comp.botao_texto("Ouvir uma", ouvir, ft.Icons.CHAT_BUBBLE_OUTLINE)], spacing=8, wrap=True,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ]

    def parte_foto() -> ft.Control:
        dados = estado["foto"] or (None if estado["apagar_foto"] else foto_atual)
        mostra = _busto_foto(dados, 96) if dados else _circulo(ft.Icon(ft.Icons.PERSON_OUTLINE, size=44, color=c["texto2"]), 96, c["sup2"])
        usar = comp.interruptor(
            "Mostrar a foto no lugar do personagem nos grupos e no ranking",
            bool(dados) and estado["cfg"].get("usar_foto", False),
            lambda e: estado["cfg"].__setitem__("usar_foto", bool(e.control.value)),
            disabled=not dados,
        )
        botoes = [comp.botao_contorno("Escolher foto", lambda e: app.page.run_task(escolher_foto), ft.Icons.ADD_A_PHOTO_OUTLINED)]
        if dados:
            botoes.append(comp.botao_texto("Tirar a foto", lambda e: tirar_foto(), ft.Icons.DELETE_OUTLINE))
        return ft.Column(
            [
                ft.Row([mostra, ft.Column([ft.Row(botoes, wrap=True, spacing=6), usar], spacing=8, expand=True)], spacing=16,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                comp.apagado("A foto é recortada em quadrado e fica pequena. Quem usa o Aprova vê a foto nos grupos e no ranking; "
                             "o personagem continua aparecendo no Início e na sala da turma.", c, 12),
            ],
            spacing=10,
        )

    async def escolher_foto():
        picker = getattr(app, "_picker", None)
        if picker is None:
            picker = ft.FilePicker()
            app._picker = picker
        arquivos = await picker.pick_files(
            dialog_title="Escolha uma foto para o perfil",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["jpg", "jpeg", "png", "webp", "gif", "bmp"],
            with_data=not app.desktop,
        )
        if not arquivos:
            return
        f = arquivos[0]
        try:
            bruto = f.bytes if f.bytes else Path(f.path).read_bytes()
            estado["foto"] = await app.em_segundo_plano(av.preparar_foto, bruto)
        except Exception as e:  # noqa: BLE001 - imagem quebrada ou grande demais
            app.msg(f"Não consegui usar essa imagem: {e}" if isinstance(e, ValueError) else "Não consegui abrir essa imagem. Tente outra (JPG ou PNG).")
            return
        estado["apagar_foto"] = False
        estado["cfg"]["usar_foto"] = True
        montar_opcoes()

    def tirar_foto():
        estado["foto"] = None
        estado["apagar_foto"] = True
        estado["cfg"]["usar_foto"] = False
        montar_opcoes()

    def trocar_aba(aba):
        estado["aba"] = aba
        montar_abas()
        montar_opcoes()

    def sortear(e):
        novo = av.sortear()
        for k in ("usar_foto", "foto", "t"):
            novo[k] = estado["cfg"].get(k, av.PADRAO[k])
        estado["cfg"] = novo
        atualizar_previa("lobby")
        montar_opcoes()

    async def salvar(e):
        cfg = dict(estado["cfg"])
        if estado["foto"] is None and not estado["apagar_foto"] and not foto_atual:
            cfg["usar_foto"] = False
        app.page.pop_dialog()
        app.aj.set("falas", falas.validar(estado["falas"]))
        await salvar_meu(app, cfg, foto=estado["foto"], apagar_foto=estado["apagar_foto"])
        app.msg("Personagem salvo!" + (" A turma já vê." if app.ranking.logado else " Entre numa conta para a turma ver."))
        if ao_salvar:
            ao_salvar()
        app.montar()

    montar_opcoes()
    acoes_gesto = [
        ("Acenar", lambda e: app.page.run_task(gesto, "aceno", 2.6), ft.Icons.WAVING_HAND_OUTLINED),
        ("Pular", lambda e: app.page.run_task(gesto, "pulo", 2.4), ft.Icons.CELEBRATION_OUTLINED),
        ("Dançar", lambda e: app.page.run_task(gesto, "danca", av.duracao("danca")), ft.Icons.MUSIC_NOTE_OUTLINED),
        ("Sortear", sortear, ft.Icons.CASINO_OUTLINED),
    ]
    quadro_previa = ft.Container(previa, border_radius=14, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)
    if estreito:  # celular: os gestos viram botões redondos do lado da prévia, para sobrar altura para as opções
        lado_previa: ft.Control = ft.Row(
            [quadro_previa, ft.Column([ft.IconButton(icone, tooltip=rotulo, on_click=acao, icon_size=19, icon_color=c["tinta"], bgcolor=c["tinta_suave"], width=36, height=36,
                                                     padding=0) for rotulo, acao, icone in acoes_gesto], spacing=5, tight=True)],
            spacing=8,
            alignment=ft.MainAxisAlignment.CENTER,
        )
        previa.width, previa.fit, quadro_previa.width = largura_previa, ft.BoxFit.COVER, largura_previa
    else:
        lado_previa = ft.Column(
            [quadro_previa, ft.Row([comp.botao_texto(rotulo, acao, icone) for rotulo, acao, icone in acoes_gesto], spacing=0, run_spacing=0, wrap=True,
                                   alignment=ft.MainAxisAlignment.CENTER),
             ft.Container(cores_lado, width=128 * escala_previa, padding=ft.Padding.only(top=6, left=4))],
            spacing=6,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            tight=True,
        )
    montar_abas()
    lado_opcoes = ft.Column([abas, opcoes], spacing=12, expand=True)
    corpo = (
        ft.Column([lado_previa, lado_opcoes], spacing=12)
        if estreito
        else ft.Row([lado_previa, lado_opcoes], spacing=24, vertical_alignment=ft.CrossAxisAlignment.START)
    )
    app.page.show_dialog(
        ft.AlertDialog(
            title=ft.Row(
                [ft.Icon(ft.Icons.AUTO_FIX_HIGH, color=c["tinta"]), ft.Text("Seu personagem", font_family=FONTE_TITULO, size=22)],
                spacing=10,
            ),
            content=ft.Container(corpo, width=min(1120, largura_tela - 48), height=max(300, min(600, altura_tela - 190))),
            inset_padding=ft.Padding.symmetric(horizontal=12, vertical=12) if estreito else None,
            title_padding=ft.Padding.only(left=20, right=20, top=16, bottom=10) if estreito else None,
            content_padding=ft.Padding.symmetric(horizontal=16) if estreito else None,
            actions_padding=ft.Padding.only(left=16, right=16, top=8, bottom=12) if estreito else None,
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: app.page.pop_dialog()),
                ft.FilledButton("Salvar", icon=ft.Icons.CHECK, on_click=salvar),
            ],
        )
    )
