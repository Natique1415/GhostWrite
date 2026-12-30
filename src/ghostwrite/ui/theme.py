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

    def set_light(self, light):
        self._mode = "light" if light else "dark"
        self._apply_mode()
        self.changed.emit()

    def _apply_mode(self):
        if self._mode == "dark":
            self.BG = "#151823"
            self.BORDER = "#34394a"
            self.DIVIDER = "#1f1f1f"
            self.FOOTER_BG = "#10131d"
            self.TEXT = "#e8e8e8"
            self.SUBTEXT = "#a5acbe"
            self.PLACEHOLDER = "#969fb3"
            self.HINT = "#a5acbe"
            self.ITEM_SEL = "#303759"
            self.ITEM_HOVER = "#22283b"
            self.ACCENT = "#5055d5"
            # preview specific
            self.PREV_BG = "#151823"
            self.PREV_HEADER_BG = "#10131d"
            self.PREV_BOX_BG = "#10131d"
            self.PREV_BOX_BORDER = "#34394a"
            self.PREV_ORIG_TEXT = "#c2c8d6"
        else:
            self.BG = "#ffffff"
            self.BORDER = "#e0e0e0"
            self.DIVIDER = "#f0f0f0"
            self.FOOTER_BG = "#fafafa"
            self.TEXT = "#111111"
            self.SUBTEXT = "#566078"
            self.PLACEHOLDER = "#536078"
            self.HINT = "#566078"
            self.ITEM_SEL = "#f5f5f5"
            self.ITEM_HOVER = "#fafafa"
            self.ACCENT = "#5055d5"
            # preview specific
            self.PREV_BG = "#ffffff"
            self.PREV_HEADER_BG = "#fafafa"
            self.PREV_BOX_BG = "#fafafa"
            self.PREV_BOX_BORDER = "#ececec"
            self.PREV_ORIG_TEXT = "#536078"


ThemeManager = _ThemeManager()
