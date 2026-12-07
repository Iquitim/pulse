from pathlib import Path
from unittest.mock import Mock

from app import database, paths
from app.database import AgentConfig, MediaAsset, PostHistory, SocialAccount, User


def test_init_db_preserves_personal_prompt_and_persona(db_session):
    config = db_session.query(AgentConfig).first()
    config.system_prompt = "Escreva como Silvano, respeitando minhas orientações."
    config.persona_description = "Minha persona personalizada"
    db_session.commit()
    for _ in range(2):
        database.init_db()
        db_session.refresh(config)
        assert config.system_prompt == "Escreva como Silvano, respeitando minhas orientações."
        assert config.persona_description == "Minha persona personalizada"


def seed_account_and_media(db, data_dir):
    user = db.query(User).filter_by(email="user@pulse.com").one()
    db.add(SocialAccount(
        user_id=user.id, platform="bluesky", account_handle="test",
        encrypted_credentials="fake", is_connected=True,
    ))
    rel = "uploads/test/post.png"
    media = MediaAsset(user_id=user.id, filename="post.png", original_name="post.png",
                       mime_type="image/png", file_size=4, storage_path=rel)
    db.add(media)
    db.commit()
    file = data_dir / rel
    file.parent.mkdir(parents=True)
    file.write_bytes(b"test")
    return media, file


def test_manual_uses_packaged_data_and_no_ai(client, db_session, user_headers, monkeypatch, tmp_path):
    from app.routes import posts

    data_dir = tmp_path / "data"
    media, file = seed_account_and_media(db_session, data_dir)
    monkeypatch.setattr(paths, "data_dir", lambda: str(data_dir))
    monkeypatch.setattr(paths, "is_packaged", lambda: True)
    monkeypatch.setattr(database, "save_post_to_markdown", Mock())
    account = Mock(supports_media=True)
    account.publish_with_media.return_value = {"uri": "at://post", "cid": "test"}
    monkeypatch.setattr(posts, "get_social_network_client", Mock(return_value=account))
    analyze = Mock(side_effect=AssertionError("conteúdo manual não deve ir para IA"))
    monkeypatch.setattr(posts.agent, "analyze_post_quality", analyze)
    post = {"content": "texto", "theme": "tema", "channel": "bluesky", "media_id": media.id}

    response = client.post("/api/post-draft", headers=user_headers, json=post)
    assert response.status_code == 200
    account.publish_with_media.assert_called_once()
    content, published_path, mime = account.publish_with_media.call_args.args
    assert (content, Path(published_path), mime) == ("texto", file, "image/png")
    account.publish.assert_not_called()
    analyze.assert_not_called()
    assert db_session.query(PostHistory).filter_by(status="success").one().quality_score is None

    file.unlink()
    response = client.post("/api/post-draft", headers=user_headers, json=post)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "media_not_found"
    assert account.publish_with_media.call_count == 1
    account.publish.assert_not_called()


def test_windows_activation_isolated_by_profile_and_port(tmp_path):
    from app.windows_activation import activation_name

    a = tmp_path / "a"
    same = a / ".." / "a"
    name = activation_name(a, 8765)
    assert name.startswith("Local\\Pulse.Desktop.Activation.")
    assert name == activation_name(same, 8765)
    assert name != activation_name(tmp_path / "b", 8765)
    assert name != activation_name(a, 8766)


def test_bluesky_media_failure_never_falls_back_to_text(tmp_path):
    from app.social.base import PublishRejected
    from app.social.bluesky import BlueskyNetwork
    import pytest

    file = tmp_path / "photo"
    file.write_bytes(b"photo")
    account = BlueskyNetwork("test", "password")
    account.client = Mock()
    account.client.upload_blob.side_effect = OSError("upload indisponível")
    account.publish = Mock()
    with pytest.raises(PublishRejected):
        account.publish_with_media("texto", str(file))
    account.publish.assert_not_called()


def _seed_due_item(db, destinations):
    from datetime import datetime, timedelta
    from app.database import EditorialItem

    user = db.query(User).filter_by(email="user@pulse.com").one()
    user.plan_tier = "desk"
    config = db.query(AgentConfig).filter_by(user_id=user.id).one()
    config.is_active = True
    config.scheduling_mode = "personalizado"
    for name in destinations:
        db.add(SocialAccount(user_id=user.id, platform="bluesky", account_handle=name,
                             encrypted_credentials=name, is_connected=True))
    item = EditorialItem(user_id=user.id, theme="Manual: texto original...", channel="bluesky",
                         scheduled_date=datetime.utcnow() - timedelta(minutes=1),
                         is_manual=True, manual_content="texto original", status="planejado")
    db.add(item)
    db.commit()
    return item


def test_calendar_retry_only_contacts_rejected_account(client, db_session, user_headers, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from app import scheduler
    from app.social.base import PublishRejected

    item = _seed_due_item(db_session, ["primeira", "segunda"])
    first = Mock()
    first.publish.return_value = {"uri": "at://one"}
    second = Mock()
    second.publish.side_effect = [PublishRejected("conta bloqueada"), {"uri": "at://two"}]
    analyze = Mock()
    monkeypatch.setattr(scheduler.agent, "analyze_post_quality", analyze)
    monkeypatch.setattr(scheduler, "get_social_network_client",
                        lambda _, creds: {"primeira": first, "segunda": second}[creds])
    monkeypatch.setattr(database, "save_post_to_markdown", Mock())

    scheduler.check_due_editorial_posts()
    db_session.refresh(item)
    assert item.status == "falhou"
    assert "parte das contas" in item.failure_reason
    request = {"theme": item.theme, "channel": "bluesky", "is_manual": True,
               "manual_content": "texto alterado", "scheduled_date": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
    response = client.put(f"/api/calendar/{item.id}", json=request, headers=user_headers)
    assert response.status_code == 409

    request["manual_content"] = "texto original"
    request["theme"] = "Manual: texto original..."
    response = client.put(f"/api/calendar/{item.id}", json=request, headers=user_headers)
    assert response.status_code == 200, response.json()
    db_session.refresh(item)
    item.scheduled_date = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()

    scheduler.check_due_editorial_posts()
    db_session.refresh(item)
    assert item.status == "publicado"
    assert item.failure_reason is None
    first.publish.assert_called_once_with("texto original")
    assert second.publish.call_count == 2
    assert db_session.query(PostHistory).filter_by(status="success").count() == 2
    analyze.assert_not_called()


def test_calendar_timeout_is_not_automatically_retried(db_session, monkeypatch):
    from app import scheduler

    item = _seed_due_item(db_session, ["sem-confirmacao"])
    publisher = Mock()
    publisher.publish.side_effect = TimeoutError()
    monkeypatch.setattr(scheduler, "get_social_network_client", lambda *_: publisher)
    scheduler.check_due_editorial_posts()
    db_session.refresh(item)
    assert item.status == "falhou"
    assert "não foi confirmado" in item.failure_reason

    # Even a reschedule from an older client cannot resend an ambiguous attempt.
    item.status = "planejado"
    db_session.commit()
    scheduler.check_due_editorial_posts()
    publisher.publish.assert_called_once()
    db_session.refresh(item)
    assert item.status == "falhou"


def test_missing_scheduled_media_never_posts_text(db_session, monkeypatch, tmp_path):
    from app import scheduler

    item = _seed_due_item(db_session, ["primeira"])
    media = MediaAsset(user_id=item.user_id, filename="post.png", original_name="post.png",
                       mime_type="image/png", file_size=4, storage_path="uploads/missing.png")
    db_session.add(media)
    db_session.flush()
    item.media_id = media.id
    db_session.commit()
    monkeypatch.setattr(paths, "storage_path", lambda *_: str(tmp_path / "missing.png"))
    factory = Mock()
    monkeypatch.setattr(scheduler, "get_social_network_client", factory)
    scheduler.check_due_editorial_posts()
    db_session.refresh(item)
    assert item.status == "falhou"
    assert "imagem anexada" in item.failure_reason
    factory.assert_not_called()


def test_scheduler_status_never_probes_accounts_or_llm(client, db_session, user_headers, monkeypatch):
    from app import agent
    from app.routes.social import status
    from app.database import LLMServer

    user = db_session.query(User).filter_by(email="user@pulse.com").one()
    db_session.add(LLMServer(user_id=user.id, name="Modelo", provider="openai_compatible",
                             model="modelo", base_url="http://127.0.0.1:9000/v1", is_active=True))
    db_session.add(SocialAccount(user_id=user.id, platform="bluesky", account_handle="test",
                                  encrypted_credentials="fake", is_connected=True))
    db_session.commit()
    llm, social = Mock(), Mock()
    monkeypatch.setattr(agent, "test_connection", llm)
    monkeypatch.setattr(status, "get_social_network_client", social)

    for _ in range(3):
        response = client.get("/api/status/scheduler", headers=user_headers)
        assert response.status_code == 200
        assert set(response.json()) == {"active", "mode", "next_run"}
    llm.assert_not_called()
    social.assert_not_called()
