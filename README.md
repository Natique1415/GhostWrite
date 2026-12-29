# GhostWrite

A Windows tray app for editing selected text with Qwen2.5 and llama.cpp. Select text, press **Ctrl+Alt+G**, and type an instruction or choose a command such as `/fix`, `/formal` or `/shorter`. Review the streamed draft, edit or retry, then copy and paste it yourself.

## Run from source

Use Windows x64 with Python 3.13 and the Python launcher. From a PowerShell prompt in the project folder, run

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\python.exe -m ghostwrite
```

Setup creates a local virtual environment, installs the pinned Windows CPU wheels, installs the source package in editable mode and checks dependencies. For the manual steps, see [BUILD.md](BUILD.md). The original `python main.py` launcher still works in the prepared environment.

The first launch downloads the selected model from Hugging Face if it is missing. Fast uses a 398 MB Qwen2.5-0.5B-Instruct Q4_K_M file. With a cached model, inference runs locally without an API key. Use the tray menu to change models for the next launch or quit the app.

Settings live in `%APPDATA%\GhostWrite\settings.json`. Model files live under `%APPDATA%\GhostWrite\models\`. Neither belongs in Git.

## Check the installation

The default tests use offscreen Qt, temporary settings and no downloads. They skip the optional real-model test.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the cached Fast model integration test and timing harness, see the [Phase 0 baseline](docs/phase-0.md).

## Source layout

| Path | Responsibility |
| --- | --- |
| `src/ghostwrite/app.py` | Tray controller and Windows startup |
| `src/ghostwrite/core/` | Persistent settings |
| `src/ghostwrite/integration/` | Global shortcut and clipboard |
| `src/ghostwrite/inference/` | Prompt templates, llama.cpp service and streaming worker |
| `src/ghostwrite/models/` | Model catalog, local paths and downloads |
| `src/ghostwrite/ui/` | Command palette, preview, model selection and theme |
| `tests/` | Offline checks and optional real-model integration test |
| `benchmarks/` | Timing harness and raw baseline results |
| `scripts/` | Developer setup |
| `docs/` | Measurements and known limitations |

## Current limitations

This is a development baseline. Use sample text during testing. The clipboard implementation only saves plain text and can lose the prior contents on failure. Selections beyond 3,000 characters are silently shortened. Avoid overlapping requests. Interrupted downloads and tray status updates can be unreliable. Review names, dates and meaning before copying a rewrite.
