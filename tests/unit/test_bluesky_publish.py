"""Testes de regressão da SPEC-01: publicação de texto no Bluesky.

O publish() estava quebrado (só autenticava e retornava None). Estes
testes falham sem a correção e passam com ela.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.social.base import PublishRejected
from app.social.bluesky import BlueskyNetwork


def _network_with_mock_client():
    network = BlueskyNetwork("user.bsky.social", "app-password")
    mock_client = MagicMock()
    mock_result = MagicMock()
    mock_result.uri = "at://did:plc:123/app.bsky.feed.post/abc"
    mock_result.cid = "bafycid123"
    mock_client.send_post.return_value = mock_result
    network.client = mock_client
    return network, mock_client


def test_publish_calls_send_post_and_returns_uri_and_cid():
    network, mock_client = _network_with_mock_client()

    result = network.publish("Olá, Bluesky!")

    mock_client.send_post.assert_called_once_with(text="Olá, Bluesky!")
    assert result["status"] == "success"
    assert result["uri"] == "at://did:plc:123/app.bsky.feed.post/abc"
    assert result["cid"] == "bafycid123"


def test_publish_never_returns_none():
    network, _ = _network_with_mock_client()
    assert network.publish("Texto de teste") is not None


def test_publish_raises_when_authentication_fails():
    network = BlueskyNetwork("user.bsky.social", "senha-errada")
    with patch.object(network, "connect", return_value=False):
        with pytest.raises(PublishRejected, match="não autenticado"):
            network.publish("Olá, Bluesky!")


def test_publish_with_media_does_not_publish_text_when_upload_fails():
    network, mock_client = _network_with_mock_client()
    mock_client.upload_blob.side_effect = Exception("falha no upload")

    with patch(
        "builtins.open",
        MagicMock(
            return_value=MagicMock(
                __enter__=MagicMock(return_value=MagicMock(read=MagicMock(return_value=b"bytes"))),
                __exit__=MagicMock(return_value=False),
            )
        ),
    ):
        with pytest.raises(PublishRejected, match="preparar o anexo"):
            network.publish_with_media("Texto com imagem", "/tmp/foto.png")

    mock_client.send_post.assert_not_called()


def test_bluesky_connect_uses_explicit_timeout_with_real_sdk_transport(monkeypatch):
    import time
    import jwt
    from httpx import MockTransport, Response
    from atproto import Request
    from app.social import bluesky

    requests_seen = []
    handle = "pulse-qa.bsky.social"
    did = "did:plc:fakesession"
    token = jwt.encode({"sub": did, "exp": int(time.time()) + 3600}, "x" * 32)

    def respond(request):
        requests_seen.append((request.method, request.url.path))
        assert request.extensions["timeout"] == dict(connect=20.0, read=20.0, write=20.0, pool=20.0)
        if request.url.path.endswith("/com.atproto.server.createSession"):
            return Response(200, json={"accessJwt": token, "refreshJwt": token,
                                       "handle": handle, "did": did})
        if request.url.path.endswith("/app.bsky.actor.getProfile"):
            return Response(200, json={"handle": handle, "did": did})
        pytest.fail(f"Requisição inesperada: {request.method} {request.url.path}")

    def mock_request(**kwargs):
        return Request(transport=MockTransport(respond), trust_env=False, **kwargs)

    monkeypatch.setattr(bluesky, "Request", mock_request)
    network = BlueskyNetwork(handle, "fake-app-password")

    assert network.connect() is True
    assert network.client.me.handle == handle
    assert requests_seen == [("POST", "/xrpc/com.atproto.server.createSession"),
                             ("GET", "/xrpc/app.bsky.actor.getProfile")]


def test_bluesky_timeout_does_not_leave_client_or_log_credentials(monkeypatch, caplog):
    from httpx import MockTransport, ReadTimeout
    from atproto import Request
    from app.social import bluesky

    secret = "fake-credential-must-not-appear-in-logs"
    calls = []

    def time_out(request):
        calls.append(request.method)
        raise ReadTimeout(secret, request=request)

    def mock_request(**kwargs):
        return Request(transport=MockTransport(time_out), trust_env=False, **kwargs)

    monkeypatch.setattr(bluesky, "Request", mock_request)
    network = BlueskyNetwork("pulse-qa.bsky.social", secret)

    assert network.connect() is False
    assert network.client is None
    assert calls == ["POST"]
    assert "não respondeu a tempo" in caplog.text
    assert secret not in caplog.text



def test_bluesky_transport_can_initialize_with_socks_proxy():
    from atproto import Request

    request = Request(proxy="socks5://127.0.0.1:9")
    assert isinstance(request, Request)  # Constructor does not make a network request.
