"""Ponto de partida do Aprova no celular (é o que o APK abre; no computador, quem abre é o main.py).

No Android, o Aprova baixa sozinho só a parte dele que mudou (uns 2 MB, a "atualização leve") em vez do APK
inteiro. Este arquivo escolhe, antes de tudo, qual Aprova abrir: o que veio no APK ou o que foi baixado depois.
Se o baixado não abrir, volta para o anterior. As regras estão em aprova/atualizar.py (escolher_leve).

Este arquivo vem sempre do APK, nunca de uma atualização leve: por isso ele é curto e usa só o Python puro.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys
import time
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def _do_apk(nome: str):
    """Um módulo do Aprova que veio no APK, carregado à parte (o app que vai abrir pode ser outra versão)."""
    for arquivo in (RAIZ / "aprova" / f"{nome}.pyc", RAIZ / "aprova" / f"{nome}.py"):  # o Flet manda só o .pyc
        if arquivo.exists():
            spec = importlib.util.spec_from_file_location(f"aprova_apk_{nome.strip('_')}", arquivo)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
            return modulo
    raise ImportError(nome)


def _anotar(dados: Path, texto: str) -> None:
    try:
        dados.mkdir(parents=True, exist_ok=True)
        with (dados / "aprova.log").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {texto}\n")
    except OSError:
        pass


def _abrir(raiz: Path) -> None:
    sys.path[:] = [str(raiz)] + [p for p in sys.path if p != str(raiz)]
    importlib.invalidate_caches()
    import main

    main.run()


def _esquecer() -> None:
    """Tira da memória o Aprova que não abriu, para carregar o outro do zero."""
    for nome in [n for n in sys.modules if n in ("main", "aprova") or n.startswith("aprova.")]:
        del sys.modules[nome]


def iniciar() -> None:
    dados = Path(os.environ.get("FLET_APP_STORAGE_DATA") or ".") / "aprova"
    if os.environ.get("FLET_PLATFORM") != "android":  # no iPhone as atualizações vêm pela loja
        _abrir(RAIZ)
        return
    try:
        atualizar = _do_apk("atualizar")
        versao_apk = _do_apk("__init__").__version__
        os.environ["APROVA_BASE_CELULAR"] = str(atualizar.base_da_pasta(RAIZ))
        raiz = atualizar.escolher_leve(RAIZ, dados, versao_apk)
    except Exception:  # noqa: BLE001 - na dúvida, o Aprova que veio no APK
        _anotar(dados, "atualização leve: falhou ao escolher a versão\n" + traceback.format_exc())
        _abrir(RAIZ)
        return
    try:
        _abrir(raiz)
    except Exception:
        # só desconfia da versão nova se ela ainda não tinha aberto nenhuma vez
        if raiz == RAIZ or not atualizar.em_teste(dados):
            raise
        _anotar(dados, f"atualização leve: a versão {raiz.name} não abriu; voltando\n" + traceback.format_exc())
        atualizar.recuar_leve(dados)
        _esquecer()
        _abrir(atualizar.escolher_leve(RAIZ, dados, versao_apk))


if __name__ == "__main__":
    iniciar()
