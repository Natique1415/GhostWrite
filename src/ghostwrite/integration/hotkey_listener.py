"""Own the keyboard registration and allow at most one selection capture."""

import logging
import threading

import keyboard
from PyQt6.QtCore import QObject, pyqtSignal

from ghostwrite.integration.clipboard_manager import ClipboardError, ClipboardManager


HOTKEY = "ctrl+alt+g"
log = logging.getLogger(__name__)


class HotkeyListener(QObject):
    triggered = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._clipboard = ClipboardManager()
        self._lock = threading.Lock()
        self._capture = None
        self._remove = None
        self._stopped = threading.Event()

    def start(self):
        if self._remove is None and not self._stopped.is_set():
            self._remove = keyboard.add_hotkey(HOTKEY, self._on_hotkey_pressed)

    def stop(self):
        self._stopped.set()
        if self._remove:
            try:
                self._remove()
            except Exception as exc:
                log.warning("hotkey_unregister_failed error=%s", type(exc).__name__)
            self._remove = None
        with self._lock:
            capture = self._capture
        if capture:
            capture.join()  # Finish any pending restore before exit.

    def _on_hotkey_pressed(self):
        with self._lock:
            if self._stopped.is_set() or (self._capture and self._capture.is_alive()):
                return
            self._capture = threading.Thread(target=self._grab_and_emit, name="clipboard")
            self._capture.start()

    def _grab_and_emit(self):
        try:
            text = self._clipboard.get_selected_text()
            if not self._stopped.is_set():
                self.triggered.emit(text)
        except Exception as exc:
            log.warning("selection_failed error=%s", type(exc).__name__)
            if not self._stopped.is_set():
                self.failed.emit(str(exc) if isinstance(exc, ClipboardError)
                                 else "Could not capture the selection. Try again.")
