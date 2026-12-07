"""Testes de API da SPEC-06: erros compreensíveis.

- Falha de publicação em todas as contas -> 502 estruturado e o post
  vira rascunho (nada se perde).
- Geração sem LLM configurado -> 503 estruturado, nunca 500 nu.
"""

import json
from unittest.mock import patch

from app.database import PostHistory, SocialAccount, User
from app.security import encrypt_value


def _seed_bluesky_account(db_session, user_id):
    creds = encrypt_value(json.dumps({"handle": "teste.bsky.social", "password": "x"}))
    db_session.add(SocialAccount(
        user_id=user_id,
        platform="bluesky",
        account_handle="@teste",
        encrypted_credentials=creds,
        is_connected=True,
    ))
    db_session.commit()


def test_post_draft_all_accounts_fail_returns_502_and_saves_draft(client, db_session, user_headers):
    user = db_session.query(User).filter(User.email == "user@pulse.com").first()
    _seed_bluesky_account(db_session, user.id)

    class FailingClient:
        supports_media = True

        def publish(self, content):
            raise RuntimeError("auth falhou")

    with patch("app.routes.posts.get_social_network_client", return_value=FailingClient()):
        response = client.post(
            "/api/post-draft",
            json={"content": "Post de teste", "theme": "teste", "channel": "bluesky"},
            headers=user_headers,
        )

    assert response.status_code == 502
    body = response.json()["detail"]
    assert body["code"] == "publish_failed"
    assert "Bluesky" in body["message"]
    assert "auth falhou" in body["message"]
    assert "rascunho" in body["next_step"]

    draft = db_session.query(PostHistory).filter(
        PostHistory.user_id == user.id,
        PostHistory.status == "draft",
    ).first()
    assert draft is not None
    assert draft.content == "Post de teste"


def test_generate_draft_without_llm_returns_503(client, user_headers):
    with patch(
        "app.agent.generate_post_content",
        side_effect=ValueError("Nenhum servidor LLM ativo está configurado."),
    ):
        response = client.post(
            "/api/generate-draft",
            json={"theme": "teste", "tone": "informativo"},
            headers=user_headers,
        )

    assert response.status_code == 503
    body = response.json()["detail"]
    assert body["code"] == "llm_not_configured"
    assert "Configurações" in body["next_step"]
