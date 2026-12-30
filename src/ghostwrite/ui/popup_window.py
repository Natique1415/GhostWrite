"""
popup_window.py with fade-in + slide-down animation
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QLabel, QFrame,
    QPushButton, QStyledItemDelegate, QStyle,
)
from PyQt6.QtCore import (
    Qt, pyqtSignal, QPropertyAnimation, QEasingCurve,
    QSize, QPoint, QTimer, pyqtProperty,
)
from PyQt6.QtGui import (
    QColor, QKeyEvent, QGuiApplication, QCursor, QPainter, QPainterPath, QPalette, QShortcut, QKeySequence,
)

from ghostwrite.core import preferences
from ghostwrite.ui.theme import ThemeManager
from ghostwrite.inference.prompt_builder import VISIBLE_COMMANDS



class _AccentDelegate(QStyledItemDelegate):
    """Draws a left accent bar on the selected/active list item."""

    def __init__(self, accent_color: str, parent=None):
        super().__init__(parent)
        self._accent = QColor(accent_color)

    def paint(self, painter, option, index):
        # let Qt draw the normal background + text first
        super().paint(painter, option, index)

        # draw accent bar only on selected item
        if option.state & QStyle.StateFlag.State_Selected:
            bar_width = 3
            bar_rect = option.rect.adjusted(0, 3, 0, -3)
            bar_rect.setWidth(bar_width)
            painter.fillRect(bar_rect, self._accent)


class PopupWindow(QWidget):
    submitted = pyqtSignal(str, str)
    model_requested = pyqtSignal()
    preferences_requested = pyqtSignal()

    def __init__(self, selected_text: str, parent=None, *, model=None):
        super().__init__(parent)
        self._model = model
        self._selected_text = selected_text
        self.setWindowTitle("GhostWrite commands")
        self._opacity = 0.0

        self._setup_window()
        self._build_ui()
        self._center_top()
        self._apply_theme()
        ThemeManager.changed.connect(self._apply_theme)

    # ------------------------------------------------------------------
    # window
    # ------------------------------------------------------------------

    def _setup_window(self):
        self.setObjectName("GhostPopup")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedWidth(600)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._selection = QLabel()
        self._selection.setTextFormat(Qt.TextFormat.PlainText)
        self._selection.setAccessibleName("Selected text")
        self._selection.setFixedHeight(40)
        root.addWidget(self._selection)

        # input row
        top_row = QWidget()
        top_row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        tl = QHBoxLayout(top_row)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)

        self._input = QLineEdit()
        self._input.setObjectName("PromptInput")
        self._input.setAccessibleName("Rewrite instruction")
        self._input.setPlaceholderText("Describe an edit or type / for commands")
        self._input.textChanged.connect(self._on_text_changed)
        self._input.installEventFilter(self)
        tl.addWidget(self._input)

        self._settings_btn = QPushButton(f"{self._model.label}  {self._model.parameters}" if self._model else "Model")
        self._settings_btn.setObjectName("ThemeBtn")
        self._settings_btn.setFixedSize(116, 48)
        self._settings_btn.setToolTip("Choose another model")
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.setFlat(True)
        self._settings_btn.clicked.connect(self.model_requested.emit)
        tl.addWidget(self._settings_btn)

        self._preferences_btn = QPushButton()
        self._preferences_btn.setObjectName("ThemeBtn")
        self._preferences_btn.setFixedSize(44, 48)
        self._preferences_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preferences_btn.setFlat(True)
        self._preferences_btn.clicked.connect(self.preferences_requested.emit)
        self._preferences_btn.setAccessibleName("Preferences")
        self._preferences_btn.setToolTip("Preferences (Ctrl+,)")
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self._preferences_btn.click)
        tl.addWidget(self._preferences_btn)

        root.addWidget(top_row)

        self._divider = QFrame()
        self._divider.setObjectName("InputDivider")
        self._divider.setFixedHeight(1)
        root.addWidget(self._divider)

        # command list
        self._command_list = QListWidget()
        self._command_list.setObjectName("CommandList")
        self._command_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._command_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # prevent list consuming arrow keys
        self._command_list.setAccessibleName("Editing commands")
        self._delegate = _AccentDelegate(ThemeManager.ACCENT, self._command_list)
        self._command_list.setItemDelegate(self._delegate)
        self._command_list.hide()
        self._command_list.itemClicked.connect(self._on_command_clicked)
        self.refresh_commands()
        root.addWidget(self._command_list)

        # footer
        self._footer = QWidget()
        self._footer.setObjectName("Footer")
        fl = QHBoxLayout(self._footer)
        fl.setContentsMargins(16, 0, 16, 0)
        fl.setSpacing(18)
        for hint in [f"{len(self._selected_text.split())} words", "↑↓  Select", "Tab  Complete", "Enter  Run", "Esc  Close"]:
            lbl = QLabel(hint)
            lbl.setObjectName("FooterHint")
            fl.addWidget(lbl)
        fl.addStretch()
        root.addWidget(self._footer)

        self._update_height()

    # ------------------------------------------------------------------
    # animation opacity + slide
    # ------------------------------------------------------------------

    def _get_opacity(self):
        return self._opacity

    def _set_opacity(self, value):
        self._opacity = value
        self.update()

    animatedOpacity = pyqtProperty(float, _get_opacity, _set_opacity)

    def showEvent(self, event):
        super().showEvent(event)
        self._input.setFocus()
        self.activateWindow()

        # slide-down start position
        self._start_y = self._pos_y - 12
        self.move(self._pos_x, self._start_y)

        # fade-in
        self._fade = QPropertyAnimation(self, b"animatedOpacity")
        self._fade.setDuration(140)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.start()

        # slide-down
        self._slide = QPropertyAnimation(self, b"pos")
        self._slide.setDuration(160)
        self._slide.setStartValue(QPoint(self._pos_x, self._start_y))
        self._slide.setEndValue(QPoint(self._pos_x, self._pos_y))
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._opacity)

        path = QPainterPath()
        path.addRoundedRect(1, 1, self.width() - 2, self.height() - 2, 13, 13)
        painter.fillPath(path, QColor(ThemeManager.BG))
        painter.setPen(QColor(ThemeManager.BORDER))
        painter.drawPath(path)

    # ------------------------------------------------------------------
    # theme
    # ------------------------------------------------------------------

    def _apply_theme(self):
        t = ThemeManager

        self._selection.setStyleSheet(f"""
            background: {t.FOOTER_BG}; color: {t.SUBTEXT}; padding: 0 16px;
            border-top-left-radius: 13px; border-top-right-radius: 13px;
            border-bottom: 1px solid {t.BORDER}; font-size: 14px;
        """)
        summary = " ".join(self._selected_text[:512].split())
        self._selection.setText(self._selection.fontMetrics().elidedText(
            summary, Qt.TextElideMode.ElideRight, self.width() - 38))
        self._input.setStyleSheet(f"""
            QLineEdit {{
                background: transparent; border: none;
                color: {t.TEXT}; font-size: 16px;
                padding: 14px 8px 14px 16px;
                selection-background-color: {t.ACCENT};
            }}
            QLineEdit::placeholder {{ color: {t.PLACEHOLDER}; }}
        """)

        icon_color = t.TEXT if t.mode == "dark" else t.SUBTEXT
        icon_hover  = "#ffffff" if t.mode == "dark" else t.TEXT
        self._settings_btn.setStyleSheet(f"""
            QPushButton {{ background: transparent; border: none; color: {icon_color}; font-size: 13px; font-weight: 600; }}
            QPushButton:hover, QPushButton:focus {{ color: {icon_hover}; background: {t.ITEM_SEL}; border-radius: 7px; }}
        """)
        self._preferences_btn.setText("⚙")
        self._preferences_btn.setStyleSheet(f"""
            QPushButton {{ background: transparent; border: none; color: {icon_color}; font-size: 16px; }}
            QPushButton:hover, QPushButton:focus {{ color: {icon_hover}; background: {t.ITEM_SEL}; border-radius: 7px; }}
        """)

        self._divider.setStyleSheet(f"background: {t.DIVIDER};")

        self._command_list.setStyleSheet(f"""
            QListWidget {{
                background: transparent; border: none;
                outline: none; padding: 6px;
                color: {t.SUBTEXT}; font-size: 14px;
            }}
            QLabel#command {{ font-size: 14px; font-weight: 600; color: {t.TEXT}; background: transparent; }}
            QLabel#description {{ font-size: 14px; color: {t.SUBTEXT}; background: transparent; }}
            QListWidget::item {{
                padding: 9px 10px; border-radius: 7px; color: {t.SUBTEXT};
            }}
            QListWidget::item:hover {{ background: {t.ITEM_HOVER}; }}
            QListWidget::item:selected,
            QListWidget::item:selected:active,
            QListWidget::item:selected:!active {{
                background: {t.ITEM_SEL}; color: {t.TEXT};
            }}
        """)
        palette = self._command_list.palette()
        palette.setColor(QPalette.ColorGroup.Active,   QPalette.ColorRole.Highlight,       QColor(t.ITEM_SEL))
        palette.setColor(QPalette.ColorGroup.Inactive, QPalette.ColorRole.Highlight,       QColor(t.ITEM_SEL))
        palette.setColor(QPalette.ColorGroup.Active,   QPalette.ColorRole.HighlightedText, QColor(t.TEXT))
        palette.setColor(QPalette.ColorGroup.Inactive, QPalette.ColorRole.HighlightedText, QColor(t.TEXT))
        self._command_list.setPalette(palette)

        self._footer.setStyleSheet(f"""
            QWidget#Footer {{
                background: {t.FOOTER_BG};
                border-top: 1px solid {t.DIVIDER};
                border-bottom-left-radius: 13px;
                border-bottom-right-radius: 13px;
            }}
            QLabel#FooterHint {{ color: {t.HINT}; font-size: 12px; padding: 7px 0; }}
        """)

        if hasattr(self, "_delegate"):
            self._delegate._accent = QColor(t.ACCENT)
        self.update()

    # ------------------------------------------------------------------
    # commands
    # ------------------------------------------------------------------

    def refresh_commands(self):
        custom = preferences.parse_commands(preferences.load()["commands"])
        self._commands = VISIBLE_COMMANDS + list(custom.items())
        self._filter_commands(self._input.text().strip())

    def _populate_commands(self, commands):
        self._command_list.clear()
        for cmd, desc in commands:
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 40))
            item.setToolTip(cmd)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{cmd} {desc}")
            item.setData(Qt.ItemDataRole.UserRole, cmd)
            self._command_list.addItem(item)
            row = QWidget()
            row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout = QHBoxLayout(row)
            layout.setContentsMargins(14, 0, 12, 0)
            command = QLabel(cmd, objectName="command")
            command.setFixedWidth(155)
            command.setToolTip(cmd)
            command.setText(command.fontMetrics().elidedText(cmd, Qt.TextElideMode.ElideRight, 145))
            layout.addWidget(command)
            description = QLabel(objectName="description")
            description.setTextFormat(Qt.TextFormat.PlainText)
            description.setText(description.fontMetrics().elidedText(
                desc, Qt.TextElideMode.ElideRight, self.width() - 245))
            layout.addWidget(description, 1)
            self._command_list.setItemWidget(item, row)

    def _filter_commands(self, prefix: str):
        filtered = [(c, d) for c, d in self._commands if prefix and c.startswith(prefix.lower())]
        self._populate_commands(filtered)
        visible = bool(filtered)
        self._command_list.setVisible(visible)
        if visible:
            self._command_list.setCurrentRow(0)
        self._update_height()

    def _update_height(self):
        base = 40 + 52 + 30  # input row + footer
        if not self._command_list.isHidden():
            rows = min(self._command_list.count(), 8)
            # sizeHintForRow gives exact row height from Qt, no guessing
            row_h = self._command_list.sizeHintForRow(0) if self._command_list.count() > 0 else 38
            base += rows * row_h + 14  # 14px = 7px top + 7px bottom list padding
        self.setFixedHeight(base)

    # ------------------------------------------------------------------
    # events
    # ------------------------------------------------------------------

    def _on_text_changed(self, text: str):
        if text.startswith("/"):
            self._filter_commands(text.strip())
        else:
            self._command_list.hide()
            self._update_height()

    def _on_command_clicked(self, item: QListWidgetItem):
        self._submit(item.data(Qt.ItemDataRole.UserRole))

    def eventFilter(self, obj, event):
        if obj is self._input and isinstance(event, QKeyEvent) and event.type() == QKeyEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Escape:
                self._close_animated()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                text = self._input.text().strip()
                if text:
                    if not self._command_list.isHidden():
                        item = self._command_list.currentItem()
                        if item:
                            text = item.data(Qt.ItemDataRole.UserRole)
                    self._submit(text)
                return True
            if not self._command_list.isHidden():
                if key == Qt.Key.Key_Down:
                    self._command_list.setCurrentRow(min(self._command_list.currentRow() + 1, self._command_list.count() - 1))
                    return True
                if key == Qt.Key.Key_Up:
                    self._command_list.setCurrentRow(max(self._command_list.currentRow() - 1, 0))
                    return True
                if key == Qt.Key.Key_Tab:
                    item = self._command_list.currentItem()
                    if item and self._input.text() != item.data(Qt.ItemDataRole.UserRole):
                        self._input.setText(item.data(Qt.ItemDataRole.UserRole))
                        return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._close_animated()
            return
        super().keyPressEvent(event)

    def _submit(self, prompt: str):
        if not self._input.isEnabled():
            return
        self._input.setEnabled(False)
        self._command_list.setEnabled(False)
        self._animate_out(lambda: (
            self.submitted.emit(self._selected_text, prompt),
            QTimer.singleShot(300, self.close)
        ))

    def _close_animated(self):
        self._animate_out(self.close)

    def _animate_out(self, callback):
        """Fade out + slide up, then call callback."""
        self._fade_out = QPropertyAnimation(self, b"animatedOpacity")
        self._fade_out.setDuration(120)
        self._fade_out.setStartValue(self._opacity)
        self._fade_out.setEndValue(0.0)
        self._fade_out.setEasingCurve(QEasingCurve.Type.InCubic)

        self._slide_out = QPropertyAnimation(self, b"pos")
        self._slide_out.setDuration(130)
        self._slide_out.setStartValue(self.pos())
        self._slide_out.setEndValue(QPoint(self.x(), self.y() - 10))
        self._slide_out.setEasingCurve(QEasingCurve.Type.InCubic)

        self._fade_out.finished.connect(callback)
        self._slide_out.start()
        self._fade_out.start()

    def _center_top(self):
        target = QGuiApplication.screenAt(QCursor.pos()) or self.screen()
        self.setScreen(target)
        screen = target.availableGeometry()
        self.setFixedWidth(min(600, screen.width()))
        self._pos_x = screen.center().x() - self.width() // 2
        self._pos_y = screen.top() + min(int(screen.height() * 0.22), max(0, screen.height() - 470))
        self.move(self._pos_x, self._pos_y)

    def closeEvent(self, event):
        if hasattr(self, "_fade_out"):
            self._fade_out.stop()
        try:
            ThemeManager.changed.disconnect(self._apply_theme)
        except Exception:
            pass
        super().closeEvent(event)
