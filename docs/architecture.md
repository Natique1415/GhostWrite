# From selection to editable draft

```mermaid
flowchart TD
  A[Windows hotkey] --> B[Capture worker]
  B -->|Snapshot available| C[Copy selection and restore clipboard]
  B -->|Cannot back up| D[Windows UI Automation]
  D -->|Selection unavailable| E[Manual entry]
  C --> F[Qt command palette]
  D -->|Selection| F
  E --> F
  F --> G[Token budget and prompt]
  G --> H[Serialized llama.cpp worker]
  H -->|Queued chunks| I[Editable preview and word diff]
  I -->|Retry with draft| G
  I -->|Explicit copy| J[Windows clipboard]
  K[Hugging Face] -->|Model setup| L[Staged download and SHA-256 check]
  L --> M[Local GGUF cache]
  M --> H
```

The Qt thread owns the windows. A background setup worker verifies a pinned model, loads it and runs a one-token warm-up. The active tier remains available while a replacement is prepared. A verified pending choice takes effect on restart.

The capture worker checks focus and clipboard ownership. If another application has copied newer content, GhostWrite avoids overwriting it. The inference client serializes generation. Cancellation invalidates queued signals belonging to the previous request. A stopped or incomplete edit restores the prior draft.

## Privacy and offline operation

Model setup contacts Hugging Face and its download infrastructure. A valid cached model supports local generation without an API key. A missing or corrupt cache may trigger another download. The app sends no selected text to a remote inference service.

Capture can temporarily put the selection on the Windows clipboard. Clipboard history, sync, or third-party clipboard utilities may retain copies. Explicit copy replaces the clipboard. Avoid selecting passwords or confidential material on shared systems.

- `%APPDATA%\GhostWrite` contains model files, tier settings and plain-text preferences, including custom instructions.
- `%LOCALAPPDATA%\GhostWrite\events.log` records event names and error types. The application excludes prompts and generated drafts from this log.
- The demo uses synthetic text, a temporary preferences file and a mocked clipboard. It does not record your desktop.
