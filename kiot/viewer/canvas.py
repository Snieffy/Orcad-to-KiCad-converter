# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/canvas.py -- The drawing area: zoom, pan, crosshair, snap and what is under the mouse

The view is painted once into an image. A drag paints everything it can bring into view once, when
the button goes down, and from then on only shifts that image. Zooming stretches the image at once;
the exact picture follows a moment later.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from kiot.viewer.render import Drawing, paint_grid

PAN_PIXELS = 40_000_000             # the largest image made for a drag
ORIGIN_ARM, RELATIVE_ARM = 10, 6    # pixels, of the origin markers
MIN_SCALE, MAX_SCALE = 0.05, 60     # pixels per OrCAD unit
CLICK = 4                           # pixels the mouse may move in a right click
LEFT_CLICK = 20


class Canvas(QWidget):
    moved = Signal()                    # the cursor or the zoom changed
    clicked = Signal(float, float)      # left click, OrCAD units
    double_clicked = Signal(float, float)
    context = Signal(float, float, object)      # right click without moving

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.BlankCursor)
        self.scene = None
        self.colours, self.shown, self.line_width = {'background': '#1e1e1e', 'grid': '#2c2c34'}, {}, 1.0
        self.scale, self.ox, self.oy = 1.0, 0.0, 0.0
        self.origin = None              # the relative origin, once set
        self.snap = 10.0                # OrCAD units; 0 = free
        self.crosshair = False
        self.cursor = None              # the mouse, pixels
        self.selection = None           # (owners, colour or None, points, box, others)
        self._others = None
        self._base = self._over = self._others = None
        self._image = self._image_view = None
        self._press = self._drag = None
        self._pan = None                # (image, its left and top in the view at ox, oy, ox, oy, w, h)
        self._moved_far = False
        self._pending = QTimer(self)
        self._pending.setSingleShot(True)
        self._pending.timeout.connect(self._sharpen)

    # ── what is shown ───────────────────────────────────────────────────────
    def set_scene(self, scene, fit=True):
        self.scene = scene
        self.selection = None
        self.redraw()
        if fit:
            self.fit()

    def redraw(self):
        """The drawing changed (scene, layers, colours, line width)."""
        self._base = self._over = self._others = None
        self._image = None
        self.update()

    def select(self, owners=None, colour=None, points=(), box=None, others=None):
        """Highlight the objects of `owners` (None: nothing), the rest dimmed; colour: one
        colour for them; points: circles; box: a dashed rectangle; others: (owners, colour,
        points) highlighted along with them in another colour."""
        self.selection = (set(owners), colour, list(points), box, others) if owners is not None else None
        self._over = self._others = None
        self._image = None
        self.update()

    # ── the view ────────────────────────────────────────────────────────────
    def to_world(self, pt):
        return (pt.x() - self.ox) / self.scale, (pt.y() - self.oy) / self.scale

    def snapped(self):
        """The cursor in OrCAD units, on the snap grid; None outside."""
        if self.cursor is None:
            return None
        return self.snap_to(*self.to_world(self.cursor))

    def snap_to(self, x, y):
        """The nearest point of the snap grid."""
        if self.snap:
            x, y = round(x / self.snap) * self.snap, round(y / self.snap) * self.snap
        return x, y

    def show_box(self, box, margin=0.04, max_scale=MAX_SCALE):
        x1, y1, x2, y2 = box
        w, h = max(self.width(), 10), max(self.height(), 10)
        s = min(w / max(x2 - x1, 1), h / max(y2 - y1, 1)) * (1 - 2 * margin)
        self.scale = min(max(s, MIN_SCALE), max_scale)
        self.ox = w / 2 - (x1 + x2) / 2 * self.scale
        self.oy = h / 2 - (y1 + y2) / 2 * self.scale
        self._image = None
        self.update()
        self.moved.emit()

    def fit(self):
        if self.scene:
            self.show_box(self.scene.extent, 0.02 if self.scene.kind == 'sheet' else 0.12,
                          MAX_SCALE if self.scene.kind == 'sheet' else 6)

    def zoom_to(self, box, around=150):
        """An object in the middle, with some of what is around it."""
        x1, y1, x2, y2 = box
        self.show_box((x1 - around, y1 - around, x2 + around, y2 + around), 0, 4)

    def show_origin(self):
        """OrCAD's (0,0) in the middle, at the zoom there is."""
        self.ox, self.oy = self.width() / 2, self.height() / 2
        self._image = None
        self.update()
        self.moved.emit()

    def resizeEvent(self, e):
        old = e.oldSize()
        if self.scene and old.isValid() and old.width() > 0:
            self.ox += (self.width() - old.width()) / 2
            self.oy += (self.height() - old.height()) / 2
        self._image = None

    # ── painting ────────────────────────────────────────────────────────────
    def _prepare(self):
        keep = lambda it: self.shown.get(it.layer, True)
        if self._base is None:
            self._base = Drawing(self.scene.items, self.colours, self.line_width, keep)
        if self._over is None and self.selection:
            owners, colour, _, _, others = self.selection
            self._over = Drawing(self.scene.items, self.colours, self.line_width,
                                 lambda it: it.owner in owners and keep(it), colour,
                                 self.colours['nettext'] if colour else None, 2.0 if colour else 1.0)
            if others:
                self._others = Drawing(self.scene.items, self.colours, self.line_width,
                                       lambda it: it.owner in others[0] and keep(it), others[1], others[1], 2.0)

    def _picture(self, w, h, ox, oy):
        """An image of w x h pixels with the drawing's (0,0) at ox, oy."""
        r = self.devicePixelRatioF()
        img = QPixmap(max(1, round(w * r)), max(1, round(h * r)))
        img.setDevicePixelRatio(r)
        p = QPainter(img)
        self._paint_scene(p, w, h, ox, oy)
        p.end()
        return img

    def _pan_picture(self, at):
        """The view with what a drag from `at` can uncover: moving right as far as the window goes
        shows that much more on the left, and so on: twice the width and height in all, or less
        when that is a very large image."""
        w, h, r = self.width(), self.height(), self.devicePixelRatioF()
        x, y = min(max(at.x(), 0), w), min(max(at.y(), 0), h)
        k = min(1.0, max(0.25, math.sqrt(PAN_PIXELS / max(w * h * r * r, 1)) - 1))
        left, right = math.ceil((w - x) * k) + 1, math.ceil(x * k) + 1
        top, bottom = math.ceil((h - y) * k) + 1, math.ceil(y * k) + 1
        iw, ih = w + left + right, h + top + bottom
        self._pan = (self._picture(iw, ih, self.ox + left, self.oy + top), left, top, self.ox, self.oy, iw, ih)

    def _pan_at(self):
        """Where the drag's image goes in the view now; None when it doesn't cover the view."""
        _, left, top, ox, oy, iw, ih = self._pan
        x, y = self.ox - ox - left, self.oy - oy - top
        return (x, y) if x <= 0 and y <= 0 and x + iw >= self.width() and y + ih >= self.height() else None

    def _paint_scene(self, p, w, h, ox, oy):
        p.fillRect(QRectF(0, 0, w, h), QColor(self.colours['background']))
        if not self.scene:
            return
        self._prepare()
        p.setRenderHint(QPainter.Antialiasing)
        s = self.scale
        p.translate(ox, oy)
        p.scale(s, s)
        if self.shown.get('grid', True):
            p.setRenderHint(QPainter.Antialiasing, False)
            paint_grid(p, -ox / s, -oy / s, (w - ox) / s, (h - oy) / s, s, self.colours['grid'])
            p.setRenderHint(QPainter.Antialiasing)
        if self.selection:
            p.setOpacity(0.4)
            self._base.paint(p, s)
            p.setOpacity(1)
            _, _, points, box, others = self.selection
            if others:
                self._others.paint(p, s)
            self._over.paint(p, s)
            p.setBrush(Qt.NoBrush)
            for marks, colour in ((others[2] if others else (), others and others[1]), (points, self.colours['select'])):
                p.setPen(QPen(QColor(colour or '#000000'), max(1.0, 1.5 / s)))
                for x, y in marks:
                    r = max(3.5, 4 / s)
                    p.drawEllipse(QPointF(x, y), r, r)
            if box:
                pen = QPen(QColor(self.colours['select']), 1.2 / s, Qt.DashLine)
                p.setPen(pen)
                p.drawRect(QRectF(box[0] - 4, box[1] - 4, box[2] - box[0] + 8, box[3] - box[1] + 8))
        else:
            self._base.paint(p, s)

    def _sharpen(self):
        self._image = None
        if self._drag:                  # zoomed during a drag
            self._pan_picture(self._drag[0])
        self.update()

    def _view(self):
        return self.scale, self.ox, self.oy

    def paintEvent(self, _e):
        p = QPainter(self)
        w, h = self.width(), self.height()
        if self._drag and self._pan:
            if self._pan_at() is None:              # dragged on beyond the window
                self._pan_picture(QPointF(w / 2, h / 2))
            p.drawPixmap(QPointF(*self._pan_at()), self._pan[0])
        else:
            if self._image is None:
                self._image, self._image_view = self._picture(w, h, self.ox, self.oy), self._view()
            s0, ox0, oy0 = self._image_view
            if self._view() == self._image_view:
                p.drawPixmap(0, 0, self._image)
            else:                           # shifted or stretched until the exact picture is made
                p.fillRect(self.rect(), QColor(self.colours['background']))
                f = self.scale / s0
                p.save()
                p.translate(self.ox - ox0 * f, self.oy - oy0 * f)
                p.scale(f, f)
                p.drawPixmap(0, 0, self._image)
                p.restore()
        self._paint_origins(p)
        self._paint_cursor(p, w, h)
        p.end()

    def _paint_origins(self, p):
        """A cross at OrCAD's (0,0) of a sheet, and one at the relative origin once it is set."""
        marks = [((0, 0), ORIGIN_ARM, 'origin')] if self.scene and self.scene.kind == 'sheet' else []
        if self.scene and self.origin:
            marks.append((self.origin, RELATIVE_ARM, 'relative'))
        for (x, y), arm, colour in marks:
            x, y = self.ox + x * self.scale, self.oy + y * self.scale
            p.setPen(QPen(QColor(self.colours[colour]), 1))
            p.drawLine(QPointF(x - arm, y), QPointF(x + arm, y))
            p.drawLine(QPointF(x, y - arm), QPointF(x, y + arm))

    def _paint_cursor(self, p, w, h):
        at = self.snapped()
        if at is None or self._drag:
            return
        x, y = self.ox + at[0] * self.scale, self.oy + at[1] * self.scale
        p.setPen(QPen(QColor('#a8a8a8' if self.colours['background'] == '#1e1e1e' else '#555555'), 1))
        if self.crosshair:
            p.drawLine(QPointF(0, y), QPointF(w, y))
            p.drawLine(QPointF(x, 0), QPointF(x, h))
        else:
            p.drawLine(QPointF(x - 14, y), QPointF(x + 14, y))
            p.drawLine(QPointF(x, y - 14), QPointF(x, y + 14))

    # ── mouse ───────────────────────────────────────────────────────────────
    def wheelEvent(self, e):
        d = e.angleDelta().y() or e.pixelDelta().y()
        if not d or not self.scene:
            return
        f = 1.2 ** (d / 120)
        s = min(max(self.scale * f, MIN_SCALE), MAX_SCALE)
        f = s / self.scale
        c = e.position()
        self.ox, self.oy, self.scale = c.x() - (c.x() - self.ox) * f, c.y() - (c.y() - self.oy) * f, s
        self.cursor = c
        if self._drag:                  # the drag goes on from here
            self._drag, self._pan = (c, self.ox, self.oy), None
        self._pending.start(60)
        self.update()
        self.moved.emit()

    def mousePressEvent(self, e):
        self.setFocus()
        self._press, self._moved_far = e.position(), False
        if e.button() in (Qt.RightButton, Qt.MiddleButton):
            self._drag = (e.position(), self.ox, self.oy)
            self._pending.stop()
            if self.scene:
                self._pan_picture(e.position())

    def mouseMoveEvent(self, e):
        self.cursor = e.position()
        if self._press is not None and (e.position() - self._press).manhattanLength() > CLICK:
            self._moved_far = True
        if self._drag and self._moved_far:
            a, ox, oy = self._drag
            self.ox, self.oy = ox + e.position().x() - a.x(), oy + e.position().y() - a.y()
            self.setCursor(Qt.ClosedHandCursor)
        self.update()
        self.moved.emit()

    def mouseReleaseEvent(self, e):
        far, press = self._moved_far, self._press
        self._press = None
        if self._drag and e.button() in (Qt.RightButton, Qt.MiddleButton):
            self._drag = self._pan = None
            self.setCursor(Qt.BlankCursor)
            if far:
                self._sharpen()
        if not self.scene:
            return
        if e.button() == Qt.LeftButton:     # nothing is dragged with it: a hand that moves a little still clicks
            if press is not None and (e.position() - press).manhattanLength() <= LEFT_CLICK:
                self.clicked.emit(*self.to_world(press))
            return
        if far:
            return
        x, y = self.to_world(e.position())
        if e.button() == Qt.RightButton:
            self.context.emit(x, y, e.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and self.scene:
            self._press = None              # its release is no click of its own
            self.double_clicked.emit(*self.to_world(e.position()))

    def leaveEvent(self, _e):
        self.cursor = None
        self.update()
        self.moved.emit()
