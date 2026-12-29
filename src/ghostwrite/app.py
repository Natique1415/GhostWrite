"""
Windows application controller and entry point.
"""

import sys
import signal
import threading
import ctypes
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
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

    def __init__(self, app: QApplication):
        super().__init__()
        self._app  = app
        self._icon = _load_icon()
        self._cancel_download: list[bool] = [False]

        self._popup:    PopupWindow         | None = None
        self._preview:  PreviewWindow       | None = None
        self._selector: ModelSelectorWindow | None = None

        self._hotkey = HotkeyListener(self)
        self._llm    = LLMClient(self)

        self._tray = self._build_tray()
        self._tray.show()

        self._hotkey.triggered.connect(self._on_hotkey)
        self._llm.token_ready.connect(self._on_token)
        self._llm.result_ready.connect(self._on_result_ready)
        self._llm.error_occurred.connect(self._on_llm_error)

    # ------------------------------------------------------------------
    # tray
    # ------------------------------------------------------------------

    def _build_tray(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(self._icon, self)
        tray.setToolTip("GhostWrite — starting…")

        menu = QMenu()
        title = menu.addAction("GhostWrite")
        title.setEnabled(False)
        menu.addSeparator()

        self._status_action = menu.addAction("Starting…")
        self._status_action.setEnabled(False)
        menu.addSeparator()

        # current model indicator
        tier = Settings.get("model_tier")
        self._model_action = menu.addAction(f"Model: {MODELS[tier].label}")
        self._model_action.setEnabled(False)

        change_model = menu.addAction("Change Model…")
        change_model.triggered.connect(self._open_model_selector)
        menu.addSeparator()

        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(self._on_quit)

        tray.setContextMenu(menu)
        return tray

    def _set_tray_status(self, text: str):
        self._status_action.setText(text)
        self._tray.setToolTip(f"GhostWrite — {text.lower()}")

    def _set_tray_ready(self):
        self._set_tray_status("Ready  •  Ctrl+Alt+G")

    def _set_tray_busy(self):
        self._set_tray_status("Processing…")

    def _on_quit(self):
        self._cancel_download[0] = True
        self._app.quit()

    # ------------------------------------------------------------------
    # model selector
    # ------------------------------------------------------------------

    def _open_model_selector(self):
        if self._selector:
            self._selector.close()
        self._selector = ModelSelectorWindow()
        self._selector.model_change_requested.connect(self._on_model_change_requested)
        self._selector.show()

    def _on_model_change_requested(self, tier: str):
        # Update tray label immediately
        self._model_action.setText(f"Model: {MODELS[tier].label} (on next launch)")

        # If already downloaded just confirm and done
        if is_model_downloaded(tier):
            self._tray.showMessage(
                "GhostWrite",
                f"Switched to {MODELS[tier].label}. Restart to apply.",
                QSystemTrayIcon.MessageIcon.Information, 3000
            )
            return

        # Download in background while current model keeps running
        self._tray.showMessage(
            "GhostWrite",
            f"Downloading {MODELS[tier].label} model ({MODELS[tier].size_mb}MB) in background…",
            QSystemTrayIcon.MessageIcon.Information, 4000
        )
        threading.Thread(
            target=self._download_new_model,
            args=(tier,),
            daemon=True
        ).start()

    def _download_new_model(self, tier: str):
        try:
            def progress(done, total):
                if total > 0:
                    pct = int(done / total * 100)
                    mb  = done // (1024 * 1024)
                    tot = total // (1024 * 1024)
                    msg = f"Downloading {MODELS[tier].label}… {pct}%  ({mb}/{tot}MB)"
                    QTimer.singleShot(0, lambda m=msg: self._set_tray_status(m))

            download_model(tier, progress_cb=progress, cancel_flag=self._cancel_download)

            QTimer.singleShot(0, lambda: (
                self._set_tray_ready(),
                self._tray.showMessage(
                    "GhostWrite",
                    f"{MODELS[tier].label} model ready. Restart GhostWrite to use it.",
                    QSystemTrayIcon.MessageIcon.Information, 4000
                )
            ))
        except InterruptedError:
            QTimer.singleShot(0, self._set_tray_ready)
        except ConnectionError as e:
            QTimer.singleShot(0, lambda: self._tray.showMessage(
                "GhostWrite", f"Download failed: {e}",
                QSystemTrayIcon.MessageIcon.Critical, 5000
            ))

    # ------------------------------------------------------------------
    # bootstrap
    # ------------------------------------------------------------------

    def start(self):
        self._hotkey.start()
        threading.Thread(target=self._bootstrap, daemon=True).start()

    def _bootstrap(self):
        try:
            tier = Settings.get("model_tier")

            if not is_model_downloaded(tier):
                QTimer.singleShot(0, lambda: self._set_tray_status("Downloading model… 0%"))
                download_model(
                    tier,
                    progress_cb=self._on_download_progress,
                    cancel_flag=self._cancel_download,
                )

            llm_service.load(
                status_cb=lambda msg: QTimer.singleShot(0, lambda m=msg: self._set_tray_status(m))
            )
            QTimer.singleShot(0, self._set_tray_ready)

        except InterruptedError:
            QTimer.singleShot(0, lambda: self._set_tray_status("Download cancelled"))
        except ConnectionError as e:
            QTimer.singleShot(0, lambda: self._tray.showMessage(
                "GhostWrite — Download failed",
                f"{e}\n\nQuit and reopen to retry.",
                QSystemTrayIcon.MessageIcon.Critical, 6000
            ))
        except Exception as e:
            QTimer.singleShot(0, lambda: self._tray.showMessage(
                "GhostWrite — Error", str(e),
                QSystemTrayIcon.MessageIcon.Critical, 5000
            ))

    def _on_download_progress(self, done: int, total: int):
        if total > 0:
            pct = int(done / total * 100)
            mb  = done // (1024 * 1024)
            tot = total // (1024 * 1024)
            msg = f"Downloading model… {pct}%  ({mb}/{tot} MB)"
            QTimer.singleShot(0, lambda m=msg: self._set_tray_status(m))

    # ------------------------------------------------------------------
    # hotkey
    # ------------------------------------------------------------------

    def _on_hotkey(self, selected_text: str):
        if not selected_text.strip():
            return
        if not llm_service.is_loaded:
            self._tray.showMessage(
                "GhostWrite", "Model is still loading — please wait.",
                QSystemTrayIcon.MessageIcon.Information, 2000
            )
            return

        if self._popup:   self._popup.close()
        if self._preview: self._preview.close()

        self._popup = PopupWindow(selected_text)
        self._popup.submitted.connect(self._on_prompt_submitted)
        self._popup.show()

    def _on_prompt_submitted(self, selected_text: str, prompt: str):
        self._set_tray_busy()
        self._preview = PreviewWindow(
            original_text=selected_text,
            result_text="",
            prompt_used=prompt,
        )
        self._preview.show_loading("Thinking…")
        self._preview.retry_requested.connect(self._on_retry)
        self._preview.show()
        self._llm.process(original=selected_text, prompt=prompt)

    def _on_retry(self, original: str, previous: str, retry_prompt: str):
        self._set_tray_busy()
        self._llm.process(original=original, prompt=retry_prompt, previous=previous)

    def _on_token(self, token: str):
        if self._preview and self._preview.isVisible():
            self._preview.append_token(token)

    def _on_result_ready(self, full_text: str):
        if self._preview and self._preview.isVisible():
            self._preview.hide_loading()
        self._set_tray_ready()

    def _on_llm_error(self, msg: str):
        if self._preview and self._preview.isVisible():
            self._preview.hide_loading()
            self._preview.update_result(f"Error: {msg}")
        self._set_tray_ready()


# ---------------------------------------------------------------------------

def main():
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
