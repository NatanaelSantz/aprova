"""Concursos recomendados pelos instrutores.

- Concursos → Recomendados: o que os instrutores das suas turmas indicaram; o instrutor também recomenda por aqui;
- a janela de recomendar: escolher o concurso (busca nos abertos), as turmas, os motivos e um recado;
- o cartão no Início (some quando a pessoa fecha ou abre o concurso) e a mensagem dentro do grupo.

"Tenho interesse" é o mesmo "Útil" das mensagens do grupo: o instrutor vê quem tocou.
"""

from __future__ import annotations

import flet as ft

from .. import avatar as av
from .. import instrutor
from .. import ranking as rk
from ..pci import REGIOES, Concurso, ErroRede
from . import comp, movimento
from .tema import FONTE_TITULO

ICONE = ft.Icons.RECOMMEND_OUTLINED


# ---------------------------------------------------------------- o que já foi visto


def _vistas(app) -> list[str]:
    v = app.aj.get("recomendacoes_vistas", []) or []
    return v if isinstance(v, list) else []


def marcar_vista(app, url: str) -> None:
    v = _vistas(app)
    if url not in v:
        app.aj.set("recomendacoes_vistas", (v + [url])[-200:])


def itens(app) -> list[dict]:
    return instrutor.agrupar(app.recomendacoes_cache())


def novas(app) -> list[dict]:
    """As que a pessoa ainda não abriu nem fechou, com inscrição aberta, feitas por outra pessoa."""
    vistas = set(_vistas(app))
    return [i for i in itens(app) if not i["encerrado"] and not i["minha"] and i["concurso"].url not in vistas]


def quem_recomendou(app) -> str:
    """Para o boneco lembrar no Início: "Ana" (ou vazio)."""
    try:
        n = novas(app)
    except Exception:  # noqa: BLE001 - o boneco nunca atrapalha a tela
        return ""
    return n[0]["autores"][0]["apelido"] if n else ""


# ---------------------------------------------------------------- pedaços do cartão


def selo_instrutor(app, usuario_id: str | None, tamanho: float = 10.5, fundo: str | None = None) -> ft.Control | None:
    """"Instrutor · Português" do lado do nome (None se a pessoa não é instrutora)."""
    info = app.ranking.instrutor_de(usuario_id)
    if info is None:
        return None
    return comp.pilula(instrutor.titulo_do(info), fundo or app.c["marca_suave"], app.c["marca_forte"], ft.Icons.SCHOOL_OUTLINED, tamanho)


def _motivos(app, lista: list[str]) -> list[ft.Control]:
    c = app.c
    return [comp.pilula(r, c["ok_suave"], c["ok"], ft.Icons.CHECK_ROUNDED, 11.5) for r in instrutor.rotulos(lista)]


def _dados_concurso(app, x: Concurso) -> ft.Control:
    """A data de um lado; nome, cargos, vagas e salário do outro."""
    c = app.c
    detalhes = [d for d in (
        comp.texto(x.vagas, c, 13.5, peso=ft.FontWeight.W_600) if x.vagas else None,
        comp.texto(x.salario, c, 13.5, cor=c["ok"], peso=ft.FontWeight.W_600) if x.salario else None,
        comp.apagado(x.nivel, c, 13.5) if x.nivel else None) if d]
    return ft.Row(
        [
            comp.bloco_data(x.prazo_fim, c, x.dias_restantes, x.prazo_inicio if x.inscricoes_futuras else None),
            ft.Column(
                [
                    ft.Row([comp.pilula(x.uf or "—", c["sup2"], c["texto2"], tamanho=11.5),
                            ft.Container(comp.texto(x.nome, c, 16, peso=ft.FontWeight.W_600, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS), expand=True)],
                           spacing=8, vertical_alignment=ft.CrossAxisAlignment.START),
                    *([comp.apagado(x.cargos, c, 13.5, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)] if x.cargos else []),
                    *([ft.Row(detalhes, spacing=16, wrap=True, run_spacing=2)] if detalhes else []),
                ],
                spacing=4,
                expand=True,
            ),
        ],
        spacing=14,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )


def _fala(app, autor: dict, varios: str = "", estreito: bool = False, fundo_selo: str | None = None) -> ft.Control:
    """O boneco do instrutor com o recado dele no balão."""
    from .personagem import _pixel, img_sozinho

    c = app.c
    cfg = autor.get("avatar") if isinstance(autor.get("avatar"), dict) and av.tem_personagem(autor["avatar"]) else av.sortear(autor["id"])
    recado = autor["nota"] or "Olha este concurso: vale a pena para a turma."
    selo = selo_instrutor(app, autor["id"], fundo=fundo_selo)
    balao = ft.Container(
        ft.Text(recado, size=14.5, color=c["texto"], selectable=True),
        bgcolor=c["sup"],
        border=ft.Border.all(1, c["borda"]),
        border_radius=ft.BorderRadius.only(top_left=4, top_right=14, bottom_right=14, bottom_left=14),
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
    )
    nome = ft.Row(
        [ft.Text(varios or autor["apelido"], size=14, weight=ft.FontWeight.W_700, color=c["texto"]), *([selo] if selo else []),
         *([comp.pilula("você", c["tinta_suave"], c["tinta"], tamanho=10.5)] if autor.get("meu") else [])],
        spacing=8, run_spacing=4, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    return ft.Row(
        [_pixel(img_sozinho(cfg, "parado", 1), 64, 80), ft.Column([nome, balao], spacing=6, expand=True, horizontal_alignment=ft.CrossAxisAlignment.START)],
        spacing=8 if estreito else 12,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )


async def abrir(app, concurso: Concurso) -> None:
    """Abre o concurso e marca a recomendação como vista."""
    from .concursos import abrir_edital

    marcar_vista(app, concurso.url)
    tela = app.telas.get("inicio")
    if tela is not None and app.secao == "inicio":
        tela.atualizar_topo()
    await abrir_edital(app, concurso)


async def _interesse(app, posts: list[dict], marcar: bool, depois) -> None:
    try:
        for p in posts:
            if bool(p.get("util_meu")) != marcar:
                await app.em_segundo_plano(app.ranking.forum_util, p["id"], marcar)
                p["util_meu"] = marcar
                p["uteis"] = max(0, int(p.get("uteis") or 0) + (1 if marcar else -1))
    except rk.ErroRanking as ex:
        app.msg(str(ex))
    depois()


def botao_interesse(app, posts: list[dict], total: int, marcado: bool, depois) -> ft.Control:
    rotulo = "Tenho interesse" + (f" · {total}" if total else "")
    icone = ft.Icons.FAVORITE_ROUNDED if marcado else ft.Icons.FAVORITE_BORDER_ROUNDED
    return ft.TextButton(rotulo, icon=icone, on_click=lambda e: app.page.run_task(_interesse, app, posts, not marcado, depois),
                         style=ft.ButtonStyle(color=app.c["erro"] if marcado else app.c["texto2"], shape=comp.forma(8)))


# ---------------------------------------------------------------- Início


def cartao_inicio(app) -> list[ft.Control]:
    """No alto do Início: a recomendação mais nova que a pessoa ainda não viu."""
    lista = novas(app)
    if not lista:
        return []
    c, it = app.c, lista[0]
    x: Concurso = it["concurso"]
    estreito = not app.largo

    def fechar(e):
        marcar_vista(app, x.url)
        tela = app.telas.get("inicio")
        if tela is not None:
            tela.atualizar_topo()

    acoes = ft.Row(
        [comp.botao("Ver o concurso", lambda e: app.page.run_task(abrir, app, x), ft.Icons.ARROW_FORWARD),
         *([comp.botao_texto(f"Ver as {len(lista)} recomendações", lambda e: app.ir("concursos", aba="recomendados"))] if len(lista) > 1 else [])],
        spacing=8, wrap=True,
    )
    return [
        ft.Container(
            ft.Column(
                [
                    ft.Row([ft.Text("Concurso recomendado para você", size=16, weight=ft.FontWeight.W_700, color=c["texto"], expand=True),
                            ft.IconButton(ft.Icons.CLOSE, tooltip="Já vi", on_click=fechar, icon_size=18)], spacing=8),
                    _fala(app, it["autores"][0], instrutor.nomes(it["autores"]) if len(it["autores"]) > 1 else "", estreito, c["sup"]),
                    ft.Container(_dados_concurso(app, x), padding=ft.Padding.only(top=2)),
                    acoes,
                ],
                spacing=10,
            ),
            bgcolor=c["marca_suave"],
            border_radius=14,
            padding=ft.Padding.only(left=18, right=10, top=8, bottom=14),
        )
    ]


# ---------------------------------------------------------------- Concursos → Recomendados


def selo_na_lista(app, url: str) -> ft.Control | None:
    """Na lista de concursos abertos: "Recomendado por Ana"."""
    for it in itens(app):
        if it["concurso"].url == url:
            quem = "você" if it["minha"] and len(it["autores"]) == 1 else instrutor.nomes(it["autores"])
            return comp.pilula(f"Recomendado por {quem}", app.c["marca_suave"], app.c["marca_forte"], ft.Icons.SCHOOL_OUTLINED, 11.5)
    return None


def aba(tela) -> list[ft.Control]:
    """Os controles da aba (vão dentro da lista da tela de Concursos)."""
    app, c = tela.app, tela.app.c
    if not app.ranking.logado:
        return [comp.vazio(ICONE, "Recomendados pelos instrutores", "Entre na sua conta e numa turma para ver os concursos que os instrutores indicam.", c)]
    filhos: list[ft.Control] = []
    if app.ranking.eh_instrutor:
        filhos.append(_painel_instrutor(app))
    lista = itens(app)
    if tela.carregando_rec and not lista:
        filhos.append(ft.Container(comp.carregando("Buscando as recomendações…", c), padding=ft.Padding.only(top=12)))
        return filhos
    if not lista:
        filhos.append(
            comp.vazio(ICONE, "Nenhum concurso recomendado ainda",
                       "Quando você recomendar um concurso, a turma vê aqui, no Início e na conversa do grupo." if app.ranking.eh_instrutor
                       else "Quando um instrutor da sua turma indicar um concurso, ele aparece aqui e no Início.", c)
        )
        return filhos
    for it in lista:
        marcar_vista(app, it["concurso"].url)
        filhos.append(_cartao(app, it))
    return filhos


def _painel_instrutor(app) -> ft.Control:
    c = app.c
    info = app.ranking.instrutor_de(app.ranking.usuario_id)
    texto = ft.Column(
        [
            ft.Text("Recomende um concurso para as suas turmas", size=17, font_family=FONTE_TITULO, weight=ft.FontWeight.W_600, color=c["texto"]),
            comp.apagado((instrutor.titulo_do(info) + ". " if info else "Você é administrador. ")
                         + "A turma recebe um cartão com o seu recado, os dados do concurso e o prazo.", c, 13.5),
        ],
        spacing=3,
        expand=app.largo,
    )
    bt = comp.botao("Recomendar um concurso", lambda e: dialogo(app), ft.Icons.ADD_ROUNDED)
    return ft.Container(
        ft.Row([texto, bt], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER) if app.largo else ft.Column([texto, bt], spacing=12),
        bgcolor=c["tinta_suave"],
        border_radius=16,
        padding=ft.Padding.symmetric(horizontal=20, vertical=16),
        margin=ft.Margin.only(top=4, bottom=6),
    )


def _cartao(app, it: dict) -> ft.Control:
    c = app.c
    x: Concurso = it["concurso"]
    turmas = [app.nomes_grupos.get(cod, cod) for cod in it["codigos"]]

    def redesenhar():
        tela = app.telas.get("concursos")
        if tela is not None:
            tela._preencher()
            app.atualizar()

    falas = [_fala(app, a, estreito=not app.largo) for a in it["autores"][:3]]
    motivos = list(dict.fromkeys(m for a in it["autores"] for m in a["motivos"]))
    acoes: list[ft.Control] = [comp.botao("Ver o concurso", lambda e: app.page.run_task(abrir, app, x), ft.Icons.ARROW_FORWARD)]
    if it["minha"]:
        acoes.append(comp.botao_contorno(f"{it['uteis']} com interesse" if it["uteis"] else "Ninguém marcou interesse ainda",
                                         (lambda e: app.page.run_task(_ver_interessados, app, it)) if it["uteis"] else None, ft.Icons.FAVORITE_BORDER_ROUNDED,
                                         disabled=not it["uteis"]))
        acoes.append(comp.botao_texto("Retirar", lambda e: _confirmar_retirar(app, it), ft.Icons.DELETE_OUTLINE))
    else:
        acoes.append(botao_interesse(app, it["posts"][:1], it["uteis"], it["util_meu"], lambda: _depois_do_interesse(app)))
    selo = comp.pilula("Inscrições encerradas", c["sup2"], c["texto2"], tamanho=11.5) if it["encerrado"] else None
    linha_motivos = [*_motivos(app, motivos), *([selo] if selo else [])]
    return movimento.realce(app, ft.Container(
        ft.Column(
            [
                *falas,
                ft.Divider(height=1, color=c["borda"]),
                _dados_concurso(app, x),
                *([ft.Row(linha_motivos, spacing=6, run_spacing=6, wrap=True)] if linha_motivos else []),
                ft.Row(acoes, spacing=8, run_spacing=6, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                comp.apagado("Para " + ", ".join(turmas), c, 12.5),
            ],
            spacing=12,
        ),
        bgcolor=c["sup"],
        border=ft.Border.all(1, c["borda"]),
        border_radius=16,
        padding=ft.Padding.symmetric(horizontal=18 if app.largo else 14, vertical=16),
        margin=ft.Margin.only(top=8),
        opacity=0.7 if it["encerrado"] else 1,
    ))


def _depois_do_interesse(app) -> None:
    tela = app.telas.get("concursos")
    if tela is not None:
        tela._preencher()
        app.atualizar()


async def _ver_interessados(app, it: dict) -> None:
    try:
        nomes = await app.em_segundo_plano(app.ranking.interessados, [p["id"] for p in it["posts"]])
    except rk.ErroRanking as ex:
        app.msg(str(ex))
        return
    c = app.c
    app.page.show_dialog(
        ft.AlertDialog(
            title=ft.Text("Quem tem interesse", font_family=FONTE_TITULO, size=21),
            content=ft.Container(ft.Column([comp.apagado(it["concurso"].nome, c, 13.5), *[comp.texto(n, c, 15) for n in nomes]], spacing=8, tight=True, scroll=ft.ScrollMode.AUTO),
                                 width=min(380, (app.page.width or 400) - 48)),
            actions=[ft.TextButton("Fechar", on_click=lambda e: app.page.pop_dialog())],
        )
    )


def _confirmar_retirar(app, it: dict) -> None:
    async def retirar(e):
        app.page.pop_dialog()
        try:
            for p in it["posts"]:
                if p["meu"]:
                    await app.em_segundo_plano(app.ranking.forum_apagar, p["id"])
        except rk.ErroRanking as ex:
            app.msg(str(ex))
        else:
            app.msg("Recomendação retirada.")
        await recarregar(app)

    app.page.show_dialog(
        ft.AlertDialog(
            title=ft.Text("Retirar a recomendação?", font_family=FONTE_TITULO, size=21),
            content=ft.Text(f"{it['concurso'].nome} deixa de aparecer para a turma, e a mensagem sai da conversa do grupo com as respostas dela."),
            actions=[ft.TextButton("Cancelar", on_click=lambda e: app.page.pop_dialog()),
                     comp.botao("Retirar", lambda e: app.page.run_task(retirar, e), ft.Icons.DELETE_OUTLINE)],
        )
    )


async def recarregar(app) -> None:
    """Busca de novo e redesenha onde as recomendações aparecem."""
    await app.carregar_recomendacoes(True)
    grupos = app.telas.get("grupos")
    if grupos is not None:
        for chave in [k for k in grupos.posts if k[1] == "conversa"]:
            grupos.posts.pop(chave, None)
        if app.secao == "grupos":
            await grupos.carregar_grupo()
    tela = app.telas.get("concursos")
    if tela is not None and app.secao == "concursos":
        tela._preencher()
    app.atualizar()


# ---------------------------------------------------------------- na conversa do grupo


def corpo_do_post(tela, p: dict) -> list[ft.Control]:
    """O miolo da mensagem quando ela é uma recomendação (o nome de quem mandou já está no alto do cartão)."""
    app, c = tela.app, tela.app.c
    r = p["recomendacao"]
    x: Concurso = r["concurso"]

    filhos: list[ft.Control] = []
    if r["nota"]:
        filhos.append(ft.Text(r["nota"], size=15, color=c["texto"], selectable=True))
    filhos.append(
        ft.Container(
            ft.Column([_dados_concurso(app, x), *([ft.Row(_motivos(app, r["motivos"]), spacing=6, run_spacing=6, wrap=True)] if r["motivos"] else [])], spacing=10),
            bgcolor=c["marca_suave"],
            border_radius=12,
            padding=14,
        )
    )
    filhos.append(ft.Row([comp.botao("Ver o concurso", lambda e: app.page.run_task(abrir, app, x), ft.Icons.ARROW_FORWARD),
                          botao_interesse(app, [p], p.get("uteis") or 0, bool(p.get("util_meu")), tela._redesenhar)], spacing=8, wrap=True))
    return filhos


# ---------------------------------------------------------------- recomendar


def dialogo(app, concurso: Concurso | None = None, codigo: str | None = None) -> None:
    """Recomendar: 1) escolher o concurso (pula se já veio um); 2) turmas, motivos e recado."""
    c = app.c
    largura = min(620, (app.page.width or 660) - (32 if not app.largo else 60))
    altura = max(320, min(560, (app.page.height or 760) - 220))
    estado: dict = {"concurso": concurso, "turmas": None, "marcadas": set(), "motivos": [], "regiao": app.aj["regiao"] if app.aj["regiao"] in REGIOES else "sudeste",
                    "lista": [], "carregando": False, "erro": "", "enviando": False}
    corpo = ft.Column(spacing=12, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    titulo = ft.Text("", font_family=FONTE_TITULO, size=21, weight=ft.FontWeight.W_600)
    recado = ft.TextField(label="Recado para a turma", hint_text="Ex.: a banca é a mesma do nosso simulado de sábado", multiline=True, min_lines=2, max_lines=4,
                          max_length=instrutor.MAX_NOTA, border_radius=10)
    busca = ft.TextField(hint_text="Procurar por órgão, cargo ou cidade", prefix_icon=ft.Icons.SEARCH, dense=True, border_radius=10, autofocus=app.largo,
                         on_change=lambda e: mostrar_resultados())
    resultados = ft.ListView(expand=True, spacing=0)
    aviso = ft.Container()

    def atualizar():
        try:
            app.page.update()
        except Exception:  # noqa: BLE001 - a janela fechou
            pass

    # passo 1: qual concurso
    def mostrar_resultados(e=None):
        f = (busca.value or "").strip().lower()
        achados = [x for x in estado["lista"] if instrutor.limpar_concurso(x.__dict__) and not instrutor.encerrado(x) and (not f or f in f"{x.nome} {x.cargos} {x.uf} {x.titulo}".lower())]
        if estado["carregando"]:
            resultados.controls = [comp.carregando("Buscando os concursos abertos…", c)]
        elif estado["erro"]:
            resultados.controls = [comp.aviso(estado["erro"], c, "erro")]
        elif not achados:
            resultados.controls = [ft.Container(comp.apagado("Nenhum concurso aberto com esse nome nesta região. Tente outra região ou outra palavra.", c, 14), padding=12)]
        else:
            resultados.controls = [
                ft.Container(
                    _dados_concurso(app, x),
                    padding=ft.Padding.symmetric(vertical=10, horizontal=6),
                    border=ft.Border.only(bottom=ft.BorderSide(1, c["borda"])),
                    on_click=lambda e, x=x: escolher(x),
                    ink=True,
                    border_radius=8,
                )
                for x in achados[:40]
            ]
        atualizar()

    async def buscar(e=None):
        estado.update(carregando=True, erro="")
        mostrar_resultados()
        try:
            estado["lista"] = await app.em_segundo_plano(app.pci.concursos_abertos, estado["regiao"])
        except ErroRede as ex:
            estado["erro"] = str(ex)
        estado["carregando"] = False
        mostrar_resultados()

    def trocar_regiao(e):
        estado["regiao"] = e.control.value
        app.page.run_task(buscar)

    def escolher(x: Concurso | None):
        estado["concurso"] = x
        montar()
        if x is None and not estado["lista"]:
            app.page.run_task(buscar)

    # passo 2: para quem e por quê
    def chip(rotulo, marcado, ao_clicar, icone=None):
        cor = c["sobre_tinta"] if marcado else c["texto"]
        return ft.Container(
            ft.Row([ft.Icon(ft.Icons.CHECK_ROUNDED if marcado else icone or ft.Icons.ADD_ROUNDED, size=15, color=cor), ft.Text(rotulo, size=13.5, weight=ft.FontWeight.W_600, color=cor)],
                   spacing=5, tight=True),
            bgcolor=c["tinta"] if marcado else c["sup2"], border_radius=999, padding=ft.Padding.only(left=10, right=14, top=8, bottom=8), on_click=ao_clicar, ink=True)

    def alternar(conjunto: str, valor: str):
        atual = estado[conjunto]
        if isinstance(atual, set):
            atual ^= {valor}
        elif valor in atual:
            atual.remove(valor)
        else:
            atual.append(valor)
        montar()

    async def carregar_turmas():
        try:
            estado["turmas"] = await app.em_segundo_plano(app.ranking.meus_grupos)
        except rk.ErroRanking as ex:
            estado["turmas"], estado["erro"] = [], str(ex)
        app.nomes_grupos.update({g["codigo"]: g["nome"] for g in estado["turmas"]})
        cods = [g["codigo"] for g in estado["turmas"]]
        estado["marcadas"] = {codigo} if codigo in cods else set(cods) if len(cods) == 1 else set()
        montar()

    async def enviar(e):
        if estado["enviando"]:
            return
        estado["enviando"] = True
        try:
            n = await app.em_segundo_plano(app.ranking.recomendar, sorted(estado["marcadas"]), estado["concurso"], recado.value or "", estado["motivos"])
        except rk.ErroRanking as ex:
            aviso.content = comp.aviso(str(ex), c, "erro")
            estado["enviando"] = False
            atualizar()
            return
        app.page.pop_dialog()
        app.msg(f"Recomendação enviada para {n} turma{'s' if n != 1 else ''}. Ela aparece no Início de cada pessoa.")
        await recarregar(app)

    acoes = ft.Row(alignment=ft.MainAxisAlignment.END, spacing=8, wrap=True)

    def montar():
        aviso.content = None
        x = estado["concurso"]
        cancelar = ft.TextButton("Cancelar", on_click=lambda e: app.page.pop_dialog())
        if x is None:
            titulo.value = "Qual concurso você recomenda?"
            regiao = ft.Dropdown(value=estado["regiao"], options=[ft.DropdownOption(key=k, text=v[0]) for k, v in REGIOES.items()], dense=True,
                                 border_radius=10, width=190, on_select=trocar_regiao)
            corpo.controls = [
                ft.Row([ft.Container(busca, expand=True), regiao], spacing=10) if app.largo else ft.Column([busca, regiao], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                resultados,
            ]
            corpo.scroll = None
            acoes.controls = [cancelar]
        else:
            titulo.value = "Recomendar para a turma"
            turmas = estado["turmas"]
            if turmas is None:
                linha_turmas: ft.Control = comp.carregando("Buscando as suas turmas…", c)
            elif not turmas:
                linha_turmas = comp.aviso("Você ainda não está em nenhuma turma. Crie uma em Grupos ou entre com o código.", c, "info")
            else:
                linha_turmas = ft.Row([chip(g["nome"], g["codigo"] in estado["marcadas"], lambda e, g=g: alternar("marcadas", g["codigo"]), ft.Icons.GROUPS_OUTLINED) for g in turmas],
                                      wrap=True, spacing=6, run_spacing=6)
            corpo.controls = [
                ft.Container(_dados_concurso(app, x), bgcolor=c["marca_suave"], border_radius=12, padding=14),
                ft.Column([comp.rotulo("Para quais turmas (toque para escolher)" if turmas and len(turmas) > 1 else "Para qual turma", c), linha_turmas], spacing=6),
                ft.Column([comp.rotulo("Por que vale a pena (opcional)", c),
                           ft.Row([chip(r, m in estado["motivos"], lambda e, m=m: alternar("motivos", m)) for m, r in instrutor.MOTIVOS], wrap=True, spacing=6, run_spacing=6)], spacing=6),
                recado,
                aviso,
            ]
            corpo.scroll = ft.ScrollMode.AUTO
            n = len(estado["marcadas"])
            enviar_bt = comp.botao(f"Recomendar para {n} turmas" if n > 1 else "Recomendar", lambda e: app.page.run_task(enviar, e), ft.Icons.SEND_ROUNDED, disabled=not n)
            acoes.controls = [cancelar, *([comp.botao_texto("Trocar o concurso", lambda e: escolher(None))] if concurso is None else []), enviar_bt]
        atualizar()

    montar()
    app.page.show_dialog(
        ft.AlertDialog(
            title=titulo,
            content=ft.Container(corpo, width=largura, height=altura),
            inset_padding=ft.Padding.symmetric(horizontal=14, vertical=16) if not app.largo else None,
            title_padding=ft.Padding.only(left=16, right=16, top=18, bottom=6) if not app.largo else None,
            content_padding=ft.Padding.symmetric(horizontal=16, vertical=8) if not app.largo else None,
            actions=[acoes],
        )
    )
    app.page.run_task(carregar_turmas)
    if concurso is None:
        app.page.run_task(buscar)

