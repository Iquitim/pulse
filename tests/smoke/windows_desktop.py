"""Teste do executável no Windows: janela real e fechamento para a bandeja."""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


def wait_until(check, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.25)
    raise AssertionError("O Pulse não chegou ao estado esperado antes do limite.")


def pulse_window(pid, visible_only=True):
    user = ctypes.windll.user32
    handles = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @callback_type
    def collect(hwnd, _):
        proc_pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(proc_pid))
        if proc_pid.value != pid or (visible_only and not user.IsWindowVisible(wintypes.HWND(hwnd))):
            return True
        title = ctypes.create_unicode_buffer(256)
        user.GetWindowTextW(wintypes.HWND(hwnd), title, len(title))
        if title.value == "Pulse":
            handles.append(hwnd)
            return False
        return True

    user.EnumWindows(collect, 0)
    return handles[0] if handles else None


def verify_health(url):
    with urlopen(url + "/health", timeout=3) as response:
        assert json.load(response)["status"] == "ok"


def run(binary):
    if sys.platform != "win32":
        raise RuntimeError("O teste da janela requer um Windows com sessão gráfica.")
    binary = Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="pulse-native-smoke-", ignore_cleanup_errors=True) as tmp:
        bundle = Path(tmp) / "Pulse"
        shutil.copytree(binary.parent, bundle)
        env = dict(os.environ, PULSE_PORTABLE="1", PYTHONUNBUFFERED="1")
        # Choose a port explicitly so both launches address the same instance.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        command = [str(bundle / binary.name), "--port", port]
        log = Path(tmp) / "pulse.log"
        with log.open("wb") as output:
            with subprocess.Popen(
                command,
                env=env,
                cwd=bundle,
                stdout=output,
                stderr=subprocess.STDOUT,
            ) as proc:

                def ready():
                    if proc.poll() is not None:
                        raise AssertionError(f"O executável encerrou cedo (código {proc.returncode}).")
                    data = log.read_text(encoding="utf-8", errors="replace")
                    match = re.search(r"Rodando em (http://127\.0\.0\.1:\d+)", data)
                    if match and "Interface carregada no WebView2" in data and "Bandeja do Windows pronta" in data:
                        return match.group(1)
                    return None

                try:
                    url = wait_until(ready, 160)
                    hwnd = wait_until(lambda: pulse_window(proc.pid), 15)
                    verify_health(url)
                    # O X envia WM_CLOSE. A janela deve ficar escondida, não destruída.
                    user = ctypes.windll.user32
                    assert user.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)
                    wait_until(lambda: not user.IsWindowVisible(wintypes.HWND(hwnd)), 15)
                    assert user.IsWindow(wintypes.HWND(hwnd)), "O X destruiu a janela em vez de ocultá-la."
                    assert proc.poll() is None
                    verify_health(url)
                    # The same shortcut must bring back the original HWND, not bind again.
                    result = subprocess.run(
                        command, env=env, cwd=bundle, capture_output=True, timeout=16, check=False
                    )
                    assert result.returncode == 0, "O segundo processo não terminou normalmente."
                    wait_until(lambda: user.IsWindowVisible(wintypes.HWND(hwnd)), 12)
                    assert pulse_window(proc.pid) == hwnd
                    verify_health(url)
                    print("WINDOWS UI PASS: WebView2, bandeja e reabertura da janela original.")
                finally:
                    if proc.poll() is None:
                        # WebView2 tem filhos próprios. Encerre somente a árvore
                        # do executável descartável, sem afetar outros Pulses.
                        subprocess.run(
                            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                            capture_output=True,
                            timeout=20,
                            check=False,
                        )
                        if proc.poll() is None:
                            proc.terminate()
                        proc.wait(timeout=20)


if __name__ == "__main__":
    run(sys.argv[1])
