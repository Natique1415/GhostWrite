"""Shared type and color choices for the desktop surfaces."""

from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtCore import QObject, pyqtSignal


def interface_font():
    family = "Segoe UI Variable" if "Segoe UI Variable" in QFontDatabase.families() else "Segoe UI"
    font = QFont(family)
    font.setPixelSize(14)
    font.setHintingPreference(QFont.HintingPreference.PreferVerticalHinting)
    return font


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
            self.BG = "#202023"
            self.BORDER = "#404044"
            self.DIVIDER = "#38383c"
            self.FOOTER_BG = "#29292d"
            self.TEXT = "#f6f6f8"
            self.SUBTEXT = "#b5b5bf"
            self.PLACEHOLDER = "#969fb3"
            self.HINT = "#b5b5bf"
            self.ITEM_SEL = "#203d61"
            self.ITEM_HOVER = "#343438"
            self.ACCENT = "#0968d9"
            # preview specific
            self.PREV_BG = "#202023"
            self.PREV_HEADER_BG = "#29292d"
            self.PREV_BOX_BG = "#29292d"
            self.PREV_BOX_BORDER = "#404044"
            self.PREV_ORIG_TEXT = "#dadade"
        else:
            self.BG = "#ffffff"
            self.BORDER = "#e0e0e0"
            self.DIVIDER = "#f0f0f0"
            self.FOOTER_BG = "#f5f5f7"
            self.TEXT = "#111111"
            self.SUBTEXT = "#60606b"
            self.PLACEHOLDER = "#52525c"
            self.HINT = "#60606b"
            self.ITEM_SEL = "#eaf3ff"
            self.ITEM_HOVER = "#f5f5f7"
            self.ACCENT = "#0968d9"
            # preview specific
            self.PREV_BG = "#ffffff"
            self.PREV_HEADER_BG = "#f5f5f7"
            self.PREV_BOX_BG = "#f5f5f7"
            self.PREV_BOX_BORDER = "#ececec"
            self.PREV_ORIG_TEXT = "#52525c"


ThemeManager = _ThemeManager()
