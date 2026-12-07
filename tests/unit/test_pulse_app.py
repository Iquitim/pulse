"""Testes do entrypoint pulse_app.py (módulo raiz do app FastAPI).

Regressão: no Windows o console padrão usa cp1252 e o banner das
credenciais do admin no primeiro boot (``print`` com 🚀 no lifespan)
levantava ``UnicodeEncodeError`` e derrubava o startup do servidor —
foi o que quebrou o smoke test do Windows no release v1.0.0
(run 47755265376). ``_ensure_utf8_console`` reconfigura stdout/stderr
para UTF-8 e torna esses prints seguros.
"""

import importlib.util
import io
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location("pulse_app_under_test", os.path.join(BASE_DIR, "pulse_app.py"))
pulse_app = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pulse_app)


def test_ensure_utf8_console_faz_print_com_emoji_funcionar_no_cp1252(monkeypatch):
    """Simula o console do Windows (cp1252, strict) e verifica o banner."""
    buf = io.BytesIO()
    cp1252_stdout = io.TextIOWrapper(buf, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", cp1252_stdout)

    # Sem o fix, o print abaixo levantaria UnicodeEncodeError neste stream.
    pulse_app._ensure_utf8_console()
    print("🚀 CREDENCIAIS DO ADMINISTRADOR DO PULSE (primeiro boot) 🚀")
    cp1252_stdout.flush()

    assert "🚀".encode("utf-8") in buf.getvalue()


def test_ensure_utf8_console_tolera_stream_sem_reconfigure(monkeypatch):
    """Streams sem reconfigure (ou None) não podem quebrar o startup."""

    class Dummy:
        def write(self, s):
            pass

        def flush(self):
            pass

    monkeypatch.setattr(sys, "stdout", Dummy())
    monkeypatch.setattr(sys, "stderr", None)
    pulse_app._ensure_utf8_console()
