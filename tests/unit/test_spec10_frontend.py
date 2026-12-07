"""Testes estáticos da SPEC-10 (responsividade e acessibilidade).

Os critérios de CSS/HTML/JS não têm como ser verificados por teste de
API — estes testes leem os arquivos e garantem que as regras continuam
lá: foco visível, prefers-reduced-motion, aria-live nos toasts,
aria-label nos botões só-ícone, visão de lista do calendário no celular
e o botão de aprovação em lote.
"""

import os

from app.database import BASE_DIR


def _read(rel_path):
    with open(os.path.join(BASE_DIR, rel_path), encoding="utf-8") as f:
        return f.read()


def test_focus_visible_and_reduced_motion_in_base_css():
    css = _read("static/css/base.css")
    assert ":focus-visible" in css
    assert "prefers-reduced-motion" in css


def test_toast_container_announces_to_screen_readers():
    js = _read("static/js/logger.js")
    assert 'setAttribute(\'aria-live\', \'polite\')' in js or 'aria-live' in js


def test_icon_only_calendar_buttons_have_labels():
    js = _read("static/js/ui/calendar.js")
    for label in (
        'aria-label="Produzir rascunho"',
        'aria-label="Reagendar para amanhã no mesmo horário"',
        'aria-label="Editar agendamento"',
        'aria-label="Excluir agendamento"',
    ):
        assert label in js


def test_calendar_list_view_on_mobile():
    css = _read("static/css/calendar.css")
    assert "@media (max-width: 768px)" in css
    assert "tr:not(:has(.cell-notes-container))" in css
    assert "min-width: 0 !important" in css


def test_sticky_actions_visible_without_hover():
    css = _read("static/css/calendar.css")
    assert "@media (hover: none)" in css


def test_batch_approval_button_exists():
    html = _read("templates/components/tab_library.html")
    assert 'id="btn-approve-all-drafts"' in html
    js = _read("static/js/api/posts.js")
    assert "approveAllDrafts" in js
    assert "Postar todos os rascunhos" in js


def test_failed_item_shows_reason_and_reschedule():
    js = _read("static/js/ui/calendar.js")
    assert "failure_reason" in js
    assert "Falhou — " in js
    assert "btn-reschedule-calendar" in js
    api_js = _read("static/js/api/calendar.js")
    assert "rescheduleCalendarItem" in api_js


def test_char_counter_announces_to_screen_readers():
    html = _read("templates/components/tab_editor.html")
    assert 'aria-live="polite"' in html
