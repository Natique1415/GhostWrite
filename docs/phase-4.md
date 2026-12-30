# Phase 4 · Desktop workflow

The [keyboard guide](../README.md#desktop-controls) covers selection, editing and copying. The palette follows the mouse pointer's screen when it opens. The preview follows the palette. The model label shows the active tier even when a different tier is staged for restart.

## Preferences

The shortcut uses Ctrl+Alt plus a letter from A to Z. GhostWrite checks for conflicts before replacing an active shortcut. If another app claims it before the next launch, open tray preferences, choose another letter and retry startup.

Custom commands start with a slash and a letter. Names allow up to 24 letters, digits and hyphens after the slash. They cannot replace built-in commands. Only save instructions you are comfortable storing in a local plain-text file. Timing is optional and measures the interval from starting the preview to the first displayed chunk and completion, including queue and UI delays.

## Review

Changes compares words, punctuation and spaces. It recomputes when you open the view, so manual edits are included. It escapes markup and uses both color and text decoration. Reordered phrases can appear as a removal followed by an addition. The comparison shows textual changes and cannot establish that a draft is accurate.

## Checks on Windows 11

- 73 tests passed with the Fast cache enabled. The standard run passed 71 and skipped two model-dependent tests.
- Offscreen Qt checks covered custom command delivery, saved preferences, rollback on shortcut conflict or write failure, keyboard actions, cancellation, editing, markup escaping, plain-text copy and timing visibility.
- Inspected dark and light review renders with synthetic text. Placement was tested on one virtual screen. Physical multi-monitor setups and mixed display scaling remain unverified.
- The [Windows check](../scripts/check_windows.py) exercised native registration, duplicate detection, live shortcut changes, synthetic message delivery and shortcut reuse. It also checked the archive and ran an offline rewrite in the packaged app with Python removed from PATH. It does not send physical keystrokes.
