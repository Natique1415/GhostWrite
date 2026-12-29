"""
theme.py — single source of truth for colors and styles.

All colors are exposed as class attributes on ThemeManager so
popup_window and preview_window can reference them in paintEvent
and individual widget stylesheets without duplicating hex values.
"""

from PyQt6.QtCore import QObject, pyqtSignal


class _ThemeManager(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._mode = "dark"
        self._apply_mode()

    @property
    def mode(self) -> str:
        return self._mode

    def toggle(self):
        self._mode = "light" if self._mode == "dark" else "dark"
        self._apply_mode()
        self.changed.emit()

    def toggle_icon(self) -> str:
        return "☀" if self._mode == "dark" else "☾"

    def _apply_mode(self):
        if self._mode == "dark":
            self.BG = "#141414"
            self.BORDER = "#272727"
            self.DIVIDER = "#1f1f1f"
            self.FOOTER_BG = "#0f0f0f"
            self.TEXT = "#e8e8e8"
            self.SUBTEXT = "#666666"
            self.PLACEHOLDER = "#555555"
            self.HINT = "#666666"
            self.ITEM_SEL = "#242424"
            self.ITEM_HOVER = "#1c1c1c"
            self.ACCENT = "#5865f2"
            # preview specific
            self.PREV_BG = "#141414"
            self.PREV_HEADER_BG = "#0f0f0f"
            self.PREV_BOX_BG = "#0d0d0d"
            self.PREV_BOX_BORDER = "#1e1e1e"
            self.PREV_ORIG_TEXT = "#3f3f3f"
        else:
            self.BG = "#ffffff"
            self.BORDER = "#e0e0e0"
            self.DIVIDER = "#f0f0f0"
            self.FOOTER_BG = "#fafafa"
            self.TEXT = "#111111"
            self.SUBTEXT = "#999999"
            self.PLACEHOLDER = "#c0c0c0"
            self.HINT = "#999999"
            self.ITEM_SEL = "#f5f5f5"
            self.ITEM_HOVER = "#fafafa"
            self.ACCENT = "#5865f2"
            # preview specific
            self.PREV_BG = "#ffffff"
            self.PREV_HEADER_BG = "#fafafa"
            self.PREV_BOX_BG = "#fafafa"
            self.PREV_BOX_BORDER = "#ececec"
            self.PREV_ORIG_TEXT = "#c0c0c0"


ThemeManager = _ThemeManager()
