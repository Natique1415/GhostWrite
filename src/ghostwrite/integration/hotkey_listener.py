"""
hotkey_listener.py

Pain point this solves:
  The keyboard listener must run in a background thread (it blocks).
  But all Qt UI work must happen on the main thread.

  Solution: HotkeyListener runs in a daemon thread and emits a
  Qt signal. PyQt6 automatically queues cross-thread signals, so
  the main thread picks it up safely.
"""

import threading
import time
import keyboard
from PyQt6.QtCore import QObject, pyqtSignal
from ghostwrite.integration.clipboard_manager import ClipboardManager


HOTKEY = "ctrl+alt+g"


class HotkeyListener(QObject):
    """
    Emits `triggered(selected_text)` whenever the global hotkey fires.
    Lives in the main thread; the actual keyboard.wait() runs in a daemon thread.
    """

    triggered = pyqtSignal(str)  # payload = selected text (may be empty)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._clipboard = ClipboardManager()
        self._lock = threading.Lock()  # prevent double-fire if user hammers the shortcut

    # ------------------------------------------------------------------
    # public
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Register hotkey and start background listener thread."""
        keyboard.add_hotkey(HOTKEY, self._on_hotkey_pressed)
        t = threading.Thread(target=keyboard.wait, daemon=True)
        t.start()
        print(f"[GhostWrite] Listening on {HOTKEY.upper()}")

    # ------------------------------------------------------------------
    # private
    # ------------------------------------------------------------------

    def _on_hotkey_pressed(self) -> None:
        """
        Called by the keyboard library on its own thread.
        We spin up another thread for the clipboard grab so we don't
        block the keyboard listener (which could miss key events).
        """
        t = threading.Thread(target=self._grab_and_emit, daemon=True)
        t.start()

    def _grab_and_emit(self) -> None:
        if not self._lock.acquire(blocking=False):
            return  # already processing a previous trigger — skip

        try:
            # tiny delay: let the OS fully release Ctrl+Alt+G keys
            # before we simulate Ctrl+C, otherwise we might get
            # a weird key combo in the foreground app
            time.sleep(0.1)

            selected_text = self._clipboard.get_selected_text()
            # emit to main thread via Qt's queued connection
            self.triggered.emit(selected_text)
        finally:
            self._lock.release()
