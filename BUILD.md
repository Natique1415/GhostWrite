# Building GhostWrite.exe

## One-time setup

```bash
pip install pyinstaller
```

UPX (optional but shrinks exe ~30%):
- Download from https://upx.github.io
- Extract `upx.exe` into your GhostWrite folder or anywhere on PATH

---

## Build command

```bash
pyinstaller build.spec --clean
```

Output: `dist/GhostWrite.exe`

---

## If you hit errors

**`ModuleNotFoundError: llama_cpp`**
```bash
pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
pyinstaller build.spec --clean
```

**`Failed to find icon.ico`**
Make sure `icon.ico` is in the same folder as `build.spec` before building.

**`keyboard` module not found at runtime**
Run the exe as Administrator once — some Windows setups need elevated
permissions for global hotkey detection on first run.

**Windows Defender flags the exe**
Expected for unsigned PyInstaller exes. Your friends click:
"More info → Run anyway"
Warn them upfront so they're not surprised.

---

## What the exe does on first launch

1. Tray icon appears — "Downloading model… 0%"
2. Downloads Qwen2.5 0.5B (~400MB) to `%APPDATA%\GhostWrite\models\`
3. Loads model into memory (~5s)
4. Tray turns ready — "Ready • Ctrl+Alt+G"
5. Every launch after: skips download, loads in ~5s

## Sharing with friends

Just send them `GhostWrite.exe`. Nothing else needed.
Model downloads automatically on their machine on first run.
