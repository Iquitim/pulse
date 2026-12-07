"""Testes da extração tolerante de JSON da análise de qualidade (SPEC-06).

O regex antigo (\\{[^{}]*\\}) quebrava quando uma sugestão continha "}".
"""

import pytest

from app.agent import _extract_quality_json


def test_plain_json():
    data = _extract_quality_json('{"clareza": 80, "sugestoes": ["a"]}')
    assert data["clareza"] == 80


def test_json_with_text_around():
    raw = 'Claro! Segue a avaliação:\n{"clareza": 70, "gancho": 60}\nEspero que ajude.'
    data = _extract_quality_json(raw)
    assert data["clareza"] == 70
    assert data["gancho"] == 60


def test_json_in_markdown_fence():
    raw = '```json\n{"clareza": 90, "sugestoes": ["melhore o gancho"]}\n```'
    data = _extract_quality_json(raw)
    assert data["clareza"] == 90


def test_suggestion_with_closing_brace():
    # Chave "}" dentro de uma string — o regex antigo cortava aqui.
    raw = '{"clareza": 80, "sugestoes": ["Comece com uma pergunta, como \\"o que você faria se...?\\" } e continue"]}'
    data = _extract_quality_json(raw)
    assert data["sugestoes"][0].endswith("continue")


def test_no_json_raises():
    with pytest.raises(ValueError):
        _extract_quality_json("não há JSON aqui")


def test_invalid_json_raises():
    with pytest.raises(ValueError):
        _extract_quality_json('{"clareza": }')
