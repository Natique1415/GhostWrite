"""One setup and model-selection surface shared by the tray and command palette."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout,
)

from ghostwrite.core import preferences, settings
from ghostwrite.models.model_registry import MODELS, get_model_path, is_downloaded
from ghostwrite.ui.theme import ThemeManager


class ModelSelectorWindow(QDialog):
    model_change_requested = pyqtSignal(str)
    cancel_requested = pyqtSignal()

    def __init__(self, parent=None, *, active=None, pending=None, selected=None):
        super().__init__(parent)
        self.setWindowTitle("GhostWrite")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedWidth(474)
        self._active = active
        self._pending = pending
        self._current_tier = selected or pending or active or settings.get("model_tier")
        self._busy = False
        self._finished = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(QLabel("GHOSTWRITE", objectName="brand"))
        top.addStretch()
        self._shortcut = QLabel(objectName="shortcut")
        top.addWidget(self._shortcut)
        self.refresh_shortcut()
        root.addLayout(top)
        self._title = QLabel("Choose a model" if active else "Set up offline writing", objectName="title")
        root.addWidget(self._title)
        note = ("Your current model stays available. Restart GhostWrite to apply a change."
                if active else "Choose a Qwen2.5 model. GhostWrite downloads it from Hugging Face once. Your writing stays on this computer.")
        self._note = QLabel(note)
        self._note.setWordWrap(True)
        root.addWidget(self._note)
        root.addSpacing(4)
        self._group = QButtonGroup(self)
        self._choices = {}
        for tier in MODELS:
            button = QPushButton()
            button.setObjectName("model")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, value=tier: self._select(value))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(button)
            self._choices[tier] = button
            root.addWidget(button)
        self._status = QLabel()
        self._status.setWordWrap(True)
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(self._status)
        self._progress = QProgressBar()
        self._progress.setFixedHeight(6)
        self._progress.setTextVisible(False)
        self._progress.hide()
        root.addWidget(self._progress)
        actions = QHBoxLayout()
        self._secondary = QPushButton("Close")
        self._secondary.setAutoDefault(False)
        self._secondary.clicked.connect(self._secondary_clicked)
        self._action = QPushButton(objectName="primary")
        self._action.setDefault(True)
        self._action.clicked.connect(self._submit)
        actions.addWidget(self._secondary)
        actions.addStretch()
        actions.addWidget(self._action)
        root.addLayout(actions)
        self._style()
        ThemeManager.changed.connect(self._style)
        self._select(self._current_tier)

    def refresh_shortcut(self):
        self._shortcut.setText("Ctrl + Alt + " + preferences.load()["key"])

    def _style(self):
        t = ThemeManager
        muted = "#b5b6c0" if t.mode == "dark" else "#505361"
        self.setStyleSheet(f"""
            QDialog {{ background: {t.BG}; }}
            QLabel {{ font: 13px 'Segoe UI'; color: {muted}; }}
            #brand {{ font-size: 11px; font-weight: 700; letter-spacing: 2px; color: {t.TEXT}; }}
            #shortcut {{ padding: 4px 9px; background: {t.ITEM_SEL}; border-radius: 5px; }}
            #title {{ font-size: 23px; font-weight: 600; color: {t.TEXT}; }}
            QPushButton {{ font: 13px 'Segoe UI'; background: {t.ITEM_SEL}; color: {t.TEXT};
                           border: 1px solid {t.BORDER}; border-radius: 8px; padding: 9px 15px; }}
            QPushButton#model {{ text-align: left; padding: 12px 15px; background: {t.PREV_BOX_BG}; }}
            QPushButton#model:checked {{ background: {t.ITEM_SEL}; border: 2px solid {t.ACCENT}; padding: 11px 14px; }}
            QPushButton:hover, QPushButton:focus {{ border-color: {t.ACCENT}; }}
            QPushButton#primary {{ background: #505ce0; color: white; font-weight: 600; }}
            QPushButton#primary:disabled {{ background: {t.ITEM_SEL}; color: {muted}; }}
            QProgressBar {{ background: {t.ITEM_SEL}; border: none; border-radius: 3px; }}
            QProgressBar::chunk {{ background: {t.ACCENT}; border-radius: 3px; }}
        """)

    def _refresh_choices(self):
        for tier, button in self._choices.items():
            info = MODELS[tier]
            state = info.size_label
            if tier == self._active:
                state = "Active"
            elif tier == self._pending:
                state = "Next launch"
            elif is_downloaded(tier):
                state = "On disk"
            elif get_model_path(tier).with_suffix(".part").is_file():
                state += " · Partial"
            button.setText(f"{info.label}   ·   {info.parameters}   ·   {state}\n{info.description}")
            button.setEnabled(not self._busy)
        self._choices[self._current_tier].setChecked(True)

    def _select(self, tier):
        self._current_tier = tier
        self._refresh_choices()
        self._finished = tier == (self._pending or self._active)
        self._status.setText("Select text, use the shortcut above, then type /fix or your own instruction.")
        if self._finished:
            label = "Done"
        elif tier == self._active:
            label = "Keep current model"
        elif is_downloaded(tier):
            label = "Verify and switch" if self._active else "Verify and start"
        else:
            label = "Resume download" if get_model_path(tier).with_suffix(".part").is_file() else "Download"
            label += f"  ·  {MODELS[tier].size_label}"
        self._action.setText(label)

    def _submit(self):
        if self._finished:
            self.accept()
        elif not self._busy:
            self.model_change_requested.emit(self._current_tier)

    def _secondary_clicked(self):
        if self._busy:
            self._secondary.setEnabled(False)
            self._secondary.setText("Cancelling…")
            self.cancel_requested.emit()
        else:
            self.reject()

    def progress(self, status, percent=None):
        self._busy = True
        self._status.setText(status)
        self._progress.setRange(0, 100 if percent is not None else 0)
        if percent is not None:
            self._progress.setValue(percent)
        self._progress.show()
        self._secondary.setText("Cancel")
        self._action.setEnabled(False)
        self._action.setText("Working…")
        for button in self._choices.values():
            button.setEnabled(False)

    def complete(self, active, pending, message, *, error=False):
        self._active, self._pending = active, pending
        self._busy = False
        self._progress.hide()
        self._secondary.setEnabled(True)
        self._secondary.setText("Close")
        self._action.setEnabled(True)
        self._select(self._current_tier if error else pending or active)
        if error:
            self._finished = False
            self._action.setText("Retry")
        self._status.setText(message)
        if active and not error:
            self._title.setText("Ready to write" if not pending else "Model verified")
            self._note.setText("Select a sentence, press the shortcut above and try /fix. Review the changes, then copy the result. Find preferences in the tray.")
        self.adjustSize()
