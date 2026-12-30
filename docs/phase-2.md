# Phase 2 verification

Tested on Windows 11 x64 with CPython 3.13.5, PyInstaller 6.19.0 and the Windows CPU build of llama.cpp.

## Model setup

The first launch offers three Qwen2.5 models. Each entry pins a repository revision, byte count and SHA-256 digest. The downloader keeps an interrupted transfer in a `.part` file and verifies the completed file before replacing the cached model. On startup the app checks the digest again before loading.

The live Fast download stopped after 1,048,576 bytes, resumed from that offset and passed verification at 397,808,192 bytes. A separate offscreen Qt test replayed the downloaded file into an empty profile. It started Fast, staged an existing Balanced model and activated Balanced after restart with network requests blocked by the test. Both models rewrote “She dont know where the keys are.” as “She doesn't know where the keys are.”

## Windows selection

The live test used a temporary text field and the source app with a separate profile. With Chromium data already on the clipboard, Ctrl+Alt+G captured the selected test sentence and opened the command popup. The test compared the clipboard buffers in memory before and after capture. All eight formats matched byte for byte, including HTML and three Chromium formats.

An earlier comparison caught a difference when restoring raw text buffers. The fix hands Windows a memory handle containing the original bytes, including existing terminators. The regression suite checks native buffer contents and release on error without changing the desktop clipboard. Unknown formats still prevent capture.

## Build and tests

- All 52 tests passed with the cached Fast model enabled. The default suite skips the real-model check.
- The packaged app completed an offline Fast rewrite in a temporary profile with Python removed from PATH. The archive contained the clipboard fix, Qt platform plugin and required CPU libraries. No GGUF files or settings were bundled.
- The Windows check confirmed standard-user execution, shortcut registration, conflict detection, Qt dispatch, release and reuse. The build checksum matched the executable.

See [the build instructions](../BUILD.md) for the package checks. To repeat the full test suite after installing Fast, run

```powershell
$env:GHOSTWRITE_TEST_MODEL = "$env:APPDATA\GhostWrite\models\Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
.\.venv\Scripts\python.exe -X faulthandler -m unittest discover -s tests -v
```

The executable is unsigned. These checks used the existing Windows host. A clean-machine installation, real Quality model inference and compatibility with every editor remain unverified.
