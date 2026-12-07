"""Testes de app.launcher (SPEC-12): porta livre, saúde, .env do 1º boot."""

import http.server
import socket
import sys
import threading

from app import launcher, paths


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_pick_free_port_is_bindable():
    port = launcher.pick_free_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", port))  # não levanta: a porta estava livre


def test_wait_for_health_ok():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')

        def log_message(self, *args):
            pass

    port = _free_port()
    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert launcher.wait_for_health(f"http://127.0.0.1:{port}/health", timeout=5)
    finally:
        server.shutdown()


def test_wait_for_health_timeout():
    port = _free_port()  # nada escutando
    assert not launcher.wait_for_health(f"http://127.0.0.1:{port}/health", timeout=1)


def test_ensure_env_file_creates_secrets(tmp_path, monkeypatch):
    # Fixa a plataforma em "linux": o layout XDG assumido aqui não vale
    # no Windows/macOS, onde o diretório de dados seria o real do usuário.
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PULSE_PACKAGED", "1")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(paths, "_bundle_dir", lambda: str(tmp_path / "bundle"))
    env_path = launcher.ensure_env_file()
    assert env_path.endswith(".env")
    content = open(env_path, encoding="utf-8").read()
    assert "JWT_SECRET_KEY=" in content
    assert "ENCRYPTION_KEY=" in content
    # Segunda chamada não regenera os segredos.
    assert launcher.ensure_env_file() == env_path
    assert open(env_path, encoding="utf-8").read() == content


def test_load_app_returns_fastapi_app():
    """_load_app carrega o pulse_app.py da raiz (não o pacote app/)."""
    app = launcher._load_app()
    assert app.title == "Pulse API"
    routes = {getattr(r, "path", "") for r in app.routes}
    assert "/health" in routes


def test_prepare_environment_sets_vars(tmp_path, monkeypatch):
    # Fixa a plataforma em "linux" (mesmo motivo do teste acima).
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PULSE_PACKAGED", "1")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(paths, "_bundle_dir", lambda: str(tmp_path / "bundle"))
    env = launcher.prepare_environment()
    # "pulse" em minúsculo no Linux, "Pulse" no Windows/macOS.
    assert env["data_dir"].lower().endswith("pulse")
    assert env["env_file"].endswith(".env")
    assert env["migrated"] == []
    import os

    assert os.environ["PULSE_ENV_FILE"] == env["env_file"]
    assert os.environ["PULSE_ENV"] == "production"
