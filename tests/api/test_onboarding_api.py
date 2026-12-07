"""Testes de API da SPEC-05: onboarding guiado.

O status do checklist é derivado dos dados do usuário e persistido
no backend (dispensar sobrevive a reload e troca de dispositivo).
"""

import json

from app.database import (
    AgentConfig,
    LLMServer,
    PostHistory,
    SocialAccount,
    User,
)
from app.security import encrypt_value


def test_onboarding_status_fresh_user_all_false(client, user_headers):
    response = client.get("/api/onboarding/status", headers=user_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["completed"] is False
    # Usuário novo do fixture: sem LLM, sem conta, mas com temas padrão.
    assert body["steps"]["llm_connected"] is False
    assert body["steps"]["social_connected"] is False
    assert body["steps"]["first_draft"] is False
    assert body["steps"]["first_published"] is False


def test_onboarding_status_all_steps_done(client, db_session, user_headers):
    user = db_session.query(User).filter(User.email == "user@pulse.com").first()
    db_session.add(LLMServer(
        user_id=user.id, name="Gemini", provider="gemini",
        model="gemini-2.5-flash-lite", is_active=True,
    ))
    db_session.add(SocialAccount(
        user_id=user.id, platform="bluesky", account_handle="@teste",
        encrypted_credentials=encrypt_value(json.dumps({"handle": "t", "password": "x"})),
        is_connected=True,
    ))
    db_session.add(PostHistory(
        user_id=user.id, status="draft", theme="t", tone="informativo",
        content="rascunho",
    ))
    db_session.add(PostHistory(
        user_id=user.id, status="success", theme="t", tone="informativo",
        content="publicado",
    ))
    db_session.commit()

    response = client.get("/api/onboarding/status", headers=user_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["steps"] == {
        "llm_connected": True,
        "social_connected": True,
        "has_theme": True,
        "first_draft": True,
        "first_published": True,
    }
    assert body["completed"] is True


def test_onboarding_dismiss_marks_completed(client, user_headers):
    response = client.post("/api/onboarding/dismiss", headers=user_headers)
    assert response.status_code == 200

    status = client.get("/api/onboarding/status", headers=user_headers)
    assert status.json()["completed"] is True
