# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

from comtypes.client import GetModule

uia = GetModule("UIAutomationCore.dll")
native = collect_dynamic_libs("llama_cpp")
if not native:
    raise RuntimeError("The Windows llama.cpp CPU wheel is missing its DLLs")
# ggml-cpu imports Microsoft's OpenMP runtime. Use the installed x64 VC++
# redistributable rather than letting a different program's PATH supply it.
openmp = Path(os.environ["SystemRoot"]) / "System32" / "vcomp140.dll"
if not openmp.is_file():
    raise RuntimeError("Install the x64 Visual C++ redistributable on the build machine")
native.append((str(openmp), "."))

a = Analysis(
    ["main.py"],
    pathex=["src"],
    binaries=native,
    hiddenimports=[uia.__name__, uia.CUIAutomation.__module__],
    datas=[("src/ghostwrite/icon.ico", ".")],
    excludes=["tkinter", "matplotlib", "pandas", "scipy"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="GhostWrite",
    icon="src/ghostwrite/icon.ico",
    version="version_info.txt",
    console=False,
    upx=False,
    uac_admin=False,
)
