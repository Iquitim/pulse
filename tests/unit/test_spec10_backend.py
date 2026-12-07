"""Testes do backend da SPEC-10.

- O modo recorrente não repete o mesmo tema em seguida (``choose_theme``).
- O Markdown exportado grava a rede real, nunca uma rede fixa.
- Item do calendário que falha guarda o motivo legível (``failure_reason``).
"""

import os
from datetime import datetime

from app import database
from app.database import EditorialItem, save_post_to_markdown
from app.scheduler import _mark_item_failed, choose_theme


def test_choose_theme_single_theme():
    assert choose_theme(["python"]) == "python"


def test_choose_theme_empty():
    assert choose_theme([]) is None


def test_choose_theme_avoids_last_theme():
    themes = ["python", "fastapi", "ia"]
    for _ in range(50):
        assert choose_theme(themes, last_theme="python") != "python"


def test_choose_theme_all_same_returns_last():
    # Se só existe um tema distinto, não há como evitar a repetição.
    assert choose_theme(["python", "python"], last_theme="python") == "python"


def test_mark_item_failed_sets_reason(db_session):
    item = EditorialItem(user_id=1, theme="Teste", scheduled_date=datetime(2030, 1, 1, 10, 0, 0), status="planejado")
    db_session.add(item)
    db_session.commit()

    _mark_item_failed(item, "Nenhuma conta conectada para threads.")
    assert item.status == "falhou"
    assert item.failure_reason == "Nenhuma conta conectada para threads."


def _new_markdown_files(before):
    posts_dir = os.path.join(database.BASE_DIR, "posts")
    after = set(os.listdir(posts_dir)) if os.path.isdir(posts_dir) else set()
    return [os.path.join(posts_dir, name) for name in sorted(after - before)]


def test_markdown_records_real_network():
    posts_dir = os.path.join(database.BASE_DIR, "posts")
    before = set(os.listdir(posts_dir)) if os.path.isdir(posts_dir) else set()
    try:
        save_post_to_markdown("conteúdo de teste", "tema-teste", "informativo", network="threads")
        created = _new_markdown_files(before)
        assert len(created) == 1
        with open(created[0], encoding="utf-8") as f:
            content = f.read()
        assert "**Rede Social:** Threads" in content
        assert "Bluesky" not in content
    finally:
        for path in _new_markdown_files(before):
            os.remove(path)


def test_markdown_without_network_does_not_lie():
    posts_dir = os.path.join(database.BASE_DIR, "posts")
    before = set(os.listdir(posts_dir)) if os.path.isdir(posts_dir) else set()
    try:
        save_post_to_markdown("conteúdo de teste", "tema-teste", "informativo")
        created = _new_markdown_files(before)
        assert len(created) == 1
        with open(created[0], encoding="utf-8") as f:
            content = f.read()
        assert "**Rede Social:** Não informada" in content
    finally:
        for path in _new_markdown_files(before):
            os.remove(path)
