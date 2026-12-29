# GhostWrite

A lightweight AI writing shortcut for Windows.
Select text anywhere → `Ctrl+Alt+G` → tell it what to do.

---

## Setup

```bash
# 1. clone / download the folder
# 2. create a virtual environment (recommended)
python -m venv venv
venv\Scripts\activate

# 3. install dependencies
pip install -r requirements.txt

# 4. run
python main.py
```

> **Note:** The `keyboard` library may ask for elevated permissions on some
> Windows setups. If the hotkey doesn't fire, try running as Administrator.

---

## Usage

1. Select any text in any app (Notepad, browser, VS Code, WhatsApp Web, etc.)
2. Press `Ctrl+Alt+G`
3. Type what you want:
   - Natural language: `make this more formal`, `fix the grammar`, `make it shorter`
   - Slash commands: `/fix`, `/formal`, `/casual`, `/shorter`, `/longer`, `/email`, `/summarize`
4. Preview window shows the result
5. Hit **Done** to copy to clipboard, or **Retry** to refine it

---

## Project Structure

```
ghostwrite/
├── main.py              # entry point + controller
├── hotkey_listener.py   # global shortcut (Ctrl+Alt+G)
├── clipboard_manager.py # grab selected text, restore clipboard
├── popup_window.py      # Raycast-style input popup
├── preview_window.py    # before/after + retry/done UI
├── llm_client.py        # async LLM calls (fake output in Phase 2)
└── requirements.txt
```

---

## Build Phases

| Phase | What | Status |
|-------|------|--------|
| 1 | Hotkey + clipboard grab + popup | ✅ Done |
| 2 | Fake preview window (test UX without LLM) | ✅ Done |
| 3 | Real LLM integration (OpenAI / Ollama / Claude) | 🔜 Next |
| 4 | Retry logic with context | ✅ Scaffolded |
| 5 | Intent parsing + smart routing | Later |

---

## LLM Configuration (Phase 3 — coming soon)

Create a `.env` file:

```
OPENAI_API_KEY=sk-...
# or
OLLAMA_BASE_URL=http://localhost:11434
```

---

## Known Limitations (MVP)

- Windows only (global hotkey + clipboard simulation)
- Some apps (e.g. certain games, admin-elevated windows) may block Ctrl+C simulation
- Auto-paste is intentionally NOT implemented — manual paste is safer
