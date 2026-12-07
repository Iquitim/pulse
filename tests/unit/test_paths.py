"""Testes de app.paths (SPEC-12): dados fora do pacote, modo portátil."""

import os
import sys

import pytest

from app import paths


@pytest.fixture
def packaged(tmp_path, monkeypatch):
    """Simula o modo empacotado com o bundle num diretório temporário.

    Fixa ``sys.platform`` em "linux": o layout XDG assumido por estes
    testes só vale no Linux — no Windows (APPDATA) e no macOS (~/Library)
    o ``_os_data_dir()`` ignora o XDG e os testes falhariam (e ainda
    escreveriam no diretório real do usuário do runner). Os ramos por SO
    têm cobertura própria em ``test_os_data_dir_por_plataforma``.
    """
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PULSE_PACKAGED", "1")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    monkeypatch.setattr(paths, "_bundle_dir", lambda: str(tmp_path / "bundle"))
    (tmp_path / "bundle").mkdir()
    return tmp_path


def test_dev_mode_uses_repo_root(tmp_path, monkeypatch):
    monkeypatch.delenv("PULSE_PACKAGED", raising=False)
    monkeypatch.setattr(paths, "_bundle_dir", lambda: str(tmp_path))
    assert paths.data_dir() == str(tmp_path)
    assert paths.db_path() == os.path.join(str(tmp_path), "pulse.db")


def test_packaged_uses_os_data_dir(packaged):
    assert paths.is_packaged()
    assert not paths.is_portable()
    assert paths.data_dir() == os.path.join(str(packaged / "xdg"), "pulse")
    assert paths.db_path().endswith(os.path.join("pulse", "pulse.db"))
    assert paths.uploads_dir().endswith(os.path.join("pulse", "uploads"))
    assert paths.env_file().endswith(os.path.join("pulse", ".env"))


def test_portable_via_env(packaged, monkeypatch):
    monkeypatch.setenv("PULSE_PORTABLE", "1")
    assert paths.is_portable()
    assert paths.data_dir() == os.path.join(str(packaged / "bundle"), "data")


def test_portable_via_marker_file(packaged):
    (packaged / "bundle" / "portable").touch()
    assert paths.is_portable()
    assert paths.data_dir().endswith(os.path.join("bundle", "data"))


def test_resource_path_dev(tmp_path, monkeypatch):
    monkeypatch.delenv("PULSE_PACKAGED", raising=False)
    monkeypatch.setattr(paths, "_bundle_dir", lambda: str(tmp_path))
    assert paths.resource_path("static") == os.path.join(str(tmp_path), "static")


def test_migrate_legacy_data(packaged):
    bundle = packaged / "bundle"
    (bundle / "pulse.db").write_text("db")
    (bundle / "uploads" / "user_1").mkdir(parents=True)
    (bundle / "uploads" / "user_1" / "a.png").write_text("img")
    migrated = paths.migrate_legacy_data()
    assert len(migrated) == 2
    assert os.path.isfile(os.path.join(str(packaged / "xdg"), "pulse", "pulse.db"))
    assert os.path.isfile(os.path.join(str(packaged / "xdg"), "pulse", "uploads", "user_1", "a.png"))
    assert not os.path.exists(bundle / "pulse.db")


def test_migrate_does_not_overwrite(packaged):
    bundle = packaged / "bundle"
    target = packaged / "xdg" / "pulse"
    target.mkdir(parents=True)
    (target / "pulse.db").write_text("novo")
    (bundle / "pulse.db").write_text("antigo")
    assert paths.migrate_legacy_data() == []
    assert (target / "pulse.db").read_text() == "novo"


def test_migrate_noop_in_dev(tmp_path, monkeypatch):
    monkeypatch.delenv("PULSE_PACKAGED", raising=False)
    monkeypatch.setattr(paths, "_bundle_dir", lambda: str(tmp_path))
    assert paths.migrate_legacy_data() == []


@pytest.mark.parametrize(
    "platform,env,expected",
    [
        ("linux", {"XDG_DATA_HOME": "/xdg"}, os.path.join("/xdg", "pulse")),
        (
            "win32",
            {"APPDATA": r"C:\Users\teste\AppData\Roaming"},
            os.path.join(r"C:\Users\teste\AppData\Roaming", "Pulse"),
        ),
    ],
)
def test_os_data_dir_por_plataforma(monkeypatch, platform, env, expected):
    """Cada SO usa o seu diretório de dados — verificado em qualquer runner."""
    monkeypatch.setattr(sys, "platform", platform)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert paths._os_data_dir() == expected


def test_os_data_dir_darwin_ignora_xdg(monkeypatch):
    """No macOS o XDG é ignorado: usa ~/Library/Application Support."""
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("HOME", "/Users/teste")
    monkeypatch.setenv("XDG_DATA_HOME", "/xdg")
    expected = os.path.join(os.path.expanduser("~/Library/Application Support"), "Pulse")
    assert paths._os_data_dir() == expected
    assert "xdg" not in paths._os_data_dir()
