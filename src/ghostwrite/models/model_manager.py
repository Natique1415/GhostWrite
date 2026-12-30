"""Download into a resumable staging file and only publish verified models."""

import hashlib
import http.client
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from threading import Event
from typing import Callable

from ghostwrite.models.model_registry import MODELS, get_model_path

CHUNK_SIZE = 256 * 1024
TIMEOUT = 12


class IntegrityError(ValueError):
    """A completed model does not match the pinned artifact."""


def _check_cancel(cancel: Event | None):
    if cancel and cancel.is_set():
        raise InterruptedError("Download cancelled")


def _verified(path, info, cancel):
    _check_cancel(cancel)
    if not path.is_file() or path.stat().st_size != info.size_bytes:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            _check_cancel(cancel)
            digest.update(chunk)
    return digest.hexdigest() == info.sha256


def is_model_downloaded(tier: str, cancel: Event | None = None) -> bool:
    return _verified(get_model_path(tier), MODELS[tier], cancel)


def _transfer(info, tmp, offset, progress, cancel):
    """Return False if a fresh request is needed instead of a ranged response."""
    headers = {"Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    request = urllib.request.Request(info.url, headers=headers)
    try:
        response = urllib.request.urlopen(request, timeout=TIMEOUT)
    except urllib.error.HTTPError as exc:
        exc.close()
        if offset and exc.code == 416:
            return False
        raise ConnectionError("Model server rejected the request") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ConnectionError("Cannot reach model server") from exc

    with response:
        _check_cancel(cancel)
        total = info.size_bytes
        if response.status == 200:
            # The server may ignore Range and return the entire file.
            offset = 0
        elif response.status == 206:
            if response.headers.get("Content-Range") != f"bytes {offset}-{total - 1}/{total}":
                return False
        else:
            raise ConnectionError("Unexpected download response")
        length = response.headers.get("Content-Length")
        if length is not None and length != str(total - offset):
            raise ConnectionError("Unexpected download size")
        if shutil.disk_usage(tmp.parent).free < total - offset:
            raise OSError(28, "Not enough free space")
        if progress:
            progress(offset, total)
        _check_cancel(cancel)
        with tmp.open("ab" if offset else "wb") as output:
            while True:
                _check_cancel(cancel)
                try:
                    chunk = response.read(CHUNK_SIZE)
                except (OSError, http.client.HTTPException) as exc:
                    raise ConnectionError("Download interrupted") from exc
                if not chunk:
                    break
                if offset + len(chunk) > total:
                    raise ConnectionError("Response exceeds model size")
                output.write(chunk)
                offset += len(chunk)
                if progress:
                    progress(offset, total)
        if offset != total:
            raise ConnectionError("Incomplete download")
        return True


def download_model(
    tier: str,
    progress_cb: Callable[[int, int], None] | None = None,
    cancel_flag: Event | None = None,
) -> Path:
    _check_cancel(cancel_flag)
    info = MODELS[tier]
    dest = get_model_path(tier)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    offset = tmp.stat().st_size if tmp.exists() else 0
    if offset > info.size_bytes:
        offset = 0
    if offset != info.size_bytes:
        if not _transfer(info, tmp, offset, progress_cb, cancel_flag):
            _check_cancel(cancel_flag)
            if not offset or not _transfer(info, tmp, 0, progress_cb, cancel_flag):
                raise ConnectionError("Invalid byte range")
    if not _verified(tmp, info, cancel_flag):
        # Never resume a known corrupt prefix or overwrite a working model.
        tmp.unlink(missing_ok=True)
        raise IntegrityError("Model checksum mismatch")
    _check_cancel(cancel_flag)
    tmp.replace(dest)
    return dest
