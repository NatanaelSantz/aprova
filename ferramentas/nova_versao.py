"""Prepara uma versão nova para quem já tem o Aprova instalado.

Uso (na pasta do Aprova):
    python ferramentas/nova_versao.py 1.9.1 "Primeira novidade" "Segunda novidade"
    python ferramentas/nova_versao.py --obrigatoria-celular 1.9.1 "Correção importante"

--obrigatoria-celular: no app do celular, quem tem versão mais velha que esta só volta a usar depois de
atualizar (a janela não tem "Agora não"). A marca vale para as versões seguintes até outra mais nova.

Muda o número em aprova/__init__.py e escreve docs/versao.json (mantendo o "destaque", o aviso de novidade
que o app mostra; veja aprova/destaque.py). Depois é só enviar para o GitHub
(git commit e git push na main). O robô .github/workflows/publicar.yml cria a etiqueta vX.Y.Z e a
página da versão (com o Aprova.zip). Quem tem o Aprova baixa sempre o .zip dessa etiqueta: o que
for para a main depois (testes, rascunhos) só chega às pessoas na versão seguinte.

No Android, a versão nova chega pela atualização leve (o app baixa só uns 2 MB) enquanto a base do APK for a mesma.
Se as bibliotecas, as permissões ou o Flet mudaram no pyproject.toml, este programa aumenta o número da base
(aprova/base_celular.json) e quem tem o app recebe o APK inteiro naquela versão.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# .zip fixo da versão (a etiqueta é criada pelo robô publicar.yml quando o número muda na main)
ZIP = "https://github.com/NatanaelSantz/aprova/archive/refs/tags/v{versao}.zip"
BAIXAR = "https://github.com/NatanaelSantz/aprova/releases/latest/download/Aprova.zip"  # README e site


BASE = RAIZ / "aprova" / "base_celular.json"


def impressao_da_base(raiz: Path = RAIZ) -> str:
    """Resumo do que só muda com um APK novo: bibliotecas, Python e a parte do Flet no pyproject.toml, e o Flet do robô."""
    import tomllib

    d = tomllib.loads((raiz / "pyproject.toml").read_text(encoding="utf-8"))
    flet = json.loads(json.dumps(d.get("tool", {}).get("flet", {})))
    flet.get("app", {}).pop("exclude", None)  # tirar um arquivo do pacote não muda a base
    robo = (raiz / ".github" / "workflows" / "celular.yml").read_text(encoding="utf-8")
    partes = {
        "bibliotecas": sorted(d["project"]["dependencies"]),
        "flet": flet,
        "montador": sorted(set(re.findall(r'flet\[cli\]==([\d.]+)', robo))),
    }
    return hashlib.sha256(json.dumps(partes, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def conferir_base() -> tuple[int, bool]:
    """(número da base, mudou agora?). Aumenta o número quando a impressão mudou."""
    try:
        antes = json.loads(BASE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        antes = {}
    try:
        impressao = impressao_da_base()
    except OSError:  # pasta do Aprova sem os arquivos do celular (o .zip que as pessoas baixam)
        return int(antes.get("base") or 0), False
    if antes.get("impressao") == impressao:
        return int(antes["base"]), False
    base = int(antes.get("base") or 0) + 1
    BASE.write_text(json.dumps({"base": base, "impressao": impressao}) + "\n", encoding="utf-8")
    return base, True


def main(argv: list[str]) -> int:
    obrigatoria = "--obrigatoria-celular" in argv
    argv = [a for a in argv if a != "--obrigatoria-celular"]
    if len(argv) < 2 or not re.fullmatch(r"\d+\.\d+\.\d+", argv[1]):
        print(__doc__)
        return 1
    versao, notas = argv[1], [n.strip() for n in argv[2:] if n.strip()]
    init = RAIZ / "aprova" / "__init__.py"
    texto = init.read_text(encoding="utf-8")
    atual = re.search(r'__version__\s*=\s*"([^"]+)"', texto).group(1)
    if tuple(map(int, versao.split("."))) <= tuple(int(x) for x in re.findall(r"\d+", atual)[:3]):
        print(f"A versão nova ({versao}) precisa ser maior que a atual ({atual}).")
        return 1
    init.write_text(re.sub(r'__version__\s*=\s*"[^"]+"', f'__version__ = "{versao}"', texto), encoding="utf-8")
    projeto = RAIZ / "pyproject.toml"  # versão do app do celular (flet build)
    if projeto.exists():
        conteudo = projeto.read_text(encoding="utf-8")
        projeto.write_text(re.sub(r'(?m)^version\s*=\s*"[^"]+"', f'version = "{versao}"', conteudo, count=1), encoding="utf-8")
    base, base_nova = conferir_base()
    dados = {
        "versao": versao,
        "data": datetime.date.today().strftime("%d/%m/%Y"),
        "notas": notas or ["Melhorias e correções."],
        "zip": ZIP.format(versao=versao),
        "base_celular": base,
    }
    arquivo = RAIZ / "docs" / "versao.json"
    try:
        antes = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        antes = {}
    minima = antes.get("celular_minima") or ""
    if obrigatoria:
        minima = versao
    if minima:
        dados["celular_minima"] = minima  # a marca de obrigatória continua valendo nas versões seguintes
    if antes.get("destaque"):
        dados["destaque"] = antes["destaque"]  # a novidade do site (aviso no app) continua até trocar ou vencer
    (RAIZ / "docs" / "versao.json").write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Pronto: {atual} -> {versao}. Agora envie para o GitHub:")
    print("  Celular: " + (f"APK inteiro (a base mudou, agora é a {base})." if base_nova else "atualização leve, uns 2 MB (a base é a mesma)."))
    print(f'  git commit -am "Versão {versao}" && git push')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
