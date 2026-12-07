"""One-off diagnostics for official Windows release binaries, with no raw log upload."""
import collections
import ctypes
from ctypes import wintypes
import http.client
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from windows_desktop import pulse_window, wait_until

ROOT = Path(os.environ["RUNNER_TEMP"]) / "pulse-v110-diagnostics"
WIN_INSTALLED = Path(os.environ["ProgramFiles"]) / "Pulse Diagnostic v110" / "Pulse.exe"
WIN_PORTABLE = ROOT / "portable" / "Pulse" / "Pulse.exe"

# Report only fixed categories/exception classes, not messages, user data or secrets.
MARKERS = {
    "traceback": r"Traceback \(most recent call last\)",
    "error": r"\b(?:ERROR|ERRO)\b",
    "warning": r"\b(?:WARNING|AVISO)\b",
    "port-unavailable": r"reservar a porta local 8765",
    "desktop-failure": r"Falha na janela do Windows",
    "webview-no-load": r"A interface não carregou no Microsoft Edge WebView2",
    "startup-timeout": r"o servidor não respondeu em /health",
    "ssl": r"\bSSLError\b|CERTIFICATE_VERIFY_FAILED",
    "encoding": r"\bUnicodeEncodeError\b|\bUnicodeDecodeError\b",
    "aiofiles": r"\baiofiles\b",
    "ollama": r"\bollama\b",
    "database-error": r"\b(?:OperationalError|IntegrityError|DatabaseError)\b",
    "module-not-found": r"\bModuleNotFoundError\b",
    "loading-dll": r"DLL load failed",
    "webview-runtime": r"WebView2RuntimeNotFoundException",
    "connection-error": r"\bConnection(?:Error|RefusedError)\b",
    "event-loop-closed": r"Event loop is closed",
    "pyinstaller": r"Failed to execute script|\[PYI-\d+:ERROR\]",
    "uvicorn-started": r"Application startup complete",
    "desktop-loaded": r"Interface carregada no WebView2",
    "tray-ready": r"Bandeja do Windows pronta",
}
EXC = re.compile(r"^\s*((?:[A-Za-z_]\w*\.){0,5}[A-Za-z_]\w*(?:Error|Exception)):")
STACK = re.compile(r'^\s*File "((?:[A-Za-z_][\w-]*[\\/]){0,5}[A-Za-z_][\w-]*\.py)", line (\d+), in ([\w<>]+)')
BOOT_ERROR = {
    "port-unavailable", "desktop-failure", "webview-no-load", "startup-timeout",
    "encoding", "database-error", "module-not-found", "webview-runtime", "loading-dll",
    "pyinstaller",
}

def connect():
    conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=2)
    try:
        result = []
        for path in ("/health", "/"):
            conn.request("GET", path)
            response = conn.getresponse()
            result.append(response.status)
            response.read()
        return result
    except (OSError, http.client.HTTPException):
        return None
    finally:
        conn.close()

def classify(log):
    summary = collections.Counter()
    exceptions = set()
    frames = set()
    for line in log.splitlines():
        if re.search(r"\bsenha\b|\bpassword\b|\btoken\b|\bsecret\b", line, re.I):
            continue
        for name, pattern in MARKERS.items():
            if re.search(pattern, line, re.I):
                summary[name] += 1
        if match := EXC.match(line):
            exceptions.add(match.group(1))
        if match := STACK.match(line):
            frames.add(f"{match.group(1)}:{match.group(2)}:{match.group(3)}")
    return summary, sorted(exceptions), sorted(frames)

def stop(proc):
    if proc.poll() is None:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=25)
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=15)

def launch(label, exe, environment, expect_collision=False):
    log_file = ROOT / (label + ".log")
    http = None
    code_before_cleanup = None
    ready = False
    collision_alert = False
    try:
        with log_file.open("wb") as output:
            proc = subprocess.Popen([str(exe)], cwd=exe.parent, env=environment, stdout=output, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic() + (15 if expect_collision else 135)
                while time.monotonic() < deadline:
                    log = log_file.read_text(encoding="utf-8", errors="replace")
                    summary, _, _ = classify(log)
                    if expect_collision and summary["port-unavailable"]:
                        collision_alert = bool(pulse_window(proc.pid))
                        if collision_alert:
                            ready = True
                            break
                    if not expect_collision and summary["desktop-loaded"] and summary["tray-ready"]:
                        http = connect()
                        if http == [200, 200]:
                            ready = True
                            time.sleep(6)
                            break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.5)
                code_before_cleanup = proc.poll()
                if ready and not expect_collision and label == "instalado-primeira-abertura":
                    user = ctypes.windll.user32
                    hwnd = wait_until(lambda: pulse_window(proc.pid), 12)
                    assert user.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)
                    wait_until(lambda: not user.IsWindowVisible(wintypes.HWND(hwnd)), 12)
                    assert connect() == [200, 200]
                    print("RESULT close-X: window hidden; original Pulse still healthy")
                    assert launch("atalho-com-pulse-na-bandeja", exe, environment, expect_collision=True)
                    assert connect() == [200, 200]
            finally:
                stop(proc)
    finally:
        if log_file.exists():
            summary, exceptions, frames = classify(log_file.read_text(encoding="utf-8", errors="replace"))
            log_file.unlink()
            print(f"RESULT {label}: ready={ready}; http={http}; early_exit={code_before_cleanup}; collision_alert={collision_alert}; markers={dict(summary)}")
            print(f"DETAIL {label}: exceptions={exceptions}; traceback_frames={frames}")
            if not expect_collision and (not ready or code_before_cleanup is not None or BOOT_ERROR.intersection(summary)):
                print(f"::warning title=Falha de inicialização::{label}: consulte RESULT/DETAIL")
    return ready and (expect_collision or code_before_cleanup is None)

def main():
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    for key in tuple(env):
        if key.startswith("PULSE_") or key.startswith("INPUT_"):
            env.pop(key)
    success = True
    for label, exe in (("instalado", WIN_INSTALLED), ("portatil", WIN_PORTABLE)):
        for case in ("primeira-abertura", "reabertura"):
            success = launch(f"{label}-{case}", exe, env) and success
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
