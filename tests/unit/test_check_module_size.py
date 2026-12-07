"""Testes de scripts/check_module_size.py (SPEC-09, SDD Geral §6.1)."""

import importlib.util
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "check_module_size.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("check_module_size", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def checker():
    return _load_script()


def _write_lines(path: Path, count: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x = 1\n" * count, encoding="utf-8")


def test_clean_tree_exits_zero(checker, tmp_path, capsys):
    _write_lines(tmp_path / "app" / "ok.py", 100)
    assert checker.check(tmp_path, 500) == 0
    assert "OK" in capsys.readouterr().out


def test_file_over_limit_exits_one(checker, tmp_path, capsys):
    _write_lines(tmp_path / "app" / "big.py", 501)
    assert checker.check(tmp_path, 500) == 1
    assert "ACIMA DO LIMITE" in capsys.readouterr().out


def test_file_at_limit_passes(checker, tmp_path):
    _write_lines(tmp_path / "app" / "edge.py", 500)
    assert checker.check(tmp_path, 500) == 0


def test_watch_range_only_warns(checker, tmp_path, capsys):
    _write_lines(tmp_path / "static" / "css" / "watch.css", 450)
    assert checker.check(tmp_path, 500) == 0
    assert "Vigilância" in capsys.readouterr().out


def test_excluded_paths_are_ignored(checker, tmp_path):
    _write_lines(tmp_path / ".venv" / "lib" / "huge.py", 900)
    _write_lines(tmp_path / "static" / "js" / "bundle.min.js", 900)
    _write_lines(tmp_path / "app" / "ok.py", 10)
    assert checker.check(tmp_path, 500) == 0


def test_custom_limit_is_respected(checker, tmp_path):
    _write_lines(tmp_path / "app" / "mod.py", 150)
    assert checker.check(tmp_path, 100) == 1
    assert checker.check(tmp_path, 200) == 0


def test_main_returns_zero_on_this_repo(checker):
    assert checker.main([]) == 0


def test_main_accepts_limit_flag(checker, tmp_path):
    _write_lines(tmp_path / "a.py", 10)
    assert checker.main(["--root", str(tmp_path), "--limit", "5"]) == 1
    assert checker.main(["--root", str(tmp_path), "--limit", "50"]) == 0


def test_script_is_stdlib_only():
    """O script só usa a biblioteca padrão (SDD §6.1.2)."""
    tree = _load_script()
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    allowed = {"argparse", "sys", "pathlib"}
    imported = set()
    for line in source.splitlines():
        line = line.strip()
        if line.startswith("import "):
            imported.add(line.split()[1].split(".")[0])
        elif line.startswith("from ") and " import " in line:
            imported.add(line.split()[1].split(".")[0])
    assert imported <= allowed, f"imports fora da stdlib permitida: {imported - allowed}"
    assert sys.version_info >= (3, 9)
    assert tree.DEFAULT_LIMIT == 500
    assert os.path.exists(SCRIPT_PATH)
