"""GhostWrite notices and a clipboard-independent path into the palette."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QCursor, QGuiApplication
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from ghostwrite.ui.theme import ThemeManager


class Feedback(QDialog):
    def __init__(self, message, *, manual=False):
        super().__init__()
        self.setWindowTitle("GhostWrite")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not manual)
        if not manual:
            self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(objectName="card")
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 17)
        layout.setSpacing(10)
        row = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QApplication.windowIcon().pixmap(24, 24))
        row.addWidget(logo)
        row.addWidget(QLabel("GhostWrite", objectName="brand"))
        row.addStretch()
        close = QPushButton("×", objectName="close")
        close.setAccessibleName("Close")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        row.addWidget(close)
        layout.addLayout(row)
        body = QLabel(message)
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setWordWrap(True)
        layout.addWidget(body)
        if manual:
            self.editor = QPlainTextEdit()
            self.editor.setPlaceholderText("Type or paste the text to edit")
            self.editor.setAccessibleName("Text to edit")
            self.editor.setTabChangesFocus(True)
            layout.addWidget(self.editor)
            proceed = QPushButton("Continue")
            proceed.setEnabled(False)
            self.editor.textChanged.connect(lambda: proceed.setEnabled(bool(self.editor.toPlainText().strip())))
            proceed.clicked.connect(self.accept)
            layout.addWidget(proceed, alignment=Qt.AlignmentFlag.AlignRight)
            self.editor.setFocus()
        t = ThemeManager
        self.setStyleSheet(f"""
            #card {{ background: {t.BG}; border: 1px solid {t.BORDER}; border-radius: 16px; }}
            QLabel {{ color: {t.TEXT}; font-size: 14px; }}
            #brand {{ font-size: 16px; font-weight: 600; }}
            QPlainTextEdit {{ background: {t.PREV_BOX_BG}; color: {t.TEXT}; padding: 9px;
                              border: 1px solid {t.BORDER}; border-radius: 9px; }}
            QPushButton {{ background: {t.ACCENT}; color: white; border: none;
                           border-radius: 9px; padding: 8px 16px; }}
            QPushButton:disabled {{ background: {t.ITEM_HOVER}; color: {t.HINT}; }}
            #close {{ background: transparent; color: {t.SUBTEXT}; font-size: 20px; padding: 0 4px; }}
        """)
        screen = QGuiApplication.screenAt(QCursor.pos()) or self.screen()
        self.setScreen(screen)
        bounds = screen.availableGeometry()
        self.setFixedWidth(min(500 if manual else 370, bounds.width() - 32))
        self.adjustSize()
        if manual:
            self.move(bounds.center() - self.rect().center())
        else:
            self.move(bounds.bottomRight() - self.rect().bottomRight())
            self.move(self.x() - 16, self.y() - 16)
            QTimer.singleShot(5000, self.close)
