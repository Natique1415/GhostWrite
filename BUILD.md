# Windows developer setup

The tested target is 64-bit CPython 3.13 on Windows 11. Run `.\scripts\setup.ps1` from the project root, or run these equivalent commands in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m ghostwrite
```

The wheel hashes in `requirements.txt` target this Windows and Python combination. The llama.cpp binding comes from the upstream Windows CPU release. The editable install uses the build tools already in the virtual environment. Keep the direct dependency versions in `pyproject.toml` and the lock file in sync when updating.

## Standalone executable

The app, tray and Windows executable share `src/ghostwrite/icon.ico`. After editing [the SVG artwork](assets/ghostwrite.svg), run `.\.venv\Scripts\python.exe scripts/render_icon.py` to regenerate all ten sizes before building.

Use the prepared environment above and install the x64 Microsoft Visual C++ Redistributable on the build machine if `System32\vcomp140.dll` is missing. Quit any running instance of GhostWrite before rebuilding or checking the shortcut.

```powershell
.\scripts\build.ps1
Get-FileHash .\dist\GhostWrite.exe -Algorithm SHA256
Get-Content .\dist\GhostWrite.exe.sha256
.\.venv\Scripts\python.exe scripts/check_windows.py
```

The build script installs the pinned packaging tools in `.venv`, runs PyInstaller and writes the executable and checksum to `dist\`. Compare the two hexadecimal digests ignoring case. Rebuilding replaces both tracked release files. The executable includes the CPU inference libraries, OpenMP runtime and Qt. Models are downloaded separately.

The check requires a Windows desktop and a cached Fast model. Pass the full path to the original Fast GGUF file as the first argument if it is outside the normal cache. The check inspects the manifest and archive, registers and releases Ctrl+Alt+G, tests Qt dispatch with a synthetic selection and runs the packaged offline rewrite in a temporary profile. It does not send keys or write to the desktop clipboard.

For a standalone smoke check, run `GhostWrite.exe --self-test` with Fast cached. The process exits with 0 for a successful rewrite, 2 for a missing icon or unverified Fast model, 3 for unexpected output and 4 for a runtime exception. Use a process runner that waits for the GUI executable to exit.
