# Phase 1 · Reliability

GhostWrite now serializes inference. Each request has its own cancellation event. A replacement invalidates pending Qt notifications immediately and waits its turn on the worker. Stop restores the pre-request draft. Closing the preview also cancels generation. The service publishes the model only after successful warm-up.

Startup, download progress and failures reach the main Qt thread through queued signals. Quit unregisters the hotkey, waits for pending clipboard restoration and worker cleanup, then unloads the model. Cancellation is cooperative. A native call or network read already in progress can delay exit until it returns or times out.

## Verification

Run the [cached Fast model test command](phase-0.md#reproduce) after setup. Without the model variable, 32 offline tests run and one integration test skips. All 33 passed in three consecutive runs with the cached 0.5B model.

| Check | Result |
| --- | --- |
| Rapid replacement | A blocked request followed by 50 submissions produced only the latest result. |
| Real Qt inference | Rewrite, stop after the first chunk, recover the previous draft, retry and shut down during a subsequent stream all passed. |
| Recovery | Simulated warm-up, registration, download, clipboard and generation errors exercised cleanup and retry paths. |
| Native Windows clipboard | Synthetic Unicode, HTML and RTF survived a round trip. A hidden Windows EDIT field also passed selection and restoration checks. |
| Desktop selection | The capture routine matched synthetic text in Notepad, an offline Edge text area and VS Code. VS Code used Ctrl+Insert after Ctrl+C failed with Vim-style editing active. |
| Output regression | All nine [Phase 1 outputs](../benchmarks/phase1.json) matched [Phase 0](../benchmarks/phase0.json). Median first chunk was 213 ms and median completion was 603 ms. This small sample does not establish a speed change. |

The desktop checks invoked the capture routine directly. An automated Ctrl+Alt+G event did not trigger the keyboard listener. The library filters injected Alt combinations. A physical keyboard shortcut remains unverified. The default test suite does not send global keystrokes or use the live clipboard.

Clipboard restoration covers known memory-backed formats. The app declines unsupported snapshots and leaves a newer or unrelated clipboard update alone when detected. Extremely late copies, applications that copy a whole line without a selection, or a clipboard lock that outlasts the retry window remain limitations. Explicitly copying the finished draft replaces the clipboard by design.
