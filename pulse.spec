# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec do Pulse (SPEC-12).

Gera o bundle ``--onedir``: o executável ``Pulse`` + pastas de suporte.
O bundle inclui o interpretador Python, o backend FastAPI/uvicorn, os
templates Jinja2, os arquivos estáticos e o launcher (``app.launcher``).

Uso (a partir da raiz do repo):

    pip install pyinstaller==6.22.0
    pyinstaller pulse.spec

Saída: ``dist/Pulse/`` (executável ``Pulse`` + ``_internal/``).
Os dados do usuário NÃO vão para o bundle: banco, uploads e ``.env``
vivem no diretório de dados do SO (ou em ``data/`` no modo portátil).
"""

import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# A raiz do repo precisa estar no sys.path ANTES de collect_submodules:
# sem ela, o pacote app/ não é encontrado e o bundle sai sem app.database,
# app.routes etc. — o app empacotado quebrava no Windows com
# "No module named 'app.database'". O console script `pyinstaller` não
# põe o diretório atual no sys.path (só `python -m PyInstaller` põe),
# por isso o caminho é adicionado aqui, explicitamente. `SPEC` é o caminho
# absoluto deste arquivo, fornecido pelo PyInstaller ao executar o spec.
_SPEC_DIR = os.path.dirname(os.path.abspath(SPEC))
if _SPEC_DIR not in sys.path:
    sys.path.insert(0, _SPEC_DIR)

block_cipher = None

datas = [
    ("static", "static"),
    ("templates", "templates"),
    (".env.example", "."),
    # O app FastAPI vive no pulse_app.py da raiz: ele vai
    # como dado e é carregado pelo launcher via importlib (ver
    # app/launcher.py::_load_app). Sem ele o bundle não sobe.
    ("pulse_app.py", "."),
]

# Imports dinâmicos que o PyInstaller não enxerga sozinho (LangChain,
# drivers de rede, SQLAlchemy, Jinja2). A lista é enxuta de propósito:
# cada entrada aqui foi necessária num build real.
hiddenimports = [
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "fastapi",
    "fastapi.staticfiles",
    "starlette",
    "starlette.staticfiles",
    "starlette.middleware.errors",
    "starlette.middleware.cors",
    "starlette.middleware.gzip",
    "aiofiles",
    "anyio",
    "anyio._backends._asyncio",
    "sqlalchemy",
    "sqlalchemy.dialects.sqlite",
    "jinja2",
    "jinja2.ext",
    "multipart",
    "email_validator",
    "atproto",
    "tweepy",
    "ollama",
    "psutil",
    "apscheduler",
    "apscheduler.triggers.interval",
    "apscheduler.triggers.cron",
    "langchain",
    "langchain_core",
    "langchain_google_genai",
    "langchain_openai",
    "pydantic",
    "pydantic.deprecated",
]
# Submódulos de fastapi/starlette resolvidos em tempo de execução
# (ex.: fastapi.staticfiles) — coletados por nome, não por import estático.
hiddenimports += collect_submodules("fastapi")
hiddenimports += collect_submodules("starlette")
# Todo o pacote app/ precisa estar no bundle: o pulse_app.py da raiz (carregado
# via importlib pelo launcher) importa app.database, app.routes etc., e
# esses imports não são visíveis na análise estática do launcher.
hiddenimports += collect_submodules("app")

excludes = ["tkinter.test", "test", "tests"]
if sys.platform == "win32":
    hiddenimports += ["webview.platforms.winforms", "webview.platforms.edgechromium", "pystray._win32"]
    datas += collect_data_files("webview", subdir="lib")
else:
    # O módulo é importável sem GUI para testes, mas os backends desktop
    # opcionais não fazem parte dos bundles de macOS e Linux.
    excludes += ["webview", "pystray"]

a = Analysis(
    ["app/launcher.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Pulse",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="static/img/favicon.ico" if os.path.exists("static/img/favicon.ico") else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Pulse",
)
