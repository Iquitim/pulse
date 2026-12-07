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


def test_default_mode_and_port_by_platform(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    assert launcher._launch_mode(None) == "desktop"
    assert launcher._launch_port(None, "desktop") == 8765
    assert launcher._launch_port(0, "desktop") == 0
    assert launcher._launch_mode("headless") == "headless"
    assert launcher._launch_port(None, "headless") == 0
    monkeypatch.setattr(sys, "platform", "linux")
    assert launcher._launch_mode(None) == "browser"
    assert launcher._launch_port(None, "browser") == 0


def test_loopback_socket_reserves_port_until_uvicorn_owns_it():
    with launcher._bind_loopback(0) as listener:
        host, port = listener.getsockname()
        assert host == "127.0.0.1"
        assert port > 0
        import pytest

        with pytest.raises(OSError):
            launcher._bind_loopback(port)


def test_native_mode_does_not_open_browser_and_stops_server_after_ui(monkeypatch, tmp_path):
    from unittest.mock import Mock

    from app import windows_desktop

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(paths, "bundle_dir", lambda: str(tmp_path))
    monkeypatch.setattr(paths, "db_path", lambda: str(tmp_path / "pulse.db"))
    monkeypatch.setattr(launcher, "prepare_environment", lambda: {"data_dir": str(tmp_path), "migrated": []})
    monkeypatch.setattr(launcher, "wait_for_health", lambda *args, **kwargs: True)
    server = Mock()
    monkeypatch.setattr(launcher, "PulseServer", lambda _listener: server)
    browser = Mock()
    monkeypatch.setattr(launcher.webbrowser, "open", browser)
    show = Mock()
    monkeypatch.setattr(windows_desktop, "run_desktop", show)

    assert launcher.run(port=0, mode="desktop") == 0
    assert show.call_args.args[0].startswith("http://127.0.0.1:")
    assert show.call_args.kwargs == {"first_boot": True}
    browser.assert_not_called()
    server.start.assert_called_once()
    server.stop.assert_called_once()
    server.join.assert_called_once_with(timeout=10)
