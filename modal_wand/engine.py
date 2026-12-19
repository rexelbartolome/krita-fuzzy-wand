"""Canvas picking, preview and confirmation for Fuzzy Wand."""
import logging
import math
import time
import traceback

from krita import Krita, Selection
from PyQt5.QtCore import Qt, QPointF, QPoint, QEvent, QObject, QByteArray, QTimer, QRect
from PyQt5.QtGui import QImage, QIcon, QCursor, QPainter, QColor, QFont, QPen, QPixmap
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QMdiArea

from . import masks, settings

log = logging.getLogger(__name__).debug
STATE = {"controller": None}


class WandPanel(QWidget):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFont(QApplication.font())
        self.line = self.fontMetrics().height()
        self.top = self.line + 36
        self.bottom = 2 * self.line + 24
        self.title = self.line + 10

    def paintEvent(self, event):
        c = self.parentWidget().controller
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#25272b"))
        p.setPen(QColor("#53565c"))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 7, 7)
        normal = self.font()
        bold = QFont(normal)
        bold.setBold(True)
        number = QFont(bold)
        number.setPixelSize(self.line + 2)
        muted = QColor("#bdc3cc")
        bright = QColor("#f5f6f8")
        accent = QColor("#80bcff")
        half = self.width() // 2
        for i, (label, hint, value, maximum) in enumerate((
                ("Fuzziness", "Move horizontally", c.range_value, 255),
                ("Sharpness", "Ctrl + move", c.sharpness, 100))):
            x = i * half + 16
            row = QRect(x, 8, half - 32, self.line + 10)
            p.setPen(bright)
            p.setFont(number)
            p.drawText(row, Qt.AlignRight | Qt.AlignVCenter, str(value))
            reserve = p.fontMetrics().horizontalAdvance("888") + 5
            p.setFont(bold)
            left = row.adjusted(0, 0, -reserve, 0)
            p.drawText(left, Qt.AlignLeft | Qt.AlignVCenter, label)
            left.adjust(p.fontMetrics().horizontalAdvance(label) + 8, 0, 0, 0)
            p.setFont(normal)
            p.setPen(muted)
            if left.width() < p.fontMetrics().horizontalAdvance(hint):
                hint = "Ctrl" if i else "Move"
            if left.width() >= p.fontMetrics().horizontalAdvance(hint):
                p.drawText(left, Qt.AlignLeft | Qt.AlignVCenter, hint)
            p.fillRect(x, self.top - 12, row.width(), 3, QColor("#50545b"))
            p.fillRect(x, self.top - 12, round(row.width()*value/maximum), 3, accent)

        y = self.height() - self.bottom + 7
        items = (("C", c.scope.capitalize()), ("L", "All layers" if c.source == "all" else "Active layer"),
                 ("M", c.mode.capitalize()))
        for i, (key, text) in enumerate(items):
            cell = QRect(8 + i * (self.width()-16)//3, y, (self.width()-16)//3, self.line+4)
            p.setFont(normal)
            metrics = p.fontMetrics()
            text = metrics.elidedText(text, Qt.ElideRight, max(0, cell.width()-32))
            x = cell.center().x() - (metrics.horizontalAdvance(text)+24)//2
            key_rect = QRect(x, y, 19, self.line+4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#41454c"))
            p.drawRoundedRect(key_rect, 3, 3)
            p.setPen(bright)
            p.drawText(key_rect, Qt.AlignCenter, key)
            p.drawText(QRect(x+24, y, cell.width()-24, self.line+4),
                       Qt.AlignLeft | Qt.AlignVCenter, text)
        p.setPen(muted)
        hints = ("Shift  Fine control      •      Click or Enter  Confirm      •      Right-click or Esc  Cancel",
                 "Shift  Fine     •     Enter  Confirm     •     Esc  Cancel", "Enter  Confirm    Esc  Cancel")
        for hint in hints:
            if metrics.horizontalAdvance(hint) <= self.width()-16:
                p.drawText(QRect(0, y+self.line+9, self.width(), self.line), Qt.AlignCenter, hint)
                break
        p.end()


def _canvas_position(widget, event):
    if event.type() in (QEvent.TabletPress, QEvent.TabletMove):
        screen = event.globalPosF()
    else:
        screen = event.screenPos()
    return screen - QPointF(widget.mapToGlobal(QPoint(0, 0)))


def _clamp_cursor(widget):
    """Keep the real cursor inside the canvas widget during a modal."""
    try:
        local = widget.mapFromGlobal(QCursor.pos())
        rect = widget.rect()
        clamped = QPoint(max(rect.left(), min(rect.right() - 1, local.x())),
                         max(rect.top(), min(rect.bottom() - 1, local.y())))
        if clamped != local:
            QCursor.setPos(widget.mapToGlobal(clamped))
    except Exception:
        pass


def _eyedropper_cursor():
    # Krita's brush sampler uses the crosshair below the pipette as its hotspot.
    for suffix in ("xpm", "svg"):
        pixmap = QPixmap(":/color-sampler_image_foreground." + suffix)
        if not pixmap.isNull():
            return QCursor(pixmap, 8, 23)
    return QCursor(Qt.CrossCursor)


class HudOverlay(QWidget):
    """Input-catching child widget that draws only the modal HUD."""
    def __init__(self, parent):
        super().__init__(parent)
        self.controller = None

    def paintEvent(self, event):
        if self.controller is not None:
            self.controller._paint_hud(self)


class ArmController(QObject):
    """First phase: eyedropper cursor, waiting for a click to pick a pixel."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.active = True
        self.pending = None
        parent = ctx["widget"]
        self.overlay = HudOverlay(parent)
        self.overlay.controller = self
        self.overlay.setGeometry(parent.rect())
        self.overlay.setAutoFillBackground(False)
        self.overlay.setFocusPolicy(Qt.StrongFocus)
        self.overlay.setMouseTracking(True)
        self.overlay.installEventFilter(self)
        self.app = QApplication.instance()
        self.app.installEventFilter(self)
        self.cursor = _eyedropper_cursor()
        self.app.setOverrideCursor(self.cursor)
        self.overlay.show()
        self.overlay.raise_()
        self.overlay.setFocus(Qt.OtherFocusReason)
        self.overlay.update()

    def _paint_hud(self, widget):
        p = QPainter(widget)
        metrics = p.fontMetrics()
        text = "Click to sample a color      •      Esc to cancel"
        if metrics.horizontalAdvance(text) > widget.width()-40:
            text = "Click to sample    •    Esc to cancel"
        width = min(widget.width()-12, metrics.horizontalAdvance(text)+28)
        rect = QRect((widget.width()-width)//2, 16, width, metrics.height()+16)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#53565c"))
        p.setBrush(QColor("#25272b"))
        p.drawRoundedRect(rect, 6, 6)
        p.setPen(QColor("#f5f6f8"))
        p.drawText(rect, Qt.AlignCenter, text)
        p.end()

    def eventFilter(self, obj, event):
        if not self.active:
            return False
        etype = event.type()
        if etype == QEvent.ApplicationDeactivate or (etype == QEvent.Hide and obj is self.ctx["widget"]):
            self._cancel()
            return False
        if etype in (QEvent.MouseButtonPress, QEvent.TabletPress):
            event.accept()
            button = getattr(event, "button", lambda: Qt.LeftButton)()
            log("arm press button=%s" % button)
            if button == Qt.LeftButton:
                if self.pending is None:
                    self._pick(event)
            else:
                self._cancel()
            return True
        if etype in (QEvent.MouseButtonRelease, QEvent.TabletRelease):
            event.accept()
            if self.pending is not None:
                sx, sy = self.pending
                self.pending = None
                self._close()
                _begin_modal(self.ctx, sx, sy)
            return True
        if etype == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self._cancel()
            return True
        if etype in (QEvent.KeyRelease, QEvent.ShortcutOverride):
            if etype == QEvent.ShortcutOverride:
                event.accept()
            return True
        if etype in (QEvent.MouseMove, QEvent.TabletMove):
            _clamp_cursor(self.ctx["widget"])
            return True
        if etype in (QEvent.Enter, QEvent.Leave, QEvent.HoverMove):
            return True
        return False

    def _pick(self, event):
        ctx = self.ctx
        view = ctx["view"]
        local = _canvas_position(ctx["widget"], event)
        # Undo canvas pan/rotation/mirroring before converting Flake units to pixels.
        canvas_to_flake, valid = view.flakeToCanvasTransform().inverted()
        if not valid:
            log("pick skipped: canvas transform is singular")
            return
        p = view.flakeToImageTransform().map(canvas_to_flake.map(local))
        ix, iy = p.x(), p.y()
        w, h = ctx["w"], ctx["h"]
        sx = max(0, min(w - 1, math.floor(ix)))
        sy = max(0, min(h - 1, math.floor(iy)))
        log("pick: local=%s image=%s,%s clamped=%s,%s" %
            (local, ix, iy, sx, sy))
        # Wait for the matching release before opening the modal so the
        # entire press/release pair is consumed by the armed overlay.
        self.pending = (sx, sy)

    def _cancel(self):
        self._close()
        log("armed cancelled")

    def _close(self):
        if not self.active:
            return
        self.active = False
        try:
            self.app.removeEventFilter(self)
        except Exception:
            pass
        try:
            self.app.restoreOverrideCursor()
        except Exception:
            pass
        try:
            self.overlay.hide()
            self.overlay.setParent(None)
            self.overlay.deleteLater()
        except Exception:
            pass
        ARMED["controller"] = None


ARMED = {"controller": None}


class WandController(QObject):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.range_value = ctx["range"]
        self.range_f = float(self.range_value)
        self.sharpness = ctx["sharpness"]
        self.sharpness_f = float(self.sharpness)
        self.mode = ctx["mode"]
        self.scope = ctx["scope"]
        self.source = ctx["source"]
        self.active = True
        self.start_time = time.monotonic()
        self.pending_release = None
        self.finishing = False
        self.last_x = None
        self.mask_u8 = None
        self.push_pending = False
        self.dirty = True

        doc = ctx["doc"]
        w, h = ctx["w"], ctx["h"]

        parent = ctx["widget"]
        self.overlay = QWidget(parent)
        self.overlay.controller = self
        self.overlay.setGeometry(parent.rect())
        self.overlay.setAutoFillBackground(False)
        self.overlay.setFocusPolicy(Qt.StrongFocus)
        self.overlay.setMouseTracking(True)
        self.overlay.installEventFilter(self)
        self.app = QApplication.instance()
        self.app.installEventFilter(self)

        self.panel = panel = WandPanel(self.overlay)
        gap = 10
        chrome = panel.top + panel.title + panel.bottom
        max_width = parent.width() - 16
        scale = min(max(180, min(ctx["options"]["preview"], parent.height() * .42)) / h,
                    (parent.height()-16-chrome) / h, (max_width-24-gap) / (2*w))
        pw, H = max(1, round(scale*w)), max(1, round(scale*h))
        self.preview_w, self.preview_h = pw, H
        total = pw * 2 + gap
        panel.resize(min(max_width, max(540, total+24)), H+chrome)
        panel.move((parent.width()-panel.width())//2, (parent.height()-panel.height())//2)
        x0 = (panel.width()-total)//2
        title_h, y0 = panel.title, panel.top
        title_style = "background: #34373d; color: #e6e9ee; padding-left: 8px;"
        image_style = "background: black;"

        def make_title(text, x):
            lbl = QLabel(text, panel)
            lbl.setFixedSize(pw, title_h)
            lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            lbl.setStyleSheet(title_style)
            lbl.move(x, y0)
            lbl.show()
            lbl.raise_()
            return lbl

        self.mirrored = bool(ctx["view"].canvas().mirror())
        full_x = x0 + pw + gap if self.mirrored else x0
        crop_x = x0 if self.mirrored else x0 + pw + gap
        self.full_title = make_title("Entire Canvas", full_x)
        self.crop_title = make_title("Local Area", crop_x)
        self.preview_label = QLabel(panel)
        self.preview_label.setAccessibleName("Entire Canvas")
        self.preview_label.setFixedSize(pw, H)
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setStyleSheet(image_style)
        self.preview_label.move(full_x, y0 + title_h)
        self.preview_label.show()
        self.preview_label.raise_()

        self.crop_label = QLabel(panel)
        self.crop_label.setAccessibleName("Local Area")
        self.crop_label.setFixedSize(pw, H)
        self.crop_label.setAlignment(Qt.AlignCenter)
        self.crop_label.setStyleSheet(image_style)
        self.crop_label.move(crop_x, y0 + title_h)
        self.crop_label.show()
        self.crop_label.raise_()

        self.overlay.show()
        self.overlay.raise_()
        self.overlay.setFocus(Qt.OtherFocusReason)
        self._rebuild_mask()
        self.dirty = False
        self._push_layer()
    def _mark_dirty(self):
        self.dirty = True
        self._schedule_push()
        self.panel.update()

    def _rebuild_mask(self):
        ctx = self.ctx
        self.mask_u8 = masks.build(ctx["map"], ctx["existing"], self.mode,
                                   self.range_value, self.sharpness)

    def _schedule_push(self):
        if self.push_pending:
            return
        self.push_pending = True
        QTimer.singleShot(16, self._push_layer)

    def _push_layer(self):
        self.push_pending = False
        if not self.active or self.preview_label is None:
            return
        try:
            if self.dirty:
                self._rebuild_mask()
                self.dirty = False
            w, h = self.ctx["w"], self.ctx["h"]
            pw, ph = self.preview_w, self.preview_h
            qimg = QImage(self.mask_u8, w, h, w, QImage.Format_Grayscale8)
            small = qimg.scaled(pw, ph, Qt.IgnoreAspectRatio,
                                Qt.SmoothTransformation)
            # Zoomed crop around the clicked seed pixel.
            sx, sy = self.ctx["sx"], self.ctx["sy"]
            half_x = max(1, w // 8)   # crop is 1/4 of document width
            half_y = max(1, h // 8)   # and 1/4 of document height
            x0 = max(0, sx - half_x)
            y0 = max(0, sy - half_y)
            x1 = min(w, sx + half_x)
            y1 = min(h, sy + half_y)
            # Outline the actual (possibly clipped) crop on the display copy only.
            left = min(pw - 1, round(x0 * pw / w))
            top = min(ph - 1, round(y0 * ph / h))
            box_w = max(1, round(x1 * pw / w) - left)
            box_h = max(1, round(y1 * ph / h) - top)
            overview = QPixmap.fromImage(small)
            box = QRect(left, top, box_w - 1, box_h - 1)
            painter = QPainter(overview)
            painter.setPen(QPen(QColor(0, 0, 0, 180), 3))
            painter.drawRect(box)
            painter.setPen(QPen(QColor("#80bcff"), 1))
            painter.drawRect(box)
            painter.end()
            if self.mirrored:
                overview = QPixmap.fromImage(overview.toImage().mirrored(True, False))
            self.preview_label.setPixmap(overview)
            cq = qimg.copy(x0, y0, x1-x0, y1-y0)
            csmall = cq.scaled(pw, ph,
                               Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if self.mirrored:
                csmall = csmall.mirrored(True, False)
            self.crop_label.setPixmap(QPixmap.fromImage(csmall))
        except Exception as exc:
            log("preview push failed: %r\n%s" % (exc, traceback.format_exc()))

    # ---------- input ----------

    def eventFilter(self, obj, event):
        if not self.active:
            return False
        etype = event.type()
        if etype == QEvent.ApplicationDeactivate or (etype == QEvent.Hide and obj is self.ctx["widget"]):
            self.finish(False)
            return False

        if etype == QEvent.ShortcutOverride:
            event.accept()
            return True

        if etype in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick,
                     QEvent.TabletPress, QEvent.MouseButtonRelease, QEvent.TabletRelease):
            event.accept()
            if self.finishing:
                return True
            if self.pending_release is not None:
                if (etype, event.button()) == self.pending_release:
                    # Keep filtering queued mouse events synthesized from the pen tap.
                    self.finishing = True
                    apply = event.button() == Qt.LeftButton
                    delay = 60 if etype == QEvent.TabletRelease else 0
                    QTimer.singleShot(delay, lambda: self.finish(apply))
                return True
            if etype in (QEvent.MouseButtonRelease, QEvent.TabletRelease):
                return True
            if time.monotonic() - self.start_time < 0.30:
                return True
            if event.button() in (Qt.LeftButton, Qt.RightButton):
                release = QEvent.TabletRelease if etype == QEvent.TabletPress else QEvent.MouseButtonRelease
                self.pending_release = (release, event.button())
            return True

        if etype in (QEvent.MouseMove, QEvent.TabletMove):
            event.accept()
            if self.pending_release is not None:
                return True
            widget = self.ctx["widget"]
            # Measure both devices in canvas coordinates. A cursor warp back
            # from outside the canvas must not count as reverse movement.
            x = max(0.0, min(widget.rect().right() - 1, _canvas_position(widget, event).x()))
            previous = self.last_x
            self.last_x = x
            _clamp_cursor(widget)
            if previous is not None:
                dx = x - previous
                try:
                    mods = event.modifiers()
                except Exception:
                    mods = QApplication.keyboardModifiers()
                factor = self.ctx["options"]["fine"] / 100 if mods & Qt.ShiftModifier else 1.0
                ctrl = bool(mods & Qt.ControlModifier)
                if ctrl:
                    speed = self.ctx["options"]["sharp_speed"] / 100 * factor
                    self.sharpness_f = max(0.0, min(100.0,
                                                    self.sharpness_f + dx * speed))
                else:
                    speed = self.ctx["options"]["range_speed"] / 100 * factor
                    self.range_f = max(0.0, min(255.0, self.range_f + dx * speed))
                new_range = int(round(self.range_f))
                new_sharp = int(round(self.sharpness_f))
                if new_range != self.range_value or new_sharp != self.sharpness:
                    self.range_value = new_range
                    self.sharpness = new_sharp
                    self._mark_dirty()
            return True

        if etype in (QEvent.Enter, QEvent.Leave, QEvent.HoverMove):
            return True

        if etype == QEvent.KeyPress:
            key = event.key()
            if self.pending_release is not None and key != Qt.Key_Escape:
                return True
            if key == Qt.Key_C:
                self._recompute_map(self.source, "contiguous" if self.scope == "global" else "global")
                return True
            if key == Qt.Key_L:
                self._recompute_map("active" if self.source == "all" else "all", self.scope)
                return True
            if key == Qt.Key_M:
                order = ("replace", "add", "subtract")
                self.mode = order[(order.index(self.mode) + 1) % 3]
                self._mark_dirty()
                return True
            if key == Qt.Key_R:
                self.mode = "replace"
                self._mark_dirty()
                return True
            if key == Qt.Key_A:
                self.mode = "add"
                self._mark_dirty()
                return True
            if key == Qt.Key_S:
                self.mode = "subtract"
                self._mark_dirty()
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                self.finish(True)
                return True
            if key == Qt.Key_Escape:
                self.finish(False)
                return True
            return True

        if etype == QEvent.KeyRelease:
            return True

        return False

    def _recompute_map(self, source, scope):
        try:
            self.ctx["map"] = _mapping(self.ctx, source, scope)
        except Exception as exc:
            _message(self.ctx["view"], str(exc))
            return
        self.source, self.scope = source, scope
        self._mark_dirty()

    def finish(self, apply):
        if not self.active:
            return
        self.active = False
        self.app.removeEventFilter(self)
        self.overlay.hide()
        self.overlay.deleteLater()
        STATE["controller"] = None
        ctx = self.ctx
        if not apply or not _current(ctx):
            return
        try:
            if self.dirty:
                self._rebuild_mask()
            doc, w, h = ctx["doc"], ctx["w"], ctx["h"]
            selection = Selection()
            selection.select(0, 0, w, h, 0)
            selection.setPixelData(QByteArray(self.mask_u8), 0, 0, w, h)
            doc.setSelection(selection)
            doc.waitForDone()
            doc.refreshProjection()
            # Krita 5.3 can leave the selection decoration stale after setSelection.
            invert = Krita.instance().action("invert_selection")
            if invert and _current(ctx) and self.mask_u8.count(0) != len(self.mask_u8):
                invert.trigger()
                invert.trigger()
            if ctx["options"]["remember"]:
                settings.save(dict(ctx["options"], sharpness=self.sharpness))
        except Exception as exc:
            _message(ctx["view"], str(exc))


def _message(view, text):
    view.showFloatingMessage("Fuzzy Wand: " + text, QIcon(), 3500, 2)


def _current(ctx):
    window = Krita.instance().activeWindow()
    return window is not None and window.activeView() == ctx["view"]


def _mapping(ctx, source, scope):
    key = (source, scope)
    cache = ctx["cache"]
    if key not in cache:
        w, h = ctx["w"], ctx["h"]
        seed = ctx["sy"] * w + ctx["sx"]
        if scope == "global":
            target = ctx["doc"] if source == "all" else ctx["node"]
            cache[key] = masks.distances(target, w, h, seed)
        else:
            cache[key] = masks.contiguous(_mapping(ctx, source, "global"), w, seed)
    return cache[key]


def _begin_modal(ctx, sx, sy):
    if not _current(ctx):
        return
    try:
        doc, w, h = ctx["doc"], ctx["w"], ctx["h"]
        existing = doc.selection()
        raw = bytes(existing.pixelData(0, 0, w, h)) if existing else None
        if raw is not None and len(raw) != w*h:
            raise ValueError("Could not read the existing selection.")
        ctx.update(ctx["options"])
        ctx.update(node=doc.activeNode(), sx=sx, sy=sy, cache={}, existing=raw)
        ctx["map"] = _mapping(ctx, ctx["source"], ctx["scope"])
        STATE["controller"] = WandController(ctx)
    except Exception as exc:
        _message(ctx["view"], str(exc))


def start_modal():
    if STATE["controller"] or ARMED["controller"]:
        return
    window = Krita.instance().activeWindow()
    view = window.activeView() if window else None
    if not view or not view.document():
        return
    root = window.qwindow().centralWidget()
    mdi = root if isinstance(root, QMdiArea) else root.findChild(QMdiArea)
    if mdi and mdi.activeSubWindow():
        root = mdi.activeSubWindow()
    canvases = [w for w in root.findChildren(QWidget) if w.isVisible() and
                w.metaObject().className() in ("KisOpenGLCanvas2", "KisQPainterCanvas")]
    if len(canvases) != 1:
        _message(view, "Could not identify the active canvas.")
        return
    doc = view.document()
    ctx = dict(doc=doc, view=view, widget=canvases[0], w=doc.width(),
               h=doc.height(), options=settings.load())
    ARMED["controller"] = ArmController(ctx)
