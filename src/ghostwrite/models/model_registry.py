"""Pinned GGUF artifacts. Sizes and SHA-256 values come from the publisher's LFS metadata."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelInfo:
    tier: str
    label: str
    description: str
    parameters: str
    revision: str
    size_bytes: int
    sha256: str

    @property
    def filename(self):
        return f"Qwen2.5-{self.parameters}-Instruct-Q4_K_M.gguf"

    @property
    def url(self):
        repo = f"bartowski/Qwen2.5-{self.parameters}-Instruct-GGUF"
        return f"https://huggingface.co/{repo}/resolve/{self.revision}/{self.filename}"

    @property
    def size_label(self):
        if self.size_bytes >= 1_000_000_000:
            return f"{self.size_bytes / 1e9:.2f} GB"
        return f"{self.size_bytes / 1e6:.0f} MB"


MODELS = {
    "fast": ModelInfo(
        "fast", "Fast", "Grammar fixes and short edits", "0.5B",
        "41ba88dbac95fed2528c92514c131d73eb5a174b", 397808192,
        "6eb923e7d26e9cea28811e1a8e852009b21242fb157b26149d3b188f3a8c8653",
    ),
    "balanced": ModelInfo(
        "balanced", "Balanced", "Everyday rewrites and emails", "1.5B",
        "9eadc66189c7641e1ddd226b8267a9119b2ce2d4", 986048768,
        "1adf0b11065d8ad2e8123ea110d1ec956dab4ab038eab665614adba04b6c3370",
    ),
    "quality": ModelInfo(
        "quality", "Quality", "More complex instructions and edits", "3B",
        "f302c64a2269a69fb27b2f9473b362f5bb8e78d8", 1929903264,
        "9c9f56a391a3abbd5b89d0245bf6106081bcc3173119d4229235dd9d23253f94",
    ),
}


def get_model_dir() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "GhostWrite" / "models"


def get_model_path(tier: str) -> Path:
    return get_model_dir() / MODELS[tier].filename


def is_downloaded(tier: str) -> bool:
    """Quick UI hint only. The worker checks the digest before use."""
    path = get_model_path(tier)
    try:
        return path.is_file() and path.stat().st_size == MODELS[tier].size_bytes
    except OSError:
        return False
