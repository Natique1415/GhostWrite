# Component and model notices

The MIT grant in LICENSE covers the original GhostWrite code and artwork. The packaged app includes software under separate terms. Review redistribution requirements before publishing the Windows build.

## Desktop and inference

- [PyQt6](https://www.riverbankcomputing.com/software/pyqt/intro) offers GPL v3 and commercial licensing. The public wheel used here carries the GPL. The MIT grant alone does not cover distributing the combined executable. Before distributing under the GPL, make the required corresponding source available, including applicable dependency sources and build instructions. The local review ZIP contains the app source and installed notices, not all upstream sources.
- [Qt](https://www.qt.io/licensing/open-source-lgpl-obligations) and [SIP](https://www.riverbankcomputing.com/software/sip/) have separate licenses. Check the terms for the specific Qt modules and the ability to replace linked libraries before distribution.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) and [llama-cpp-python](https://github.com/abetlen/llama-cpp-python) provide CPU inference. [PyInstaller](https://pyinstaller.org/en/stable/license.html) packages the application. The app uses CPython, NumPy, pywin32, comtypes, psutil, keyboard and pyperclip. Exact Python dependencies and hashes are in requirements.txt and requirements-build.txt.
- The build includes Microsoft's OpenMP runtime from the build machine. Confirm applicable Microsoft redistribution terms before publishing. FFmpeg is used separately to create the video.

## Weights

The app downloads Q4_K_M GGUF conversions from bartowski on Hugging Face. The Qwen team created the original models. Weights are separate downloads and retain their own terms.

| Tier | Model and license | Conversion |
| --- | --- | --- |
| Fast | [Qwen2.5 0.5B Instruct, Apache 2.0](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/main/LICENSE) | [Fast GGUF](https://huggingface.co/bartowski/Qwen2.5-0.5B-Instruct-GGUF) |
| Balanced | [Qwen2.5 1.5B Instruct, Apache 2.0](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/blob/main/LICENSE) | [Balanced GGUF](https://huggingface.co/bartowski/Qwen2.5-1.5B-Instruct-GGUF) |
| Quality | [Qwen2.5 3B Instruct, Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE) | [Quality GGUF](https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF) |

Review the research license before choosing Quality, especially for commercial use.
