"""Peças do personagem desenhadas direto na grade final (64 x 80): itens na mão, calçados, detalhes das roupas e cachos.

O avatar.py monta o corpo numa grade de 32 x 40 e dobra o tamanho. Serve bem para o corpo e a cabeça, mas o que é
pequeno (a xícara, o lápis, a gravata) ficava com poucos pixels e difícil de reconhecer. Aqui cada uma dessas peças
tem o próprio desenho, pixel por pixel, com luz da esquerda e contorno, e entra por cima do corpo já sombreado.

Os desenhos são listas de linhas; cada letra é uma cor da paleta da peça e "." é vazio.
"""

from __future__ import annotations

import math

# ---------------------------------------------------------------- itens

# "lado": o item vai debaixo do braço; "mao": o braço dobra e o item fica na mão, do lado da cabeça (sem cobrir o rosto).
# "ax", "ay": o ponto do desenho que fica no centro da mão (os dedos são desenhados por cima).
ITENS: dict[str, dict] = {
    "livro": {
        "pega": "lado",
        "cores": {"d": "#8A2329", "D": "#64181F", "l": "#E0716A", "r": "#C23F3F", "R": "#9A2D31", "g": "#F0C95E", "G": "#FFE9A8", "W": "#FFF8E6", "w": "#D6C8A8"},
        "molde": [
            ".dRRRRRRRRR..",
            "dDlllllllrrW.",
            "dDlrrrrrrrrWw",
            "ggrrrrrrrrrWw",
            "dDrrrrgrrrrWw",
            "dDrrrgGgrrrWw",
            "dDrrgGGGgrrWw",
            "dDrrrgGgrrrWw",
            "dDrrrrgrrrrWw",
            "dDrrrrrrrrrWw",
            "ggrrrrrrrrrWw",
            "dDrrrrrrrrRWw",
            "dDRRRRRRRRRWw",
            ".dwwwwwwwwww.",
        ],
    },
    "vade": {  # o livrão de leis, com a balança da justiça na capa e o marcador de página
        "pega": "lado",
        "cores": {"d": "#143B6E", "D": "#0E2A50", "l": "#5F93D6", "b": "#23599E", "B": "#19457D", "g": "#F0C95E", "W": "#FFF8E6", "w": "#D6C8A8", "r": "#D2433F"},
        "molde": [
            ".dBBBBBBBBBB...",
            "dDllllllllbbWW.",
            "dDlbbbbbbbbbWwW",
            "ggbbbbgbbbbbWwW",
            "dDbbgggggbbbWwW",
            "dDbbgbgbgbbbWwW",
            "dDbgggbgggbbWwW",
            "dDbbbbgbbbbbWwW",
            "dDbbbbgbbbbbWwW",
            "dDbbbgggbbbbWwW",
            "dDbbbbbbbbbbWwW",
            "ggbbbbbbbbbbWwW",
            "dDbbbbbbbbbBWwW",
            "dDBBBBBBBBBBWwW",
            ".dwwwwwwwwwwww.",
            "....rr.........",
            "....r..........",
        ],
    },
    "prancheta": {
        "pega": "lado",
        "cores": {"b": "#A8713F", "B": "#7C4E28", "l": "#CF9A60", "m": "#C9D1DC", "M": "#8E98A8", "W": "#FFFFFF", "w": "#E3E7EF", "k": "#8D97AB", "v": "#2E9E5B"},
        "molde": [
            ".....mmm.....",
            ".lbbmMMMmbbB.",
            "lbwwwmmmwwwbB",
            "lbWWWWWWWWwbB",
            "lbWvWkkkkWwbB",
            "lbWWWWWWWWwbB",
            "lbWvWkkkWWwbB",
            "lbWWWWWWWWwbB",
            "lbWvWkkkkWwbB",
            "lbWWWWWWWWwbB",
            "lbWkWkkWWWwbB",
            "lbwwwwwwwwwbB",
            "lbbbbbbbbbbbB",
            ".BBBBBBBBBBB.",
        ],
    },
    "lapis": {
        "pega": "mao", "ax": 2, "ay": 22,
        "cores": {"k": "#3B3B44", "j": "#F3DDB2", "J": "#D9B47F", "y": "#FFE88C", "Y": "#F7C93A", "o": "#DDA31C", "O": "#B07D10", "m": "#EEF1F6", "M": "#AEB6C4",
                  "p": "#FF9DB0", "P": "#D9647E"},
        "molde": ["..k..", ".jkJ.", ".jJJ.", "jjJJJ"] + ["yYYoO"] * 21 + ["mmMMM", "MMMMM", "mmMMM", "ppPPP", "ppPPP", ".pPP."],
    },
    "marcatexto": {
        "pega": "mao", "ax": 3, "ay": 13,
        "cores": {"n": "#D8F53A", "N": "#A9C71E", "k": "#2A2D3A", "K": "#474C60", "y": "#F7FF9A", "Y": "#E6F542", "o": "#BFCB1E", "w": "#FFFFFF", "W": "#D9DEE8"},
        "molde": ["..nn..", "..nnN.", ".nnnN.", ".KkkK.", "KKkkkk", "yYYYYo", "yYYYYo", "wwwwwW", "wkkkwW", "wwwwwW", "wkkwwW", "wwwwwW", "yYYYYo", "yYYYYo",
                  "yYYYYo", "yYYYoo", "yYYYoo", "KKkkkk", "KKkkkk", ".kkkk."],
    },
    "cafe": {  # copo de café para viagem: tampa, cinta de papelão e o vapor saindo
        "pega": "mao", "ax": 4, "ay": 10,
        "cores": {"L": "#FFFFFF", "l": "#E6E9F0", "M": "#AEB5C4", "W": "#FFFFFF", "w": "#F1EDE4", "V": "#C9C0B0", "B": "#C79263", "b": "#9C683D", "D": "#6F4524", "G": "#FFE2B4"},
        "molde": [
            "...LLLLl...",
            "..LlllllM..",
            ".LLLLLLllM.",
            ".MMMMMMMMM.",
            ".WwwwwwwwV.",
            ".BbbbbbbbD.",
            ".BbbGGGbbD.",
            ".BbbGbGbbD.",
            ".BbbGGGbbD.",
            ".BbbbbbbbD.",
            "..WwwwwwV..",
            "..WwwwwwV..",
            "..WwwwwVV..",
            "...VVVVV...",
        ],
    },
    "espada": {
        "pega": "mao", "ax": 5, "ay": 32,
        "cores": {"w": "#FFFFFF", "W": "#DCE4EF", "s": "#97A3B8", "g": "#FFE28A", "G": "#E8B52C", "o": "#A87413", "b": "#9A6238", "B": "#6A3F20", "r": "#D2433F"},
        "molde": [".....w.....", "....wWs...."] + ["....wWs...."] * 26 + ["gg..wWs..Go", "gGGGGrGGGoo", ".Gooooooooo", "....bBb....", "....BbB....",
                                                                                                                       "....bBb....", "....BbB....", "....GGo....", ".....o....."],
    },
    "cajado": {
        "pega": "mao", "ax": 4, "ay": 38,
        "cores": {"c": "#BDF3FF", "C": "#5CC8E8", "e": "#2E8FC0", "W": "#FFFFFF", "b": "#C08A54", "B": "#8E5D32", "d": "#5E3A1C"},
        "molde": ["....C....", "...cCe...", "..cWCCe..", "..cCCCe..", "b.cCCee.d", "bb.Cee.dd", "bB..e..Bd", ".bB...Bd.", "..bBBBd..", "...bBd..."]
        + ["...bBd..."] * 6 + ["..bBBd..."] + ["..bBd...."] * 9 + ["...bBd..."] * 12 + ["...bBBd.."] + ["....bBd.."] * 6 + ["...bBd..."] * 13 + ["....B...."],
    },
    "diploma": {  # canudo enrolado, com a fita vermelha e o laço
        "pega": "mao", "ax": 3, "ay": 16,
        "cores": {"p": "#FFFFFF", "P": "#F6EFDD", "q": "#D8C9A4", "Q": "#B4A277", "r": "#D8463F", "R": "#A32B2B", "l": "#F08A80"},
        "molde": [".pPPqq.", "pQQQQQq", "pQPPPQq", "pPQQQqq", "pPPPPqq", "pPPPPqq", "pPPPPqq", "pPPPPqq", "lrrrrRR", "lrrRrRR", "rrRlRrR", "pPrRrqq", "pPrPRqq", "pPPPPqq",
                  "pPPPPqq", "pPPPPqq", "pPPPPqq", "pPPPPqq", "pPPPPqq", "pPPPPqq", "pPPPPqq", "qqqqqqQ", ".QQQQQ."],
    },
    "trofeu": {
        "pega": "mao", "ax": 6, "ay": 12,
        "cores": {"W": "#FFFBE0", "g": "#FFE584", "G": "#F5C534", "o": "#D2961A", "O": "#99680C", "k": "#7A4A2A", "K": "#4E2D18"},
        "molde": [
            "..ggggggggggo..",
            "gggWGGGGGGooooo",
            "g.gWGGGGGGoo.oo",
            "g.gWGGgGGGoo..o",
            "g.gWGgWgGGoo..o",
            "gggWGGgGGGoo.oo",
            ".ggWGGGGGGooOO.",
            "...gGGGGGoo....",
            "....gGGGoo.....",
            ".....gGoO......",
            "......go.......",
            "......go.......",
            ".....gGoO......",
            "....gGGooO.....",
            "...kkkkkkkK....",
            "...kkkkkkKK....",
        ],
    },
    "celular": {
        "pega": "mao", "ax": 4, "ay": 11,
        "cores": {"k": "#232634", "K": "#4A4F66", "b": "#3E7BE0", "B": "#2A5BB8", "l": "#8FC0FF", "w": "#FFFFFF", "y": "#FFD84D", "v": "#41C27A"},
        "molde": [".KKKKKk.", "KkkKkkkk", "KllbbbBk", "KlwwwbBk", "KlbbbbBk", "KbwwbbBk", "KbbbbBBk", "KyybvvBk", "KyybvvBk", "KbbbbBBk", "KkkKkkkk", ".kkkkkk."],
    },
}

# a mão fechada em volta do item (s = pele, S = sombra entre os dedos, L = luz)
DEDOS = [".Lss.", "LssSS", "LsSsS", "sssSS", ".SSS."]


# os dedos na borda do livro (braço para baixo)
DEDOS_LADO = ["Ls.", "ssS", "SSS", "Lss", "sSS", "SS."]


def carimbar(out: list, larg: int, alt: int, x0: int, y0: int, molde: list[str], cores: dict, mat: int, contorno: tuple | None = None, mistura=None,
             atras_de: tuple = ()) -> None:
    """Põe o desenho por cima, com uma linha escura em volta onde ele encosta no corpo (no vazio, o contorno sai depois).
    atras_de: materiais que ficam na frente do desenho (ex.: o cabelo comprido por cima do cachecol)."""
    pontos = {}
    for j, linha in enumerate(molde):
        for i, ch in enumerate(linha):
            cor = cores.get(ch)
            if cor is not None and 0 <= x0 + i < larg and 0 <= y0 + j < alt and out[(y0 + j) * larg + x0 + i][4] not in atras_de:
                pontos[(x0 + i, y0 + j)] = cor
    _assentar(out, larg, alt, pontos, mat, contorno, mistura)


def _assentar(out: list, larg: int, alt: int, pontos: dict, mat: int, contorno, mistura) -> None:
    if contorno is not None:
        for (x, y) in pontos:
            for vx, vy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if (vx, vy) in pontos or not (0 <= vx < larg and 0 <= vy < alt):
                    continue
                k = vy * larg + vx
                if out[k][3] and out[k][4] != mat:
                    out[k] = mistura(out[k], contorno, 0.62)[:4] + (out[k][4],)
    for (x, y), cor in pontos.items():
        out[y * larg + x] = cor[:4] + (mat,)


# ---------------------------------------------------------------- pescoço (centralizados no corpo; "y": linha de cima)

PESCOCO: dict[str, dict] = {
    "cachecol": {  # dá a volta no pescoço, com o nó e a ponta de franja
        "y": 46,
        "cores": {"a": "roupa+", "l": "claro", "e": "escuro", "f": "#F4F4F4", "F": "#C9CEDD"},
        "molde": [".laaaaaaaaaae.", "llaaaaaaaaaaee", "eaffaaaffaaafe", ".eeeeeeeeeeee.", "..laaaae......", "..laaaae......", "..fffFFe......", "..laaaae......", "..laaaae......",
                  "..fffFFe......", "..laaaae......", "..f.f.F......."],
    },
    "medalha": {  # fita de duas cores e a medalha com a estrela
        "y": 48,
        "cores": {"b": "#3F7BE8", "B": "#2450AC", "w": "#FFFFFF", "g": "#FFE584", "G": "#F5C534", "o": "#C48A14", "O": "#8F600A", "s": "#FFFBE0"},
        "molde": ["bw..........wB", ".bw........wB.", "..bw......wB..", "...bw....wB...", "....bwwwwB....", ".....ggGo.....", "....gGGGGo....", "...gGGssGGo...", "...gGssssGo...",
                  "...gGGssGGo...", "....oGGGoO....", ".....oOOO....."],
    },
    "gravata": {
        "y": 48,
        "cores": {"r": "#E0554B", "R": "#B63A34", "d": "#7E2324", "l": "#F7958B", "k": "#8E2A2A"},
        "molde": ["lr........rR", "rrrr.kk.rrRR", "rrrRrkkrRrRd", "rrRR.dd.RRdd", "RR........dd"],
    },
    "colar": {  # corrente e o pingente
        "y": 47,
        "cores": {"g": "#FFE28A", "G": "#D9A21C", "b": "#8FE0FF", "B": "#2F9FD8", "w": "#FFFFFF"},
        "molde": ["g............G", ".G..........g.", "..g........G..", "...G......g...", "....gG..Gg....", "......gG......", ".....bwbB.....", ".....bbBB.....", "......bB......"],
    },
}


def braco_erguido(out: list, larg: int, alt: int, cfg: dict, lado: int, recuo: int, aceno: int, d2: int, cores: dict, mats: tuple, contorno, mistura) -> None:
    """Braço levantado (aceno, pulo, dança): ombro, cotovelo e a mão aberta do lado da cabeça. lado: -1 esquerda, 1 direita."""
    m_pele, m_manga, m_metal = mats
    roupa = cfg["roupa"]
    manga = {"regata": 0.0, "vestido": 0.0, "camiseta": 0.36}.get(roupa, 0.86)
    raio = 2.9 if roupa in ("toga", "manto") else 2.35
    pano = (244, 246, 252, 255) if roupa == "jaleco" else cores["roupa"]
    pele = (206, 214, 228, 255) if roupa == "armadura" else cores["pele"]
    # do lado esquerdo; o direito é o espelho
    ombro, cotovelo = (22.8 + 2 * recuo, 52.0 + d2), (16.4 + recuo * 0.6, 50.2 + d2)
    pulso = (13.8 + recuo * 0.6 - (1.6 if aceno else 0), 42.6 + d2)
    trechos = [(ombro, cotovelo), (cotovelo, pulso)]
    comp = [math.dist(a, b) for a, b in trechos]
    total = sum(comp)
    pontos: dict = {}
    pele_pts: dict = {}
    for y in range(int(pulso[1]) - 2, 58 + d2):
        for x in range(8, 34):
            melhor = None
            andado = 0.0
            for (a, b), c in zip(trechos, comp):
                t = max(0.0, min(1.0, ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / (c * c)))
                px, py = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
                dist = math.hypot(x - px, y - py)
                if melhor is None or dist < melhor[0]:
                    melhor = (dist, (andado + t * c) / total, x - px, y - py)
                andado += c
            dist, t, ox, oy = melhor
            if dist > raio or x > 24 + 2 * recuo:
                continue
            eh_pano = t < manga
            base = pano if eh_pano else pele
            if eh_pano and roupa == "listrada" and int(t * total) % 4 in (0, 1):
                base = (250, 250, 254, 255)
            luz = -(0.7 * ox * (1 if lado < 0 else -1) + 0.7 * oy) / raio
            cor = mistura(base, (255, 246, 228, 255), 0.26 * luz) if luz > 0.25 else mistura(base, (36, 26, 76, 255), -0.38 * luz) if luz < -0.25 else base
            if eh_pano and t > manga - 0.09:
                cor = mistura(cor, (24, 18, 48, 255), 0.3)  # punho
            (pontos if eh_pano else pele_pts)[(x, y)] = cor
    # a mão aberta, com os dedos
    L_, S_ = mistura(pele, (255, 240, 220, 255), 0.35), mistura(pele, (46, 38, 104, 255), 0.26)
    mao = ["..L.s.s", "..LsLss", "L.LsLsS", "LLsssss", ".LssssS", "..sssS."]
    mx, my = round(pulso[0]) - 3, round(pulso[1]) - 6
    for j, linha in enumerate(mao):
        for i, ch in enumerate(linha):
            if ch != ".":
                pele_pts[(mx + i, my + j)] = {"L": L_, "s": pele, "S": S_}[ch]
    espelho = (lambda p: {(63 - x, y): c for (x, y), c in p.items()}) if lado > 0 else (lambda p: p)
    pontos, pele_pts = espelho(pontos), espelho(pele_pts)
    m_mao = m_metal if roupa == "armadura" else m_pele
    juntos = {**pontos, **pele_pts}
    _assentar(out, larg, alt, {k: v for k, v in juntos.items() if 0 <= k[0] < larg and 0 <= k[1] < alt}, m_manga, contorno, mistura)
    for (x, y) in pele_pts:
        if 0 <= x < larg and 0 <= y < alt:
            out[y * larg + x] = out[y * larg + x][:4] + (m_mao,)


# ---------------------------------------------------------------- calçados

def calcado_de(cfg: dict) -> str:
    """"auto" combina com a roupa: sapato com terno e toga, bota com farda, manto e armadura, tênis com o resto."""
    c = cfg.get("calcado", "auto")
    if c != "auto":
        return c
    return {"terno": "social", "toga": "social", "farda": "bota", "manto": "bota", "armadura": "bota"}.get(cfg.get("roupa", ""), "tenis")


def calcar(out: list, larg: int, alt: int, cfg: dict, cores: dict, mat_bota: int, mistura) -> None:
    """Pinta os pés (a peça já existe no corpo) no tipo escolhido: tênis com sola e listra, bota, sapato ou chinelo."""
    tipo = calcado_de(cfg)
    pes = [i for i in range(larg * alt) if out[i][4] == mat_bota and out[i][3]]
    if not pes:
        return
    y0, y1 = min(i // larg for i in pes), max(i // larg for i in pes)
    branco, preto = (250, 251, 254, 255), (36, 34, 46, 255)
    for lado in (0, 1):
        pe = [i for i in pes if (i % larg >= larg // 2) == bool(lado)]
        if not pe:
            continue
        x0, x1 = min(i % larg for i in pe), max(i % larg for i in pe)
        for i in pe:
            x, y = i % larg, i // larg
            de_fora = x - x0 if not lado else x1 - x  # distância da ponta do pé
            t = (x - x0) / max(1, x1 - x0)  # 0 = lado da luz, 1 = lado da sombra
            sola = y == y1
            if tipo in ("tenis", "tenis_cor"):
                base = branco if tipo == "tenis" else cores["roupa"]
                listra = cores["roupa"] if tipo == "tenis" else branco
                if tipo == "tenis" and sum(listra[:3]) > 640:
                    listra = (90, 100, 125, 255)
                cor = mistura(base, (96, 104, 140, 255), 0.05 + 0.3 * t)
                if sola:
                    cor = mistura(branco, (120, 128, 160, 255), 0.22 + 0.25 * t)
                elif (y == y1 - 1 and de_fora in (3, 4)) or (y == y1 - 2 and de_fora in (4, 5)):
                    cor = mistura(listra, (30, 24, 50, 255), 0.12 * t)  # a listra do lado
                elif y == y0 and 2 <= de_fora <= 3:
                    cor = mistura(base, (60, 66, 100, 255), 0.32)  # cadarço
                elif tipo == "tenis_cor" and de_fora <= 1:
                    cor = mistura(branco, (120, 128, 160, 255), 0.3 * t)  # biqueira
            elif tipo == "social":
                cor = mistura(preto, (150, 160, 190, 255), 0.5 if y == y1 - 2 and de_fora in (1, 2) else 0.22 if y == y1 - 1 and de_fora <= 2 else 0.06)
                if sola:
                    cor = (74, 50, 36, 255)
            elif tipo == "chinelo":
                pele = cores["pele"]
                cor = mistura(pele, (60, 40, 90, 255), 0.08 + 0.2 * t)
                if sola:
                    cor = mistura(cores["roupa"], (20, 16, 32, 255), 0.25)
                elif (y == y1 - 1 and de_fora in (1, 5)) or (y == y1 - 2 and de_fora in (2, 4)) or (y == y1 - 3 and de_fora == 3):
                    cor = cores["roupa"]  # as tiras em V
                elif y == y1 - 1 and de_fora == 0:
                    cor = mistura(pele, (255, 255, 255, 255), 0.35)
            else:  # bota de couro: cano, dobra e sola grossa
                couro = (112, 74, 48, 255)
                cor = mistura(couro, (30, 20, 44, 255), 0.1 + 0.4 * t)
                if sola:
                    cor = (44, 30, 30, 255)
                elif y == y0:
                    cor = mistura(couro, (255, 226, 180, 255), 0.3 - 0.25 * t)
                elif y == y1 - 1 and de_fora in (1, 2):
                    cor = mistura(couro, (255, 226, 180, 255), 0.42)
            out[i] = cor[:4] + (mat_bota,)


# ---------------------------------------------------------------- roupas

def vestir(cfg: dict, pinta, material, cores: dict, d2: int, M: dict, mistura) -> None:
    """Os detalhes finos de cada roupa: gola, botões, zíper, gravata, bolsos, dobras, cinto.

    pinta(x, y, cor): pinta um pixel do tronco (só onde há roupa); material(x, y): o que há naquele ponto;
    cores: "roupa", "pele", "calca". O meio do corpo fica entre x = 31 e x = 32 em todos os tipos de corpo."""
    roupa = cfg["roupa"]
    c = cores["roupa"]
    claro_demais = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] > 175
    escuro = mistura(c, (24, 18, 48, 255), 0.42 if not claro_demais else 0.3)
    medio = mistura(c, (24, 18, 48, 255), 0.22 if not claro_demais else 0.16)
    claro = mistura(c, (255, 250, 235, 255), 0.3 if not claro_demais else 0.7)
    branco, gelo, cinza = (252, 252, 255, 255), (222, 227, 240, 255), (176, 184, 208, 255)
    ouro, ouro_l, ouro_e = (240, 196, 72, 255), (255, 232, 150, 255), (166, 118, 30, 255)
    topo = 48 + d2

    def par(dx, y, cor, cor_dir=None):  # os dois lados do meio
        pinta(31 - dx, y, cor)
        pinta(32 + dx, y, cor_dir or cor)

    def linha(x0, x1, y, cor):
        for x in range(x0, x1 + 1):
            pinta(x, y, cor)

    def gola(cor):
        """A borda da roupa em volta do pescoço."""
        for y in range(topo, topo + 6):
            for x in range(22, 42):
                if material(x, y) in M["tecido"] and any(material(vx, vy) == M["pele"] for vx, vy in ((x - 1, y), (x + 1, y), (x, y - 1))) and 24 <= x <= 39:
                    pinta(x, y, cor)

    def dobras():
        """Pregas perto da cintura, que dão volume no tecido."""
        for x, y in ((25, 58), (26, 59), (27, 59), (38, 57), (37, 58), (36, 58), (35, 59)):
            pinta(x, topo - 48 + y, medio)
        for x, y in ((26, 58), (37, 57)):
            pinta(x, topo - 48 + y, claro)

    def barra(y, cor_a, cor_b):
        for x in range(20, 44):
            if material(x, y) == M["roupa"]:
                pinta(x, y, cor_a if x % 2 else cor_b)

    if roupa == "moletom":
        gola(escuro)
        for y in range(topo, topo + 3):  # capuz atrás do pescoço
            for dx in (4, 5):
                par(dx, y, claro if dx == 5 and y == topo else medio)
        for y in range(topo + 3, topo + 8):  # cordões
            par(3, y, branco, gelo)
        pinta(28, topo + 8, cinza)
        dobras()
        for x in range(28, 36):  # bolso canguru
            pinta(x, topo + 9, escuro)
        for k in range(3):
            par(4 + k, topo + 10 + k, escuro)
            for dx in range(0, 4 + k):
                par(dx, topo + 10 + k, medio)
        barra(topo + 13, medio, escuro)
    elif roupa == "camiseta":
        gola(escuro)
        dobras()
        for x, y in ((34, 5), (35, 6), (36, 5), (37, 4), (38, 3)):  # o "certinho" do Aprova no peito
            pinta(x, topo + y, branco if not claro_demais else (35, 64, 168, 255))
        linha(20, 43, topo + 13, medio)
    elif roupa == "regata":
        gola(claro)
        for y in range(topo + 2, topo + 10):
            for x in range(20, 44):
                if material(x, y) == M["roupa"] and (material(x - 1, y) == M["pele"] or material(x + 1, y) == M["pele"]):
                    pinta(x, y, claro if x < 32 else medio)
        dobras()
        linha(20, 43, topo + 13, medio)
    elif roupa == "listrada":
        for y in range(topo + 3, topo + 14):
            if (y - topo) % 4 in (0, 1):
                for x in range(16, 48):
                    if material(x, y) in M["tecido"]:
                        pinta(x, y, mistura(branco, (90, 90, 140, 255), 0.04 + 0.26 * max(0, x - 30) / 14))
        gola(escuro)
    elif roupa == "camisa":  # camisa social: colarinho, botões e bolso
        for x, y in ((28, 0), (29, 1), (28, 1), (30, 2), (29, 2), (28, 2), (29, 3), (30, 3)):
            pinta(x, topo + y, claro if not claro_demais else branco)
            pinta(63 - x, topo + y, claro if not claro_demais else gelo)
        for x, y in ((27, 1), (27, 2), (28, 3), (29, 4), (30, 4)):
            pinta(x, topo + y, escuro)
            pinta(63 - x, topo + y, escuro)
        for y in range(topo + 4, topo + 14):
            pinta(32, y, medio)
            if (y - topo) % 3 == 2:
                pinta(31, y, branco if not claro_demais else cinza)
        linha(35, 38, topo + 5, escuro)
        for y in range(topo + 6, topo + 9):
            pinta(35, y, medio)
            pinta(38, y, medio)
        linha(35, 38, topo + 9, medio)
        dobras()
        linha(20, 43, topo + 13, medio)
    elif roupa == "jaqueta":
        for y in range(topo, topo + 14):  # camiseta branca por baixo
            for dx in range(0, 4):
                par(dx, y, branco, gelo if dx < 2 else cinza)
        for x, y in ((33, 9), (32, 10), (34, 8)):
            pinta(x, topo + y, cinza)
        for y in range(topo, topo + 14):  # zíper aberto
            par(4, y, (206, 212, 224, 255) if y % 2 else (128, 136, 158, 255))
            par(5, y, escuro)
        for x, y in ((24, 0), (25, 0), (25, 1), (26, 1), (25, 2)):  # gola virada
            pinta(x, topo + y, claro)
            pinta(63 - x, topo + y, medio)
        for k in range(3):  # bolsos
            pinta(24 + k // 2, topo + 8 + k, escuro)
            pinta(39 - k // 2, topo + 8 + k, escuro)
        barra(topo + 13, medio, escuro)
        for y in range(topo, topo + 2):
            for dx in range(0, 3):
                par(dx, y, cores["pele_s"])
    elif roupa == "terno":
        gravata = (200, 58, 58, 255) if cfg["cor_roupa"] not in (1, 6) else (46, 84, 200, 255)
        gravata_e = mistura(gravata, (30, 16, 48, 255), 0.35)
        for y in range(topo, topo + 14):
            k = y - topo
            hw = 5 - k // 2 if k < 10 else 0  # o V da camisa vai fechando
            for dx in range(0, hw):
                par(dx, y, branco, gelo)
            if hw:
                par(hw, y, claro, medio)  # lapela
                par(hw + 1, y, claro if k > 1 else medio, medio)
                par(hw + 2, y, escuro)
            else:
                pinta(32, y, escuro)
        for y in range(topo, topo + 2):
            for dx in (0, 1):
                par(dx, y, cores["pele_s"])
        linha(30, 33, topo + 2, gravata)
        linha(31, 32, topo + 3, gravata_e)
        for y in range(topo + 4, topo + 9):
            pinta(31, y, gravata)
            pinta(32, y, gravata_e)
        pinta(30, topo + 6, gravata)
        pinta(33, topo + 6, gravata_e)
        pinta(31, topo + 11, ouro)
        linha(36, 38, topo + 5, branco)  # lenço no bolso
        linha(36, 38, topo + 6, escuro)
    elif roupa == "farda":
        for x, y in ((28, 0), (28, 1), (29, 2), (29, 1), (30, 3)):
            pinta(x, topo + y, claro)
            pinta(63 - x, topo + y, claro)
        for x, y in ((27, 1), (27, 2), (28, 3), (29, 4), (30, 4)):
            pinta(x, topo + y, escuro)
            pinta(63 - x, topo + y, escuro)
        for y in range(topo + 4, topo + 12):
            pinta(32, y, escuro)
            if (y - topo) % 3 == 0:
                pinta(31, y, ouro_l)
        for x0 in (25, 34):  # bolsos com aba
            linha(x0, x0 + 4, topo + 6, claro)
            linha(x0, x0 + 4, topo + 7, escuro)
            pinta(x0 + 2, topo + 7, ouro)
            for y in (topo + 8, topo + 9):
                pinta(x0, y, escuro)
                pinta(x0 + 4, y, escuro)
            linha(x0, x0 + 4, topo + 10, escuro)
        for x in (36, 37):  # distintivo
            pinta(x, topo + 4, ouro)
        pinta(36, topo + 3, ouro_l)
        linha(22, 25, topo + 2, claro)
        linha(38, 41, topo + 2, claro)
        pinta(23, topo + 2, ouro)
        pinta(40, topo + 2, ouro)
        linha(20, 43, topo + 12, (66, 46, 40, 255))
        linha(20, 43, topo + 13, (44, 30, 30, 255))
        for y in (topo + 12, topo + 13):
            linha(30, 33, y, ouro if y % 2 else ouro_l)
        linha(31, 32, topo + 13, ouro_e)
    elif roupa == "jaleco":
        for x, y in ((28, 1), (27, 2), (27, 3), (28, 4), (28, 5), (28, 6)):  # lapela
            pinta(x, topo + y, gelo)
            pinta(63 - x, topo + y, cinza)
        for y in range(topo + 6, topo + 18):
            pinta(27, y, cinza)
            pinta(36, y, cinza)
        for y in (topo + 9, topo + 12):
            pinta(26, y, (120, 130, 160, 255))
        linha(37, 40, topo + 7, cinza)  # bolso com a caneta
        for y in (topo + 8, topo + 9):
            pinta(37, y, gelo)
            pinta(40, y, cinza)
        linha(37, 40, topo + 10, cinza)
        for y in range(topo + 5, topo + 8):
            pinta(38, y, (50, 90, 210, 255))
        pinta(39, topo + 6, (210, 60, 60, 255))
        gola(escuro)
    elif roupa == "toga":
        for y in range(topo, topo + 10):  # peitilho branco com pregas
            for dx in range(0, 5):
                if material(31 - dx, y) == M["roupa"] and dx <= max(1, 4 - (y - topo) // 3):
                    par(dx, y, branco if dx % 2 == 0 else gelo, gelo if dx % 2 == 0 else cinza)
        for y in range(topo + 3, topo + 22):  # faixas de veludo
            par(6, y, claro, medio)
            par(7, y, escuro)
        for y in range(topo + 11, topo + 22):
            pinta(31, y, escuro)
    elif roupa == "vestido":
        gola(claro)
        linha(20, 43, topo + 10, claro)  # faixa na cintura com o laço
        linha(20, 43, topo + 11, medio)
        for x, y in ((29, 9), (30, 10), (33, 10), (34, 9), (29, 11), (34, 11), (30, 9), (33, 9)):
            pinta(x, topo + y, branco if not claro_demais else (224, 80, 126, 255))
        pinta(31, topo + 10, gelo)
        pinta(32, topo + 10, gelo)
        for y in range(topo + 13, topo + 19):  # pregas da saia
            for x in range(18, 46):
                if material(x, y) == M["roupa"]:
                    if (x + (1 if x > 31 else 0)) % 5 == 0:
                        pinta(x, y, medio)
                    elif (x + (1 if x > 31 else 0)) % 5 == 1 and x < 34:
                        pinta(x, y, claro)
        for x in range(18, 46):
            if material(x, topo + 19) == M["roupa"]:
                pinta(x, topo + 19, branco if x % 2 else gelo)
    elif roupa == "manto":
        for y in range(topo, topo + 22):
            k = y - topo
            for dx in range(0, 4):  # apaga o desenho antigo do meio
                par(dx, y, c, medio)
            abre = max(0, 4 - k // 2)
            if abre:
                for dx in range(0, abre):
                    par(dx, y, cores["pele_s"] if k < 3 else escuro)
            par(abre, y, ouro_l if k < 12 else ouro, ouro)
            par(abre + 1, y, ouro_e if k < 9 else escuro)
        for x, y in ((31, 8), (32, 8), (30, 9), (31, 9), (32, 9), (33, 9), (31, 10), (32, 10)):  # broche
            pinta(x, topo + y, (110, 220, 250, 255) if (x + y) % 2 else (46, 143, 192, 255))
        for x, y in ((25, 12), (38, 14), (24, 17), (39, 10)):  # estrelinhas bordadas
            pinta(x, topo + y, ouro_l)
        for x in range(16, 48):
            for y in (topo + 20, topo + 21):
                if material(x, y) == M["roupa"]:
                    pinta(x, y, ouro if y == topo + 20 else ouro_e)
    elif roupa == "armadura":
        m0, m1, m2, m3 = (246, 249, 255, 255), (206, 214, 228, 255), (150, 160, 182, 255), (92, 100, 126, 255)
        for y in range(topo + 2, topo + 12):  # peitoral com a quina no meio
            for dx in range(0, 7):
                if dx <= 6 - max(0, y - topo - 10):
                    par(dx, y, m0 if dx in (0, 3) else m1, m2 if dx in (0, 1) else m1 if dx == 2 else m2)
        for dx in range(0, 7):
            par(dx, topo + 2, ouro_l, ouro)
            par(dx, topo + 8, m3)
        for y in range(topo + 3, topo + 11):
            par(7, y, m3)
        for x, y in ((31, 5), (32, 5), (31, 6), (32, 6)):
            pinta(x, topo + y, (216, 66, 66, 255) if x == 31 else (150, 34, 44, 255))
        par(5, topo + 4, m0, m3)
        par(5, topo + 10, m3)
        linha(20, 43, topo + 12, (124, 82, 48, 255))
        linha(20, 43, topo + 13, (84, 52, 32, 255))
        for y in (topo + 12, topo + 13):
            linha(30, 33, y, ouro)
        linha(31, 32, topo + 13, ouro_e)

    # calça: bolsos, vinco do joelho e a barra
    if roupa not in ("vestido", "toga", "manto"):
        p = cores["calca"]
        pe = mistura(p, (18, 14, 40, 255), 0.32)
        pc = mistura(p, (255, 248, 230, 255), 0.1)
        for x, y in ((0, 63), (1, 64), (2, 64)):
            for lado in (-1, 1):
                xs = [x_ for x_ in range(16, 48) if material(x_, y) == M["calca"]]
                if xs:
                    pinta((xs[0] + x) if lado < 0 else (xs[-1] - x), y, pe, True)
        for y, cor in ((67, pe), (66, pc)):
            xs = [x_ for x_ in range(16, 48) if material(x_, y) == M["calca"]]
            for x in xs:
                if (x < 32 and x in (xs[0] + 1, xs[0] + 2)) or (x >= 32 and x in (xs[-1] - 2, xs[-1] - 1)):
                    pinta(x, y, cor, True)
        for x in range(16, 48):
            if material(x, 69) == M["calca"]:
                pinta(x, 69, mistura(p, (18, 14, 40, 255), 0.4), True)


# ---------------------------------------------------------------- cabelo

def pentear(out: list, orig: list, larg: int, alt: int, cor: tuple, mat: int, mistura, raspado=None, ondas: bool = False) -> None:
    """Cabelo liso ou ondulado: mechas que saem do redemoinho, no alto, e uma faixa de brilho que acompanha a cabeça."""
    muito_claro = 0.299 * cor[0] + 0.587 * cor[1] + 0.114 * cor[2] > 150
    luz = mistura(cor, (255, 236, 205, 255), 0.34 if not muito_claro else 0.6)
    meia_luz = mistura(cor, (255, 236, 205, 255), 0.17 if not muito_claro else 0.32)
    sombra = (32, 22, 58, 255)

    def eh(x, y):
        return 0 <= x < larg and 0 <= y < alt and orig[y * larg + x][4] == mat and orig[y * larg + x][3] and orig[y * larg + x][:3] != raspado

    topo = {}
    for x in range(larg):
        for y in range(0, 46):
            if eh(x, y):
                topo[x] = y
                break
    if not topo:
        return
    alto = min(topo.values())
    cx, cy = 30.0, alto - 3.0
    for y in range(alt):
        for x in range(larg):
            if not eh(x, y):
                continue
            i = y * larg + x
            if y < 34 and 18 < x < 46:
                # em cima: a mecha é o ângulo a partir do redemoinho
                fio = int((math.atan2(y - cy, (x - cx) * 0.8) * 180 / math.pi) // 5.2)
            else:
                fio = int(x + round((1.6 if ondas else 0.6) * math.sin(y / (2.4 if ondas else 4.2) + (0 if x < 32 else 1.4))))
            passo = fio % 4
            borda = not (eh(x - 1, y) and eh(x + 1, y) and eh(x, y - 1) and eh(x, y + 1))
            if passo == 0 and not borda:
                out[i] = mistura(out[i], sombra, 0.2)[:4] + (mat,)
            elif passo == 2 and not borda and x < 40:
                out[i] = mistura(out[i], luz, 0.16)[:4] + (mat,)
    # a faixa de brilho: arco paralelo ao topo, mais forte do lado da luz, com as pontas desfiadas
    for x in range(20, 43):
        if x not in topo:
            continue
        base = topo[x] + 3 + (1 if abs(x - 31) > 7 else 0)
        forca = 0.95 if 23 <= x <= 31 else 0.6 if x < 36 else 0.32
        for k, f in ((0, 1.0), (1, 0.7), (2, 0.4 if (x * 7) % 3 else 0.0), (-1, 0.35 if (x * 5) % 4 == 0 else 0.0)):
            y = base + k
            if f and (x + k) % 6 != 5 and eh(x, y) and eh(x, y + 1):
                i = y * larg + x
                out[i] = mistura(out[i], luz if k == 0 else meia_luz, forca * f)[:4] + (mat,)
    if ondas:  # mechas mais claras nas ondas compridas
        for y in range(34, alt):
            for x in range(larg):
                if eh(x, y) and eh(x + 1, y) and eh(x - 1, y):
                    onda = math.sin(y / 2.4 + (0 if x < 32 else 1.4))
                    if int(x + round(1.6 * onda)) % 4 == 2 and onda > -0.4:
                        i = y * larg + x
                        out[i] = mistura(out[i], luz, 0.34)[:4] + (mat,)


def cachear(out: list, orig: list, larg: int, alt: int, cor: tuple, mat: int, mistura, raspado=None, solto: bool = False) -> None:
    """Cabelo crespo ou cacheado: gominhos redondos com luz em cima, sombra embaixo e a borda de fora em ondinhas."""
    raio = 3.1 if solto else 2.6
    muito_escuro = 0.299 * cor[0] + 0.587 * cor[1] + 0.114 * cor[2] < 60
    luz = mistura(cor, (255, 232, 205, 255), 0.36 if muito_escuro else 0.32)
    meia = mistura(cor, (255, 232, 205, 255), 0.17 if muito_escuro else 0.14)
    sombra = mistura(cor, (22, 14, 42, 255), 0.42)
    fresta = mistura(cor, (16, 10, 34, 255), 0.62)

    def eh(x, y):
        return 0 <= x < larg and 0 <= y < alt and orig[y * larg + x][4] == mat and orig[y * larg + x][3] and orig[y * larg + x][:3] != raspado

    centros = []
    passo_x, passo_y = 2 * raio - 0.7, 1.72 * raio - 0.4
    lin = 0
    y = 6.0
    while y < 56:
        x = 8.0 + (passo_x / 2 if lin % 2 else 0)
        col = 0
        while x < 57:
            # um tremido fixo tira a cara de azulejo
            jx = ((lin * 7 + col * 13) % 5 - 2) * 0.28
            jy = ((lin * 11 + col * 5) % 5 - 2) * 0.24
            if eh(int(x + jx), int(y + jy)):
                centros.append((x + jx, y + jy))
            x += passo_x
            col += 1
        y += passo_y
        lin += 1
    novos = {}
    for y in range(alt):
        for x in range(larg):
            dentro = eh(x, y)
            vazio = not orig[y * larg + x][3]
            if not dentro and not vazio:
                continue
            perto = sorted(((x + 0.5 - a) ** 2 + (y + 0.5 - b) ** 2, a, b) for a, b in centros if abs(x - a) < 6 and abs(y - b) < 6)[:2]
            if not perto:
                continue
            d = math.sqrt(perto[0][0])
            if vazio:
                # a ondinha para fora da cabeça (só onde encosta no cabelo, e nunca por cima do rosto)
                if d <= raio + 0.35 and any(eh(x + a, y + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    novos[(x, y)] = meia if y < perto[0][2] and x < 34 else sombra
                continue
            dx, dy = (x + 0.5 - perto[0][1]) / raio, (y + 0.5 - perto[0][2]) / raio
            entre = len(perto) > 1 and abs(math.sqrt(perto[1][0]) - d) < 0.75
            t = -(0.55 * dx + 0.83 * dy)  # > 0: virado para a luz
            lado = 0.35 * (x - 32) / 14  # o lado direito da cabeça fica mais na sombra
            if d > raio + 0.7:
                c = cor if x < 34 else sombra
            elif entre and t < 0.1:
                c = fresta if t < -0.35 else sombra
            elif t - lado > 0.52 and d > 0.7:
                c = luz
            elif t - lado > 0.14:
                c = meia
            elif t - lado < -0.6:
                c = sombra
            else:
                c = cor
            novos[(x, y)] = c
    for (x, y), c in novos.items():
        out[y * larg + x] = c[:4] + (mat,)


def enchapelar(tipo: str, out: list, larg: int, alt: int, cor: tuple, d2: int, mat: int, por_cima: tuple, mistura) -> None:
    """Boné (gomos, botão, logo e a aba curva com a sombra na testa) e gorro (tricô e barra canelada)."""
    escuro, claro = mistura(cor, (22, 16, 44, 255), 0.4), mistura(cor, (255, 248, 230, 255), 0.3)
    muito_claro = 0.299 * cor[0] + 0.587 * cor[1] + 0.114 * cor[2] > 190

    def poe(x, y, c, livre=False):
        if 0 <= x < larg and 0 <= y < alt and out[y * larg + x][3]:
            m = out[y * larg + x][4]
            if m == mat or (livre and m in por_cima):
                out[y * larg + x] = c[:4] + (mat,)

    if tipo == "bone":
        for y in range(20 + d2, 28 + d2):  # costura dos gomos
            k = (y - 20 - d2) / 7
            for base, abre in ((26, -2.2), (37, 2.2)):
                poe(round(base + abre * k), y, escuro)
        for x in (31, 32):
            poe(x, 20 + d2, claro)  # botão
        for j, linha in enumerate(["......w", ".....w.", "w...w..", ".w.w...", "..w...."]):  # o certinho do Aprova
            for i, ch in enumerate(linha):
                if ch == "w":
                    poe(28 + i, 21 + d2 + j, (255, 255, 255, 255) if not muito_claro else (35, 64, 168, 255))
        for x in range(18, 46):  # aba: luz na borda de cima, corpo e a sombra embaixo
            poe(x, 27 + d2, escuro)
            poe(x, 28 + d2, claro if 21 <= x <= 36 else mistura(cor, (255, 248, 230, 255), 0.12))
            poe(x, 29 + d2, cor)
        for x in range(20, 44):
            poe(x, 30 + d2, cor if 24 <= x <= 39 else escuro, True)
        for x in range(23, 41):
            poe(x, 31 + d2, escuro, True)
    elif tipo == "gorro":
        for y in range(16 + d2, 24 + d2):  # pontos do tricô
            for x in range(18, 46):
                if (x + (y // 2) * 2) % 4 == 0 and y % 2 == 0:
                    poe(x, y, escuro)
                elif (x + (y // 2) * 2) % 4 == 1 and y % 2 == 0 and x < 34:
                    poe(x, y, claro)
        for y in range(24 + d2, 28 + d2):  # barra canelada
            for x in range(16, 48):
                if x % 3 == 0:
                    poe(x, y, escuro)
                elif x % 3 == 1 and x < 36:
                    poe(x, y, claro)
