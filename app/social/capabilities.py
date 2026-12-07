"""Capacidades das redes sociais suportadas pelo Pulse.

Fonte única de verdade sobre o que cada rede suporta (limite de
caracteres, suporte a mídia, tipos de mídia). Se um valor mudar, muda-se
aqui — backend e frontend leem deste módulo (o frontend, via o endpoint
``GET /api/social/capabilities``).

Limites verificados na documentação pública de cada rede.
"""

from typing import Dict

NETWORK_CAPABILITIES: Dict[str, dict] = {
    "bluesky": {
        "label": "Bluesky",
        "max_chars": 300,
        "supports_media": True,
        "media_types": ["image"],
        "supports_video": False,
    },
    "twitter": {
        "label": "Twitter / X",
        "max_chars": 280,
        "supports_media": False,
        "media_types": [],
        "supports_video": False,
    },
    "threads": {
        "label": "Threads",
        "max_chars": 500,
        "supports_media": False,
        "media_types": [],
        "supports_video": False,
    },
}

# Capacidades usadas quando a plataforma é desconhecida: o valor mais
# conservador, para nunca prometer o que não se sabe que funciona.
_DEFAULT_CAPABILITIES = {
    "label": "Rede desconhecida",
    "max_chars": 280,
    "supports_media": False,
    "media_types": [],
    "supports_video": False,
}


def get_capabilities(platform: str) -> dict:
    """Retorna uma cópia das capacidades da rede (ou o padrão seguro)."""
    return dict(NETWORK_CAPABILITIES.get(platform, _DEFAULT_CAPABILITIES))


def max_chars(platform: str) -> int:
    """Limite de caracteres da rede (280 para rede desconhecida)."""
    return get_capabilities(platform)["max_chars"]


def supports_media(platform: str) -> bool:
    """Se a rede aceita publicação com mídia pelo Pulse."""
    return get_capabilities(platform)["supports_media"]


def network_label(platform: str) -> str:
    """Nome de exibição da rede."""
    return get_capabilities(platform)["label"]
