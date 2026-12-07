"""Testes do contrato da janela desktop, sem depender de uma sessão gráfica."""

from unittest.mock import Mock

from app import windows_desktop as desktop


def test_close_after_tray_is_ready_hides_without_stopping():
    window = Mock()
    session = desktop.DesktopLifecycle(window, "http://127.0.0.1:8765")
    session.tray = Mock()
    session.tray_setup(session.tray)
    assert session.close_window() is False
    assert session.close_window() is False
    assert window.hide.call_count == 2
    session.tray.notify.assert_called_once()
    window.destroy.assert_not_called()
    assert not session.stopping.is_set()
    session.open_window()
    window.show.assert_called_once()
    window.restore.assert_called_once()


def test_close_before_tray_is_available_asks_instead_of_leaving_hidden():
    window = Mock()
    window.create_confirmation_dialog.return_value = False
    session = desktop.DesktopLifecycle(window, "http://127.0.0.1:8765")
    assert session.close_window() is False
    window.hide.assert_not_called()
    window.create_confirmation_dialog.assert_called_once_with("Sair do Pulse", desktop.QUIT_WARNING)


def test_tray_exit_requires_confirmation_and_allows_destroy():
    window = Mock()
    window.create_confirmation_dialog.side_effect = [False, True]
    session = desktop.DesktopLifecycle(window, "http://127.0.0.1:8765")
    session.tray = Mock()
    session.exit_from_tray()
    window.destroy.assert_not_called()
    assert not session.stopping.is_set()

    session.exit_from_tray()
    window.destroy.assert_called_once()
    assert session.stopping.is_set()
    assert session.close_window() is True
    session.stop_tray()
    session.tray.stop.assert_called_once()


def test_browser_is_only_opened_by_explicit_tray_action(monkeypatch):
    opener = Mock()
    monkeypatch.setattr(desktop.webbrowser, "open", opener)
    session = desktop.DesktopLifecycle(Mock(), "http://127.0.0.1:8765")
    session.tray = Mock()
    session.tray_setup(session.tray)
    session.close_window()
    opener.assert_not_called()
    session.open_browser()
    opener.assert_called_once_with("http://127.0.0.1:8765")
