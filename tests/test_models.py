"""Exercise downloads with tiny synthetic responses and no network access."""

import hashlib
import io
import os
import tempfile
import unittest
from dataclasses import replace
from threading import Event
from urllib.error import HTTPError
from unittest.mock import Mock, patch

from ghostwrite.models import model_manager as manager
from ghostwrite.models.model_registry import MODELS, get_model_path


def response(body, status=200, **headers):
    stream = io.BytesIO(body)
    stream.status = status
    stream.headers = headers
    return stream


class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.dict(os.environ, APPDATA=temp.name))
        model = replace(MODELS["fast"], size_bytes=6, sha256=hashlib.sha256(b"abcdef").hexdigest())
        self.enterContext(patch.dict(MODELS, fast=model))
        self.open = self.enterContext(patch("urllib.request.urlopen"))
        self.path = get_model_path("fast")
        self.path.parent.mkdir(parents=True)
        self.part = self.path.with_suffix(".part")

    def test_resume_does_not_append_entire_response(self):
        self.part.write_bytes(b"abc")
        self.open.return_value = response(b"abcdef", **{"Content-Length": "6"})
        self.assertEqual(manager.download_model("fast").read_bytes(), b"abcdef")
        self.assertFalse(self.part.exists())
        self.assertEqual(self.open.call_args.args[0].get_header("Range"), "bytes=3-")

    def test_resume_at_matching_offset(self):
        self.part.write_bytes(b"abc")
        self.open.return_value = response(b"def", 206, **{"Content-Range": "bytes 3-5/6"})
        progress = Mock()
        manager.download_model("fast", progress)
        self.assertTrue(manager.is_model_downloaded("fast"))
        self.assertEqual(progress.call_args_list[0].args, (3, 6))
        self.assertEqual(progress.call_args.args, (6, 6))

    def test_invalid_range_restarts_once(self):
        for first in (response(b"ef", 206, **{"Content-Range": "bytes 4-5/6"}),
                      HTTPError("example", 416, "range", {}, None)):
            with self.subTest(response=first):
                self.part.write_bytes(b"abc")
                self.open.side_effect = [first, response(b"abcdef")]
                manager.download_model("fast")
                self.assertIsNone(self.open.call_args.args[0].get_header("Range"))
                self.assertTrue(manager.is_model_downloaded("fast"))

    def test_short_response_stays_partial(self):
        self.open.return_value = response(b"abc", **{"Content-Length": "6"})
        with self.assertRaises(ConnectionError):
            manager.download_model("fast")
        self.assertFalse(self.path.exists())
        self.assertEqual(self.part.read_bytes(), b"abc")

    def test_no_publish_on_invalid_response(self):
        for bad in [response(b"abcdefg"), response(b"abc", **{"Content-Length": "3"}),
                    response(b"abcdef", 206), response(b"abcdef", 503)]:
            self.open.return_value = bad
            with self.assertRaises(ConnectionError):
                manager.download_model("fast")
            self.assertFalse(self.path.exists())
            self.assertTrue(bad.closed)

    def test_digest_mismatch_preserves_previous_model(self):
        self.path.write_bytes(b"abcdef")
        self.open.return_value = response(b"abcdeX")
        with self.assertRaises(manager.IntegrityError):
            manager.download_model("fast")
        self.assertFalse(self.part.exists())
        self.assertEqual(self.path.read_bytes(), b"abcdef")

    def test_cached_file_requires_correct_digest_even_at_exact_size(self):
        self.path.write_bytes(b"xxxxxx")
        self.assertFalse(manager.is_model_downloaded("fast"))

    def test_cancel_after_final_chunk_then_verify_offline(self):
        self.open.return_value = response(b"abcdef")
        stop = Event()
        with self.assertRaises(InterruptedError):
            manager.download_model("fast", lambda n, total: stop.set() if n == total else None, stop)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.part.read_bytes(), b"abcdef")
        manager.download_model("fast")
        self.assertTrue(manager.is_model_downloaded("fast"))
        self.open.assert_called_once()

    def test_space_error_leaves_partial_untouched(self):
        self.part.write_bytes(b"abc")
        self.open.return_value = response(b"abcdef")
        with patch.object(manager.shutil, "disk_usage", return_value=Mock(free=0)):
            with self.assertRaises(OSError):
                manager.download_model("fast")
        self.assertEqual(self.part.read_bytes(), b"abc")
