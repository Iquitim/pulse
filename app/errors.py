"""Erros compreensíveis (SPEC-06).

Mapeia exceções de publicação, LLM e rede para respostas estruturadas
``{code, message, next_step}`` em português simples — nunca stack trace,
nunca HTTP 500 nu para falhas de fluxo esperado.

Os logs continuam técnicos; só a UI recebe esta versão.
"""

import logging
from typing import Optional

from fastapi import HTTPException

logger = logging.getLogger(__name__)

# Códigos de erro estáveis que o frontend usa para decidir o que mostrar.
CODE_LLM_UNAVAILABLE = "llm_unavailable"
CODE_LLM_NOT_CONFIGURED = "llm_not_configured"
CODE_PUBLISH_FAILED = "publish_failed"
CODE_NO_SOCIAL_ACCOUNT = "no_social_account"
CODE_DAILY_LIMIT = "daily_limit"
CODE_INTERNAL = "internal_error"


def api_error(status_code: int, code: str, message: str, next_step: Optional[str] = None) -> HTTPException:
    """HTTPException com corpo estruturado {code, message, next_step}."""
    detail = {"code": code, "message": message}
    if next_step:
        detail["next_step"] = next_step
    return HTTPException(status_code=status_code, detail=detail)


def llm_error(exc: Exception) -> HTTPException:
    """Falha ao falar com a IA: 503 com causa e próximo passo.

    ``ValueError("Nenhum servidor LLM ativo...")`` é falha de
    configuração (o usuário ainda não conectou um servidor); qualquer
    outra exceção é indisponibilidade do provedor.
    """
    text = str(exc)
    if "Nenhum servidor LLM ativo" in text:
        return api_error(
            503,
            CODE_LLM_NOT_CONFIGURED,
            "Nenhum servidor de IA está configurado.",
            "Adicione e ative um servidor de IA em Configurações.",
        )
    logger.error(f"Falha ao falar com a IA: {exc}")
    return api_error(
        503,
        CODE_LLM_UNAVAILABLE,
        "Não consegui falar com a IA agora. Tente novamente em instantes.",
        "Se o problema persistir, verifique o servidor em Configurações.",
    )


def publish_error(platform_label: str, errors: list) -> HTTPException:
    """Todas as contas falharam ao publicar: 502 com o motivo legível."""
    cause = "; ".join(errors) if errors else "motivo desconhecido"
    return api_error(
        502,
        CODE_PUBLISH_FAILED,
        f"Não consegui publicar no {platform_label}. Motivo: {cause}",
        "O post foi salvo como rascunho — tente novamente.",
    )


def extract_detail(detail) -> dict:
    """Normaliza o ``detail`` de uma resposta de erro para o frontend.

    Aceita string (legado) ou dict estruturado; sempre devolve
    ``{code, message, next_step}``.
    """
    if isinstance(detail, dict):
        return {
            "code": detail.get("code", CODE_INTERNAL),
            "message": detail.get("message", str(detail)),
            "next_step": detail.get("next_step"),
        }
    return {"code": CODE_INTERNAL, "message": str(detail), "next_step": None}


# --- Helpers nomeados (SPEC-06) -------------------------------------------
# Um helper por situação de fluxo esperado, para as rotas não montarem o
# corpo estruturado na mão. São os mesmos helpers da implementação
# paralela da SPEC-06; todos devolvem HTTPException com ``detail`` igual a
# ``{code, message, next_step}``. Causas técnicas nunca vazam para a UI.

_INTERNAL_MARKERS = ("Traceback", 'File "', "line ", ".py:", "sqlalchemy", "psycopg")


def _safe_cause(exc: BaseException, limit: int = 200) -> str:
    """Causa curta e legível; esconde detalhes internos."""
    cause = str(exc).strip() or exc.__class__.__name__
    if any(marker in cause for marker in _INTERNAL_MARKERS):
        return "erro inesperado na rede social"
    return cause[:limit]


def error_body(code: str, message: str, next_step: str) -> dict:
    """Corpo estruturado de erro para respostas da API."""
    return {"code": code, "message": message, "next_step": next_step}


def http_error(status_code: int, code: str, message: str, next_step: str) -> HTTPException:
    """HTTPException com corpo estruturado (vira `detail` na resposta)."""
    return HTTPException(status_code=status_code, detail=error_body(code, message, next_step))


def friendly_cause(exc: BaseException, limit: int = 200) -> str:
    """Causa curta e legível para exibir ao usuário (sem detalhes internos)."""
    return _safe_cause(exc, limit)


def unexpected_error(exc: BaseException) -> HTTPException:
    """Erro verdadeiramente inesperado: 500 genérico, sem vazar detalhes."""
    logger.error(f"Erro inesperado: {exc}")
    return http_error(
        500,
        "unexpected_error",
        "Aconteceu um erro inesperado. Tente novamente.",
        "Se o erro persistir, tente de novo em alguns minutos.",
    )


def llm_unavailable(exc: BaseException, provider: Optional[str] = None) -> HTTPException:
    """Falha ao falar com a IA (servidor fora do ar, sem servidor ativo)."""
    who = f" ({provider})" if provider else ""
    logger.error(f"LLM indisponível{who}: {exc}")
    return http_error(
        502,
        CODE_LLM_UNAVAILABLE,
        f"Não consegui falar com a IA agora{who}. Verifique o servidor em Configurações.",
        "Abra Configurações → Servidor de IA e use o botão 'Testar conexão'.",
    )


def publish_failed(exc: BaseException, network_label: str) -> HTTPException:
    """Falha ao publicar: 502 com a causa simples e o próximo passo."""
    cause = _safe_cause(exc)
    logger.error(f"Falha ao publicar no {network_label}: {exc}")
    return http_error(
        502,
        CODE_PUBLISH_FAILED,
        f"Não consegui publicar no {network_label}. Motivo: {cause}. O post foi salvo como rascunho — tente novamente.",
        "Abra a Biblioteca, edite o rascunho e tente publicar de novo.",
    )


def daily_limit(limit: int, plan_tier: str) -> HTTPException:
    """Limite diário de publicações do plano atingido."""
    return http_error(
        400,
        CODE_DAILY_LIMIT,
        f"Você já publicou {limit} posts hoje (plano {plan_tier}). O próximo fica agendado para amanhã.",
        "Aguarde até amanhã ou faça upgrade do plano.",
    )


def text_too_long(length: int, limit: int, network_label: str) -> HTTPException:
    """Texto acima do limite de caracteres da rede."""
    over = length - limit
    return http_error(
        400,
        "text_too_long",
        f"{length}/{limit} — {over} caracteres acima do limite do {network_label}.",
        "Use o botão 'Encurtar com IA' ou edite o texto.",
    )


def no_social_account() -> HTTPException:
    """Nenhuma conta conectada para publicar."""
    return http_error(
        400,
        CODE_NO_SOCIAL_ACCOUNT,
        "Nenhuma rede social conectada para publicar.",
        "Conecte uma conta em Configurações → Redes sociais.",
    )


def no_theme() -> HTTPException:
    """Geração sem nenhum tema cadastrado."""
    return http_error(
        400,
        "no_theme",
        "Configure ao menos um tema no painel para gerar um post.",
        "Cadastre um tema em Configurações.",
    )


def empty_content() -> HTTPException:
    """Tentativa de publicar conteúdo vazio."""
    return http_error(
        400,
        "empty_content",
        "O conteúdo do post não pode estar vazio.",
        "Escreva ou gere o texto do post antes de publicar.",
    )


def media_not_found() -> HTTPException:
    """media_id informado não pertence ao usuário."""
    return http_error(
        400,
        "media_not_found",
        "A mídia informada não foi encontrada.",
        "Anexe a imagem novamente.",
    )


def metrics_sync_failed(exc: BaseException) -> HTTPException:
    """Falha ao sincronizar métricas de engajamento."""
    logger.error(f"Falha ao sincronizar métricas: {exc}")
    return http_error(
        502,
        "metrics_sync_failed",
        "Não consegui sincronizar as métricas agora.",
        "Tente novamente em alguns instantes.",
    )
