"""Offscreen Phase 4 regression checks."""

import os
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ghostwrite.core import preferences, settings
from ghostwrite.integration.hotkey_listener import HOTKEY_ID, HotkeyListener
from ghostwrite.models.model_registry import MODELS
from ghostwrite.ui.popup_window import PopupWindow
from ghostwrite.ui.preferences import PreferencesDialog
from ghostwrite.ui.preview_window import PreviewWindow
from ghostwrite.ui.theme import ThemeManager


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, APPDATA=folder))

    def tearDown(self):
        self.qt.closeAllWindows()
        self.qt.processEvents()
        ThemeManager.set_light(False)

    def test_saved_commands_do_not_bypass_onboarding(self):
        dialog = PreferencesDialog(HotkeyListener())
        dialog.commands.setPlainText("/brief = Keep only the main point.")
        dialog.stats.setChecked(True)
        dialog.light.setChecked(True)
        dialog.save()
        self.assertFalse(settings.is_configured())
        settings.activate("balanced")
        self.assertTrue(preferences.load()["stats"])
        reopened = PreferencesDialog(HotkeyListener())
        self.assertTrue(reopened.light.isChecked())
        self.assertEqual(preferences.resolve("/brief"), "Keep only the main point.")
        popup = PopupWindow("Hello", model=MODELS["balanced"])
        popup.show()
        popup._input.setText("/bri")
        QTest.keyClick(popup._input, Qt.Key.Key_Tab)
        self.assertEqual(popup._input.text(), "/brief")
        self.assertIn("Balanced", popup._settings_btn.text())

    def test_icon_sizes_and_model_accessibility(self):
        from ghostwrite.app import _load_icon
        from ghostwrite.ui.model_selector import ModelSelectorWindow

        icon = _load_icon()
        sizes = {size.width() for size in icon.availableSizes()}
        self.assertTrue({16, 20, 24, 32, 40, 48, 64, 96, 128, 256}.issubset(sizes))
        for size in sizes:
            self.assertFalse(icon.pixmap(size, size).isNull())
        selector = ModelSelectorWindow()
        for tier, info in MODELS.items():
            button = selector._choices[tier]
            self.assertIn(info.label, button.accessibleName())
            self.assertIn(info.description, button.accessibleName())
            self.assertIn(info.parameters, selector._badges[tier].text())
            button.click()
            self.assertEqual(selector._current_tier, tier)

    def test_palette_row_click_submits_command(self):
        popup = PopupWindow("selected text")
        submitted = Mock()
        popup.submitted.connect(submitted)
        popup.show()
        popup._input.setText("/for")
        QTest.qWait(180)
        commands = popup._command_list
        point = commands.visualItemRect(commands.item(0)).center()
        QTest.mouseClick(commands.viewport(), Qt.MouseButton.LeftButton, pos=point)
        QTest.qWait(250)
        submitted.assert_called_once_with("selected text", "/formal")

    def test_invalid_or_conflicting_commands(self):
        for text in ("/fix = conflict", "/x = a\n/X = b", "name", "/missing = "):
            with self.assertRaises(ValueError):
                preferences.parse_commands(text)
        preferences.path().parent.mkdir()
        preferences.path().write_text('{"key": [], "commands": "/fix = override"}')
        self.assertEqual(preferences.load()["key"], "G")
        self.assertEqual(preferences.resolve("/fix"), "/fix")

    @patch("ghostwrite.integration.hotkey_listener.win32gui")
    def test_hotkey_transaction(self, api):
        listener = HotkeyListener()
        self.addCleanup(listener.stop)
        listener.start()
        persist = Mock()
        api.RegisterHotKey.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            listener.configure("J", persist)
        persist.assert_not_called()
        api.UnregisterHotKey.assert_not_called()
        api.RegisterHotKey.side_effect = None
        with self.assertRaises(OSError):
            listener.configure("J", Mock(side_effect=OSError))
        self.assertEqual(listener.key, "G")
        api.UnregisterHotKey.assert_called_with(None, HOTKEY_ID + 1)
        listener.configure("J", persist)
        self.assertEqual(listener._clipboard.trigger_key, "J")
        api.UnregisterHotKey.assert_called_with(None, HOTKEY_ID)
        listener.stop()
        api.UnregisterHotKey.assert_called_with(None, HOTKEY_ID + 1)

    def test_changes_reflect_edits_and_copy_only_draft(self):
        window = PreviewWindow("old <b>text</b>", "new", "/fix")
        window.show()
        window._result_box.setPlainText("edited <b>text</b>")
        window._changes_btn.click()
        text = window._changes_box.toPlainText()
        self.assertIn("old", text)
        self.assertIn("edited <b>text</b>", text)
        self.assertIn("line-through", window._changes_box.toHtml())
        self.assertIn("underline", window._changes_box.toHtml())
        self.assertTrue(window._changes_box.isReadOnly())
        with patch.object(window._clipboard, "copy_to_clipboard") as copy:
            window._done_btn.click()
            copy.assert_called_once_with("edited <b>text</b>")

    def test_keyboard_review_retry_and_cancel(self):
        window = PreviewWindow("source", "draft", "/fix")
        window.show()
        QTest.qWait(200)
        for shown in (True, False):
            QTest.keyClick(window, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
            QTest.qWait(150)
            self.assertEqual(window._changes_box.isVisible(), shown)
        QTest.keyClick(window, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(150)
        self.assertTrue(window._retry_input.isVisible())
        window.show_loading()
        window.append_token("partial")
        self.assertFalse(window._changes_btn.isEnabled())
        QTest.keyClick(window, Qt.Key.Key_Escape)
        self.assertEqual(window._result_box.toPlainText(), "draft")
        self.assertTrue(window.isVisible())

    def test_stats_opt_in(self):
        window = PreviewWindow("source", "", "/fix")
        window.show()
        for enabled in (False, True, False):
            preferences.save(dict(preferences.load(), stats=enabled))
            window.show_loading()
            window.append_token("result")
            window.finish_generation("result")
            self.assertEqual(window._stats.isVisible(), enabled)

    def test_keyboard_copy(self):
        window = PreviewWindow("source", "draft", "/fix")
        window.show()
        window._result_box.setFocus()
        QTest.qWait(180)
        with patch.object(window._clipboard, "copy_to_clipboard") as copy:
            QTest.keyClick(window._result_box, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
            QTest.qWait(150)
            copy.assert_called_once_with("draft")

    def test_vector_controls_are_labelled_and_clickable(self):
        from ghostwrite.ui.icon_button import IconButton

        popup = PopupWindow("Selected")
        requested = Mock()
        popup.preferences_requested.connect(requested)
        preview = PreviewWindow("Selected", "Draft", "/fix")
        for window, button, label in (
            (popup, popup._preferences_btn, "Preferences"),
            (preview, preview._close_btn, "Close preview"),
        ):
            window.show()
            self.assertIsInstance(button, IconButton)
            self.assertEqual(button.text(), "")
            self.assertEqual(button.accessibleName(), label)
            for light in (False, True):
                ThemeManager.set_light(light)
                self.assertFalse(button.grab().isNull())
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        requested.assert_called_once()
        self.assertFalse(preview.isVisible())

    def test_preferences_shortcut_and_monitor(self):
        popup = PopupWindow("A short paragraph.")
        called = Mock()
        popup.preferences_requested.connect(called)
        popup.show()
        QTest.qWait(200)
        self.assertTrue(popup.screen().availableGeometry().contains(popup.geometry()))
        QTest.keyClick(popup._input, Qt.Key.Key_Comma, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(150)
        called.assert_called_once()

    def test_custom_command_delivery_and_review(self):
        from ghostwrite.app import GhostWrite
        preferences.save(dict(preferences.load(), commands="/brief = Cut filler.", stats=True))
        with patch("ghostwrite.app.QSystemTrayIcon.show"), patch(
            "ghostwrite.inference.llm_client.llm_service.stream", return_value=iter(["Short."])
        ) as stream:
            controller = GhostWrite(self.qt)
            self.addCleanup(controller.shutdown)
            controller._ready = True
            controller._active = "balanced"
            controller._on_hotkey("This is short.")
            popup = controller._popup
            popup._input.setText("/brief")
            QTest.keyClick(popup._input, Qt.Key.Key_Return)
            for _ in range(150):
                if controller._preview and not controller._generating:
                    break
                QTest.qWait(20)
            self.assertEqual(stream.call_args.args, ("This is short.", "Cut filler.", ""))
            window = controller._preview
            self.assertIs(window.screen(), popup.screen())
            self.assertTrue(window._stats.isVisible())
            self.assertIn("Balanced", window._model_label.text())
            window._changes_btn.click()
            self.assertIn("Short", window._changes_box.toPlainText())
