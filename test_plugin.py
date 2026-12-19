"""Run with desktop Python and PyQt5. Krita's document and menu APIs are simulated."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt5.QtCore import QObject, Qt, QEvent, QPointF
from PyQt5.QtGui import QIcon, QMouseEvent, QKeyEvent
from PyQt5.QtWidgets import QApplication, QWidget, QAction, QMainWindow, QDialogButtonBox

app = QApplication([])
app.setStyle("Fusion")
from PyQt5.QtGui import QFontDatabase, QFont
if "WINDIR" in os.environ:
    for face in ("segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"]) / "Fonts" / face))
    app.setFont(QFont("Segoe UI", 9))


class KisOpenGLCanvas2(QWidget):
    pass


class Selection:
    def select(self, *args):
        pass

    def setPixelData(self, data, *args):
        self.data = bytes(data)


class Document:
    saved = None

    def width(self):
        return 513

    def height(self):
        return 513

    def colorDepth(self):
        return "U8"

    def colorModel(self):
        return "RGBA"

    def activeNode(self):
        return self

    def pixelData(self, *args):
        return b"".join(bytes([min(255, int(((x-160)**2+(y-220)**2)**.5)), 0, 0, 255])
                        for y in range(513) for x in range(513))

    def selection(self):
        return None

    def setSelection(self, value):
        self.saved = value.data

    def waitForDone(self):
        pass

    def refreshProjection(self):
        pass


def shot(widget, name):
    app.processEvents()
    if "--screenshots" in sys.argv:
        Path("docs").mkdir(exist_ok=True)
        assert widget.grab().save("docs/" + name + ".png")


def fail(text, *args):
    raise RuntimeError(text)


main = QMainWindow()
main.setCentralWidget(QWidget())
canvas = KisOpenGLCanvas2(main.centralWidget())
canvas.resize(1066, 865)
main.resize(1066, 865)
main.show()
doc = Document()
view = SimpleNamespace(document=lambda: doc, canvas=lambda: SimpleNamespace(mirror=lambda: False),
                       showFloatingMessage=fail)
actions, extensions, prefs = {}, [], {}
window = SimpleNamespace(activeView=lambda: view, qwindow=lambda: main,
                         createAction=lambda key, text, menu: actions.setdefault(key, QAction(text, main)))
api = QObject()
api.addExtension = extensions.append
api.icon = lambda key: QIcon()
api.activeWindow = lambda: window
api.action = lambda key: None
api.readSetting = lambda group, key, default: prefs.get((group, key), default)
api.writeSetting = lambda group, key, value: prefs.update({(group, key): value})
sys.modules["krita"] = SimpleNamespace(Krita=SimpleNamespace(instance=lambda: api),
                                      Extension=QObject, Selection=Selection)
from modal_wand import engine, settings, masks

assert len(extensions) == 1
extensions[0].createActions(window)
assert set(actions) == {"modal_wand_start", "modal_wand_settings"}
assert actions["modal_wand_start"].text() == "Fuzzy Wand"
assert actions["modal_wand_settings"].text() == "Fuzzy Wand Settings…"
dialog = settings.SettingsDialog(main)
assert dialog.windowTitle() == "Fuzzy Wand Settings"
dialog.show()
shot(dialog, "settings")
dialog.fields["range"].setValue(80)
dialog.fields["sharpness"].setValue(72)
dialog.fields["fine"].setValue(20)
dialog.fields["remember"].setChecked(False)
dialog.accept()
again = settings.SettingsDialog(main)
assert again.fields["range"].value() == 80
again.findChild(QDialogButtonBox).button(QDialogButtonBox.RestoreDefaults).click()
assert again.fields["range"].value() == 30
again.reject()
assert settings.load()["range"] == 80

for backend in (masks.np, None):
    masks.np = backend
    assert masks.contiguous(bytes([0, 100, 5, 3, 15, 4]), 3, 0) == bytes([0, 100, 15, 3, 15, 15])
    assert masks.build(b"\0", b"\xff", "subtract", 30, 50) == b"\0"
    assert masks.build(b"\xff", b"\x80", "add", 30, 50) == b"\x80"
    actions["modal_wand_start"].trigger()
    arm = engine.ARMED["controller"]
    assert arm.ctx["widget"] is canvas
    if arm.cursor.shape() == Qt.BitmapCursor:
        assert (arm.cursor.hotSpot().x(), arm.cursor.hotSpot().y()) == (8, 23)
        assert (arm.cursor.pixmap().width(), arm.cursor.pixmap().height()) == (33, 31)
    else:
        assert arm.cursor.shape() == Qt.CrossCursor
    arm._close()
    engine._begin_modal(arm.ctx, 190, 200)
    wand = engine.STATE["controller"]
    assert (wand.range_value, wand.sharpness) == (80, 72)
    assert wand.ctx["options"]["fine"] == 20
    shot(wand.panel, "preview")
    assert not wand.preview_label.pixmap().isNull()
    assert not wand.crop_label.pixmap().isNull()
    engine._clamp_cursor = lambda widget: None
    for x in (100, 200):
        app.sendEvent(canvas, QMouseEvent(QEvent.MouseMove, QPointF(x, 50), QPointF(x, 50),
                                         Qt.NoButton, Qt.NoButton, Qt.ShiftModifier))
    assert wand.range_value == 90
    wand.sharpness = 20
    app.sendEvent(canvas, QKeyEvent(QEvent.KeyPress, Qt.Key_S, Qt.NoModifier))
    wand.finish(True)
    assert doc.saved == bytes(513*513)
    assert settings.load()["sharpness"] == 72
    app.processEvents()
print("Passed: actions, settings, reset/cancel, previews, fine movement, empty and pending masks")
