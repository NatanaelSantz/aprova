"""Testes das partes sem interface: leitura do site, PDFs, gabarito e banco.

Rode com:  python -m pytest -q tests
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
FIX = RAIZ / "tests" / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def fixtures():
    if not (FIX / "escrevente-tj-sp-2023.pdf").exists():
        import gerar_fixtures  # noqa: F401

        gerar_fixtures.main()


def test_concursos_abertos(tmp_path):
    from aprova.pci import ClientePCI

    c = ClientePCI(cache_dir=tmp_path, fixtures=str(FIX))
    itens = c.concursos_abertos("sudeste")
    assert len(itens) == 12
    tj = itens[0]
    assert tj.uf == "SP" and tj.vagas == "132 vagas" and tj.salario.startswith("até R$")
    assert tj.prazo_inicio == "2026-10-28" and tj.prazo_fim == "2026-12-10"
    assert {i.uf for i in itens} == {"SP", "RJ", "MG"}


def test_edital_e_provas(tmp_path):
    from aprova.pci import ClientePCI

    c = ClientePCI(cache_dir=tmp_path, fixtures=str(FIX))
    tj = c.concursos_abertos("sudeste")[0]
    ed = c.edital(tj.url)
    assert ed.provas_url.endswith("/provas/tj-sp") and ed.pdfs
    assert ed.taxa_resumo == "R$ 85,00 a R$ 110,00" and ed.taxa.startswith("As taxas de inscrição são de R$ 85,00")
    assert ed.salario_resumo == "R$ 6.043,00 a R$ 9.856,95"
    assert [(x["cargo"], x["vagas"], x["salario"], x["taxa"]) for x in ed.cargos] == [
        ("Escrevente Técnico Judiciário", "100 vagas", "R$ 6.043,00", "R$ 85,00"), ("Oficial de Justiça", "32 vagas", "R$ 9.856,95", "R$ 110,00")]
    itens, paginas = c.provas(ed.provas_url)
    assert len(itens) == 5 and paginas == 1 and itens[0].banca == "VUNESP"
    arquivos, navegador = c.arquivos_prova(itens[0].url)
    assert navegador and [a.tipo for a in arquivos] == ["prova", "gabarito"]


def test_taxa_de_inscricao():
    """1.34: o valor para fazer a prova (taxa de inscrição) sai da notícia do concurso, sem confundir com o salário."""
    from aprova.pci import taxa_inscricao as taxa

    assert taxa(["As inscrições ficam abertas até 10/12. As taxas variam de R$ 32,00 a R$ 80,00. O pedido de isenção vai até 20/11."]) == \
        ("As taxas variam de R$ 32,00 a R$ 80,00.", "R$ 32,00 a R$ 80,00")
    assert taxa(["As taxas são de R$ 60,93 para nível fundamental, R$ 79,42 para nível médio e R$ 106,62 para nível superior."])[1] == "R$ 60,93 a R$ 106,62"
    assert taxa(["As taxas de inscrição variam conforme o cargo ( R$ 48,00 para fundamental, R$ 55,00 para médio/técnico, R$ 78,00 para superior)."])[1] == \
        "R$ 48,00 a R$ 78,00"
    assert taxa(["Os salários variam de R$ 1.512,00 a R$ 13.359,00. A taxa de inscrição é de R$ 85,00."]) == ("A taxa de inscrição é de R$ 85,00.", "R$ 85,00")
    assert taxa(["O salário é de R$ 4.000,00 e a taxa custa R$ 120,00."])[1] == "R$ 120,00"
    assert taxa(["As inscrições são gratuitas e vão até 5 de dezembro."])[1] == "Grátis"
    assert taxa(["Os salários chegam a R$ 9.717,00.", "A isenção da taxa vale para doadores de sangue."]) == ("", "")


def test_cargos_salario_e_inscricao_de_cada_cargo():
    """1.35: cada cargo da notícia com vagas, escolaridade e a taxa do nível dele; a faixa de salário sem os benefícios."""
    from aprova.pci import parse_edital

    campinas = """<article id="noticia"><h1 itemprop="headline">SETEC</h1><div itemprop="articleBody">
    <p>A SETEC abriu concurso. As vagas são para os seguintes cargos:</p>
    <ul><li>Agente de Apoio Operacional (6 vagas + CR)</li><li>Motorista Especializado (3 vagas + CR)</li></ul>
    <p>Ensino médio/técnico</p><ul><li>Agente Administrativo (8 vagas + CR)</li><li>Técnico em Segurança do Trabalho (1 vaga + CR)</li></ul>
    <p>Ensino superior</p><ul><li>Analista Técnico (Informática) (1 vaga + CR)</li><li>Assistente Social (CR)</li></ul>
    <p>Os salários iniciais variam de R$ 2.571,28 a R$ 10.428,05, mais vale-alimentação de R$ 2.150,12.</p>
    <p>As inscrições vão até 30/09. As taxas de inscrição variam conforme o cargo ( R$ 48,00 para fundamental, R$ 55,00 para médio/técnico, R$ 78,00 para superior).</p>
    </div></article>"""
    ed = parse_edital(campinas, "x")
    assert ed.salario_resumo == "R$ 2.571,28 a R$ 10.428,05"  # o vale-alimentação não entra
    assert [(x["cargo"], x["nivel"], x["taxa"]) for x in ed.cargos] == [
        ("Agente de Apoio Operacional", "Fundamental", "R$ 48,00"), ("Motorista Especializado", "Fundamental", "R$ 48,00"),
        ("Agente Administrativo", "Médio/técnico", "R$ 55,00"), ("Técnico em Segurança do Trabalho", "Médio/técnico", "R$ 55,00"),
        ("Analista Técnico (Informática)", "Superior", "R$ 78,00"), ("Assistente Social", "Superior", "R$ 78,00")]
    assert ed.cargos[-1]["vagas"] == "cadastro reserva"

    suzano = """<article id="noticia"><div itemprop="articleBody"><p>Os cargos de nível fundamental são:</p><ul><li>Merendeira (5 vagas)</li></ul>
    <p><strong>Nível superior:</strong></p><ul><li>Contador (1 vaga)</li></ul>
    <p>As taxas são de R$ 60,93 para nível fundamental e R$ 106,62 para nível superior.</p></div></article>"""
    assert [(x["cargo"], x["taxa"]) for x in parse_edital(suzano, "x").cargos] == [("Merendeira", "R$ 60,93"), ("Contador", "R$ 106,62")]

    # só a faixa: os cargos aparecem sem inventar a taxa de cada um
    leme = """<article id="noticia"><div itemprop="articleBody"><p>Os cargos são:</p><ul><li>Biólogo (1 vaga)</li><li>Médico do Trabalho (CR)</li></ul>
    <p>As taxas variam de R$ 32,00 a R$ 80,00.</p></div></article>"""
    ed = parse_edital(leme, "x")
    assert ed.taxa_resumo == "R$ 32,00 a R$ 80,00" and [x["taxa"] for x in ed.cargos] == ["", ""]
    # uma taxa só vale para todos
    unica = """<article id="noticia"><div itemprop="articleBody"><ul><li>Escrevente - 100 vagas - R$ 6.043,00</li></ul>
    <p>A taxa de inscrição é de R$ 85,00.</p><ul><li>Prova objetiva em 10 de janeiro</li></ul></div></article>"""
    ed = parse_edital(unica, "x")
    assert [(x["cargo"], x["salario"], x["taxa"]) for x in ed.cargos] == [("Escrevente", "R$ 6.043,00", "R$ 85,00")]


def test_prazos():
    from aprova.pci import interpretar_prazo

    assert interpretar_prazo("03 a 06/11/2026") == ("2026-11-03", "2026-11-06")
    assert interpretar_prazo("Prorrogado até 13/10/2026") == (None, "2026-10-13")
    assert interpretar_prazo("01/12/2026 a 07/01/2027") == ("2026-12-01", "2027-01-07")


def test_questoes_do_pdf():
    from aprova import pdfprova

    r = pdfprova.extrair_questoes(FIX / "escrevente-tj-sp-2023.pdf")
    assert [q.numero for q in r.questoes] == list(range(1, 9))
    assert all(len(q.alternativas) == 5 for q in r.questoes)
    assert r.questoes[0].texto_base.startswith("A leitura diária")
    assert r.questoes[3].disciplina == "Informática"
    assert "CONCURSO PÚBLICO" not in r.questoes[-1].enunciado


def test_gabarito_por_cargo():
    from aprova import pdfprova

    g = pdfprova.ler_gabarito_pdf(FIX / "gabaritos.pdf", 8, "Escrevente Técnico Judiciário")
    assert g == {1: "B", 2: "C", 3: "A", 4: "B", 5: "C", 6: "C", 7: "C", 8: "B"}
    assert pdfprova.gabarito_de_texto_livre("1A 2b 3-x") == {1: "A", 2: "B", 3: "*"}


def test_importar_e_estatisticas(tmp_path, monkeypatch):
    from aprova import config, db, importador

    monkeypatch.setattr(config, "PROVAS_DIR", tmp_path / "provas")
    banco = db.Banco(tmp_path / "t.db")
    aj = config.Ajustes(tmp_path / "aj.json")
    res = importador.importar(banco, aj, FIX / "escrevente-tj-sp-2023.pdf", FIX / "gabaritos.pdf", {"cargo": "Escrevente Técnico Judiciário"})
    assert res["modo"] == "questoes" and res["n_gabarito"] == 8
    t = banco.iniciar_tentativa(res["prova_id"], "simulado")
    banco.registrar_resposta(t, 1, "Língua Portuguesa", "B", True)
    banco.registrar_resposta(t, 2, "Língua Portuguesa", "A", False)
    banco.finalizar_tentativa(t, 60, 1, 2)
    est = banco.estatisticas()
    assert est["respondidas"] == 2 and est["taxa"] == 0.5 and est["sequencia"] == 1
    assert banco.prioridades()[0]["disciplina"] == "Língua Portuguesa"


def test_ajuda_sem_internet(monkeypatch):
    from aprova import ajuda, config

    monkeypatch.setattr(config, "FIXTURES_DIR", str(FIX))
    q = {"enunciado": "A palavra 'rapidamente' expressa circunstância de:", "alternativas": {"A": "lugar", "B": "modo"}, "disciplina": "Língua Portuguesa"}
    dados = ajuda.obter_ajuda(q, "dica", None)
    assert dados["fontes"] and "Como pensar" in dados["texto"] and "rapidamente" in dados["consulta"]


def test_montar_simulado(tmp_path, monkeypatch):
    from aprova import amostras, config, db, importador, montador

    monkeypatch.setattr(config, "PROVAS_DIR", tmp_path / "provas")
    banco = db.Banco(tmp_path / "t.db")
    aj = config.Ajustes(tmp_path / "aj.json")
    amostras.instalar(banco)
    importador.importar(banco, aj, FIX / "escrevente-tj-sp-2023.pdf", FIX / "gabaritos.pdf", {"orgao": "TJ/SP", "cargo": "Escrevente Técnico Judiciário"})
    so_tj = montador.montar(banco, aj, "TJ", [("Língua Portuguesa", 3), ("Informática", 2)], filtro="TJ/SP", usar_outras=False)
    assert so_tj["total"] == 5 and not so_tj["faltas"]
    assert all("questão" in q["fonte"] for q in banco.questoes(so_tj["prova_id"]))
    dataprev = montador.MODELOS["Dataprev 2026 (FGV) — 70 questões"]
    assert sum(n for _, n in dataprev["disciplinas"]) == 70
    r = montador.montar(banco, aj, "Dataprev", dataprev["disciplinas"], filtro="Dataprev", banca="FGV")
    assert r["faltas"]["Língua Inglesa"] == 12 and r["total"] == r["da_biblioteca"]


def test_busca_central_fgv(tmp_path, monkeypatch):
    from aprova import config, fontes
    from aprova.pci import ClientePCI

    monkeypatch.setattr(config, "FIXTURES_DIR", str(FIX))
    cen = fontes.Centralizador(ClientePCI(cache_dir=tmp_path, fixtures=str(FIX)))
    lista = cen.concursos_fgv()
    assert {c.situacao for c in lista} == {"em andamento", "realizado"}
    r = cen.buscar("Dataprev 2026")
    assert r.paginas_oficiais[0].url.endswith("/dataprev26")
    tipos = {a.titulo: a.tipo for a in r.oficiais}
    assert tipos["Gabarito Oficial Preliminar da Prova Objetiva"] == "gabarito"
    assert tipos["Edital (retificado em 29/07/2026)"] == "edital"
    grupos = fontes.agrupar_por_cargo(r.oficiais)
    dev = next(g for g in grupos if "DESENVOLVIMENTO" in g["cargo"])
    assert [a.caderno for a in dev["cadernos"]] == ["1", "2"] and dev["gabarito"].tipo == "gabarito"
    assert any(a.tipo == "comentada" for a in r.web)


def test_prova_fgv_e_gabarito_por_caderno(tmp_path, monkeypatch):
    from aprova import config, db, importador, pdfprova

    r = pdfprova.extrair_questoes(FIX / "fgv-desenvolvimento-tipo-1.pdf")
    assert len(r.questoes) == 8 and r.aproveitavel
    assert [q.disciplina for q in r.questoes][::2] == ["Língua Portuguesa", "Língua Inglesa", "Raciocínio Lógico", "Conhecimentos Específicos"]
    monkeypatch.setattr(config, "PROVAS_DIR", tmp_path / "provas")
    banco = db.Banco(tmp_path / "t.db")
    res = importador.importar(
        banco, config.Ajustes(tmp_path / "a.json"), FIX / "fgv-desenvolvimento-tipo-1.pdf", FIX / "fgv-gabaritos.pdf",
        {"cargo": "DESENVOLVIMENTO DE SOFTWARE", "caderno": "2"},
    )
    assert {q["gabarito"] for q in banco.questoes(res["prova_id"])} == {"C"}


def test_busca_tenta_outros_buscadores(monkeypatch, tmp_path):
    import ddgs
    from ddgs.exceptions import DDGSException

    from aprova import ajuda, config

    monkeypatch.setattr(config, "FIXTURES_DIR", None)
    monkeypatch.setattr(config, "LOG_PATH", tmp_path / "aprova.log")
    chamados = []

    def fabrica(funciona):
        class Falso:
            def __init__(self, **kw):
                pass

            def text(self, consulta, backend="auto", **kw):
                chamados.append(backend)
                if backend in funciona:
                    return [{"title": "Prova", "href": "https://x.com/p.pdf", "body": "..."}]
                if funciona == "nada":
                    raise DDGSException("No results found.")
                raise DDGSException("Ratelimit 202")

        return Falso

    monkeypatch.setattr(ddgs, "DDGS", fabrica({"mojeek"}))
    assert ajuda.pesquisar_web("dataprev")[0]["url"] == "https://x.com/p.pdf"
    assert "," in chamados[0] and chamados[-1] == "mojeek"

    monkeypatch.setattr(ddgs, "DDGS", fabrica("nada"))
    assert ajuda.pesquisar_web("dataprev") == []

    monkeypatch.setattr(ddgs, "DDGS", fabrica(set()))
    import pytest

    with pytest.raises(ajuda.BuscaIndisponivel):
        ajuda.pesquisar_web("dataprev", limite_s=5)
    assert "Ratelimit" in (tmp_path / "aprova.log").read_text(encoding="utf-8")


def test_encher_biblioteca_do_concurso(tmp_path, monkeypatch):
    from aprova import coleta, config, db, fontes
    from aprova.pci import ClientePCI

    monkeypatch.setattr(config, "FIXTURES_DIR", str(FIX))
    monkeypatch.setattr(config, "PROVAS_DIR", tmp_path / "provas")
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    banco = db.Banco(tmp_path / "t.db")
    pci = ClientePCI(cache_dir=tmp_path / "cache", fixtures=str(FIX))
    cen = fontes.Centralizador(pci)

    assert [c.url.rsplit("/", 1)[-1] for c in cen.edicoes("Dataprev 2026")] == ["dataprev26", "dataprev23"]
    plano = coleta.planejar(cen, banco, "Dataprev 2026")
    assert plano.edicoes() == ["Dataprev 2026", "Dataprev 2023"]
    assert all(i.prova.caderno == "1" for i in plano.itens)  # um caderno por cargo
    assert all(i.gabarito is not None for i in plano.itens)

    rel = coleta.coletar(banco, config.Ajustes(tmp_path / "a.json"), pci, plano, [i for i in plano.itens if i.marcado])
    assert rel.provas == 3 and len(rel.falhas) == 1  # a de infraestrutura não tem PDF no exemplo
    assert rel.questoes == 22 and rel.repetidas == 8 and rel.novas == 14 and rel.com_gabarito == 22
    # nos simulados, a questão repetida entre cargos aparece uma vez só
    assert len(banco.banco_de_questoes()) == 14 and len(banco.banco_de_questoes(unicas=False)) == 22
    assert banco.resumo_biblioteca("Dataprev") == {"provas": 3, "questoes": 14, "com_gabarito": 14}
    # rodando de novo, o que já está na biblioteca vem desmarcado
    de_novo = coleta.planejar(cen, banco, "Dataprev 2026")
    assert [i.cargo for i in de_novo.itens if i.marcado] == ["Analista de Infraestrutura"]


def test_nomes_de_concurso():
    from aprova import coleta

    assert coleta.nome_curto("Concurso Público para a Empresa de Tecnologia e Informações da Previdência - DATAPREV") == "Dataprev"
    assert coleta.nome_curto("Concurso Público DATAPREV 2023") == "Dataprev"
    assert coleta.ano_de("Concurso X", "https://conhecimento.fgv.br/concursos/tjpb26") == "2026"
    assert coleta.bonito("ANALISTA DE TECNOLOGIA DA INFORMAÇÃO") == "Analista de Tecnologia da Informação"


def _banco_com_historico(tmp_path):
    """Banco com uma prova, respostas em semanas diferentes e tempo de estudo."""
    from datetime import date, timedelta

    from aprova import db

    banco = db.Banco(tmp_path / "h.db")
    pid = banco.criar_prova(titulo="Prova X", orgao="Dataprev 2026", banca="FGV", origem_url="https://x/p.pdf", modo="questoes")
    qs = []
    for i in range(1, 11):
        qs.append({"numero": i, "enunciado": f"Pergunta {i} sobre assunto {i} cobrado na prova", "alternativas": {"A": "a", "B": "b", "C": "c", "D": "d"}, "gabarito": "A",
                   "disciplina": "Língua Portuguesa" if i <= 6 else "Raciocínio Lógico"})
    banco.salvar_questoes(pid, qs)
    t = banco.iniciar_tentativa(pid, "simulado")
    for i in range(1, 11):
        # Português: acerta 5 de 6 (forte); Raciocínio: erra 4 de 4 (fraco, mas poucos dados)
        certo = i <= 5
        banco.registrar_resposta(t, i, qs[i - 1]["disciplina"], "A" if certo else "B", certo)
        banco.revisao_registrar(pid, i, qs[i - 1]["disciplina"], certo)
    banco.finalizar_tentativa(t, 1800, 5, 10)
    hoje = date.today()
    banco.somar_tempo(3600, "app", "Língua Portuguesa", hoje.isoformat())
    banco.somar_tempo(1800, "cronometro", "Leitura da LGPD", (hoje - timedelta(days=1)).isoformat())
    return banco, pid, hoje


def test_painel_tempo_e_desempenho(tmp_path):
    from datetime import timedelta

    from aprova import analise

    banco, pid, hoje = _banco_com_historico(tmp_path)
    r = analise.resumo_tempo(banco, hoje, meta_horas=10, planejados=[0, 1, 2, 3, 4])
    assert r["meta_dia"] == 2 * 3600 and r["hoje_segundos"] == 3600
    assert r["semana"][hoje.weekday()]["hoje"] and r["semana"][hoje.weekday()]["questoes"] == 10
    ontem_na_semana = hoje.weekday() > 0
    assert r["total_semana"] == 3600 + (1800 if ontem_na_semana else 0)
    assert r["sequencia"] >= 1
    previsto = sum(x["meta"] for x in r["semana"] if x["dia"] < hoje)
    assert r["saldo"] == r["total_semana"] - previsto
    assert len(r["semanas"]) == 12 and len(r["por_dia_semana"]) == 7

    d = analise.resumo_desempenho(banco, hoje)
    assert d["respondidas"] == 10 and d["acertos"] == 5
    niveis = {x["chave"]: x["nivel"] for x in d["disciplinas"]}
    assert niveis == {"Língua Portuguesa": "forte", "Raciocínio Lógico": "poucos"}
    assert d["semanas"][-1]["respondidas"] == 10
    assert d["bancas"][0]["nome"] == "FGV" and d["concursos"][0]["nome"] == "Dataprev 2026"
    assert analise.classificar(0.4, 10) == "fraco" and analise.classificar(0.6, 10) == "atencao"
    assert analise.fmt_duracao(5400) == "1h30"
    _ = timedelta


def test_revisao_espacada(tmp_path):
    from datetime import date, timedelta

    from aprova import sessoes

    banco, pid, hoje = _banco_com_historico(tmp_path)
    r = banco.revisao_resumo()
    assert r["ativas"] == 5 and r["pendentes"] == 0 and r["amanha"] == 5  # erros voltam amanhã
    # marcar para revisar coloca hoje
    banco.revisao_adicionar(pid, 1, "Língua Portuguesa")
    assert banco.revisao_resumo()["pendentes"] == 1
    sessao = sessoes.preparar_revisao(banco)
    qs = banco.questoes(sessao)
    assert len(qs) == 1 and qs[0]["ref"] == f"{pid}:1"
    # acertar na sessão sobe de caixa (pela referência, na questão original)
    banco.revisao_registrar(sessao, 1, "Língua Portuguesa", True, qs[0]["ref"])
    caixa = banco._q("SELECT caixa, proxima FROM revisao WHERE prova_id=? AND numero=1", (pid,))[0]
    assert caixa["caixa"] == 2 and caixa["proxima"] == (date.today() + timedelta(days=3)).isoformat()
    # a sessão de revisão não entra no banco de questões dos simulados
    assert all(q["prova_id"] != sessao for q in banco.banco_de_questoes())
    # revisar todos os erros agora (sem esperar o dia)
    todas = sessoes.preparar_revisao(banco, todas=True)
    assert len(banco.questoes(todas)) == 6  # 5 erros + a marcada (agora na caixa 2)
    treino = sessoes.preparar_treino(banco, "Raciocínio Lógico", 3)
    assert len(banco.questoes(treino)) == 3
    sug = sessoes.proximo_estudo(banco)
    assert sug and sug["tipo"] in ("revisao", "treino")


def test_lembretes_disparam_na_hora(tmp_path):
    from datetime import datetime

    from aprova.ui.app import devido

    seg = datetime(2026, 10, 26, 19, 10)  # segunda-feira
    lem = {"hora": "19:00", "dias": "0,2,4", "data": "", "ultimo": ""}
    assert devido(lem, seg)
    assert not devido(lem, seg.replace(hour=18, minute=59))
    assert not devido(lem, seg.replace(hour=20, minute=30))  # passou mais de 1 hora
    assert not devido({**lem, "ultimo": "2026-10-26 19:00"}, seg)  # já tocou hoje
    assert not devido(lem, datetime(2026, 10, 27, 19, 5))  # terça não está nos dias
    assert devido({"hora": "07:30", "dias": "", "data": "2026-10-27", "ultimo": ""}, datetime(2026, 10, 27, 7, 31))

    from aprova import db

    banco = db.Banco(tmp_path / "l.db")
    lid = banco.salvar_lembrete({"titulo": "Revisão", "hora": "20:00", "dias": "0,1,2,3,4", "alvo_tipo": "revisao", "alvo": ""})
    banco.marcar_lembrete(lid, "2026-10-26 20:00")
    assert banco.lembretes()[0]["ultimo"] == "2026-10-26 20:00"


def test_duvida_sem_chave_usa_a_busca(tmp_path, monkeypatch):
    from aprova import ajuda, config, db

    monkeypatch.setattr(config, "FIXTURES_DIR", str(FIX))
    q = {"enunciado": "Segundo a LGPD, quem decide sobre o tratamento de dados pessoais?", "alternativas": {"A": "operador", "B": "controlador"}, "disciplina": "Segurança da Informação"}
    r = ajuda.tirar_duvida(q, "por que não é o operador?", [], config.Ajustes(tmp_path / "a.json"))
    assert r["via"] == "busca" and r["fontes"] and "chave do Claude" in r["texto"]
    banco = db.Banco(tmp_path / "d.db")
    banco.salvar_duvida(7, 3, q["disciplina"], q["enunciado"], "por que não é o operador?", r["texto"], r["fontes"], r["via"])
    assert banco.duvidas(7, 3)[0]["pergunta"].startswith("por que") and banco.duvidas()[0]["fontes"]


def test_simulado_guarda_referencia_e_exemplos_para_ia(tmp_path):
    from aprova import config, montador

    banco, pid, _ = _banco_com_historico(tmp_path)
    res = montador.montar(banco, config.Ajustes(tmp_path / "a.json"), "S", [("Língua Portuguesa", 3)], filtro="Dataprev")
    refs = [q["ref"] for q in banco.questoes(res["prova_id"])]
    assert len(refs) == 3 and all(r.startswith(f"{pid}:") for r in refs)
    ex = montador.exemplos_para(banco.banco_de_questoes(), "Língua Portuguesa", "Dataprev", "FGV")
    assert ex and all(e["disciplina"] == "Língua Portuguesa" for e in ex)
    assert montador.distribuicao_do_concurso(banco, "Dataprev", 10) == [("Língua Portuguesa", 6), ("Raciocínio Lógico", 4)]


def test_meta_comeca_no_primeiro_dia_de_uso(tmp_path):
    from datetime import date, timedelta

    from aprova import analise, db

    banco = db.Banco(tmp_path / "m.db")
    sabado = date(2026, 10, 24)
    r = analise.resumo_tempo(banco, sabado, meta_horas=10, planejados=list(range(7)), inicio=sabado)
    # quem começa no sábado não fica "devendo" segunda a sexta
    assert r["saldo"] == 0 and r["previsto_ate_ontem"] == 0
    assert r["proporcional"] and r["meta_segundos"] == 2 * (10 * 3600 // 7) and r["meta_dias"] == 2
    assert [x["situacao"] for x in r["semana"][:5]] == ["antes"] * 5
    # semana seguinte: meta cheia
    r2 = analise.resumo_tempo(banco, sabado + timedelta(days=2), meta_horas=10, planejados=list(range(7)), inicio=sabado)
    assert not r2["proporcional"] and r2["meta_segundos"] == 36000


def test_ranking_cadastro_envio_e_grupos(tmp_path):
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        semana = ranking.inicio_semana().isoformat()
        srv.semear([("Camila", "Dataprev", {"segundos": 50000, "questoes": 400, "acertos": 300, "dias": 6, "sequencia": 10}),
                    ("Rafa", "INSS", {"segundos": 9000, "questoes": 20, "acertos": 19, "dias": 2, "sequencia": 1})], semana)
        aj = config.Ajustes(tmp_path / "a.json")
        r = ranking.Ranking(aj, {"url": srv.url, "chave": CHAVE})
        assert r.configurado and not r.logado
        assert r.criar_conta("eu@exemplo.com", "segredo1", "Natan", "Dataprev 2026") == "ok"
        assert r.logado and r.apelido == "Natan"
        # apelido repetido e e-mail repetido viram mensagens claras
        outro = ranking.Ranking(config.Ajustes(tmp_path / "b.json"), {"url": srv.url, "chave": CHAVE})
        try:
            outro.criar_conta("eu@exemplo.com", "segredo1", "Outro")
            raise AssertionError("devia falhar")
        except ranking.ErroRanking as e:
            assert "Já existe uma conta" in str(e)
        outro.criar_conta("outro@exemplo.com", "segredo1", "Fulano")
        try:
            outro.salvar_perfil("natan")
            raise AssertionError("devia falhar")
        except ranking.ErroRanking as e:
            assert "apelido já está em uso" in str(e)
        # envia os números da semana (banco com histórico)
        banco, _, _ = _banco_com_historico(tmp_path)
        r.enviar(banco)
        lista = r.ranking("horas")
        assert [l["apelido"] for l in lista][:1] == ["Camila"] and any(l["voce"] and l["apelido"] == "Natan" for l in lista)
        eu = next(l for l in lista if l["voce"])
        assert eu["questoes"] == 10 and eu["acertos"] == 5
        # acerto exige um mínimo de questões (Rafa tem 20, fica de fora)
        assert "Rafa" not in [l["apelido"] for l in r.ranking("acerto")]
        # grupos por código
        codigo = r.criar_grupo("Turma Dataprev")
        assert re.match(r"^[A-Z0-9]+-[A-HJ-NP-Z2-9]{6}$", codigo)  # 6 letras/números: não dá para adivinhar
        # quem não é do grupo não lista os códigos nem entra sem o convite
        assert outro._pedir("GET", "/rest/v1/grupos?select=codigo").json() == []
        assert outro._pedir("GET", "/rest/v1/membros?select=codigo").json() == []
        with pytest.raises(ranking.ErroRanking):
            outro._pedir("POST", "/rest/v1/membros", json={"codigo": codigo, "usuario_id": outro.usuario_id})
        with pytest.raises(ranking.ErroRanking, match="inválido"):
            outro.entrar_grupo("X&usuario_id=neq.0")  # nada de filtro enfiado no código
        assert outro.meus_grupos() == []
        outro.entrar_grupo(codigo.lower())
        nomes = [l["apelido"] for l in r.ranking("horas", grupo=codigo)]
        assert set(nomes) == {"Natan"}  # Fulano ainda não enviou números
        assert r.meus_grupos()[0]["nome"] == "Turma Dataprev"
        assert [g["codigo"] for g in outro.meus_grupos()] == [codigo]
        # servidor ainda sem o SQL da 1.12: entrar continua funcionando do jeito antigo
        srv.dados.sem_entrar_no_grupo = True
        cod_velho = r.criar_grupo("Grupo antigo")
        assert outro.entrar_grupo(cod_velho)["nome"] == "Grupo antigo"
        srv.dados.sem_entrar_no_grupo = False
        # sessão continua depois de reabrir o app (só com o token salvo)
        r2 = ranking.Ranking(config.Ajustes(tmp_path / "a.json"), {"url": srv.url, "chave": CHAVE})
        assert r2.logado and r2.perfil()["apelido"] == "Natan"
        # senha errada
        try:
            ranking.Ranking(config.Ajustes(tmp_path / "c.json"), {"url": srv.url, "chave": CHAVE}).entrar("eu@exemplo.com", "errada")
            raise AssertionError("devia falhar")
        except ranking.ErroRanking as e:
            assert "incorretos" in str(e)
        # apagar a conta remove tudo
        r2.apagar_conta()
        assert not r2.logado and "Natan" not in [p["apelido"] for p in srv.dados.tabelas["perfis"]]
    finally:
        srv.parar()


def test_ranking_do_mes_e_de_sempre(tmp_path):
    import sys
    from datetime import date, timedelta

    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    assert ranking.inicio_periodo("mes", date(2026, 11, 12)) == date(2026, 10, 26)  # a semana do dia 1 conta
    assert ranking.inicio_periodo("sempre") is None
    srv = ServidorFalso().iniciar()
    try:
        hoje = ranking.inicio_semana()
        srv.semear([("Camila", "Dataprev", {"segundos": 9000, "questoes": 60, "acertos": 50, "dias": 3, "sequencia": 3}),
                    ("Rafa", "INSS", {"segundos": 7200, "questoes": 150, "acertos": 120, "dias": 4, "sequencia": 4})], hoje.isoformat())
        # semanas antigas: a Rafa estudou muito no começo do ano
        antiga = (hoje - timedelta(days=7 * 30)).isoformat()
        srv.dados.tabelas["estatisticas"].append({"usuario_id": srv.uid_de("Rafa"), "semana": antiga, "segundos": 90000, "questoes": 300,
                                                  "acertos": 240, "dias": 7, "sequencia": 21})
        r = ranking.Ranking(config.Ajustes(tmp_path / "a.json"), {"url": srv.url, "chave": CHAVE})
        r.criar_conta("eu@exemplo.com", "segredo1", "Natan")
        for _ in range(2):  # com o SQL da 1.30 e, na volta, num servidor antigo (o app soma as semanas)
            semana = r.ranking("horas")
            assert [l["apelido"] for l in semana] == ["Camila", "Rafa"]
            sempre = r.ranking("horas", periodo="sempre")
            assert [(l["apelido"], l["segundos"], l["posicao"]) for l in sempre] == [("Rafa", 97200, 1), ("Camila", 9000, 2)]
            assert next(l for l in sempre if l["apelido"] == "Rafa")["sequencia"] == 21  # a maior sequência
            assert [l["apelido"] for l in r.ranking("sequencia", periodo="mes")] == ["Rafa", "Camila"]
            # acerto: no mês precisa de 100 questões, desde o começo de 200
            assert [l["apelido"] for l in r.ranking("acerto", periodo="mes")] == ["Rafa"]
            assert [l["apelido"] for l in r.ranking("acerto", periodo="semana")] == ["Camila", "Rafa"]
            assert [l["apelido"] for l in r.ranking("acerto", periodo="sempre")] == ["Rafa"]
            assert r.ranking("horas", periodo="passada") == []
            srv.dados.sem_periodo = True
        assert r.servidor_sem_periodo
        # grupo: só os membros
        codigo = r.criar_grupo("Turma")
        srv.dados.sem_periodo = False
        r.servidor_sem_periodo = False
        assert r.ranking("horas", grupo=codigo, periodo="sempre") == []
        srv.dados.tabelas["membros"].append({"codigo": codigo, "usuario_id": srv.uid_de("Camila")})
        assert [l["apelido"] for l in r.ranking("horas", grupo=codigo, periodo="sempre")] == ["Camila"]
    finally:
        srv.parar()


def test_ranking_config_e_apelido(tmp_path):
    from aprova import ranking

    arq = tmp_path / "ranking.json"
    assert ranking.carregar_config(arq) == {}
    ranking.salvar_config("https://abc.supabase.co/", "x" * 40, arq)
    assert ranking.carregar_config(arq)["url"] == "https://abc.supabase.co"
    for ruim in ("ab", "x" * 30, "nome<script>"):
        try:
            ranking.validar_apelido(ruim)
            raise AssertionError(ruim)
        except ranking.ErroRanking:
            pass
    assert ranking.validar_apelido("  João   da Silva ") == "João da Silva"


def test_contas_admin_e_aluno(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        cfg = {"url": srv.url, "chave": CHAVE}
        semana = ranking.inicio_semana().isoformat()
        srv.semear([("Camila", "Dataprev", {"segundos": 50000, "questoes": 400, "acertos": 300, "dias": 6, "sequencia": 10})], semana)
        # o primeiro cadastro vira administrador
        adm = ranking.Ranking(config.Ajustes(tmp_path / "adm.json"), cfg)
        adm.criar_conta("adm@exemplo.com", "segredo1", "Natan", "Dataprev")
        assert adm.eh_admin and adm.papel == "admin"
        # o segundo é aluno e não consegue se promover
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "aluno.json"), cfg)
        aluno.criar_conta("aluno@exemplo.com", "segredo1", "Joana")
        assert not aluno.eh_admin
        aluno._pedir("PATCH", f"/rest/v1/perfis?id=eq.{aluno.usuario_id}", json={"papel": "admin"})
        assert aluno.atualizar_perfil()["papel"] == "aluno"
        with pytest.raises(ranking.ErroRanking):
            aluno.usuarios()
        # admin vê todos e a visão geral
        us = adm.usuarios()
        assert {u["apelido"] for u in us} == {"Natan", "Joana", "Camila"}
        vg = adm.visao_geral(us)
        assert vg["usuarios"] == 3 and vg["ativos"] == 1 and vg["admins"] == 1
        # bloquear tira do ranking
        camila = next(u for u in us if u["apelido"] == "Camila")
        adm.bloquear(camila["id"], True)
        assert "Camila" not in [l["apelido"] for l in aluno.ranking("horas")]
        adm.bloquear(camila["id"], False)
        assert "Camila" in [l["apelido"] for l in aluno.ranking("horas")]
        # promover aluno
        adm.definir_papel(aluno.usuario_id, "admin")
        assert aluno.atualizar_perfil()["papel"] == "admin" and aluno.eh_admin
        adm.definir_papel(aluno.usuario_id, "aluno")
        with pytest.raises(ranking.ErroRanking):
            adm.definir_papel(adm.usuario_id, "aluno")  # não tira o próprio acesso
        # comunicados: admin escreve, aluno lê só os ativos
        adm.criar_comunicado("Simulado no sábado", "Simulado da Dataprev às 9h.")
        assert [c["titulo"] for c in aluno.comunicados()] == ["Simulado no sábado"]
        cid = adm.comunicados(todos=True)[0]["id"]
        adm.ativar_comunicado(cid, False)
        assert aluno.comunicados() == [] and len(adm.comunicados(todos=True)) == 1
        with pytest.raises(ranking.ErroRanking):
            aluno.atualizar_perfil()
            aluno.criar_comunicado("Oi", "teste")
        # grupos: admin vê e apaga
        cod = aluno.criar_grupo("Amigos do TI")
        assert next(g for g in adm.todos_grupos() if g["codigo"] == cod)["membros"] == 1
        adm.apagar_grupo(cod)
        assert all(g["codigo"] != cod for g in adm.todos_grupos())
    finally:
        srv.parar()


def test_estudos_separados_por_conta(tmp_path, monkeypatch):
    from aprova import config
    from aprova.ui import app as A

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    A._BANCOS.clear()
    visitante = A.banco_em(A.pasta_dados(None) / "aprova.db")
    pid = visitante.criar_prova(titulo="Minha prova", origem_url="https://x/p.pdf", modo="questoes")
    visitante.salvar_questoes(pid, [{"numero": 1, "enunciado": "Q", "alternativas": {"A": "a", "B": "b"}, "gabarito": "A", "disciplina": "Língua Portuguesa"}])
    t = visitante.iniciar_tentativa(pid, "estudo")
    visitante.registrar_resposta(t, 1, "Língua Portuguesa", "A", True)
    # outra conta começa vazia (só o simulado de demonstração)
    outra = A.banco_em(A.pasta_dados("conta-b") / "aprova.db")
    assert outra.estatisticas()["respondidas"] == 0
    # levar os estudos para a conta A copia tudo e mantém o original
    falso = type("F", (), {})()
    falso.sessao = config.Ajustes(tmp_path / "sessao.json")
    A.App._levar_estudos_para(falso, "conta-a")
    conta_a = A.banco_em(A.pasta_dados("conta-a") / "aprova.db")
    assert conta_a.estatisticas()["respondidas"] == 1
    assert any(p["titulo"] == "Minha prova" for p in conta_a.provas())
    assert visitante.estatisticas()["respondidas"] == 1
    assert falso.sessao.get("estudos_levados_para") == "conta-a"
    A._BANCOS.clear()


def test_forum_do_grupo(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        cfg = {"url": srv.url, "chave": CHAVE}
        adm = ranking.Ranking(config.Ajustes(tmp_path / "adm.json"), cfg)
        adm.criar_conta("adm@exemplo.com", "segredo1", "Natan")
        dono = ranking.Ranking(config.Ajustes(tmp_path / "dono.json"), cfg)
        dono.criar_conta("dono@exemplo.com", "segredo1", "Camila")
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "aluno.json"), cfg)
        aluno.criar_conta("aluno@exemplo.com", "segredo1", "Joana")
        fora = ranking.Ranking(config.Ajustes(tmp_path / "fora.json"), cfg)
        fora.criar_conta("fora@exemplo.com", "segredo1", "Pedro")

        cod = dono.criar_grupo("Turma Dataprev")
        aluno.entrar_grupo(cod)
        assert next(g for g in dono.meus_grupos() if g["codigo"] == cod)["modero"]
        assert not next(g for g in aluno.meus_grupos() if g["codigo"] == cod)["modero"]
        assert [m["apelido"] for m in aluno.membros_grupo(cod)] == ["Camila", "Joana"]  # quem criou vem primeiro

        # conversa: só membros leem e escrevem
        aluno.forum_publicar(cod, "Alguém topa simulado no sábado?")
        with pytest.raises(ranking.ErroRanking):
            fora.forum_publicar(cod, "posso entrar?")
        assert fora.forum(cod) == []
        assert len(adm.forum(cod)) == 1  # admin modera todos os grupos
        post = dono.forum(cod)[0]
        assert post["apelido"] == "Joana" and not post["meu"] and post["tipo"] == "conversa"

        # plano de estudo
        with pytest.raises(ranking.ErroRanking):
            dono.forum_publicar(cod, "", "plano", "Plano", {"disciplinas": [], "dias": [0]})
        dono.forum_publicar(
            cod, "Sábado é simulado.", "plano", "Plano 10h",
            {"disciplinas": [{"nome": "Língua Portuguesa", "horas": "4"}, {"nome": "Informática", "horas": 6}], "dias": [0, 2, 4]},
        )
        planos = aluno.forum(cod, tipo="plano")
        assert len(planos) == 1 and planos[0]["plano"]["meta_horas"] == 10 and planos[0]["plano"]["dias"] == [0, 2, 4]
        assert [p["tipo"] for p in aluno.forum(cod, tipo="conversa")] == ["conversa"]

        # respostas e "útil"
        aluno.forum_responder(planos[0]["id"], "Vou seguir!")
        aluno.forum_util(planos[0]["id"], True)
        aluno.forum_util(planos[0]["id"], True)  # marcar duas vezes não dá erro
        p = aluno.forum(cod, tipo="plano")[0]
        assert p["respostas"] == 1 and p["uteis"] == 1 and p["util_meu"]
        assert aluno.forum_respostas(p["id"])[0]["apelido"] == "Joana"
        aluno.forum_util(p["id"], False)
        assert not aluno.forum(cod, tipo="plano")[0]["util_meu"]

        # moderação: aluno não fixa nem apaga a mensagem dos outros; quem criou o grupo pode
        aluno.forum_fixar(p["id"], True)
        aluno.forum_apagar(p["id"])
        p = dono.forum(cod, tipo="plano")[0]
        assert not p["fixado"]
        conversa = dono.forum(cod, tipo="conversa")[0]
        dono.forum_fixar(conversa["id"], True)
        assert dono.forum(cod)[0]["id"] == conversa["id"] and dono.forum(cod)[0]["fixado"]  # fixada vem primeiro

        # novidades: conta as mensagens dos outros desde a última visita
        novas = aluno.forum_novidades([cod], {})
        assert novas == {cod: 1}  # o plano da Camila (a conversa é da própria Joana)
        visto = aluno.forum(cod)[0]["criado_em"]
        assert aluno.forum_novidades([cod], {cod: max(x["criado_em"] for x in aluno.forum(cod))}) == {cod: 0}
        assert visto

        # bloqueado não escreve; apagar o grupo leva o fórum junto
        adm.bloquear(aluno.usuario_id, True)
        with pytest.raises(ranking.ErroRanking):
            aluno.forum_publicar(cod, "spam")
        dono.forum_apagar(p["id"])
        assert dono.forum(cod, tipo="plano") == []
        dono.apagar_grupo(cod)
        assert srv.dados.tabelas["forum_posts"] == []
    finally:
        srv.parar()


def test_plano_em_uso_e_progresso(tmp_path):
    from datetime import datetime, timedelta, timezone

    from aprova import config, ranking
    from aprova.db import Banco
    from aprova.ui import grupos

    falso = type("F", (), {})()
    falso.aj = config.Ajustes(tmp_path / "aj.json")
    falso.db = Banco(tmp_path / "a.db")
    falso.msg = lambda texto: None
    post = {"id": 7, "titulo": "Plano 10h", "apelido": "Camila", "plano": ranking.validar_plano(
        {"disciplinas": [{"nome": "Língua Portuguesa", "horas": 4}, {"nome": "Informática", "horas": 6}], "dias": [0, 2, 4]})}
    grupos.usar_plano(falso, post, {"codigo": "TURMA-1", "nome": "Turma"})
    assert falso.aj["meta_horas_semana"] == 10 and falso.aj["dias_planejados"] == "0,2,4"
    # o tempo da disciplina entra mesmo com acento/maiúscula diferente
    falso.db.somar_tempo(2 * 3600, "app", "lingua portuguesa")
    prog = {p["nome"]: p for p in grupos.progresso_plano(falso, falso.aj["plano_ativo"])}
    assert prog["Língua Portuguesa"]["fracao"] == 0.5 and prog["Informática"]["feito_s"] == 0
    grupos.parar_plano(falso)
    assert not falso.aj["plano_ativo"]
    # textos de tempo do fórum
    agora = datetime.now(timezone.utc)
    assert grupos.quando_texto(agora.isoformat()) == "agora"
    assert grupos.quando_texto((agora - timedelta(hours=3)).isoformat()) == "há 3 h"
    assert grupos.quando_texto((agora - timedelta(days=1, hours=1)).isoformat()) == "ontem"
    assert grupos.dias_texto([4, 0, 2]) == "seg, qua e sex"


def test_link_de_convite(tmp_path, monkeypatch):
    from aprova import config, convite

    url = convite.link("dataprev-7a2f")
    assert url == "https://natanaelsantz.github.io/aprova/convite/?g=DATAPREV-7A2F"
    assert convite.link("X1-AB", {"convite": "https://exemplo.com/c"}) == "https://exemplo.com/c/?g=X1-AB"
    for texto in (url, f"Bora estudar? {url} valeu", "aprova://grupo/DATAPREV-7A2F", "APROVA://GRUPO/dataprev-7a2f/"):
        assert convite.extrair_codigo(texto) == "DATAPREV-7A2F", texto
        assert convite.eh_convite(texto), texto
    assert convite.extrair_codigo("https://site.com/?g=1") is None  # código curto demais
    assert not convite.eh_convite("https://youtube.com/watch?g=ABCDEF")  # não é do Aprova
    assert not convite.eh_convite("texto qualquer")
    w = convite.links_compartilhar("Turma Dataprev", url)
    assert w["whatsapp"].startswith("https://wa.me/?text=") and "DATAPREV-7A2F" in w["whatsapp"]
    assert w["telegram"].startswith("https://t.me/share/url?url=")
    # convite chegando pelo aprova:// enquanto o app está aberto
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    assert not convite.outro_app_aberto()
    convite.marcar_vivo()
    assert convite.outro_app_aberto()
    convite.guardar_pendente("DATAPREV-7A2F")
    assert convite.pegar_pendente()["codigo"] == "DATAPREV-7A2F"
    assert convite.pegar_pendente() is None  # lido uma vez só
    convite.parar_vivo()
    assert not convite.outro_app_aberto()
    # imagem para Stories
    img = convite.imagem_stories("Turma Dataprev 2026 — reta final", "DATAPREV-7A2F", url, tmp_path / "c.png")
    from PIL import Image

    assert Image.open(img).size == (1080, 1920)


def test_entrada_rapida_e_convite(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        cfg = {"url": srv.url, "chave": CHAVE}
        adm = ranking.Ranking(config.Ajustes(tmp_path / "adm.json"), cfg)
        adm.criar_conta("adm@exemplo.com", "segredo1", "Natan")
        cod = adm.criar_grupo("Turma Dataprev")
        # mesmo num servidor sem admin, a conta rápida nunca vira administrador
        srv.dados.tabelas["perfis"][0]["papel"] = "aluno"
        anonimo = ranking.Ranking(config.Ajustes(tmp_path / "an.json"), cfg)
        anonimo.entrar_rapido("Visitante")
        assert anonimo.eh_anonimo and not anonimo.eh_admin
        srv.dados.tabelas["perfis"][0]["papel"] = "admin"
        # a página do convite (e o app sem conta) leem o nome do grupo sem login
        visitante = ranking.Ranking(config.Ajustes(tmp_path / "v.json"), cfg)
        info = visitante.convite_info(cod.lower())
        assert info == {"codigo": cod, "nome": "Turma Dataprev", "membros": 1}
        assert visitante.convite_info("NAO-EXISTE") is None
        assert visitante.convite_info("x") is None
        # entrada rápida: só o apelido, sem e-mail e senha
        visitante.entrar_rapido("Natan")  # apelido em uso: ganha um número
        assert visitante.logado and visitante.eh_anonimo and visitante.apelido.startswith("Natan ")
        assert not visitante.eh_admin  # o admin já existe
        visitante.entrar_grupo(cod)
        assert visitante.sou_membro(cod) and visitante.convite_info(cod)["membros"] == 2
        visitante.forum_publicar(cod, "Cheguei pelo link!")
        assert adm.forum(cod)[0]["texto"] == "Cheguei pelo link!"
        # proteger a conta: vira conta normal com e-mail e senha
        with pytest.raises(ranking.ErroRanking):
            visitante.proteger_conta("adm@exemplo.com", "segredo1")  # e-mail de outra pessoa
        assert visitante.proteger_conta("novo@exemplo.com", "segredo2") == "ok"
        assert not visitante.eh_anonimo and visitante.email == "novo@exemplo.com"
        outro_pc = ranking.Ranking(config.Ajustes(tmp_path / "pc2.json"), cfg)
        assert outro_pc.entrar("novo@exemplo.com", "segredo2")["apelido"] == visitante.apelido
        # projeto que exige confirmar o e-mail
        srv.dados.confirmar_email = True
        rapido = ranking.Ranking(config.Ajustes(tmp_path / "r2.json"), cfg)
        rapido.entrar_rapido()
        assert rapido.apelido.startswith("Estudante ")
        assert rapido.proteger_conta("depois@exemplo.com", "segredo3") == "confirmar"
        assert rapido.eh_anonimo
        # servidor com a entrada rápida desligada: mensagem clara
        srv.dados.anonimo_ligado = False
        with pytest.raises(ranking.ErroRanking, match="entrada rápida"):
            ranking.Ranking(config.Ajustes(tmp_path / "r3.json"), cfg).entrar_rapido("Alguem")
    finally:
        srv.parar()


def _pdf_de_texto(caminho: Path) -> Path:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Art. 5 Todos sao iguais perante a lei, sem distincao de qualquer natureza.", fontsize=11)
    page.insert_text((72, 120), "Segunda linha com o prazo de cinco dias para recurso administrativo.", fontsize=11)
    page.insert_text((72, 140), "Terceira linha fora da marcacao.", fontsize=11)
    doc.new_page(width=595, height=842)  # página sem texto (como um PDF digitalizado)
    doc.save(caminho)
    return caminho


def test_marcador_de_pdf(tmp_path, monkeypatch):
    import pymupdf

    from aprova import config, marcador

    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "dados")
    original = _pdf_de_texto(tmp_path / "lei.pdf")
    bytes_original = original.read_bytes()
    d = marcador.DocumentoMarcado(original, autor="Natan")
    assert d.paginas == 2 and d.tem_texto()

    # arrastar do começo de "Todos" até "lei," marca só esse trecho
    m = d.marcar(0, (110, 95), (250, 96), "destaque", "verde", nota="cai muito")
    assert m and m["tipo"] == "destaque" and m["cor"] == "verde" and m["nota"] == "cai muito"
    assert "iguais perante" in m["trecho"] and "Segunda" not in m["trecho"]

    # seleção em duas linhas vira um sublinhado com um retângulo por linha
    s = d.marcar(0, (300, 96), (200, 116), "sublinhado", "azul")
    assert s["tipo"] == "sublinhado" and "Segunda" in s["trecho"] and "Terceira" not in s["trecho"]

    # soltar à direita do fim de uma linha curta pega até o fim dela (como num editor de texto)
    ate_o_fim = d.selecao(0, (72, 136), (580, 138))
    assert d.trecho(0, ate_o_fim) == "Terceira linha fora da marcacao."

    n = d.nota(0, (500, 140), "Revisar art. 5")
    assert n["tipo"] == "nota" and n["nota"] == "Revisar art. 5"
    d.editar_nota(0, n["xref"], "Revisar art. 5 e 37")

    # página sem texto: marca o retângulo arrastado
    r = d.marcar(1, (100, 100), (300, 160))
    assert r and r["tipo"] == "destaque"
    assert d.marcar(1, (10, 10), (11, 11)) is None  # toque sem arrastar não marca nada

    assert len(d.marcacoes()) == 4
    assert d.na_posicao(0, 120, 98)["xref"] == m["xref"]
    assert d.desfazer() and len(d.marcacoes()) == 3  # tira o retângulo da página 2
    d.apagar(0, s["xref"])
    assert [x["tipo"] for x in d.marcacoes()] == ["destaque", "nota"]
    assert d.imagem(0, 1.0)[:4] == b"\x89PNG"
    d.fechar()

    # o original não muda; reabrir mostra as marcações salvas e a lista de recentes
    assert original.read_bytes() == bytes_original
    assert marcador.recentes()[0]["marcacoes"] == 2
    d2 = marcador.DocumentoMarcado(Path(marcador.recentes()[0]["copia"]))
    assert d2.marcacoes()[1]["nota"] == "Revisar art. 5 e 37" and d2.titulo == "lei"

    # salvar editável: as anotações continuam anotações; fixas: viram parte da página
    editavel = d2.exportar(tmp_path / "saida" / "lei (marcado).pdf")
    fixo = d2.exportar(tmp_path / "saida" / "lei (fixo).pdf", fixas=True)
    with pymupdf.open(editavel) as e, pymupdf.open(fixo) as f:
        assert len(list(e[0].annots())) == 2
        assert not list(f[0].annots() or [])
        assert "Todos" in f[0].get_text()  # o texto continua pesquisável
        assert e.page_count == 2 and f.page_count == 3  # as notas fixas vão para "Minhas anotações"
        resumo = f[2].get_text()
        assert "Minhas anotações" in resumo and "Revisar art. 5 e 37" in resumo and "cai muito" in resumo and "Pág. 1" in resumo
    d2.fechar()
    assert marcador.nome_para_salvar('Prova: TJ/SP') == "Prova  TJ SP (marcado).pdf"
    # cada conta tem os seus PDFs; os do visitante vão junto quando ele cria a conta
    conta = tmp_path / "dados" / "contas" / "u1"
    assert marcador.recentes(conta) == []
    assert marcador.copiar_para(tmp_path / "dados", conta) == 1 and marcador.copiar_para(tmp_path / "dados", conta) == 0
    levado = marcador.recentes(conta)[0]
    assert Path(levado["copia"]).parent == conta / "marcados"
    d3 = marcador.DocumentoMarcado(Path(levado["copia"]))
    assert d3.base == conta and len(d3.marcacoes()) == 2
    d3.fechar()
    marcador.esquecer(marcador.recentes()[0]["id"])
    assert marcador.recentes() == [] and len(marcador.recentes(conta)) == 1


def _zip_do_aprova(versao: str, extra: dict | None = None) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    arquivos = {
        "main.py": "print('novo')\n",
        "aprova/__init__.py": f'__version__ = "{versao}"\n',
        "aprova/novo.py": "X = 1\n",
        "ranking.json": "{}",  # nunca troca a configuração da pessoa
        "../fora.txt": "nao",
        **(extra or {}),
    }
    with zipfile.ZipFile(buf, "w") as z:
        for nome, texto in arquivos.items():
            z.writestr("aprova-main/" + nome, texto)
    return buf.getvalue()


def test_atualizacao_automatica(tmp_path, monkeypatch):
    import json

    from aprova import atualizar

    assert atualizar.mais_nova("1.10.0", "1.9.3") and not atualizar.mais_nova("1.9.0", "1.9.0")
    raiz, dados = tmp_path / "app", tmp_path / "dados"
    (raiz / "aprova").mkdir(parents=True)
    (raiz / "main.py").write_text("print('velho')\n")
    (raiz / "aprova" / "__init__.py").write_text('__version__ = "1.8.0"\n')
    (raiz / "ranking.json").write_text('{"url": "meu"}')

    # versao.json do site
    monkeypatch.setattr(atualizar, "_baixar", lambda url, timeout, progresso=None, limite=0: json.dumps({"versao": "1.9.0", "notas": ["Marcar PDF"], "zip": "https://github.com/NatanaelSantz/aprova/archive/refs/heads/main.zip"}).encode())
    info = atualizar.verificar("1.8.0")
    assert info["versao"] == "1.9.0" and info["notas"] == ["Marcar PDF"]
    assert atualizar.verificar("1.9.0") is None
    # .zip de outro lugar que não o repositório do Aprova não é aceito
    assert not atualizar.zip_confiavel("https://site-estranho.com/NatanaelSantz/aprova/main.zip")
    assert not atualizar.zip_confiavel("https://github.com/outra-pessoa/aprova/archive/main.zip")
    with pytest.raises(atualizar.ErroAtualizacao):
        atualizar.preparar({**info, "zip": "https://site-estranho.com/main.zip"}, dados, "1.8.0")

    with pytest.raises(atualizar.ErroAtualizacao):
        atualizar.preparar(info, dados, "1.8.0", conteudo=_zip_do_aprova("1.8.0"))  # não é mais nova
    with pytest.raises(atualizar.ErroAtualizacao):
        atualizar.preparar(info, dados, "1.8.0", conteudo=b"isto nao e zip")
    assert atualizar.pendente(dados) is None

    assert atualizar.preparar(info, dados, "1.8.0", conteudo=_zip_do_aprova("1.9.0")) == "1.9.0"
    assert atualizar.pendente(dados)["versao"] == "1.9.0"
    assert (raiz / "main.py").read_text() == "print('velho')\n"  # nada muda com o app aberto

    assert atualizar.aplicar_pendente(raiz, dados) == "1.9.0"
    assert (raiz / "main.py").read_text() == "print('novo')\n"
    assert (raiz / "aprova" / "novo.py").exists()
    assert json.loads((raiz / "ranking.json").read_text()) == {"url": "meu"}
    assert not (tmp_path / "fora.txt").exists()
    assert (dados / "atualizacao" / "anterior" / "1.8.0" / "main.py").read_text() == "print('velho')\n"
    assert atualizar.pendente(dados) is None and atualizar.aplicar_pendente(raiz, dados) is None


def test_iniciar_reinstala_so_quando_requisitos_mudam(tmp_path, monkeypatch):
    import importlib.machinery
    import importlib.util

    caminho = str(RAIZ / "iniciar.pyw")
    spec = importlib.util.spec_from_loader("iniciar_teste", importlib.machinery.SourceFileLoader("iniciar_teste", caminho))
    ini = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ini)
    monkeypatch.setattr(ini, "MARCA_REQUISITOS", tmp_path / ".requisitos")
    assert not ini.requisitos_mudaram()  # instalação antiga sem a marca: não reinstala à toa
    ini.marcar_requisitos()
    assert not ini.requisitos_mudaram()
    (tmp_path / ".requisitos").write_text("outro")
    assert ini.requisitos_mudaram()


def test_aviso_de_atualizacao_no_app(tmp_path, monkeypatch):
    import asyncio
    import json

    from aprova import __version__, atualizar, config
    from aprova.ui import atualizacao

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    consultas = []

    def falso(url, timeout, progresso=None, limite=0):
        consultas.append(url)
        return json.dumps({"versao": "99.0.0", "notas": ["Novidade"], "zip": "https://github.com/NatanaelSantz/aprova/archive/refs/heads/main.zip"}).encode()

    monkeypatch.setattr(atualizar, "_baixar", falso)

    class AppFalso:
        modo_web = False
        sessao = config.AjustesMemoria()
        atualizacao = None
        atualizacao_pronta = None

        async def em_segundo_plano(self, f, *a, **k):
            return f(*a, **k)

    app = AppFalso()
    info = asyncio.run(atualizacao.verificar(app))
    assert info["versao"] == "99.0.0" and app.atualizacao == info and len(consultas) == 1
    asyncio.run(atualizacao.verificar(app))  # dentro do intervalo: não consulta o site de novo
    assert len(consultas) == 1
    asyncio.run(atualizacao.verificar(app, forcar=True))
    assert len(consultas) == 2

    # versão já baixada esperando reiniciar
    (tmp_path / "atualizacao").mkdir()
    (tmp_path / "atualizacao" / "pronta.json").write_text(json.dumps({"versao": "99.0.0", "de": __version__}))
    atualizacao.ver_pronta(app)
    assert app.atualizacao_pronta == "99.0.0"

    # o site ainda anuncia a versão que a pessoa já tem: nenhum aviso
    monkeypatch.setattr(atualizar, "_baixar", lambda url, timeout, progresso=None, limite=0: json.dumps({"versao": __version__, "zip": "https://github.com/NatanaelSantz/aprova/archive/refs/heads/main.zip"}).encode())
    assert asyncio.run(atualizacao.verificar(app, forcar=True)) is None and app.atualizacao is None


def test_versao_publicada_bate_com_o_app():
    import json

    from aprova import __version__

    site = json.loads((RAIZ / "docs" / "versao.json").read_text(encoding="utf-8"))
    assert site["versao"] == __version__, "rode ferramentas/nova_versao.py para publicar a versão"
    assert site["zip"].startswith("https://github.com/") and site["notas"]


def test_ferramenta_nova_versao(tmp_path, monkeypatch):
    import importlib.util
    import json
    import shutil

    (tmp_path / "aprova").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "ferramentas").mkdir()
    shutil.copy(RAIZ / "ferramentas" / "nova_versao.py", tmp_path / "ferramentas" / "nova_versao.py")
    (tmp_path / "aprova" / "__init__.py").write_text('"""Aprova."""\n\n__version__ = "1.9.0"\n')
    spec = importlib.util.spec_from_file_location("nova_versao", tmp_path / "ferramentas" / "nova_versao.py")
    nv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nv)
    assert nv.main(["x", "1.8.9"]) == 1  # não volta versão
    assert nv.main(["x", "1.9.1", "Corrige o fórum"]) == 0
    assert '__version__ = "1.9.1"' in (tmp_path / "aprova" / "__init__.py").read_text()
    assert json.loads((tmp_path / "docs" / "versao.json").read_text(encoding="utf-8"))["notas"] == ["Corrige o fórum"]


def test_barra_do_windows_so_pinta_no_windows():
    from aprova import janela

    assert janela.colorref("#2340A8") == 0xA84023  # COLORREF é 0x00BBGGRR
    assert janela.colorref("FFFFFF") == 0xFFFFFF
    if sys.platform != "win32":
        assert janela.pintar_barra("Aprova", "#FFFFFF", "#141C33", "#E0E4ED", False) is False


def test_anexos_figurinhas_e_gifs_no_grupo(tmp_path, monkeypatch):
    import io
    import json as _json

    from PIL import Image

    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    srv = ServidorFalso().iniciar()
    try:
        cfg = {"url": srv.url, "chave": CHAVE}
        adm = ranking.Ranking(config.Ajustes(tmp_path / "adm.json"), cfg)
        adm.criar_conta("adm@exemplo.com", "segredo1", "Natan")
        dono = ranking.Ranking(config.Ajustes(tmp_path / "dono.json"), cfg)
        dono.criar_conta("dono@exemplo.com", "segredo1", "Camila")
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "aluno.json"), cfg)
        aluno.criar_conta("aluno@exemplo.com", "segredo1", "Joana")
        fora = ranking.Ranking(config.Ajustes(tmp_path / "fora.json"), cfg)
        fora.criar_conta("fora@exemplo.com", "segredo1", "Pedro")
        cod = dono.criar_grupo("Turma Dataprev")
        aluno.entrar_grupo(cod)

        # foto enorme (de celular) chega leve; PDF chega igual
        foto = tmp_path / "Resumo da Lei 8.112 (versão final).png"
        Image.new("RGB", (4000, 3000), (40, 60, 160)).save(foto)
        pdf = tmp_path / "lei.pdf"
        pdf.write_bytes(b"%PDF-1.4 conteudo de teste")
        a_foto = aluno.enviar_anexo(cod, foto)
        a_pdf = aluno.enviar_anexo(cod, pdf)
        assert a_foto["tipo"] == "imagem" and max(a_foto["largura"], a_foto["altura"]) == 1600
        assert a_foto["caminho"].startswith(f"{cod}/{aluno.usuario_id}/") and " " not in a_foto["caminho"]
        assert a_foto["nome"] == "Resumo da Lei 8.112 (versão final).png"
        assert a_pdf["tipo"] == "arquivo" and a_pdf["tamanho"] == len(b"%PDF-1.4 conteudo de teste")

        # mensagem só com anexos (sem texto), só com figurinha e com GIF do GIPHY
        aluno.forum_publicar(cod, "", anexos=[a_foto, a_pdf])
        aluno.forum_publicar(cod, "", figurinha="bora-estudar")
        gif = {"tipo": "gif", "url": "https://media2.giphy.com/media/abc/200.gif", "largura": 200, "altura": 150, "nome": "GIF"}
        dono.forum_publicar(cod, "kkk", anexos=[gif])
        posts = dono.forum(cod)
        assert [p.get("figurinha") for p in posts].count("bora-estudar") == 1
        com_arquivos = next(p for p in posts if len(p["anexos"]) == 2)
        # quem é do grupo baixa (vem do servidor, sem cache); quem não é, não
        monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache-dono")
        assert dono.baixar_anexo(com_arquivos["anexos"][1]) == b"%PDF-1.4 conteudo de teste"
        assert Image.open(io.BytesIO(dono.baixar_anexo(com_arquivos["anexos"][0]))).size == (1600, 1200)
        monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache-fora")
        with pytest.raises(ranking.ErroRanking):
            fora.baixar_anexo(com_arquivos["anexos"][1])

        # respostas com figurinha ou anexo
        pid = com_arquivos["id"]
        dono.forum_responder(pid, "", figurinha="valeu")
        dono.forum_responder(pid, "Olha esse", anexos=[dono.enviar_anexo(cod, pdf)])
        resp = aluno.forum_respostas(pid)
        assert resp[0]["figurinha"] == "valeu" and resp[1]["anexos"][0]["tipo"] == "arquivo"

        # o que não pode: tipo perigoso, vazio, grande demais, mensagem vazia, link qualquer, grupo dos outros
        exe = tmp_path / "virus.exe"
        exe.write_bytes(b"MZ")
        for ruim in (exe,):
            with pytest.raises(ranking.ErroRanking, match="não pode ser enviado"):
                aluno.enviar_anexo(cod, ruim)
        vazio = tmp_path / "vazio.txt"
        vazio.write_bytes(b"")
        with pytest.raises(ranking.ErroRanking, match="vazio"):
            aluno.enviar_anexo(cod, vazio)
        monkeypatch.setattr(ranking, "LIMITE_ARQUIVO", 10)
        with pytest.raises(ranking.ErroRanking, match="limite"):
            aluno.enviar_anexo(cod, pdf)
        monkeypatch.setattr(ranking, "LIMITE_ARQUIVO", 20 * 1024 * 1024)
        with pytest.raises(ranking.ErroRanking):
            aluno.forum_publicar(cod, "")
        with pytest.raises(ranking.ErroRanking):
            aluno.forum_publicar(cod, "", anexos=[{"tipo": "gif", "url": "https://site-estranho.com/x.gif"}])
        with pytest.raises(ranking.ErroRanking):
            fora.enviar_anexo(cod, pdf)

        # apagar a mensagem leva os arquivos junto
        n = len(srv.dados.arquivos)
        aluno.apagar_anexos(com_arquivos["anexos"])
        assert len(srv.dados.arquivos) == n - 2

        # busca de GIFs: precisa da chave do GIPHY, que só o admin põe
        with pytest.raises(ranking.ErroRanking, match="GIPHY"):
            aluno.buscar_gifs("estudar")
        with pytest.raises(ranking.ErroRanking):
            aluno.config_salvar("giphy", "chave-falsa")
        adm.config_salvar("giphy", "chave-publica")
        aluno._giphy = None
        assert aluno.chave_giphy() == "chave-publica"

        class Resp:
            status_code = 200

            def json(self):
                return {"data": [
                    {"id": "1", "title": "estudando", "images": {"fixed_height": {"url": "https://media0.giphy.com/media/1/200.gif", "width": "267", "height": "200"},
                                                                  "fixed_width_small": {"url": "https://media0.giphy.com/media/1/100w.gif"}}},
                    {"id": "2", "title": "fora", "images": {"fixed_height": {"url": "https://outro-site.com/x.gif"}}},
                ]}

        pedidos = []
        monkeypatch.setattr(ranking.requests, "get", lambda url, params=None, timeout=0: (pedidos.append((url, params)), Resp())[1])
        achados = aluno.buscar_gifs("estudar")
        assert [g["id"] for g in achados] == ["1"] and achados[0]["anexo"]["largura"] == 267
        assert pedidos[0][0].endswith("/gifs/search") and pedidos[0][1]["q"] == "estudar" and pedidos[0][1]["rating"] == "pg"
        animadas = aluno.buscar_gifs("", figurinhas=True)
        assert pedidos[1][0].endswith("/stickers/trending")
        # figurinha animada vai marcada como figurinha (aparece sem moldura) e o servidor aceita
        assert animadas[0]["anexo"]["figurinha"] is True and "figurinha" not in achados[0]["anexo"]
        aluno.forum_publicar(cod, "", anexos=[animadas[0]["anexo"]])
        from aprova.ui.anexos import so_figurinha

        enviada = next(p for p in aluno.forum(cod) if p.get("anexos") and p["anexos"][0].get("url") == animadas[0]["anexo"]["url"])
        assert so_figurinha(enviada)
        # a chave grátis tem 100 buscas por hora para o app todo: a mesma busca não vai de novo ao GIPHY
        assert aluno.buscar_gifs("Estudar ") == achados and len(pedidos) == 2
        _json.dumps(achados)  # o anexo vai como JSON para o servidor

        # servidor antigo (sem o SQL da 1.10): o fórum continua funcionando, e o envio avisa o que fazer
        srv.dados.sem_anexos = True
        velho = ranking.Ranking(config.Ajustes(tmp_path / "aluno.json"), cfg)
        assert velho.forum(cod) and velho.servidor_sem_anexos
        velho.forum_publicar(cod, "só texto ainda funciona")
        with pytest.raises(ranking.ErroRanking, match="SQL novo"):
            velho.forum_publicar(cod, "", figurinha="valeu")
    finally:
        srv.parar()


def test_figurinhas_tem_desenho():
    from aprova import figurinhas

    for ident, legenda in figurinhas.FIGURINHAS:
        assert figurinhas.caminho(ident) is not None, ident
        assert legenda
        assert re.fullmatch(r"[a-z0-9-]{1,40}", ident)  # o mesmo formato que o servidor aceita
    assert figurinhas.caminho("nao-existe") is None


def _figurinha_png(cor, lado=800, animada=False):
    import io

    from PIL import Image

    saida = io.BytesIO()
    if animada:
        quadros = [Image.new("RGBA", (lado, lado), (*cor, 255)), Image.new("RGBA", (lado, lado), (0, 0, 0, 255))]
        quadros[0].save(saida, "WEBP", save_all=True, append_images=quadros[1:], duration=100, loop=0)
    else:
        Image.new("RGBA", (lado, lado), (*cor, 200)).save(saida, "PNG")
    return saida.getvalue()


def test_minhas_figurinhas(tmp_path, monkeypatch):
    import io
    import zipfile

    from PIL import Image

    from aprova import minhas_figurinhas as mf

    col = mf.Colecao(tmp_path / "conta")
    assert col.lista() == []

    # imagem grande vira WebP de até 512 px, com transparência
    item, nova = col.adicionar(_figurinha_png((200, 30, 30)), "minha.png")
    assert nova and item["arquivo"].endswith(".webp") and max(item["largura"], item["altura"]) == 512
    with Image.open(col.caminho(item)) as im:  # fecha o arquivo (no Windows, aberto não deixa apagar)
        assert im.format == "WEBP" and im.mode == "RGBA"
    # a mesma de novo não duplica
    assert col.adicionar(_figurinha_png((200, 30, 30)), "de novo")[1] is False
    # animada fica como veio (WhatsApp manda WebP animado)
    animada = _figurinha_png((30, 200, 30), 512, animada=True)
    item_an, _ = col.adicionar(animada, "STK-20260101-WA0001.webp")
    assert item_an["animada"] and col.caminho(item_an).read_bytes() == animada

    # arquivos soltos, pacote .wastickers e conversa exportada do iPhone (.zip): só as .webp de dentro
    solta = tmp_path / "solta.webp"
    Image.new("RGBA", (512, 512), (10, 10, 200, 255)).save(solta, "WEBP")
    pacote = tmp_path / "estudos.wastickers"
    with zipfile.ZipFile(pacote, "w") as z:
        for i in range(3):
            b = io.BytesIO()
            Image.new("RGBA", (512, 512), (i * 60, 120, 90, 255)).save(b, "WEBP")
            z.writestr(f"{i}.webp", b.getvalue())
        z.writestr("tray.png", _figurinha_png((1, 2, 3), 96))
        z.writestr("author.txt", "alguém")
    conversa = tmp_path / "Conversa do WhatsApp com Eu.zip"
    with zipfile.ZipFile(conversa, "w") as z:
        z.writestr("_chat.txt", "[01/01/26] Eu: <anexado: STK-1.webp>")
        z.writestr("STK-1.webp", solta.read_bytes())  # a mesma da solta: conta como repetida
        z.writestr("IMG-1.jpg", b"foto que nao e figurinha")
    texto = tmp_path / "lista.txt"
    texto.write_text("nada")
    quebrada = tmp_path / "quebrada.png"
    quebrada.write_bytes(b"isso nao e png")
    res = col.importar([solta, pacote, conversa, texto, quebrada, tmp_path / "zip-quebrado.zip"])
    assert res["novas"] == 4 and res["repetidas"] == 1, res
    assert len(res["erros"]) == 3  # o .txt, a imagem quebrada e o zip que não abre
    assert "4 figurinhas novas" in mf.resumo(res) and "1 que você já tinha" in mf.resumo(res)
    assert len(col) == 6

    # a usada por último aparece primeiro; apagar tira o arquivo
    ultima = col.lista()[-1]
    col.usada(ultima["id"])
    assert col.lista()[0]["id"] == ultima["id"]
    col.apagar(ultima["id"])
    assert len(col) == 5 and not col.caminho(ultima).exists()
    assert col.dados(ultima["id"]) is None

    # limite por conta
    monkeypatch.setattr(mf, "LIMITE", 5)
    res = col.importar([pacote])
    assert res["novas"] == 0
    with pytest.raises(mf.ErroFigurinha, match="apague"):
        col.adicionar(_figurinha_png((9, 9, 9)), "mais uma")
    assert mf.resumo({"novas": 0, "repetidas": 0, "erros": []}).startswith("Nenhuma")

    # cada conta tem as suas
    assert mf.Colecao(tmp_path / "outra-conta").lista() == []


def test_figurinha_propria_vai_para_o_grupo(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, minhas_figurinhas as mf, ranking

    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    srv = ServidorFalso().iniciar()
    try:
        cfg = {"url": srv.url, "chave": CHAVE}
        dono = ranking.Ranking(config.Ajustes(tmp_path / "dono.json"), cfg)
        dono.criar_conta("dono@exemplo.com", "segredo1", "Camila")
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "aluno.json"), cfg)
        aluno.criar_conta("aluno@exemplo.com", "segredo1", "Joana")
        cod = dono.criar_grupo("Turma")
        aluno.entrar_grupo(cod)

        col = mf.Colecao(tmp_path / "aluno")
        item, _ = col.adicionar(_figurinha_png((250, 200, 40), 512, animada=True), "STK.webp")
        dados = col.dados(item["id"])[1]
        anexo = aluno.enviar_figurinha(cod, dados, item)
        assert anexo["figurinha"] is True and anexo["tipo"] == "imagem" and anexo["mime"] == "image/webp"
        assert anexo["caminho"].startswith(f"{cod}/{aluno.usuario_id}/") and anexo["largura"] == 512
        aluno.forum_publicar(cod, "", anexos=[anexo])
        recebida = dono.forum(cod)[0]["anexos"][0]
        assert recebida["figurinha"] is True
        monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache-dono")
        baixada = dono.baixar_anexo(recebida)
        assert baixada == dados  # animada chega igual
        # quem recebe guarda nas dele
        assert mf.Colecao(tmp_path / "dono").adicionar(baixada, "grupo")[0]["animada"]
        # GIF de verdade também vale
        item_gif, _ = col.adicionar(_gif_animado(), "pulando.gif")
        assert aluno.enviar_figurinha(cod, col.dados(item_gif["id"])[1], item_gif)["tipo"] == "gif"
    finally:
        srv.parar()


def _gif_animado() -> bytes:
    import io

    from PIL import Image

    saida = io.BytesIO()
    q = [Image.new("RGB", (200, 200), (i * 90, 40, 200 - i * 60)) for i in range(3)]
    q[0].save(saida, "GIF", save_all=True, append_images=q[1:], duration=80, loop=0)
    return saida.getvalue()


def test_mensagem_de_servidor_sem_sql_novo():
    from aprova import ranking

    class R:
        status_code = 404

        def json(self):
            return {"code": "PGRST205", "message": "Could not find the table 'public.config' in the schema cache"}

    assert "SQL novo" in ranking._mensagem(R())


def test_simulado_nao_repete_o_que_voce_ja_fez(tmp_path):
    """Acerto feito dentro de um simulado conta para a questão original; o próximo simulado traz as novas primeiro."""
    from aprova import config, db, montador, sessoes

    banco = db.Banco(tmp_path / "r.db")
    aj = config.Ajustes(tmp_path / "a.json")
    pid = banco.criar_prova(titulo="Prova Dataprev", orgao="Dataprev", banca="FGV", origem_url="https://x/d.pdf", modo="questoes")
    banco.salvar_questoes(pid, [
        {"numero": i, "enunciado": f"Questão de português número {i} sobre crase e regência", "alternativas": {"A": f"a{i}", "B": f"b{i}", "C": f"c{i}", "D": f"d{i}"},
         "gabarito": "A", "disciplina": "Língua Portuguesa"}
        for i in range(1, 9)
    ])
    # a mesma questão 1 aparece em outra prova (outro cargo): é a mesma questão
    outra = banco.criar_prova(titulo="Prova Dataprev cargo 2", orgao="Dataprev", banca="FGV", origem_url="https://x/d2.pdf", modo="questoes")
    banco.salvar_questoes(outra, [{"numero": 1, "enunciado": "Questão de português número 1 sobre crase e regência", "alternativas": {"A": "a1", "B": "b1", "C": "c1", "D": "d1"},
                                   "gabarito": "A", "disciplina": "Língua Portuguesa"}])

    def fazer(prova_id, acertar):
        """Resolve o simulado como o app faz (com a referência da questão original)."""
        qs = banco.questoes(prova_id)
        t = banco.iniciar_tentativa(prova_id, "simulado")
        for q in qs:
            certo = acertar(q)
            banco.registrar_resposta(t, q["numero"], q["disciplina"], "A" if certo else "B", certo, q.get("ref") or "")
            banco.revisao_registrar(prova_id, q["numero"], q["disciplina"], certo, q.get("ref") or "")
        banco.finalizar_tentativa(t, 60, 0, len(qs))
        return {q.get("ref") for q in qs}

    s1 = montador.montar(banco, aj, "S1", [("Língua Portuguesa", 4)], filtro="Dataprev")
    assert s1["repetidas"] == {}
    vistas1 = fazer(s1["prova_id"], lambda q: True)
    with banco._tx() as c:  # o primeiro simulado foi feito semana passada
        c.execute("UPDATE respostas SET respondida_em='2026-01-05T20:00:00'")
    # o acerto dentro do simulado conta para a questão original
    assert {f"{a}:{b}" for a, b in banco.acertadas()} >= vistas1

    s2 = montador.montar(banco, aj, "S2", [("Língua Portuguesa", 4)], filtro="Dataprev")
    vistas2 = {q.get("ref") for q in banco.questoes(s2["prova_id"])}
    assert not (vistas1 & vistas2), "o segundo simulado tinha que trazer só questões novas"
    assert s2["repetidas"] == {}
    fazer(s2["prova_id"], lambda q: q["numero"] != 1)  # erra uma: ela vai para a Revisão

    # todas já vistas: volta primeiro a acertada há mais tempo, e a errada (esperando a revisão) fica por último
    s3 = montador.montar(banco, aj, "S3", [("Língua Portuguesa", 7)], filtro="Dataprev")
    refs3 = [q.get("ref") for q in banco.questoes(s3["prova_id"])]
    assert s3["repetidas"] == {"Língua Portuguesa": 7}
    errada = next(r for r in vistas2 if r in {f"{a}:{b}" for a, b in banco.em_revisao()})
    assert errada not in refs3[:7] or len(refs3) == 7 and refs3[-1] == errada
    assert set(refs3[:4]) == vistas1  # as mais antigas primeiro

    # a mesma questão em outra prova conta como vista; o treino também segue a ordem
    hist = montador.Historico(banco)
    q1_outra = next(q for q in banco.banco_de_questoes(unicas=False) if q["prova_id"] == outra)
    assert hist.ja_vista(q1_outra)
    treino = sessoes.preparar_treino(banco, "Língua Portuguesa", 3)
    assert treino


def test_mini_prova_por_disciplina_e_por_prova(tmp_path):
    """Onde focar: mini prova só de uma disciplina, da biblioteca toda ou de uma prova escolhida."""
    from aprova import db, sessoes
    from aprova.ui.miniprova import opcoes_quantidade, quantidade_padrao

    banco = db.Banco(tmp_path / "mp.db")

    def prova(titulo, n_esp, n_port, ini):
        pid = banco.criar_prova(titulo=titulo, orgao=titulo.split()[0], origem_url=f"https://x/{titulo.split()[0]}.pdf", modo="questoes")
        qs = []
        for i in range(n_esp + n_port):
            disc = "Conhecimentos Específicos" if i < n_esp else "Língua Portuguesa"
            k = ini + i
            qs.append({"numero": i + 1, "enunciado": f"Questão {k} de {disc} sobre o assunto {k} do edital", "alternativas": {"A": f"a{k}", "B": f"b{k}", "C": f"c{k}"},
                       "gabarito": "A", "disciplina": disc})
        # uma questão quebrada (PDF mal lido) não entra
        qs.append({"numero": len(qs) + 1, "enunciado": "curta", "alternativas": {"A": "x", "B": "y", "C": "z"}, "gabarito": "A", "disciplina": "Conhecimentos Específicos"})
        banco.salvar_questoes(pid, qs)
        return pid

    dataprev = prova("Dataprev 2024 Analista", 12, 4, 0)
    serpro = prova("Serpro 2023 Analista", 7, 3, 100)
    op = sessoes.opcoes_mini_prova(banco, "Conhecimentos Específicos")
    assert op["total"] == 19 and op["novas"] == 19
    assert [(p["prova_id"], p["questoes"]) for p in op["provas"]] == [(dataprev, 12), (serpro, 7)]

    # mini prova da biblioteca toda
    pid = sessoes.preparar_treino(banco, "Conhecimentos Específicos", 10, titulo="Mini prova · Conhecimentos Específicos")
    qs = banco.questoes(pid)
    assert len(qs) == 10 and {q["disciplina"] for q in qs} == {"Conhecimentos Específicos"}
    assert banco.prova(pid)["titulo"] == "Mini prova · Conhecimentos Específicos"
    # de uma prova só (ex.: o cargo da Serpro): só vêm questões dela
    pid = sessoes.preparar_treino(banco, "Conhecimentos Específicos", 20, prova_id=serpro)
    qs = banco.questoes(pid)
    assert len(qs) == 7 and all(q["ref"].startswith(f"{serpro}:") for q in qs)
    # a mini prova reaproveita a mesma prova interna e não aparece como fonte de questões
    assert all(q["prova_id"] != pid for q in banco.banco_de_questoes())
    # depois de fazer, as feitas deixam de contar como novas
    t = banco.iniciar_tentativa(pid, "simulado")
    for q in qs[:5]:
        banco.registrar_resposta(t, q["numero"], q["disciplina"], "A", True, q["ref"])
    banco.finalizar_tentativa(t, 300, 5, 7)
    op = sessoes.opcoes_mini_prova(banco, "Conhecimentos Específicos")
    assert op["novas"] == 14 and next(p for p in op["provas"] if p["prova_id"] == serpro)["novas"] == 2
    assert sessoes.preparar_treino(banco, "Direito Penal") is None
    assert sessoes.opcoes_mini_prova(banco, "Direito Penal") == {"total": 0, "novas": 0, "provas": []}

    # botões de quantidade
    assert opcoes_quantidade(0) == []
    assert opcoes_quantidade(3) == [(3, "Todas (3)")]
    assert opcoes_quantidade(19) == [(5, "5"), (10, "10"), (19, "Todas (19)")]
    assert opcoes_quantidade(200) == [(5, "5"), (10, "10"), (20, "20"), (30, "30")]
    assert quantidade_padrao(19) == 10 and quantidade_padrao(4) == 4


def test_figurinhas_na_conversa(tmp_path):
    """Mensagem só de figurinha fica compacta; recentes guardam a última primeiro; a grade tem a altura certa."""
    from aprova import config
    from aprova.ui import anexos as ax

    giphy = {"tipo": "gif", "url": "https://media1.giphy.com/media/x/200.gif", "figurinha": True}
    minha = {"tipo": "imagem", "caminho": "G/u/a.webp", "figurinha": True}
    foto = {"tipo": "imagem", "caminho": "G/u/foto.png"}
    assert ax.e_adesivo(giphy) and ax.e_adesivo(minha) and not ax.e_adesivo(foto)
    assert not ax.e_adesivo({"tipo": "gif", "url": "https://outro.com/x.gif", "figurinha": True})
    assert ax.so_figurinha({"texto": "", "figurinha": "valeu"})
    assert ax.so_figurinha({"texto": " ", "anexos": [minha]}) and ax.so_figurinha({"anexos": [giphy]})
    assert not ax.so_figurinha({"texto": "oi", "figurinha": "valeu"})
    assert not ax.so_figurinha({"titulo": "Plano", "figurinha": "valeu"})
    assert not ax.so_figurinha({"anexos": [minha, foto]}) and not ax.so_figurinha({"anexos": []})

    class App:
        aj = config.Ajustes(tmp_path / "aj.json")
        pasta_conta = tmp_path / "conta"

    app = App()
    for i in ("valeu", "kkkk", "valeu"):
        ax.lembrar_recente(app, "figurinha", i)
    ax.lembrar_recente(app, "gif", giphy)
    ax.lembrar_recente(app, "minha", "apagada-ja")
    ax.lembrar_recente(app, "figurinha", "nao-existe-mais")
    assert [(r["tipo"], r["chave"]) for r in ax.recentes(app)] == [("gif", giphy["url"]), ("figurinha", "valeu"), ("figurinha", "kkkk")]
    for i in range(30):
        ax.lembrar_recente(app, "figurinha", f"x{i}")
    assert len(app.aj.get("figurinhas_recentes")) == ax.RECENTES_MAX

    assert ax.colunas_grade(532) == 5 and ax.colunas_grade(300) == 3
    assert ax.altura_grade(0, 532) == 0
    assert ax.altura_grade(1, 532) == ax.altura_grade(5, 532) < ax.altura_grade(6, 532)
    assert ax.altura_grade(400, 532) == ax.ALTURA_GRADE


def test_resposta_antiga_sem_referencia_nao_confunde(tmp_path):
    """Respostas de antes da 1.12 no treino/revisão (prova reaproveitada) não são atribuídas à questão errada."""
    from aprova import db, sessoes

    banco = db.Banco(tmp_path / "v.db")
    pid = banco.criar_prova(titulo="P", orgao="X", origem_url="https://x/p.pdf", modo="questoes")
    banco.salvar_questoes(pid, [{"numero": i, "enunciado": f"Enunciado {i} bem diferente dos outros enunciados", "alternativas": {"A": "1", "B": "2", "C": "3"}, "gabarito": "A",
                                 "disciplina": "Informática"} for i in range(1, 4)])
    treino = sessoes.preparar_treino(banco, "Informática", 3)
    t = banco.iniciar_tentativa(treino, "estudo")
    banco.registrar_resposta(t, 1, "Informática", "A", True)  # jeito antigo: sem ref
    assert banco.historico_questoes() == {}
    # simulado montado (prova própria, não reaproveitada): dá para achar a origem pela questão
    from aprova import config, montador

    s = montador.montar(banco, config.Ajustes(tmp_path / "a.json"), "S", [("Informática", 1)], filtro="X")
    t2 = banco.iniciar_tentativa(s["prova_id"], "simulado")
    banco.registrar_resposta(t2, 1, "Informática", "A", True)  # sem ref, mas a questão do simulado sabe de onde veio
    ref = banco.questoes(s["prova_id"])[0]["ref"]
    a, b = (int(x) for x in ref.split(":"))
    assert banco.historico_questoes()[(a, b)]["acertou"]


def test_modo_web_pede_codigo_de_acesso(monkeypatch):
    """Pelo Wi-Fi, o Aprova só abre com o código do QR code; neste computador abre direto."""
    import asyncio
    import importlib.util

    from aprova import rede

    assert rede.acesso_liberado("127.0.0.1", "/", "abc")
    assert rede.acesso_liberado("::1", "/", "")
    assert not rede.acesso_liberado("192.168.0.20", "/", "segredo")
    assert not rede.acesso_liberado("192.168.0.20", "/?k=errado", "segredo")
    assert not rede.acesso_liberado("192.168.0.20", "/?k=segredo", "")  # sem código configurado, ninguém de fora
    assert rede.acesso_liberado("192.168.0.20", "/?k=segredo", "segredo")
    assert "/?k=xyz" in rede.endereco_celular(8550, "xyz")
    assert rede.nova_chave() != rede.nova_chave()

    spec = importlib.util.spec_from_file_location("main_aprova", Path(__file__).parent.parent / "main.py")
    principal = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(principal)
    abriu = []
    monkeypatch.setattr(principal, "App", lambda page, modo_web: abriu.append(page) or type("A", (), {"iniciar": lambda self: None})())
    monkeypatch.setenv(rede.CHAVE_ENV, "segredo")

    class Pagina:
        def __init__(self, ip, rota):
            self.client_ip, self.route, self.adicionados = ip, rota, []

        def add(self, *c):
            self.adicionados.extend(c)

    de_fora = Pagina("192.168.0.20", "/")
    asyncio.run(principal.principal(True)(de_fora))
    assert de_fora.adicionados and not abriu  # tela "Abra pelo QR code"
    com_codigo = Pagina("192.168.0.20", "/?k=segredo")
    asyncio.run(principal.principal(True)(com_codigo))
    assert abriu == [com_codigo]


def test_atualizacao_chega_por_notificacao(tmp_path, monkeypatch):
    """Versão nova: notificação do sistema uma vez (clicar abre aprova://atualizar) e faixa dentro do app."""
    import base64
    import json

    from aprova import __version__, atualizar, config, convite, notificar
    from aprova.ui import atualizacao

    # a notificação do Windows: texto escapado, botão e clique levando ao app
    xml = notificar.xml_toast('Versão "nova" <1.12>', "Simulados & segurança", "aprova://atualizar", "Atualizar agora")
    assert "&lt;1.12&gt;" in xml and "&amp;" in xml and 'launch="aprova://atualizar"' in xml and 'content="Atualizar agora"' in xml
    cmd = notificar.comando_windows("Título com 'aspas'", "texto", "aprova://atualizar", "Atualizar")
    script = base64.b64decode(cmd[-1]).decode("utf-16-le")
    assert cmd[0] == "powershell.exe" and notificar.APP_ID in script and "Título com ''aspas''" in script

    mostradas = []
    monkeypatch.setattr(notificar, "mostrar", lambda *a, **k: mostradas.append((a, k)) or True)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)

    class Pagina:
        def __init__(self):
            self.dialogos = []

        def show_dialog(self, d):
            self.dialogos.append(d)

    class AppFalso:
        sessao = config.AjustesMemoria()
        atualizacao = None
        atualizacao_pronta = None
        page = Pagina()

        def msg(self, t):
            self.page.dialogos.append(t)

    app = AppFalso()
    info = {"versao": "99.0.0", "notas": ["Simulados sem repetição"]}
    assert atualizacao.notificar_versao(app, info)
    assert mostradas[0][1]["link"] == "aprova://atualizar" and "99.0.0" in mostradas[0][0][0]
    assert len(app.page.dialogos) == 1  # a faixa dentro do app
    assert not atualizacao.notificar_versao(app, info)  # a mesma versão não avisa de novo
    assert len(mostradas) == 1

    # clicar na notificação: o app aberto recebe o pedido
    assert convite.acao_do_link("aprova://atualizar/") == "atualizar" and convite.acao_do_link("aprova://grupo/X") is None
    convite.guardar_acao("atualizar")
    assert convite.pegar_pendente()["acao"] == "atualizar"
    assert convite.pegar_pendente() is None

    # depois de atualizar, a primeira abertura conta a novidade (uma vez)
    app2 = AppFalso()
    app2.page = Pagina()
    app2.sessao = config.AjustesMemoria()
    (tmp_path / atualizar.PASTA).mkdir(parents=True, exist_ok=True)
    (tmp_path / atualizar.PASTA / "ultima.json").write_text(json.dumps({"versao": __version__, "de": "1.0.0"}))
    app2.sessao.set("atualizacao_info", {"versao": __version__, "notas": ["Novidade boa"]})
    atualizacao.avisar_atualizado(app2)
    assert len(app2.page.dialogos) == 1
    atualizacao.avisar_atualizado(app2)
    assert len(app2.page.dialogos) == 1



def test_questao_esquisita_fica_fora_do_simulado(tmp_path):
    """PDF mal lido (letras separadas, alternativa faltando ou repetida) não entra no simulado."""
    from aprova import config, db, montador

    banco = db.Banco(tmp_path / "q.db")
    pid = banco.criar_prova(titulo="P", orgao="TJ", origem_url="https://x/p.pdf", modo="questoes")
    boas = [{"numero": i, "enunciado": f"Sobre a Lei 8.112, assinale a alternativa correta quanto ao item {i} da lei.",
             "alternativas": {"A": f"um {i}", "B": f"dois {i}", "C": f"três {i}", "D": f"quatro {i}"}, "gabarito": "C", "disciplina": "Direito"}
            for i in range(1, 4)]
    ruins = [
        {"numero": 10, "enunciado": "A s s i n a l e a a l t e r n a t i v a c o r r e t a s o b r e", "alternativas": {"A": "1", "B": "2", "C": "3"}, "gabarito": "A", "disciplina": "Direito"},
        {"numero": 11, "enunciado": "Sobre a Lei 8.112, assinale a alternativa correta quanto à posse.", "alternativas": {"A": "igual", "B": "igual", "C": "outra"}, "gabarito": "A", "disciplina": "Direito"},
        {"numero": 12, "enunciado": "Sobre a Lei 8.112, assinale a alternativa correta quanto à vacância.", "alternativas": {"A": "só uma"}, "gabarito": "A", "disciplina": "Direito"},
    ]
    sem_gabarito = {"numero": 20, "enunciado": "Sobre a Lei 8.112, assinale a alternativa correta quanto à remoção.", "alternativas": {"A": "x", "B": "y", "C": "z"}, "disciplina": "Direito"}
    banco.salvar_questoes(pid, boas + ruins + [sem_gabarito])
    res = montador.montar(banco, config.Ajustes(tmp_path / "a.json"), "S", [("Direito", 10)], filtro="TJ")
    nums = [int(q["ref"].split(":")[1]) for q in banco.questoes(res["prova_id"])]
    assert set(nums) == {1, 2, 3, 20} and nums[-1] == 20  # a sem gabarito só no fim; as esquisitas, nunca
    assert res["faltas"] == {"Direito": 6}


def test_ia_troca_as_repetidas_por_novas(tmp_path, monkeypatch):
    """Com a chave do Claude, a IA completa o simulado e troca as questões já feitas por inéditas."""
    from aprova import config, db, ia, montador

    banco = db.Banco(tmp_path / "ia.db")
    aj = config.Ajustes(tmp_path / "a.json")
    aj.set("claude_api_key", "sk-teste")
    pid = banco.criar_prova(titulo="P", orgao="INSS", banca="Cebraspe", origem_url="https://x/p.pdf", modo="questoes")
    banco.salvar_questoes(pid, [{"numero": i, "enunciado": f"Questão {i} sobre seguridade social e benefícios do INSS.",
                                 "alternativas": {"A": f"a{i}", "B": f"b{i}", "C": f"c{i}"}, "gabarito": "A", "disciplina": "Previdenciário"}
                                for i in range(1, 4)])
    t = banco.iniciar_tentativa(pid, "estudo")
    for i in (1, 2):  # já fez duas
        banco.registrar_resposta(t, i, "Previdenciário", "A", True)
    pedidos = []

    def gerar(disc, n, *a, **k):
        pedidos.append(n)
        return [{"enunciado": f"Questão inédita {j} sobre aposentadoria por idade e carência.", "alternativas": {"A": "1", "B": "2", "C": "3", "D": "4"},
                 "gabarito": "B", "tipo": "ME"} for j in range(n)]

    monkeypatch.setattr(ia, "gerar_questoes", gerar)
    res = montador.montar(banco, aj, "S", [("Previdenciário", 4)], filtro="INSS", usar_ia=True)
    qs = banco.questoes(res["prova_id"])
    assert pedidos == [3]  # 1 que faltava + 2 repetidas
    assert len(qs) == 4 and res["geradas"] == 3 and res["repetidas"] == {}
    assert [q["ref"] for q in qs if q.get("ref")] == [f"{pid}:3"]  # da biblioteca, só a que você nunca fez
    # sem a IA, as repetidas ficam (e o app avisa)
    sem = montador.montar(banco, aj, "S2", [("Previdenciário", 4)], filtro="INSS", usar_ia=False)
    assert sem["repetidas"] == {"Previdenciário": 2} and sem["faltas"] == {"Previdenciário": 1}


def test_comentario_do_simulado(tmp_path):
    """O resultado diz o que foi bem, onde ganhar pontos e lista cada erro por matéria."""
    from aprova import coach

    r = {"acertos": 7, "total": 10, "duracao": 600, "respondidas": 9,
         "por_disc": {"Língua Portuguesa": [5, 5], "Raciocínio Lógico": [1, 4], "Informática": [1, 1]}}
    com = coach.comentar(r)
    texto = " ".join(com["paragrafos"])
    assert com["titulo"] == "Bom resultado!" and com["forte"] == "Língua Portuguesa" and com["foco"] == "Raciocínio Lógico"
    assert "errou 3 de 4" in texto and "5 de 5" in texto and "1 em branco" in texto
    devagar = coach.comentar({**r, "duracao": 9 * 400})
    assert "por questão" in " ".join(devagar["paragrafos"])
    assert coach.comentar({"acertos": 2, "total": 10, "por_disc": {"X": [2, 10]}})["titulo"] == "Simulado é para isso"
    assert coach.comentar({"acertos": 0, "total": 0})["foco"] is None

    qs = [
        {"numero": 1, "disciplina": "Raciocínio Lógico", "enunciado": "Se  todo A é B...", "alternativas": {"A": "x", "B": "y"}, "gabarito": "A", "explicacao": "Silogismo."},
        {"numero": 2, "disciplina": "Raciocínio Lógico", "enunciado": "Quantos anagramas...", "alternativas": {"A": "10", "B": "120"}, "gabarito": "B"},
        {"numero": 3, "disciplina": "Língua Portuguesa", "enunciado": "Crase", "alternativas": {"A": "a", "B": "b"}, "gabarito": "A"},
        {"numero": 4, "disciplina": "Informática", "enunciado": "Anulada", "alternativas": {"A": "a"}, "gabarito": "*"},
    ]
    erradas = coach.erradas_por_disciplina(qs, {1: "B", 3: "A"}, lambda q: q.get("gabarito"))
    assert list(erradas) == ["Raciocínio Lógico"]
    e1, e2 = erradas["Raciocínio Lógico"]
    assert (e1["sua"], e1["certa"], e1["texto_certa"], e1["explicacao"]) == ("B", "A", "x", "Silogismo.")
    assert e1["enunciado"] == "Se todo A é B..." and e2["sua"] is None


def test_pergunta_pronta_para_o_chat_de_ia():
    """Sem chave: a questão vai para o chat do Claude ou do ChatGPT já escrita (no link, se couber)."""
    from urllib.parse import parse_qs, urlparse

    from aprova import chat_ia

    q = {"numero": 5, "disciplina": "Raciocínio Lógico", "enunciado": "Qual é a negação de  'Todo servidor é pontual'?",
         "alternativas": {"A": "Nenhum servidor é pontual", "E": "Algum servidor não é pontual"}, "gabarito": "E"}
    dica = chat_ia.pergunta_questao(q, "dica", "A", mostrar_gabarito=False, banca="FGV")
    assert "Gabarito oficial" not in dica and "DICA" in dica and "Eu marquei A" in dica and "banca FGV" in dica
    exp = chat_ia.pergunta_questao(q, "explicacao", "A")
    assert "Gabarito oficial: E." in exp and "(E) Algum servidor não é pontual" in exp
    for servico, base in (("claude", "https://claude.ai/new"), ("chatgpt", "https://chatgpt.com/")):
        url = chat_ia.link(servico, exp)
        assert url.startswith(base + "?q=") and parse_qs(urlparse(url).query)["q"][0] == exp
        assert chat_ia.link(servico, "x" * 5000) == base  # longa demais: vai só pela área de transferência
    res = chat_ia.pergunta_resultado({"acertos": 7, "total": 10, "por_disc": {"RL": [1, 3]}},
                                     {"RL": [{"enunciado": "Negação de todo", "sua": "A", "certa": "E"}]}, "Simulado Dataprev")
    assert "acertei 7 de 10 (70%)" in res and "marquei A, a certa era E" in res and "3 dias" in res


def test_iniciar_atualiza_ao_abrir(tmp_path, monkeypatch):
    """Ao abrir, o iniciar.pyw confere o site e, se tem versão nova, aplica antes de mostrar o app."""
    import http.server
    import importlib.machinery
    import importlib.util
    import json
    import shutil
    import threading

    app_dir, dados, site = tmp_path / "Aprova", tmp_path / "dados", tmp_path / "site"
    (app_dir / "aprova").mkdir(parents=True)
    site.mkdir()
    shutil.copy(RAIZ / "iniciar.pyw", app_dir / "iniciar.pyw")
    shutil.copy(RAIZ / "aprova" / "atualizar.py", app_dir / "aprova" / "atualizar.py")
    (app_dir / "aprova" / "__init__.py").write_text('__version__ = "1.12.0"\n')
    (app_dir / "main.py").write_text("print('velho')\n")
    (site / "main.zip").write_bytes(_zip_do_aprova("1.13.0", {"aprova/atualizar.py": (RAIZ / "aprova" / "atualizar.py").read_text()}))

    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(site), **k)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Silencioso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}"
        (site / "versao.json").write_text(json.dumps({"versao": "1.13.0", "notas": ["Nova"], "zip": f"{url}/main.zip"}))
        monkeypatch.setenv("APROVA_DATA", str(dados))
        monkeypatch.setenv("APROVA_ATUALIZACAO_URL", f"{url}/versao.json")
        spec = importlib.util.spec_from_loader("iniciar_copia", importlib.machinery.SourceFileLoader("iniciar_copia", str(app_dir / "iniciar.pyw")))
        ini = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ini)

        # com o app já aberto (clicou num convite), não atrasa a abertura
        dados.mkdir()
        (dados / "app.vivo").write_text("1")
        assert ini.atualizar_ao_abrir(mostrar_tela=False) is None
        (dados / "app.vivo").unlink()

        assert ini.atualizar_ao_abrir(mostrar_tela=False) == "1.13.0"
        assert (app_dir / "main.py").read_text() == "print('novo')\n"
        assert '1.13.0' in (app_dir / "aprova" / "__init__.py").read_text()
        # abrindo de novo, já está na última: nada a fazer
        assert ini.atualizar_ao_abrir(mostrar_tela=False) is None
        # sem internet: abre a versão instalada, sem erro
        monkeypatch.setenv("APROVA_ATUALIZACAO_URL", "http://127.0.0.1:9/versao.json")
        assert ini.atualizar_ao_abrir(mostrar_tela=False) is None
    finally:
        srv.shutdown()


def test_app_baixa_a_atualizacao_sozinho(tmp_path, monkeypatch):
    import asyncio

    from aprova import atualizar, config, notificar
    from aprova.ui import atualizacao

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(atualizar, "preparar", lambda info, dados, atual, progresso=None, conteudo=None: info["versao"])
    avisos = []
    monkeypatch.setattr(notificar, "mostrar", lambda *a, **k: avisos.append(a[0]) or True)

    class Pagina:
        def __init__(self):
            self.dialogos = []

        def show_dialog(self, d):
            self.dialogos.append(d)

    class AppFalso:
        sessao = config.AjustesMemoria()
        atualizacao = {"versao": "99.0.0", "notas": ["Coisa nova"]}
        atualizacao_pronta = None
        page = Pagina()

        async def em_segundo_plano(self, f, *a, **k):
            return f(*a, **k)

    app = AppFalso()
    assert asyncio.run(atualizacao.baixar_sozinho(app, app.atualizacao))
    assert app.atualizacao_pronta == "99.0.0"
    assert atualizacao.notificar_pronta(app) and avisos == ["Aprova 99.0.0 pronto para usar"]
    assert not atualizacao.notificar_pronta(app)  # avisa uma vez só


# ---------------------------------------------------------------- 1.14: personagem (avatar) e foto de perfil

def test_personagem_validar_e_desenhar():
    import io as _io

    from PIL import Image

    from aprova import avatar as av

    # só passa o que o app conhece (vem do servidor, de outras pessoas)
    sujo = {"cabelo": "https://x.com/a.png", "pele": 99, "roupa": "manto", "cor_roupa": True, "usar_foto": "sim", "foto": -5,
            "item": "espada", "extra": "oi", "t": 1793000000.7}
    v = av.validar(sujo)
    assert v["cabelo"] == av.PADRAO["cabelo"] and v["pele"] == av.PADRAO["pele"] and v["roupa"] == "manto" and v["item"] == "espada"
    assert v["cor_roupa"] == av.PADRAO["cor_roupa"] and v["usar_foto"] is False and v["foto"] == 0 and v["t"] == 1793000000
    assert v["extra"] == "nenhum" and "lixo" not in av.validar({"lixo": "x"}) and av.validar(None) == av.PADRAO and av.validar(["x"]) == av.PADRAO
    assert av.validar({"usar_foto": True, "foto": 0})["usar_foto"] is False  # sem foto enviada não usa foto
    assert not av.tem_personagem(av.PADRAO) and av.tem_personagem({**av.PADRAO, "t": 5})
    # sorteio estável por semente e sempre válido
    assert av.sortear("uid-1") == av.sortear("uid-1") and av.sortear("uid-1") != av.sortear("uid-2")
    for i in range(40):
        c = av.sortear(f"s{i}")
        assert av.validar(c) == c
        assert av.boneco(c).size == (av.W2, av.H2)  # 64 x 80: o dobro da grade de montagem, com detalhes
    # todas as combinações de estilo desenham sem erro (cabelo x acessório x óculos, roupa x item x extra) e todos os gestos
    for cab, _ in av.CABELOS:
        for ac, _ in av.ACESSORIOS:
            av.boneco({**av.PADRAO, "cabelo": cab, "acessorio": ac})
        for oc, _ in av.OCULOS:
            for cor in range(len(av.CORES_OCULOS)):
                av.boneco({**av.PADRAO, "cabelo": cab, "oculos": oc, "cor_oculos": cor, "olhos": "determinado"})
    gestos = ({}, {"braco": "aceno", "aceno": 1}, {"braco": "dois", "pulo": 5}, {"respira": 1, "piscando": True})
    for corpo, _ in av.CORPOS:  # cada roupa e cada extra em cada tipo de corpo, com todos os gestos
        for i, (roupa, _) in enumerate(av.ROUPAS):
            for j, (extra, _) in enumerate(av.EXTRAS):
                item = av.ITENS[(i + j) % len(av.ITENS)][0]
                av.boneco({**av.PADRAO, "corpo": corpo, "roupa": roupa, "item": item, "extra": extra, "olhos": "feliz"}, **gestos[(i + j) % 4])
        for k, (item, _) in enumerate(av.ITENS):
            for kw in gestos:
                av.boneco({**av.PADRAO, "corpo": corpo, "item": item, "cabelo": av.CABELOS[k % len(av.CABELOS)][0]}, **kw)
    for barba, _ in av.BARBAS:  # rosto: barba x boca, olhos x detalhes
        for boca, _ in av.BOCAS:
            av.boneco({**av.PADRAO, "barba": barba, "boca": boca, "cabelo": "careca" if boca == "neutra" else "curto"})
    for olhos, _ in av.OLHOS:
        for marca, _ in av.MARCAS:
            for kw in ({}, {"piscando": True}, {"alegre": True}):
                av.boneco({**av.PADRAO, "olhos": olhos, "marca": marca}, **kw)
    for i in range(len(av.CORES_CALCA)):
        av.boneco({**av.PADRAO, "cor_calca": i})
    # tipo de corpo: quem salvou antes (sem "corpo") fica com o médio, mais magro que o desenho antigo
    assert av.validar({"cabelo": "longo", "t": 5})["corpo"] == "medio"
    largura = {}
    for corpo, _ in av.CORPOS:
        b = av.boneco({**av.PADRAO, "corpo": corpo, "item": "nenhum"})
        largura[corpo] = b.crop((0, 52, 64, 62)).getbbox()[2] - b.crop((0, 52, 64, 62)).getbbox()[0]  # altura da barriga
    assert largura["magro"] < largura["medio"] < largura["gordinho"] and largura["medio"] <= largura["forte"]
    ombro = {c: (lambda b: b[2] - b[0])(av.boneco({**av.PADRAO, "corpo": c, "item": "nenhum"}).crop((0, 50, 64, 52)).getbbox()) for c in ("medio", "forte")}
    assert ombro["forte"] > ombro["medio"]
    # a mão (e o que ela segura) acompanha o corpo: o livro do magro fica mais perto do meio
    def direita(c):
        return av.boneco({**av.PADRAO, "item": "livro", "corpo": c}).getbbox()[2]
    assert direita("magro") < direita("gordinho")
    # cabe no servidor (perfis.avatar: até 600 letras, chaves e valores simples), mesmo com os nomes mais longos
    import json as _json
    import re as _re

    maior = {**av.PADRAO, "t": 10**10, "foto": 10**10, "usar_foto": True}
    for chave, opcoes in av.CATEGORIAS.items():
        maior[chave] = max((o[0] for o in opcoes), key=len)
    for chave, lista in av.CORES.items():
        maior[chave] = len(lista) - 1
    texto = _json.dumps(av.validar(maior), separators=(", ", ": "))
    assert len(texto) <= 600, len(texto)
    for k, v in av.validar(maior).items():
        assert _re.fullmatch(r"[a-z_]{1,16}", k) and (not isinstance(v, str) or _re.fullmatch(r"[a-z0-9_-]{0,24}", v))
    # braço levantado: a mão de baixo some (ficava uma terceira mão na cintura) e aparece a mão aberta do lado da cabeça
    pele = av._rgb(av.PELES[av.PADRAO["pele"]][0])[:3]

    def pontos_de_pele(img, caixa):
        return sum(1 for n, cor in img.crop(caixa).getcolors(4000) for _ in range(n) if cor[3] and sum(abs(a - b) for a, b in zip(cor, pele)) < 40)
    quadril_esq, lado_cabeca = (16, 55, 24, 61), (8, 34, 18, 46)
    baixo, alto = av.boneco({**av.PADRAO, "item": "nenhum"}), av.boneco({**av.PADRAO, "item": "nenhum"}, braco="aceno")
    assert pontos_de_pele(baixo, quadril_esq) > 4 and pontos_de_pele(alto, quadril_esq) == 0
    assert pontos_de_pele(alto, lado_cabeca) > 8 and pontos_de_pele(baixo, lado_cabeca) == 0
    # o que fica na mão não cobre o rosto; calçado que combina com a roupa; miniaturas do criador
    for item in ("lapis", "marcatexto", "espada", "cajado", "cafe", "celular"):
        a, b = (av.boneco({**av.PADRAO, "item": i}).crop((22, 30, 42, 44)).tobytes() for i in (item, "nenhum"))
        assert a == b, item
    from aprova import avatar_pecas as pecas

    assert [pecas.calcado_de({"roupa": r}) for r in ("terno", "farda", "moletom")] == ["social", "bota", "tenis"] and pecas.calcado_de({"roupa": "terno", "calcado": "chinelo"}) == "chinelo"
    for chave, opcoes in av.CATEGORIAS.items():
        for valor, _ in opcoes:
            mini = Image.open(_io.BytesIO(av.miniatura(av.PADRAO, chave, valor)))
            assert mini.size == (av.MINI, av.MINI) and mini.convert("RGBA").getbbox(), (chave, valor)
    # busto: cabelo alto (black power) ou chapéu cabem no recorte
    for alto in ({"cabelo": "afro"}, {"cabelo": "moicano"}, {"acessorio": "chapeu"}):
        busto = Image.open(_io.BytesIO(av.rosto({**av.PADRAO, **alto}, 1, piscar=False))).convert("RGBA")
        assert busto.size == (40, 40) and busto.getbbox()[1] >= 0
        assert not any(busto.getpixel((x, 0))[3] for x in range(40)) or alto.get("acessorio")
    # 1.14.0 tinha óculos como acessório: vira o óculos redondo
    antigo = av.validar({"acessorio": "oculos", "t": 5})
    assert antigo["acessorio"] == "nenhum" and antigo["oculos"] == "redondo"
    # óculos que cobrem os olhos (escuro) escondem os olhos; os outros deixam ver
    caixa_olho = (av.OLHO_X[0], av.OLHO_Y, av.OLHO_X[0] + 5, av.OLHO_Y + 6)
    rosto_normal = av.boneco({**av.PADRAO, "cor_olhos": 2}).crop(caixa_olho).getcolors(100)
    rosto_escuro = av.boneco({**av.PADRAO, "cor_olhos": 2, "oculos": "escuro"}).crop(caixa_olho).getcolors(100)
    azul = (59, 122, 212, 255)
    assert any(c == azul for _, c in rosto_normal) and not any(c == azul for _, c in rosto_escuro)
    # olhos grandes: brilho branco em cima e pupila escura; olhos brancos ganham pupila cinza e brilho azulado
    cores_olho = {c for _, c in rosto_normal}
    assert (255, 255, 255, 255) in cores_olho and len(cores_olho) >= 5
    branco = av.CORES_OLHOS.index(next(c for c in av.CORES_OLHOS if c[1] == "Brancos"))
    olho_branco = {c for _, c in av.boneco({**av.PADRAO, "cor_olhos": branco}).crop(caixa_olho).getcolors(100)}
    assert (150, 200, 255, 255) in olho_branco
    # calvo: o alto da cabeça fica como o do careca, mas com cabelo dos lados; com entradas: a testa aparece nos cantos
    careca, calvo, curto, entradas = (av.boneco(av.validar({**av.PADRAO, "cabelo": c})) for c in ("careca", "calvo", "curto", "entradas"))
    assert calvo.getpixel((32, 25)) == careca.getpixel((32, 25)) != curto.getpixel((32, 25))
    assert calvo.crop((14, 26, 22, 36)).tobytes() != careca.crop((14, 26, 22, 36)).tobytes()
    assert entradas.getpixel((27, 29)) != curto.getpixel((27, 29)) and entradas.getpixel((32, 25)) == curto.getpixel((32, 25))
    # barba e bigode contornam a boca: nenhum pelo encosta do lado ou embaixo da boca (o bigode fica em cima)
    for barba in ("cheia", "bigode", "cavanhaque"):
        for boca, _ in av.BOCAS:
            cfg = av.validar({**av.PADRAO, "barba": barba, "boca": boca, "cor_cabelo": 1})
            pal, img = av._paleta(cfg), av.boneco(cfg)
            pelos = {pal["h"][:3], av._escura(pal["h"], 0.25)[:3], av._clara(pal["h"], 0.16)[:3]}
            na_boca = {(x, y) for x in range(26, 38) for y in range(av.BOCA_Y, av.BOCA_Y + 6)
                       if img.getpixel((x, y))[:3] == pal["m"][:3]}
            assert na_boca, (barba, boca)
            for x, y in na_boca:
                for vizinho in ((x - 1, y), (x + 1, y), (x, y + 1)):
                    assert vizinho in na_boca or img.getpixel(vizinho)[:3] not in pelos, (barba, boca, vizinho)
    # animações: WebP animado, ampliado sem borrar
    for anim in ("parado", "aceno", "pulo", "lobby"):
        im = Image.open(_io.BytesIO(av.animacao(av.sortear("x"), anim, 2)))
        assert im.format == "WEBP" and im.size == (128 * 2, 80 * 2) and getattr(im, "is_animated", False)
    assert Image.open(_io.BytesIO(av.animacao(av.sortear("x"), "lobby", 2, largura=48))).size == (96 * 2, 160)
    sozinho = Image.open(_io.BytesIO(av.animacao(av.sortear("x"), "parado", 2, cenario=False)))
    assert sozinho.size == (128, 160)
    assert Image.open(_io.BytesIO(av.membro(av.sortear("x"), "uid-9", 2))).size == (128, 160)
    assert Image.open(_io.BytesIO(av.rosto(av.sortear("x"), 2))).size == (80, 80)
    for nome, _ in av.CENARIOS:
        for larg in (64, 150):
            assert Image.open(_io.BytesIO(av.cenario_png(nome, larg, 2))).size == (larg * 4, 160)
            assert Image.open(_io.BytesIO(av.cenario_png(nome, larg, 1, quadros=4))).size == (larg * 2, 80)
    assert av.cor_fundo(av.PADRAO).startswith("#") and len(av.cor_fundo(av.PADRAO)) == 7
    # ampliado sem borrar: cada pixel vira um quadrado de cor única (nenhuma cor de meio-termo)
    q = Image.open(_io.BytesIO(av.animacao(av.PADRAO, "parado", 3, cenario=False))).convert("RGBA")
    for x in range(0, q.width, 3):
        for y in range(0, q.height, 3):
            bloco = q.crop((x, y, x + 3, y + 3)).tobytes()
            assert len({bloco[i:i + 4] for i in range(0, len(bloco), 4)}) == 1


def test_foto_de_perfil_fica_pequena_e_quadrada(tmp_path):
    import io as _io

    from PIL import Image

    from aprova import avatar as av

    grande = Image.new("RGB", (1600, 900), (200, 50, 50))
    b = _io.BytesIO()
    grande.save(b, "JPEG", quality=90)
    dados = av.preparar_foto(b.getvalue())
    im = Image.open(_io.BytesIO(dados))
    assert im.format == "WEBP" and im.size == (256, 256) and len(dados) < 300 * 1024
    with pytest.raises(Exception):
        av.preparar_foto(b"isso nao e imagem")
    with pytest.raises(ValueError):
        av.preparar_foto(b"")
    pequena = _io.BytesIO()
    Image.new("RGB", (10, 10)).save(pequena, "PNG")
    with pytest.raises(ValueError):
        av.preparar_foto(pequena.getvalue())


def test_danca_e_retrato_do_personagem():
    import io as _io

    from PIL import Image

    from aprova import avatar as av

    cfg = av.validar({**av.PADRAO, "cabelo": "calvo", "item": "livro"})
    # a dança é animada, dura mais que um gesto curto e entra no lobby e na sala da turma
    im = Image.open(_io.BytesIO(av.animacao(cfg, "danca", 1, cenario=False)))
    assert getattr(im, "is_animated", False) and im.n_frames >= len(av._quadros_danca(None))  # (quadros iguais seguidos viram um)
    assert av.duracao("danca") > av.duracao("aceno") and "danca" in dict(av.GESTOS)
    assert any(kw.get("gingado") for kw, _ in av.SEQUENCIAS["lobby"](cfg))
    assert len(av._sequencia_membro("qualquer")) == 60
    # gingado: o tronco vai para o lado e os pés ficam no lugar; vira: o boneco espelhado
    parado, torto = av.boneco(cfg), av.boneco(cfg, gingado=3)
    assert parado.crop((0, 74, 64, 80)).tobytes() == torto.crop((0, 74, 64, 80)).tobytes()
    assert parado.crop((0, 10, 64, 40)).tobytes() != torto.crop((0, 10, 64, 40)).tobytes()
    assert av.boneco(cfg, vira=True).tobytes() == parado.transpose(Image.FLIP_LEFT_RIGHT).tobytes()
    # retrato: o boneco parado no cenário, imagem fixa (para a galeria do admin)
    r = Image.open(_io.BytesIO(av.retrato(cfg, 2, 40)))
    assert r.format == "PNG" and r.size == (160, 160)


def test_app_do_celular_usa_a_pasta_do_aparelho(tmp_path):
    """Empacotado para Android/iPhone (FLET_PLATFORM), o Aprova guarda tudo na pasta privada do app
    e desliga o que só existe no computador (notificação do Windows, voz por programa do sistema)."""
    import json
    import os
    import subprocess

    codigo = (
        "import json; from aprova import config, notificar, plataforma, voz; "
        "print(json.dumps([str(config.DATA_DIR), config.PADROES['pasta_downloads'], plataforma.CELULAR, plataforma.nome(), "
        "notificar.mostrar('a', 'b'), voz.Leitor().disponivel]))"
    )
    raiz = Path(__file__).resolve().parent.parent
    for sistema, nome in (("android", "Android"), ("ios", "iPhone")):
        env = {k: v for k, v in os.environ.items() if k not in ("APROVA_DATA", "APROVA_SIMULAR_CELULAR")}
        env.update(FLET_PLATFORM=sistema, FLET_APP_STORAGE_DATA=str(tmp_path))
        saida = subprocess.run([sys.executable, "-c", codigo], cwd=raiz, env=env, capture_output=True, text=True, timeout=60)
        dados, downloads, celular, nome_lido, notificou, tem_voz = json.loads(saida.stdout.strip().splitlines()[-1])
        assert Path(dados) == tmp_path / "aprova" and Path(downloads) == tmp_path / "aprova" / "downloads"
        assert celular and nome_lido == nome and not notificou and not tem_voz
    # no computador, nada muda
    env = {k: v for k, v in os.environ.items() if k not in ("FLET_PLATFORM", "APROVA_SIMULAR_CELULAR", "APROVA_DATA")}
    saida = subprocess.run([sys.executable, "-c", codigo], cwd=raiz, env=env, capture_output=True, text=True, timeout=60)
    dados, _, celular, nome_lido, _, _ = json.loads(saida.stdout.strip().splitlines()[-1])
    assert Path(dados) == Path.home() / ".aprova" and not celular and nome_lido == "computador"


def test_falas_do_personagem():
    import random

    from aprova import falas

    # {nome} vira o nome; sem nome, a vírgula some junto
    assert falas.formatar("Vamos estudar, {nome}!", "Natanael") == "Vamos estudar, Natanael!"
    assert falas.formatar("Vamos estudar, {nome}!", "") == "Vamos estudar!"
    assert falas.formatar("{nome}, bora!", "") == "Bora!"
    # ajustes mexidos voltam ao formato conhecido; frases próprias são limpas e limitadas
    v = falas.validar({"ligado": 0, "tipos": ["engracadas", "xx"], "minhas": ["  oi  ", "", 3, "a" * 200], "intervalo": 7, "nome": " Nat "})
    assert v == {"ligado": False, "nome": "Nat", "tipos": ["engracadas"], "minhas": ["oi", "a" * falas.MAX_TAMANHO],
                 "intervalo": falas.PADRAO["intervalo"]}
    assert falas.linhas_para_frases("Bora, {nome}!\n\n  Foco  \n") == ["Bora, {nome}!", "Foco"]
    assert falas.validar(None) == falas.PADRAO
    # só sai frase dos tipos escolhidos (e das próprias), com o nome, sem repetir a anterior
    rnd = random.Random(3)
    so_minhas = {"tipos": [], "minhas": ["Bora, {nome}!", "Foco, {nome}."]}
    ditas = {falas.escolher(so_minhas, rnd=rnd, nome_padrao="Ana")[0] for _ in range(20)}
    assert ditas == {"Bora, Ana!", "Foco, Ana."}
    a = falas.escolher(so_minhas, anterior="Bora, Ana!", rnd=rnd, nome_padrao="Ana")
    assert a == ("Foco, Ana.", "")
    assert falas.escolher({"tipos": [], "minhas": []}) is None
    # lembretes do dia: revisão, meta, sequência e hora; meta cumprida faz o boneco dançar
    dia = dict(falas.do_dia({"hora": 23, "revisao": 13, "meta_hoje": 7200, "feito_hoje": 7200, "sequencia": 5}))
    assert any("13 questões" in f for f in dia) and dia["Meta do dia cumprida! Hoje eu danço!"] == "danca"
    assert any("5 dias seguidos" in f for f in dia) and any("tarde" in f for f in dia)
    assert any("Faltam 1h00" in f for f, _ in falas.do_dia({"hora": 15, "meta_hoje": 7200, "feito_hoje": 3600}))
    # todas as frases prontas cabem no balão
    for lista in falas.FRASES.values():
        for frase, gesto in lista:
            assert len(falas.formatar(frase, "Natanael")) <= 70 and gesto in ("", "aceno", "pulo", "danca")


def test_avatar_no_servidor_grupo_ranking_e_forum(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import avatar as av
    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        cfg = {"url": srv.url, "chave": CHAVE}
        ana = ranking.Ranking(config.Ajustes(tmp_path / "ana.json"), cfg)
        ana.criar_conta("ana@exemplo.com", "segredo1", "Ana")
        beto = ranking.Ranking(config.Ajustes(tmp_path / "beto.json"), cfg)
        beto.criar_conta("beto@exemplo.com", "segredo1", "Beto")
        cod = ana.criar_grupo("Turma Avatar")
        beto.entrar_grupo(cod)

        meu = {**av.sortear("ana"), "roupa": "manto", "t": av.agora(), "lixo": "x"}
        salvo = ana.salvar_avatar(meu)
        assert "lixo" not in salvo and salvo["roupa"] == "manto"
        assert ana.perfil()["avatar"]["roupa"] == "manto"
        # aparece para a turma: membros, fórum, respostas e ranking
        membros = {m["apelido"]: m for m in beto.membros_grupo(cod)}
        assert membros["Ana"]["avatar"]["roupa"] == "manto" and membros["Beto"]["avatar"] is None
        ana.forum_publicar(cod, "Olha meu personagem")
        post = beto.forum(cod)[0]
        assert post["avatar"]["roupa"] == "manto"
        beto.forum_responder(post["id"], "Que legal!")
        assert ana.forum_respostas(post["id"])[0]["avatar"] is None
        srv.dados.tabelas["estatisticas"].append({"usuario_id": ana.usuario_id, "semana": ranking.inicio_semana().isoformat(), "segundos": 600,
                                                  "questoes": 5, "acertos": 4, "dias": 1, "sequencia": 1})
        assert next(l for l in beto.ranking() if l["apelido"] == "Ana")["avatar"]["roupa"] == "manto"
        # ninguém muda o avatar dos outros (o PATCH só pega a própria linha)
        beto._pedir("PATCH", f"/rest/v1/perfis?id=eq.{ana.usuario_id}", json={"avatar": {"roupa": "terno"}}, cabecalhos={"Prefer": "return=minimal"})
        assert ana.perfil()["avatar"]["roupa"] == "manto"

        # foto: só WebP pequeno; cada um troca a sua; os outros baixam (e fica guardada por versão)
        import io as _io

        from PIL import Image

        b = _io.BytesIO()
        Image.new("RGB", (500, 400), (10, 120, 200)).save(b, "PNG")
        foto = av.preparar_foto(b.getvalue())
        with pytest.raises(ranking.ErroRanking):
            ana.enviar_foto(b.getvalue())  # PNG cru não vai
        ana.enviar_foto(foto)
        ana.enviar_foto(foto)  # trocar de novo não dá erro
        ana.salvar_avatar({**salvo, "foto": 1793000123, "usar_foto": True})
        assert beto.baixar_foto(ana.usuario_id, 1793000123) == foto
        assert beto.baixar_foto(beto.usuario_id, 0) is None
        with pytest.raises(ranking.ErroRanking):
            beto.baixar_foto("../anexos/x", 1)
        beto.enviar_foto(foto)
        assert set(srv.dados.fotos) == {f"{ana.usuario_id}.webp", f"{beto.usuario_id}.webp"}
        ana.apagar_foto()
        assert set(srv.dados.fotos) == {f"{beto.usuario_id}.webp"}

        # servidor sem o SQL da 1.14: tudo continua funcionando, sem avatar, e salvar explica o que falta
        srv.dados.sem_avatar = True
        velho = ranking.Ranking(config.Ajustes(tmp_path / "velho.json"), cfg)
        velho.entrar("beto@exemplo.com", "segredo1")
        assert [m["apelido"] for m in velho.membros_grupo(cod)] == ["Ana", "Beto"]
        assert velho.forum(cod)[0]["texto"] == "Olha meu personagem" and velho.ranking() and velho.perfil()["apelido"] == "Beto"
        with pytest.raises(ranking.ErroRanking, match="SQL novo"):
            velho.salvar_avatar(av.sortear("b"))
    finally:
        srv.parar()



def test_admin_tira_foto_de_perfil(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import avatar as av
    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        cfg = {"url": srv.url, "chave": CHAVE}
        adm = ranking.Ranking(config.Ajustes(tmp_path / "adm.json"), cfg)
        adm.criar_conta("adm@exemplo.com", "segredo1", "Natan")
        srv.dados.tabelas["perfis"][0]["papel"] = "admin"
        adm.atualizar_perfil()
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "al.json"), cfg)
        aluno.criar_conta("al@exemplo.com", "segredo1", "Joana")
        import io as _io

        from PIL import Image

        b = _io.BytesIO()
        Image.new("RGB", (300, 300), (1, 2, 3)).save(b, "PNG")
        aluno.enviar_foto(av.preparar_foto(b.getvalue()))
        aluno.salvar_avatar({**av.sortear("j"), "foto": 1793000000, "usar_foto": True, "t": 1793000000})
        joana = next(u for u in adm.usuarios() if u["apelido"] == "Joana")
        assert joana["avatar"]["usar_foto"] is True
        with pytest.raises(ranking.ErroRanking):
            aluno.tirar_foto_de(adm.usuario_id)  # só admin
        adm.tirar_foto_de(joana["id"])
        joana = next(u for u in adm.usuarios() if u["apelido"] == "Joana")
        assert joana["avatar"]["usar_foto"] is False and joana["avatar"]["foto"] == 0 and joana["avatar"]["t"] == 1793000000
        assert srv.dados.fotos == {}
    finally:
        srv.parar()


def test_https_pelo_sistema_e_erro_explicado():
    """Computador da aluna: CERTIFICATE_VERIFY_FAILED ao baixar a janela do Flet. O app passa a verificar pelo sistema."""
    import subprocess

    from aprova import certificados

    codigo = (
        "import ssl, sys; sys.path.insert(0, '.');"
        "from aprova import certificados as c;"
        "a = c.confiar_no_sistema(); b = c.confiar_no_sistema();"
        "print(a, b, ssl.SSLContext.__module__)"
    )
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, cwd=Path(__file__).parent.parent, timeout=60).stdout.split()
    assert saida[0] == saida[1] == "truststore" and saida[2].startswith("truststore")
    erro = "Traceback ...\nurllib.error.URLError: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1032)>"
    assert "certificado de segurança do GitHub" in certificados.explicar_erro(erro)
    assert "uns 30 MB" in certificados.explicar_erro("urllib.error.URLError: <urlopen error [Errno 11001] getaddrinfo failed>")
    assert certificados.explicar_erro("KeyError: 'x'") == ""
    # o main.py liga isso antes de importar o Flet; o iniciar.pyw, antes de qualquer download
    main = (Path(__file__).parent.parent / "main.py").read_text(encoding="utf-8")
    assert main.index("confiar_no_sistema()") < main.index("import flet as ft")
    iniciar = (Path(__file__).parent.parent / "iniciar.pyw").read_text(encoding="utf-8")
    trecho = iniciar[iniciar.index("def main() -> None:"):]
    assert trecho.index("_confiar_certificados()") < trecho.index("atualizar_ao_abrir()")
    assert "truststore" in (Path(__file__).parent.parent / "requirements.txt").read_text()


def test_versao_que_nao_abre_volta_sozinha(tmp_path, monkeypatch):
    """1.24: a versão nova deu erro ao abrir (ou fechou sozinha várias vezes): volta para a anterior e pula essa versão."""
    import http.server
    import importlib.machinery
    import importlib.util
    import json
    import shutil
    import threading

    from aprova import atualizar

    app_dir, dados, site = tmp_path / "Aprova", tmp_path / "dados", tmp_path / "site"
    (app_dir / "aprova").mkdir(parents=True)
    site.mkdir()
    shutil.copy(RAIZ / "iniciar.pyw", app_dir / "iniciar.pyw")
    shutil.copy(RAIZ / "aprova" / "atualizar.py", app_dir / "aprova" / "atualizar.py")
    (app_dir / "aprova" / "__init__.py").write_text('__version__ = "1.23.0"\n')
    (app_dir / "main.py").write_text("print('velho')\n")
    atual = (RAIZ / "aprova" / "atualizar.py").read_text()

    def publicar(versao: str, main: str):
        import io
        import zipfile

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zz:
            zz.writestr("aprova-main/main.py", main)
            zz.writestr("aprova-main/aprova/__init__.py", f'__version__ = "{versao}"\n')
            zz.writestr("aprova-main/aprova/novo.py", "X = 1\n")
            zz.writestr("aprova-main/aprova/atualizar.py", atual)
        z = buf.getvalue()
        (site / f"v{versao}.zip").write_bytes(z)
        (site / "versao.json").write_text(json.dumps({"versao": versao, "notas": ["x"], "zip": f"{url}/v{versao}.zip"}))

    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(site), **k)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Silencioso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}"
        monkeypatch.setenv("APROVA_DATA", str(dados))
        monkeypatch.setenv("APROVA_ATUALIZACAO_URL", f"{url}/versao.json")
        spec = importlib.util.spec_from_loader("iniciar_volta", importlib.machinery.SourceFileLoader("iniciar_volta", str(app_dir / "iniciar.pyw")))
        ini = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ini)

        publicar("1.24.0", "raise RuntimeError('quebrou')\n")
        assert ini.atualizar_ao_abrir(mostrar_tela=False) == "1.24.0"
        assert (app_dir / "aprova" / "novo.py").exists() and atualizar.em_teste(dados)
        assert ini.voltar_se_preciso() is None  # 1ª abertura sem confirmar: ainda dá uma chance

        # deu erro ao abrir: volta na hora para a 1.23.0, com os arquivos de antes
        assert ini.voltar_se_preciso("Traceback...\nRuntimeError: quebrou") == "1.23.0"
        assert (app_dir / "main.py").read_text() == "print('velho')\n"
        assert '"1.23.0"' in (app_dir / "aprova" / "__init__.py").read_text()
        assert not (app_dir / "aprova" / "novo.py").exists()  # arquivo que veio só na versão nova sai
        assert atualizar.versao_pulada(dados) == "1.24.0" and atualizar.ultima(dados)["voltou"]
        assert "não abriu" in (dados / "instalacao.log").read_text(encoding="utf-8")
        # a versão que não abriu fica pulada; a correção (mais nova) chega normalmente
        assert ini.atualizar_ao_abrir(mostrar_tela=False) is None
        assert ini.voltar_se_preciso("outro erro") is None  # já voltou: não volta de novo
        publicar("1.24.1", "print('consertado')\n")
        assert ini.atualizar_ao_abrir(mostrar_tela=False) == "1.24.1"
        assert (app_dir / "main.py").read_text() == "print('consertado')\n"
        # a janela apareceu: a versão fica e as aberturas seguintes não contam mais
        atualizar.confirmar(dados)
        assert not atualizar.em_teste(dados)
        for _ in range(5):
            assert ini.voltar_se_preciso() is None
        assert (app_dir / "main.py").read_text() == "print('consertado')\n"
    finally:
        srv.shutdown()


def test_versao_que_fecha_sozinha_volta_na_terceira_abertura(tmp_path):
    """Sem erro (a janela só não aparece): duas aberturas sem confirmar e na terceira volta."""
    from aprova import atualizar

    raiz, dados = tmp_path / "app", tmp_path / "dados"
    raiz.mkdir()
    (raiz / "main.py").write_text("velho")
    novo = dados / atualizar.PASTA / "novo"
    novo.mkdir(parents=True)
    (novo / "main.py").write_text("novo")
    (dados / atualizar.PASTA / "pronta.json").write_text('{"versao": "2.0.0", "de": "1.0.0"}')
    assert atualizar.aplicar_pendente(raiz, dados) == "2.0.0"
    assert (raiz / "main.py").read_text() == "novo"
    assert [atualizar.contar_abertura(dados) for _ in range(3)] == [False, False, True]
    assert atualizar.voltar(raiz, dados) == "1.0.0" and (raiz / "main.py").read_text() == "velho"
    # versões antigas gravavam o ultima.json sem a marca: contam como confirmadas (nunca volta sozinho)
    (dados / atualizar.PASTA / "ultima.json").write_text('{"versao": "2.0.0", "de": "1.0.0"}')
    assert not atualizar.em_teste(dados) and not atualizar.contar_abertura(dados) and atualizar.voltar(raiz, dados) is None


def test_versao_publicada_aponta_para_a_etiqueta(tmp_path, monkeypatch):
    """1.24: o versao.json aponta para o .zip fixo da versão (etiqueta), não para a main."""
    import importlib.util
    import json
    import shutil

    from aprova import atualizar

    raiz = tmp_path / "Aprova"
    (raiz / "aprova").mkdir(parents=True)
    (raiz / "docs").mkdir()
    (raiz / "ferramentas").mkdir()
    shutil.copy(RAIZ / "ferramentas" / "nova_versao.py", raiz / "ferramentas" / "nova_versao.py")
    (raiz / "aprova" / "__init__.py").write_text('__version__ = "1.23.0"\n')
    (raiz / "pyproject.toml").write_text('[project]\nname = "aprova"\nversion = "1.23.0"\n')
    spec = importlib.util.spec_from_file_location("nova_versao_copia", raiz / "ferramentas" / "nova_versao.py")
    nv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nv)
    assert nv.main(["x", "1.24.0", "Novidade"]) == 0
    dados = json.loads((raiz / "docs" / "versao.json").read_text(encoding="utf-8"))
    assert dados["zip"] == "https://github.com/NatanaelSantz/aprova/archive/refs/tags/v1.24.0.zip"
    assert atualizar.zip_confiavel(dados["zip"])
    assert 'version = "1.24.0"' in (raiz / "pyproject.toml").read_text()
    # o README e o site baixam a última versão publicada, nunca a main
    for arq in (RAIZ / "README.md", RAIZ / "docs" / "index.html", RAIZ / "docs" / "convite" / "index.html"):
        texto = arq.read_text(encoding="utf-8")
        assert "refs/heads/main.zip" not in texto and "releases/latest/download/Aprova.zip" in texto, arq.name


def test_segredos_cifrados_no_windows(tmp_path, monkeypatch):
    """1.24: chave da API e login guardados cifrados (DPAPI no Windows); de outro computador, pede de novo."""
    import json
    import sys

    from aprova import config

    if sys.platform != "win32":  # aqui finge o Windows com uma "cifra" reversível
        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setattr(config, "_dpapi", lambda dados, cifrar: dados[::-1] if dados != b"QUEBRADO"[::-1] else (_ for _ in ()).throw(OSError("x")))
    arq = tmp_path / "ajustes.json"
    arq.write_text(json.dumps({"claude_api_key": "sk-ant-antiga", "nome": "Ana"}), encoding="utf-8")
    aj = config.Ajustes(arq)  # texto puro de versões antigas: cifra ao abrir
    guardado = json.loads(arq.read_text(encoding="utf-8"))
    assert guardado["claude_api_key"].startswith("dpapi:") and "sk-ant" not in arq.read_text(encoding="utf-8")
    assert aj["claude_api_key"] == "sk-ant-antiga" and aj.chave_claude == "sk-ant-antiga" and aj["nome"] == "Ana"
    aj.set("ranking_refresh", "token-123")
    assert "token-123" not in arq.read_text(encoding="utf-8") and config.Ajustes(arq).get("ranking_refresh", "") == "token-123"
    # cifrado em outro computador (não abre aqui): fica vazio e o app pede de novo, sem quebrar
    if sys.platform == "win32" and config._dpapi.__name__ != "_dpapi":
        arq.write_text(json.dumps({"claude_api_key": "dpapi:" + __import__("base64").b64encode(b"QUEBRADO"[::-1]).decode()}), encoding="utf-8")
        assert config.Ajustes(arq)["claude_api_key"] == ""


def test_lista_de_disciplinas_leve(tmp_path):
    """1.24: as telas pegam só os nomes das disciplinas (sem montar o banco de questões inteiro)."""
    from aprova.db import Banco

    b = Banco(tmp_path / "a.db")
    p = b.criar_prova(titulo="P", origem_url="u1")
    b.salvar_questoes(p, [{"numero": 1, "enunciado": "x", "disciplina": "Matemática", "alternativas": {"A": "a"}},
                          {"numero": 2, "enunciado": "y", "disciplina": "Língua Portuguesa", "alternativas": {"A": "a"}},
                          {"numero": 3, "enunciado": "", "disciplina": "Vazia", "alternativas": {}}])
    s = b.criar_prova(titulo="Simulado", origem_url="aprova://simulado/1")
    b.salvar_questoes(s, [{"numero": 1, "enunciado": "z", "disciplina": "Só no simulado", "alternativas": {"A": "a"}}])
    assert b.disciplinas() == sorted({q["disciplina"] for q in b.banco_de_questoes()}) == ["Língua Portuguesa", "Matemática"]


def test_espaco_usado_no_servidor(tmp_path):
    """1.24: o Admin vê quanto do plano grátis já foi usado; servidor sem o SQL novo não quebra a tela."""
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        r = ranking.Ranking(config.Ajustes(tmp_path / "a.json"), {"url": srv.url, "chave": CHAVE})
        r.criar_conta("admin@exemplo.com", "segredo1", "Natan")
        assert r.eh_admin  # a primeira conta com e-mail vira admin
        uso = r.uso_do_servidor()
        assert uso["banco"] == 38 * 1024 * 1024 and uso["arquivos"] >= 212 * 1024 * 1024 and "anexos" in uso["pastas"]
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "b.json"), {"url": srv.url, "chave": CHAVE})
        aluno.criar_conta("aluno@exemplo.com", "segredo1", "Aluno")
        assert aluno.uso_do_servidor() == {"banco": 0, "arquivos": 0, "pastas": {}}  # aluno não vê nada
        srv.dados.sem_sql_124 = True
        assert r.uso_do_servidor() is None  # servidor antigo: a tela pede para rodar o SQL novo
    finally:
        srv.parar()


def _tela_prova(tmp_path, modo="simulado"):
    """Tela de prova com um app mínimo (sem janela), para testar a lógica das interações."""
    from types import SimpleNamespace

    from aprova import config
    from aprova.db import Banco
    from aprova.ui import tema
    from aprova.ui.prova import TelaProva

    b = Banco(tmp_path / "p.db")
    pid = b.criar_prova(titulo="Prova", origem_url="u", n_questoes=2)
    b.salvar_questoes(pid, [{"numero": 1, "enunciado": "Crase", "disciplina": "Língua Portuguesa", "gabarito": "B",
                             "alternativas": {"A": "a", "B": "b", "C": "c", "D": "d", "E": "e"}},
                            {"numero": 2, "enunciado": "Julgue", "disciplina": "Direito", "tipo": "CE", "gabarito": "C", "alternativas": {}}])
    app = SimpleNamespace(db=b, aj=config.AjustesMemoria(), c=tema.paleta("claro"), largo=True, marcar_atividade=lambda: None,
                          page=SimpleNamespace(update=lambda: None), leitor=SimpleNamespace(parar=lambda: None))
    t = TelaProva(app, b.prova(pid), modo)
    t._atualizar = lambda: None
    return t


def test_riscar_alternativas(tmp_path):
    """1.25: riscar (eliminar) alternativas: botão, botão direito ou Shift + letra."""
    from types import SimpleNamespace

    import flet as ft

    t = _tela_prova(tmp_path, "simulado")
    t.riscar("A")
    t.riscar("C")
    assert t.riscadas[1] == {"A", "C"}
    t.riscar("C")  # de novo: desfaz
    assert t.riscadas[1] == {"A"}
    t.responder("A")  # marcou a riscada: o risco sai
    assert t.respostas[1] == "A" and "A" not in t.riscadas[1]
    t.riscar("A")  # riscou a marcada: desmarca
    assert 1 not in t.respostas and t.riscadas[1] == {"A"}
    tecla = SimpleNamespace(key="D", shift=True, ctrl=False, alt=False, meta=False)
    t.tecla(tecla)
    assert t.riscadas[1] == {"A", "D"} and 1 not in t.respostas
    t.tecla(SimpleNamespace(key="B", shift=False, ctrl=False, alt=False, meta=False))
    assert t.respostas[1] == "B"
    # na tela: a riscada aparece cortada e com o botão de desfazer
    tela = t._principal_questao()

    def achar(ctrl, tipo, acc):
        if isinstance(ctrl, tipo):
            acc.append(ctrl)
        for filho in (getattr(ctrl, "controls", None) or []) + [x for x in (getattr(ctrl, "content", None),) if isinstance(x, ft.Control)]:
            achar(filho, tipo, acc)
        return acc

    textos = achar(tela, ft.Text, [])
    cortados = [x.value for x in textos if x.style and getattr(x.style, "decoration", None) == ft.TextDecoration.LINE_THROUGH]
    assert sorted(cortados) == ["a", "d"]
    assert len(achar(tela, ft.GestureDetector, [])) == 5  # botão direito risca
    # Certo/Errado: não tem o que riscar
    t.ir_para(1)
    t.riscar("C")
    assert not t.riscadas.get(2) or t.riscadas[2] == {"C"}
    tela2 = t._principal_questao()
    assert not achar(tela2, ft.GestureDetector, [])
    # no modo estudo, depois de responder (corrigida), não risca mais
    e = _tela_prova(tmp_path / "e", "estudo")
    e.responder("B")
    e.riscar("A")
    assert not e.riscadas.get(1)


def test_meu_concurso(tmp_path):
    """1.25: meu concurso com a data da prova: contagem, provas dele no foco e o personagem lembra."""
    from datetime import date, timedelta
    from types import SimpleNamespace

    from aprova import config, falas
    from aprova.db import Banco
    from aprova.ui import meu_concurso as mc

    assert mc.sugerir_filtro("TJSP - Tribunal de Justiça do Estado de São Paulo") == "TJSP"
    assert mc.sugerir_filtro("Prefeitura de Matão") == "Matão" and mc.sugerir_filtro("Dataprev 2026") == "Dataprev"
    assert mc.ler_data("14/12/2026") == date(2026, 12, 14) and mc.ler_data("1/2/27") == date(2027, 2, 1)
    assert mc.ler_data("31/02/2026") is None and mc.ler_data("amanhã") is None
    assert mc.eh_do_concurso({"titulo": "Escrevente Técnico TJ-SP Vunesp 2023"}, "TJSP")
    assert mc.eh_do_concurso({"titulo": "Escrevente TJSP"}, "tj sp") and not mc.eh_do_concurso({"titulo": "Dataprev"}, "TJSP")
    assert mc.frase_contagem(47, "TJ-SP") == "Faltam 47 dias para a prova do TJ-SP"
    assert mc.frase_contagem(1, "TJ-SP") == "A prova do TJ-SP é amanhã" and "Boa prova" in mc.frase_contagem(0, "X")

    b = Banco(tmp_path / "a.db")
    tj = b.criar_prova(titulo="Escrevente TJ-SP 2023", origem_url="u1")
    b.salvar_questoes(tj, [{"numero": i, "enunciado": "x", "disciplina": "Direito Processual" if i < 8 else "Português", "alternativas": {"A": "a"}}
                           for i in range(1, 11)])
    outra = b.criar_prova(titulo="Analista Dataprev", origem_url="u2")
    b.salvar_questoes(outra, [{"numero": i, "enunciado": "y", "disciplina": "Informática", "alternativas": {"A": "a"}} for i in range(1, 31)])
    app = SimpleNamespace(db=b, aj=config.AjustesMemoria())
    assert mc.dados(app) == {} and mc.provas_do_concurso(app) == set() and mc.dias_para_a_prova(app) is None
    app.aj.set("meu_concurso", {"nome": "TJ-SP", "filtro": "TJSP", "data": (date.today() + timedelta(days=30)).isoformat()})
    assert mc.provas_do_concurso(app) == {tj} and mc.dias_para_a_prova(app) == 30
    # o foco olha só as provas do concurso
    assert [p["disciplina"] for p in b.prioridades(5)][0] == "Informática"
    foco = b.prioridades(5, provas={tj})
    assert [p["disciplina"] for p in foco] == ["Direito Processual", "Português"] and abs(foco[0]["peso"] - 0.7) < 1e-9
    # o personagem lembra quantos dias faltam
    frases = [f for f, _ in falas.do_dia({"dias_prova": 30, "concurso": "TJ-SP"})]
    assert any("Faltam 30 dias para a prova do TJ-SP" in f for f in frases)
    assert any("Hoje é a prova" in f for f, _ in falas.do_dia({"dias_prova": 0, "concurso": "TJ-SP"}))
    assert not any("prova do" in f for f, _ in falas.do_dia({"dias_prova": -3, "concurso": "TJ-SP"}))


def test_copia_de_seguranca(tmp_path):
    """1.25: salvar uma cópia dos estudos e restaurar em outro computador (ou voltar atrás)."""
    import json
    import sqlite3
    import zipfile

    import pytest

    from aprova import config, copia
    from aprova.db import Banco

    casa, novo = tmp_path / "casa", tmp_path / "novo"
    casa.mkdir()
    b = Banco(casa / "aprova.db")
    pid = b.criar_prova(titulo="TJ-SP 2023", origem_url="u1")
    b.salvar_questoes(pid, [{"numero": 1, "enunciado": "x", "disciplina": "Português", "alternativas": {"A": "a"}, "gabarito": "A"}])
    t = b.iniciar_tentativa(pid, "estudo")
    b.registrar_resposta(t, 1, "Português", "A", True)
    aj = config.Ajustes(casa / "ajustes.json")
    aj.set("nome", "Ana")
    aj.set("claude_api_key", "sk-ant-segredo")
    aj.set("meta_horas_semana", 15)
    (casa / "marcados").mkdir()
    (casa / "marcados" / "lei.pdf").write_bytes(b"%PDF-1.4 marcado")
    (casa / "marcados" / "indice.json").write_text(json.dumps({"x1": {"titulo": "Lei", "copia": str(casa / "marcados" / "lei.pdf")}}))

    arquivo = tmp_path / copia.nome_sugerido()
    resumo = copia.criar(casa, arquivo, b)
    assert resumo["respondidas"] == 1 and resumo["provas"] == 1 and arquivo.suffix == ".aprova"
    with zipfile.ZipFile(arquivo) as z:
        dentro = z.read("ajustes.json").decode()
        assert "sk-ant-segredo" not in dentro and "claude_api_key" not in dentro and '"Ana"' in dentro  # segredos não vão
    assert copia.ler(arquivo)["respondidas"] == 1

    # outro computador: restaura em cima de estudos que já existiam (que ficam guardados antes)
    novo.mkdir()
    b2 = Banco(novo / "aprova.db")
    b2.criar_prova(titulo="Outra", origem_url="u9")
    aj2 = config.Ajustes(novo / "ajustes.json")
    aj2.set("claude_api_key", "sk-ant-deste-pc")
    copia.restaurar(arquivo, novo, b2, aj2)
    assert [p["titulo"] for p in b2.provas()] == ["TJ-SP 2023"] and b2.estatisticas()["respondidas"] == 1
    assert aj2["nome"] == "Ana" and aj2["meta_horas_semana"] == 15 and aj2["claude_api_key"] == "sk-ant-deste-pc"
    indice = json.loads((novo / "marcados" / "indice.json").read_text())
    assert indice["x1"]["copia"] == str(novo / "marcados" / "lei.pdf") and (novo / "marcados" / "lei.pdf").read_bytes().startswith(b"%PDF")
    antes = [a for a in copia.automaticas(novo) if a.name.startswith("antes-de-restaurar-")]
    assert len(antes) == 1 and copia.ler(antes[0])["provas"] == 1  # dá para voltar atrás

    # cópia de uma versão antiga (sem colunas novas): o banco completa o que falta
    velho = tmp_path / "velho.db"
    con = sqlite3.connect(velho)
    con.executescript("CREATE TABLE provas (id INTEGER PRIMARY KEY, titulo TEXT, origem_url TEXT DEFAULT '', modo TEXT DEFAULT 'questoes', "
                      "n_questoes INTEGER DEFAULT 0, criada_em TEXT, cargo TEXT DEFAULT '', orgao TEXT DEFAULT '', banca TEXT DEFAULT '', ano TEXT DEFAULT '', "
                      "pdf_prova TEXT DEFAULT '', pdf_gabarito TEXT DEFAULT '', paginas INTEGER DEFAULT 0);"
                      "CREATE TABLE questoes (id INTEGER PRIMARY KEY, prova_id INTEGER, numero INTEGER, enunciado TEXT, alternativas TEXT, tipo TEXT, "
                      "disciplina TEXT, pagina INTEGER, texto_base TEXT, gabarito TEXT, explicacao TEXT);"
                      "CREATE TABLE tentativas (id INTEGER PRIMARY KEY, prova_id INTEGER, modo TEXT, inicio TEXT, fim TEXT, duracao_s INTEGER, acertos INTEGER, total INTEGER);"
                      "CREATE TABLE respostas (id INTEGER PRIMARY KEY, tentativa_id INTEGER, numero INTEGER, disciplina TEXT, resposta TEXT, correta INTEGER, respondida_em TEXT);")
    con.close()
    antigo = tmp_path / "antigo.aprova"
    with zipfile.ZipFile(antigo, "w") as z:
        z.writestr("copia.json", json.dumps({"app": "Aprova", "versao": "1.0", "criada_em": "2026-01-01T10:00:00"}))
        z.write(velho, "aprova.db")
    copia.restaurar(antigo, novo, b2, aj2)
    assert "ref" in {r[1] for r in b2._con.execute("PRAGMA table_info(respostas)")}

    # arquivo que não é cópia do Aprova
    estranho = tmp_path / "x.aprova"
    estranho.write_bytes(b"nada")
    with pytest.raises(copia.ErroCopia):
        copia.ler(estranho)


def test_copia_semanal_automatica(tmp_path):
    from aprova import copia
    from aprova.db import Banco

    b = Banco(tmp_path / "aprova.db")
    assert copia.automatica(tmp_path, b) is None  # nada estudado: não faz cópia
    b.criar_prova(titulo="P", origem_url="u1")
    dia = 86400
    t0 = 1_800_000_000
    feitas = []
    for semana in range(6):
        a = copia.automatica(tmp_path, b, agora=t0 + semana * 7 * dia)
        assert a is not None and copia.ler(a)["provas"] == 1
        feitas.append(a)
        assert copia.automatica(tmp_path, b, agora=t0 + semana * 7 * dia + dia) is None  # no meio da semana não repete
    semanais = sorted(a.name for a in copia.automaticas(tmp_path) if a.name.startswith("semanal-"))
    assert semanais == sorted(a.name for a in feitas[-copia.GUARDAR_AUTO:])  # guarda as 4 mais novas


def test_assuntos_das_questoes(tmp_path):
    """1.26: o assunto de cada questão (Crase, Concordância...) e o acerto por assunto no Painel."""
    from aprova import assuntos
    from aprova.db import Banco

    casos = [
        ("Língua Portuguesa", "Assinale a alternativa em que o acento indicativo de crase está correto.", "Crase"),
        ("Língua Portuguesa", "Assinale a frase que segue a norma-padrão quanto à concordância verbal.", "Concordância"),
        ("Língua Portuguesa", "Assinale a alternativa corretamente pontuada.", "Pontuação"),
        ("Português", "De acordo com o texto, o autor defende que", "Interpretação de texto"),
        ("Matemática", "Um produto teve aumento de 20% e depois desconto de 20%. O preço final é", "Porcentagem"),
        ("Matemática", "Se 4 servidores analisam 120 processos em 3 dias, quantos processos 6 servidores analisam em 5 dias?",
         "Razão, proporção e regra de três"),
        ("Raciocínio Lógico", "Se todo A é B e nenhum B é C, então é correto afirmar que", "Quantificadores e silogismos"),
        ("Raciocínio Lógico", "A negação de 'Pedro estuda e trabalha' é:", "Proposições e conectivos"),
        ("Raciocínio Lógico", "Qual é o próximo número da sequência 3, 7, 15, 31?", "Sequências e padrões"),
        ("Noções de Informática", "Uma mensagem de e-mail que imita um banco e pede que o usuário clique em um link é", "Segurança da informação"),
        ("Informática", "Em uma planilha, a fórmula =SOMA(A1:A3) resulta em", "Planilhas (Excel/Calc)"),
        ("Direito Constitucional", "São Poderes da União, independentes e harmônicos entre si:", "Poderes e processo legislativo"),
        ("Direito Administrativo", "Conforme a Lei 14.133, a dispensa de licitação ocorre quando", "Licitações e contratos"),
        ("Direito Administrativo", "A investidura em cargo público depende de aprovação prévia em concurso público", "Agentes públicos e servidores"),
        ("Direito Penal", "Sobre o crime de peculato, é correto afirmar", assuntos.OUTROS),  # disciplina sem regras
    ]
    for disc, enunciado, esperado in casos:
        assert assuntos.assunto(disc, enunciado) == esperado, (enunciado, assuntos.assunto(disc, enunciado))
    assert assuntos.familia("Direito Penal") is None and assuntos.familia("LÍNGUA PORTUGUESA") == "portugues"

    b = Banco(tmp_path / "a.db")
    p = b.criar_prova(titulo="P", origem_url="u1")
    qs = [("Crase", "Assinale o uso correto da crase."), ("Crase", "O acento grave está correto em"),
          ("Crase", "Há crase em"), ("Concordância", "Quanto à concordância verbal"), ("Concordância", "A concordância nominal")]
    b.salvar_questoes(p, [{"numero": i + 1, "enunciado": e, "disciplina": "Língua Portuguesa", "alternativas": {"A": "a"}, "gabarito": "A"}
                          for i, (_, e) in enumerate(qs)])
    t = b.iniciar_tentativa(p, "estudo")
    for n, certa in ((1, False), (2, False), (3, True), (4, True), (5, True)):
        b.registrar_resposta(t, n, "Língua Portuguesa", "A" if certa else "B", certa)
    # no simulado montado, a resposta conta para a questão de onde ela veio (ref)
    sim = b.criar_prova(titulo="Simulado", origem_url="aprova://simulado/1")
    b.salvar_questoes(sim, [{"numero": 1, "enunciado": "copiada", "disciplina": "Língua Portuguesa", "alternativas": {"A": "a"}, "ref": f"{p}:1"}])
    t2 = b.iniciar_tentativa(sim, "simulado")
    b.registrar_resposta(t2, 1, "Língua Portuguesa", "B", False, f"{p}:1")
    lista = assuntos.desempenho(b, "Língua Portuguesa")
    por = {i["assunto"]: (i["acertos"], i["total"]) for i in lista}
    assert por == {"Crase": (1, 4), "Concordância": (2, 2)}
    assert lista[0]["assunto"] == "Crase"  # o pior primeiro (Concordância tem poucos dados e vai para o fim)
    assert assuntos.desempenho(b, "Direito Penal") == []


def test_relatorios_de_erro(tmp_path, monkeypatch):
    """1.26: erro vira relatório limpo (sem pasta, usuário, e-mail ou chave); só vai para quem deixou, 1x por dia."""
    import logging
    from pathlib import Path as P

    from aprova import config, erros

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LOG_PATH", tmp_path / "aprova.log")
    monkeypatch.setenv("USERNAME", "natanael")
    casa = str(P.home())
    sujo = f'File "{casa}/aprova/ui/inicio.py" de natanael ana@gmail.com sk-ant-api03-abcdefghijk123'
    limpo = erros.limpar(sujo)
    assert casa not in limpo and "natanael" not in limpo and "ana@gmail.com" not in limpo and "abcdefghijk123" not in limpo
    assert "~/aprova/ui/inicio.py" in limpo

    def explode():
        return {}["chave"]

    try:
        explode()
    except KeyError as e:
        exc = e
    rel = erros.relatorio(exc, "inicio")
    assert rel["msg"] == "KeyError: 'chave'" and rel["local"] == "inicio" and len(rel["chave"]) == 16
    assert rel["chave"] == erros.relatorio(exc, "outra")["chave"]  # mesma assinatura para o mesmo erro

    enviados = []

    class RankingFalso:
        configurado = True

        def reportar_erro(self, r):
            enviados.append(r)
            return True

    import sys as _sys
    import threading as _th

    ganchos = (_sys.excepthook, _th.excepthook)
    aj = config.AjustesMemoria()
    erros.ligar(aj, RankingFalso(), lambda: "painel")
    try:
        _testar_envio(erros, exc, aj, enviados, tmp_path)
    finally:
        _sys.excepthook, _th.excepthook = ganchos
        lg = logging.getLogger("flet")
        for h in [h for h in lg.handlers if isinstance(h, erros._Pegador)]:
            lg.removeHandler(h)
        erros._estado.update(aj=None, ranking=None)


def _testar_envio(erros, exc, aj, enviados, tmp_path):
    import logging
    import time

    erros.anotar(exc)
    time.sleep(0.2)
    assert enviados == [] and "KeyError" in (tmp_path / "aprova.log").read_text(encoding="utf-8")  # sem permissão: só anota
    aj.set("enviar_erros", True)
    erros.anotar(exc)
    erros.anotar(exc)  # o mesmo erro, de novo no mesmo dia: não manda outra vez
    time.sleep(0.3)
    assert len(enviados) == 1 and enviados[0]["local"] == "painel"
    # erro num botão: o Flet anota no logger "flet" com o rastro, e o Aprova pega
    try:
        raise ValueError("botão quebrou")
    except ValueError:
        logging.getLogger("flet").error("Unhandled error in 'on_click' handler", exc_info=True)
    time.sleep(0.3)
    assert len(enviados) == 2 and enviados[1]["msg"] == "ValueError: botão quebrou"


def test_relatorios_de_erro_no_servidor(tmp_path):
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        visitante = ranking.Ranking(config.Ajustes(tmp_path / "v.json"), {"url": srv.url, "chave": CHAVE})
        rel = {"versao_app": "1.26.0", "sistema_op": "Windows 11", "local": "inicio", "msg": "KeyError: 'x'", "rastro": "...", "chave": "a1b2c3d4e5f60718"}
        assert visitante.reportar_erro(rel)  # sem conta também manda
        admin = ranking.Ranking(config.Ajustes(tmp_path / "a.json"), {"url": srv.url, "chave": CHAVE})
        admin.criar_conta("admin@exemplo.com", "segredo1", "Natan")
        lista = admin.erros()
        assert [(e["mensagem"], e["sistema"]) for e in lista] == [("KeyError: 'x'", "Windows 11")]
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "b.json"), {"url": srv.url, "chave": CHAVE})
        aluno.criar_conta("aluno@exemplo.com", "segredo1", "Aluno")
        assert aluno.erros() == []  # aluno não vê
        admin.apagar_erros("a1b2c3d4e5f60718")
        assert admin.erros() == []
        srv.dados.sem_sql_124 = True
        assert admin.erros() is None  # servidor sem o SQL novo: a aba pede para rodar
    finally:
        srv.parar()


def test_modelos_da_ia_pelo_servidor():
    """1.26: o admin troca a lista de modelos no servidor; quem estava num modelo que saiu passa para o primeiro."""
    import asyncio
    from types import SimpleNamespace

    from aprova import config
    from aprova.ui.ajustes import MODELOS, ler_modelos, modelos_ia
    from aprova.ui.app import App

    assert ler_modelos('[["claude-haiku-6", "Haiku 6"], ["X Y", "inválido"]]') == [("claude-haiku-6", "Haiku 6")]
    assert ler_modelos("claude-sonnet-6 | Sonnet 6\nlixo sem barra") == [("claude-sonnet-6", "Sonnet 6")]
    app = SimpleNamespace(sessao=config.AjustesMemoria(), aj=config.AjustesMemoria())
    assert modelos_ia(app) == list(MODELOS)

    async def em_segundo_plano(f, *a):
        return f(*a)

    app.em_segundo_plano = em_segundo_plano
    app.ranking = SimpleNamespace(config_valor=lambda chave: '[["claude-haiku-6", "Haiku 6"], ["claude-opus-6", "Opus 6"]]')
    app.aj.set("claude_modelo", "claude-sonnet-5-5")
    asyncio.run(App._buscar_modelos_ia(app))
    assert modelos_ia(app) == [("claude-haiku-6", "Haiku 6"), ("claude-opus-6", "Opus 6")]
    assert app.aj["claude_modelo"] == "claude-haiku-6"  # o dele saiu da lista
    app.aj.set("claude_modelo", "claude-opus-6")
    asyncio.run(App._buscar_modelos_ia(app))
    assert app.aj["claude_modelo"] == "claude-opus-6"  # continua na lista: não mexe


def test_celular_boneco_dando_oi_e_cartao():
    """No celular o boneco dá oi no alto de cada tela (com o nome, se tiver) e o cartão-resposta só rola quando não cabe."""
    from aprova.ui import comp
    from aprova.ui.personagem import OI_TELAS, frase_oi
    from aprova.ui.prova import altura_cartao

    from types import SimpleNamespace

    from aprova import config

    def app_falso(conta="", nome_ajustes="", apelido_boneco=""):
        """Os três nomes: o apelido da conta (ranking), o "Seu nome" dos Ajustes e o "Como ele te chama" do boneco."""
        aj = config.AjustesMemoria()
        aj.set("nome", nome_ajustes)
        aj.set("falas", {"nome": apelido_boneco})
        app = SimpleNamespace(aj=aj, nome_exibicao=conta or nome_ajustes)
        app.nome_saudacao = nome_ajustes or app.nome_exibicao
        return app

    assert frase_oi(app_falso(conta="Natanael Santos"), "provas") == "Oi, Natanael! " + OI_TELAS["provas"]
    assert frase_oi(app_falso(), "inicio") == "Oi!"
    # logado com o nome de usuário da conta, mas com o nome dos Ajustes: vale o dos Ajustes
    assert frase_oi(app_falso(conta="natan_ti2026", nome_ajustes="Natan"), "inicio").startswith("Oi, Natan!")
    # e o apelido escolhido para o boneco vale mais que tudo (inteiro, mesmo com espaço)
    assert frase_oi(app_falso(conta="natan_ti2026", nome_ajustes="Natan", apelido_boneco="Chefe Natan"), "inicio").startswith("Oi, Chefe Natan!")
    assert all(OI_TELAS[k] for k in ("concursos", "provas", "estudar", "grupos", "painel", "ajustes"))
    # 16 questões cabem num celular de 390 x 844; 120 não (aí a folha rola)
    assert altura_cartao(16, 390) < 844 * 0.85 < altura_cartao(120, 390)
    assert altura_cartao(16, 390, com_finalizar=False) < altura_cartao(16, 390)
    assert comp.aparelho() == "computador"  # nos testes não é o app do celular


def test_atualizacao_no_celular(monkeypatch):
    """APK: escolhe o arquivo pelo processador, só avisa com o APK já publicado e a obrigatória não tem "Agora não"."""
    import asyncio
    import json

    import flet as ft

    from aprova import __version__, atualizar, config
    from aprova.ui import atualizacao as at
    from aprova.ui import tema

    assert at.arquivo_apk("aarch64") == "Aprova-android.apk"
    assert at.arquivo_apk("armv8l") == at.arquivo_apk("armv7l") == "Aprova-android-antigo.apk"  # Android de 32 bits
    assert at.url_apk("2.0.0", "aarch64").endswith("/releases/download/v2.0.0/Aprova-android.apk")

    # o versao.json pode marcar a versão mínima do celular (abaixo dela, atualizar é obrigatório)
    base = {"versao": "99.0.0", "notas": ["x"], "zip": "https://github.com/NatanaelSantz/aprova/archive/refs/tags/v99.0.0.zip"}
    for extra, esperado in (({}, None), ({"celular_minima": "99.0.0"}, "99.0.0"), ({"celular_minima": "<script>"}, None)):
        monkeypatch.setattr(atualizar, "_baixar", lambda url, timeout, d={**base, **extra}: json.dumps(d).encode())
        info = atualizar.verificar(__version__)
        assert info.get("celular_minima") == esperado
    assert at.obrigatoria({"celular_minima": "99.0.0"}) and not at.obrigatoria({"celular_minima": __version__}) and not at.obrigatoria({})

    class Pagina:
        width = 390

        def __init__(self):
            self.dialogos = []

        def show_dialog(self, d):
            self.dialogos.append(d)

        def pop_dialog(self):
            pass

        def run_task(self, f, *a):
            pass

    class AppFalso:
        celular, modo_web, secao, foco, em_login = True, False, "provas", None, False
        sessao = config.AjustesMemoria()
        c = tema.paleta("claro")
        atualizacao = None
        atualizacao_pronta = None

        def __init__(self):
            self.page = Pagina()

        async def em_segundo_plano(self, f, *a):
            return f(*a)

    publicado = {"ok": False}
    monkeypatch.setattr(at, "apk_publicado", lambda url: publicado["ok"])

    async def verificar_falso(app, forcar=False):
        app.atualizacao = {"versao": "99.0.0", "notas": ["Novidade"], "zip": "z"}
        return app.atualizacao

    monkeypatch.setattr(at, "verificar", verificar_falso)
    app = AppFalso()
    assert asyncio.run(at.verificar_celular(app)) is None and app.atualizacao is None  # o APK ainda está sendo montado
    publicado["ok"] = True
    info = asyncio.run(at.verificar_celular(app))
    assert info["apk"] == at.url_apk("99.0.0") and app.atualizacao == info
    # aviso normal: uma vez por abertura, com "Agora não"
    assert at.avisar_celular(app, info) and not at.avisar_celular(app, info)
    dlg = app.page.dialogos[-1]
    a_vista = lambda d: [b.content for b in d.actions if b.visible]  # noqa: E731
    assert isinstance(dlg, ft.AlertDialog) and not dlg.modal and a_vista(dlg) == ["Agora não", "Baixar"]
    # obrigatória: aparece sempre e só tem o botão de baixar
    forcada = {**info, "celular_minima": "99.0.0"}
    assert at.avisar_celular(app, forcada) and at.avisar_celular(app, forcada)
    dlg = app.page.dialogos[-1]
    assert dlg.modal and a_vista(dlg) == ["Baixar"]
    # no app do computador nada disso liga
    app.celular = False
    assert not at.disponivel_celular(app)


def test_movimento_animacoes_leves(monkeypatch):
    """Animações: só logo depois de trocar de tela (ou quando pedidas), desligam nos Ajustes e chegam ao estado final
    numa atualização só."""
    import asyncio

    import flet as ft

    from aprova.ui import comp, movimento

    class Pagina:
        def __init__(self):
            self.tarefas, self.atualizados = [], []

        def run_task(self, f, *a):
            self.tarefas.append((f, a))

        def update(self, *ctrls):
            self.atualizados.append(ctrls)

    class AppFalso:
        celular = False

        def __init__(self, ligado=True):
            self.aj = {"animacoes": ligado}
            self.page = Pagina()

    app = AppFalso()
    texto = ft.Text("oi", expand=True)
    assert movimento.entrada(app, texto) is texto  # tela não acabou de abrir: nada muda
    movimento.abrir_janela(app)
    caixa = movimento.entrada(app, texto, ordem=2)
    assert isinstance(caixa, ft.Container) and caixa.opacity == 0 and caixa.expand is True and caixa.content is texto
    escondido = ft.Text("x", visible=False)
    assert movimento.entrada(app, escondido) is escondido  # embrulhar deixaria um vão na coluna
    # cascata: cada um um pouco mais lento (todos revelados juntos)
    a, b = movimento.cascata(app, [ft.Text("1"), ft.Text("2")])
    assert a.animate_opacity.duration < b.animate_opacity.duration
    # números contam a partir de zero; fora da janela já aparecem prontos
    n = movimento.numero(app, 184, None, size=30)
    assert n.value == "0" and n.size == 30
    movimento.fechar_janela(app)
    assert movimento.numero(app, 184, None).value == "184"
    assert movimento.numero(app, None, None).value == "—"
    # revelar: quem já está na tela vai para o estado final numa atualização só
    monkeypatch.setattr(movimento, "_montado", lambda c: True)
    asyncio.run(movimento._revelar(app))
    assert caixa.opacity == 1 and caixa.offset == ft.Offset(0, 0)
    assert len(app.page.atualizados) == 1 and caixa in app.page.atualizados[0]
    # Ajustes → Animações desligado: nem com "forçar"
    desligado = AppFalso(ligado=False)
    movimento.abrir_janela(desligado)
    assert movimento.entrada(desligado, texto, forcar=True) is texto
    assert movimento.confete(desligado, 800) is None
    # a barra continua funcionando fora de uma sessão do app (sem animação)
    assert isinstance(comp.barra(0.5, {"sup2": "#eee", "tinta": "#123"}), ft.Container)


def test_prova_atualiza_so_o_que_muda(tmp_path):
    """1.29: responder ou trocar de questão muda só as bolinhas do cartão-resposta que mudaram (não a prova inteira)."""
    t = _tela_prova(tmp_path, "estudo")
    t._painel_cartao()  # monta o cartão-resposta (guarda as bolinhas)
    itens, _ = t._grade
    assert len(itens) == 2 and t._restilizar_grade()[:-2] == []  # nada mudou: só a contagem
    t.respostas[1] = "B"
    t.reveladas.add(1)
    mudados = t._restilizar_grade()
    assert itens[0] in mudados and itens[1] not in mudados  # só a questão 1 (agora certa) muda de cor
    assert itens[0].bgcolor == t.c["ok"] and t._contagem_resp.value == "1 de 2 respondidas"
    t.idx = 1
    mudados = t._restilizar_grade()
    assert itens[0] in mudados and itens[1] in mudados  # o anel de "questão atual" passa da 1 para a 2


EDITAL_CEBRASPE = """CONHECIMENTOS BÁSICOS
LÍNGUA PORTUGUESA: 1 Compreensão e interpretação de textos de gêneros variados. 2 Domínio da ortografia oficial.
3 Domínio da estrutura morfossintática do período. 3.1 Emprego dos sinais de pontuação. 3.2 Concordância verbal e nominal.
3.3 Emprego do sinal indicativo de crase. NOÇÕES DE INFORMÁTICA: 1 Noções de sistema operacional (ambientes Linux e Windows).
2 Redes de computadores. LEGISLAÇÃO: 1 Lei nº 8.112/1990 e alterações. 2 Lei 14.133 de 2021 (licitações). 3 Lei nº 13.709/2018 (LGPD)."""


def test_edital_ler_o_texto_colado():
    """1.30: o conteúdo programático colado vira disciplinas e tópicos (Cebraspe, Vunesp, FGV)."""
    from aprova import edital

    ed = edital.ler_texto(EDITAL_CEBRASPE)
    assert [d["nome"] for d in ed] == ["Língua Portuguesa", "Noções de Informática", "Legislação"]
    port = ed[0]["topicos"]
    assert [t["texto"] for t in port][:2] == ["Compreensão e interpretação de textos de gêneros variados", "Domínio da ortografia oficial"]
    assert [(t["texto"], t["nivel"]) for t in port][-1] == ("Emprego do sinal indicativo de crase", 1)
    # números de lei não viram tópicos novos
    assert [t["texto"] for t in ed[2]["topicos"]] == ["Lei nº 8.112/1990 e alterações", "Lei 14.133 de 2021 (licitações)", "Lei nº 13.709/2018 (LGPD)"]
    assert edital.disciplina_do_app("Noções de Informática") == "Informática"
    vunesp = edital.ler_texto("Língua Portuguesa\nLeitura e interpretação de textos. Sinônimos e antônimos. Pontuação. Crase.\n\n"
                              "Matemática\nRazão e proporção. Porcentagem. Regra de três simples e composta.")
    assert [(d["nome"], len(d["topicos"])) for d in vunesp] == [("Língua Portuguesa", 4), ("Matemática", 3)]
    fgv = edital.ler_texto("Direito Constitucional: Princípios fundamentais; Direitos e garantias fundamentais; Organização do Estado.\n"
                           "Raciocínio Lógico: Estruturas lógicas; Diagramas lógicos; Probabilidade.")
    assert [d["nome"] for d in fgv] == ["Direito Constitucional", "Raciocínio Lógico"] and len(fgv[1]["topicos"]) == 3
    assert edital.ler_texto("") == [] and edital.nome_bonito("NOÇÕES DE TI") == "Noções de TI"
    assert sum(len(d["topicos"]) for d in edital.modelo_basico()) > 40


def test_edital_marcas_acerto_e_progresso(tmp_path):
    """1.30: a marca de questões vem sozinha do que a pessoa resolveu; colar de novo mantém as marcas."""
    from aprova import edital
    from aprova.db import Banco

    b = Banco(tmp_path / "e.db")
    p = b.criar_prova(titulo="P", origem_url="u1")
    b.salvar_questoes(p, [{"numero": i + 1, "enunciado": "Assinale o uso correto do acento indicativo de crase.", "disciplina": "Língua Portuguesa",
                           "alternativas": {"A": "a"}, "gabarito": "A"} for i in range(12)])
    t = b.iniciar_tentativa(p, "estudo")
    for n in range(1, 13):
        b.registrar_resposta(t, n, "Língua Portuguesa", "A" if n <= 9 else "B", n <= 9)
    ed = edital.novo("TRT", edital.ler_texto(EDITAL_CEBRASPE))
    v = edital.vincular(b, ed)
    crase = next(j for j, x in enumerate(ed["disciplinas"][0]["topicos"]) if "crase" in x["texto"])
    assert v["topicos"][(0, crase)]["total"] == 12 and v["topicos"][(0, crase)]["taxa"] == 0.75
    assert v["disciplinas"][0]["total"] == 12 and 1 not in v["disciplinas"]  # Informática: nada resolvido
    topico = ed["disciplinas"][0]["topicos"][crase]
    assert edital.marcado(topico, "questoes", v["topicos"][(0, crase)]) and edital.automatico(topico, v["topicos"][(0, crase)])
    antes = edital.progresso(ed, v)
    assert antes["feitas"] == 1 and antes["topicos"] == 11 and antes["completos"] == 0
    # a pessoa marca teoria e revisão da crase: tópico completo
    topico["teoria"] = topico["revisao"] = True
    assert edital.progresso(ed, v)["completos"] == 1 and edital.progresso(ed, v, so=0)["feitas"] == 3
    # desmarcar o automático vale (a pessoa manda)
    topico["questoes"] = False
    assert not edital.marcado(topico, "questoes", v["topicos"][(0, crase)])
    # colar de novo (com um tópico a mais) mantém as marcas dos tópicos que continuam iguais
    novo = edital.novo("TRT", edital.ler_texto(EDITAL_CEBRASPE + " ÉTICA: 1 Código de Ética."), ed)
    t2 = next(x for x in novo["disciplinas"][0]["topicos"] if "crase" in x["texto"])
    assert t2["teoria"] is True and t2["questoes"] is False and len(novo["disciplinas"]) == 4


def test_edital_na_tela(tmp_path):
    """1.30: Painel → Edital monta as disciplinas, e tocar numa marca muda só a linha, a disciplina e o topo."""
    from types import SimpleNamespace

    from aprova import config, edital
    from aprova.db import Banco
    from aprova.ui import tema
    from aprova.ui.edital import SecaoEdital, resumo

    atualizados = []
    app = SimpleNamespace(db=Banco(tmp_path / "t.db"), aj=config.AjustesMemoria(), c=tema.paleta("claro"), largo=True,
                          page=SimpleNamespace(update=lambda *cs: atualizados.append(cs), run_task=lambda *a: None), msg=lambda t: None)
    s = SecaoEdital(app, lambda: None)
    vazio = s.build()
    assert "Edital verticalizado" in str(vazio.content.controls[1].value) and resumo(app) is None
    app.aj.set("edital", edital.novo("TRT", edital.ler_texto(EDITAL_CEBRASPE)))
    s.vinculo = {"topicos": {}, "disciplinas": {}}
    s.build()
    assert s.abertas == {0, 1, 2} and len(s._linhas) == 11  # poucos tópicos: tudo aberto
    s._trocar(0, 0, "teoria")
    assert app.aj.get("edital")["disciplinas"][0]["topicos"][0]["teoria"] is True
    assert len(atualizados[-1]) == 3  # linha + cabeçalho da disciplina + topo
    assert resumo(app)["feitas"] == 1
    s._trocar(0, 0, "teoria")
    assert app.aj.get("edital")["disciplinas"][0]["topicos"][0]["teoria"] is False


def test_conquistas_destravam_itens(tmp_path):
    """1.31: as conquistas saem dos números do aparelho e destravam itens do personagem."""
    from aprova import config, conquistas
    from aprova.db import Banco

    b = Banco(tmp_path / "c.db")
    aj = config.AjustesMemoria()
    assert conquistas.feitas(b, aj) == set()
    assert conquistas.trancado("acessorio", "coroa", set()) is conquistas.POR_CHAVE["sequencia_30"]
    assert conquistas.trancado("acessorio", "bone", set()) is None  # item comum: sempre livre
    assert conquistas.trancado("acessorio", "coroa", set(), {"acessorio": "coroa"}) is None  # já usava: continua
    assert conquistas.novas(b, aj) == [] and aj.get("conquistas_vistas") == []  # primeira vez: nada a comemorar
    p = b.criar_prova(titulo="S", origem_url="u")
    b.salvar_questoes(p, [{"numero": i + 1, "enunciado": "x", "disciplina": "D", "alternativas": {"A": "a"}, "gabarito": "A"} for i in range(25)])
    t = b.iniciar_tentativa(p, "simulado")
    for n in range(1, 26):
        b.registrar_resposta(t, n, "D", "A" if n <= 24 else "B", n <= 24)
    b.finalizar_tentativa(t, 600, 24, 25)
    feitas = conquistas.feitas(b, aj)
    assert {"primeiro_simulado", "nota_alta"} <= feitas and "questoes_100" not in feitas
    assert ("acessorio", "capelo") in conquistas.destravados(b, aj)
    novas = conquistas.novas(b, aj)
    assert {c.chave for c in novas} == {"primeiro_simulado", "nota_alta"} and conquistas.novas(b, aj) == []
    aval = {a["conquista"].chave: a for a in conquistas.avaliar(b, aj)}
    assert aval["questoes_100"]["valor"] == 25 and not aval["questoes_100"]["feita"]
    # a maior sequência fica guardada
    aj.set("sequencia_max", 31)
    assert "sequencia_30" in conquistas.feitas(b, aj)


def test_cartao_da_semana(tmp_path):
    """1.31: o card da semana junta horas, questões, acerto e dias, e vira uma imagem."""
    from datetime import date, timedelta

    from PIL import Image

    from aprova import avatar, cartao
    from aprova.db import Banco

    b = Banco(tmp_path / "s.db")
    seg = date.today() - timedelta(days=date.today().weekday())
    b.somar_tempo(3600, dia=seg.isoformat())
    b.somar_tempo(1800, dia=(seg + timedelta(days=1)).isoformat())
    p = b.criar_prova(titulo="P", origem_url="u")
    b.salvar_questoes(p, [{"numero": i + 1, "enunciado": "x", "disciplina": "D", "alternativas": {"A": "a"}, "gabarito": "A"} for i in range(10)])
    t = b.iniciar_tentativa(p, "estudo")
    for n in range(1, 11):
        b.registrar_resposta(t, n, "D", "A" if n <= 8 else "B", n <= 8)
    d = cartao.dados_semana(b, nome="Ana", concurso="INSS")
    assert d["segundos"] == 5400 and d["questoes"] == 10 and d["taxa"] == 0.8 and d["dias_estudados"] >= 2
    assert d["dias"][0]["segundos"] == 3600 and d["inicio"] == seg
    assert "1h30" in cartao.legenda(d) and "80%" in cartao.legenda(d) and "aprova" in cartao.legenda(d)
    caminho = cartao.imagem_semana(d, avatar.sortear("ana"), tmp_path / "card.png")
    assert Image.open(caminho).size == (1080, 1350)
    cartao.imagem_semana(cartao.dados_semana(b, seg - timedelta(days=7)), None, tmp_path / "vazio.png")  # semana vazia, sem boneco


def test_discursiva_pedido_nota_e_banco(tmp_path):
    """1.31: contagem de linhas, pedido de correção para o chat, leitura da nota e guarda no banco."""
    from aprova import discursiva
    from aprova.db import Banco

    texto = "Primeira frase do texto. " * 12 + "\n\nSegundo parágrafo curto."
    n = discursiva.contar(texto)
    assert n["palavras"] == 51 and n["linhas"] == 5  # 300 caracteres = 4 linhas de 75 + 1 do segundo parágrafo
    pedido = discursiva.pedido_correcao("Tema X", texto, "questao", 20)
    assert "questão discursiva" in pedido and "20 linhas" in pedido and "Nota: X/10" in pedido and "Tema X" in pedido
    assert discursiva.extrair_nota("**Nota: 7,5/10** — bom texto") == 7.5
    assert discursiva.extrair_nota("Nota 8 / 10. Texto...") == 8.0
    assert discursiva.extrair_nota("NOTA FINAL: 6.0 de 10") == 6.0
    assert discursiva.extrair_nota("Atribuo nota 9 ao texto") == 9.0
    assert discursiva.extrair_nota("sem nenhuma avaliação numérica") is None
    assert discursiva.extrair_nota("Nota: 15/10") is None
    b = Banco(tmp_path / "d.db")
    i = b.salvar_discursiva("Tema", "dissertativa", texto, 600)
    b.salvar_discursiva("Tema 2", "dissertativa", texto + " mais", 900, i)  # mesma, atualizada
    assert len(b.discursivas()) == 1 and b.discursiva(i)["segundos"] == 900
    b.corrigir_discursiva(i, "Nota: 7/10", 7.0, "chat")
    assert b.discursiva(i)["nota"] == 7.0 and b.discursiva(i)["corrigida_em"]
    b.apagar_discursiva(i)
    assert b.discursivas() == []


def test_simulado_da_turma_cliente(tmp_path):
    """1.31: quem modera publica a prova (gabarito separado), o membro entrega e o servidor corrige."""
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, ranking

    srv = ServidorFalso().iniciar()
    try:
        dona = ranking.Ranking(config.Ajustes(tmp_path / "a.json"), {"url": srv.url, "chave": CHAVE})
        dona.criar_conta("dona@exemplo.com", "segredo1", "Dona")
        codigo = dona.criar_grupo("Turma")
        questoes = [{"numero": i + 1, "enunciado": f"Q{i + 1}", "alternativas": {"A": "a", "B": "b"}, "gabarito": "A" if i % 2 == 0 else "B", "disciplina": "D"} for i in range(4)]
        questoes.append({"numero": 5, "enunciado": "Sem gabarito", "alternativas": {"A": "a"}, "gabarito": ""})
        sid = dona.publicar_simulado(codigo, "Simulado da turma", questoes, duracao_min=30, prazo_dias=7)
        aluno = ranking.Ranking(config.Ajustes(tmp_path / "b.json"), {"url": srv.url, "chave": CHAVE})
        aluno.criar_conta("aluno@exemplo.com", "segredo1", "Aluno")
        assert aluno.simulados_turma(codigo) == []  # ainda não entrou no grupo
        aluno.entrar_grupo(codigo)
        sims = aluno.simulados_turma(codigo)
        assert len(sims) == 1 and sims[0]["total"] == 4 and sims[0]["meu"] is None and sims[0]["aberto"] and not sims[0]["sou_autor"]
        s = aluno.questoes_simulado(sid)
        assert len(s["questoes"]) == 4 and "gabarito" not in s["questoes"][0] and aluno.gabarito_simulado(sid) == {}  # gabarito escondido
        r = aluno.entregar_simulado(sid, {1: "A", 2: "A", 3: "A", 4: "b"}, 900)
        assert (r["acertos"], r["total"]) == (3, 4) and r["gabarito"] == {1: "A", 2: "B", 3: "A", 4: "B"}
        assert aluno.simulados_turma(codigo)[0]["meu"]["acertos"] == 3
        with pytest.raises(ranking.ErroRanking):
            aluno.entregar_simulado(sid, {1: "A"}, 10)  # só uma vez
        with pytest.raises(ranking.ErroRanking):
            aluno.publicar_simulado(codigo, "Não posso", questoes)  # só quem modera
        dona.entregar_simulado(sid, {1: "A", 2: "B", 3: "A", 4: "B"}, 500)
        rk_ = aluno.ranking_simulado(sid)
        assert [(l["apelido"], l["acertos"], l["posicao"], l["voce"]) for l in rk_] == [("Dona", 4, 1, False), ("Aluno", 3, 2, True)]
        dona.apagar_simulado(sid)
        assert aluno.simulados_turma(codigo) == []
    finally:
        srv.parar()


_SMOKE_TELAS = r'''
import asyncio, os, sys, json, traceback
sys.path.insert(0, sys.argv[1])
from aprova.ui.app import App
from aprova.ui import painel


class PaginaFalsa:
    def __init__(self, largura, altura):
        self.width, self.height, self.web = largura, altura, False
        self.overlay, self.controls, self.views = [], [], []
        self.navigation_bar = None

    def run_task(self, func, *a, **k):
        r = func(*a, **k)
        if asyncio.iscoroutine(r):
            r.close()

    def __getattr__(self, nome):
        if nome.startswith("__"):
            raise AttributeError(nome)
        return lambda *a, **k: None


from aprova.ui import destaque as dq

falhas, vistas = [], []
for largura in (1280, 400):
    app = App(PaginaFalsa(largura, 860))
    app.sessao.set("destaque", {"id": "teste", "titulo": "Tem vídeo novo!", "texto": "As novidades.", "itens": ["Edital", "Simulado da turma"],
                                "botao": "Assistir", "link": "https://natanaelsantz.github.io/aprova/#videos"})
    try:
        assert dq.cartao_inicio(app), "sem cartão"
        dq.mostrar(app, dq.atual(app))
        vistas.append(f"destaque@{largura}")
    except Exception as e:
        falhas.append(f"destaque ({largura}px): {type(e).__name__}: {e}")
    try:
        from types import SimpleNamespace
        from aprova.ui import pedido_personagem as pp
        pp.mostrar(app, pp.ler(pp.novo("")))
        assert pp.linha_admin(SimpleNamespace(app=app, pedido_personagem=pp.ler(pp.novo("x"))), 3) is not None
        pp.dialogo_admin(SimpleNamespace(app=app))
        vistas.append(f"pedido_personagem@{largura}")
    except Exception as e:
        falhas.append(f"pedido de personagem ({largura}px): {type(e).__name__}: {e}")
    try:
        from aprova.ui import recomendados as rec
        from aprova import instrutor
        from aprova.pci import Concurso
        x = Concurso(nome="TJSP - Tribunal", url="https://www.pciconcursos.com.br/noticias/tjsp", uf="SP", vagas="10 vagas", salario="até R$ 9", cargos="Escrevente", prazo_fim="2099-01-10")
        for k, v in (("ranking_refresh", "r"), ("ranking_usuario", "0" * 8 + "-0000-0000-0000-" + "0" * 12), ("ranking_instrutor", "Instrutora")):
            app.ranking.aj.set(k, v)
        ana = "1" * 8 + "-1111-1111-1111-" + "1" * 12
        app.aj.set("recomendacoes_vistas", [])
        app.ranking._instrutores = (9e12, {ana: {"titulo": "Instrutora", "area": "Português"}})
        def post(i, autor, meu, conc=x):
            return {"id": i, "codigo": "TURMA-1", "autor": autor, "apelido": "Ana", "avatar": None, "criado_em": f"2026-12-2{i}", "uteis": 2, "util_meu": False, "meu": meu,
                    "recomendacao": instrutor.ler_plano(instrutor.montar(conc, "Bora!", ["vagas"])["plano"])}
        app._recomendacoes = (9e12, [post(1, ana, False), post(2, app.ranking.usuario_id, True, Concurso(nome="Velho", url="https://www.pciconcursos.com.br/noticias/velho", prazo_fim="2020-01-01"))])
        assert rec.cartao_inicio(app) and rec.quem_recomendou(app) == "Ana"
        t = app._tela("concursos")
        t.aba = "recomendados"
        t.build()
        assert len(t.lista.controls) == 3, len(t.lista.controls)
        assert rec.selo_na_lista(app, x.url) is not None and rec.selo_na_lista(app, "https://outro") is None
        assert rec.novas(app) == [] and rec.cartao_inicio(app) == []  # viu na aba: sai do Início
        rec.corpo_do_post(app._tela("grupos"), post(3, ana, False))
        rec.dialogo(app)
        rec.dialogo(app, x)
        t.aba = "abertos"
        vistas.append(f"recomendados@{largura}")
    except Exception as e:
        falhas.append(f"recomendados ({largura}px): {type(e).__name__}: {e} {traceback.format_exc()[-400:]}")
    for k in ("ranking_refresh", "ranking_usuario", "ranking_instrutor"):
        app.ranking.aj.set(k, "")
    app._recomendacoes = (0.0, [])
    from aprova.ui.personagem import ABAS_CRIADOR, abrir_criador
    for aba_criador, _ in ABAS_CRIADOR:
        try:
            abrir_criador(app, aba=aba_criador)
        except Exception as e:
            falhas.append(f"criador/{aba_criador} ({largura}px): {type(e).__name__}: {e}")
    for chave, *_ in app.destinos():
        tela = app._tela(chave)
        abas = {"painel": [k for k, _ in painel.ABAS], "estudar": ["biblioteca", "revisao", "duvidas", "discursiva", "pdfs"]}.get(chave, [None])
        for aba in abas:
            if aba:
                tela.aba = aba
            try:
                tela.build()
                vistas.append(f"{chave}/{aba or '-'}@{largura}")
            except Exception as e:
                falhas.append(f"{chave}/{aba or '-'} ({largura}px): {type(e).__name__}: {e}")
print(json.dumps({"falhas": falhas, "vistas": vistas}))
'''


def test_todas_as_telas_montam(tmp_path):
    """Monta todas as telas (e as abas do Painel e do Estudar) no computador e no celular, com um app de verdade:
    pega erro que só aparece ao abrir a tela (ex.: um parâmetro que o Flet não aceita), que quebrava o app inteiro."""
    import json
    import os
    import subprocess

    script = tmp_path / "smoke.py"
    script.write_text(_SMOKE_TELAS, encoding="utf-8")
    env = {**os.environ, "APROVA_DATA": str(tmp_path / "dados"), "APROVA_TELA_INICIAL": "inicio"}
    saida = subprocess.run([sys.executable, str(script), str(Path(__file__).resolve().parent.parent)], capture_output=True, text=True,
                           env=env, timeout=240)
    assert saida.returncode == 0, saida.stderr[-3000:]
    resultado = json.loads(saida.stdout.strip().splitlines()[-1])
    assert resultado["falhas"] == [], resultado["falhas"]
    assert len(resultado["vistas"]) >= 2 * 15


def test_instrutor_recomenda_concurso(tmp_path):
    """1.36: o admin libera o instrutor, ele recomenda um concurso para as turmas dele e só os membros veem."""
    import sys
    from datetime import date

    sys.path.insert(0, str(Path(__file__).parent))
    from servidor_falso import CHAVE, ServidorFalso

    from aprova import config, falas, instrutor, ranking
    from aprova.pci import Concurso

    uid = "0a1b2c3d-4e5f-6789-abcd-ef0123456789"
    assert instrutor.uid_de(instrutor.chave_de(uid)) == uid and instrutor.uid_de("inst_abc") is None and instrutor.uid_de("giphy") is None
    c = Concurso(nome="TJSP - Tribunal de Justiça", url="https://www.pciconcursos.com.br/noticias/tjsp-abre", uf="SP", vagas="132 vagas", salario="até R$ 9.856,95", prazo_fim="2099-12-10")
    # o que vem de outra pessoa passa por conferência: endereço de fora, nome vazio e datas estranhas ficam de fora
    assert instrutor.limpar_concurso({"nome": "x", "url": "https://golpe.com/pciconcursos.com.br/"}) is None
    assert instrutor.limpar_concurso({"nome": "x", "url": "javascript:alert(1)"}) is None and instrutor.limpar_concurso({"url": c.url}) is None
    assert instrutor.limpar_concurso({"nome": "x", "url": c.url, "prazo_fim": "ontem", "cargos": "y" * 999}).cargos == "y" * 240
    assert instrutor.ler_plano({"meta_horas": 10}) is None and instrutor.ler_plano("{lixo") is None
    m = instrutor.montar(c, "  Vale   a pena ", ["vagas", "inventado", "vagas"])
    assert m["plano"]["nota"] == "Vale a pena" and m["plano"]["motivos"] == ["vagas"] and c.url in m["texto"]
    assert instrutor.encerrado(Concurso(nome="a", url=c.url, prazo_fim="2026-01-01"), date(2026, 1, 2)) and not instrutor.encerrado(Concurso(nome="a", url=c.url))

    srv = ServidorFalso().iniciar()
    try:
        def conta(nome):
            r = ranking.Ranking(config.Ajustes(tmp_path / f"{nome}.json"), {"url": srv.url, "chave": CHAVE})
            r.criar_conta(f"{nome}@exemplo.com", "segredo1", nome)
            return r

        chefe, ana, beto, fora = conta("Chefe"), conta("AnaP"), conta("Beto"), conta("Fora")
        assert chefe.eh_admin
        t1, t2 = ana.criar_grupo("Turma Um"), ana.criar_grupo("Turma Dois")
        beto.entrar_grupo(t1)
        with pytest.raises(ranking.ErroRanking, match="instrutores"):
            ana.recomendar([t1], c)
        with pytest.raises(ranking.ErroRanking):
            ana.definir_instrutor(ana.usuario_id, "Português")  # ninguém se libera sozinho
        chefe.definir_instrutor(ana.usuario_id, "Português", "Instrutora")
        assert next(u for u in chefe.usuarios() if u["apelido"] == "AnaP")["instrutor"] == {"titulo": "Instrutora", "area": "Português"}
        assert not ana.eh_instrutor and ana.instrutores(forcar=True) and ana.eh_instrutor and ana.nome_do_papel == "Instrutora"
        assert instrutor.titulo_do(ana.instrutor_de(ana.usuario_id)) == "Instrutora · Português"
        assert ana.recomendar([t1, t2], c, "Mesma banca do simulado", ["banca"]) == 2
        with pytest.raises(ranking.ErroRanking, match="já recomendou"):
            ana.recomendar([t1], c)
        with pytest.raises(ranking.ErroRanking):
            ana.recomendar([], c)
        with pytest.raises(ranking.ErroRanking):
            ana.recomendar([t1], Concurso(nome="Outro", url="https://exemplo.com/x"))
        # o aluno vê uma vez, com o recado; quem não é da turma não vê
        recs = beto.recomendacoes()
        assert [r["recomendacao"]["nota"] for r in recs] == ["Mesma banca do simulado"] and not recs[0]["meu"] and fora.recomendacoes() == []
        item = instrutor.agrupar(ana.recomendacoes())[0]  # as duas turmas viram um item só para quem recomendou
        assert sorted(item["codigos"]) == sorted([t1, t2]) and item["minha"] and len(item["autores"]) == 1 and not item["encerrado"]
        # na conversa do grupo a mensagem vem com a recomendação (e sem virar plano de estudo)
        post = next(p for p in beto.forum(t1) if p["tipo"] == "material")
        assert post["recomendacao"]["concurso"].nome == c.nome and post["plano"] is None and beto.forum(t1, "plano") == []
        # tenho interesse
        beto.forum_util(recs[0]["id"], True)
        assert beto.recomendacoes()[0]["util_meu"] and ana.interessados([p["id"] for p in item["posts"]]) == ["Beto"]
        # quem não é instrutor não consegue forjar: a mensagem fica, mas não vira recomendação para ninguém
        beto._pedir("POST", "/rest/v1/forum_posts", json={"codigo": t1, "autor": beto.usuario_id, "tipo": "material", **instrutor.montar(Concurso(nome="Falso", url=c.url + "-falso"))},
                    cabecalhos={"Prefer": "return=minimal"})
        assert len(ana.recomendacoes([t1])) == 1
        assert [p["recomendacao"] for p in ana.forum(t1) if p["titulo"].endswith("Falso")] == [None]
        # o admin tira: as recomendações deixam de valer
        chefe.definir_instrutor(ana.usuario_id, None)
        beto._instrutores = (0.0, {})
        assert beto.recomendacoes() == [] and ana.instrutores(forcar=True) == {} and not ana.eh_instrutor
        ana.sair()
        assert ana.nome_do_papel == "Aluno"
    finally:
        srv.parar()
    assert any("AnaP recomendou" in f for f, _ in falas.do_dia({"recomendado": "AnaP"}))
    assert instrutor.nomes([{"apelido": "Ana"}, {"apelido": "Beto"}]) == "Ana e Beto" and instrutor.nomes([{"apelido": x} for x in "abcd"]) == "a, b e mais 2"


def test_destaque_do_site(monkeypatch):
    """1.33: a novidade do site (ex.: vídeo novo) vem conferida: só link do site, some quando vence, nada fora do formato."""
    import json
    from datetime import date

    from aprova import atualizar
    from aprova import destaque as dq

    base = {"id": "video-novidades-1-33", "titulo": "  Tem vídeo   novo!  ", "texto": "x" * 500, "itens": ["Edital", "", 7, "Simulado"] + ["a"] * 9,
            "botao": "Assistir", "link": "https://natanaelsantz.github.io/aprova/?video=novidades#videos", "ate": "2026-12-31"}
    d = dq.ler(base, hoje=date(2026, 11, 16))
    assert d["titulo"] == "Tem vídeo novo!" and len(d["texto"]) == 240 and d["itens"][:3] == ["Edital", "7", "Simulado"] and len(d["itens"]) == 6
    assert dq.ler(base, hoje=date(2027, 1, 1)) is None  # venceu
    assert dq.ler({**base, "link": "https://exemplo.com/aprova"}) is None  # só o site do Aprova
    assert dq.ler({**base, "link": "https://natanaelsantz.github.io/aprova/\"><script>"}) is None
    assert dq.ler({**base, "id": "Com Espaço"}) is None and dq.ler({**base, "titulo": " "}) is None and dq.ler({**base, "ate": "logo"}) is None
    assert dq.ler(None) is None and dq.ler([]) is None
    assert dq.ler({**base, "botao": "", "ate": ""}, hoje=date(2030, 1, 1))["botao"] == "Ver agora"

    monkeypatch.setattr(atualizar, "_baixar", lambda url, timeout, progresso=None, limite=0: json.dumps({"versao": "9.9", "destaque": base}).encode())
    assert dq.buscar("https://x/versao.json")["id"] == "video-novidades-1-33" or date.today() > date(2026, 12, 31)
    monkeypatch.setattr(atualizar, "_baixar", lambda url, timeout, progresso=None, limite=0: b'{"versao": "9.9"}')
    assert dq.buscar("https://x/versao.json") is None

    # o destaque publicado no site precisa passar na conferência do app (senão ninguém vê)
    site = json.loads((Path(__file__).resolve().parent.parent / "docs" / "versao.json").read_text(encoding="utf-8"))
    if "destaque" in site:
        assert dq.ler(site["destaque"], hoje=date(2000, 1, 1)), site["destaque"]


def test_pedido_de_personagem(monkeypatch):
    """1.34: o admin pede para quem está sem personagem criar o seu; a janela aparece uma vez por pedido, só para quem precisa."""
    import asyncio
    import json
    from types import SimpleNamespace

    from aprova import config
    from aprova.ui import pedido_personagem as pp

    p = pp.ler(pp.novo("  Bora,   turma!  "))
    assert p["texto"] == "Bora, turma!" and p["id"].startswith("p") and len(p["quando"]) == 10
    assert pp.ler(pp.novo(""))["texto"] == pp.TEXTO_PADRAO
    assert pp.ler("") is None and pp.ler("não é json") is None and pp.ler(json.dumps({"id": "Com Espaço", "texto": "x"})) is None
    assert pp.ler(json.dumps({"id": "p1", "texto": "x" * 500}))["texto"] == "x" * 200

    mostradas = []

    def mostrar(app, pedido):  # o de verdade abre a janela e anota que viu
        mostradas.append(pedido["id"])
        app.aj.set("pedidos_personagem_vistos", [pedido["id"]])

    monkeypatch.setattr(pp, "mostrar", mostrar)

    async def sem_espera(*a, **k):
        return None

    monkeypatch.setattr(pp.asyncio, "sleep", sem_espera)

    async def em_segundo_plano(f, *a):
        return f(*a)

    def app_com(valor, logado=True, avatar=None):
        aj = config.AjustesMemoria()
        if avatar:
            aj.set("avatar", avatar)
        return SimpleNamespace(aj=aj, foco=None, em_login=False, page=SimpleNamespace(), em_segundo_plano=em_segundo_plano,
                               ranking=SimpleNamespace(logado=logado, config_valor=lambda chave: valor if chave == pp.CHAVE else ""))

    valor = pp.novo("Cria o seu!")
    app = app_com(valor)
    asyncio.run(pp.vigiar(app))
    asyncio.run(pp.vigiar(app))  # o mesmo pedido não aparece de novo
    assert mostradas == [json.loads(valor)["id"]]
    asyncio.run(pp.vigiar(app_com(valor, avatar={"v": 1, "corpo": "medio", "t": 1})))  # já tem personagem
    asyncio.run(pp.vigiar(app_com(valor, logado=False)))  # sem conta: o pedido é para quem está nos grupos
    asyncio.run(pp.vigiar(app_com("")))  # sem pedido
    assert len(mostradas) == 1


def test_vozes_escolha_e_comandos(monkeypatch):
    """1.32: dá para escolher a voz; no Windows entram as vozes novas (que o System.Speech não vê), sem repetir a mesma voz."""
    import subprocess as sp

    from aprova import voz as vz

    saida = "\n".join([
        "sapi|Microsoft Maria Desktop|pt-BR|Female",
        "sapi|Microsoft Zira Desktop|en-US|Female",
        "winrt|Microsoft Maria|pt-BR|Female",  # a mesma Maria: não repete
        "winrt|Microsoft Daniel|pt-BR|Male",
        "winrt|Microsoft Helia|pt-PT|Female",
        "linha sem formato",
    ]).encode("utf-8")
    monkeypatch.setattr(vz.subprocess, "run", lambda *a, **k: sp.CompletedProcess(a, 0, stdout=saida, stderr=b""))
    lista = vz._vozes_windows()
    assert [v["id"] for v in lista] == ["sapi|Microsoft Maria Desktop", "sapi|Microsoft Zira Desktop", "winrt|Microsoft Daniel", "winrt|Microsoft Helia"]
    monkeypatch.setattr(vz, "SISTEMA", "Windows")
    vz._cache_vozes.clear()
    ordenadas = vz.vozes(recarregar=True)
    assert [v["nome"] for v in ordenadas] == ["Daniel", "Maria Desktop", "Helia", "Zira Desktop"]  # pt-BR, pt-PT, outros
    assert vz.rotulo(ordenadas[0]) == "Daniel · Português (Brasil) · masculina"
    assert [vz.em_portugues(v) for v in ordenadas] == [True, True, True, False]
    vz._cache_vozes.clear()

    leitor = vz.Leitor()
    cmd = leitor.comando("C:/t/a.txt", 2, "winrt|Microsoft Daniel")
    assert cmd[0] == "powershell" and "Microsoft Daniel" in cmd[-1] and "SoundPlayer" in cmd[-1] and "SpeakingRate = 1.24" in cmd[-1]
    cmd = leitor.comando("C:/t/a.txt", -5, "sapi|Microsoft Maria Desktop")
    assert "SelectVoice('Microsoft Maria Desktop')" in cmd[-1] and "$s.Rate = -10" in cmd[-1]
    assert "Culture.Name -like 'pt*'" in leitor.comando("C:/t/a.txt", 0, "")[-1]  # automática
    assert "O''Brien" in leitor.comando("C:/t/a.txt", 0, "sapi|O'Brien")[-1]  # aspas não quebram o comando
    monkeypatch.setattr(vz, "SISTEMA", "Darwin")
    assert vz.Leitor().comando("/t/a.txt", 0, "say|Luciana")[:3] == ["say", "-v", "Luciana"]
    monkeypatch.setattr(vz, "SISTEMA", "Linux")
    assert "pt-br+f3" in vz.Leitor().comando("/t/a.txt", 0, "espeak|pt-br+f3")


@pytest.mark.skipif(__import__("platform").system() != "Windows", reason="só no Windows")
def test_vozes_de_verdade_no_windows(tmp_path):
    """No Windows de verdade (CI): lista as vozes e grava um WAV com uma voz clássica e com uma nova, se houver."""
    from aprova import voz as vz

    import warnings

    lista = vz.vozes(recarregar=True)
    assert lista, "o Windows deveria ter pelo menos uma voz"
    leitor = vz.Leitor()
    gravadas = []
    for motor in ("sapi", "winrt"):
        v = next((x for x in lista if x["id"].startswith(motor + "|")), None)
        if v:
            assert leitor.gravar("Questão um. Alternativa A.", str(tmp_path / f"{motor}.wav"), voz=v["id"]), v
            gravadas.append(f"{v['id']} ({(tmp_path / f'{motor}.wav').stat().st_size} bytes)")
    warnings.warn(f"vozes no Windows: {[v['id'] for v in lista]}; gravadas: {gravadas}")  # aparece no resumo do CI


# ---------------------------------------------------------------- atualização do celular (Android)


def _zip_celular(versao: str, base: int = 1, main: str = "") -> bytes:
    import json

    return _zip_do_aprova(versao, {
        "main.py": main or "from aprova import __version__\n\n\ndef run():\n    print('abriu', __version__)\n",
        "aprova/base_celular.json": json.dumps({"base": base}),
        "assets/figurinhas/nova.png": f"figurinha da {versao}",
        "ferramentas/x.py": "nao vai para o celular",
    })


def _apk_de_mentira(raiz: Path, versao: str, base: int = 1) -> Path:
    """A pasta em que o Flet abre o app no Android, com o celular.py e o atualizar.py de verdade."""
    import json
    import shutil

    (raiz / "aprova").mkdir(parents=True)
    (raiz / "assets").mkdir()
    shutil.copy(RAIZ / "celular.py", raiz / "celular.py")
    shutil.copy(RAIZ / "aprova" / "atualizar.py", raiz / "aprova" / "atualizar.py")
    (raiz / "main.py").write_text("from aprova import __version__\n\n\ndef run():\n    print('abriu', __version__)\n")
    (raiz / "aprova" / "__init__.py").write_text(f'__version__ = "{versao}"\n')
    (raiz / "aprova" / "base_celular.json").write_text(json.dumps({"base": base}))
    return raiz


def test_atualizacao_leve_escolhe_a_versao(tmp_path):
    """Android: o app baixa só a parte dele, abre a versão nova ao reabrir e volta para a anterior se ela não abrir."""
    from aprova import atualizar as at

    apk, dados = _apk_de_mentira(tmp_path / "apk", "1.37.0"), tmp_path / "dados"
    leve = dados / "atualizacao" / "leve"
    info = {"versao": "1.37.1", "zip": "https://github.com/NatanaelSantz/aprova/archive/refs/tags/v1.37.1.zip", "base_celular": 1}
    assert at.leve_serve(info, 1) and not at.leve_serve(info, 2) and not at.leve_serve(info, 0) and not at.leve_serve({"versao": "2", "zip": "x"}, 1)
    assert at.escolher_leve(apk, dados, "1.37.0") == apk  # nada baixado: o do APK

    assert at.preparar_leve(info, dados, "1.37.0", conteudo=_zip_celular("1.37.1")) == "1.37.1"
    nova = leve / "1.37.1"
    assert (nova / "main.py").exists() and not (nova / "ferramentas").exists() and not (nova / "ranking.json").exists()
    assert list((nova / "aprova" / "__pycache__").glob("novo.*.pyc")), "tem que chegar compilado"
    assert not (leve / ".novo").exists() and not (apk / "assets" / "figurinhas").exists()
    assert at.reabrir_para_entrar(dados) and not at.reabrir_para_entrar(dados)  # reabre sozinho uma vez só

    assert at.escolher_leve(apk, dados, "1.37.0") == nova and at.em_teste(dados) and at.pendente(dados) is None
    assert (apk / "assets" / "figurinhas" / "nova.png").read_text() == "figurinha da 1.37.1"  # a janela lê os assets daqui
    at.confirmar(dados)
    for _ in range(6):  # confirmada: abre quantas vezes for
        assert at.escolher_leve(apk, dados, "1.37.0") == nova

    # uma versão que nunca abre: três chances e volta para a 1.37.1, sem insistir nela
    at.preparar_leve({**info, "versao": "1.37.2"}, dados, "1.37.1", conteudo=_zip_celular("1.37.2"))
    for _ in range(at.TENTATIVAS_LEVE):
        assert at.escolher_leve(apk, dados, "1.37.0") == leve / "1.37.2"
    assert at.escolher_leve(apk, dados, "1.37.0") == nova
    assert at.versao_pulada(dados) == "1.37.2" and at.ultima(dados)["voltou"] and not (leve / "1.37.2").exists()
    assert at.escolher_leve(apk, dados, "1.37.0") == nova

    # pasta pela metade (o celular desligou no meio): não abre
    (nova / at.COMPLETA).unlink()
    assert at.escolher_leve(apk, dados, "1.37.0") == apk and not nova.exists()

    # um APK mais novo, ou de outra base, manda na versão baixada
    at.preparar_leve({**info, "versao": "1.37.3"}, dados, "1.37.0", conteudo=_zip_celular("1.37.3"))
    assert at.escolher_leve(apk, dados, "1.37.0") == leve / "1.37.3"
    assert at.escolher_leve(apk, dados, "1.38.0") == apk and not (leve / "1.37.3").exists()
    at.preparar_leve({**info, "versao": "1.39.0"}, dados, "1.38.0", conteudo=_zip_celular("1.39.0"))
    (apk / "aprova" / "base_celular.json").write_text('{"base": 2}')
    assert at.escolher_leve(apk, dados, "1.38.0") == apk and at.pendente(dados) is None

    # código que o Python do APK não entende: precisa do APK inteiro, e nada fica pela metade
    with pytest.raises(at.NaoServeNesteCelular):
        at.preparar_leve({**info, "versao": "1.40.0"}, dados, "1.38.0", conteudo=_zip_celular("1.40.0", main="def run(:\n"))
    assert at.pendente(dados) is None and not (leve / "1.40.0").exists()


def test_celular_abre_a_versao_certa(tmp_path):
    """O celular.py (o que o APK abre) de verdade: versão do APK, versão leve, e a que quebra ao abrir."""
    import os
    import subprocess
    import sys

    from aprova import atualizar as at

    apk, armazem = _apk_de_mentira(tmp_path / "apk", "1.37.0"), tmp_path / "armazem"
    dados = armazem / "aprova"

    def abrir(sistema="android"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("APROVA_")}
        env.update(FLET_PLATFORM=sistema, FLET_APP_STORAGE_DATA=str(armazem), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, str(apk / "celular.py")], env=env, capture_output=True, text=True, cwd=str(tmp_path), timeout=60)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    info = {"zip": "https://github.com/NatanaelSantz/aprova/x.zip", "base_celular": 1}
    assert abrir() == "abriu 1.37.0"
    at.preparar_leve({**info, "versao": "1.37.1"}, dados, "1.37.0", conteudo=_zip_celular("1.37.1"))
    assert abrir("ios") == "abriu 1.37.0"  # no iPhone, nada de versão baixada
    assert abrir() == "abriu 1.37.1"
    at.confirmar(dados)
    quebra = "import aprova.novo\nprint('comecou')\nraise RuntimeError('nao abre')\n"
    at.preparar_leve({**info, "versao": "1.37.2"}, dados, "1.37.1", conteudo=_zip_celular("1.37.2", main=quebra))
    assert abrir() == "comecou\nabriu 1.37.1"  # voltou na mesma abertura, sem tela de erro
    assert "1.37.2 não abriu" in (dados / "aprova.log").read_text(encoding="utf-8")
    assert abrir() == "abriu 1.37.1"
    # sem o atualizar.py (APK estragado), ainda abre o que veio nele
    (apk / "aprova" / "atualizar.py").unlink()
    assert abrir() == "abriu 1.37.0"


def test_baixar_apk_continua_de_onde_parou(tmp_path):
    """O download do APK aguenta a internet cair, o Parar e o app fechado no meio, sem baixar tudo de novo."""
    import http.server
    import io
    import os
    import threading
    import zipfile

    from aprova import atualizar as at

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("classes.dex", os.urandom(3_000_000))
    apk = buf.getvalue()
    pedidos = []

    class Site(http.server.BaseHTTPRequestHandler):
        cortar = 2  # as primeiras respostas param no meio
        continua = True

        def do_GET(self):
            faixa = self.headers.get("Range")
            pedidos.append(faixa)
            ini = int(faixa[6:-1]) if faixa and Site.continua else 0
            corpo = apk[ini:]
            self.send_response(206 if ini else 200)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            if Site.cortar:
                Site.cortar -= 1
                corpo = corpo[:900_000]
            self.wfile.write(corpo)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/Aprova-android.apk"
    try:
        pasta, andou = tmp_path / "apk", []
        (pasta).mkdir()
        (pasta / "Aprova-1.0.0.apk.parte").write_bytes(b"sobra")
        arq = at.baixar_apk(url, pasta, "1.38.0", lambda f, t: andou.append((f, t)), esperas=(0, 0, 0))
        assert arq.read_bytes() == apk and arq.name == "Aprova-1.38.0.apk"
        assert pedidos[0] is None and all(p and p.startswith("bytes=") for p in pedidos[1:]) and len(pedidos) == 3
        assert andou[-1] == (len(apk), len(apk)) and all(t == len(apk) for _, t in andou)
        assert [p.name for p in pasta.iterdir()] == ["Aprova-1.38.0.apk"]
        assert at.baixar_apk(url, pasta, "1.38.0") == arq and len(pedidos) == 3  # já baixado: não baixa de novo
        at.limpar_apks(pasta, "1.37.9")
        assert arq.exists()
        at.limpar_apks(pasta, "1.38.0")
        assert not arq.exists()

        # Parar no meio e continuar depois; site que não sabe continuar começa do zero
        parou = []
        with pytest.raises(at.Cancelado):
            at.baixar_apk(url, pasta, "1.38.0", lambda f, t: parou.append(f), lambda: len(parou) > 3)
        assert 0 < (pasta / "Aprova-1.38.0.apk.parte").stat().st_size < len(apk)
        Site.continua = False
        assert at.baixar_apk(url, pasta, "1.38.0").read_bytes() == apk
    finally:
        srv.shutdown()
        srv.server_close()
    at.limpar_apks(pasta, "9.0.0")
    with pytest.raises(at.ErroAtualizacao, match="internet caiu"):
        at.baixar_apk(url, pasta, "1.38.0", esperas=(0, 0))


def test_base_do_celular_acompanha_o_projeto():
    """Mudou biblioteca, permissão ou Flet? O número da base tem que subir (nova_versao.py), senão o celular
    receberia pela atualização leve um app que não roda no APK que ele tem."""
    import importlib.util
    import json

    spec = importlib.util.spec_from_file_location("nova_versao", RAIZ / "ferramentas" / "nova_versao.py")
    nova = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nova)
    base = json.loads((RAIZ / "aprova" / "base_celular.json").read_text(encoding="utf-8"))
    assert base["impressao"] == nova.impressao_da_base(), "rode: python ferramentas/nova_versao.py (a base do APK mudou)"
    site = json.loads((RAIZ / "docs" / "versao.json").read_text(encoding="utf-8"))
    assert site.get("base_celular") in (None, base["base"])


def test_nova_versao_percebe_quando_a_base_muda(tmp_path):
    import importlib.util
    import json
    import shutil

    for rel in ("ferramentas/nova_versao.py", "pyproject.toml", ".github/workflows/celular.yml", "aprova/base_celular.json"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RAIZ / rel, tmp_path / rel)
    (tmp_path / "docs").mkdir()
    (tmp_path / "aprova" / "__init__.py").write_text('__version__ = "1.37.0"\n')
    spec = importlib.util.spec_from_file_location("nova_versao", tmp_path / "ferramentas" / "nova_versao.py")
    nv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nv)
    base = json.loads((RAIZ / "aprova" / "base_celular.json").read_text())["base"]

    def lancar(versao):
        assert nv.main(["x", versao, "Novidade"]) == 0
        return json.loads((tmp_path / "docs" / "versao.json").read_text(encoding="utf-8"))["base_celular"]

    assert lancar("1.37.1") == base  # só código: atualização leve (o número da versão no pyproject não conta)
    projeto = tmp_path / "pyproject.toml"
    projeto.write_text(projeto.read_text(encoding="utf-8").replace('"pillow>=10.0",', '"pillow>=10.0",\n    "biblioteca-nova",'), encoding="utf-8")
    assert lancar("1.38.0") == base + 1 and lancar("1.38.1") == base + 1  # biblioteca nova: APK inteiro uma vez


def test_endereco_do_apk_para_o_instalador(tmp_path):
    from aprova import android, plataforma

    cache = tmp_path / "cache"
    arq = cache / "atualizacao" / "Aprova-1.38.0.apk"
    arq.parent.mkdir(parents=True)
    arq.write_bytes(b"x")
    pastas = {"cache": str(cache), "files": str(tmp_path / "files")}
    assert android.endereco_do_arquivo(arq, pastas, "io.github.x") == "content://io.github.x.provider/cache/atualizacao/Aprova-1.38.0.apk"
    with pytest.raises(ValueError):
        android.endereco_do_arquivo(tmp_path / "fora.apk", pastas, "io.github.x")
    assert not plataforma.ANDROID and not android.disponivel() and not android.reiniciar() and not android.instalar(arq)


def test_celular_baixa_a_leve_sozinho_e_so_pede_o_apk_quando_precisa(tmp_path, monkeypatch):
    import asyncio

    from aprova import atualizar, config
    from aprova.ui import atualizacao as at

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("APROVA_BASE_CELULAR", "3")
    baixadas = []
    monkeypatch.setattr(atualizar, "preparar_leve", lambda info, dados, atual, progresso=None: baixadas.append(info["versao"]) or info["versao"])
    monkeypatch.setattr(atualizar, "preparar", lambda *a, **k: pytest.fail("no celular a troca é outra"))
    monkeypatch.setattr(at, "apk_publicado", lambda url, timeout=10: True)
    resposta = {}

    class App:
        celular, modo_web, atualizacao, atualizacao_pronta = True, False, None, None

        async def em_segundo_plano(self, f, *a):
            return f(*a)

    async def verificar(app, forcar=False):
        app.atualizacao = dict(resposta)
        return app.atualizacao

    monkeypatch.setattr(at, "verificar", verificar)
    app = App()
    resposta.update(versao="99.0.0", zip="https://github.com/NatanaelSantz/aprova/x.zip", base_celular=3)
    info = asyncio.run(at.verificar_celular(app))
    assert at.leve(app, info) and "apk" not in info
    assert asyncio.run(at.baixar_sozinho(app, info)) and app.atualizacao_pronta == "99.0.0" and baixadas == ["99.0.0"]

    resposta.update(base_celular=4)  # a base mudou: APK inteiro, e nada baixa sozinho
    info = asyncio.run(at.verificar_celular(app))
    assert not at.leve(app, info) and info["apk"].endswith(".apk")

    # a base é a mesma, mas o código não roda neste APK: passa para o APK inteiro
    resposta.update(base_celular=3)

    def nao_serve(*a, **k):
        raise atualizar.NaoServeNesteCelular("x")

    monkeypatch.setattr(atualizar, "preparar_leve", nao_serve)
    info = asyncio.run(at.verificar_celular(app))
    assert at.leve(app, info) and not asyncio.run(at.baixar_sozinho(app, info)) and not at.leve(app, info)
    assert asyncio.run(at.verificar_celular(app))["apk"]
