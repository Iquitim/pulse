import pytest
from datetime import timedelta

from app import security
from app.security import (
    hash_password,
    verify_password,
    create_access_token,
    verify_access_token,
    encrypt_value,
    decrypt_value,
)


def test_no_hardcoded_default_secrets():
    """SPEC-07: nenhuma chave padrão fixa no código (regressão)."""
    assert security.JWT_SECRET_KEY != "pulse-default-jwt-secret-key-32-chars-long-minimum-!!"
    assert security.ENCRYPTION_KEY != "nSo9pQzaOxO8UR5HjnoPj8Tbgno7FGDj6I3a9T9nPss="


def test_require_secret_raises_in_production_when_missing(monkeypatch):
    """SPEC-07: em produção, segredo ausente impede a subida."""
    monkeypatch.setattr(security, "APP_ENV", "production")
    monkeypatch.setattr(security, "_read_env_file_value", lambda key: None)
    monkeypatch.delenv("SOME_MISSING_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SOME_MISSING_SECRET"):
        security._require_secret("SOME_MISSING_SECRET", lambda: "gerada")


def test_require_secret_generates_in_development_when_missing(monkeypatch):
    """Em desenvolvimento, segredo ausente é gerado (e nunca é o padrão)."""
    monkeypatch.setattr(security, "APP_ENV", "development")
    monkeypatch.setattr(security, "_read_env_file_value", lambda key: None)
    monkeypatch.setattr(security, "_persist_env_value", lambda key, value: None)
    monkeypatch.delenv("SOME_MISSING_SECRET", raising=False)
    value = security._require_secret("SOME_MISSING_SECRET", lambda: "gerada-aleatoria")
    assert value == "gerada-aleatoria"


def test_require_secret_prefers_environment_variable(monkeypatch):
    monkeypatch.setenv("SOME_PRESENT_SECRET", "valor-do-ambiente")
    assert security._require_secret("SOME_PRESENT_SECRET", lambda: "gerada") == "valor-do-ambiente"


def test_password_hashing():
    raw_pwd = "supersecretpassword123"
    hashed = hash_password(raw_pwd)

    assert hashed != raw_pwd
    assert verify_password(raw_pwd, hashed) is True
    assert verify_password("wrongpassword", hashed) is False


def test_jwt_token_generation_and_verification():
    payload_data = {"sub": "test@pulse.com", "role": "user"}
    token = create_access_token(payload_data)

    assert token is not None
    assert isinstance(token, str)

    decoded = verify_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "test@pulse.com"
    assert decoded["role"] == "user"


def test_jwt_token_expiration():
    payload_data = {"sub": "expired@pulse.com"}
    expired_token = create_access_token(payload_data, expires_delta=timedelta(seconds=-10))

    decoded = verify_access_token(expired_token)
    assert decoded is None


def test_fernet_encryption_and_decryption():
    secret_text = "bsky-app-password-1234-5678"
    encrypted = encrypt_value(secret_text)

    assert encrypted != secret_text
    decrypted = decrypt_value(encrypted)
    assert decrypted == secret_text


def test_jwt_carries_decodable_expiry_for_session_watchdog():
    """SPEC-08: o token carrega `exp` legível ~60 min à frente — é o que
    o watchdog de sessão do frontend usa para avisar antes do logout."""
    import base64
    import json
    from datetime import datetime, timezone

    token = security.create_access_token({"sub": "watchdog@pulse.com"})
    payload_part = token.split(".")[1]
    payload_part += "=" * (-len(payload_part) % 4)
    payload = json.loads(base64.urlsafe_b64decode(payload_part))

    assert "exp" in payload
    remaining = payload["exp"] - datetime.now(timezone.utc).timestamp()
    assert 55 * 60 < remaining <= 60 * 60
