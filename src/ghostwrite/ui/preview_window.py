"""
preview_window.py with streaming token support
"""

from time import perf_counter

from ghostwrite.core import preferences
from ghostwrite.ui.changes import changes_html
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QLineEdit,
    QFrame,
)
from PyQt6.QtCore import (
    Qt,
    pyqtSignal,
    QTimer,
    QPropertyAnimation,
    QEasingCurve,
    QPoint,
    QRect,
    pyqtProperty,
)
from PyQt6.QtGui import QShortcut, QKeySequence, QColor, QPainter, QPainterPath

from ghostwrite.inference.review import review_hint
from ghostwrite.integration.clipboard_manager import ClipboardError, ClipboardManager
from ghostwrite.ui.theme import ThemeManager


class PreviewWindow(QWidget):
    retry_requested = pyqtSignal(str, str, str)
    cancel_requested = pyqtSignal()

    def __init__(
        self, original_text: str, result_text: str, prompt_used: str, parent=None, *, model=None
    ):
        super().__init__(parent)
        self._model = model
        self.setWindowTitle("GhostWrite review")
        self._original = original_text
        self._result = result_text
        self._prompt = prompt_used
        self._clipboard = ClipboardManager()
        self._streaming = False
        self._loading = False
        self._opacity = 0.0

        self._setup_window()
        self._build_ui()
        self._apply_theme()
        ThemeManager.changed.connect(self._apply_theme)

    def _setup_window(self):
        self.setObjectName("PreviewWindow")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(620)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # header
        self._header = QWidget()
        self._header.setObjectName("PreviewHeader")
        hl = QHBoxLayout(self._header)
        hl.setContentsMargins(16, 10, 16, 10)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(24, 24))
        hl.addWidget(mark)
        self._prompt_label = QLabel("GhostWrite")
        self._prompt_label.setObjectName("PromptLabel")
        hl.addWidget(self._prompt_label)
        self._prompt_value = QLabel()
        self._prompt_value.setTextFormat(Qt.TextFormat.PlainText)
        self._set_prompt(self._prompt)
        self._prompt_value.setObjectName("PromptValue")
        hl.addWidget(self._prompt_value)
        hl.addStretch()

        self._model_label = QLabel(f"{self._model.label}  {self._model.parameters}" if self._model else "")
        hl.addWidget(self._model_label)
        self._close_btn = QPushButton("✕")
        self._close_btn.setObjectName("CloseBtn")
        self._close_btn.setFixedSize(28, 28)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setFlat(True)
        self._close_btn.setAccessibleName("Close preview")
        self._close_btn.clicked.connect(self.close)
        hl.addWidget(self._close_btn)

        root.addWidget(self._header)

        self._header_div = QFrame()
        self._header_div.setFixedHeight(1)
        root.addWidget(self._header_div)

        # body
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(20, 12, 20, 18)
        bl.setSpacing(10)

        self._orig_label = QLabel("Original")
        self._orig_label.setObjectName("SectionLabel")
        bl.addWidget(self._orig_label)

        self._original_box = QTextEdit()
        self._original_box.setObjectName("OriginalBox")
        self._original_box.setReadOnly(True)
        self._original_box.setPlainText(self._original)
        self._original_box.setFixedHeight(100)
        bl.addWidget(self._original_box)

        self._result_label = QLabel("Rewrite")
        self._result_label.setObjectName("SectionLabel")
        bl.addWidget(self._result_label)

        self._result_box = QTextEdit()
        self._result_box.setObjectName("ResultBox")
        self._result_box.setPlainText(self._result)
        self._result_box.setFixedHeight(150)
        bl.addWidget(self._result_box)

        self._changes_label = QLabel("Changes")
        self._legend = QLabel("Additions are underlined. Removals are crossed out.")
        self._changes_box = QTextEdit()
        self._changes_box.setReadOnly(True)
        self._changes_box.setFixedHeight(302)
        self._changes_box.setAccessibleName("Highlighted changes")
        change_heading = QHBoxLayout()
        change_heading.addWidget(self._changes_label)
        change_heading.addStretch()
        change_heading.addWidget(self._legend)
        bl.addLayout(change_heading)
        bl.addWidget(self._changes_box)
        for widget in (self._legend, self._changes_label, self._changes_box):
            widget.hide()
        for box in (self._result_box, self._original_box, self._changes_box):
            box.setAcceptRichText(False)
            box.setTabChangesFocus(True)
        self._original_box.setAccessibleName("Original text")
        self._result_box.setAccessibleName("Editable rewrite")
        self._stats = QLabel()
        self._stats.hide()
        bl.addWidget(self._stats)
        self._status = QLabel("")
        self._status.setObjectName("StatusLabel")
        self._status.setWordWrap(True)
        self._status.hide()
        bl.addWidget(self._status)

        self._retry_input = QLineEdit()
        self._retry_input.setAccessibleName("Retry instruction")
        self._retry_input.setObjectName("RetryInput")
        self._retry_input.setPlaceholderText(
            'Tweak it, e.g. "make it warmer" or "shorter"'
        )
        self._retry_input.returnPressed.connect(self._on_retry_send)
        self._retry_input.hide()
        bl.addWidget(self._retry_input)

        root.addWidget(body)

        # footer
        self._footer = QWidget()
        self._footer.setObjectName("PreviewFooter")
        fl = QHBoxLayout(self._footer)
        fl.setContentsMargins(20, 12, 20, 14)
        fl.setSpacing(10)

        self._changes_btn = QPushButton("Changes")
        self._changes_btn.setObjectName("RetryBtn")
        self._changes_btn.setCheckable(True)
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self._changes_btn.click)
        self._changes_btn.setToolTip("Toggle changes (Ctrl+D)")
        self._changes_btn.toggled.connect(self._toggle_changes)
        fl.addWidget(self._changes_btn)
        self._retry_btn = QPushButton("Retry")
        self._retry_btn.setObjectName("RetryBtn")
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self._retry_btn.click)
        self._retry_btn.setToolTip("Retry (Ctrl+R)")
        self._retry_btn.clicked.connect(self._toggle_retry)
        fl.addWidget(self._retry_btn)
        self._stop_btn = QPushButton("Stop generating")
        self._stop_btn.setObjectName("RetryBtn")
        self._stop_btn.clicked.connect(self._cancel)
        self._stop_btn.hide()
        fl.addWidget(self._stop_btn)
        fl.addStretch()

        self._done_btn = QPushButton("Copy to clipboard")
        self._done_btn.setObjectName("DoneBtn")
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._done_btn.click)
        self._done_btn.setToolTip("Copy rewrite (Ctrl+Enter)")
        self._done_btn.clicked.connect(self._on_done)
        fl.addWidget(self._done_btn)

        root.addWidget(self._footer)

    def _set_prompt(self, text):
        self._prompt_value.setText(self.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 210))

    def _toggle_changes(self, checked):
        for w in (self._original_box, self._orig_label, self._result_box, self._result_label):
            w.setVisible(not checked)
        self._changes_box.setVisible(checked)
        self._legend.setVisible(checked)
        self._changes_label.setVisible(checked)
        self._changes_btn.setText("Edit draft" if checked else "Changes")
        if checked:
            self._changes_box.setHtml(changes_html(
                self._original, self._result_box.toPlainText(), ThemeManager.mode == "dark"))
        self.adjustSize()

    def _get_opacity(self):
        return self._opacity

    def _set_opacity(self, value):
        self._opacity = value
        self.update()

    animatedOpacity = pyqtProperty(float, _get_opacity, _set_opacity)

    def showEvent(self, event):
        super().showEvent(event)
        screen_geo = self.screen().availableGeometry()
        self.setFixedWidth(min(620, screen_geo.width()))
        self._pos_x = screen_geo.center().x() - self.width() // 2
        self._pos_y = screen_geo.center().y() - self.height() // 2
        start_y = self._pos_y + 14  # slide up from below
        self.move(self._pos_x, start_y)

        self._fade_in = QPropertyAnimation(self, b"animatedOpacity")
        self._fade_in.setDuration(140)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_in.start()

        self._slide_in = QPropertyAnimation(self, b"pos")
        self._slide_in.setDuration(160)
        self._slide_in.setStartValue(QPoint(self._pos_x, start_y))
        self._slide_in.setEndValue(QPoint(self._pos_x, self._pos_y))
        self._slide_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide_in.start()
        self.activateWindow()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._opacity)
        path = QPainterPath()
        path.addRoundedRect(1, 1, self.width() - 2, self.height() - 2, 13, 13)
        painter.fillPath(path, QColor(ThemeManager.PREV_BG))
        painter.setPen(QColor(ThemeManager.BORDER))
        painter.drawPath(path)

    def _apply_theme(self):
        t = ThemeManager

        self._header.setStyleSheet(f"""
            QWidget#PreviewHeader {{
                background: {t.PREV_HEADER_BG};
                border-top-left-radius: 13px;
                border-top-right-radius: 13px;
            }}
        """)
        self._header_div.setStyleSheet(f"background: {t.DIVIDER};")
        self._close_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; border: none;
                color: {t.SUBTEXT}; font-size: 13px; border-radius: 6px;
            }}
            QPushButton:hover {{ background: {'#2a2a2a' if t.mode == 'dark' else '#f0f0f0'}; color: {t.TEXT}; }}
        """)
        self._prompt_label.setStyleSheet(
            f"color: {t.TEXT}; font-size: 16px; font-weight: 600; margin-right: 4px;"
        )
        self._prompt_value.setStyleSheet(f"color: {t.SUBTEXT}; font-size: 13px; padding: 3px 9px; background: {t.BG}; border-radius: 8px;")

        for lbl in [self._orig_label, self._result_label, self._changes_label]:
            lbl.setStyleSheet(
                f"color: {t.TEXT}; font-size: 14px; font-weight: 600; margin-top: 3px;"
            )

        self._status.setStyleSheet(f"color: {t.TEXT}; font-size: 14px;")
        self._model_label.setStyleSheet(f"color: {t.SUBTEXT}; font-size: 13px;")
        self._legend.setStyleSheet(f"color: {t.SUBTEXT}; font-size: 13px;")
        self._stats.setStyleSheet(f"color: {t.SUBTEXT}; font-size: 13px;")

        box = f"border-radius: 9px; font-size: 16px; padding: 11px; background: {t.PREV_BOX_BG}; border: 1px solid {t.PREV_BOX_BORDER};"
        self._changes_box.setStyleSheet(f"QTextEdit {{ {box} color: {t.TEXT}; }}")
        if self._changes_btn.isChecked():
            self._toggle_changes(True)
        self._original_box.setStyleSheet(
            f"QTextEdit#OriginalBox {{ {box} color: {t.PREV_ORIG_TEXT}; }}"
        )
        self._result_box.setStyleSheet(
            f"QTextEdit#ResultBox {{ {box} color: {t.TEXT}; }}"
        )

        self._retry_input.setStyleSheet(f"""
            QLineEdit#RetryInput {{
                background: {t.PREV_BOX_BG}; border: 1px solid {t.ACCENT};
                border-radius: 10px; color: {t.TEXT}; font-size: 14px; padding: 9px 12px;
            }}
        """)
        self._footer.setStyleSheet(f"""
            QWidget#PreviewFooter {{
                background: {t.PREV_HEADER_BG};
                border-top: 1px solid {t.DIVIDER};
                border-bottom-left-radius: 13px;
                border-bottom-right-radius: 13px;
            }}
        """)
        self._retry_btn.setStyleSheet(f"""
            QPushButton#RetryBtn {{
                background: transparent; border: 1px solid {t.BORDER};
                border-radius: 10px; color: {t.SUBTEXT}; font-size: 14px; padding: 8px 18px;
            }}
            QPushButton#RetryBtn:hover, QPushButton#RetryBtn:focus {{ border-color: {t.SUBTEXT}; color: {t.TEXT}; }}
        """)
        self._done_btn.setStyleSheet(f"""
            QPushButton#DoneBtn {{
                background: {t.ACCENT}; border: none; border-radius: 10px;
                color: white; font-size: 14px; font-weight: 600; padding: 8px 20px;
            }}
            QPushButton#DoneBtn:hover {{ background: #1479ed; }}
            QPushButton#DoneBtn:disabled {{ background: {'#1e1e3a' if t.mode == 'dark' else '#e0e0f5'}; color: {'#444' if t.mode == 'dark' else '#aaa'}; }}
        """)
        self._changes_btn.setStyleSheet(self._retry_btn.styleSheet())
        self._stop_btn.setStyleSheet(self._retry_btn.styleSheet())
        self.update()

    # ------------------------------------------------------------------
    # streaming
    # ------------------------------------------------------------------

    def append_token(self, token: str):
        """Called per-token during streaming. Clears placeholder on first token."""
        if not self._streaming:
            self._first = perf_counter()
            self._streaming = True
            self._result_box.clear()
            self._status.hide()
        cursor = self._result_box.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(token)
        self._result_box.setTextCursor(cursor)

    # ------------------------------------------------------------------
    # public
    # ------------------------------------------------------------------

    def update_result(self, new_result: str):
        self._result = new_result
        self._streaming = False
        self._result_box.setPlainText(new_result)
        self._changes_btn.setEnabled(bool(new_result.strip()))
        self._retry_input.hide()
        self._retry_input.clear()
        self._status.hide()
        self.adjustSize()

    def show_loading(self, message: str = "Thinking…"):
        self._result = self._result_box.toPlainText()
        self._result_box.setReadOnly(True)
        self._changes_btn.setChecked(False)
        self._changes_btn.setEnabled(False)
        self._stats.hide()
        self._started = self._first = perf_counter()
        self._loading = True
        self._retry_input.hide()
        self._retry_input.clear()
        self._retry_btn.setText("Retry")
        self._retry_btn.hide()
        self._stop_btn.show()
        self._streaming = False
        self._status.setText(message)
        self._status.show()
        self._done_btn.setEnabled(False)
        self._retry_btn.setEnabled(False)

    def hide_loading(self):
        self._changes_btn.setEnabled(bool(self._result_box.toPlainText().strip()))
        self._loading = False
        self._result_box.setReadOnly(False)
        self._stop_btn.hide()
        self._retry_btn.show()
        self._streaming = False
        self._status.hide()
        self._done_btn.setEnabled(True)
        self._retry_btn.setEnabled(True)

    def finish_generation(self, result):
        self.hide_loading()
        elapsed = perf_counter() - self._started
        if preferences.load()["stats"]:
            self._stats.setText(f"First response  {(self._first-self._started)*1000:.0f} ms        Total  {elapsed:.2f} s")
            self._stats.show()
            self.adjustSize()
        hint = review_hint(self._original, result)
        if hint:
            self._status.setText(hint)
            self._status.show()
            self.adjustSize()

    def show_failure(self, message):
        self.update_result(self._result)
        self.hide_loading()
        self._done_btn.setEnabled(bool(self._result.strip()))
        self._status.setText(message)
        self._status.show()
        self.adjustSize()

    def _cancel(self):
        if self._loading:
            self.cancel_requested.emit()
            self.show_failure("Generation stopped. Retry to revise your draft.")

    # ------------------------------------------------------------------
    # handlers
    # ------------------------------------------------------------------

    def _toggle_retry(self):
        if self._retry_input.isHidden():
            self._retry_input.show()
            self._retry_input.setFocus()
            self._retry_btn.setText("Cancel")
        else:
            self._retry_input.hide()
            self._retry_input.clear()
            self._retry_btn.setText("Retry")
        self.adjustSize()

    def _on_retry_send(self):
        retry_prompt = self._retry_input.text().strip()
        if self._loading or not retry_prompt:
            return
        self._set_prompt(retry_prompt)
        self.show_loading("Retrying…")
        self.retry_requested.emit(
            self._original, self._result_box.toPlainText(), retry_prompt
        )

    def _on_done(self):
        try:
            self._clipboard.copy_to_clipboard(self._result_box.toPlainText())
        except ClipboardError as exc:
            self._status.setText(str(exc))
            self._status.show()
            self.adjustSize()
            return
        self._done_btn.setText("Copied!")
        self._done_btn.setEnabled(False)
        self._retry_btn.setEnabled(False)
        self._retry_input.hide()
        self._bounce_done_btn()
        QTimer.singleShot(900, self.close)

    def _bounce_done_btn(self):
        """Scale the done button up slightly then back satisfying micro-animation."""
        orig = self._done_btn.geometry()
        expand = 3  # px to grow in each direction

        grown = QRect(
            orig.x() - expand,
            orig.y() - expand,
            orig.width() + expand * 2,
            orig.height() + expand * 2,
        )

        self._bounce_out = QPropertyAnimation(self._done_btn, b"geometry")
        self._bounce_out.setDuration(100)
        self._bounce_out.setStartValue(orig)
        self._bounce_out.setEndValue(grown)
        self._bounce_out.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._bounce_in = QPropertyAnimation(self._done_btn, b"geometry")
        self._bounce_in.setDuration(120)
        self._bounce_in.setStartValue(grown)
        self._bounce_in.setEndValue(orig)
        self._bounce_in.setEasingCurve(QEasingCurve.Type.OutBack)

        self._bounce_out.finished.connect(self._bounce_in.start)
        self._bounce_out.start()

    def closeEvent(self, event):
        if self._loading:
            self.cancel_requested.emit()
            self._loading = False
        try:
            ThemeManager.changed.disconnect(self._apply_theme)
        except Exception:
            pass
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self._loading:
                self._cancel()
            else:
                self.close()
            return
        super().keyPressEvent(event)
