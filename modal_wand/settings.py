"""Shared settings for all Krita windows. Only OK writes preferences."""
import json

from krita import Krita
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QFormLayout, QGroupBox, QLabel, QSpinBox, QVBoxLayout)

DEFAULTS = dict(range=30, sharpness=50, remember=True, source="all", scope="global",
                mode="replace", range_speed=50, sharp_speed=15, fine=10, preview=360)
LIMITS = dict(range=(0, 255), sharpness=(0, 100), range_speed=(1, 200),
              sharp_speed=(1, 100), fine=(1, 100), preview=(180, 800))
CHOICES = {
    "source": {"all": "All visible layers", "active": "Active layer"},
    "scope": {"global": "Global", "contiguous": "Contiguous"},
    "mode": {"replace": "Replace", "add": "Add", "subtract": "Subtract"},
}


def load():
    options = DEFAULTS.copy()
    try:
        app = Krita.instance()
        raw = app.readSetting("modal_wand", "options", "")
        if not raw:
            # Preserve the last confirmed value from the Ten Scripts version.
            saved = {"sharpness": int(app.readSetting("modal_wand", "sharpness", "50"))}
        else:
            saved = json.loads(raw)
    except (TypeError, ValueError):
        return options
    if isinstance(saved, dict):
        for key, default in DEFAULTS.items():
            value = saved.get(key)
            if type(value) is not type(default):
                continue
            if key in LIMITS:
                lo, hi = LIMITS[key]
                value = max(lo, min(hi, value))
            if key not in CHOICES or value in CHOICES[key]:
                options[key] = value
    return options


def save(options):
    Krita.instance().writeSetting("modal_wand", "options", json.dumps(options))


class SettingsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Fuzzy Wand Settings")
        self.setMinimumWidth(410)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.fields = {}
        for title, rows in (
            ("Selection defaults", [
                ("range", "Fuzziness"), ("sharpness", "Sharpness"),
                ("remember", "Remember sharpness after confirming"),
                ("source", "Sample from"), ("scope", "Scope"), ("mode", "Mode")]),
            ("Mouse and pen", [("range_speed", "Fuzziness per 100 px"),
                               ("sharp_speed", "Sharpness per 100 px"),
                               ("fine", "Shift speed")]),
            ("Previews", [("preview", "Maximum height")]),
        ):
            group = QGroupBox(title)
            form = QFormLayout(group)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            form.setVerticalSpacing(8)
            for key, label in rows:
                if key == "remember":
                    field = QCheckBox(label)
                    form.addRow(field)
                else:
                    if key in CHOICES:
                        field = QComboBox()
                        for value, text in CHOICES[key].items():
                            field.addItem(text, value)
                    else:
                        field = QSpinBox()
                        field.setRange(*LIMITS[key])
                        field.setSuffix({"fine": "%", "preview": " px"}.get(key, ""))
                    caption = QLabel(label)
                    caption.setMinimumWidth(self.fontMetrics().horizontalAdvance("Sharpness per 100 px") + 8)
                    caption.setBuddy(field)
                    form.addRow(caption, field)
                self.fields[key] = field
            layout.addWidget(group)
        layout.addWidget(QLabel("Set a shortcut in Configure Krita → Keyboard Shortcuts."))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel |
                                   QDialogButtonBox.RestoreDefaults)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(lambda: self.populate(DEFAULTS))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.populate(load())

    def populate(self, options):
        for key, field in self.fields.items():
            if key in CHOICES:
                field.setCurrentIndex(field.findData(options[key]))
            elif key == "remember":
                field.setChecked(options[key])
            else:
                field.setValue(options[key])

    def accept(self):
        values = {}
        for key, field in self.fields.items():
            if key in CHOICES:
                values[key] = field.currentData()
            elif key == "remember":
                values[key] = field.isChecked()
            else:
                values[key] = field.value()
        save(values)
        super().accept()
