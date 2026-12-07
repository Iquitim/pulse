"""Testes de API da SPEC-04: o editor mostra a verdade sobre cada rede.

O backend é a fonte da verdade que o contador/preview do editor usa:
Threads aceita 500 caracteres, Twitter só 280.
"""

import json
from unittest.mock import patch

from app.database import SocialAccount, User
from app.security import encrypt_value


def _seed_account(db_session, user_id, platform):
    creds = encrypt_value(json.dumps({"handle": "teste", "password": "x"}))
    db_session.add(SocialAccount(
        user_id=user_id,
        platform=platform,
        account_handle="@teste",
        encrypted_credentials=creds,
        is_connected=True,
    ))
    db_session.commit()


def test_post_draft_threads_accepts_400_chars(client, db_session, user_headers):
    # 400 caracteres cabem no Threads (500) — o editor não pode cortar.
    user = db_session.query(User).filter(User.email == "user@pulse.com").first()
    _seed_account(db_session, user.id, "threads")

    with patch("app.routes.posts.get_social_network_client") as mock_client:
        mock_client.return_value.publish.return_value = {"uri": "at://x", "cid": "c"}
        response = client.post(
            "/api/post-draft",
            json={"content": "x" * 400, "theme": "teste", "channel": "threads"},
            headers=user_headers,
        )

    # 400 caracteres cabem no Threads (500): publica normalmente.
    assert response.status_code == 200


def test_post_draft_twitter_rejects_300_chars(client, db_session, user_headers):
    user = db_session.query(User).filter(User.email == "user@pulse.com").first()
    _seed_account(db_session, user.id, "twitter")

    response = client.post(
        "/api/post-draft",
        json={"content": "x" * 300, "theme": "teste", "channel": "twitter"},
        headers=user_headers,
    )

    assert response.status_code == 400
    detail = response.json()["detail"]
    # SPEC-06: corpo estruturado {code, message, next_step}.
    assert detail["code"] == "text_too_long"
    assert "280" in detail["message"]


def test_capabilities_endpoint_returns_limits(client, user_headers):
    response = client.get("/api/social/capabilities", headers=user_headers)
    assert response.status_code == 200
    networks = response.json()["networks"]
    assert networks["bluesky"]["max_chars"] == 300
    assert networks["twitter"]["max_chars"] == 280
    assert networks["threads"]["max_chars"] == 500
    assert networks["bluesky"]["supports_media"] is True
    assert networks["threads"]["supports_media"] is False
