<p align="center"><img src="assets/ghostwrite.svg" width="88" alt="GhostWrite icon"></p>
<h1 align="center">GhostWrite</h1>
<p align="center"><strong>Write better. Anywhere. Offline.</strong></p>

Select text in a Windows app and press **Ctrl+Alt+G**. GhostWrite streams a rewrite on your CPU, highlights the changes and lets you edit the draft before copying it. After model setup, writing works offline without an API key.

[![GhostWrite changing the tone of a message to Sam and highlighting the edits](docs/media/preview.gif)](docs/media/ghostwrite.mp4)

**[Watch the full rewrite with sound](docs/media/ghostwrite.mp4)** · [Installation](docs/installation.md) · [Architecture and privacy](docs/architecture.md) · [Benchmarks](docs/benchmarks.md)

The video follows one email from selection to paste, including a second pass to soften the tone. GhostWrite and Qwen run locally during capture. The email editor, shortcut delivery and clipboard are simulated.

## Try a rewrite

| | Text |
| --- | --- |
| Selection | hey sam, can you send the revised quote by 3 pm on Thursday? |
| `/formal` | Hello Sam, please send the revised quote by 3 pm on Thursday. |
| After asking for a polite question | Hello Sam, can you please send the revised quote by 3 pm on Thursday? |

Use **Ctrl+D** to compare individual words or **Ctrl+R** to refine the draft. Try `/fix`, `/shorter` or any of the 28 built-in commands.

## Under the hood

Python and PyQt6 connect a Windows global shortcut to a serialized llama.cpp worker. Qwen2.5 runs from quantized GGUF files. The model manager resumes partial transfers and verifies the pinned SHA-256 digest before replacing a cached file.

The **398 MB Fast model** completed a short rewrite in a median **359 ms** on an Intel Core i5-11300H. This covers 60 service calls across 20 prompts and excludes startup and UI. See [raw results and limitations](docs/benchmarks.md).

[![Median time to first text and full rewrite. Fast took 167 and 359 ms. Balanced took 317 and 782 ms.](docs/media/latency.svg)](docs/benchmarks.md)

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

The default tests use offscreen Qt, temporary settings and no downloads. They skip two checks that require cached weights.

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
| `benchmarks/` | Timings, rewrite checks and raw results |
| `scripts/` | Developer setup, Windows builds and package checks |
| `docs/` | Measurements and known limitations |

## Current limitations

If the clipboard is busy or contains formats GhostWrite cannot preserve, GhostWrite asks Windows for the focused text selection without sending a copy shortcut. If the application does not expose a single selection, a manual text editor opens. It uses Ctrl+Insert for VS Code and Ctrl+C elsewhere. Applications that block simulated copy or use a separate clipboard owner may be incompatible. The small model can omit details, change intent or leave a draft unchanged.

## Releases and licensing

[Release notes](CHANGELOG.md) · [Recording and packaging](docs/release.md) · [Windows workflow](.github/workflows/windows.yml)

GhostWrite's original source and artwork use the [MIT License](LICENSE). PyQt6, Qt, the packaged Windows application and model weights have [additional terms](THIRD_PARTY.md). Check those before redistributing a build or using the Quality research model.
