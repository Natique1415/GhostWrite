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

See the [Phase 0 baseline](docs/phase-0.md), [Windows reliability checks](docs/phase-1.md), [model setup and packaging checks](docs/phase-2.md) and [Phase 3 inference results](docs/phase-3.md). The latest comparison measures short edits on Fast and Balanced and includes a separate set of ten Fast examples.

## Desktop controls

Open **Preferences** from the tray or press **Ctrl+,** in the command palette. Choose a shortcut letter, switch themes or display first-response and total rewrite time. Save reusable instructions one per line, for example `/brief = Summarize in ten words or fewer.` GhostWrite stores preferences and custom instructions as plain text in `%APPDATA%\GhostWrite\preferences.json`.

| Action | Shortcut |
| --- | --- |
| Open the palette on selected text | Ctrl+Alt+G by default |
| Browse commands | Type / and use the arrow keys |
| Complete or run a command | Tab or Enter |
| Toggle Changes and the editable draft | Ctrl+D |
| Give retry instructions | Ctrl+R, then type and press Enter |
| Copy the draft | Ctrl+Enter |
| Stop generation or close an idle preview | Esc |

## Review a rewrite

Choose **Changes** to compare the original with your latest edits. Underlined words are additions and struck-through words are removals. **Edit draft** returns to the editable version. **Copy to clipboard** always copies the current plain-text draft. See the [desktop verification notes](docs/phase-4.md).

The 2,048-token window includes the selection, instruction, chat template, prior draft and generated text. If the input is too long, shorten the selection or draft. If generation runs out of room, GhostWrite restores the previous draft and suggests a shorter edit.

The preview flags some changes to numbers, dates, times and negation. It also looks for missing capitalized words and new template placeholders. These checks run locally and can miss changes in meaning. Review the text before copying it.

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

If the clipboard is busy or contains formats GhostWrite cannot preserve, GhostWrite asks Windows for the focused text selection without sending a copy shortcut. If the application does not expose a single selection, a manual text editor opens. It uses Ctrl+Insert for VS Code and Ctrl+C elsewhere. Applications that block simulated copy or use a separate clipboard owner may be incompatible. The small model can omit details, change intent or leave a draft unchanged.
