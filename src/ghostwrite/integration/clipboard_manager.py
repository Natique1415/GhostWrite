"""Capture a Windows selection without clearing or polling the previous text."""

import ctypes
import time
from contextlib import contextmanager

import keyboard
import psutil
import pyperclip
import win32api
import win32clipboard as clipboard
import win32con
import win32gui
import win32process

from ghostwrite.integration.selection import selected_text

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.GlobalAlloc.argtypes = (ctypes.c_uint, ctypes.c_size_t)
_kernel.GlobalAlloc.restype = ctypes.c_void_p
_kernel.GlobalLock.argtypes = (ctypes.c_void_p,)
_kernel.GlobalLock.restype = ctypes.c_void_p
_kernel.GlobalUnlock.argtypes = (ctypes.c_void_p,)
_kernel.GlobalFree.argtypes = (ctypes.c_void_p,)
_kernel.GlobalFree.restype = ctypes.c_void_p


class ClipboardError(Exception):
    """Safe explanation for the user. Never include clipboard data."""


class SelectionUnavailable(ClipboardError):
    """The source app did not expose a selection without using the clipboard."""


@contextmanager
def _open(hwnd):
    for _ in range(25):
        try:
            clipboard.OpenClipboard(hwnd)
            break
        except clipboard.error:
            time.sleep(0.01)
    else:
        raise ClipboardError("Clipboard busy. Try again.")
    try:
        yield
    finally:
        clipboard.CloseClipboard()


def _snapshot():
    # Only copy known HGLOBAL formats. GDI handles and private objects need
    # format-specific ownership rules and must never be treated as bytes.
    supported = {
        clipboard.CF_UNICODETEXT, clipboard.CF_TEXT, clipboard.CF_OEMTEXT,
        clipboard.CF_LOCALE, clipboard.CF_DIB, clipboard.CF_DIBV5,
    }
    formats = []
    fmt = clipboard.EnumClipboardFormats(0)
    while fmt:
        formats.append(fmt)
        fmt = clipboard.EnumClipboardFormats(fmt)
    data = {}
    for fmt in formats:
        if fmt == clipboard.CF_BITMAP and clipboard.CF_DIB in formats:
            continue  # Windows synthesizes the bitmap from the DIB.
        if fmt not in supported:
            if fmt < 0xC000 or clipboard.GetClipboardFormatName(fmt) not in {
                "HTML Format", "Rich Text Format", "Rich Text Format Without Objects",
                "PNG", "UTF8_STRING", "text/html", "text/plain",
                # Chromium adds these memory-backed formats to ordinary text copies.
                "Chromium Web Custom MIME Data Format", "Chromium internal source RFH token",
                "Chromium internal source URL",
            }:
                raise ClipboardError("Clipboard contains an unsupported format. Copy plain text first.")
        raw = clipboard.GetGlobalMemory(clipboard.GetClipboardDataHandle(fmt))
        if not raw:
            raise ClipboardError("Could not preserve clipboard contents.")
        data[fmt] = raw
    return data


def _write_format(fmt, raw):
    # These buffers already include any terminators. Passing bytes directly
    # to pywin32 can append another terminator on every round trip.
    handle = _kernel.GlobalAlloc(win32con.GHND, len(raw))
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        ptr = _kernel.GlobalLock(handle)
        if not ptr:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(ptr, raw, len(raw))
        finally:
            _kernel.GlobalUnlock(handle)
        clipboard.SetClipboardData(fmt, handle)  # Windows now owns the allocation.
    except BaseException:
        _kernel.GlobalFree(handle)
        raise


def _restore(data):
    clipboard.EmptyClipboard()
    failed = False
    for fmt, raw in data.items():
        try:
            _write_format(fmt, raw)
        except Exception:
            failed = True  # Still try the remaining formats.
    if failed:
        raise ClipboardError("Some clipboard formats could not be restored.")


class ClipboardManager:
    trigger_key = "G"

    def get_selected_text(self) -> str:
        target = win32gui.GetForegroundWindow()
        if not target:
            return ""
        # Never manufacture key-up events for keys the user is still holding.
        for _ in range(100):
            if not any(win32api.GetAsyncKeyState(k) & 0x8000 for k in (
                win32con.VK_CONTROL, win32con.VK_MENU, win32con.VK_SHIFT, ord(self.trigger_key),
            )):
                break
            time.sleep(0.01)
        else:
            raise ClipboardError("Release the shortcut keys and try again.")

        hwnd = win32gui.CreateWindowEx(
            0, "STATIC", "GhostWrite", 0, 0, 0, 0, 0, win32con.HWND_MESSAGE, 0, 0, None
        )
        try:
            return self._capture(hwnd, target)
        finally:
            win32gui.DestroyWindow(hwnd)

    def _capture(self, hwnd, target):
        target_pid = win32process.GetWindowThreadProcessId(target)[1]
        try:
            with _open(hwnd):
                saved = _snapshot()
                before = clipboard.GetClipboardSequenceNumber()
        except (ClipboardError, OSError, clipboard.error):
            # Release the clipboard lock first. Never send Copy without a backup.
            try:
                text = selected_text(target, target_pid)
            except Exception:
                text = ""
            if text.strip():
                return text
            raise SelectionUnavailable("Enter your text to continue. Your clipboard is unchanged.") from None

        # VS Code Vim can consume Ctrl+C as an exit from visual mode.
        try:
            editor = psutil.Process(target_pid).name().lower()
        except psutil.Error:
            editor = ""
        shortcut = "ctrl+insert" if editor in {"code.exe", "code - insiders.exe"} else "ctrl+c"
        if (
            win32gui.GetForegroundWindow() != target
            or clipboard.GetClipboardSequenceNumber() != before
        ):
            return ""
        keyboard.press_and_release(shortcut)
        for _ in range(60):
            changed = clipboard.GetClipboardSequenceNumber()
            if changed != before:
                break
            time.sleep(0.01)
        else:
            return ""  # No copy occurred. Leave the clipboard untouched.

        with _open(hwnd):
            # A second copy, or a different owner, wins. Check while holding
            # the clipboard lock so another app cannot write between read and restore.
            owner = clipboard.GetClipboardOwner()
            if not owner or win32process.GetWindowThreadProcessId(owner)[1] != target_pid:
                return ""
            if clipboard.GetClipboardSequenceNumber() != changed:
                return ""
            try:
                if clipboard.IsClipboardFormatAvailable(clipboard.CF_UNICODETEXT):
                    return clipboard.GetClipboardData(clipboard.CF_UNICODETEXT)
                return ""
            finally:
                _restore(saved)

    def copy_to_clipboard(self, text: str) -> None:
        try:
            pyperclip.copy(text)
        except Exception as exc:
            raise ClipboardError("Could not copy. Close other clipboard tools and retry.") from exc
