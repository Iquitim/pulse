"""Testes da SPEC-03: fim da falha silenciosa de mídia.

- Publicação imediata com mídia numa rede que não a suporta -> 409
  com corpo estruturado (nunca publica só o texto sem avisar).
- Item do calendário com mídia no Threads -> bloqueado com motivo
  legível, status "falhou" e reagendável (não publica só o texto).
"""

import json
from datetime import datetime, timedelta

from app.database import AgentConfig, EditorialItem, MediaAsset, PostHistory, SocialAccount, User
from app.scheduler import check_due_editorial_posts
from app.security import encrypt_value


def _seed_threads_account_and_media(db_session, user_id):
    creds = encrypt_value(json.dumps({"access_token": "tok", "user_id": "1"}))
    db_session.add(
        SocialAccount(
            user_id=user_id,
            platform="threads",
            account_handle="@teste",
            encrypted_credentials=creds,
            is_connected=True,
        )
    )
    media = MediaAsset(
        user_id=user_id,
        filename="foto.png",
        original_name="foto.png",
        mime_type="image/png",
        file_size=1234,
        storage_path="uploads/user_1/foto.png",
    )
    db_session.add(media)
    db_session.commit()
    return media


def test_post_draft_with_media_on_threads_returns_409(client, db_session, user_headers):
    user = db_session.query(User).filter(User.email == "user@pulse.com").first()
    media = _seed_threads_account_and_media(db_session, user.id)

    response = client.post(
        "/api/post-draft",
        json={
            "content": "Post com imagem",
            "theme": "teste",
            "channel": "threads",
            "media_id": media.id,
        },
        headers=user_headers,
    )

    assert response.status_code == 409
    body = response.json()["detail"]
    assert body["code"] == "media_not_supported"
    assert body["network"] == "Threads"
    assert body["action"] == "publish_text_only"


def test_post_draft_with_media_on_bluesky_does_not_return_409(client, db_session, user_headers):
    # O 409 só existe para redes sem suporte a mídia. No Bluesky a
    # requisição passa da checagem de mídia (e falha depois por falta de
    # conta/LLM — o que importa aqui é não ser 409 de mídia).
    user = db_session.query(User).filter(User.email == "user@pulse.com").first()
    media = _seed_threads_account_and_media(db_session, user.id)

    response = client.post(
        "/api/post-draft",
        json={
            "content": "Post com imagem",
            "theme": "teste",
            "channel": "bluesky",
            "media_id": media.id,
        },
        headers=user_headers,
    )

    assert response.status_code != 409


def test_calendar_item_with_media_on_threads_is_blocked_not_published(db_session):
    user = db_session.query(User).filter(User.email == "user@pulse.com").first()
    media = _seed_threads_account_and_media(db_session, user.id)

    # Agente em modo personalizado (calendário) e ativo.
    config = db_session.query(AgentConfig).filter_by(user_id=user.id).first()
    config.is_active = True
    config.scheduling_mode = "personalizado"

    item = EditorialItem(
        user_id=user.id,
        theme="teste",
        scheduled_date=datetime.utcnow() - timedelta(minutes=5),
        status="planejado",
        channel="threads",
        is_manual=True,
        manual_content="Texto manual com imagem",
        media_id=media.id,
    )
    db_session.add(item)
    db_session.commit()

    check_due_editorial_posts()

    db_session.expire_all()
    item_after = db_session.query(EditorialItem).filter_by(id=item.id).first()
    assert item_after.status == "falhou"

    failed = (
        db_session.query(PostHistory)
        .filter(
            PostHistory.user_id == user.id,
            PostHistory.status == "failed",
        )
        .all()
    )
    assert failed, "esperava um PostHistory de falha com o motivo"
    assert "Threads" in failed[-1].error_message
    assert "não publica imagens" in failed[-1].error_message
    # Nada foi publicado: nenhum PostHistory de sucesso para este item.
    assert (
        not db_session.query(PostHistory)
        .filter(
            PostHistory.user_id == user.id,
            PostHistory.status == "success",
        )
        .all()
    )
