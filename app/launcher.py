"""Launcher do Pulse empacotado (SPEC-12).

Ponto de entrada do executável gerado pelo PyInstaller (``pulse.spec``).
Também pode ser executado a partir do código-fonte::

    python -m app.launcher [--port 8765] [--browser | --no-browser]

O que o launcher faz, nesta ordem:

1. Prepara o diretório de dados do usuário (``app.paths``) e migra dados
   de uma instalação anterior por código, sem apagar nada.
2. Gera o ``.env`` com segredos aleatórios no primeiro boot, quando ele
   ainda não existe (nunca há segredo padrão fixo no código).
3. Escolhe uma porta livre em ``127.0.0.1`` (o servidor só escuta local).
4. Sobe o FastAPI em loopback e aguarda o endpoint de saúde.
5. No Windows, abre a interface em uma janela própria, mantendo o servidor
   ativo na bandeja ao fechar. Em outros sistemas, preserva o modo navegador.
   Com --no-browser, roda apenas o servidor local.
"""

import argparse
import base64
import os
import secrets
import socket
import sys
import threading
import time
import http.client
from urllib.parse import urlsplit
import webbrowser

from app import paths

APP_DISPLAY_NAME = "Pulse"
WINDOWS_DESKTOP_PORT = 8765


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
    endpoint = urlsplit(url)
    if endpoint.scheme != "http" or endpoint.hostname != "127.0.0.1":
        return False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        # Em um executável congelado ou numa rede com proxy corporativo,
        # a sonda deve ir direto à nossa porta local, sem proxy nem redirect.
        connection = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=2)
        try:
            connection.request("GET", endpoint.path or "/health")
            if connection.getresponse().status == 200:
                return True
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(0.5)
    return False


def _load_app():
    """Carrega o app FastAPI do ``pulse_app.py`` da raiz do projeto.

    O app vive no arquivo ``pulse_app.py`` — no bundle
    ele vai como dado (ver ``pulse.spec``) e é carregado por importlib,
    com o nome ``pulse_app_main`` para não colidir com o pacote ``app``.
    """
    import importlib.util

    app_py = paths.resource_path("pulse_app.py")
    spec = importlib.util.spec_from_file_location("pulse_app_main", app_py)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Não foi possível carregar o app em {app_py}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["pulse_app_main"] = module
    spec.loader.exec_module(module)
    return module.app


class PulseServer(threading.Thread):
    """Servidor uvicorn em thread, para o launcher poder mostrar status."""

    def __init__(self, listener: socket.socket):
        super().__init__(daemon=True)
        self.listener = listener
        self.server = None
        self.error = None

    def run(self) -> None:
        try:
            import uvicorn

            config = uvicorn.Config(_load_app(), log_level="info")
            self.server = uvicorn.Server(config)
            self.server.run(sockets=[self.listener])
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


def _bind_loopback(port: int) -> socket.socket:
    """Reserva a porta antes do boot e passa o mesmo socket ao uvicorn."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", port))
        listener.listen(128)
    except BaseException:
        listener.close()
        raise
    return listener


def _launch_mode(mode):
    if mode is not None:
        return mode
    return "desktop" if sys.platform == "win32" else "browser"


def _launch_port(port, mode):
    if port is not None:
        return port  # 0 pede uma porta efêmera explicitamente.
    from_environment = int(os.getenv("PORT", "0") or 0)
    return from_environment or (WINDOWS_DESKTOP_PORT if sys.platform == "win32" and mode != "headless" else 0)


def _run_headless(server):
    try:
        while server.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[Pulse] Parando...")


def run(port=None, mode=None) -> int:
    """Start Pulse, or bring back the existing window for the same profile."""
    mode = _launch_mode(mode)
    requested_port = _launch_port(port, mode)
    if mode != "desktop" or sys.platform != "win32" or not requested_port:
        return _run(requested_port, mode)

    from app.windows_activation import ActivationEvent

    activation = ActivationEvent(paths.data_dir(), requested_port)
    try:
        if activation.already_running:
            activation.request()
            print("[Pulse] Reabrindo a janela em execução.", flush=True)
            return 0
        return _run(requested_port, mode, activation)
    finally:
        activation.close()


def _run(requested_port, mode, activation=None):
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass

    try:
        listener = _bind_loopback(requested_port)
    except OSError:
        message = (
            f"Não foi possível reservar a porta local {requested_port}. "
            "Se o Pulse já estiver rodando, use o ícone na bandeja para reabrir."
        )
        if mode == "desktop":
            from app.windows_desktop import explain_desktop_error

            explain_desktop_error(message)
        else:
            print(f"[Pulse] {message}", file=sys.stderr)
        return 1

    with listener:
        env = prepare_environment()
        first_boot = not os.path.isfile(paths.db_path())
        actual_port = listener.getsockname()[1]
        os.environ.update(HOST="127.0.0.1", PORT=str(actual_port))
        os.chdir(paths.bundle_dir())
        print(f"[Pulse] Dados do usuário em: {env['data_dir']}")
        for path in env["migrated"]:
            print(f"[Pulse] Dados migrados para o diretório de dados: {path}")

        server = PulseServer(listener)
        server.start()
        url = f"http://127.0.0.1:{actual_port}"
        try:
            print("[Pulse] Aguardando o servidor subir...")
            if not wait_for_health(f"{url}/health", timeout=120.0):
                print("[Pulse] ERRO: o servidor não respondeu em /health em 120 s.", file=sys.stderr)
                if server.error is not None:
                    print(f"[Pulse] Causa: {server.error}", file=sys.stderr)
                return 1
            print(f"[Pulse] Rodando em {url}")

            if mode == "desktop":
                from app.windows_desktop import explain_desktop_error, run_desktop

                try:
                    options = {"activation": activation} if activation is not None else {}
                    run_desktop(url, env["data_dir"], first_boot=first_boot, **options)
                except Exception as exc:
                    print(f"[Pulse] Falha na janela do Windows: {exc}", file=sys.stderr)
                    explain_desktop_error(
                        "Não foi possível abrir a janela do Pulse. Verifique a instalação do "
                        "Microsoft Edge WebView2 Runtime. Para usar o navegador de propósito, "
                        "execute Pulse.exe --browser."
                    )
                    return 1
            elif mode == "browser":
                webbrowser.open(url)
                try:
                    _status_window(url, server)
                except Exception:
                    _run_headless(server)
            else:
                _run_headless(server)
            return 0
        finally:
            server.stop()
            server.join(timeout=10)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Pulse — launcher do app empacotado.")
    parser.add_argument("--port", type=int, help="Porta local; 0 pede uma porta livre.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--browser",
        dest="mode",
        action="store_const",
        const="browser",
        help="Abrir no navegador padrão em vez da janela do Windows.",
    )
    group.add_argument(
        "--no-browser",
        dest="mode",
        action="store_const",
        const="headless",
        help="Iniciar apenas o servidor; não abrir janela nem navegador.",
    )
    args = parser.parse_args(argv)
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("--port precisa estar entre 0 e 65535.")
    return run(port=args.port, mode=args.mode)


if __name__ == "__main__":
    raise SystemExit(main())
