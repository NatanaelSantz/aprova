"""Instrutor: a pessoa que recomenda concursos para as turmas.

Quem é instrutor: o administrador libera em Admin → Usuários. Isso fica na tabela config do servidor (só o admin
escreve lá; todo mundo logado lê), uma linha por instrutor: chave "inst_" + o id da pessoa só com letras, valor
{"titulo": "Instrutora", "area": "Português"}.

A recomendação é uma mensagem do grupo (tipo "material") com os dados do concurso junto, no campo "plano" da mensagem.
Quem está numa versão antiga do app vê o texto e o link; da 1.36 em diante, aparece como um cartão do concurso no
Início, em Concursos → Recomendados e no grupo. O cartão só vale se o autor for mesmo instrutor (ou administrador): o
servidor garante quem é o autor da mensagem, e a lista de instrutores vem da config. Nada disso precisa de SQL novo.
"""

from __future__ import annotations

import json
import re
from datetime import date

from .pci import Concurso

PREFIXO = "inst_"
_PARA_LETRAS = str.maketrans("0123456789", "ghijklmnop")
_DE_LETRAS = str.maketrans("ghijklmnop", "0123456789")
URL_CONCURSO = re.compile(r"https://(?:www\.)?pciconcursos\.com\.br/[A-Za-z0-9/_.~%+-]{1,240}")
MAX_NOTA = 280
MAX_AREA = 40
TITULOS = ("Instrutor", "Instrutora", "Professor", "Professora")  # como aparece do lado do nome (o admin escolhe)

# por que vale a pena (a pessoa toca nos que servem)
MOTIVOS = [("vagas", "Muitas vagas"), ("salario", "Salário bom"), ("materia", "Matéria que já vimos"), ("banca", "Banca conhecida"),
           ("primeiro", "Bom para começar"), ("prazo", "Prazo curto, corra")]
_MOTIVOS = dict(MOTIVOS)


# ---------------------------------------------------------------- quem é instrutor


def chave_de(usuario_id: str) -> str:
    """A chave na config (só aceita letras minúsculas e "_"): os números do id viram letras."""
    limpo = usuario_id.replace("-", "").lower()
    if not re.fullmatch(r"[0-9a-f]{32}", limpo):
        raise ValueError("id de usuário inválido")
    return PREFIXO + limpo.translate(_PARA_LETRAS)


def uid_de(chave: str) -> str | None:
    if not re.fullmatch(PREFIXO + r"[a-p]{32}", chave or ""):
        return None
    h = chave[len(PREFIXO):].translate(_DE_LETRAS)
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


def ler_lista(linhas: list[dict]) -> dict[str, dict]:
    """As linhas da config → {id da pessoa: {"titulo": "Instrutora", "area": "Português"}}."""
    saida = {}
    for l in linhas or []:
        uid = uid_de(str(l.get("chave") or ""))
        if not uid:
            continue
        try:
            d = json.loads(l.get("valor") or "{}")
        except ValueError:
            d = {}
        d = d if isinstance(d, dict) else {}
        saida[uid] = {"titulo": d.get("titulo") if d.get("titulo") in TITULOS else TITULOS[0], "area": _curto(d.get("area"), MAX_AREA)}
    return saida


def valor_de(area: str, titulo: str = TITULOS[0]) -> str:
    return json.dumps({"titulo": titulo if titulo in TITULOS else TITULOS[0], "area": _curto(area, MAX_AREA)}, ensure_ascii=False)


def titulo_do(info: dict | None) -> str:
    """"Instrutora · Português" (ou só "Instrutora")."""
    info = info or {}
    titulo, area = info.get("titulo") or TITULOS[0], info.get("area") or ""
    return f"{titulo} · {area}" if area else titulo


# ---------------------------------------------------------------- a recomendação


def _curto(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def _data(v) -> str | None:
    try:
        return date.fromisoformat(str(v)).isoformat() if v else None
    except ValueError:
        return None


def limpar_concurso(d) -> Concurso | None:
    """Confere os dados do concurso (vieram de outra pessoa): só campos conhecidos, curtos, e endereço do PCI."""
    if not isinstance(d, dict):
        return None
    url, nome = str(d.get("url") or "").strip(), _curto(d.get("nome"), 140)
    if not nome or not URL_CONCURSO.fullmatch(url):
        return None
    return Concurso(nome=nome, url=url, uf=_curto(d.get("uf"), 4), vagas=_curto(d.get("vagas"), 40), salario=_curto(d.get("salario"), 60),
                    cargos=_curto(d.get("cargos"), 240), nivel=_curto(d.get("nivel"), 60), prazo=_curto(d.get("prazo"), 40),
                    prazo_fim=_data(d.get("prazo_fim")), prazo_inicio=_data(d.get("prazo_inicio")))


def montar(concurso: Concurso, nota: str = "", motivos: list[str] | None = None) -> dict:
    """A mensagem para o grupo: {"titulo", "texto", "plano"}. O texto serve para quem está numa versão antiga."""
    c = limpar_concurso(concurso.__dict__)
    if c is None:
        raise ValueError("Só dá para recomendar concursos da lista do PCI.")
    nota, motivos = _curto(nota, MAX_NOTA), [m for m in dict.fromkeys(motivos or []) if m in _MOTIVOS]
    dados = {k: v for k, v in c.__dict__.items() if v and k != "titulo"}
    linhas = [nota, ", ".join(_MOTIVOS[m] for m in motivos), " · ".join(x for x in (c.vagas, c.salario, c.nivel) if x),
              f"Inscrições: {c.prazo}" if c.prazo else "", c.url]
    return {"titulo": f"Concurso recomendado: {c.nome}"[:120], "texto": "\n".join(l for l in linhas if l),
            "plano": {"recomendacao": 1, "concurso": dados, "nota": nota, "motivos": motivos}}


def ler_plano(plano) -> dict | None:
    """O campo "plano" de uma mensagem → {"concurso": Concurso, "nota", "motivos"}, ou None se não é uma recomendação."""
    if isinstance(plano, str):
        try:
            plano = json.loads(plano)
        except ValueError:
            return None
    if not isinstance(plano, dict) or not plano.get("recomendacao"):
        return None
    c = limpar_concurso(plano.get("concurso"))
    if c is None:
        return None
    motivos = plano.get("motivos") if isinstance(plano.get("motivos"), list) else []
    return {"concurso": c, "nota": _curto(plano.get("nota"), MAX_NOTA), "motivos": [m for m in motivos if m in _MOTIVOS][: len(MOTIVOS)]}


def rotulos(motivos: list[str]) -> list[str]:
    return [_MOTIVOS[m] for m in motivos if m in _MOTIVOS]


def encerrado(c: Concurso, hoje: date | None = None) -> bool:
    return bool(c.prazo_fim) and date.fromisoformat(c.prazo_fim) < (hoje or date.today())


def agrupar(posts: list[dict]) -> list[dict]:
    """Junta as recomendações do mesmo concurso (várias turmas ou vários instrutores) num item só.

    posts: mensagens com "recomendacao" (o que ler_plano devolve). Devolve, primeiro as abertas e das mais novas para as
    mais antigas: {"concurso", "posts", "autores": [{"id", "apelido", "avatar", "nota", "motivos"}], "codigos", "uteis",
    "util_meu", "minha", "encerrado"}."""
    itens: dict[str, dict] = {}
    for p in sorted(posts, key=lambda p: str(p.get("criado_em") or ""), reverse=True):
        r = p["recomendacao"]
        it = itens.setdefault(r["concurso"].url, {"concurso": r["concurso"], "posts": [], "autores": [], "codigos": [], "uteis": 0, "util_meu": False,
                                                  "minha": False, "encerrado": encerrado(r["concurso"]), "criado_em": p.get("criado_em")})
        it["posts"].append(p)
        if p["codigo"] not in it["codigos"]:
            it["codigos"].append(p["codigo"])
        if all(a["id"] != p["autor"] for a in it["autores"]):
            it["autores"].append({"id": p["autor"], "apelido": p.get("apelido") or "?", "avatar": p.get("avatar"), "nota": r["nota"], "motivos": r["motivos"], "meu": p.get("meu")})
        it["uteis"] += int(p.get("uteis") or 0)
        it["util_meu"] = it["util_meu"] or bool(p.get("util_meu"))
        it["minha"] = it["minha"] or bool(p.get("meu"))
    return sorted(itens.values(), key=lambda i: i["encerrado"])


def nomes(autores: list[dict]) -> str:
    """"Ana", "Ana e Beto", "Ana, Beto e mais 2"."""
    n = [a["apelido"] for a in autores]
    if len(n) <= 1:
        return n[0] if n else ""
    return f"{n[0]} e {n[1]}" if len(n) == 2 else f"{n[0]}, {n[1]} e mais {len(n) - 2}"
