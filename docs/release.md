# GhostWrite 1.0.1 review checklist

This is a local release candidate. The Windows workflow tests and packages the project on pushes, pull requests and manual runs. It has read-only repository permissions and uploads a review artifact. It never creates a release or tag.

## Recreate the walkthrough

Use the [developer setup](../BUILD.md), install Fast through GhostWrite and put an FFmpeg build with libx264 and GIF palette filters on PATH. Alternatively set the FFMPEG environment variable to the full executable path. Run from the repository root.

```powershell
.\.venv\Scripts\python.exe scripts/demo.py
```

This replaces the MP4 and GIF in `docs/media` after both encodes succeed. Add `--proof` to inspect stills every half second in `build/proof` without changing either asset.

The 1080p60 video follows a single email through selection, `/formal`, review, retry and paste. The shorter GIF loops the first rewrite without the retry. The capture uses the real Qt controls and preserves the arrival times of local Qwen output. Reading pauses, cursor motion and zooms are choreographed. The renderer draws a sample email editor, delivers the selection through a test signal and isolates the clipboard. It never records the desktop. The music and interaction sounds are synthesized in `scripts/demo_audio.py`.

Timings visible in the recording vary between runs. The chart uses the [saved service benchmarks](benchmarks.md), which exclude UI overhead.

## Verify and package

Quit GhostWrite before rebuilding or registering the test shortcut. Run the commands in [BUILD.md](../BUILD.md), then run

```powershell
$env:GHOSTWRITE_TEST_MODEL = "$env:APPDATA\GhostWrite\models\Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
.\.venv\Scripts\python.exe -X faulthandler -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m scripts.release
```

The packager checks the EXE version, digest, manifest and bundled DLLs. It generates a ZIP and SHA256SUMS.txt under build/release. The ZIP contains the executable, matching checksum, application source, build and test files, installation instructions and notices from installed packages. Keep the ZIP and hashes together. CI builds may differ from the committed EXE. Use assets and checksums from the same run.

Before public distribution, review [third-party terms](../THIRD_PARTY.md), including the source requirements for the combined Qt application. Test in a clean Windows profile and review the unsigned binary warning. The Git history includes older builds and the current EXE. Review the history before making any repository public.

Use **GhostWrite 1.0.1 for Windows x64** as the release title. Use [the changelog](../CHANGELOG.md) for notes. Attach the reviewed ZIP, matching checksum list, MP4 and any required corresponding sources. No repository or release URL is assumed.
