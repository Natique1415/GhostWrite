"""Opt-in Windows desktop check. No global keystrokes or live clipboard writes."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pefile
import win32api
import win32con
import win32gui
from PyInstaller.archive.readers import CArchiveReader
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from ghostwrite.integration.hotkey_listener import HOTKEY_ID, MODIFIERS, HotkeyListener


def check_hotkey():
    app = QApplication([])
    listener = HotkeyListener()
    listener._clipboard.get_selected_text = lambda: "Synthetic selection"
    delivered = []
    listener.triggered.connect(delivered.append)
    listener.triggered.connect(app.quit)
    listener.start()
    try:
        try:
            win32gui.RegisterHotKey(None, HOTKEY_ID + 1, MODIFIERS, ord("G"))
        except win32gui.error as exc:
            if exc.winerror != 1409:
                raise
        else:
            win32gui.UnregisterHotKey(None, HOTKEY_ID + 1)
            raise RuntimeError("Duplicate registration unexpectedly succeeded")
        for letter in "JKLYU":
            try:
                listener.configure(letter, lambda: None)
                break
            except win32gui.error as exc:
                if exc.winerror != 1409:
                    raise
        else:
            raise RuntimeError("No free shortcut for the rebind test")
        win32api.PostThreadMessage(
            win32api.GetCurrentThreadId(), win32con.WM_HOTKEY, HOTKEY_ID + 1,
            (ord(letter) << 16) | win32con.MOD_CONTROL | win32con.MOD_ALT,
        )
        QTimer.singleShot(3000, app.quit)
        app.exec()
        if delivered != ["Synthetic selection"]:
            raise RuntimeError("Qt hotkey dispatch failed")
        listener.configure("G", lambda: None)
        win32gui.RegisterHotKey(None, HOTKEY_ID + 1, MODIFIERS, ord(letter))
        win32gui.UnregisterHotKey(None, HOTKEY_ID + 1)
    finally:
        listener.stop()
    win32gui.RegisterHotKey(None, HOTKEY_ID, MODIFIERS, ord("G"))
    win32gui.UnregisterHotKey(None, HOTKEY_ID)
    print("PASS  Register, conflict, live rebind, WM_HOTKEY dispatch, release and reuse")


def check_archive(exe):
    with pefile.PE(str(exe)) as pe:
        resources = pe.DIRECTORY_ENTRY_RESOURCE.entries
        manifest = next(r for r in resources if r.id == 24)
        data = manifest.directory.entries[0].directory.entries[0].data.struct
        if b'asInvoker' not in pe.get_data(data.OffsetToData, data.Size):
            raise RuntimeError("Unexpected Windows execution level")
    archive = CArchiveReader(str(exe))
    files = {Path(name).name.lower() for name in archive.toc}
    required = {"llama.dll", "ggml-cpu.dll", "ggml-base.dll", "ggml.dll",
                "vcomp140.dll", "qwindows.dll", "icon.ico"}
    if required - files:
        raise RuntimeError(f"Missing files: {required - files}")
    if any(f.endswith((".gguf", ".part", "settings.json")) for f in files):
        raise RuntimeError("Unexpected user data in archive")
    print("PASS  Standard-user manifest, native libraries and archive contents")


def check_offline(exe, profile):
    env = os.environ.copy()
    system = Path(os.environ["SystemRoot"])
    env.update(PATH=os.pathsep.join([str(system / "System32"), str(system)]),
               LOCALAPPDATA=str(profile), APPDATA=str(profile), QT_QPA_PLATFORM="offscreen")
    result = subprocess.run([exe, "--self-test"], cwd=profile, env=env, timeout=90)
    if result.returncode != 0:
        raise RuntimeError(f"Self-test exited with {result.returncode}. Check the Fast model cache.")
    print("PASS  Offline packaged rewrite with Python removed from PATH")


if __name__ == "__main__":
    exe = Path(__file__).resolve().parents[1] / "dist" / "GhostWrite.exe"
    check_archive(exe)
    check_hotkey()
    model = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        Path(os.environ["APPDATA"]) / "GhostWrite" / "models" / "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
    )
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "GhostWrite" / "models"
        folder.mkdir(parents=True)
        shutil.copyfile(model, folder / model.name)
        check_offline(exe, Path(tmp))
