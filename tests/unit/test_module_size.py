"""Testes do script de verificação de tamanho de módulo (SPEC-09).

O script é verificado por comportamento (código de saída), não por
importação: ele é um utilitário de CI, não parte do app.
"""

import os
import subprocess
import sys

SCRIPT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "scripts",
    "check_module_size.py",
)


def _run(root: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, SCRIPT, "--root", root],
        capture_output=True,
        text=True,
    )


def test_ok_when_all_files_within_limit(tmp_path):
    (tmp_path / "ok.py").write_text("x = 1\n" * 100)
    (tmp_path / "style.css").write_text("a {}\n" * 499)
    result = _run(str(tmp_path))
    assert result.returncode == 0
    assert "OK: nenhum arquivo acima de 500 linhas." in result.stdout


def test_fails_when_file_exceeds_limit(tmp_path):
    (tmp_path / "big.py").write_text("x = 1\n" * 501)
    result = _run(str(tmp_path))
    assert result.returncode == 1
    assert "big.py" in result.stdout
    assert "501" in result.stdout


def test_warns_between_400_and_500_lines(tmp_path):
    (tmp_path / "watch.py").write_text("x = 1\n" * 450)
    result = _run(str(tmp_path))
    assert result.returncode == 0
    assert "watch.py" in result.stdout
    assert "Vigilância" in result.stdout


def test_ignored_paths_do_not_count(tmp_path):
    (tmp_path / ".coverage").write_text("x\n" * 600)
    (tmp_path / "bundle.min.js").write_text("x\n" * 600)
    result = _run(str(tmp_path))
    assert result.returncode == 0
