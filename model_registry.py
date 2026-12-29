"""
model_registry.py — curated model list with metadata
"""

from dataclasses import dataclass
from pathlib import Path
import os


@dataclass
class ModelInfo:
    tier:        str    # fast | balanced | quality
    label:       str    # shown in UI
    description: str    # one-line description
    filename:    str    # .gguf filename
    url:         str    # HuggingFace direct download URL
    size_mb:     int    # approximate download size
    min_ram_gb:  int    # minimum RAM to run
    speed_stars: int    # 1-5
    quality_stars: int  # 1-5


MODELS = {
    "fast": ModelInfo(
        tier          = "fast",
        label         = "Fast",
        description   = "Quick edits, grammar fixes, short text",
        filename      = "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
        url           = "https://huggingface.co/bartowski/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
        size_mb       = 400,
        min_ram_gb    = 4,
        speed_stars   = 5,
        quality_stars = 3,
    ),
    "balanced": ModelInfo(
        tier          = "balanced",
        label         = "Balanced",
        description   = "Good all-rounder for most tasks",
        filename      = "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
        url           = "https://huggingface.co/bartowski/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
        size_mb       = 900,
        min_ram_gb    = 6,
        speed_stars   = 4,
        quality_stars = 4,
    ),
    "quality": ModelInfo(
        tier          = "quality",
        label         = "Quality",
        description   = "Best output, longer text, complex rewrites",
        filename      = "Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        url           = "https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        size_mb       = 1800,
        min_ram_gb    = 8,
        speed_stars   = 3,
        quality_stars = 5,
    ),
}


def get_model_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home())) / "GhostWrite" / "models"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_model_path(tier: str) -> Path:
    return get_model_dir() / MODELS[tier].filename


def is_downloaded(tier: str) -> bool:
    p = get_model_path(tier)
    min_size = MODELS[tier].size_mb * 1024 * 1024 * 0.75
    return p.exists() and p.stat().st_size > min_size


def stars(n: int, total: int = 5) -> str:
    return "●" * n + "○" * (total - n)


def format_size(size_mb: int) -> str:
    """Show MB under 1000, GB above."""
    if size_mb >= 1000:
        return f"{size_mb / 1024:.1f}GB"
    return f"{size_mb}MB"
