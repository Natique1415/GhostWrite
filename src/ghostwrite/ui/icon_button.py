"""Small vector controls painted directly at the display's pixel density."""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QPushButton

from ghostwrite.ui.theme import ThemeManager


class IconButton(QPushButton):
    def __init__(self, glyph, label):
        super().__init__()
        self.glyph = glyph
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.setFixedSize(36, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoDefault(False)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, event):
        t = ThemeManager
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        hover = self.underMouse() or self.isDown()
        if hover or self.hasFocus():
            radius = min(self.width(), self.height()) / 2 - 2
            painter.setPen(QPen(QColor(t.ACCENT), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
            shade = QColor(t.TEXT)
            shade.setAlpha(38 if self.isDown() else 21)
            painter.setBrush(shade)
            painter.drawRoundedRect(QRectF(-radius, -radius, 2 * radius, 2 * radius), 9, 9)

        pen = QPen(QColor(t.TEXT if hover or self.hasFocus() else t.SUBTEXT), 1.65)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.glyph == "sliders":
            for x, y in ((3, -4), (-3, 4)):
                painter.drawLine(QPointF(-8, y), QPointF(x - 2.5, y))
                painter.drawLine(QPointF(x + 2.5, y), QPointF(8, y))
                painter.drawEllipse(QPointF(x, y), 2.5, 2.5)
        else:
            painter.drawLine(QPointF(-5, -5), QPointF(5, 5))
            painter.drawLine(QPointF(-5, 5), QPointF(5, -5))
