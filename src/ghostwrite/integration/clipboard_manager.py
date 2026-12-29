"""
clipboard_manager.py

Pain point this solves:
  We can't "read" selected text directly on Windows.
  The only reliable cross-app method is:
    1. Save whatever's already on the clipboard
    2. Simulate Ctrl+C (copies selected text)
    3. Read the clipboard
    4. Restore the original clipboard content

  This way the user never notices their clipboard was touched.
"""

import time
import pyperclip
import keyboard


class ClipboardManager:

    COPY_WAIT_SEC = 0.15  # time to wait for the app to respond to Ctrl+C

    def get_selected_text(self) -> str:
        """
        Grab whatever the user has selected in the active window.
        Returns empty string if nothing was selected.
        """
        # --- save current clipboard ---
        try:
            saved_clipboard = pyperclip.paste()
        except Exception:
            saved_clipboard = ""

        # clear clipboard so we can detect whether Ctrl+C actually copied anything
        pyperclip.copy("")

        # IMPORTANT: the keyboard library leaves Ctrl and Alt in a
        # "pressed" state after detecting Ctrl+Alt+G.
        # If we simulate Ctrl+C now, the OS sees Ctrl+Alt+C → nothing happens.
        # Explicitly release all modifiers first.
        for key in ("ctrl", "alt", "g", "shift"):
            try:
                keyboard.release(key)
            except Exception:
                pass

        time.sleep(0.05)  # let the OS process the releases

        # now simulate a clean Ctrl+C
        keyboard.press_and_release("ctrl+c")

        # give the target app time to process the copy
        time.sleep(self.COPY_WAIT_SEC)

        # read the result
        selected_text = pyperclip.paste()

        # --- restore clipboard ---
        # small delay before restoring so the app doesn't fight us
        time.sleep(0.05)
        try:
            pyperclip.copy(saved_clipboard)
        except Exception:
            pass

        return selected_text

    def copy_to_clipboard(self, text: str) -> None:
        """Copy final AI result to clipboard so user can paste."""
        pyperclip.copy(text)
