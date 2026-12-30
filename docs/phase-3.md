# Phase 3 · Local inference

The main short-edit set improved on both models. A separate ten-case Fast check stayed flat. These numbers describe the supplied synthetic examples and should not be treated as general accuracy rates.

## What changed

- Shorter editing instructions ask Qwen to preserve names, dates, numbers and meaning. Formal requests discourage email templates. Retry includes the draft and identifies the original as the source of facts.
- Greedy decoding picks the highest-scoring next token. The repeat penalty is neutral so reusing a name or amount from the prompt carries no extra penalty. Identical requests may produce identical drafts.
- Warm-up evaluates the shared chat prefix and generates a single token. The context remains 2,048 tokens with the same CPU thread and batch settings.
- The model tokenizer counts the full input once and passes the resulting IDs to inference. The template alone can introduce special chat tokens. Literal chat markers in selected text are encoded as ordinary text. Natural-language instructions in a selection can still affect the model.
- The old 3,000-character clipping is gone. At least 64 tokens must remain for generation. Short inputs allow up to 400 output tokens. Longer inputs can use up to the prompt length plus 64, subject to the total context. A separate 32,768-character guard rejects unusually large inputs before tokenization. Hitting an output limit restores the previous draft.
- Local review hints flag some dropped names, numeric changes, English calendar terms, negations and new placeholders. The checks compare wording and counts. They cannot validate intent, relationships or every name.

## Rewrites

Each row counts outputs that retain every listed detail, meet the edit check, or pass both. The [case definitions and scoring rules](../benchmarks/rewrites.py) use text matching, including a few equivalences such as AM/PM spacing. Edit checks require a change, reject common preambles and placeholders, and apply case-specific rules such as fewer words or expected list structure.

| Cases | Listed details before → after | Edit before → after | Both before → after |
| --- | ---: | ---: | ---: |
| Fast, 20 cases × 3 runs | 48 → 57 of 60 | 51 → 57 of 60 | [42](../benchmarks/phase2-fast.json) → [54](../benchmarks/phase3-fast.json) of 60 |
| Balanced, same 20 cases once | 16 → 20 of 20 | 19 → 18 of 20 | [15](../benchmarks/phase2-balanced.json) → [18](../benchmarks/phase3-balanced.json) of 20 |
| Fast, 10 separate cases once | 8 → 8 of 10 | 8 → 8 of 10 | [6](../benchmarks/phase2-holdout.json) → [6](../benchmarks/phase3-holdout.json) of 10 |

The first 20 cases informed prompt selection. Repeats measure consistency and timing, with 20 distinct inputs. The other ten were written after choosing the generation settings. During review the scorer was corrected to accept “rain” for “raining” and require each list item to stay with its value. Both versions were rescored using the same rules.

Fast kept Sam and the Thursday deadline in the revised quote request. It still omitted Lisbon in a subject line and returned an unchanged retry. A passing result can also change intent. Asking whether a report is necessary differs from asking someone to send it. On the separate set, Fast preserved Lin but dropped Diego and split prices from their items. Balanced retained all checked terms but missed two shortening targets.

## Timing on the development machine

Windows 11 x64, Intel Core i5-11300H, 15.8 GiB usable RAM, CPython 3.13.5 and llama-cpp-python 0.3.38 CPU. Each report used a fresh process and verified cached weights. Load and warm-up are single measurements. The two edit columns are medians measured from the Python service call, excluding clipboard, UI and startup.

| Model and version | Load | Warm-up | First chunk | Complete edit | Peak working set |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fast before | 268 ms | 452 ms | 175 ms | 374 ms | 649 MiB |
| Fast after | 269 ms | 253 ms | 167 ms | 359 ms | 644 MiB |
| Balanced before | 984 ms | 808 ms | 342 ms | 831 ms | 1,746 MiB |
| Balanced after | 1,046 ms | 360 ms | 317 ms | 782 ms | 1,738 MiB |

File caching, background load and output lengths varied. Fast first-chunk latency on the separate cases went from 170 to 192 ms. These samples do not establish a consistent speedup across hardware.

## Reproduce

Use the [Windows setup](../BUILD.md) and existing model caches. The commands below write fresh reports to the ignored virtual environment. They do not download models or change saved settings.

```powershell
$env:GHOSTWRITE_TEST_MODEL = "$env:APPDATA\GhostWrite\models\Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
.\.venv\Scripts\python.exe -X faulthandler -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m benchmarks.rewrites --repeats 3 --output .venv\fast.json
.\.venv\Scripts\python.exe -m benchmarks.rewrites --tier balanced --output .venv\balanced.json
.\.venv\Scripts\python.exe -m benchmarks.rewrites --holdout --output .venv\holdout.json
```

For the earlier measurements, use the same benchmark module with the source package from commit `1f23ef1`. All 64 tests passed with the Fast model enabled. Without it, two tests skip. An additional Fast smoke test ran all 28 commands against one short announcement. Each completed with nonempty output. Some rewrites added details, including an invented date in a subject line. Review suggestions before copying. The 3B Quality model was not installed.

The rebuilt Windows executable passed the archive and checksum checks and completed an offline rewrite with Python removed from PATH. The Windows test also registered, dispatched and released the shortcut. The executable remains unsigned.
