"""Keyboard, appearance and reusable editing instructions."""

import string

import win32gui
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)

from ghostwrite.core import preferences
from ghostwrite.ui.theme import ThemeManager


class PreferencesDialog(QDialog):
    def __init__(self, listener):
        super().__init__()
        self.listener = listener
        self.setWindowTitle("GhostWrite preferences")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(460)
        data = preferences.load()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(15)
        layout.addWidget(QLabel("Preferences", objectName="title"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Global shortcut"))
        row.addStretch()
        row.addWidget(QLabel("Ctrl  +  Alt  +"))
        self.key = QComboBox()
        self.key.addItems(list(string.ascii_uppercase))
        self.key.setCurrentText(data["key"])
        self.key.setAccessibleName("Shortcut letter")
        row.addWidget(self.key)
        layout.addLayout(row)
        self.light = QCheckBox("Use light theme")
        self.light.setChecked(data["light"])
        self.stats = QCheckBox("Show first response and total time after each rewrite")
        self.stats.setChecked(data["stats"])
        layout.addWidget(self.light)
        layout.addWidget(self.stats)
        layout.addSpacing(4)
        layout.addWidget(QLabel("Custom commands", objectName="section"))
        layout.addWidget(QLabel("Add one command per line. Saved locally as plain text."))
        self.commands = QPlainTextEdit(data["commands"])
        self.commands.setTabChangesFocus(True)
        self.commands.setAccessibleName("Custom commands")
        self.commands.setPlaceholderText("/brief = Summarize in ten words or fewer.")
        layout.addWidget(self.commands)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        save = QPushButton("Save changes", objectName="save")
        save.setDefault(True)
        save.clicked.connect(self.save)
        row.addWidget(save)
        layout.addLayout(row)
        t = ThemeManager
        self.setStyleSheet(f"""
            QDialog, QWidget {{ background: {t.BG}; color: {t.TEXT}; font-size: 14px; }}
            #title {{ font-size: 25px; font-weight: 600; }}
            #section {{ font-weight: 600; }}
            QPlainTextEdit, QComboBox, QPushButton {{
                background: {t.PREV_BOX_BG}; border: 1px solid {t.BORDER};
                padding: 8px; border-radius: 10px;
            }}
            QComboBox {{ border-radius: 6px; }}
            QPushButton#save {{ background: {t.ACCENT}; color: white; font-weight: 600; }}
            QPushButton:hover {{ border-color: {t.ACCENT}; }}
            QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 4px;
                                    border: 1px solid {t.HINT}; }}
            QCheckBox::indicator:checked {{ background: {t.ACCENT}; border: 2px solid {t.TEXT}; }}
            QWidget:focus {{ border: 1px solid {t.HINT}; }}
        """)

    def save(self):
        data = dict(key=self.key.currentText(), stats=self.stats.isChecked(),
                    light=self.light.isChecked(), commands=self.commands.toPlainText())
        try:
            preferences.parse_commands(data["commands"])
            self.listener.configure(data["key"], lambda: preferences.save(data))
        except ValueError as exc:
            self.error.setText(str(exc))
        except win32gui.error:
            self.error.setText("Shortcut unavailable. Choose another letter.")
        except OSError:
            self.error.setText("Could not save preferences. Check folder permissions.")
        else:
            ThemeManager.set_light(data["light"])
            self.accept()
            return
        self.error.show()
        self.adjustSize()
