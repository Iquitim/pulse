"""Testes de app.updater (SPEC-12, item 6): versões, SHA-256, assinatura."""

import hashlib
import json
import os
import sys

import pytest

from app import updater


def test_parse_version():
    assert updater.parse_version("v1.2.3") == (1, 2, 3, "")
    assert updater.parse_version("1.0.0-beta.1") == (1, 0, 0, "beta.1")
    with pytest.raises(ValueError):
        updater.parse_version("banana")


def test_is_newer():
    assert updater.is_newer("1.0.0", "1.0.1")
    assert updater.is_newer("1.0.0", "2.0.0")
    assert not updater.is_newer("1.0.1", "1.0.0")
    assert not updater.is_newer("1.0.0", "1.0.0")
    # Pré-release nunca é "mais nova" que a estável de mesmo número.
    assert not updater.is_newer("1.0.0", "1.0.0-beta.1")
    assert updater.is_newer("1.0.0-beta.1", "1.0.0")


def test_should_check_now_respects_interval(tmp_path, monkeypatch):
    # Fixa a plataforma em "linux": o estado (update-check.json) vive no
    # diretório de dados do SO — no Windows/macOS ele cairia no diretório
    # real do usuário do runner, e este teste escreveria no lugar errado.
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("PULSE_PACKAGED", "1")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert updater.should_check_now()
    updater._mark_checked()
    assert not updater.should_check_now()
    # Última verificação há 2 dias: verifica de novo.
    state = os.path.join(str(tmp_path), "pulse", "update-check.json")
    os.makedirs(os.path.dirname(state), exist_ok=True)
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"last_check": 0}, f)
    assert updater.should_check_now()


def test_sha256_file(tmp_path):
    target = tmp_path / "a.bin"
    target.write_bytes(b"pulse")
    assert updater.sha256_file(str(target)) == hashlib.sha256(b"pulse").hexdigest()


def test_verify_artifact_sha_mismatch(tmp_path):
    target = tmp_path / "a.bin"
    target.write_bytes(b"pulse")
    info = updater.UpdateInfo(version="1.0.1", notes="", assets={}, sha256={})
    ok, reason = updater.verify_artifact(str(target), "0" * 64, info)
    assert not ok and reason == "SHA-256 divergente"


def test_verify_artifact_unsigned_ok(tmp_path):
    target = tmp_path / "a.bin"
    target.write_bytes(b"pulse")
    info = updater.UpdateInfo(version="1.0.1", notes="", assets={}, sha256={})
    ok, reason = updater.verify_artifact(str(target), hashlib.sha256(b"pulse").hexdigest(), info)
    assert ok and reason == "não assinado"


def test_verify_signature_roundtrip(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        PublicFormat,
    )
    import base64

    private = Ed25519PrivateKey.generate()
    public_pem = private.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode()
    target = tmp_path / "a.bin"
    target.write_bytes(b"pulse")
    signature = base64.b64encode(private.sign(b"pulse")).decode()
    assert updater.verify_signature(str(target), signature, public_pem)
    # Assinatura de outro conteúdo não passa.
    target.write_bytes(b"outro")
    assert not updater.verify_signature(str(target), signature, public_pem)


def test_apply_portable_update_preserves_data(tmp_path):
    app_dir = tmp_path / "Pulse"
    (app_dir / "data").mkdir(parents=True)
    (app_dir / "data" / "pulse.db").write_text("db")
    (app_dir / "Pulse.exe").write_text("velho")
    new_pkg = tmp_path / "novo.zip"
    import zipfile

    with zipfile.ZipFile(new_pkg, "w") as zf:
        zf.writestr("Pulse.exe", "novo")
    result = updater.apply_portable_update(str(new_pkg), str(app_dir))
    assert result == str(app_dir)
    assert (app_dir / "Pulse.exe").read_text() == "novo"
    assert (app_dir / "data" / "pulse.db").read_text() == "db"
    assert not os.path.exists(str(app_dir) + ".old")
