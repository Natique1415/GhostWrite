# GhostWrite

A Windows tray app for editing selected text with Qwen2.5 and llama.cpp. Select text, press **Ctrl+Alt+G**, and type an instruction or choose a command such as `/fix`, `/formal` or `/shorter`. Review the streamed draft, edit or retry, then copy and paste it yourself.

## Run on Windows

Open [GhostWrite.exe](dist/GhostWrite.exe) on Windows x64. The executable is unsigned and runs as a standard user. The [SHA-256 file](dist/GhostWrite.exe.sha256) identifies this build.

On a new installation, select a model and choose **Download**. Fast uses a 398 MB Qwen2.5-0.5B-Instruct Q4_K_M file. GhostWrite downloads the model from Hugging Face, checks the file size and SHA-256 digest, then warms up the model. When the tray status says **Ready**, select a sentence in your editor and press **Ctrl+Alt+G**. Cached models work offline without an API key.

Use **Choose model…** in the tray to prepare another model. The current model stays available until you quit and reopen GhostWrite. If a download stops, choose **Retry** to resume where possible.

## Run from source

Use Windows x64 with Python 3.13 and the Python launcher. From a PowerShell prompt in the project folder, run

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\python.exe -m ghostwrite
```

Setup creates a local virtual environment, installs the pinned Windows CPU wheels, installs the source package in editable mode and checks dependencies. For the manual steps, see [BUILD.md](BUILD.md). The original `python main.py` launcher still works in the prepared environment.

Settings live in `%APPDATA%\GhostWrite\settings.json`. Model files live under `%APPDATA%\GhostWrite\models\`. Neither belongs in Git.

## Check the installation

The default tests use offscreen Qt, temporary settings and no downloads. They skip the optional real-model test.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the cached Fast model integration test and timing harness, see the [Phase 0 baseline](docs/phase-0.md). The [Phase 1 report](docs/phase-1.md) covers reliability tests and Windows selection checks. The [Phase 2 report](docs/phase-2.md) covers model setup, clipboard compatibility and packaging.

## Recovery and cancellation

- Choose **Stop generating** to restore your previous draft, or close the preview to cancel. A new selection supersedes the previous request.
- Use **Retry startup** from the tray after a failed launch. GhostWrite signals readiness after model warm-up completes.
- GhostWrite records event names and exception types in a rotating log at `%LOCALAPPDATA%\GhostWrite\events.log`. Prompts, clipboard data and responses are excluded.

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
| `scripts/` | Developer setup, Windows builds and package checks |
| `docs/` | Measurements and known limitations |

## Current limitations

GhostWrite skips selection capture if it cannot safely back up a clipboard format. It uses Ctrl+Insert for VS Code and Ctrl+C elsewhere. Applications that block simulated copy or use a separate clipboard owner may be incompatible. Selections beyond 3,000 characters are silently shortened. Review names, dates and meaning before copying a rewrite.
