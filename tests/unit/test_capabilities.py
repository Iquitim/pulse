"""Testes da SPEC-02: capacidades por rede como fonte única de verdade."""

from app.agent import _truncate_to_limit
from app.social import capabilities
from app.social.bluesky import BlueskyNetwork
from app.social.threads import ThreadsNetwork
from app.social.twitter import TwitterNetwork


def test_capabilities_matrix():
    assert capabilities.max_chars("bluesky") == 300
    assert capabilities.max_chars("twitter") == 280
    assert capabilities.max_chars("threads") == 500

    assert capabilities.supports_media("bluesky") is True
    assert capabilities.supports_media("twitter") is False
    assert capabilities.supports_media("threads") is False

    assert capabilities.network_label("bluesky") == "Bluesky"
    assert capabilities.network_label("threads") == "Threads"


def test_unknown_platform_uses_safe_defaults():
    assert capabilities.max_chars("rede_qualquer") == 280
    assert capabilities.supports_media("rede_qualquer") is False


def test_drivers_expose_capabilities_from_matrix():
    assert BlueskyNetwork("h", "p").max_chars == 300
    assert BlueskyNetwork("h", "p").supports_media is True
    assert TwitterNetwork({}).max_chars == 280
    assert TwitterNetwork({}).supports_media is False
    assert ThreadsNetwork({}).max_chars == 500
    assert ThreadsNetwork({}).supports_media is False


def test_truncate_keeps_short_text():
    assert _truncate_to_limit("Olá mundo", 280) == "Olá mundo"


def test_truncate_cuts_at_word_boundary_with_ellipsis():
    text = "um dois três quatro cinco seis sete oito nove dez"
    result = _truncate_to_limit(text, 20)
    assert len(result) <= 20
    assert result.endswith("…")
    # Não corta no meio da palavra: o texto antes de "…" termina numa palavra.
    assert not result[:-1].endswith(" ")


def test_truncate_without_spaces_cuts_at_limit():
    result = _truncate_to_limit("a" * 50, 10)
    assert result == "a" * 9 + "…"
