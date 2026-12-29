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

The existing `build.spec` is retained for the later packaging phase. It still references native DLLs from the old `.gw` environment and requests administrator privileges. The source setup above does not build a distributable executable.
