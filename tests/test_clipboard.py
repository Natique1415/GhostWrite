"""Exercise clipboard races without reading or writing the desktop clipboard."""

import threading
import unittest
from unittest.mock import Mock, call, patch

from ghostwrite.integration import clipboard_manager as cm
from ghostwrite.integration.hotkey_listener import HOTKEY, HotkeyListener


class ClipboardTests(unittest.TestCase):
    def setUp(self):
        self.manager = cm.ClipboardManager()
        self.cb = self.enterContext(patch.object(cm, "clipboard", spec=cm.clipboard))
        self.cb.error = OSError
        self.cb.CF_UNICODETEXT = 13
        self.cb.CF_TEXT = 1
        self.cb.CF_BITMAP = 2
        self.cb.CF_DIB = 8
        self.cb.OpenClipboard = Mock()
        self.cb.CloseClipboard = Mock()
        self.cb.EmptyClipboard = Mock()
        self.cb.SetClipboardData = Mock()
        self.cb.EnumClipboardFormats = Mock(side_effect=[13, 0xC001, 0])
        self.cb.GetClipboardFormatName = Mock(return_value="HTML Format")
        self.cb.GetClipboardDataHandle = Mock(side_effect=[55, 56])
        self.cb.GetGlobalMemory = Mock(side_effect=[b"old", b"<b>old</b>"])
        self.cb.IsClipboardFormatAvailable = Mock(return_value=True)
        self.cb.GetClipboardData = Mock(return_value="new")
        self.cb.GetClipboardSequenceNumber = Mock(side_effect=[10, 10, 11, 11])
        self.cb.GetClipboardOwner = Mock(return_value=100)
        self.gui = self.enterContext(patch.object(cm, "win32gui"))
        self.gui.GetForegroundWindow.return_value = 100
        self.keys = self.enterContext(patch.object(cm.keyboard, "press_and_release"))
        self.pid = self.enterContext(patch.object(cm.win32process, "GetWindowThreadProcessId"))
        self.pid.return_value = (1, 2)
        self.process = self.enterContext(patch.object(cm.psutil, "Process"))
        self.process.return_value.name.return_value = "notepad.exe"
        self.held = self.enterContext(patch.object(cm.win32api, "GetAsyncKeyState", return_value=0))
        self.enterContext(patch.object(cm.time, "sleep"))

    def assert_restored(self):
        self.cb.EmptyClipboard.assert_called_once()
        self.assertEqual(self.cb.SetClipboardData.call_args_list,
                         [call(13, b"old"), call(0xC001, b"<b>old</b>")])
        self.assertEqual(self.cb.CloseClipboard.call_count, 2)
        self.gui.DestroyWindow.assert_called_once()

    def test_success_and_release_without_synthetic_key_up(self):
        self.held.side_effect = [0x8000, 0, 0, 0, 0]
        self.assertEqual(self.manager.get_selected_text(), "new")
        self.keys.assert_called_once_with("ctrl+c")
        self.assert_restored()

    def test_read_error_restores_all_formats(self):
        self.cb.GetClipboardData.side_effect = OSError("busy")
        with self.assertRaises(OSError):
            self.manager.get_selected_text()
        self.assert_restored()

    def test_vs_code_alternate_copy(self):
        self.process.return_value.name.return_value = "Code.exe"
        self.assertEqual(self.manager.get_selected_text(), "new")
        self.keys.assert_called_once_with("ctrl+insert")
        self.assert_restored()

    def test_unsupported_or_unreadable_snapshot_never_sends_copy(self):
        self.cb.EnumClipboardFormats.side_effect = [15, 0]
        with self.assertRaises(cm.ClipboardError):
            self.manager.get_selected_text()
        self.cb.EnumClipboardFormats.side_effect = [13, 0]
        self.cb.GetGlobalMemory.side_effect = OSError("read failure")
        with self.assertRaises(OSError):
            self.manager.get_selected_text()
        self.keys.assert_not_called()
        self.cb.EmptyClipboard.assert_not_called()

    def test_no_selection_never_returns_old_text(self):
        self.cb.GetClipboardSequenceNumber.side_effect = None
        self.cb.GetClipboardSequenceNumber.return_value = 10
        self.assertEqual(self.manager.get_selected_text(), "")
        self.cb.EmptyClipboard.assert_not_called()
        self.cb.GetClipboardData.assert_not_called()

    def test_newer_copy_wins(self):
        self.cb.GetClipboardSequenceNumber.side_effect = [10, 10, 11, 12]
        self.assertEqual(self.manager.get_selected_text(), "")
        self.cb.EmptyClipboard.assert_not_called()
        self.cb.GetClipboardData.assert_not_called()

    def test_unrelated_owner_wins(self):
        self.pid.side_effect = [(1, 2), (3, 4)]
        self.assertEqual(self.manager.get_selected_text(), "")
        self.cb.EmptyClipboard.assert_not_called()

    def test_focus_changed(self):
        self.gui.GetForegroundWindow.side_effect = [100, 101]
        self.assertEqual(self.manager.get_selected_text(), "")
        self.keys.assert_not_called()

    def test_busy_clipboard_and_held_keys_time_out_safely(self):
        self.cb.OpenClipboard.side_effect = OSError()
        with self.assertRaises(cm.ClipboardError):
            self.manager.get_selected_text()
        self.held.return_value = 0x8000
        with self.assertRaises(cm.ClipboardError):
            self.manager.get_selected_text()
        self.keys.assert_not_called()
        self.cb.EmptyClipboard.assert_not_called()

    def test_one_format_failure_does_not_skip_remaining_formats(self):
        self.cb.SetClipboardData.side_effect = [OSError(), None]
        with self.assertRaises(cm.ClipboardError):
            self.manager.get_selected_text()
        self.assert_restored()

    def test_hotkey_deduplicates_and_joins_capture_on_stop(self):
        listener = HotkeyListener()
        entered, release = threading.Event(), threading.Event()

        def capture():
            entered.set()
            release.wait(2)
            return "test"

        with patch.object(cm.keyboard, "add_hotkey") as register, patch.object(
            listener._clipboard, "get_selected_text", side_effect=capture
        ) as get:
            listener.start()
            listener.start()
            register.assert_called_once_with(HOTKEY, listener._on_hotkey_pressed)
            listener._on_hotkey_pressed()
            self.assertTrue(entered.wait(1))
            listener._on_hotkey_pressed()
            release.set()
            listener.stop()
            listener.stop()
            listener._on_hotkey_pressed()
            get.assert_called_once()
            register.return_value.assert_called_once()
            self.assertFalse(listener._capture.is_alive())
