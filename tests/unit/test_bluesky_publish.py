"""Testes de regressão da SPEC-01: publicação de texto no Bluesky.

O publish() estava quebrado (só autenticava e retornava None). Estes
testes falham sem a correção e passam com ela.
"""

from unittest.mock import MagicMock, patch

import pytest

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
        with pytest.raises(ValueError, match="não autenticado"):
            network.publish("Olá, Bluesky!")


def test_publish_with_media_falls_back_to_text_when_upload_fails():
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
        result = network.publish_with_media("Texto com imagem", "/tmp/foto.png")

    # O fallback publica só o texto (não retorna None nem falha em silêncio).
    mock_client.send_post.assert_called_once()
    assert result["status"] == "success"
    assert result["uri"] is not None
