"""Teste de fumaça do pacote Pulse (SPEC-12, item 8).

Duas formas de uso:

1. Como teste pytest (roda no CI junto à suíte): verificações estáticas
   do empacotamento + o endpoint ``/health`` + o teste ao vivo do
   binário, quando ele existir (``PULSE_LIVE_BINARY``).

2. Como script de smoke test no CI de release::

       python tests/smoke/test_packaged_app.py --live dist/Pulse/Pulse

   Copia o bundle para um diretório temporário (para não sujar o
   ``dist/``), roda o binário em modo portátil, aguarda ``/health``
   responder e verifica que a landing (``/``) carrega. Falha se o app
   não abrir, se a porta não responder em até 150 s (o arranque a frio
   no Windows é lento e o launcher aguarda até 120 s) ou se qualquer
   passo retornar erro. Saída 0 = passou.
"""

import argparse
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# Verificações estáticas (pytest)
# ---------------------------------------------------------------------------


def test_pulse_spec_exists():
    spec = os.path.join(ROOT, "pulse.spec")
    assert os.path.isfile(spec)
    content = open(spec, encoding="utf-8").read()
    assert "app/launcher.py" in content
    assert '"static"' in content or "'static'" in content
    assert '"templates"' in content or "'templates'" in content
    # O app FastAPI vive no pulse_app.py e é carregado via importlib;
    # o pacote app/ é coletado por collect_submodules("app").
    assert "pulse_app.py" in content
    assert 'collect_submodules("app")' in content


def test_no_app_py_collision():
    """Nunca pode existir um app.py na raiz: o arquivo sombrearia o
    pacote app/ no Windows e o collect_submodules("app") do PyInstaller
    não coletaria app.database, app.routes etc. — o app empacotado
    quebrava no Windows com ModuleNotFoundError (release v1.0.0)."""
    assert not os.path.isfile(os.path.join(ROOT, "app.py"))


def test_release_workflow():
    workflow = os.path.join(ROOT, ".github", "workflows", "release.yml")
    assert os.path.isfile(workflow)
    content = open(workflow, encoding="utf-8").read()
    assert "windows-latest" in content
    assert "macos-latest" in content
    assert "ubuntu-latest" in content
    assert "v*.*.*" in content
    assert "publish" in content.lower()


def test_packaging_files_exist():
    expected = [
        "packaging/windows/pulse.iss",
        "packaging/macos/make_dmg.sh",
        "packaging/linux/build_deb.sh",
        "packaging/linux/build_portable.sh",
        "packaging/linux/build_appimage.sh",
    ]
    for rel in expected:
        assert os.path.isfile(os.path.join(ROOT, rel)), f"falta {rel}"


def test_health_endpoint(client):
    """GET /health responde 200 sem autenticação (SPEC-12)."""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.skipif(
    not os.getenv("PULSE_LIVE_BINARY"),
    reason="sem binário empacotado para o teste ao vivo",
)
def test_live_packaged_app():
    binary = os.environ["PULSE_LIVE_BINARY"]
    assert run_live_smoke(binary) == 0


# ---------------------------------------------------------------------------
# Smoke test ao vivo (CLI do CI)
# ---------------------------------------------------------------------------


def _wait_for_url(url: str, timeout: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                return resp.status == 200
        except Exception:
            time.sleep(0.5)
    return False


def run_live_smoke(binary: str) -> int:
    """Roda o binário empacotado e verifica que ele sobe. Retorna 0/1."""
    binary = os.path.abspath(binary)
    if not os.path.isfile(binary):
        print(f"SMOKE FAIL: binário não encontrado: {binary}")
        return 1
    tmp = tempfile.mkdtemp(prefix="pulse-smoke-")
    try:
        # Copia o bundle para não sujar o dist/ nem o diretório de dados real.
        # O bundle é o diretório que contém o executável — exceto no macOS,
        # onde o binário fica em Pulse.app/Contents/MacOS e o bundle é o .app.
        bundle_src = os.path.dirname(binary)
        if os.path.basename(bundle_src) == "MacOS":
            bundle_src = os.path.dirname(os.path.dirname(bundle_src))
        bundle = os.path.join(tmp, "Pulse")
        shutil.copytree(bundle_src, bundle, symlinks=True)
        exe = None
        for dirpath, _dirs, files in os.walk(bundle):
            if os.path.basename(binary) in files:
                exe = os.path.join(dirpath, os.path.basename(binary))
                break
        if exe is None:
            print("SMOKE FAIL: executável não encontrado no bundle copiado.")
            return 1
        env = dict(os.environ)
        env["PULSE_PORTABLE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        env["XDG_DATA_HOME"] = os.path.join(tmp, "xdg")
        proc = subprocess.Popen(
            [exe, "--no-browser"],
            cwd=bundle,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            url = None
            # Precisa ser maior que os 120 s que o launcher aguarda o
            # /health: a linha "Rodando em ..." só sai depois disso.
            deadline = time.monotonic() + 150
            output = ""
            while time.monotonic() < deadline:
                line = proc.stdout.readline() if proc.stdout else ""
                if not line:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                    continue
                output += line
                match = re.search(r"Rodando em (http://127\.0\.0\.1:\d+)", output)
                if match:
                    url = match.group(1)
                    break
            if not url:
                print("SMOKE FAIL: o app não informou a URL em 150 s.")
                safe = "\n".join(line for line in output.splitlines()
                                 if not re.search(r"senha|password|token|secret", line, re.I))
                print(safe[-2000:])
                return 1
            if not _wait_for_url(f"{url}/health", timeout=30):
                print("SMOKE FAIL: /health não respondeu em 30 s.")
                return 1
            if not _wait_for_url(url, timeout=10):
                print("SMOKE FAIL: a landing (/) não carregou.")
                return 1
            print(f"SMOKE PASS: {url} respondeu (/health e /).")
            return 0
        finally:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Smoke test do pacote Pulse.")
    parser.add_argument("--live", required=True, help="Binário empacotado.")
    args = parser.parse_args(argv)
    return run_live_smoke(args.live)


if __name__ == "__main__":
    raise SystemExit(main())
