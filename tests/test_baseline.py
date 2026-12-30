"""Offline characterization tests. No keyboard registration or real clipboard access."""

import os
import runpy
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from ghostwrite import app
from ghostwrite.core import settings
from ghostwrite.inference.prompt_builder import SLASH_INSTRUCTIONS, VISIBLE_COMMANDS, build_prompt
from ghostwrite.integration.clipboard_manager import ClipboardManager
from ghostwrite.models import model_registry
from ghostwrite.ui.model_selector import ModelSelectorWindow
from ghostwrite.ui.popup_window import PopupWindow
from ghostwrite.ui.preview_window import PreviewWindow


class BaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.dict(os.environ, APPDATA=temp.name))
        self.enterContext(patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected download")))

    def tearDown(self):
        self.qt.closeAllWindows()
        self.qt.processEvents()

    def test_launchers_and_icon(self):
        with patch.object(app, "main") as launch:
            runpy.run_module("ghostwrite", run_name="__main__")
            runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"), run_name="__main__")
        self.assertEqual(launch.call_count, 2)
        self.assertTrue(app._resource_path("icon.ico").is_file())
        self.assertFalse(app._load_icon().pixmap(32, 32).isNull())

    def test_settings_and_model_location(self):
        self.assertEqual(settings.get("model_tier"), "fast")
        settings.set("model_tier", "balanced")
        self.assertEqual(settings.get("model_tier"), "balanced")
        folder = Path(os.environ["APPDATA"]) / "GhostWrite" / "models"
        for tier, model in model_registry.MODELS.items():
            self.assertEqual(model_registry.get_model_path(tier), folder / model.filename)
            self.assertFalse(model_registry.is_downloaded(tier))

    def test_prompt_and_retry(self):
        for command, _ in VISIBLE_COMMANDS:
            self.assertIn(SLASH_INSTRUCTIONS[command], build_prompt("text", command))
        retry = build_prompt("Initial message", "Keep it brief", "First draft")
        for value in ("Initial message", "Keep it brief", "First draft"):
            self.assertIn(value, retry)

    def test_command_palette_and_selector(self):
        popup = PopupWindow("Draft")
        popup.show()
        QTest.keyClicks(popup._input, "/for")
        self.assertEqual(popup._command_list.count(), 1)
        QTest.keyClick(popup._input, Qt.Key.Key_Tab)
        self.assertEqual(popup._input.text(), "/formal")
        selector = ModelSelectorWindow()
        selector.show()
        self.assertEqual(selector._current_tier, "fast")
        self.assertTrue(selector.isVisible())

    def test_editable_preview_and_copy(self):
        preview = PreviewWindow("hello", "", "/fix")
        preview.show_loading()
        self.assertFalse(preview._done_btn.isEnabled())
        preview.append_token("Hello")
        preview.append_token(".")
        preview.hide_loading()
        self.assertEqual(preview._result_box.toPlainText(), "Hello.")
        preview._result_box.setPlainText("Edited.")
        with patch.object(ClipboardManager, "copy_to_clipboard") as copy:
            preview._done_btn.click()
            copy.assert_called_once_with("Edited.")

    def test_cached_bootstrap_on_qt_thread(self):
        with patch.object(QSystemTrayIcon, "show"), patch.object(app, "llm_service") as service:
            controller = app.GhostWrite(self.qt)
            self.addCleanup(controller.shutdown)
            controller._loading = True
            with patch.object(app, "is_model_downloaded", return_value=True):
                controller._bootstrap()
            service.load.assert_called_once()
            self.qt.processEvents()
            self.assertIn("Ready", controller._status_action.text())

    @unittest.skipUnless(os.getenv("GHOSTWRITE_TEST_MODEL"), "Set GHOSTWRITE_TEST_MODEL to a cached Fast GGUF")
    def test_real_rewrite_through_qt(self):
        model = Path(os.environ["GHOSTWRITE_TEST_MODEL"])
        self.assertTrue(model.is_file(), model)
        self.assertEqual(model.name, model_registry.MODELS["fast"].filename)
        self.enterContext(patch.object(model_registry, "get_model_dir", return_value=model.parent))
        self.enterContext(patch.object(QSystemTrayIcon, "show"))
        controller = app.GhostWrite(self.qt)
        self.addCleanup(controller.shutdown)
        # Run the original background loader. Keep the OS hotkey and clipboard isolated.
        loaded = threading.Event()
        load_model = app.llm_service.load

        def load_and_notify(**kwargs):
            load_model(**kwargs)
            loaded.set()

        with patch.object(controller._hotkey, "start") as register, patch.object(
            app.llm_service, "load", side_effect=load_and_notify
        ):
            controller.start()
            register.assert_called_once()
            self.assertTrue(loaded.wait(60), "Model did not finish warming up")
        self.assertTrue(app.llm_service.is_loaded)
        deadline = time.monotonic() + 5
        while not controller._ready and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(controller._ready)
        results, errors = [], []
        controller._llm.result_ready.connect(results.append)
        controller._llm.error_occurred.connect(errors.append)
        controller._hotkey.triggered.emit("She dont know where the keys are.")
        self.assertTrue(controller._popup.isVisible())
        QTest.keyClicks(controller._popup._input, "/fix")
        QTest.keyClick(controller._popup._input, Qt.Key.Key_Return)
        deadline = time.monotonic() + 60
        while not (results or errors) and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertFalse(errors, errors)
        self.assertTrue(results, "Timed out waiting for a rewrite")
        self.assertIn("keys", results[0].lower())
        self.assertEqual(controller._preview._result_box.toPlainText().strip(), results[0])
        self.assertTrue(controller._preview._done_btn.isEnabled())
        print("Qt streamed result:", results[0])

        # Interrupt a real generation after it starts, then reuse the same model.
        preview = controller._preview
        original_draft = preview._result_box.toPlainText()
        chunks = []

        def stop_on_first_chunk(token):
            chunks.append(token)
            if len(chunks) == 1:
                preview._stop_btn.click()

        controller._llm.token_ready.connect(stop_on_first_chunk)
        preview._retry_input.setText("/longer")
        preview._on_retry_send()
        deadline = time.monotonic() + 30
        while not chunks and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(chunks)
        self.assertFalse(controller._generating)
        self.assertEqual(preview._result_box.toPlainText(), original_draft)
        preview._retry_input.setText("/fix")
        preview._on_retry_send()
        deadline = time.monotonic() + 30
        while controller._generating and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertFalse(errors, errors)
        self.assertEqual(len(results), 2)
        self.assertIn("keys", results[-1].lower())
        self.assertEqual(preview._result_box.toPlainText().strip(), results[-1])

        # Quit while another native generation is still streaming.
        controller._llm.token_ready.disconnect(stop_on_first_chunk)
        controller._llm.token_ready.connect(lambda _: controller.shutdown())
        preview._retry_input.setText("/longer")
        preview._on_retry_send()
        deadline = time.monotonic() + 30
        while not controller._stopping.is_set() and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(controller._stopping.is_set())
        self.assertFalse(app.llm_service.is_loaded)
        self.assertEqual(len(results), 2)
