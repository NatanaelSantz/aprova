"""Conversa com o Android: reabrir o app, instalar o APK baixado e saber se a internet é a do chip.

Usa o pyjnius (só existe no APK). Fora do Android, ou se algo falhar, cada função devolve False/None e quem
chamou segue pelo caminho antigo (abrir o endereço no navegador ou pedir para reabrir o app).
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from urllib.parse import quote

from . import config, plataforma

TIPO_APK = "application/vnd.android.package-archive"


def _classe(nome: str):
    from jnius import autoclass

    return autoclass(nome)


def _atividade():
    """A tela do Aprova para o Android (o Flet guarda nesta classe)."""
    return _classe(os.environ.get("MAIN_ACTIVITY_HOST_CLASS_NAME") or "com.flet.serious_python_android.PythonActivity").mActivity


def disponivel() -> bool:
    if not plataforma.ANDROID:
        return False
    try:
        return _atividade() is not None
    except Exception as e:  # noqa: BLE001
        config.registrar(f"android: sem acesso ao sistema ({e!r})")
        return False


def reiniciar() -> bool:
    """Fecha o Aprova e abre de novo, já com a versão nova. Só volta (False) se não deu certo."""
    if not plataforma.ANDROID:
        return False
    try:
        tela = _atividade()
        pacote = tela.getPackageName()
        abrir = tela.getPackageManager().getLaunchIntentForPackage(pacote)
        novo = _classe("android.content.Intent").makeRestartActivityTask(abrir.getComponent())
        novo.setPackage(pacote)
        tela.startActivity(novo)
    except Exception as e:  # noqa: BLE001
        config.registrar(f"android: não reiniciou ({e!r})")
        return False
    # o Android já anotou que tem que abrir o app; este processo sai, e o novo começa com os arquivos novos
    time.sleep(0.05)
    os._exit(0)


def endereco_do_arquivo(arquivo: Path, pastas: dict[str, str], pacote: str) -> str:
    """Endereço content:// de um arquivo do app, para o instalador do Android poder ler (FileProvider do Flet)."""
    caminho = os.path.realpath(arquivo)
    for nome, pasta in pastas.items():
        raiz = os.path.realpath(pasta)
        if caminho.startswith(raiz + os.sep):
            return f"content://{pacote}.provider/{nome}/{quote(os.path.relpath(caminho, raiz).replace(os.sep, '/'))}"
    raise ValueError("o arquivo está fora das pastas do app")


def instalar(arquivo: Path) -> bool:
    """Abre a tela "Atualizar este app?" do Android com o APK que o Aprova baixou."""
    if not plataforma.ANDROID:
        return False
    try:
        tela = _atividade()
        pastas = {"cache": tela.getCacheDir().getAbsolutePath(), "files": tela.getFilesDir().getAbsolutePath()}
        endereco = endereco_do_arquivo(arquivo, pastas, tela.getPackageName())
        Intent = _classe("android.content.Intent")
        abrir = Intent(Intent.ACTION_VIEW)
        abrir.setDataAndType(_classe("android.net.Uri").parse(endereco), TIPO_APK)
        # CLEAR_TASK: sem ele, uma segunda tentativa só traz de volta a tela de permissão que ficou aberta
        abrir.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK)
        tela.startActivity(abrir)
        return True
    except Exception as e:  # noqa: BLE001
        config.registrar(f"android: não abriu o instalador ({e!r})")
        return False


def internet_do_chip() -> bool | None:
    """Está nos dados móveis (ou num Wi-Fi com limite)? None = não deu para saber."""
    if not plataforma.ANDROID:
        return None
    try:
        rede = _atividade().getSystemService("connectivity")
        # o getSystemService devolve um Object: o pyjnius precisa saber que é o ConnectivityManager
        from jnius import cast

        return bool(cast("android.net.ConnectivityManager", rede).isActiveNetworkMetered())
    except Exception:  # noqa: BLE001
        return None


def pasta_apk() -> Path:
    """Onde o APK baixado fica até ser instalado: a pasta temporária do app (não entra no backup do Google)."""
    base = os.environ.get("FLET_APP_STORAGE_CACHE")
    return (Path(base) if base else config.CACHE_DIR) / "atualizacao"
