"""Monta o que o teste no Android precisa (usado pelo robô teste-android.yml).

    python tests/android/montar.py SAIDA

- velho.apk: o Aprova deste código, com a versão 90.0.0 e o endereço de atualização apontando para o computador do teste;
- Aprova-android.apk: a versão 92.0.0, de outra base (precisa do APK inteiro);
- leve-90.0.1.zip e leve-90.0.4.zip: atualizações leves que funcionam;
- leve-90.0.2.zip: quebra ao carregar; leve-90.0.3.zip: carrega, mas quebra ao montar a primeira tela.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SITE = "http://10.0.2.2:8123"  # é assim que o emulador enxerga o computador
FORA = {".git", "build", ".venv", "docs", "tests", "supabase", "__pycache__", ".pytest_cache", ".github"}


def trocar(arq: Path, padrao: str, novo: str) -> None:
    texto = arq.read_text(encoding="utf-8")
    mudado, n = re.subn(padrao, lambda m: novo, texto, count=1, flags=re.M)
    assert n == 1, f"não achei {padrao} em {arq.name}"
    arq.write_text(mudado, encoding="utf-8")


def versao(pasta: Path, numero: str, base: int) -> None:
    trocar(pasta / "aprova" / "__init__.py", r'^__version__ = "[^"]+"', f'__version__ = "{numero}"')
    trocar(pasta / "pyproject.toml", r'^version = "[^"]+"', f'version = "{numero}"')
    (pasta / "aprova" / "base_celular.json").write_text(json.dumps({"base": base}), encoding="utf-8")


def apk(pasta: Path, numero: str, construcao: int, destino: Path) -> None:
    comando = ["flet", "build", "apk", "--yes", "--no-rich-output", "--skip-flutter-doctor", "--cleanup-packages",
               "--arch", "x86_64", "--build-version", numero, "--build-number", str(construcao), "-v"]
    for tentativa in (1, 2, 3):  # às vezes um download do Android vem quebrado: tenta de novo
        if subprocess.run(comando, cwd=pasta).returncode == 0:
            break
        print(f"::warning::a montagem {numero} falhou (tentativa {tentativa} de 3)", flush=True)
    else:
        raise SystemExit(1)
    feitos = sorted((pasta / "build" / "apk").glob("*.apk"), key=lambda p: -p.stat().st_size)
    print("montados:", [(p.name, p.stat().st_size) for p in feitos], flush=True)
    shutil.copy(feitos[0], destino)


def leve(pasta: Path, destino: Path) -> None:
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for arq in sorted(pasta.rglob("*")):
            rel = arq.relative_to(pasta)
            if arq.is_file() and not FORA & set(rel.parts):
                z.write(arq, f"aprova-x/{rel.as_posix()}")


def main() -> None:
    saida = Path(sys.argv[1]).resolve()
    saida.mkdir(parents=True, exist_ok=True)
    pasta = saida.parent / "montagem"
    shutil.rmtree(pasta, ignore_errors=True)
    shutil.copytree(RAIZ, pasta, ignore=lambda d, nomes: [n for n in nomes if n in FORA or Path(d, n).resolve() in (saida, pasta)])
    trocar(pasta / "aprova" / "atualizar.py", r'^URL_VERSAO = .*$', f'URL_VERSAO = "{SITE}/versao.json"')
    trocar(pasta / "aprova" / "atualizar.py", r'^ZIP_PERMITIDO = .*$', f'ZIP_PERMITIDO = re.compile(r"^{re.escape(SITE)}/")')
    trocar(pasta / "aprova" / "ui" / "atualizacao.py", r'^APK = .*$', f'APK = "{SITE}/{{arquivo}}?v={{versao}}"')

    versao(pasta, "90.0.1", 1)
    leve(pasta, saida / "leve-90.0.1.zip")
    versao(pasta, "90.0.2", 1)
    app = pasta / "aprova" / "ui" / "app.py"
    inteiro = app.read_text(encoding="utf-8")
    trocar(app, r"^class App\b.*:$", 'raise RuntimeError("versão quebrada de propósito")\n\n\nclass App:')
    leve(pasta, saida / "leve-90.0.2.zip")
    app.write_text(inteiro, encoding="utf-8")
    versao(pasta, "90.0.3", 1)
    trocar(app, r"^    def iniciar\(self\).*:$", '    def iniciar(self):\n        raise RuntimeError("não monta de propósito")\n\n    def iniciar_de_verdade(self):')
    leve(pasta, saida / "leve-90.0.3.zip")
    app.write_text(inteiro, encoding="utf-8")
    versao(pasta, "90.0.4", 1)
    leve(pasta, saida / "leve-90.0.4.zip")

    versao(pasta, "90.0.0", 1)
    apk(pasta, "90.0.0", 1, saida / "velho.apk")
    versao(pasta, "92.0.0", 2)
    apk(pasta, "92.0.0", 2, saida / "Aprova-android.apk")


if __name__ == "__main__":
    main()
