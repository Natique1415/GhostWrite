"""
model_selector.py — tray-launched model switcher window
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QGraphicsDropShadowEffect,
)
from PyQt6.QtCore import Qt, pyqtSignal, QPropertyAnimation, QEasingCurve, QPoint, pyqtProperty
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QScreen

from ghostwrite.ui.theme import ThemeManager
from ghostwrite.models.model_registry import MODELS, is_downloaded, stars, format_size
from ghostwrite.core import settings as Settings


class ModelCard(QWidget):
    """Single model option card."""
    selected = pyqtSignal(str)   # emits tier

    def __init__(self, tier: str, current_tier: str, parent=None):
        super().__init__(parent)
        self._tier = tier
        self._info = MODELS[tier]
        self._is_current = (tier == current_tier)
        self._build()
        self._apply_theme()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        top = QHBoxLayout()

        self._name_lbl = QLabel(self._info.label)
        self._name_lbl.setObjectName("CardName")
        top.addWidget(self._name_lbl)

        top.addStretch()

        # download badge or active badge
        self._badge = QLabel()
        self._badge.setObjectName("CardBadge")
        self._refresh_badge()
        top.addWidget(self._badge)

        layout.addLayout(top)

        self._desc_lbl = QLabel(self._info.description)
        self._desc_lbl.setObjectName("CardDesc")
        layout.addWidget(self._desc_lbl)

        stats = QHBoxLayout()
        stats.setSpacing(16)

        speed_lbl = QLabel(f"Speed  {stars(self._info.speed_stars)}")
        speed_lbl.setObjectName("CardStats")
        stats.addWidget(speed_lbl)

        quality_lbl = QLabel(f"Quality  {stars(self._info.quality_stars)}")
        quality_lbl.setObjectName("CardStats")
        stats.addWidget(quality_lbl)

        ram_lbl = QLabel(f"RAM  {self._info.min_ram_gb}GB+")
        ram_lbl.setObjectName("CardStats")
        stats.addWidget(ram_lbl)

        stats.addStretch()
        layout.addLayout(stats)

        if not self._is_current:
            self._select_btn = QPushButton(self._btn_label())
            self._select_btn.setObjectName("SelectBtn")
            self._select_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._select_btn.clicked.connect(lambda: self.selected.emit(self._tier))
            layout.addWidget(self._select_btn)

    def _refresh_badge(self):
        if self._is_current:
            self._badge.setText("Active")
        elif is_downloaded(self._tier):
            self._badge.setText("Downloaded")
        else:
            self._badge.setText(format_size(self._info.size_mb))

    def _btn_label(self) -> str:
        """Always read fresh from disk — never cached."""
        if is_downloaded(self._tier):
            return "Switch to this model"
        return f"Download and switch  ({format_size(self._info.size_mb)})"

    def refresh(self):
        """Call after a download completes to update button + badge."""
        self._refresh_badge()
        if hasattr(self, "_select_btn"):
            self._select_btn.setText(self._btn_label())

    def _apply_theme(self):
        t = ThemeManager
        is_active = self._is_current

        border_color = t.ACCENT if is_active else t.BORDER
        bg_color = t.ITEM_SEL if is_active else t.PREV_BOX_BG

        self.setStyleSheet(f"""
            QWidget {{
                background: {bg_color};
                border: 1px solid {border_color};
                border-radius: 10px;
            }}
            QLabel#CardName {{
                color: {t.TEXT}; font-size: 14px; font-weight: 600;
                background: transparent; border: none;
            }}
            QLabel#CardDesc {{
                color: {t.SUBTEXT}; font-size: 12px;
                background: transparent; border: none;
            }}
            QLabel#CardStats {{
                color: {t.HINT}; font-size: 11px; letter-spacing: 0.5px;
                background: transparent; border: none;
            }}
            QLabel#CardBadge {{
                color: {'white' if is_active else t.SUBTEXT};
                background: {t.ACCENT if is_active else t.ITEM_HOVER};
                border: none; border-radius: 4px;
                font-size: 10px; font-weight: 600;
                padding: 2px 7px;
            }}
            QPushButton#SelectBtn {{
                background: {t.ACCENT}; border: none; border-radius: 7px;
                color: white; font-size: 12px; font-weight: 600;
                padding: 6px 14px; margin-top: 4px;
            }}
            QPushButton#SelectBtn:hover {{ background: #6875f5; }}
        """)


class ModelSelectorWindow(QWidget):
    """Floating model selection window, launched from tray."""

    model_change_requested = pyqtSignal(str)   # emits new tier

    def __init__(self, parent=None):
        super().__init__(parent)
        self._opacity = 0.0
        self._current_tier = Settings.get("model_tier")
        self._setup_window()
        self._build_ui()
        self._center()
        ThemeManager.changed.connect(self._rebuild)

    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedWidth(480)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        # header
        header = QHBoxLayout()
        title = QLabel("Choose Model")
        title.setStyleSheet(f"color: {ThemeManager.TEXT}; font-size: 15px; font-weight: 600;")
        header.addWidget(title)
        header.addStretch()

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 28)
        close_btn.setFlat(True)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        close_btn.setStyleSheet(f"""
            QPushButton {{ background: transparent; border: none; color: {ThemeManager.SUBTEXT}; font-size: 12px; border-radius: 6px; }}
            QPushButton:hover {{ background: {ThemeManager.ITEM_HOVER}; color: {ThemeManager.TEXT}; }}
        """)
        header.addWidget(close_btn)
        root.addLayout(header)

        # note about swap on next launch
        self._note = QLabel("Changes take effect on next launch. New models download in the background.")
        self._note.setWordWrap(True)
        self._note.setStyleSheet(f"color: {ThemeManager.HINT}; font-size: 11px;")
        root.addWidget(self._note)

        # model cards
        for tier in ["fast", "balanced", "quality"]:
            card = ModelCard(tier, self._current_tier)
            card.selected.connect(self._on_model_selected)
            root.addWidget(card)

        self.adjustSize()

    def _rebuild(self):
        # full rebuild on theme change — easiest way to recolor all cards
        old = self.layout()
        if old:
            while old.count():
                item = old.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            QWidget().setLayout(old)
        self._build_ui()
        self.update()

    def _on_model_selected(self, tier: str):
        Settings.set("model_tier", tier)
        self.model_change_requested.emit(tier)
        self.close()

    def _get_opacity(self):
        return self._opacity

    def _set_opacity(self, v):
        self._opacity = v
        self.update()

    animatedOpacity = pyqtProperty(float, _get_opacity, _set_opacity)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._opacity)
        path = QPainterPath()
        path.addRoundedRect(1, 1, self.width() - 2, self.height() - 2, 13, 13)
        painter.fillPath(path, QColor(ThemeManager.BG))
        painter.setPen(QColor(ThemeManager.BORDER))
        painter.drawPath(path)

    def showEvent(self, event):
        # Rebuild cards fresh every time window opens so downloaded state is current
        self._current_tier = Settings.get("model_tier")
        self._rebuild()
        super().showEvent(event)
        self._fade = QPropertyAnimation(self, b"animatedOpacity")
        self._fade.setDuration(140)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.start()

        self._slide = QPropertyAnimation(self, b"pos")
        self._slide.setDuration(160)
        start = QPoint(self.x(), self.y() + 14)
        self._slide.setStartValue(start)
        self._slide.setEndValue(self.pos())
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.start()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        super().keyPressEvent(event)

    def closeEvent(self, event):
        try:
            ThemeManager.changed.disconnect(self._rebuild)
        except Exception:
            pass
        super().closeEvent(event)

    def _center(self):
        screen = QScreen.availableGeometry(self.screen())
        self.move(
            screen.center().x() - self.width() // 2,
            screen.center().y() - self.height() // 2,
        )
