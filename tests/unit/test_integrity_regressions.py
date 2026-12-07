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
    account.publish_with_media.assert_called_once_with("texto", str(file), "image/png")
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
    from app.social.bluesky import BlueskyNetwork
    import pytest

    file = tmp_path / "photo"
    file.write_bytes(b"photo")
    account = BlueskyNetwork("test", "password")
    account.client = Mock()
    account.client.upload_blob.side_effect = OSError("upload indisponível")
    account.publish = Mock()
    with pytest.raises(OSError):
        account.publish_with_media("texto", str(file))
    account.publish.assert_not_called()
