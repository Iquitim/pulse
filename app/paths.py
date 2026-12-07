"""Caminhos de dados e recursos do Pulse (SPEC-12).

Resolve onde vivem os dados do usuário (banco, uploads, ``.env``) e onde
estão os recursos embutidos (templates, arquivos estáticos), tanto no modo
desenvolvimento (código-fonte) quanto no modo empacotado (PyInstaller).

Regras (SPEC-12, item 3):

- Instalado: os dados vivem no diretório de dados do SO e **nunca** dentro
  do pacote — atualizar o programa substitui só o pacote.
- Portátil: os dados vivem numa pasta ``data/`` ao lado do executável, para
  o usuário levar app + dados juntos (ex.: pendrive).
- Desenvolvimento: comportamento idêntico ao de antes (tudo na raiz do
  repositório), para não quebrar nenhum fluxo existente.

O modo portátil é detectado por um destes sinais, nesta ordem:

1. Variável de ambiente ``PULSE_PORTABLE=1``.
2. Arquivo ``portable`` (vazio) ao lado do executável / na raiz do repo.
3. Pasta ``data/`` já existente ao lado do executável (legado).
"""

import os
import shutil
import sys

APP_NAME = "Pulse"


def is_packaged() -> bool:
    """True quando o app roda a partir do bundle PyInstaller ou com
    ``PULSE_PACKAGED=1`` (útil para testar o comportamento empacotado
    sem construir o pacote)."""
    return bool(getattr(sys, "frozen", False)) or os.getenv("PULSE_PACKAGED") == "1"


def is_portable() -> bool:
    """True quando o app roda em modo portátil (dados ao lado do app)."""
    if os.getenv("PULSE_PORTABLE") == "1":
        return True
    bundle_dir = _bundle_dir()
    if os.path.isfile(os.path.join(bundle_dir, "portable")):
        return True
    return os.path.isdir(os.path.join(bundle_dir, "data"))


def bundle_dir() -> str:
    """Diretório do executável empacotado (ou a raiz do repo, em dev)."""
    return _bundle_dir()


def _bundle_dir() -> str:
    """Diretório do executável empacotado (ou a raiz do repo, em dev)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _os_data_dir() -> str:
    """Diretório de dados do usuário, por SO (padrão de cada sistema)."""
    if sys.platform == "win32":
        base = os.getenv("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
        return os.path.join(base, APP_NAME)
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~/Library/Application Support"), APP_NAME)
    xdg = os.getenv("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(xdg, "pulse")


def data_dir() -> str:
    """Diretório onde vivem banco, uploads e ``.env`` do usuário."""
    if is_portable():
        return os.path.join(_bundle_dir(), "data")
    if is_packaged():
        return _os_data_dir()
    return _bundle_dir()


def db_path() -> str:
    """Caminho do banco SQLite do usuário."""
    return os.path.join(data_dir(), "pulse.db")


def uploads_dir() -> str:
    """Diretório raiz dos uploads do usuário."""
    return os.path.join(data_dir(), "uploads")


def env_file() -> str:
    """Caminho do ``.env`` do usuário (segredos gerados no primeiro boot)."""
    return os.path.join(data_dir(), ".env")


def resource_path(relative: str) -> str:
    """Caminho de um recurso embutido (ex.: ``static``, ``templates``).

    No bundle PyInstaller (onedir), os dados ficam ao lado do executável;
    em modo onefile, no diretório temporário ``sys._MEIPASS``.
    """
    base = getattr(sys, "_MEIPASS", None) or _bundle_dir()
    return os.path.join(base, relative)


def app_root() -> str:
    """Raiz dos arquivos que acompanham o usuário (``posts/``, ``bin/``,
    ``logs/``, ``models/``). No modo empacotado é o diretório de dados
    (fora do pacote); em dev, a raiz do repo — como antes."""
    return data_dir() if is_packaged() else _bundle_dir()


def storage_path(relative: str) -> str:
    """Resolve um caminho relativo armazenado no banco (ex.:
    ``uploads/user_1/abc.png``) para o disco. No modo empacotado os
    uploads vivem no diretório de dados; em dev, na raiz do repo."""
    base = data_dir() if is_packaged() else _bundle_dir()
    return os.path.join(base, relative)


def migrate_legacy_data() -> list:
    """Move dados de uma instalação antiga (por código) para o diretório
    de dados atual, sem apagar nada.

    Migra ``pulse.db`` e a pasta ``uploads/`` que estejam na raiz do repo
    (ou ao lado do executável) para o diretório de dados, quando o destino
    ainda não existir. Retorna a lista de caminhos migrados.
    """
    migrated = []
    if not is_packaged():
        return migrated
    legacy_root = _bundle_dir()
    target = data_dir()
    os.makedirs(target, exist_ok=True)
    for name in ("pulse.db",):
        src = os.path.join(legacy_root, name)
        dst = os.path.join(target, name)
        if os.path.isfile(src) and not os.path.exists(dst):
            shutil.move(src, dst)
            migrated.append(dst)
    src_uploads = os.path.join(legacy_root, "uploads")
    dst_uploads = os.path.join(target, "uploads")
    if os.path.isdir(src_uploads) and not os.path.exists(dst_uploads):
        shutil.move(src_uploads, dst_uploads)
        migrated.append(dst_uploads)
    return migrated
