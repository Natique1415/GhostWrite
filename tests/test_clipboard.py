"""Exercise clipboard races without reading or writing the desktop clipboard."""

import threading
import unittest
from unittest.mock import Mock, call, patch

from ghostwrite.integration import clipboard_manager as cm
from ghostwrite.integration.hotkey_listener import HOTKEY_ID, MODIFIERS, HotkeyListener


class ClipboardMemoryTests(unittest.TestCase):
    def test_native_buffer_includes_exactly_the_saved_bytes(self):
        def receive(fmt, handle):
            self.assertEqual(cm.clipboard.GetGlobalMemory(handle), raw)
            cm._kernel.GlobalFree(handle)  # Simulate the owner's release on success.

        with patch.object(cm.clipboard, "SetClipboardData", side_effect=receive):
            for fmt, raw in [(13, "sample\0".encode("utf-16-le")), (1, b"1234\0"),
                             (0xC001, b"12345678"), (0xC002, b"\0abc\0xyz\0")]:
                with self.subTest(fmt=fmt):
                    cm._write_format(fmt, raw)

    def test_failed_transfer_frees_the_handle(self):
        with patch.object(cm.clipboard, "SetClipboardData", side_effect=OSError), \
                patch.object(cm._kernel, "GlobalFree", wraps=cm._kernel.GlobalFree) as free:
            with self.assertRaises(OSError):
                cm._write_format(1, b"test\0")
            free.assert_called_once()


class ClipboardTests(unittest.TestCase):
    def setUp(self):
        self.manager = cm.ClipboardManager()
        self.selected = self.enterContext(patch.object(cm, "selected_text", return_value=""))
        self.cb = self.enterContext(patch.object(cm, "clipboard", spec=cm.clipboard))
        self.cb.error = OSError
        self.cb.CF_UNICODETEXT = 13
        self.cb.CF_TEXT = 1
        self.cb.CF_BITMAP = 2
        self.cb.CF_DIB = 8
        self.cb.OpenClipboard = Mock()
        self.cb.CloseClipboard = Mock()
        self.cb.EmptyClipboard = Mock()
        self.write_format = self.enterContext(patch.object(cm, "_write_format"))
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
        self.assertEqual(self.write_format.call_args_list,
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

    def test_chromium_text_metadata_is_restored_verbatim(self):
        self.cb.EnumClipboardFormats.side_effect = [13, 0xC001, 0xC002, 0xC003, 0]
        self.cb.GetClipboardFormatName.side_effect = [
            "Chromium Web Custom MIME Data Format", "Chromium internal source RFH token",
            "Chromium internal source URL",
        ]
        self.cb.GetClipboardDataHandle.side_effect = [55, 56, 57, 58]
        raw = [b"sample", b"metadata", b"token", b"source"]
        self.cb.GetGlobalMemory.side_effect = raw
        self.assertEqual(self.manager.get_selected_text(), "new")
        self.assertEqual([w.args[1] for w in self.write_format.call_args_list], raw)

    def test_unsupported_or_unreadable_snapshot_never_sends_copy(self):
        self.cb.EnumClipboardFormats.side_effect = [15, 0]
        with self.assertRaises(cm.ClipboardError):
            self.manager.get_selected_text()
        self.cb.EnumClipboardFormats.side_effect = [13, 0]
        self.cb.GetGlobalMemory.side_effect = OSError("read failure")
        with self.assertRaises(cm.SelectionUnavailable):
            self.manager.get_selected_text()
        self.keys.assert_not_called()
        self.cb.EmptyClipboard.assert_not_called()

    def test_unsupported_snapshot_uses_selection_after_unlock(self):
        self.cb.EnumClipboardFormats.side_effect = [15, 0]

        def read(target, pid):
            self.cb.CloseClipboard.assert_called_once()
            self.assertEqual((target, pid), (100, 2))
            return "selected"

        self.selected.side_effect = read
        self.assertEqual(self.manager.get_selected_text(), "selected")
        self.keys.assert_not_called()
        self.cb.EmptyClipboard.assert_not_called()

    def test_protected_field_never_requests_text(self):
        from ghostwrite.integration import selection
        api = Mock()
        element = api.GetFocusedElement.return_value
        element.CurrentProcessId = 2
        element.CurrentIsPassword = True
        with patch.object(selection, "automation", return_value=(api, Mock())), patch.object(
            selection.win32gui, "GetForegroundWindow", return_value=100
        ):
            self.assertEqual(selection._read(100, 2), "")
            element.CurrentIsPassword = False
            element.CurrentProcessId = 5
            self.assertEqual(selection._read(100, 2), "")
            element.GetCurrentPattern.assert_not_called()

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
        self.write_format.side_effect = [OSError(), None]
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

        self.enterContext(patch("ghostwrite.integration.hotkey_listener.QCoreApplication"))
        api = self.enterContext(patch("ghostwrite.integration.hotkey_listener.win32gui"))
        with patch.object(
            listener._clipboard, "get_selected_text", side_effect=capture
        ) as get:
            listener.start()
            listener.start()
            api.RegisterHotKey.assert_called_once_with(None, HOTKEY_ID, MODIFIERS, ord("G"))
            listener._on_hotkey_pressed()
            self.assertTrue(entered.wait(1))
            listener._on_hotkey_pressed()
            release.set()
            listener.stop()
            listener.stop()
            listener._on_hotkey_pressed()
            get.assert_called_once()
            api.UnregisterHotKey.assert_called_once_with(None, HOTKEY_ID)
            self.assertFalse(listener._capture.is_alive())
