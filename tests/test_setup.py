"""Windows setup, failed model switches and delivery through the native filter."""

import ctypes
import os
import tempfile
import threading
import time
import unittest
from ctypes.wintypes import MSG
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import win32con
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from ghostwrite import app
from ghostwrite.core import settings
from ghostwrite.integration.hotkey_listener import HOTKEY_ID, _HotkeyFilter


class SetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.dict(os.environ, APPDATA=temp.name))
        self.enterContext(patch("urllib.request.urlopen", side_effect=AssertionError("Network")))
        self.enterContext(patch.object(QSystemTrayIcon, "show"))
        self.enterContext(patch.object(QSystemTrayIcon, "showMessage"))
        self.enterContext(patch.object(app.HotkeyListener, "start"))
        self.cached = self.enterContext(patch.object(app, "is_model_downloaded", return_value=True))
        self.load = self.enterContext(patch.object(app.llm_service, "load"))

    def tearDown(self):
        self.qt.closeAllWindows()
        self.qt.processEvents()

    def controller(self):
        controller = app.GhostWrite(self.qt)
        self.addCleanup(controller.shutdown)
        controller.start()
        return controller

    def wait(self, controller):
        deadline = time.monotonic() + 3
        while controller._working and time.monotonic() < deadline:
            QTest.qWait(5)
        self.assertFalse(controller._working)

    def test_native_filter_matches_only_our_thread_hotkey(self):
        callback = Mock()
        event_filter = _HotkeyFilter(callback)
        msg = MSG()
        msg.message = win32con.WM_HOTKEY
        msg.wParam = HOTKEY_ID
        dispatch = lambda: event_filter.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(msg))
        self.assertEqual(dispatch(), (True, 0))
        msg.hWnd = 1
        self.assertEqual(dispatch(), (False, 0))
        msg.hWnd = None
        msg.wParam += 1
        self.assertEqual(dispatch(), (False, 0))
        msg.wParam = HOTKEY_ID
        msg.message = win32con.WM_PAINT
        self.assertEqual(dispatch(), (False, 0))
        callback.assert_called_once()

    def test_first_launch_waits_for_choice_then_persists_after_load(self):
        controller = self.controller()
        selector = controller._selector
        self.assertTrue(selector.isVisible())
        self.assertFalse(settings.is_configured())
        self.cached.assert_not_called()
        self.load.side_effect = lambda **kw: self.assertFalse(settings.is_configured())
        selector._choices["balanced"].click()
        selector._action.click()
        self.wait(controller)
        self.assertTrue(controller._ready)
        self.assertEqual(settings.get("model_tier"), "balanced")
        self.assertEqual(self.load.call_args.kwargs["tier"], "balanced")
        self.assertEqual(selector._action.text(), "Done")

    def test_popup_switch_is_staged_and_applied_on_restart(self):
        settings.activate("fast")
        controller = self.controller()
        self.wait(controller)
        controller._on_hotkey("draft")
        controller._popup._settings_btn.click()
        selector = controller._selector
        selector._choices["balanced"].click()
        selector._action.click()
        self.wait(controller)
        self.assertEqual(settings.get("pending_tier"), "balanced")
        self.assertEqual(settings.get("model_tier"), "fast")
        self.assertEqual(controller._active, "fast")
        self.load.assert_called_once()
        controller.shutdown()
        reopened = self.controller()
        self.wait(reopened)
        self.assertEqual(reopened._active, "balanced")
        self.assertIsNone(settings.get("pending_tier"))
        self.assertEqual(settings.get("model_tier"), "balanced")

    def test_broken_pending_model_falls_back_without_network(self):
        settings.activate("fast")
        settings.set("pending_tier", "quality")
        self.load.side_effect = [RuntimeError("cannot warm up"), None]
        with self.assertLogs("ghostwrite", level="WARNING"):
            controller = self.controller()
            self.wait(controller)
        self.assertTrue(controller._ready)
        self.assertEqual([c.kwargs["tier"] for c in self.load.call_args_list], ["quality", "fast"])
        self.assertEqual(settings.load(), {"model_tier": "fast"})

    def test_failed_model_download_preserves_current_and_planned_choices(self):
        settings.activate("fast")
        controller = self.controller()
        self.wait(controller)
        controller._on_model_change_requested("balanced")
        self.wait(controller)
        self.cached.return_value = False
        with patch.object(app, "download_model", side_effect=ConnectionError), self.assertLogs("ghostwrite"):
            controller._on_model_change_requested("quality")
            self.wait(controller)
        self.assertEqual(controller._active, "fast")
        self.assertEqual(settings.load(), {"model_tier": "fast", "pending_tier": "balanced"})
        self.assertTrue(controller._ready)

    def test_user_can_cancel_download_and_retry(self):
        controller = self.controller()
        self.cached.return_value = False
        selector = controller._selector
        started = threading.Event()

        def transfer(tier, progress_cb, cancel_flag):
            progress_cb(1, 2)
            started.set()
            if cancel_flag.wait(2):
                raise InterruptedError

        with patch.object(app, "download_model", side_effect=transfer), self.assertLogs("ghostwrite"):
            selector._action.click()
            self.assertTrue(started.wait(2))
            self.qt.processEvents()
            self.assertEqual(selector._progress.value(), 50)
            selector._secondary.click()
            self.wait(controller)
        self.assertFalse(settings.is_configured())
        self.load.assert_not_called()
        self.assertEqual(selector._action.text(), "Retry")
        self.cached.return_value = True
        selector._action.click()
        self.wait(controller)
        self.assertTrue(controller._ready)

    def test_failed_settings_replace_leaves_existing_file_readable(self):
        settings.activate("fast")
        with patch("pathlib.Path.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            settings.set("pending_tier", "balanced")
        self.assertEqual(settings.load(), {"model_tier": "fast"})
