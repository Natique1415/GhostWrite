"""Regression coverage for request ordering, background notifications and shutdown."""

import io
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from ghostwrite import app
from ghostwrite.core import settings
from ghostwrite.inference.llm_client import LLMClient
from ghostwrite.inference.llm_service import LLMService, RewriteLimitError
from ghostwrite.integration.clipboard_manager import ClipboardError
from ghostwrite.models import model_manager
from ghostwrite.ui.preview_window import PreviewWindow


def wait_until(predicate, timeout=4):
    end = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= end:
            raise AssertionError("Timed out waiting for queued work")
        QTest.qWait(5)


class ReliabilityTests(unittest.TestCase):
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
        self.notify = self.enterContext(patch.object(app.GhostWrite, "_show_notice"))

    def tearDown(self):
        self.qt.closeAllWindows()
        self.qt.processEvents()

    def controller(self):
        if not settings.is_configured():
            settings.set("model_tier", "fast")
        controller = app.GhostWrite(self.qt)
        self.addCleanup(controller.shutdown)
        self.enterContext(patch.object(controller._hotkey, "start"))
        return controller

    def client(self, stream):
        self.enterContext(patch.object(app.llm_service, "stream", side_effect=stream))
        client = LLMClient()
        self.addCleanup(client.shutdown)
        self.tokens, self.results, self.errors = [], [], []
        client.token_ready.connect(self.tokens.append)
        client.result_ready.connect(self.results.append)
        client.error_occurred.connect(self.errors.append)
        return client

    def test_superseded_queued_tokens_results_and_errors_are_ignored(self):
        def stream(original, *args, cancel):
            yield original
            if original == "error":
                raise RuntimeError("sensitive selection")

        client = self.client(stream)
        with self.assertLogs("ghostwrite", level="WARNING") as logs:
            for text in ("old", "error", "new"):
                client.process(text, "/fix")
                client._future.result(timeout=2)  # Queue all signals before Qt receives them.
        self.assertNotIn("sensitive selection", str(logs.output))
        self.qt.processEvents()
        self.assertEqual(self.tokens, ["new"])
        self.assertEqual(self.results, ["new"])
        self.assertFalse(self.errors)

    def test_burst_cancels_active_and_skips_pending_without_overlap(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        def stream(text, *args, cancel):
            calls.append(text)
            if text == "first":
                entered.set()
                if not release.wait(2) or not cancel.is_set():
                    raise AssertionError("Old stream not cancelled")
                calls.append("released")
            yield text

        client = self.client(stream)
        client.process("first", "/fix")
        self.assertTrue(entered.wait(2))
        for i in range(50):
            client.process(str(i), "/fix")
        release.set()
        wait_until(lambda: self.results)
        self.assertEqual(calls, ["first", "released", "49"])
        self.assertEqual(self.results, ["49"])
        self.assertEqual(self.tokens, ["49"])

    def test_cancel_invalidates_even_an_already_queued_result(self):
        client = self.client(lambda *a, **kw: iter(["late"]))
        client.process("text", "/fix")
        client._future.result(timeout=2)
        client.cancel()
        self.qt.processEvents()
        self.assertFalse(self.tokens or self.results or self.errors)

    def test_failure_is_redacted_and_next_request_succeeds(self):
        def stream(text, *args, cancel):
            if text == "secret":
                raise RuntimeError(text)
            yield text

        client = self.client(stream)
        with self.assertLogs("ghostwrite", level="WARNING") as logs:
            client.process("secret", "/fix")
            wait_until(lambda: self.errors)
        self.assertNotIn("secret", str(logs.output) + str(self.errors))
        client.process("ok", "/fix")
        wait_until(lambda: self.results)
        self.assertEqual(self.results, ["ok"])

    def test_empty_result_is_not_success(self):
        client = self.client(lambda *a, **kw: iter([]))
        client.process("draft", "/fix")
        wait_until(lambda: self.errors)
        self.assertFalse(self.results)

    def test_warmup_failure_closes_model_and_allows_retry(self):
        model_file = Path(os.environ["APPDATA"]) / "model.gguf"
        model_file.touch()
        self.enterContext(patch("ghostwrite.inference.llm_service.get_model_path", return_value=model_file))
        service = LLMService()
        bad, good = Mock(), Mock()
        bad.side_effect = RuntimeError("warm-up")
        good.return_value = iter([])
        with patch("ghostwrite.inference.llm_service.Llama", side_effect=[bad, good]):
            with self.assertRaises(RuntimeError):
                service.load(lambda _: self.assertFalse(service.is_loaded))
            self.assertFalse(service.is_loaded)
            bad.close.assert_called_once()
            service.load()
            self.assertTrue(service.is_loaded)
            service.unload()
            good.close.assert_called_once()

    def test_worker_failure_and_retry_use_qt_thread(self):
        controller = self.controller()
        self.enterContext(patch.object(app, "is_model_downloaded", side_effect=[False, True]))
        self.enterContext(patch.object(app, "download_model", side_effect=ConnectionError("sensitive")))
        self.enterContext(patch.object(app.llm_service, "load"))
        threads = []
        controller._progress.connect(lambda msg: threads.append(threading.get_ident()))
        with self.assertLogs("ghostwrite", level="WARNING") as logs:
            controller.start()
            wait_until(controller._retry_action.isVisible)
        self.assertIn("Download failed", controller._status_action.text())
        self.assertNotIn("sensitive", str(logs.output) + str(self.notify.call_args))
        self.assertEqual(threads, [threading.get_ident()])
        controller._retry_action.trigger()
        wait_until(lambda: controller._ready)
        self.assertFalse(controller._retry_action.isVisible())
        self.assertIn("Ready", controller._status_action.text())

    def test_invalid_settings_recover(self):
        settings.set("model_tier", ["invalid"])
        self.assertEqual(settings.get("model_tier"), "fast")
        self.controller()

    def test_registration_failure_can_retry(self):
        controller = self.controller()
        controller._hotkey.start.side_effect = [RuntimeError("busy"), None]
        self.enterContext(patch.object(app, "is_model_downloaded", return_value=True))
        self.enterContext(patch.object(app.llm_service, "load"))
        with self.assertLogs("ghostwrite", level="WARNING"):
            controller.start()
        self.assertTrue(controller._retry_action.isVisible())
        self.assertFalse(controller._loading)
        controller._retry_action.trigger()
        wait_until(lambda: controller._ready)

    def test_download_notifications_cannot_override_processing(self):
        controller = self.controller()
        controller._ready = True
        controller._generating = True
        self.enterContext(patch.object(app, "is_model_downloaded", return_value=False))

        def download(tier, progress_cb, cancel_flag):
            progress_cb(1, 2)
            raise OSError("sensitive")

        with patch.object(app, "download_model", side_effect=download), self.assertLogs(
            "ghostwrite", level="WARNING"
        ) as logs:
            controller._on_model_change_requested("balanced")
            wait_until(lambda: self.notify.called)
        self.assertIn("Processing", controller._status_action.text())
        self.assertNotIn("sensitive", str(logs.output) + str(self.notify.call_args))

    def test_quit_while_starting_stops_worker_and_drops_late_status(self):
        controller = self.controller()
        entered = threading.Event()
        self.enterContext(patch.object(app, "is_model_downloaded", return_value=False))

        def download(tier, progress_cb, cancel_flag):
            entered.set()
            if cancel_flag.wait(2):
                progress_cb(1, 2)
                raise InterruptedError

        with patch.object(app, "download_model", side_effect=download), patch.object(
            app.llm_service, "load"
        ) as load:
            controller.start()
            self.assertTrue(entered.wait(2))
            controller.shutdown()
            self.qt.processEvents()
            load.assert_not_called()
        self.notify.assert_not_called()
        self.assertNotIn("Ready", controller._status_action.text())

    def test_stop_and_close_cancel_and_restore_editable_draft(self):
        controller = self.controller()
        controller._ready = True
        entered = threading.Event()

        def stream(*args, cancel):
            yield "partial"
            entered.set()
            cancel.wait(3)
            yield "stale"

        self.enterContext(patch.object(app.llm_service, "stream", side_effect=stream))
        controller._on_hotkey("original")
        controller._popup.submitted.emit("original", "/fix")
        preview = controller._preview
        wait_until(lambda: preview._result_box.toPlainText() == "partial")
        preview._stop_btn.click()
        self.assertFalse(controller._generating)
        self.assertFalse(preview._done_btn.isEnabled())
        self.assertEqual(preview._result_box.toPlainText(), "")
        preview.update_result("my edit")
        preview._retry_input.setText("try again")
        preview._on_retry_send()
        wait_until(lambda: preview._result_box.toPlainText() == "partial")
        preview._stop_btn.click()
        self.assertEqual(preview._result_box.toPlainText(), "my edit")
        self.assertTrue(preview._done_btn.isEnabled())
        entered.clear()
        preview._retry_input.setText("again")
        preview._on_retry_send()
        self.assertTrue(entered.wait(2))
        preview.close()
        self.assertFalse(controller._generating)
        self.assertIsNone(controller._llm._current)

    def test_incomplete_retry_restores_last_draft_and_explains_limit(self):
        controller = self.controller()
        controller._ready = True

        def stream(*args, **kwargs):
            yield "partial"
            raise RewriteLimitError("The rewrite was cut off.")

        with patch.object(app.llm_service, "stream", side_effect=stream):
            controller._on_hotkey("original")
            controller._popup.submitted.emit("original", "/fix")
            wait_until(lambda: not controller._generating)
            preview = controller._preview
            self.assertFalse(preview._done_btn.isEnabled())
            preview.update_result("my last draft")
            preview._retry_input.setText("/longer")
            preview._on_retry_send()
            wait_until(lambda: not controller._generating)
            self.assertEqual(preview._result_box.toPlainText(), "my last draft")
            self.assertIn("cut off", preview._status.text())
            self.assertTrue(preview._done_btn.isEnabled())

    def test_review_warning_is_advisory_and_cleared_on_retry(self):
        preview = PreviewWindow("Meet Friday", "", "/formal")
        preview.show()
        preview.show_loading()
        preview.append_token("Meet Monday")
        preview.finish_generation("Meet Monday")
        self.assertTrue(preview._status.isVisible())
        self.assertIn("dates", preview._status.text())
        self.assertTrue(preview._done_btn.isEnabled())
        self.assertFalse(preview._result_box.isReadOnly())
        preview.show_loading()
        preview.append_token("Meet Friday")
        preview.finish_generation("Meet Friday")
        self.assertFalse(preview._status.isVisible())
        preview.close()

    def test_manual_entry_reaches_palette_without_touching_clipboard(self):
        controller = self.controller()
        controller._ready = True
        controller._hotkey.manual_requested.emit()
        dialog = controller._manual
        self.assertTrue(dialog.isVisible())
        dialog.editor.setPlainText("Example text")
        dialog.accept()
        self.assertEqual(controller._popup._selected_text, "Example text")
        self.assertTrue(controller._popup.isVisible())

    def test_copy_failure_keeps_result_available(self):
        preview = PreviewWindow("a", "edited", "/fix")
        preview.show()
        with patch.object(preview._clipboard, "copy_to_clipboard", side_effect=ClipboardError("busy")):
            preview._done_btn.click()
        self.assertTrue(preview.isVisible())
        self.assertTrue(preview._done_btn.isEnabled())
        self.assertEqual(preview._status.text(), "busy")
        self.assertEqual(preview._result_box.toPlainText(), "edited")

    def test_shutdown_joins_inference_before_unloading(self):
        controller = self.controller()
        entered, exited = threading.Event(), threading.Event()

        def stream(*args, cancel):
            entered.set()
            if cancel.wait(2):
                exited.set()
            yield "late"

        with patch.object(app.llm_service, "stream", side_effect=stream), patch.object(
            app.llm_service, "unload", side_effect=lambda: self.assertTrue(exited.is_set())
        ) as unload:
            controller._process("test", "/fix")
            self.assertTrue(entered.wait(2))
            controller.shutdown()
            controller.shutdown()
            unload.assert_called_once()

    def test_cancel_download_closes_response_and_keeps_partial(self):
        response = io.BytesIO(b"data")
        response.status = 200
        response.headers = {}
        stop = threading.Event()
        with patch("urllib.request.urlopen", return_value=response), self.assertRaises(InterruptedError):
            model_manager.download_model("fast", lambda done, _: done and stop.set(), stop)
        self.assertTrue(response.closed)
        path = model_manager.get_model_path("fast")
        self.assertFalse(path.exists())
        self.assertTrue(path.with_suffix(".part").is_file())
