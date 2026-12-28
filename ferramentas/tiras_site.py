"""Desenha as tiras de bonecos do site (docs/img/px/*.png) a partir do personagem do app.

Cada tira tem 29 quadros de 64 x 80 lado a lado: 12 parado, 8 acenando e 9 pulando (o CSS do site anima com steps).
Rode quando os desenhos do personagem mudarem:  python ferramentas/tiras_site.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from aprova import avatar as av  # noqa: E402

TURMA = {
    "guia": {"cabelo": "lateral", "cor_cabelo": 1, "pele": 2, "oculos": "redondo", "roupa": "moletom", "cor_roupa": 0, "item": "livro"},
    "camila": {"cabelo": "chiquinhas", "cor_cabelo": 4, "pele": 0, "cor_olhos": 2, "roupa": "vestido", "cor_roupa": 6, "item": "cafe"},
    "formatura": {"cabelo": "curto", "cor_cabelo": 1, "pele": 2, "acessorio": "capelo", "roupa": "terno", "cor_roupa": 9, "item": "diploma"},
    "lia": {"cabelo": "ondulado", "cor_cabelo": 1, "pele": 4, "roupa": "jaqueta", "cor_roupa": 4, "item": "marcatexto"},
    "t3": {"cabelo": "degrade", "cor_cabelo": 0, "pele": 3, "barba": "cheia", "oculos": "quadrado", "roupa": "camiseta", "cor_roupa": 9, "cor_calca": 1, "item": "celular"},
    "t4": {"cabelo": "afro", "cor_cabelo": 0, "pele": 5, "oculos": "redondo", "cor_oculos": 2, "roupa": "jaleco", "cor_roupa": 7, "item": "prancheta"},
    "t5": {"cabelo": "calvo", "cor_cabelo": 6, "pele": 2, "barba": "cheia", "roupa": "toga", "cor_roupa": 9, "item": "vade"},
    "t6": {"cabelo": "franja", "cor_cabelo": 3, "pele": 0, "marca": "sardas", "acessorio": "gorro", "roupa": "listrada", "cor_roupa": 5, "item": "trofeu"},
    "t7": {"cabelo": "espetado", "cor_cabelo": 7, "pele": 1, "roupa": "armadura", "cor_roupa": 0, "extra": "capa", "item": "espada"},
}


def tira(cfg: dict) -> Image.Image:
    cfg = av.validar(cfg)
    quadros = av._quadros_parado(cfg) + av._quadros_aceno(cfg) + av._quadros_pulo(cfg)
    img = Image.new("RGBA", (av.W2 * len(quadros), av.H2), (0, 0, 0, 0))
    for i, (kw, _) in enumerate(quadros):
        q = Image.new("RGBA", (av.W2, av.H2), (0, 0, 0, 0))
        q.alpha_composite(av._sombra_pulo(kw, cfg["corpo"]))
        q.alpha_composite(av.boneco(cfg, **kw))
        img.paste(q, (i * av.W2, 0))
    return img


def main() -> None:
    destino = RAIZ / "docs" / "img" / "px"
    for nome, cfg in TURMA.items():
        img = tira({**av.PADRAO, "item": "nenhum", **cfg})
        img.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(destino / f"{nome}.png", optimize=True)
        print(nome, img.size, (destino / f"{nome}.png").stat().st_size)


if __name__ == "__main__":
    main()
