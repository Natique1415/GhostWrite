"""Serialize inference and deliver only the current request's signals to Qt."""

import logging
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event

from PyQt6.QtCore import QObject, Qt, pyqtSignal, pyqtSlot

from ghostwrite.inference.llm_service import RewriteLimitError, llm_service


class LLMClient(QObject):
    token_ready = pyqtSignal(str)
    result_ready = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    _chunk = pyqtSignal(object, str)
    _complete = pyqtSignal(object, str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inference")
        self._current: Event | None = None
        self._future: Future | None = None
        self._closed = False
        self._chunk.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self._complete.connect(self._finish, Qt.ConnectionType.QueuedConnection)

    def process(self, original: str, prompt: str, previous: str = "") -> None:
        if self._closed:
            return
        self.cancel()
        # The event is also the request identity. Invalidate queued Qt events on cancel.
        self._current = Event()
        self._future = self._executor.submit(self._run, self._current, original, prompt, previous)

    def _run(self, stop: Event, original: str, prompt: str, previous: str):
        parts = []
        try:
            if stop.is_set():
                return
            for chunk in llm_service.stream(original, prompt, previous, cancel=stop):
                if stop.is_set():
                    return
                parts.append(chunk)
                self._chunk.emit(stop, chunk)
            result = "".join(parts).strip()
            if not stop.is_set():
                self._complete.emit(stop, result or "No text generated. Please retry.", bool(result))
        except RewriteLimitError as exc:
            if not stop.is_set():
                self._complete.emit(stop, str(exc), False)
        except Exception as exc:
            if not stop.is_set():
                logging.getLogger(__name__).warning("generation_failed error=%s", type(exc).__name__)
                self._complete.emit(stop, "Rewrite failed. Please retry with a shorter selection.", False)

    @pyqtSlot(object, str)
    def _deliver(self, request, chunk):
        if request is self._current:
            self.token_ready.emit(chunk)

    @pyqtSlot(object, str, bool)
    def _finish(self, request, text, success):
        if request is self._current:
            self._current = self._future = None
            if success:
                self.result_ready.emit(text)
            else:
                self.error_occurred.emit(text)

    def cancel(self):
        if self._current is not None:
            self._current.set()
            self._current = None
        if self._future is not None:
            self._future.cancel()
            self._future = None

    def shutdown(self):
        self._closed = True
        self.cancel()
        self._executor.shutdown(wait=True, cancel_futures=True)
