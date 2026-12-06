"""Endpoint de capacidades das redes sociais (SPEC-02).

Expõe a matriz de capacidades (`app.social.capabilities`) para o
frontend não precisar duplicar limites e suporte a mídia.
"""

from fastapi import APIRouter

from app.social.capabilities import NETWORK_CAPABILITIES

router = APIRouter(tags=["Contas Sociais"])


@router.get(
    "/api/social/capabilities",
    summary="Capacidades das redes sociais",
    description="Retorna, por rede, o limite de caracteres e o suporte a mídia. "
    "É a fonte única de verdade usada pelo backend e pelo frontend.",
)
async def get_social_capabilities():
    return {"networks": NETWORK_CAPABILITIES}
