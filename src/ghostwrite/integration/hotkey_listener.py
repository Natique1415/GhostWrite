"""Own the keyboard registration and allow at most one selection capture."""

from ctypes.wintypes import MSG
import logging
import threading

import win32con
import win32gui
from PyQt6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, pyqtSignal

from ghostwrite.integration.clipboard_manager import ClipboardError, ClipboardManager, SelectionUnavailable


HOTKEY_ID = 0x4757
MOD_NOREPEAT = 0x4000
MODIFIERS = win32con.MOD_CONTROL | win32con.MOD_ALT | MOD_NOREPEAT
log = logging.getLogger(__name__)


class _HotkeyFilter(QAbstractNativeEventFilter):
    """Receive thread-local WM_HOTKEY messages on the Qt event loop."""

    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.identifier = HOTKEY_ID

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            msg = MSG.from_address(int(message))
            if not msg.hWnd and msg.message == win32con.WM_HOTKEY and msg.wParam == self.identifier:
                self.callback()
                return True, 0
        return False, 0


class HotkeyListener(QObject):
    triggered = pyqtSignal(str)
    failed = pyqtSignal(str)
    manual_requested = pyqtSignal()

    def __init__(self, parent=None, *, key="G"):
        super().__init__(parent)
        self._clipboard = ClipboardManager()
        self.key = self._clipboard.trigger_key = key
        self._lock = threading.Lock()
        self._capture = None
        self._filter = _HotkeyFilter(self._on_hotkey_pressed)
        self._registered = False
        self._stopped = threading.Event()

    def start(self):
        if self._registered or self._stopped.is_set():
            return
        app = QCoreApplication.instance()
        if app is None:
            raise RuntimeError("Hotkey registration requires the Qt event loop")
        win32gui.RegisterHotKey(None, HOTKEY_ID, MODIFIERS, ord(self.key))
        app.installNativeEventFilter(self._filter)
        self._registered = True

    def configure(self, key, persist):
        # Reserve the new key before releasing the old one. A conflict or a
        # failed preferences write must leave the working shortcut intact.
        old = self._filter.identifier
        new = HOTKEY_ID + int(old == HOTKEY_ID)
        changed = key != self.key
        if changed:
            win32gui.RegisterHotKey(None, new, MODIFIERS, ord(key))
        try:
            persist()
        except Exception:
            if changed:
                win32gui.UnregisterHotKey(None, new)
            raise
        if changed:
            if self._registered:
                self._filter.identifier = new
                win32gui.UnregisterHotKey(None, old)
            else:
                win32gui.UnregisterHotKey(None, new)
            self.key = key
            self._clipboard.trigger_key = key

    def stop(self):
        self._stopped.set()
        if self._registered:
            QCoreApplication.instance().removeNativeEventFilter(self._filter)
            try:
                win32gui.UnregisterHotKey(None, self._filter.identifier)
            except win32gui.error as exc:
                log.warning("hotkey_unregister_failed error=%s", type(exc).__name__)
            self._registered = False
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
        except SelectionUnavailable:
            if not self._stopped.is_set():
                self.manual_requested.emit()
        except Exception as exc:
            log.warning("selection_failed error=%s", type(exc).__name__)
            if not self._stopped.is_set():
                self.failed.emit(str(exc) if isinstance(exc, ClipboardError)
                                 else "Could not capture the selection. Try again.")
