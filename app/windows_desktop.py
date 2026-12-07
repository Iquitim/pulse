"""Janela nativa do Pulse para Windows e ciclo de vida na bandeja."""

import ctypes
import os
import threading
import webbrowser


QUIT_WARNING = (
    "Ao sair, o Pulse deixa de verificar e publicar os posts agendados "
    "até que você abra o programa novamente. Deseja sair?"
)


class DesktopLifecycle:
    """Separa o fechar da janela do encerramento do servidor."""

    def __init__(self, window, url):
        self.window = window
        self.url = url
        self.tray_ready = threading.Event()
        self.stopping = threading.Event()
        self.tray = None
        self.notified = False

    def close_window(self):
        # pywebview interpreta False como "cancelar o fechamento".
        if self.stopping.is_set():
            return True
        if not self.tray_ready.is_set():
            return self.window.create_confirmation_dialog("Sair do Pulse", QUIT_WARNING)
        self.window.hide()
        if not self.notified:
            self.notified = True
            try:
                self.tray.notify("O Pulse ainda está rodando. Reabra pelo ícone na bandeja.", "Pulse")
            except Exception:  # a notificação é opcional
                pass
        return False

    def open_window(self, _icon=None, _item=None):
        if not self.stopping.is_set():
            self.window.show()
            self.window.restore()

    def open_browser(self, _icon=None, _item=None):
        if not self.stopping.is_set():
            webbrowser.open(self.url)

    def exit_from_tray(self, _icon=None, _item=None):
        if self.stopping.is_set():
            return
        self.open_window()
        if self.window.create_confirmation_dialog("Sair do Pulse", QUIT_WARNING):
            self.stopping.set()
            self.window.destroy()

    def run_tray(self):
        try:
            self.tray.run(setup=self.tray_setup)
        finally:
            self.tray_ready.clear()
            # Uma falha inesperada na bandeja não deixa o app escondido.
            if not self.stopping.is_set():
                self.open_window()

    def tray_setup(self, icon):
        if self.stopping.is_set():
            icon.stop()
            return
        icon.visible = True
        self.tray_ready.set()
        if self.stopping.is_set():
            self.tray_ready.clear()
            icon.stop()
            return
        print("[Pulse] Bandeja do Windows pronta.", flush=True)

    def stop_tray(self):
        self.stopping.set()
        if self.tray is not None:
            self.tray.stop()


def _hide_dedicated_console():
    """Nunca esconde o terminal de onde o programa foi chamado."""
    from ctypes import wintypes

    kernel = ctypes.windll.kernel32
    kernel.GetConsoleWindow.restype = wintypes.HWND
    processes = (wintypes.DWORD * 2)()
    if kernel.GetConsoleProcessList(processes, len(processes)) == 1:
        hwnd = kernel.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(wintypes.HWND(hwnd), 0)


def explain_desktop_error(message):
    """Explica a falha sem abrir o navegador automaticamente."""
    print(f"[Pulse] {message}", flush=True)
    ctypes.windll.user32.MessageBoxW(None, message, "Pulse", 0x10)


def run_desktop(url, data_dir, first_boot=False, activation=None):
    """Hospeda a mesma interface local em WebView2, sem bridge nativo de JS."""
    import pystray
    import webview
    from PIL import Image
    from app import paths

    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window(
        "Pulse",
        f"{url}/?pulse_desktop=1",
        width=1280,
        height=840,
        min_size=(480, 420),
        text_select=True,
        background_color="#111113",
    )
    desktop = DesktopLifecycle(window, url)
    window.events.closing += desktop.close_window

    def require_edge(renderer):
        # Não aceita o fallback silencioso do pywebview para o MSHTML.
        return renderer == "edgechromium"

    window.events.initialized += require_edge
    with Image.open(paths.resource_path("static/img/pulse_logo.png")) as img:
        logo = img.convert("RGBA")
        logo.thumbnail((64, 64))
    desktop.tray = pystray.Icon(
        "Pulse",
        logo,
        "Pulse — calendário editorial",
        menu=pystray.Menu(
            pystray.MenuItem("Abrir o Pulse", desktop.open_window, default=True),
            pystray.MenuItem("Abrir no navegador", desktop.open_browser),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair do Pulse", desktop.exit_from_tray),
        ),
    )
    tray_thread = threading.Thread(target=desktop.run_tray, name="PulseTray", daemon=True)
    started = threading.Event()
    loaded = threading.Event()
    activation_thread = activation.watch(desktop.stopping, loaded, desktop.open_window) if activation else None

    def show_ready():
        if not window.evaluate_js("Boolean(document.getElementById('landing-page'))"):
            return
        if not loaded.is_set():
            loaded.set()
            print("[Pulse] Interface carregada no WebView2.", flush=True)
            if not first_boot:
                _hide_dedicated_console()

    window.events.loaded += show_ready

    def on_start():
        if not window.events.shown.wait(30) or desktop.stopping.is_set():
            return
        tray_thread.start()
        started.set()
        if not loaded.wait(20) and not desktop.stopping.is_set():
            desktop.stopping.set()
            window.destroy()

    try:
        webview.start(
            on_start,
            gui="edgechromium",
            private_mode=False,
            storage_path=os.path.join(data_dir, "webview"),
        )
    finally:
        desktop.stop_tray()
        if activation_thread is not None:
            activation_thread.join(timeout=3)
        if started.is_set():
            tray_thread.join(timeout=5)
    if not loaded.is_set():
        raise RuntimeError("A interface não carregou no Microsoft Edge WebView2.")
