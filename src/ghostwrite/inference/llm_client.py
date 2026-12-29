"""
llm_client.py
"""

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from ghostwrite.inference.llm_service import llm_service


class LLMWorker(QObject):
    token_ready = pyqtSignal(str)
    finished    = pyqtSignal()
    error       = pyqtSignal(str)

    def __init__(self, original: str, prompt: str, previous: str = ""):
        super().__init__()
        self.original = original
        self.prompt   = prompt
        self.previous = previous

    def run(self):
        try:
            for token in llm_service.stream(self.original, self.prompt, self.previous):
                self.token_ready.emit(token)
            self.finished.emit()
        except Exception as e:
            self.error.emit(str(e))


class LLMClient(QObject):
    token_ready    = pyqtSignal(str)
    result_ready   = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread: QThread | None = None
        self._worker: LLMWorker | None = None
        self._buffer = ""

    def process(self, original: str, prompt: str, previous: str = "") -> None:
        # If a previous call is still running (rapid hotkey), abandon it
        # without blocking — detach and let Qt clean up via deleteLater
        if self._thread:
            old_thread = self._thread
            self._thread = None
            self._worker = None
            old_thread.quit()
            old_thread.finished.connect(old_thread.deleteLater)

        self._buffer = ""

        self._thread = QThread()
        self._worker = LLMWorker(original, prompt, previous)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.token_ready.connect(self._on_token)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        # cleanup only after natural completion — safe to wait() here
        # because worker.finished means run() has already returned
        self._worker.finished.connect(self._cleanup)
        self._worker.error.connect(self._cleanup)

        self._thread.start()

    def _on_token(self, token: str):
        self._buffer += token
        self.token_ready.emit(token)

    def _on_finished(self):
        self.result_ready.emit(self._buffer.strip())

    def _on_error(self, msg: str):
        self.error_occurred.emit(msg)

    def _cleanup(self):
        # Called only after worker.finished/error — thread is already done.
        # wait() returns instantly here, no UI freeze.
        if self._thread:
            self._thread.quit()
            self._thread.wait()
        self._thread = None
        self._worker = None
