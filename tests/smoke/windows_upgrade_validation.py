"""Run the installed upgrade path on a disposable Windows runner."""

import base64
from contextlib import closing, contextmanager
import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import time

import requests

from windows_desktop import pulse_window, wait_until

ROOT = Path(os.environ["RUNNER_TEMP"])
INSTALL_DIR = Path(os.environ["ProgramFiles"]) / "Pulse Upgrade Validation"
PROFILE = ROOT / "pulse-upgrade-profile"
DATA = PROFILE / "Pulse"
URL = "http://127.0.0.1:8765"
COMMAND = [str(INSTALL_DIR / "Pulse.exe")]
EMAIL = "upgrade-fixture@example.org"
DRAFT = "Rascunho fictício que deve sobreviver à atualização."
PROMPT = "Exemplo fictício: escrever como Silvano, mantendo minhas orientações."
PERSONA = "Persona fictícia para validar a atualização."
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQnRoJAAHGAQROK8QzAAAAAElFTkSuQmCC"
)


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def install(setup):
    result = subprocess.run(
        [str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", f"/DIR={INSTALL_DIR}"],
        check=False, timeout=120,
    )
    assert result.returncode == 0, f"Setup returned {result.returncode}"
    assert (INSTALL_DIR / "Pulse.exe").is_file()


def app_environment():
    env = {k: v for k, v in os.environ.items() if not k.startswith("PULSE_") and k != "DATABASE_URL"}
    return dict(env, APPDATA=str(PROFILE), PYTHONUNBUFFERED="1", ALLOW_PUBLIC_REGISTRATION="True",
                REQUIRE_INVITE_CODE="False")


@contextmanager
def launch(label):
    output = ROOT / ("pulse-upgrade-" + label + ".log")
    try:
        with output.open("wb") as log, subprocess.Popen(
            COMMAND, env=app_environment(), cwd=INSTALL_DIR, stdout=log, stderr=subprocess.STDOUT,
        ) as proc:
            def ready():
                if proc.poll() is not None:
                    raise AssertionError(f"{label}: exited early ({proc.returncode})")
                content = output.read_text(encoding="utf-8", errors="replace")
                return "Interface carregada no WebView2" in content and "Bandeja do Windows pronta" in content

            try:
                wait_until(ready, 135)
                hwnd = wait_until(lambda: pulse_window(proc.pid), 15)
                yield proc, hwnd
            finally:
                if proc.poll() is None:
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=20)
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait(timeout=20)
    finally:
        # Raw boot output can include ephemeral admin credentials. Never upload it.
        for _ in range(12):
            try:
                output.unlink(missing_ok=True)
                break
            except PermissionError:
                # WebView2 may keep the inherited stdout handle briefly after
                # the parent exits. A VM-local log is not an upgrade failure.
                time.sleep(0.25)


def request(http, method, path, **opts):
    result = http.request(method, URL + path, timeout=10, **opts)
    assert result.status_code == 200, f"{method} {path.split('?')[0]}: unexpected HTTP {result.status_code}"
    return result


def main():
    PROFILE.mkdir(exist_ok=False)
    install(ROOT / "Pulse-Setup-1.1.0.exe")
    old_binary = checksum(INSTALL_DIR / "Pulse.exe")
    login = {"email": EMAIL, "password": secrets.token_urlsafe(22)}
    with requests.Session() as http:
        http.trust_env = False
        with launch("v110"):
            assert request(http, "GET", "/health").json()["status"] == "ok"
            request(http, "POST", "/api/auth/register", json=login)
            token = request(http, "POST", "/api/auth/login", json=login).json()["access_token"]
            http.headers["Authorization"] = "Bearer " + token
            media = request(http, "POST", "/api/media/upload", files={"file": ("upgrade-test.png", PNG, "image/png")}).json()
            assert request(http, "GET", media["url"]).content == PNG
        with closing(sqlite3.connect(DATA / "pulse.db")) as db:
            user_id = db.execute("SELECT id FROM users WHERE email=?", (EMAIL,)).fetchone()[0]
            db.execute("UPDATE agent_configs SET system_prompt=?, persona_description=? WHERE user_id=?",
                       (PROMPT, PERSONA, user_id))
            db.execute(
                "INSERT INTO posts_history (user_id,timestamp,status,theme,tone,content,media_id) "
                "VALUES (?,CURRENT_TIMESTAMP,'draft','Upgrade','informativo',?,?)",
                (user_id, DRAFT, media["id"]),
            )
            db.commit()
        env_hash = checksum(DATA / ".env")
        print("UPGRADE PREP PASS: official v1.1.0 installed; synthetic profile, image and draft prepared")

        install(Path.cwd() / "Pulse-Setup-1.1.1-test.exe")
        new_binary = checksum(INSTALL_DIR / "Pulse.exe")
        assert new_binary != old_binary
        assert new_binary == checksum(Path.cwd() / "dist" / "Pulse" / "Pulse.exe")
        assert checksum(DATA / ".env") == env_hash

        with launch("candidate") as (proc, hwnd):
            assert request(http, "GET", "/health").json()["status"] == "ok"
            assert request(http, "GET", "/api/auth/me").json()["email"] == EMAIL
            settings = request(http, "GET", "/api/config").json()
            assert settings["system_prompt"] == PROMPT and settings["persona_description"] == PERSONA
            assert any(p["content"] == DRAFT and p["status"] == "draft"
                       for p in request(http, "GET", "/api/history").json())
            assert any(m["id"] == media["id"] for m in request(http, "GET", "/api/media").json())
            assert request(http, "GET", media["url"]).content == PNG
            with closing(sqlite3.connect(DATA / "pulse.db")) as db:
                assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)
                assert db.execute(
                    "SELECT count(*) FROM sqlite_master WHERE name IN "
                    "('editorial_deliveries','ix_editorial_calendar_due','ix_editorial_calendar_user_date')"
                ).fetchone() == (3,)
            print("UPGRADE DATA PASS: session, database, draft, prompt, persona and image preserved")

            win = ctypes.windll.user32
            assert win.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)
            wait_until(lambda: not win.IsWindowVisible(wintypes.HWND(hwnd)), 12)
            assert request(http, "GET", "/health").json()["status"] == "ok"
            reopen = subprocess.run(COMMAND, env=app_environment(), cwd=INSTALL_DIR,
                                    capture_output=True, timeout=18, check=False)
            assert reopen.returncode == 0, "Second launch failed"
            wait_until(lambda: win.IsWindowVisible(wintypes.HWND(hwnd)), 12)
            assert pulse_window(proc.pid) == hwnd
            print("UPGRADE WINDOW PASS: the installed shortcut reopens the original window")


if __name__ == "__main__":
    main()
