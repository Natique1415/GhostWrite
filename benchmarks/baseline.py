"""Measure the existing CPU service against three short edits with a cached Fast model."""

import argparse
import hashlib
import json
import os
import platform
import statistics
import tempfile
import time
import winreg
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import psutil

from ghostwrite.core import settings
from ghostwrite.inference.llm_service import LLMService
from ghostwrite.models.model_registry import get_model_path


CASES = [
    ("/fix", "She dont know where the keys are."),
    ("/formal", "hey sam, can you send the revised quote by 3 pm on Thursday?"),
    ("/shorter", "I am writing to let you know that our meeting will take place on Friday at 10 am."),
]


def measure(service, command, text):
    start = time.perf_counter()
    stream = service.stream(text, command)
    first = next(stream, "")
    first_at = time.perf_counter()
    output = (first + "".join(stream)).strip()
    end = time.perf_counter()
    if not output:
        raise RuntimeError(f"No output for {command}")
    return {
        "command": command,
        "input": text,
        "output": output,
        "first_chunk_ms": round((first_at - start) * 1000, 1),
        "completion_ms": round((end - start) * 1000, 1),
    }


def baseline(repeats):
    model = get_model_path("fast")
    if not model.is_file():
        raise SystemExit(f"Missing cached Fast model at {model}. No download attempted.")
    service = LLMService()
    marks = []
    with tempfile.TemporaryDirectory() as temp, patch.object(
        settings, "_settings_file", return_value=Path(temp) / "settings.json"
    ):
        settings.set("model_tier", "fast")
        start = time.perf_counter()
        service.load(status_cb=lambda _: marks.append(time.perf_counter()))
        ready = time.perf_counter()
        runs = [measure(service, cmd, text) for _ in range(repeats) for cmd, text in CASES]
        peak = psutil.Process().memory_info().peak_wset
        service.unload()

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    with model.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "llama_cpp_python": version("llama-cpp-python"),
        "cpu": cpu,
        "logical_processors": os.cpu_count(),
        "ram_gib": round(psutil.virtual_memory().total / 1024**3, 1),
        "model": model.name,
        "model_bytes": model.stat().st_size,
        "model_sha256": digest,
        "load_ms": round((marks[1] - start) * 1000, 1),
        "warm_up_ms": round((ready - marks[1]) * 1000, 1),
        "median_first_chunk_ms": statistics.median(r["first_chunk_ms"] for r in runs),
        "median_completion_ms": statistics.median(r["completion_ms"] for r in runs),
        "peak_working_set_mib": round(peak / 1024**2, 1),
        "runs": runs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    report = json.dumps(baseline(args.repeats), indent=2)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8")
    print(report)
