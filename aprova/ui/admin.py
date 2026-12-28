"""Área do administrador: visão geral, usuários, grupos e comunicados."""

from __future__ import annotations

from datetime import datetime

import flet as ft

from .. import instrutor
from .. import ranking as rk
from . import comp, metas
from .tema import FONTE_TITULO

ESPACO_GRADE, CARTAO_MIN = 14, 170  # galeria de personagens: espaço entre os cartões e largura mínima de cada um
ABAS = [("geral", "Visão geral"), ("usuarios", "Usuários"), ("personagens", "Personagens"), ("grupos", "Grupos"), ("comunicados", "Comunicados"),
        ("erros", "Erros"), ("config", "Configurações")]
QUEBRAS_NUM = {"um": 0, "tres": 1000}


def _tem_personagem(u: dict) -> bool:
    from .. import avatar as av

    return isinstance(u.get("avatar"), dict) and av.tem_personagem(u["avatar"])


def _data(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        return str(iso)[:10]


class TelaAdmin:
    def __init__(self, app):
        self.app = app
        self.aba = "geral"
        self.usuarios: list[dict] | None = None
        self.grupos: list[dict] | None = None
        self.comunicados: list[dict] | None = None
        self.uso: dict | None | str = "carregando"  # espaço usado no servidor ("erro" se não deu para ver)
        self.erros: list[dict] | None | str = "carregando"  # relatórios de erro (None: servidor sem o SQL novo)
        self.erro_aberto: str | None = None
        self.pedido_personagem: dict | None = None  # o último "Pedir para criarem o personagem"
        self.filtro = ""
        self.erro: str | None = None
        self.carregando = False

    @property
    def r(self) -> rk.Ranking:
        return self.app.ranking

    def preparar(self, aba: str | None = None, **_):
        if aba in dict(ABAS):
            self.aba = aba

    def _redesenhar(self):
        self.app.recarregar_tela_sem_perder(self)

    def build(self) -> ft.Control:
        app, c = self.app, self.app.c
        if not self.r.eh_admin:
            return comp.vazio(ft.Icons.LOCK_OUTLINE, "Área do administrador", "Só administradores veem esta tela.", c)
        abas = ft.SegmentedButton(
            selected=[self.aba],
            segments=[ft.Segment(value=k, label=ft.Text(v)) for k, v in ABAS],
            show_selected_icon=False,
            on_change=self._trocar,
        )
        titulo = ft.Column(
            [
                comp.titulo("Administração", c, 34 if app.largo else 28),
                comp.apagado(f"Você entrou como administrador ({self.r.apelido}).", c, 13.5),
            ],
            spacing=2,
        )
        atualizar = ft.IconButton(ft.Icons.REFRESH, tooltip="Atualizar", on_click=lambda e: app.page.run_task(self.carregar, True))
        topo = (
            ft.Row([titulo, ft.Container(expand=True), atualizar, abas], vertical_alignment=ft.CrossAxisAlignment.CENTER)
            if app.modo_nav == "lateral"
            else ft.Column([ft.Row([titulo, ft.Container(expand=True), atualizar]), comp.abas_chips(ABAS, self.aba, self._ir_aba, c)], spacing=10)
        )
        if self.usuarios is None and not self.carregando and self.erro is None:
            app.page.run_task(self.carregar)
        if self.erro:
            corpo: ft.Control = comp.aviso(self.erro, c, "erro", comp.botao_texto("Tentar de novo", lambda e: app.page.run_task(self.carregar, True)))
        elif self.usuarios is None:
            corpo = comp.carregando("Buscando os dados do servidor…", c)
        else:
            corpo = {"geral": self._geral, "usuarios": self._usuarios, "personagens": self._personagens, "grupos": self._grupos,
                     "comunicados": self._comunicados, "erros": self._erros, "config": self._config}[self.aba]()
        return ft.Column([topo, ft.ListView([corpo, ft.Container(height=30)], expand=True)], spacing=16, expand=True)

    def _trocar(self, e):
        self._ir_aba(e.control.selected[0] if e.control.selected else "geral")

    def _ir_aba(self, aba: str) -> None:
        self.aba = aba
        self._redesenhar()

    async def carregar(self, forcar: bool = False):
        app = self.app
        self.carregando, self.erro = True, None
        if forcar:
            self.usuarios = None
            self._redesenhar()
        try:
            await app.em_segundo_plano(self.r.atualizar_perfil)
            self.usuarios = await app.em_segundo_plano(self.r.usuarios)
            self.grupos = await app.em_segundo_plano(self.r.todos_grupos)
            self.comunicados = await app.em_segundo_plano(self.r.comunicados, True)
        except rk.ErroRanking as ex:
            self.erro = str(ex)
        try:
            self.uso = await app.em_segundo_plano(self.r.uso_do_servidor)
        except rk.ErroRanking:
            self.uso = "erro"
        try:
            self.erros = await app.em_segundo_plano(self.r.erros)
        except rk.ErroRanking:
            self.erros = "erro"
        self.carregando = False
        if self.usuarios:
            app.page.run_task(self._desenhar_retratos)  # a aba Personagens abre na hora
            from .pedido_personagem import carregar_admin

            app.page.run_task(carregar_admin, self)
        if not self.r.eh_admin:
            app.montar()  # perdeu o acesso de admin
            return
        self._redesenhar()

    # ------------------------------------------------------------------ visão geral

    def _numero(self, valor: str, rotulo: str, icone, cor: str | None = None) -> ft.Control:
        c = self.app.c
        return ft.Container(
            ft.Row(
                [
                    ft.Container(ft.Icon(icone, color=cor or c["tinta"], size=22), width=44, height=44, border_radius=22, bgcolor=c["tinta_suave"], alignment=ft.Alignment.CENTER),
                    ft.Column([comp.apagado(rotulo, c, 12.5), ft.Text(valor, size=24, font_family=FONTE_TITULO, weight=ft.FontWeight.W_600, color=c["texto"])],
                              spacing=0, expand=True),  # no celular o rótulo quebra a linha em vez de sair cortado
                ],
                spacing=12,
            ),
            bgcolor=c["sup"],
            border=ft.Border.all(1, c["borda"]),
            border_radius=14,
            padding=ft.Padding.symmetric(horizontal=16, vertical=14),
            col={"um": 6, "tres": 4},
        )

    def _geral(self) -> ft.Control:
        c = self.app.c
        vg = self.r.visao_geral(self.usuarios or [])
        numeros = ft.ResponsiveRow(
            [
                self._numero(str(vg["usuarios"]), "Usuários", ft.Icons.GROUP_OUTLINED),
                self._numero(str(vg["ativos"]), "Estudaram nesta semana", ft.Icons.LOCAL_FIRE_DEPARTMENT_OUTLINED, c["marca"]),
                self._numero(str(vg["novos"]), "Novos nesta semana", ft.Icons.PERSON_ADD_ALT),
                self._numero(metas.fmt_hm_longo(vg["segundos"]), "Horas somadas na semana", ft.Icons.TIMER_OUTLINED),
                self._numero(str(vg["questoes"]), "Questões na semana", ft.Icons.TASK_ALT),
                self._numero("—" if vg["taxa"] is None else f"{vg['taxa'] * 100:.0f}%", "Acerto médio", ft.Icons.INSIGHTS_OUTLINED, c["ok"]),
            ],
            spacing=12,
            run_spacing=12,
            breakpoints=comp.quebras(self.app, QUEBRAS_NUM),
        )
        top = sorted(self.usuarios or [], key=lambda u: -u["segundos"])[:5]
        mais_ativos = comp.bloco(
            ft.Column(
                [comp.subtitulo("Mais ativos da semana", c, 17)]
                + [
                    ft.Row(
                        [
                            ft.Text(f"{i}º", size=14, weight=ft.FontWeight.W_700, color=c["tinta"], width=28),
                            ft.Text(u["apelido"], size=14.5, color=c["texto"], expand=True),
                            comp.apagado(f"{metas.fmt_hm_longo(u['segundos'])} · {u['questoes']} questões", c, 12.5),
                        ],
                        spacing=8,
                    )
                    for i, u in enumerate(top, start=1)
                    if u["segundos"] or u["questoes"]
                ]
                + ([comp.apagado("Ninguém estudou ainda nesta semana.", c, 13)] if not any(u["segundos"] or u["questoes"] for u in top) else []),
                spacing=10,
            ),
            c,
            padding=18,
            col={"um": 12, "tres": 6},
        )
        concursos = comp.bloco(
            ft.Column(
                [comp.subtitulo("Concursos mais estudados", c, 17)]
                + [
                    ft.Row([ft.Text(n, size=14.5, color=c["texto"], expand=True), comp.pilula(f"{q} pessoa{'s' if q != 1 else ''}", c["sup2"], c["texto2"], tamanho=11.5)], spacing=8)
                    for n, q in vg["concursos"]
                ]
                + ([comp.apagado("As pessoas ainda não informaram o concurso.", c, 13)] if not vg["concursos"] else []),
                spacing=10,
            ),
            c,
            padding=18,
            col={"um": 12, "tres": 6},
        )
        avisos = []
        if vg["bloqueados"]:
            avisos.append(comp.apagado(f"{vg['bloqueados']} usuário(s) bloqueado(s) no ranking.", c, 12.5))
        return ft.Column(
            [numeros, ft.ResponsiveRow([mais_ativos, concursos], spacing=14, run_spacing=14, breakpoints=comp.quebras(self.app, QUEBRAS_NUM)),
             self._espaco()] + avisos,
            spacing=16,
        )

    def _espaco(self) -> ft.Control:
        """Quanto do plano grátis do Supabase já foi usado (banco e arquivos dos grupos e fotos)."""
        c = self.app.c
        cab = [comp.subtitulo("Espaço no servidor (plano grátis)", c, 17)]
        if self.uso == "carregando":
            return comp.bloco(ft.Column(cab + [comp.apagado("Calculando…", c, 13)], spacing=10), c, padding=18)
        if self.uso is None:
            return comp.bloco(ft.Column(cab + [comp.apagado(
                "Para ver o espaço usado, rode o SQL novo (supabase/ranking.sql) no Supabase.", c, 13)], spacing=10), c, padding=18)
        if self.uso == "erro":
            return comp.bloco(ft.Column(cab + [comp.apagado("Não deu para consultar agora.", c, 13)], spacing=10), c, padding=18)

        def mb(b: int) -> str:
            v = b / 1024 / 1024
            if v >= 1024:
                g = v / 1024
                return (f"{g:.0f}" if g == int(g) else f"{g:.2f}").replace(".", ",") + " GB"
            return (f"{v:.0f}" if v >= 100 or v == int(v) else f"{v:.1f}").replace(".", ",") + " MB"

        def barra(rotulo: str, usado: int, limite: int, detalhe: str) -> ft.Control:
            frac = min(1.0, usado / limite) if limite else 0
            cor = c["erro"] if frac >= 0.9 else c["marca"] if frac >= 0.7 else c["ok"]
            return ft.Column(
                [
                    ft.Row([ft.Text(rotulo, size=14.5, color=c["texto"], expand=True),
                            comp.apagado(f"{mb(usado)} de {mb(limite)} ({frac * 100:.0f}%)", c, 12.5)]),
                    ft.ProgressBar(value=frac, color=cor, bgcolor=c["sup2"], height=8, border_radius=4),
                    comp.apagado(detalhe, c, 12),
                ],
                spacing=6,
            )

        pastas = self.uso["pastas"]
        nomes = {"anexos": "arquivos dos grupos", "avatares": "fotos de perfil"}
        detalhe = " · ".join(f"{nomes.get(k, k)}: {mb(b)} em {n} arquivo{'s' if n != 1 else ''}" for k, (b, n) in sorted(pastas.items())) or "nenhum arquivo ainda"
        linhas = [
            barra("Banco de dados", self.uso["banco"], rk.LIMITE_BANCO, "contas, ranking, grupos e mensagens"),
            barra("Arquivos", self.uso["arquivos"], rk.LIMITE_ARQUIVOS, detalhe),
        ]
        cheio = max(self.uso["banco"] / rk.LIMITE_BANCO, self.uso["arquivos"] / rk.LIMITE_ARQUIVOS)
        if cheio >= 0.8:
            linhas.append(comp.aviso("O plano grátis está quase cheio. Apague arquivos antigos dos grupos ou mude de plano no Supabase.", c, "erro"))
        return comp.bloco(ft.Column(cab + linhas, spacing=14), c, padding=18)

    # ------------------------------------------------------------------ usuários

    def _usuarios(self) -> ft.Control:
        app, c = self.app, self.app.c
        busca = ft.TextField(
            value=self.filtro,
            hint_text="Procurar por apelido ou concurso",
            prefix_icon=ft.Icons.SEARCH,
            dense=True,
            border_radius=10,
            width=min(440, (app.page.width or 480) - 32),
            on_change=lambda e: self._filtrar(e.control.value),
        )
        lista = ft.Column(spacing=0)
        self._lista_usuarios = lista
        self._preencher_usuarios()
        return ft.Column(
            [busca, comp.apagado(f"{len(self.usuarios or [])} usuários. Números desta semana.", c, 12.5), comp.bloco(lista, c, padding=6)],
            spacing=12,
        )

    def _filtrar(self, valor: str):
        self.filtro = valor or ""
        self._preencher_usuarios()
        try:
            self._lista_usuarios.update()
        except Exception:  # noqa: BLE001
            pass

    def _preencher_usuarios(self):
        c = self.app.c
        f = (self.filtro or "").lower().strip()
        itens = [u for u in (self.usuarios or []) if not f or f in u["apelido"].lower() or f in (u.get("concurso") or "").lower()]
        self._lista_usuarios.controls = [self._linha_usuario(u) for u in itens] or [comp.apagado("Ninguém encontrado.", c, 13)]

    def _linha_usuario(self, u: dict) -> ft.Control:
        app, c = self.app, self.app.c
        admin = u.get("papel") == "admin"
        from .. import avatar as av
        from .personagem import busto

        tem_foto = isinstance(u.get("avatar"), dict) and av.validar(u["avatar"])["foto"] > 0
        avatar = (
            ft.Container(busto(app, u.get("avatar"), u["apelido"], 36, u["id"]), border_radius=18, tooltip="Ver o personagem",
                         on_click=lambda e, u=u: self._ver_personagem(u))
            if _tem_personagem(u) and not u.get("bloqueado")
            else busto(app, u.get("avatar"), u["apelido"], 36, u["id"])
            if isinstance(u.get("avatar"), dict) and not u.get("bloqueado")
            else ft.Container(
                ft.Text(u["apelido"][:1].upper(), size=15, weight=ft.FontWeight.W_700, color=c["sobre_tinta"]),
                width=36,
                height=36,
                border_radius=18,
                bgcolor=c["erro"] if u.get("bloqueado") else (c["tinta"] if admin else c["texto2"]),
                alignment=ft.Alignment.CENTER,
            )
        )
        selos: list[ft.Control] = []
        if admin:
            selos.append(comp.pilula("admin", c["tinta_suave"], c["tinta"], tamanho=11))
        if u.get("instrutor") is not None:
            selos.append(comp.pilula(instrutor.titulo_do(u["instrutor"]), c["marca_suave"], c["marca_forte"], ft.Icons.SCHOOL_OUTLINED, 11))
        if u.get("bloqueado"):
            selos.append(comp.pilula("bloqueado", c["erro_suave"], c["erro"], tamanho=11))
        if u.get("voce"):
            selos.append(comp.pilula("você", c["sup2"], c["texto2"], tamanho=11))
        info = ft.Column(
            [
                ft.Row([ft.Text(u["apelido"], size=15, weight=ft.FontWeight.W_600, color=c["texto"]), *selos], spacing=6, wrap=True),
                comp.apagado(
                    "   ".join(x for x in (u.get("concurso") or "", f"desde {_data(u.get('criado_em'))}", f"{metas.fmt_hm_longo(u['segundos'])} na semana", f"{u['questoes']} questões") if x),
                    c,
                    12.5,
                ),
            ],
            spacing=2,
            expand=True,
        )
        menu = ft.PopupMenuButton(
            icon=ft.Icons.MORE_VERT,
            tooltip="Ações",
            disabled=bool(u.get("voce")),
            items=[
                ft.PopupMenuItem(
                    content="Mudar o selo de instrutor" if u.get("instrutor") is not None else "Tornar instrutor",
                    icon=ft.Icons.SCHOOL_OUTLINED,
                    on_click=lambda e, u=u: self._dialogo_instrutor(u),
                ),
                *(
                    [ft.PopupMenuItem(content="Tirar de instrutor", icon=ft.Icons.PERSON_REMOVE_OUTLINED, on_click=lambda e, u=u: app.page.run_task(self._acao, "tirar_instrutor", u))]
                    if u.get("instrutor") is not None
                    else []
                ),
                ft.PopupMenuItem(
                    content="Tirar de administrador" if admin else "Tornar administrador",
                    icon=ft.Icons.REMOVE_MODERATOR_OUTLINED if admin else ft.Icons.ADD_MODERATOR_OUTLINED,
                    on_click=lambda e, u=u: app.page.run_task(self._acao, "papel", u),
                ),
                ft.PopupMenuItem(
                    content="Desbloquear no ranking" if u.get("bloqueado") else "Bloquear no ranking",
                    icon=ft.Icons.LOCK_OPEN if u.get("bloqueado") else ft.Icons.BLOCK,
                    on_click=lambda e, u=u: app.page.run_task(self._acao, "bloqueio", u),
                ),
            ]
            + (
                [ft.PopupMenuItem(content="Tirar a foto de perfil", icon=ft.Icons.HIDE_IMAGE_OUTLINED, on_click=lambda e, u=u: app.page.run_task(self._acao, "foto", u))]
                if tem_foto
                else []
            ),
        )
        return ft.Container(
            ft.Row([avatar, info, menu], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            border=ft.Border.only(bottom=ft.BorderSide(1, c["borda"])),
        )

    def _dialogo_instrutor(self, u: dict) -> None:
        """Libera alguém para recomendar concursos, com a matéria que aparece do lado do nome."""
        app, c = self.app, self.app.c
        area = ft.TextField(label="Matéria ou curso (opcional)", hint_text="Ex.: Português", value=(u.get("instrutor") or {}).get("area", ""), max_length=instrutor.MAX_AREA,
                            border_radius=10, dense=True, autofocus=True, on_submit=lambda e: app.page.run_task(salvar, e))
        aviso = ft.Container()
        atual = u.get("instrutor") or {}
        titulo = ft.Dropdown(label="Como aparece", value=atual.get("titulo") or instrutor.TITULOS[0], options=[ft.DropdownOption(key=t, text=t) for t in instrutor.TITULOS],
                             border_radius=10, dense=True, width=170)

        async def salvar(e):
            try:
                await app.em_segundo_plano(self.r.definir_instrutor, u["id"], area.value or "", titulo.value or instrutor.TITULOS[0])
            except rk.ErroRanking as ex:
                aviso.content = comp.aviso(str(ex), c, "erro")
                app.page.update()
                return
            app.page.pop_dialog()
            app.msg(f"{u['apelido']} já pode recomendar concursos para as turmas em que está.")
            self.usuarios = await app.em_segundo_plano(self.r.usuarios)
            self._redesenhar()

        app.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(f"{u['apelido']}: liberar para recomendar", font_family=FONTE_TITULO, size=21),
                content=ft.Container(
                    ft.Column([comp.apagado("O instrutor recomenda concursos para as turmas em que está. As recomendações aparecem no Início dos alunos, em Concursos e na conversa do grupo, "
                                            "e o nome ganha este selo:", c, 13.5),
                               ft.Row([titulo, ft.Container(area, expand=True)], spacing=10, vertical_alignment=ft.CrossAxisAlignment.START) if app.largo
                               else ft.Column([titulo, area], spacing=10, tight=True), aviso], spacing=14, tight=True),
                    width=min(460, (app.page.width or 500) - 48),
                ),
                actions=[ft.TextButton("Cancelar", on_click=lambda e: app.page.pop_dialog()), comp.botao("Salvar", lambda e: app.page.run_task(salvar, e), ft.Icons.CHECK)],
            )
        )

    async def _acao(self, tipo: str, u: dict):
        app = self.app
        try:
            if tipo == "papel":
                novo = "aluno" if u.get("papel") == "admin" else "admin"
                await app.em_segundo_plano(self.r.definir_papel, u["id"], novo)
                app.msg(f"{u['apelido']} agora é {'administrador' if novo == 'admin' else 'aluno'}.")
            elif tipo == "tirar_instrutor":
                await app.em_segundo_plano(self.r.definir_instrutor, u["id"], None)
                app.msg(f"{u['apelido']} não recomenda mais concursos. O que já tinha recomendado vira uma mensagem comum no grupo.")
            elif tipo == "foto":
                await app.em_segundo_plano(self.r.tirar_foto_de, u["id"])
                app.msg(f"A foto de perfil de {u['apelido']} foi apagada. O personagem continua.")
            else:
                await app.em_segundo_plano(self.r.bloquear, u["id"], not u.get("bloqueado"))
                app.msg(f"{u['apelido']} {'desbloqueado' if u.get('bloqueado') else 'bloqueado'} no ranking.")
        except rk.ErroRanking as ex:
            app.msg(str(ex))
            return
        self.usuarios = await app.em_segundo_plano(self.r.usuarios)
        self._redesenhar()

    # ------------------------------------------------------------------ personagens

    async def _desenhar_retratos(self):
        """Desenha os bonecos em segundo plano (a galeria abre sem travar, mesmo com muita gente)."""
        from .personagem import img_retrato

        def desenhar(lista):
            for u in lista:
                img_retrato(u["avatar"], 2, 40)

        try:
            await self.app.em_segundo_plano(desenhar, [u for u in (self.usuarios or []) if _tem_personagem(u)])
        except Exception:  # noqa: BLE001 - só adianta trabalho; a galeria desenha o que faltar
            pass

    def _personagens(self) -> ft.Control:
        c = self.app.c
        busca = ft.TextField(
            value=self.filtro,
            hint_text="Procurar por apelido ou concurso",
            prefix_icon=ft.Icons.SEARCH,
            dense=True,
            border_radius=10,
            on_change=lambda e: self._filtrar_personagens(e.control.value),
        )
        com = [u for u in (self.usuarios or []) if _tem_personagem(u)]
        sem = len(self.usuarios or []) - len(com)
        resumo = f"{len(com)} personagen{'s' if len(com) != 1 else ''}"
        if sem:
            resumo += f" · {sem} pessoa{'s' if sem != 1 else ''} sem personagem (nos grupos aparece{'m' if sem != 1 else ''} com um sorteado)"
        self._grade_personagens = ft.Row(wrap=True, spacing=ESPACO_GRADE, run_spacing=ESPACO_GRADE, vertical_alignment=ft.CrossAxisAlignment.START)
        self._preencher_personagens()
        from .pedido_personagem import linha_admin

        pedir = linha_admin(self, sem)
        return ft.Column(
            [*([pedir] if pedir else []), busca, comp.apagado(resumo + ". Clique num personagem para ver de perto, acenar, pular e dançar.", c, 12.5),
             self._grade_personagens],
            spacing=12,
        )

    def _filtrar_personagens(self, valor: str):
        self.filtro = valor or ""
        self._preencher_personagens()
        try:
            self._grade_personagens.update()
        except Exception:  # noqa: BLE001
            pass

    def _preencher_personagens(self):
        c = self.app.c
        f = (self.filtro or "").lower().strip()
        itens = [u for u in (self.usuarios or []) if _tem_personagem(u) and (not f or f in u["apelido"].lower() or f in (u.get("concurso") or "").lower())]
        self._grade_personagens.controls = [self._cartao_personagem(u) for u in itens] or [
            comp.apagado("Ninguém encontrado." if f else "Ninguém criou personagem ainda.", c, 13)
        ]

    def _largura_cartao(self) -> float:
        """Os cartões se esticam para preencher a linha toda (sem sobrar espaço na direita)."""
        largura = max(300.0, self.app.largura_conteudo - 4)
        n = max(2, int((largura + ESPACO_GRADE) // (CARTAO_MIN + ESPACO_GRADE)))
        return (largura - (n - 1) * ESPACO_GRADE) / n

    def _cartao_personagem(self, u: dict) -> ft.Control:
        c = self.app.c
        from .personagem import _pixel, img_retrato

        selos: list[ft.Control] = []
        if u.get("papel") == "admin":
            selos.append(comp.pilula("admin", c["tinta_suave"], c["tinta"], tamanho=10.5))
        if u.get("bloqueado"):
            selos.append(comp.pilula("bloqueado", c["erro_suave"], c["erro"], tamanho=10.5))
        if u.get("voce"):
            selos.append(comp.pilula("você", c["sup2"], c["texto2"], tamanho=10.5))
        largura = self._largura_cartao()
        lado = min(160 if largura < 200 else 240, largura - 18)
        escala = 3 if lado >= 240 else 2
        figura = ft.Stack(
            [
                ft.Container(_pixel(img_retrato(u["avatar"], escala, 40), lado, lado, ajuste=ft.BoxFit.CONTAIN), border_radius=12,
                             clip_behavior=ft.ClipBehavior.ANTI_ALIAS, width=lado, height=lado),
                # selos por cima da imagem: todos os cartões ficam da mesma altura
                *([ft.Container(ft.Row(selos, spacing=4), left=6, top=6)] if selos else []),
            ],
            width=lado,
            height=lado,
        )
        return ft.Container(
            ft.Column(
                [
                    figura,
                    ft.Text(u["apelido"], size=14, weight=ft.FontWeight.W_600, color=c["texto"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    comp.apagado(u.get("concurso") or "sem concurso", c, 12),
                ],
                spacing=3,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                tight=True,
            ),
            width=largura,
            padding=ft.Padding.only(left=9, right=9, top=9, bottom=10),
            border_radius=16,
            bgcolor=c["sup"],
            border=ft.Border.all(1, c["borda"]),
            on_click=lambda e, u=u: self._ver_personagem(u),
            ink=True,
            tooltip=f"Ver o personagem de {u['apelido']}",
        )

    def _ver_personagem(self, u: dict):
        """Janela com o personagem grande no cenário (acena, pula e dança) e as escolhas dele."""
        app, c = self.app, self.app.c
        from .. import avatar as av
        from .personagem import busto, descricao, vitrine

        cfg = av.validar(u["avatar"])
        estreito = (app.largura or 900) < 820
        palco = vitrine(app, cfg, 256 if estreito else 384)
        linhas = [
            ft.Row([ft.Text(rot, size=12.5, color=c["texto2"], width=82), ft.Text(val, size=13.5, color=c["texto"], expand=True)],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)
            for rot, val in descricao(cfg)
        ]
        detalhes: list[ft.Control] = [*linhas]
        if cfg["usar_foto"] and cfg["foto"]:
            detalhes.append(comp.apagado("Usa foto no perfil; nos grupos, a sala da turma mostra este personagem.", c, 12.5))
        if cfg["foto"] and not u.get("voce"):
            async def tirar(e):
                app.page.pop_dialog()
                await self._acao("foto", u)

            detalhes.append(ft.Row([comp.botao_texto("Tirar a foto de perfil", tirar, ft.Icons.HIDE_IMAGE_OUTLINED)]))
        lado = ft.Column(detalhes, spacing=8, tight=True, expand=not estreito)
        corpo = ft.Column([palco, lado], spacing=14, tight=True) if estreito else ft.Row([palco, lado], spacing=22,
                                                                                            vertical_alignment=ft.CrossAxisAlignment.CENTER)
        info = " · ".join(x for x in (u.get("concurso") or "", f"desde {_data(u.get('criado_em'))}") if x)
        app.page.show_dialog(
            ft.AlertDialog(
                title=ft.Row(
                    [busto(app, u.get("avatar"), u["apelido"], 40, u["id"]),
                     ft.Column([ft.Text(u["apelido"], font_family=FONTE_TITULO, size=21), comp.apagado(info, c, 12.5)], spacing=0, tight=True)],
                    spacing=12,
                ),
                content=ft.Container(corpo, width=min(760, (app.largura or 900) - 48)),
                actions=[ft.TextButton("Fechar", on_click=lambda e: app.page.pop_dialog())],
                scrollable=True,
            )
        )

    # ------------------------------------------------------------------ grupos

    def _grupos(self) -> ft.Control:
        app, c = self.app, self.app.c
        grupos = self.grupos or []
        if not grupos:
            return comp.vazio(ft.Icons.GROUPS_OUTLINED, "Nenhum grupo ainda", "Os alunos criam grupos na tela Grupos.", c)
        linhas = []
        for g in grupos:
            linhas.append(
                ft.Container(
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.GROUPS_OUTLINED, color=c["tinta"]),
                            ft.Column(
                                [ft.Text(g["nome"], size=15, weight=ft.FontWeight.W_600, color=c["texto"]),
                                 comp.apagado(f"código {g['codigo']}   {g['membros']} membro{'s' if g['membros'] != 1 else ''}   criado em {_data(g.get('criado_em'))}", c, 12.5)],
                                spacing=2,
                                expand=True,
                            ),
                            ft.IconButton(ft.Icons.FORUM_OUTLINED, tooltip="Ver o fórum do grupo (você pode fixar e apagar mensagens)", on_click=lambda e, g=g: app.ir("grupos", codigo=g["codigo"])),
                            ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Apagar grupo", on_click=lambda e, g=g: self._confirmar_apagar_grupo(g)),
                        ],
                        spacing=12,
                    ),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    border=ft.Border.only(bottom=ft.BorderSide(1, c["borda"])),
                )
            )
        return comp.bloco(ft.Column(linhas, spacing=0), c, padding=6)

    def _confirmar_apagar_grupo(self, g: dict):
        app = self.app

        async def apagar(e):
            app.page.pop_dialog()
            try:
                await app.em_segundo_plano(self.r.apagar_grupo, g["codigo"])
                self.grupos = await app.em_segundo_plano(self.r.todos_grupos)
            except rk.ErroRanking as ex:
                app.msg(str(ex))
                return
            app.msg(f"Grupo {g['nome']} apagado.")
            self._redesenhar()

        app.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(f"Apagar o grupo {g['nome']}?"),
                content=ft.Text("Os membros saem do grupo e o fórum dele é apagado. As contas e os números de cada pessoa continuam.", size=14.5),
                actions=[ft.TextButton("Cancelar", on_click=lambda e: app.page.pop_dialog()), ft.FilledButton("Apagar", on_click=apagar)],
            )
        )

    # ------------------------------------------------------------------ comunicados

    def _config(self) -> ft.Control:
        return ft.Column([self._config_giphy(), self._config_modelos()], spacing=16)

    def _config_modelos(self) -> ft.Control:
        """Modelos do Claude que aparecem em Ajustes → Explicações com IA (o primeiro é o padrão)."""
        from .ajustes import MODELOS, ler_modelos, modelos_ia

        app, c = self.app, self.app.c
        campo = ft.TextField(
            label="Um modelo por linha: id | nome que aparece",
            value="\n".join(f"{i} | {r}" for i, r in modelos_ia(app)),
            multiline=True,
            min_lines=3,
            max_lines=8,
            border_radius=10,
        )

        async def salvar(e):
            import json

            lista = ler_modelos(campo.value or "")
            if not lista:
                app.msg("Escreva pelo menos um modelo, no formato: claude-haiku-5-5 | Claude Haiku 5.5")
                return
            try:
                await app.em_segundo_plano(self.r.config_salvar, "modelos_ia", json.dumps(lista, ensure_ascii=False))
            except rk.ErroRanking as ex:
                app.msg(str(ex))
                return
            app.sessao.set("modelos_ia", [list(m) for m in lista])
            app.msg(f"Lista salva: {len(lista)} modelo(s). Chega para todos na próxima abertura do app.")

        def padrao(e):
            campo.value = "\n".join(f"{i} | {r}" for i, r in MODELOS)
            campo.update()

        return comp.bloco(
            ft.Column(
                [
                    comp.subtitulo("Modelos da IA (Claude)", c, 18),
                    comp.apagado("Quando a Anthropic lançar modelos novos (ou aposentar um), troque aqui: a lista chega para todo mundo "
                                 "sem precisar de versão nova do app. O primeiro da lista é o padrão; quem estava num modelo que saiu "
                                 "da lista passa para ele. Os nomes dos modelos estão em docs.claude.com.", c, 13.5),
                    campo,
                    ft.Row([comp.botao("Salvar", salvar, ft.Icons.SAVE_OUTLINED), comp.botao_texto("Voltar para a lista padrão", padrao, ft.Icons.RESTART_ALT)],
                           spacing=10),
                ],
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            c,
            padding=20,
        )

    def _config_giphy(self) -> ft.Control:
        """Chave do GIPHY (busca de GIFs e figurinhas animadas nos grupos)."""
        app, c = self.app, self.app.c
        atual = self.r._giphy or ""
        campo = ft.TextField(
            label="Chave da API do GIPHY",
            value=atual,
            password=True,
            can_reveal_password=True,
            dense=True,
            border_radius=10,
            expand=True,
        )

        async def carregar_atual():
            valor = await app.em_segundo_plano(self.r.chave_giphy)
            if valor and not campo.value:
                campo.value = valor
                try:
                    campo.update()
                except Exception:  # noqa: BLE001
                    pass

        async def salvar(e):
            try:
                await app.em_segundo_plano(self.r.config_salvar, "giphy", campo.value or "")
            except rk.ErroRanking as ex:
                app.msg(str(ex))
                return
            self.r._giphy = (campo.value or "").strip() or None
            app.msg("Chave salva. A busca de GIFs já funciona para todo mundo." if self.r._giphy else "Chave removida: a busca de GIFs foi desligada.")

        if not self.r._giphy:
            app.page.run_task(carregar_atual)
        passos = ft.Column(
            [
                comp.texto("Como pegar a chave (grátis, uns 3 minutos):", c, 14, peso=ft.FontWeight.W_600),
                comp.apagado("1. Entre em developers.giphy.com e crie uma conta (ou entre na sua).", c, 13.5),
                comp.apagado("2. Clique em Create an API Key, escolha API (não SDK), dê o nome Aprova e aceite os termos.", c, 13.5),
                comp.apagado("3. Copie a API Key que aparece e cole aqui.", c, 13.5),
                comp.botao_texto("Abrir developers.giphy.com", url="https://developers.giphy.com/dashboard/", icone=ft.Icons.OPEN_IN_NEW),
            ],
            spacing=4,
        )
        return comp.bloco(
            ft.Column(
                [
                    comp.subtitulo("Busca de GIFs nos grupos", c, 18),
                    comp.apagado(
                        "As figurinhas do Aprova e o envio de fotos e arquivos funcionam sem nada. Para buscar GIFs e figurinhas animadas, "
                        "o Aprova usa o GIPHY, que pede uma chave. Ela vale para todos e fica guardada no servidor; só administradores mudam.",
                        c,
                        13.5,
                    ),
                    ft.Row([campo, comp.botao("Salvar", salvar, ft.Icons.SAVE_OUTLINED)], spacing=10),
                    passos,
                ],
                spacing=12,
            ),
            c,
            padding=20,
        )

    # ------------------------------------------------------------------ erros

    def _erros(self) -> ft.Control:
        """Relatórios de erro de quem deixou enviar (Ajustes → Geral), agrupados: o mesmo erro numa linha só."""
        app, c = self.app, self.app.c
        cab = [comp.subtitulo("Erros nos aparelhos das pessoas", c, 18),
               comp.apagado("Chegam de quem ligou “Enviar relatórios de erro” nos Ajustes. Vai só o erro técnico (versão, sistema, tela e o "
                            "rastro), sem dados pessoais. O mesmo erro aparece numa linha só, com quantas vezes aconteceu. "
                            "Os relatórios somem sozinhos depois de 90 dias.", c, 13)]
        if self.erros == "carregando":
            return comp.bloco(ft.Column(cab + [comp.apagado("Buscando…", c, 13)], spacing=10), c, padding=20)
        if self.erros is None:
            return comp.bloco(ft.Column(cab + [comp.aviso("Para receber os relatórios, rode o SQL novo (supabase/ranking.sql) no Supabase.", c)],
                                        spacing=10), c, padding=20)
        if self.erros == "erro":
            return comp.bloco(ft.Column(cab + [comp.apagado("Não deu para buscar agora.", c, 13)], spacing=10), c, padding=20)
        grupos: dict[str, dict] = {}
        for e in self.erros:
            g = grupos.setdefault(e["assinatura"], {**e, "vezes": 0, "versoes": set(), "sistemas": set(), "telas": set(), "ultimo": e["criado_em"]})
            g["vezes"] += 1
            g["versoes"].add(e.get("versao") or "?")
            g["sistemas"].add(e.get("sistema") or "?")
            if e.get("onde"):
                g["telas"].add(e["onde"])
        if not grupos:
            return comp.bloco(ft.Column(cab + [comp.aviso("Nenhum erro relatado. Tudo tranquilo por aqui.", c, "ok")], spacing=10), c, padding=20)

        def alternar(chave):
            self.erro_aberto = None if self.erro_aberto == chave else chave
            self._redesenhar()

        async def resolver(chave):
            try:
                await app.em_segundo_plano(self.r.apagar_erros, chave)
                self.erros = await app.em_segundo_plano(self.r.erros)
            except rk.ErroRanking as ex:
                app.msg(str(ex))
                return
            app.msg("Erro marcado como resolvido.")
            self._redesenhar()

        linhas: list[ft.Control] = []
        ordem = sorted(grupos.items(), key=lambda kv: kv[1]["ultimo"], reverse=True)  # o mais recente primeiro...
        ordem.sort(key=lambda kv: -kv[1]["vezes"])  # ...e o que mais acontece no topo
        for chave, g in ordem:
            quando = str(g["ultimo"])[:16].replace("T", " ")
            info = ft.Column(
                [
                    ft.Text(g["mensagem"], size=14.5, weight=ft.FontWeight.W_600, color=c["texto"], selectable=True),
                    comp.apagado(f"{g['vezes']}× · último em {quando} · versão {', '.join(sorted(g['versoes']))} · "
                                 f"{', '.join(sorted(g['sistemas']))}" + (f" · tela: {', '.join(sorted(g['telas']))}" if g["telas"] else ""), c, 12.5),
                ],
                spacing=2,
                expand=True,
            )
            acoes = ft.Row([
                comp.botao_texto("Ver rastro" if self.erro_aberto != chave else "Esconder", lambda e, k=chave: alternar(k), ft.Icons.CODE),
                comp.botao_texto("Resolvido", lambda e, k=chave: app.page.run_task(resolver, k), ft.Icons.CHECK),
            ], spacing=0, tight=True)
            filhos: list[ft.Control] = [ft.Row([info, acoes], vertical_alignment=ft.CrossAxisAlignment.START)]
            if self.erro_aberto == chave:
                filhos.append(ft.Container(ft.Text(g.get("detalhe") or "(sem rastro)", size=12, font_family="monospace", selectable=True, color=c["texto"]),
                                           bgcolor=c["sup2"], border_radius=10, padding=12))
            linhas.append(ft.Container(ft.Column(filhos, spacing=8), padding=ft.Padding.symmetric(vertical=10),
                                       border=ft.Border.only(bottom=ft.BorderSide(1, c["borda"]))))
        return comp.bloco(ft.Column(cab + linhas, spacing=6), c, padding=20)

    def _comunicados(self) -> ft.Control:
        app, c = self.app, self.app.c
        titulo = ft.TextField(label="Título", hint_text="Ex.: Simulado coletivo no sábado", max_length=80, dense=True, border_radius=10)
        texto = ft.TextField(label="Mensagem", hint_text="Aparece na tela Início de todos que têm conta.", multiline=True, min_lines=3, max_lines=6, max_length=1000, border_radius=10)

        async def publicar(e):
            try:
                await app.em_segundo_plano(self.r.criar_comunicado, titulo.value or "", texto.value or "")
                self.comunicados = await app.em_segundo_plano(self.r.comunicados, True)
            except rk.ErroRanking as ex:
                app.msg(str(ex))
                return
            app.msg("Comunicado publicado.")
            self._redesenhar()

        form = comp.bloco(
            ft.Column([comp.subtitulo("Novo comunicado", c, 17), titulo, texto, ft.Row([comp.botao("Publicar", publicar, ft.Icons.CAMPAIGN_OUTLINED)])], spacing=10),
            c,
            padding=18,
        )
        linhas: list[ft.Control] = []
        for m in self.comunicados or []:
            linhas.append(
                ft.Container(
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(m["titulo"], size=15, weight=ft.FontWeight.W_600, color=c["texto"] if m["ativo"] else c["texto2"]),
                                    comp.apagado(m["texto"], c, 13, max_lines=3, overflow=ft.TextOverflow.ELLIPSIS),
                                    comp.apagado(f"{_data(m.get('criado_em'))} · {'aparecendo para todos' if m['ativo'] else 'escondido'}", c, 12),
                                ],
                                spacing=3,
                                expand=True,
                            ),
                            ft.Switch(value=bool(m["ativo"]), tooltip="Mostrar para todos", on_change=lambda e, m=m: app.page.run_task(self._ativar, m, e.control.value)),
                            ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Apagar", on_click=lambda e, m=m: app.page.run_task(self._apagar_comunicado, m)),
                        ],
                        spacing=10,
                    ),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    border=ft.Border.only(bottom=ft.BorderSide(1, c["borda"])),
                )
            )
        lista = comp.bloco(ft.Column(linhas, spacing=0), c, padding=6) if linhas else comp.apagado("Nenhum comunicado ainda.", c, 13)
        return ft.Column([form, comp.subtitulo("Publicados", c, 17), lista], spacing=14)

    async def _ativar(self, m: dict, valor: bool):
        try:
            await self.app.em_segundo_plano(self.r.ativar_comunicado, m["id"], bool(valor))
            self.comunicados = await self.app.em_segundo_plano(self.r.comunicados, True)
        except rk.ErroRanking as ex:
            self.app.msg(str(ex))
        self._redesenhar()

    async def _apagar_comunicado(self, m: dict):
        try:
            await self.app.em_segundo_plano(self.r.apagar_comunicado, m["id"])
            self.comunicados = await self.app.em_segundo_plano(self.r.comunicados, True)
        except rk.ErroRanking as ex:
            self.app.msg(str(ex))
        self._redesenhar()
