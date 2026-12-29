"""Own the native model and serialize its complete lifetime, including warm-up."""

import os
from threading import Event, Lock
from typing import Callable, Iterator

from llama_cpp import Llama, StoppingCriteriaList

from ghostwrite.core import settings
from ghostwrite.inference.prompt_builder import build_prompt
from ghostwrite.models.model_registry import get_model_path


class LLMService:
    def __init__(self):
        self._llm: Llama | None = None
        self._lock = Lock()

    def load(self, status_cb: Callable[[str], None] | None = None, *,
             cancel: Event | None = None, tier: str | None = None) -> None:
        with self._lock:
            if self.is_loaded:
                return
            if cancel and cancel.is_set():
                raise InterruptedError
            model_path = get_model_path(tier or settings.get("model_tier"))
            if not model_path.is_file():
                raise FileNotFoundError(model_path)
            if status_cb:
                status_cb("Loading model…")
            model = Llama(
                model_path=str(model_path),
                n_ctx=2048,
                n_threads=max(4, (os.cpu_count() or 4) - 1),
                n_batch=512,
                use_mmap=True,
                use_mlock=False,
                verbose=False,
            )
            try:
                if status_cb:
                    status_cb("Warming up…")
                list(self._generate(model, "Hi", "", "", cancel))
                if cancel and cancel.is_set():
                    raise InterruptedError
            except Exception:
                model.close()
                raise
            self._llm = model

    def unload(self) -> None:
        with self._lock:
            model, self._llm = self._llm, None
            if model is not None:
                model.close()

    @property
    def is_loaded(self) -> bool:
        return self._llm is not None

    def stream(self, original: str, prompt: str, previous: str = "", *,
               cancel: Event | None = None) -> Iterator[str]:
        with self._lock:
            if self._llm is None:
                raise RuntimeError("Model not loaded")
            yield from self._generate(self._llm, original, prompt, previous, cancel)

    @staticmethod
    def _generate(model: Llama, original: str, prompt: str, previous: str,
                  cancel: Event | None) -> Iterator[str]:
        if cancel and cancel.is_set():
            return
        full_prompt = build_prompt(original, prompt, previous)
        max_tokens = min(400, max(100, 2048 - len(full_prompt.split()) * 2))
        stop = StoppingCriteriaList([lambda *_: cancel.is_set()]) if cancel else None
        stream = model(
            full_prompt,
            max_tokens=max_tokens,
            temperature=0.1,
            top_k=20,
            top_p=0.9,
            repeat_penalty=1.1,
            stop=["<|im_end|>", "<|im_start|>"],
            stopping_criteria=stop,
            stream=True,
        )
        for chunk in stream:
            if cancel and cancel.is_set():
                return
            token = chunk["choices"][0]["text"]
            if token:
                yield token


llm_service = LLMService()
