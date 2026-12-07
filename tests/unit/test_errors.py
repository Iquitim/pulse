"""Testes de erros compreensíveis (SPEC-06).

Toda falha de fluxo esperado vira resposta estruturada
{code, message, next_step} em português — nunca 500 nu.
"""

import pytest

from app import errors


def test_api_error_has_structured_body():
    exc = errors.api_error(503, "llm_unavailable", "IA fora do ar.", "Tente novamente.")
    assert exc.status_code == 503
    assert exc.detail == {
        "code": "llm_unavailable",
        "message": "IA fora do ar.",
        "next_step": "Tente novamente.",
    }


def test_api_error_without_next_step():
    exc = errors.api_error(400, "x", "msg")
    assert exc.detail == {"code": "x", "message": "msg"}


def test_llm_error_not_configured():
    exc = errors.llm_error(ValueError("Nenhum servidor LLM ativo está configurado."))
    assert exc.status_code == 503
    assert exc.detail["code"] == errors.CODE_LLM_NOT_CONFIGURED
    assert "Configurações" in exc.detail["next_step"]


def test_llm_error_provider_down():
    exc = errors.llm_error(ConnectionError("timeout"))
    assert exc.status_code == 503
    assert exc.detail["code"] == errors.CODE_LLM_UNAVAILABLE
    assert "Tente novamente" in exc.detail["message"]


def test_publish_error_saves_draft_message():
    exc = errors.publish_error("Bluesky", ["bluesky: auth falhou"])
    assert exc.status_code == 502
    assert exc.detail["code"] == errors.CODE_PUBLISH_FAILED
    assert "Bluesky" in exc.detail["message"]
    assert "auth falhou" in exc.detail["message"]
    assert "rascunho" in exc.detail["next_step"]


def test_extract_detail_from_dict():
    out = errors.extract_detail({"code": "a", "message": "m", "next_step": "n"})
    assert out == {"code": "a", "message": "m", "next_step": "n"}


def test_extract_detail_from_string():
    out = errors.extract_detail("mensagem simples")
    assert out["message"] == "mensagem simples"
    assert out["next_step"] is None
