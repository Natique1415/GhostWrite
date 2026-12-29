"""
llm_service.py — loads model based on saved settings tier
"""

import os
from typing import Iterator, Callable
from llama_cpp import Llama

from ghostwrite.models.model_registry import get_model_path
from ghostwrite.inference.prompt_builder import build_prompt
from ghostwrite.core import settings as Settings


class LLMService:

    def __init__(self):
        self._llm: Llama | None = None

    def load(self, status_cb: Callable[[str], None] | None = None) -> None:
        if self._llm is not None:
            return

        tier = Settings.get("model_tier")
        model_path = get_model_path(tier)

        if not model_path.exists():
            raise FileNotFoundError(f"Model not found: {model_path}")

        if status_cb:
            status_cb("Loading model…")

        self._llm = Llama(
            model_path = str(model_path),
            n_ctx      = 2048,
            n_threads  = max(4, (os.cpu_count() or 4) - 1),
            n_batch    = 512,
            use_mmap   = True,
            use_mlock  = False,
            verbose    = False,
        )

        if status_cb:
            status_cb("Warming up…")
        list(self._generate("Hi", "", ""))

    def unload(self) -> None:
        """Unload current model from memory (called before switching)."""
        self._llm = None

    @property
    def is_loaded(self) -> bool:
        return self._llm is not None

    def stream(self, original: str, prompt: str, previous: str = "") -> Iterator[str]:
        if not self._llm:
            raise RuntimeError("Model not loaded")
        yield from self._generate(original, prompt, previous)

    def _generate(self, original: str, prompt: str, previous: str) -> Iterator[str]:
        full_prompt = build_prompt(original, prompt, previous)
        max_tokens  = min(400, max(100, 2048 - len(full_prompt.split()) * 2))

        stream = self._llm(
            full_prompt,
            max_tokens     = max_tokens,
            temperature    = 0.1,
            top_k          = 20,
            top_p          = 0.9,
            repeat_penalty = 1.1,
            stop           = ["<|im_end|>", "<|im_start|>"],
            stream         = True,
        )

        for chunk in stream:
            token = chunk["choices"][0]["text"]
            if token:
                yield token


llm_service = LLMService()
