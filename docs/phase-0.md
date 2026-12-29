# Phase 0 · Windows source baseline

The original source is preserved in local Git commit `615e5a4`. The reorganization moves modules into the `ghostwrite` package, updates imports and asset paths, and retains the root launcher. The model parameters, prompts, keyboard handling and generation logic are unchanged.

## Reproduce

After [setup](../BUILD.md), run the following in PowerShell from the project root. The optional integration test and the benchmark both require an existing Fast model. Neither downloads weights. The test takes the file location from the environment variable. The benchmark reads the standard cache under AppData.

```powershell
$env:GHOSTWRITE_TEST_MODEL = "$env:APPDATA\GhostWrite\models\Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m benchmarks.baseline --repeats 3 --output .venv\latest.json
```

The Qt test runs the background model loader, simulates delivery of selected text to the controller, types `/fix` into the command palette, and checks the streamed result in the preview. The desktop tray, global shortcut registration and system clipboard stay isolated. The benchmark uses temporary Fast settings and leaves the saved model tier alone.

## Measurements

Windows 11 x64, Intel Core i5-11300H, 8 logical processors, 15.8 GiB usable RAM. CPython 3.13.5, llama-cpp-python 0.3.38 CPU, PyQt6 6.11.0. The cached Qwen2.5-0.5B-Instruct Q4_K_M file contains 397,808,192 bytes. The service used 7 threads, a 2,048-token context and a 512-token batch size.

Each run used a fresh process, loaded the same cached file and performed the existing warm-up. The three synthetic prompts ran in the same order three times. The original run used the flat module imports before the move. The packaged source run used the new imports.

| Metric | [Original](../benchmarks/original.json) | [Phase 0](../benchmarks/phase0.json) |
| --- | ---: | ---: |
| Model load | 265.8 ms | 280.1 ms |
| Warm-up | 591.1 ms | 748.8 ms |
| Median time to first streamed chunk | 185.9 ms | 222.4 ms |
| Median time to complete an edit | 459.3 ms | 549.7 ms |
| Peak process working set | 562.1 MiB | 562.1 MiB |
| Nonempty rewrites | 9/9 | 9/9 |

These are timings of the Python inference service. They exclude Python import time, text capture, the UI, model download and network access. Windows file caching and background activity were uncontrolled. This small sample cannot establish a performance change or a minimum hardware requirement.

## What the checks showed

All nine stripped outputs matched their corresponding pre-move outputs. The model corrected “She dont know where the keys are.” to “She doesn't know where the keys are.” The formal rewrite dropped Sam's name and inserted email placeholders. One shortened response changed “our meeting” to “I'll be meeting”. The raw reports retain those examples for later quality comparisons.

The tests check module launch wiring, icon loading, settings, model locations, commands, retry prompts, the preview, copy intent, cached bootstrap and a real Qt rewrite. The no-model test run skips the real rewrite. A successful rewrite does not verify Windows shortcut interception, clipboard restoration across apps, failure recovery or executable packaging.

## Follow-up

- Phase 1 should cover overlapping inference, cancellation, clipboard restoration, thread-safe status delivery and shutdown.
- Phase 2 should cover verified downloads, consistent model switching and distribution.
- Phase 3 should measure a broader prompt set and score factual preservation before changing inference defaults.
