import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit
from unittest.mock import Mock

import pytest

from app import security
from app.database import SocialAccount, User
from app.routes.social import oauth_twitter
from app.social import twitter


def _configure(client, admin_headers):
    response = client.put("/api/admin/global-settings", headers=admin_headers, json={
        "twitter_client_id": "test-client", "twitter_client_secret": "test-secret",
        "twitter_redirect_uri": "http://testserver/api/social/twitter/callback",
    })
    assert response.status_code == 200


def test_x_pkce_callback_uses_the_correct_verifier_and_user_token(
    client, db_session, user_headers, admin_headers, monkeypatch,
):
    _configure(client, admin_headers)
    token_response = Mock()
    token_response.json.return_value = {"access_token": "fake", "refresh_token": "fake-refresh", "expires_in": 7200}
    exchange = Mock(return_value=token_response)
    monkeypatch.setattr(oauth_twitter.requests, "post", exchange)
    sdk = Mock()
    sdk.get_me.return_value.data.username = "pulse_test"
    sdk.get_me.return_value.data.id = 123
    client_factory = Mock(return_value=sdk)
    monkeypatch.setattr(oauth_twitter.tweepy, "Client", client_factory)

    response = client.post("/api/social/twitter/login", headers=user_headers)
    assert response.status_code == 200, response.json()
    auth_url = response.json()["authorization_url"]
    assert "fake" not in auth_url and "test-secret" not in auth_url
    query = parse_qs(urlsplit(auth_url).query)
    assert query["code_challenge_method"] == ["S256"]

    callback = client.get("/api/social/twitter/callback", params={"code": "external-code", "state": query["state"][0]})
    assert "twitter_connected" in callback.text
    assert "pulse_x_oauth=" in callback.headers["set-cookie"]
    data = exchange.call_args.kwargs["data"]
    digest = hashlib.sha256(data["code_verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == query["code_challenge"][0]
    client_factory.assert_called_once_with(bearer_token="fake")
    sdk.get_me.assert_called_once_with(user_auth=False)
    account = db_session.query(SocialAccount).filter_by(platform="twitter").one()
    account_user = db_session.query(User).filter_by(email="user@pulse.com").one()
    assert account.user_id == account_user.id and account.account_handle == "@pulse_test"
    creds = json.loads(security.decrypt_value(account.encrypted_credentials))
    assert creds["app_user_id"] == account_user.id
    assert creds["twitter_user_id"] == "123"


def test_x_callback_rejects_an_unmatched_state(client, user_headers, admin_headers, monkeypatch):
    _configure(client, admin_headers)
    assert client.post("/api/social/twitter/login", headers=user_headers).status_code == 200
    exchange = Mock()
    monkeypatch.setattr(oauth_twitter.requests, "post", exchange)
    callback = client.get("/api/social/twitter/callback", params={"code": "fake", "state": "different"})
    assert "twitter_connected" not in callback.text
    exchange.assert_not_called()


@pytest.mark.parametrize("oauth1", [False, True])
def test_x_publish_selects_the_matching_authentication(oauth1, monkeypatch):
    creds = {"access_token": "test-token", "expires_at": time.time() + 3600}
    if oauth1:
        creds.update(api_key="key", api_secret="secret", access_token_secret="token-secret")
    sdk = Mock()
    sdk.create_tweet.return_value.data = {"id": "42"}
    factory = Mock(return_value=sdk)
    monkeypatch.setattr(twitter.tweepy, "Client", factory)
    result = twitter.TwitterNetwork(creds).publish("texto de teste")
    assert result["cid"] == "42"
    if oauth1:
        sdk.get_me.assert_called_once_with()
    else:
        sdk.get_me.assert_called_once_with(user_auth=False)
    sdk.create_tweet.assert_called_once_with(text="texto de teste", user_auth=oauth1)


def test_x_refresh_saves_new_credentials_for_the_correct_pulse_user(db_session, monkeypatch):
    from app.database import SystemSetting

    user = db_session.query(User).filter_by(email="user@pulse.com").one()
    credentials = {"app_user_id": user.id, "account_handle": "@test",
                   "access_token": "old", "refresh_token": "old-refresh", "twitter_user_id": "777"}
    account = SocialAccount(user_id=user.id, platform="twitter", account_handle="@test", is_connected=True,
                            encrypted_credentials=security.encrypt_value(json.dumps(credentials)))
    db_session.add_all([account, SystemSetting(key="twitter_client_id", value="test-client")])
    db_session.commit()
    response = Mock(status_code=200)
    response.json.return_value = {"access_token": "new", "refresh_token": "new-refresh", "expires_in": 3600}
    monkeypatch.setattr(twitter.requests, "post", Mock(return_value=response))
    twitter.TwitterNetwork(credentials).refresh_oauth_token()
    db_session.refresh(account)
    updated = json.loads(security.decrypt_value(account.encrypted_credentials))
    assert updated["access_token"] == "new" and updated["refresh_token"] == "new-refresh"
    assert updated["app_user_id"] == user.id and updated["twitter_user_id"] == "777"
