"""
Windows application controller and entry point.
"""

import ctypes
import logging
import os
import signal
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap, QColor, QPainter

from ghostwrite.integration.hotkey_listener import HotkeyListener
from ghostwrite.ui.popup_window import PopupWindow
from ghostwrite.ui.preview_window import PreviewWindow
from ghostwrite.inference.llm_client import LLMClient
from ghostwrite.models.model_manager import is_model_downloaded, download_model
from ghostwrite.models.model_registry import MODELS
from ghostwrite.ui.model_selector import ModelSelectorWindow
from ghostwrite.inference.llm_service import llm_service
from ghostwrite.core import settings as Settings


log = logging.getLogger("ghostwrite")


def _configure_logging():
    # Only fixed event names and exception classes. Never log exception text,
    # selected text, model responses, paths or prompts.
    try:
        folder = Path(os.environ["LOCALAPPDATA"]) / "GhostWrite"
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(folder / "events.log", maxBytes=128_000, backupCount=1)
    except (KeyError, OSError):
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def ensure_single_instance():
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "GhostWrite_SingleInstance")
    if ctypes.windll.kernel32.GetLastError() == 183:
        ctypes.windll.user32.MessageBoxW(
            0,
            "GhostWrite is already running.\nCheck your system tray.",
            "GhostWrite",
            0x40
        )
        sys.exit(0)
    return mutex


def _resource_path(filename: str) -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / filename
    return Path(__file__).parent / filename


def _load_icon() -> QIcon:
    ico_path = _resource_path("icon.ico")
    if ico_path.exists():
        return QIcon(str(ico_path))
    px = QPixmap(22, 22)
    px.fill(QColor(0, 0, 0, 0))
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#5865f2"))
    p.setPen(QColor(0, 0, 0, 0))
    p.drawEllipse(2, 2, 18, 18)
    p.end()
    return QIcon(px)


class GhostWrite(QObject):
    _progress = pyqtSignal(str)
    _startup_finished = pyqtSignal(str)
    _download_finished = pyqtSignal(str, bool)

    def __init__(self, app: QApplication):
        super().__init__()
        self._app = app
        self._icon = _load_icon()
        self._stopping = threading.Event()
        self._background = ThreadPoolExecutor(max_workers=1, thread_name_prefix="setup")
        self._loading = False
        self._ready = False
        self._generating = False
        self._download_status = ""
        self._startup_status = "Starting…"
        self._popup: PopupWindow | None = None
        self._preview: PreviewWindow | None = None
        self._selector: ModelSelectorWindow | None = None
        self._hotkey = HotkeyListener(self)
        self._llm = LLMClient(self)
        self._tray = self._build_tray()
        self._tray.show()

        self._hotkey.triggered.connect(self._on_hotkey)
        self._hotkey.failed.connect(self._notify_error)
        self._llm.token_ready.connect(self._on_token)
        self._llm.result_ready.connect(self._on_result_ready)
        self._llm.error_occurred.connect(self._on_llm_error)
        queued = Qt.ConnectionType.QueuedConnection
        self._progress.connect(self._on_progress, queued)
        self._startup_finished.connect(self._on_startup_finished, queued)
        self._download_finished.connect(self._on_download_finished, queued)
        app.aboutToQuit.connect(self.shutdown)

    def _build_tray(self):
        tray = QSystemTrayIcon(self._icon, self)
        tray.setToolTip("GhostWrite — starting…")
        self._menu = menu = QMenu()
        menu.addAction("GhostWrite").setEnabled(False)
        menu.addSeparator()
        self._status_action = menu.addAction("Starting…")
        self._status_action.setEnabled(False)
        self._retry_action = menu.addAction("Retry startup")
        self._retry_action.setVisible(False)
        self._retry_action.triggered.connect(self.start)
        menu.addSeparator()
        tier = Settings.get("model_tier")
        self._model_action = menu.addAction(f"Model: {MODELS[tier].label}")
        self._model_action.setEnabled(False)
        self._change_action = menu.addAction("Change Model…")
        self._change_action.triggered.connect(self._open_model_selector)
        menu.addSeparator()
        menu.addAction("Quit").triggered.connect(self._app.quit)
        tray.setContextMenu(menu)
        return tray

    def _refresh_status(self):
        if self._stopping.is_set():
            return
        if not self._ready:
            text = self._startup_status
        elif self._generating:
            text = "Processing…"
        else:
            text = self._download_status or "Ready  •  Ctrl+Alt+G"
        self._status_action.setText(text)
        self._tray.setToolTip(f"GhostWrite — {text}")
        self._change_action.setEnabled(not self._loading and not self._download_status)
        self._retry_action.setEnabled(not self._loading and not self._download_status)

    def _notify_error(self, message):
        if not self._stopping.is_set():
            self._tray.showMessage("GhostWrite", message, QSystemTrayIcon.MessageIcon.Warning, 5000)

    def shutdown(self):
        if self._stopping.is_set():
            return
        self._stopping.set()
        self._tray.hide()
        self._llm.cancel()
        self._hotkey.stop()
        self._llm.shutdown()
        self._background.shutdown(wait=True, cancel_futures=True)
        llm_service.unload()
        log.info("shutdown_complete")

    def start(self):
        if self._loading or self._ready or self._stopping.is_set():
            return
        self._loading = True
        self._retry_action.setVisible(False)
        self._startup_status = "Starting…"
        self._refresh_status()
        try:
            self._hotkey.start()
        except Exception as exc:
            log.warning("hotkey_failed error=%s", type(exc).__name__)
            self._on_startup_finished("Could not register Ctrl+Alt+G. Retry from the tray.")
            return
        self._background.submit(self._bootstrap)

    def _bootstrap(self):
        try:
            tier = Settings.get("model_tier")
            if not is_model_downloaded(tier):
                self._download(tier)
            llm_service.load(status_cb=self._progress.emit, cancel=self._stopping, tier=tier)
        except Exception as exc:
            if not self._stopping.is_set():
                log.warning("startup_failed error=%s", type(exc).__name__)
                reason = "Download failed" if isinstance(exc, ConnectionError) else "Model setup failed"
                self._startup_finished.emit(f"{reason}. Retry from the tray.")
        else:
            self._startup_finished.emit("")

    def _on_startup_finished(self, error):
        if self._stopping.is_set():
            return
        self._loading = False
        self._ready = not error
        self._retry_action.setVisible(bool(error))
        if error:
            self._startup_status = error
            self._notify_error(error)
        else:
            log.info("model_ready")
        self._refresh_status()

    def _on_progress(self, status):
        if self._loading:
            self._startup_status = status
        else:
            self._download_status = status
        self._refresh_status()

    def _download(self, tier):
        label = f"Downloading {MODELS[tier].label}…"
        self._progress.emit(label)
        last = -1

        def progress(done, total):
            nonlocal last
            if total > 0 and (pct := int(done / total * 100)) != last:
                last = pct
                self._progress.emit(f"{label} {pct}%")

        download_model(tier, progress_cb=progress, cancel_flag=self._stopping)

    def _open_model_selector(self):
        if self._selector:
            self._selector.close()
        self._selector = ModelSelectorWindow()
        self._selector.model_change_requested.connect(self._on_model_change_requested)
        self._selector.show()

    def _on_model_change_requested(self, tier):
        if self._stopping.is_set():
            return
        self._model_action.setText(f"Model: {MODELS[tier].label} (on next launch)")
        if is_model_downloaded(tier):
            self._on_download_finished(tier, True)
        else:
            self._download_status = "Starting download…"
            self._refresh_status()
            self._background.submit(self._download_new_model, tier)

    def _download_new_model(self, tier):
        try:
            self._download(tier)
        except Exception as exc:
            if not self._stopping.is_set():
                log.warning("model_download_failed error=%s", type(exc).__name__)
                self._download_finished.emit(tier, False)
        else:
            self._download_finished.emit(tier, True)

    def _on_download_finished(self, tier, success):
        if self._stopping.is_set():
            return
        self._download_status = ""
        self._refresh_status()
        if success:
            self._tray.showMessage("GhostWrite", f"{MODELS[tier].label} ready. Restart to apply.")
        else:
            self._notify_error("Download failed. Try again from the tray.")

    def _on_hotkey(self, selected_text: str):
        if self._stopping.is_set():
            return
        if not self._ready:
            self._notify_error(self._startup_status)
            return
        if not selected_text.strip():
            self._notify_error("Select text in the active app and try again.")
            return
        if self._popup:
            self._popup.close()
        if self._preview:
            self._preview.close()
        self._popup = PopupWindow(selected_text)
        self._popup.submitted.connect(self._on_prompt_submitted)
        self._popup.show()

    def _on_prompt_submitted(self, selected_text: str, prompt: str):
        if self._stopping.is_set() or self.sender() is not self._popup:
            return
        self._preview = PreviewWindow(selected_text, "", prompt)
        self._preview.show_loading("Thinking…")
        self._preview.retry_requested.connect(self._on_retry)
        self._preview.cancel_requested.connect(self._cancel_generation)
        self._preview.show()
        self._process(selected_text, prompt)

    def _on_retry(self, original: str, previous: str, retry_prompt: str):
        if self.sender() is self._preview and not self._generating:
            self._process(original, retry_prompt, previous)

    def _process(self, original, prompt, previous=""):
        self._generating = True
        self._refresh_status()
        self._llm.process(original, prompt, previous)

    def _cancel_generation(self):
        if self.sender() is self._preview and self._generating:
            self._llm.cancel()
            self._generating = False
            self._refresh_status()

    def _on_token(self, token):
        if self._preview and self._preview.isVisible():
            self._preview.append_token(token)

    def _on_result_ready(self, full_text):
        if self._preview and self._preview.isVisible():
            self._preview.hide_loading()
        self._generating = False
        self._refresh_status()

    def _on_llm_error(self, msg):
        if self._preview and self._preview.isVisible():
            self._preview.show_failure(msg)
        self._generating = False
        self._refresh_status()


def main():
    _configure_logging()
    _mutex = ensure_single_instance()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wakeup = QTimer()
    wakeup.start(200)
    wakeup.timeout.connect(lambda: None)

    gw = GhostWrite(app)
    gw.start()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
