"""Own the native model and serialize its complete lifetime, including warm-up."""

import os
from threading import Event, Lock
from typing import Callable, Iterator

from llama_cpp import Llama, StoppingCriteriaList

from ghostwrite.core import settings
from ghostwrite.inference.prompt_builder import CHAT_PREFIX, CHAT_SUFFIX, build_prompt
from ghostwrite.models.model_registry import get_model_path

CONTEXT_TOKENS = 2048
MIN_REPLY_TOKENS = 64


class RewriteLimitError(ValueError):
    """Fixed messages safe to show in the preview."""


def _prompt_tokens(model, original, prompt, previous):
    # Avoid handing an unbounded clipboard payload to the native tokenizer.
    if len(original) + len(prompt) + len(previous) > 32_768:
        raise RewriteLimitError("Text too long. Use a shorter selection or draft.")
    user = build_prompt(original, prompt, previous)
    tokens = model.tokenize(CHAT_PREFIX.encode(), add_bos=False, special=True)
    tokens += model.tokenize(user.encode(), add_bos=False, special=False)
    tokens += model.tokenize(CHAT_SUFFIX.encode(), add_bos=False, special=True)
    if len(tokens) + MIN_REPLY_TOKENS > CONTEXT_TOKENS:
        if previous:
            raise RewriteLimitError("This retry is too long. Shorten the draft or select less text.")
        raise RewriteLimitError("Text too long. Shorten the selection or instruction and try again.")
    return tokens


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
                n_ctx=CONTEXT_TOKENS,
                n_threads=max(4, (os.cpu_count() or 4) - 1),
                n_batch=512,
                use_mmap=True,
                use_mlock=False,
                verbose=False,
            )
            try:
                if status_cb:
                    status_cb("Warming up…")
                # Prime the shared chat prefix and run one decode step.
                model(CHAT_PREFIX + "Hi" + CHAT_SUFFIX, max_tokens=1, temperature=0.0)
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
        tokens = _prompt_tokens(model, original, prompt, previous)
        # Keep short edits bounded but allow longer selections room to be rewritten.
        max_tokens = min(CONTEXT_TOKENS - len(tokens), max(400, len(tokens) + 64))
        if cancel and cancel.is_set():
            return
        stop = StoppingCriteriaList([lambda *_: cancel.is_set()]) if cancel else None
        stream = model(
            tokens,
            max_tokens=max_tokens,
            temperature=0.0,
            repeat_penalty=1.0,
            stop=["<|im_end|>", "<|im_start|>"],
            stopping_criteria=stop,
            stream=True,
        )
        for chunk in stream:
            if cancel and cancel.is_set():
                return
            choice = chunk["choices"][0]
            if choice.get("finish_reason") == "length":
                raise RewriteLimitError("The rewrite was cut off. Try a shorter selection or a briefer edit.")
            token = choice["text"]
            if token:
                yield token


llm_service = LLMService()
