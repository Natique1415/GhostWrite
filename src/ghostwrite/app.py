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
from PyQt6.QtGui import QIcon

from ghostwrite.integration.hotkey_listener import HotkeyListener
from ghostwrite.ui.popup_window import PopupWindow
from ghostwrite.ui.preview_window import PreviewWindow
from ghostwrite.inference.llm_client import LLMClient
from ghostwrite.models.model_manager import IntegrityError, is_model_downloaded, download_model
from ghostwrite.models.model_registry import MODELS, is_downloaded
from ghostwrite.ui.model_selector import ModelSelectorWindow
from ghostwrite.inference.llm_service import llm_service
from ghostwrite.core import preferences, settings as Settings
from ghostwrite.ui.feedback import Feedback
from ghostwrite.ui.preferences import PreferencesDialog
from ghostwrite.ui.theme import ThemeManager, interface_font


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
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, False, "GhostWrite_SingleInstance")
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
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
    return QIcon(str(_resource_path("icon.ico")))


class GhostWrite(QObject):
    _progress = pyqtSignal(str)
    _transfer_progress = pyqtSignal(str, int)
    _finished = pyqtSignal(str, str)

    def __init__(self, app: QApplication):
        super().__init__()
        self._app = app
        self._icon = _load_icon()
        app.setWindowIcon(self._icon)
        app.setFont(interface_font())
        self._stopping = threading.Event()
        self._background = ThreadPoolExecutor(max_workers=1, thread_name_prefix="setup")
        self._cancel_job = threading.Event()
        self._active = None
        self._pending = Settings.get("pending_tier")
        self._target = self._pending or Settings.get("model_tier")
        self._working = False
        self._percent = None
        self._loading = False
        self._ready = False
        self._generating = False
        self._download_status = ""
        self._startup_status = "Starting…"
        self._notice = self._manual = None
        self._popup: PopupWindow | None = None
        self._preview: PreviewWindow | None = None
        self._selector: ModelSelectorWindow | None = None
        prefs = preferences.load()
        self._hotkey = HotkeyListener(self, key=prefs["key"])
        ThemeManager.set_light(prefs["light"])
        self._llm = LLMClient(self)
        self._tray = self._build_tray()
        self._tray.show()

        self._hotkey.triggered.connect(self._on_hotkey)
        self._hotkey.manual_requested.connect(self._enter_text)
        self._hotkey.failed.connect(self._notify_error)
        self._llm.token_ready.connect(self._on_token)
        self._llm.result_ready.connect(self._on_result_ready)
        self._llm.error_occurred.connect(self._on_llm_error)
        queued = Qt.ConnectionType.QueuedConnection
        self._progress.connect(self._on_progress, queued)
        self._transfer_progress.connect(self._on_progress, queued)
        self._finished.connect(self._finish, queued)
        app.aboutToQuit.connect(self.shutdown)

    def _build_tray(self):
        tray = QSystemTrayIcon(self._icon, self)
        tray.setToolTip("GhostWrite is starting…")
        self._menu = menu = QMenu()
        menu.addAction("GhostWrite").setEnabled(False)
        menu.addSeparator()
        self._status_action = menu.addAction("Starting…")
        self._status_action.setEnabled(False)
        self._retry_action = menu.addAction("Retry startup")
        self._retry_action.setVisible(False)
        self._retry_action.triggered.connect(lambda: self._begin(self._target))
        menu.addSeparator()
        self._model_action = menu.addAction(f"Model: {MODELS[self._target].label}")
        self._model_action.setEnabled(False)
        self._change_action = menu.addAction("Change Model…")
        self._change_action.triggered.connect(self._open_model_selector)
        menu.addSeparator()
        menu.addAction("Preferences…").triggered.connect(self._preferences)
        menu.addAction("Quit").triggered.connect(self._app.quit)
        tray.setContextMenu(menu)
        return tray

    def _preferences(self):
        dialog = PreferencesDialog(self._hotkey)
        if dialog.exec():
            self._refresh_status()
            if self._selector:
                self._selector.refresh_shortcut()
            if self._popup and self._popup.isVisible():
                self._popup.refresh_commands()
                self._popup._input.setFocus()

    def _refresh_status(self):
        if self._stopping.is_set():
            return
        if not self._ready:
            text = self._startup_status
        elif self._generating:
            text = "Processing…"
        else:
            text = self._download_status or f"Ready (Ctrl+Alt+{self._hotkey.key})"
        self._status_action.setText(text)
        self._tray.setToolTip(f"GhostWrite\n{text}")
        label = MODELS[self._active or self._target].label
        if self._pending and self._active:
            label += f" ({MODELS[self._pending].label} on restart)"
        self._model_action.setText(f"Model: {label}")
        self._change_action.setText("View progress…" if self._working else "Choose model…")
        self._retry_action.setEnabled(not self._working)

    def _notify_error(self, message):
        if not self._stopping.is_set():
            self._show_notice(message)

    def _show_notice(self, message):
        if self._notice:
            self._notice.close()
        self._notice = Feedback(message)
        self._notice.show()

    def _enter_text(self):
        if self._stopping.is_set():
            return
        if not self._ready:
            self._notify_error(self._startup_status)
            return
        if self._manual and self._manual.isVisible():
            self._manual.activateWindow()
            return
        self._manual = Feedback(
            "This app didn't expose the selection. Your clipboard is unchanged.", manual=True)
        self._manual.accepted.connect(self._submit_manual)
        self._manual.show()
        self._manual.activateWindow()

    def _submit_manual(self):
        self._on_hotkey(self._manual.editor.toPlainText())

    def shutdown(self):
        if self._stopping.is_set():
            return
        self._stopping.set()
        self._cancel_job.set()
        self._tray.hide()
        for window in (self._manual, self._notice):
            if window:
                window.close()
        self._llm.cancel()
        self._hotkey.stop()
        self._llm.shutdown()
        self._background.shutdown(wait=True, cancel_futures=True)
        llm_service.unload()
        log.info("shutdown_complete")

    def start(self):
        if self._working or self._ready or self._stopping.is_set():
            return
        if not Settings.is_configured() and not is_downloaded(self._target):
            self._startup_status = "Choose a model to start"
            self._refresh_status()
            self._open_model_selector()
            return
        self._begin(self._target)

    def _begin(self, tier):
        if self._working or self._stopping.is_set():
            return
        self._target = tier
        self._working = True
        self._loading = not self._ready
        self._cancel_job = threading.Event()
        self._retry_action.setVisible(False)
        self._on_progress("Checking model…")
        if self._loading:
            try:
                self._hotkey.start()
            except Exception as exc:
                log.warning("hotkey_failed error=%s", type(exc).__name__)
                self._finish("", f"Ctrl+Alt+{self._hotkey.key} is unavailable. Change it in tray preferences.")
                return
        self._background.submit(self._bootstrap)

    def _prepare(self, tier, *, cached_only=False):
        if not is_model_downloaded(tier, self._cancel_job):
            if cached_only:
                raise IntegrityError
            self._download(tier)
        if self._cancel_job.is_set():
            raise InterruptedError
        if self._loading:
            llm_service.load(status_cb=self._progress.emit, cancel=self._cancel_job, tier=tier)

    def _bootstrap(self):
        # Only one setup job is admitted until its queued completion is processed.
        tier = self._target
        try:
            previous = Settings.get("model_tier")
            if self._loading and tier == self._pending and tier != previous:
                try:
                    self._prepare(tier, cached_only=True)
                except InterruptedError:
                    raise
                except Exception as exc:
                    log.warning("switch_failed error=%s", type(exc).__name__)
                    self._progress.emit("Restoring previous model…")
                    tier = previous
                    self._prepare(tier, cached_only=True)
            else:
                self._prepare(tier)
        except Exception as exc:
            if self._stopping.is_set():
                return
            log.warning("setup_failed error=%s", type(exc).__name__)
            if self._cancel_job.is_set() or isinstance(exc, InterruptedError):
                message = "Setup cancelled. Retry to resume."
            elif isinstance(exc, IntegrityError):
                message = "Model verification failed. Retry to download a fresh copy."
            elif isinstance(exc, ConnectionError):
                message = "Download failed. Check your connection and retry."
            elif isinstance(exc, OSError) and exc.errno == 28:
                message = "Not enough disk space. Free some space and retry."
            else:
                message = "Could not prepare the model. Try another model or retry."
            self._finished.emit("", message)
        else:
            self._finished.emit(tier, "")

    def _finish(self, tier, error):
        if self._stopping.is_set():
            return
        if self._cancel_job.is_set() and not error:
            if self._loading:
                llm_service.unload()
            error = "Setup cancelled. Retry to resume."
        self._working = self._loading = False
        self._download_status = ""
        self._percent = None
        if not error:
            try:
                if not self._ready:
                    if not Settings.is_configured() or self._pending or Settings.get("model_tier") != tier:
                        Settings.activate(tier)
                    self._active, self._pending = tier, None
                    self._ready = True
                    log.info("model_ready")
                elif tier == self._active:
                    Settings.activate(tier)
                    self._pending = None
                else:
                    Settings.set("pending_tier", tier)
                    self._pending = tier
            except OSError as exc:
                if not self._ready:
                    llm_service.unload()
                log.warning("settings_failed error=%s", type(exc).__name__)
                error = "Cannot save settings. Check permissions and disk space, then retry."

        self._retry_action.setVisible(bool(error) and not self._ready)
        if error:
            self._startup_status = error
            message = error
            if not self._ready and not self._selector:
                self._open_model_selector()
            if not self._cancel_job.is_set():
                self._notify_error(error)
        elif tier != self._target:
            self._target = tier
            message = f"Switch failed. Restored {MODELS[tier].label}."
            self._notify_error(message)
        elif self._pending:
            message = f"Restart GhostWrite to use {MODELS[tier].label}."
            self._show_notice(message)
        else:
            message = f"Select text in another app and press Ctrl+Alt+{self._hotkey.key}."
        if self._selector:
            self._selector.complete(self._active, self._pending, message, error=bool(error))
        self._refresh_status()

    def _on_progress(self, status, percent=None):
        if self._stopping.is_set() or self._cancel_job.is_set():
            return
        self._percent = percent
        if self._ready:
            self._download_status = status
        else:
            self._startup_status = status
        if self._selector:
            self._selector.progress(status, percent)
        self._refresh_status()

    def _download(self, tier):
        label = f"Downloading {MODELS[tier].label}…"
        self._progress.emit(label)
        last = -1

        def progress(done, total):
            nonlocal last
            pct = int(done / total * 100)
            if pct != last:
                last = pct
                msg = f"{label} {pct}%  ({done / 1e6:.0f} of {total / 1e6:.0f} MB)"
                self._transfer_progress.emit(msg, pct)
                if done == total:
                    self._progress.emit("Verifying model…")

        download_model(tier, progress_cb=progress, cancel_flag=self._cancel_job)

    def _open_model_selector(self):
        if not self._selector or not self._selector.isVisible():
            self._selector = ModelSelectorWindow(
                active=self._active, pending=self._pending,
                selected=self._target if self._working or not self._ready else None,
            )
            self._selector.setWindowIcon(self._icon)
            self._selector.model_change_requested.connect(self._on_model_change_requested)
            self._selector.cancel_requested.connect(self._cancel_setup)
            if self._working:
                self._selector.progress(self._download_status or self._startup_status, self._percent)
            self._selector.show()
        self._selector.raise_()
        self._selector.activateWindow()

    def _cancel_setup(self):
        self._cancel_job.set()

    def _on_model_change_requested(self, tier):
        self._begin(tier)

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
        self._popup = PopupWindow(selected_text, model=MODELS[self._active or self._target])
        self._popup.preferences_requested.connect(self._preferences)
        self._popup.submitted.connect(self._on_prompt_submitted)
        self._popup.model_requested.connect(self._open_model_selector)
        self._popup.show()

    def _on_prompt_submitted(self, selected_text: str, prompt: str):
        if self._stopping.is_set() or self.sender() is not self._popup:
            return
        self._preview = PreviewWindow(selected_text, "", prompt, model=MODELS[self._active or self._target])
        self._preview.setScreen(self._popup.screen())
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
        self._llm.process(original, preferences.resolve(prompt), previous)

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
            self._preview.finish_generation(full_text)
        self._generating = False
        self._refresh_status()

    def _on_llm_error(self, msg):
        if self._preview and self._preview.isVisible():
            self._preview.show_failure(msg)
        self._generating = False
        self._refresh_status()


def main():
    _configure_logging()
    if sys.argv[1:] == ["--self-test"]:
        # Offline check for a packaged build. No tray, registration or user input.
        app = QApplication(sys.argv)
        try:
            from ghostwrite.integration.selection import automation
            automation()
            if _load_icon().isNull() or not is_model_downloaded("fast"):
                sys.exit(2)
            llm_service.load(tier="fast")
            result = "".join(llm_service.stream("She dont know where the keys are.", "/fix"))
            sys.exit(0 if "keys" in result.lower() else 3)
        except Exception as exc:
            log.error("self_test_failed error=%s", type(exc).__name__)
            sys.exit(4)
        finally:
            llm_service.unload()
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
