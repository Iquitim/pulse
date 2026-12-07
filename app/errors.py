"""Erros compreensíveis (SPEC-06, SDD Geral §6.2.7 e §6.8.2).

Toda falha de fluxo esperado vira um corpo estruturado::

    {"code": ..., "message": ..., "next_step": ...}

em português, sem stack trace e sem detalhes internos. Os logs continuam
técnicos; a UI recebe só este corpo — e sempre com causa e próximo passo.

Regras:
- nunca HTTP 500 para fluxo esperado (auth da rede, limite, mídia,
  LLM indisponível): essas falhas são 4xx/502 com corpo estruturado;
- 500 fica só para o verdadeiramente inesperado, com mensagem genérica.
"""

import logging
from typing import Optional

from fastapi import HTTPException

logger = logging.getLogger(__name__)

# Causas técnicas que nunca devem vazar para a UI (nomes de exceção,
# caminhos, trechos de stack). Se a causa contiver uma delas, ela é
# substituída por uma frase genérica.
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
        "llm_unavailable",
        f"Não consegui falar com a IA agora{who}. Verifique o servidor em Configurações.",
        "Abra Configurações → Servidor de IA e use o botão 'Testar conexão'.",
    )


def publish_failed(exc: BaseException, network_label: str) -> HTTPException:
    """Falha ao publicar: 502 com a causa simples e o próximo passo."""
    cause = _safe_cause(exc)
    logger.error(f"Falha ao publicar no {network_label}: {exc}")
    return http_error(
        502,
        "publish_failed",
        f"Não consegui publicar no {network_label}. Motivo: {cause}. O post foi salvo como rascunho — tente novamente.",
        "Abra a Biblioteca, edite o rascunho e tente publicar de novo.",
    )


def daily_limit(limit: int, plan_tier: str) -> HTTPException:
    """Limite diário de publicações do plano atingido."""
    return http_error(
        400,
        "daily_limit",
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
        "no_social_account",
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
