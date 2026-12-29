"""
model_manager.py — resume-capable download using model_registry
"""

import urllib.request
import urllib.error
from pathlib import Path
from threading import Event
from typing import Callable

from ghostwrite.models.model_registry import MODELS, get_model_path

CHUNK_SIZE = 1024 * 256
TIMEOUT    = 30


def is_model_downloaded(tier: str) -> bool:
    from ghostwrite.models.model_registry import is_downloaded
    return is_downloaded(tier)


def download_model(
    tier: str,
    progress_cb: Callable[[int, int], None] | None = None,
    cancel_flag: Event | None = None,
) -> Path:
    if cancel_flag and cancel_flag.is_set():
        raise InterruptedError("Download cancelled")
    info = MODELS[tier]
    dest = get_model_path(tier)
    tmp  = dest.with_suffix(".part")

    resume_from = tmp.stat().st_size if tmp.exists() else 0
    headers = {}
    if resume_from > 0:
        headers["Range"] = f"bytes={resume_from}-"

    try:
        req      = urllib.request.Request(info.url, headers=headers)
        response = urllib.request.urlopen(req, timeout=TIMEOUT)
    except urllib.error.URLError as e:
        raise ConnectionError(f"Could not connect to download server: {e}") from e

    with response:
        content_range = response.headers.get("Content-Range", "")
        total = int(content_range.split("/")[-1]) if content_range else int(response.headers.get("Content-Length", 0))
        downloaded = resume_from
        mode = "ab" if resume_from > 0 else "wb"
        with open(tmp, mode) as f:
            while True:
                if cancel_flag and cancel_flag.is_set():
                    raise InterruptedError("Download cancelled")
                try:
                    chunk = response.read(CHUNK_SIZE)
                except Exception as e:
                    raise ConnectionError(f"Connection lost: {e}") from e
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
    if cancel_flag and cancel_flag.is_set():
        raise InterruptedError("Download cancelled")

    tmp.rename(dest)
    return dest
