"""Launcher do Pulse empacotado (SPEC-12).

Ponto de entrada do executável gerado pelo PyInstaller (``pulse.spec``).
Também pode ser executado a partir do código-fonte::

    python -m app.launcher [--port 8000] [--no-browser]

O que o launcher faz, nesta ordem:

1. Prepara o diretório de dados do usuário (``app.paths``) e migra dados
   de uma instalação anterior por código, sem apagar nada.
2. Gera o ``.env`` com segredos aleatórios no primeiro boot, quando ele
   ainda não existe (nunca há segredo padrão fixo no código).
3. Escolhe uma porta livre em ``127.0.0.1`` (o servidor só escuta local).
4. Sobe o uvicorn com o ``app.py`` existente, aguarda o endpoint de
   saúde (``/health``) e abre a interface no navegador padrão.
5. Mostra uma janela de status (quando há tela) com "Abrir / Parar" para
   o usuário saber que o programa está vivo e conseguir pará-lo sem
   procurar o processo no gerenciador de tarefas. Sem tela (CI, servidor
   sem display), roda em modo console e para com Ctrl+C.
"""

import argparse
import base64
import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

from app import paths

APP_DISPLAY_NAME = "Pulse"


def ensure_env_file() -> str:
    """Garante o ``.env`` do usuário com segredos aleatórios.

    No primeiro boot o arquivo não existe: ele é criado com
    ``JWT_SECRET_KEY`` e ``ENCRYPTION_KEY`` gerados na hora. Os segredos
    nunca saem da máquina do usuário e nunca são exibidos.
    """
    env_path = paths.env_file()
    os.makedirs(os.path.dirname(env_path), exist_ok=True)
    if not os.path.isfile(env_path):
        jwt_secret = secrets.token_hex(32)
        fernet_key = base64.urlsafe_b64encode(os.urandom(32)).decode()
        with open(env_path, "w", encoding="utf-8") as f:
            f.write("# Pulse — segredos gerados no primeiro boot. Não compartilhe.\n")
            f.write(f"JWT_SECRET_KEY={jwt_secret}\n")
            f.write(f"ENCRYPTION_KEY={fernet_key}\n")
    return env_path


def prepare_environment() -> dict:
    """Prepara o ambiente do app empacotado e retorna as variáveis usadas."""
    os.makedirs(paths.data_dir(), exist_ok=True)
    os.makedirs(paths.uploads_dir(), exist_ok=True)
    migrated = paths.migrate_legacy_data()
    env_path = ensure_env_file()
    os.environ["PULSE_PACKAGED"] = "1"
    os.environ["PULSE_ENV_FILE"] = env_path
    os.environ["PULSE_DATA_DIR"] = paths.data_dir()
    os.environ["PULSE_ENV"] = "production"
    os.environ.setdefault("HOST", "127.0.0.1")
    return {"env_file": env_path, "data_dir": paths.data_dir(), "migrated": migrated}


def pick_free_port(host: str = "127.0.0.1") -> int:
    """Escolhe uma porta livre no loopback (o servidor nunca escuta em
    ``0.0.0.0`` no modo empacotado)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def wait_for_health(url: str, timeout: float = 30.0) -> bool:
    """Aguarda o endpoint de saúde responder 200 (até ``timeout`` s)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def _load_app():
    """Carrega o app FastAPI do ``app.py`` da raiz do projeto.

    O app vive no arquivo ``app.py`` (não no pacote ``app/``) — no bundle
    ele vai como dado (ver ``pulse.spec``) e é carregado por importlib,
    com o nome ``pulse_app_main`` para não colidir com o pacote ``app``.
    """
    import importlib.util

    app_py = paths.resource_path("app.py")
    spec = importlib.util.spec_from_file_location("pulse_app_main", app_py)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Não foi possível carregar o app em {app_py}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["pulse_app_main"] = module
    spec.loader.exec_module(module)
    return module.app


class PulseServer(threading.Thread):
    """Servidor uvicorn em thread, para o launcher poder mostrar status."""

    def __init__(self, host: str, port: int):
        super().__init__(daemon=True)
        self.host = host
        self.port = port
        self.server = None
        self.error = None

    def run(self) -> None:
        try:
            import uvicorn

            config = uvicorn.Config(_load_app(), host=self.host, port=self.port, log_level="info")
            self.server = uvicorn.Server(config)
            self.server.run()
        except Exception as exc:  # noqa: BLE001 - reportado ao launcher
            self.error = exc

    def stop(self) -> None:
        if self.server is not None:
            self.server.should_exit = True


def _status_window(url: str, server: PulseServer) -> None:
    """Janela de status (Tkinter, stdlib). Sem display, não é usada."""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(APP_DISPLAY_NAME)
    root.resizable(False, False)
    ttk.Label(root, text=f"{APP_DISPLAY_NAME} está rodando").pack(padx=24, pady=(16, 4))
    ttk.Label(root, text=url).pack(padx=24, pady=4)
    ttk.Label(
        root,
        text="Feche esta janela para parar o Pulse.",
        wraplength=320,
    ).pack(padx=24, pady=4)
    buttons = ttk.Frame(root)
    buttons.pack(padx=24, pady=(8, 16))
    ttk.Button(buttons, text="Abrir no navegador", command=lambda: webbrowser.open(url)).pack(side="left", padx=4)
    ttk.Button(
        buttons,
        text="Parar",
        command=lambda: (server.stop(), root.destroy()),
    ).pack(side="left", padx=4)
    root.protocol("WM_DELETE_WINDOW", lambda: (server.stop(), root.destroy()))
    root.mainloop()


def run(host: str = "127.0.0.1", port: int = 0, open_browser: bool = True) -> int:
    """Sobe o Pulse empacotado e bloqueia até ele ser parado."""
    # Saída por linha mesmo quando o stdout é um pipe: o binário
    # congelado tampona a saída por padrão e o smoke test / quem chama
    # o launcher nunca veria a URL.
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass
    env = prepare_environment()
    if port == 0:
        port = int(os.getenv("PORT", "0") or 0) or pick_free_port(host)
    os.environ["HOST"] = host
    os.environ["PORT"] = str(port)

    # O app monta "/static" com caminho relativo: o cwd precisa ser a
    # raiz do bundle (ou do repo, em modo código-fonte).
    bundle_dir = paths.bundle_dir()
    if os.path.isdir(bundle_dir):
        os.chdir(bundle_dir)

    print(f"[Pulse] Dados do usuário em: {env['data_dir']}")
    for path in env["migrated"]:
        print(f"[Pulse] Dados migrados para o diretório de dados: {path}")

    server = PulseServer(host, port)
    server.start()
    url = f"http://{host}:{port}"
    health_url = f"{url}/health"
    # Arranque a frio no Windows é lento (o bundle onedir tem centenas
    # de arquivos e o antivírus escaneia cada um na primeira execução):
    # 30 s não bastavam e o app desistia antes de subir. 120 s cobre o
    # arranque a frio sem mudar nada quando o arranque é rápido.
    print("[Pulse] Aguardando o servidor subir...")
    if not wait_for_health(health_url, timeout=120.0):
        print("[Pulse] ERRO: o servidor não respondeu em /health em 120 s.", file=sys.stderr)
        if server.error is not None:
            print(f"[Pulse] Causa: {server.error}", file=sys.stderr)
        elif not server.is_alive():
            print("[Pulse] Causa: a thread do servidor parou sem erro registrado.", file=sys.stderr)
        server.stop()
        return 1

    print(f"[Pulse] Rodando em {url}")
    if open_browser:
        webbrowser.open(url)

    try:
        _status_window(url, server)
    except Exception:
        # Sem display (CI, servidor, SSH): modo console.
        print("[Pulse] Sem janela de status (sem display). Ctrl+C para parar.")
        try:
            while server.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n[Pulse] Parando...")
    server.stop()
    server.join(timeout=10)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Pulse — launcher do app empacotado.")
    parser.add_argument("--port", type=int, default=0, help="Porta local (0 = livre).")
    parser.add_argument("--no-browser", action="store_true", help="Não abrir o navegador.")
    args = parser.parse_args(argv)
    return run(port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())
