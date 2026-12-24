# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/render.py -- A scene painted with Qt (screen, PNG, PDF) and written as SVG

Texts are drawn in Ulticap Stroke, made from a DOS screen font (in fonts/, so nothing needs
installing), each character in OrCAD's own cell: OrCAD plots text wider than it is high.
"""
import base64
import os
from html import escape

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPageLayout, QPageSize, QPainter,
                           QPainterPath, QPdfWriter, QPen, QTransform)

from kiot.core.fonts import ULTICAP_FILE
from kiot.schematic.symbols import CHAR_CELL, LAYOUT_CELL
from kiot.viewer.scene import BLANK, CAP, bar_split

FONT_FILE = ULTICAP_FILE
STAND_IN = ['Consolas', 'Menlo', 'DejaVu Sans Mono', 'Courier New']     # for the few characters it lacks
EM = 1000                   # the size the glyphs are taken at
TILE = 100                  # OrCAD units
SLANT = 0.2                 # hidden texts lean: the font has no italic of its own here
PNG_DPI = 300
PNG_MAX_PIXELS = 60_000_000
MARGIN = 10                 # round an exported sheet, OrCAD units
PAPERS_MM = {'A0': (841, 1189), 'A1': (594, 841), 'A2': (420, 594), 'A3': (297, 420), 'A4': (210, 297),
             'A5': (148, 210), 'ANSI A': (215.9, 279.4), 'ANSI B': (279.4, 431.8), 'ANSI C': (431.8, 558.8),
             'ANSI D': (558.8, 863.6), 'ANSI E': (863.6, 1117.6)}
PAPER_MARGIN = 5            # mm, on a paper chosen with Fit to
MM = 0.254                  # one OrCAD unit

_font = {}


def text_font():
    """(font, advance, capital height) at EM pixels; the font is loaded the first time."""
    if not _font:
        fid = QFontDatabase.addApplicationFont(FONT_FILE)
        families = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        f = QFont()
        f.setFamilies(families[:1] + STAND_IN)
        f.setStyleHint(QFont.Monospace)
        f.setPixelSize(EM)
        f.setHintingPreference(QFont.PreferNoHinting)
        m = QFontMetricsF(f)
        _font['v'] = (f, m.horizontalAdvance('H') or 600, m.tightBoundingRect('H').height() or 660, bool(families))
        _font['glyphs'] = {}
    return _font['v']


def _glyph(ch):
    f = text_font()[0]
    g = _font['glyphs']
    if ch not in g:
        p = QPainterPath()
        p.addText(QPointF(0, 0), f, ch)
        g[ch] = p
    return g[ch]


def text_layout(text, mils, align):
    """(characters, the bars over them, start x, advance, x scale, y scale), OrCAD units: scales
    are from the font at EM pixels."""
    _, adv, cap, _ = text_font()
    chars, bars = bar_split(text)
    cell = CHAR_CELL * mils
    sy = CAP * mils / cap
    sx = cell / adv
    width = cell * len(chars)
    return chars, bars, {'l': 0, 'c': -width / 2, 'r': -width}[align], cell, sx, sy


def _add_text(path, lines, s):
    _, x, y, text, mils, align, angle, italic = s
    chars, bars, x0, cell, sx, sy = text_layout(text, mils, align)
    for i, ch in enumerate(chars):
        if ch == ' ':
            continue
        dx, dy = (0, i * LAYOUT_CELL * mils) if angle else (x0 + i * cell, 0)
        t = QTransform(sx, 0, -SLANT * sy if italic else 0, sy, x + dx, y + dy)
        path.addPath(t.map(_glyph(ch)))
    for a, b, h in bar_lines(bars, x0, cell, mils, angle):
        lines.moveTo(QPointF(x + a, y + h))
        lines.lineTo(QPointF(x + b, y + h))


def bar_lines(bars, x0, cell, mils, angle):
    """[(x1, x2, y)] of the overbars: a line each, or one over each character of a vertical text."""
    h = -CAP * mils * 1.32
    if angle:
        return [(0, cell, h + i * LAYOUT_CELL * mils) for a, b in bars for i in range(a, b)]
    return [(x0 + a * cell, x0 + (b - BLANK / 2) * cell, h) for a, b in bars]


class Drawing:
    """Items of a scene made ready to paint: one path per colour and line kind. keep: a function
    item -> bool (the layers shown, a selection). colour: one colour for all of them, texts: for
    their texts.
    Texts and fills are kept per TILE of the sheet: one path of a whole sheet's letters takes Qt
    much longer than its pieces, of which those out of sight are skipped."""

    def __init__(self, items, colours, line_width=1.0, keep=None, colour=None, texts=None, heavier=1.0):
        self.lines, self.fills = {}, {}
        for it in items:
            if keep and not keep(it):
                continue
            s = it.shape
            k = s[0]
            c = (texts if k == 'text' else None) or colour or colours[it.colour]
            if k == 'text':
                _add_text(self._fill(c, s[1], s[2]), self._line(c, 0.7 * line_width, False), s)
            elif k == 'line':
                p = self._line(c, s[5] * line_width * heavier, s[6])
                p.moveTo(s[1], s[2])
                p.lineTo(s[3], s[4])
            elif k == 'path':
                p = self._line(c, line_width, False)
                p.moveTo(*s[1][0])
                for q in s[1][1:]:
                    p.lineTo(*q)
                if s[2]:
                    p.closeSubpath()
                if s[3]:
                    f = self._fill(c, *s[1][0])
                    f.moveTo(*s[1][0])
                    for q in s[1][1:]:
                        f.lineTo(*q)
                    f.closeSubpath()
            elif k == 'circle':
                r = QRectF(s[1] - s[3], s[2] - s[3], 2 * s[3], 2 * s[3])
                self._line(c, line_width, False).addEllipse(r)
                if s[4]:
                    self._fill(c, s[1], s[2]).addEllipse(r)

        self.boxes = {k: path.controlPointRect() for k, path in self.fills.items()}

    def _fill(self, c, x, y):
        k = c, x // TILE, y // TILE
        if k not in self.fills:
            self.fills[k] = QPainterPath()
            self.fills[k].setFillRule(Qt.WindingFill)
        return self.fills[k]

    def _line(self, c, width, dashed):
        return self.lines.setdefault((c, width, dashed), QPainterPath())

    def paint(self, p, scale, min_px=1.0):
        """Paint with p already in OrCAD units, `scale` pixels to the unit."""
        for (c, width, dashed), path in self.lines.items():
            w = max(width, min_px / scale)
            pen = QPen(QColor(c), w)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            if dashed:
                pen.setCapStyle(Qt.FlatCap)
                pen.setDashPattern([5 / w, 4 / w])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setPen(Qt.NoPen)
        seen = p.worldTransform().inverted()[0].mapRect(QRectF(p.viewport())) if p.device() else None
        for k, path in self.fills.items():
            if not seen or seen.intersects(self.boxes[k]):
                p.setBrush(QColor(k[0]))
                p.drawPath(path)


def paint_grid(p, x1, y1, x2, y2, scale, colour):
    """The 0.1" grid over a rectangle (0.5" or 1" lines when 0.1" would be too dense)."""
    step = next((s for s in (10, 50, 100, 500) if s * scale >= 6), 1000)
    p.setPen(QPen(QColor(colour), 1 / scale))
    x = (x1 // step) * step
    while x <= x2:
        p.drawLine(QPointF(x, y1), QPointF(x, y2))
        x += step
    y = (y1 // step) * step
    while y <= y2:
        p.drawLine(QPointF(x1, y), QPointF(x2, y))
        y += step


# ── exports ──────────────────────────────────────────────────────────────────

def _area(scene):
    x1, y1, x2, y2 = scene.extent
    return x1 - MARGIN, y1 - MARGIN, x2 + MARGIN, y2 + MARGIN


def _keep(shown):
    return lambda it: shown.get(it.layer, True)


def export_png(scene, path, colours, shown, line_width):
    """The scene as a PNG at 300 dpi (less for a very large sheet). Returns the dpi used."""
    x1, y1, x2, y2 = _area(scene)
    dpi = PNG_DPI
    w, h = (x2 - x1) / 100, (y2 - y1) / 100
    if w * h * dpi * dpi > PNG_MAX_PIXELS:
        dpi = int((PNG_MAX_PIXELS / (w * h)) ** 0.5)
    s = dpi / 100
    img = QImage(round(w * dpi), round(h * dpi), QImage.Format_RGB32)
    if img.isNull():
        raise OSError('not enough memory for the image')
    img.setDotsPerMeterX(round(dpi / 0.0254))
    img.setDotsPerMeterY(round(dpi / 0.0254))
    img.fill(QColor(colours['background']))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(s, s)
    p.translate(-x1, -y1)
    if shown.get('grid'):
        paint_grid(p, x1, y1, x2, y2, s, colours['grid'])
    Drawing(scene.items, colours, line_width, _keep(shown)).paint(p, s)
    p.end()
    if not img.save(path, 'PNG'):
        raise OSError(f'{os.path.basename(path)} could not be written (open in another program?)')
    return dpi


def paper_fit(scene, paper):
    """(scale, (page w, page h) mm) of the scene on a paper, landscape or portrait as it is;
    paper None: its own size."""
    x1, y1, x2, y2 = _area(scene)
    w, h = (x2 - x1) * MM, (y2 - y1) * MM
    if not paper:
        return 1.0, (w, h)
    a, b = PAPERS_MM[paper]
    pw, ph = (b, a) if w >= h else (a, b)
    return min((pw - 2 * PAPER_MARGIN) / w, (ph - 2 * PAPER_MARGIN) / h), (pw, ph)


def fit_hint(scene, paper, shown):
    """(text, whether it is a warning): what Fit to does to the scene."""
    scale, (pw, ph) = paper_fit(scene, paper)
    mils = scene.smallest_text({k for k, v in shown.items() if v})
    text = f', smallest text {mils * CAP * MM * scale:.1f} mm' if mils else ''
    if not paper:
        return f'{pw:.0f} × {ph:.0f} mm{text}', False
    family = [n for n in PAPERS_MM if n.startswith('ANSI') == paper.startswith('ANSI')]
    holds = [n for n in family if paper_fit(scene, n)[0] >= 0.995]
    own = min(holds, key=lambda n: PAPERS_MM[n][0]) if holds else None
    out = f'Scale {scale * 100:.0f} %{text}'
    if scale < 0.6:
        return out + (f' — {own} holds it at its own size' if own else ''), True
    if scale > 1.05 and own and PAPERS_MM[own][0] < PAPERS_MM[paper][0]:
        return out + f' — {own} is large enough', True
    return out, False


def export_pdf(scene, path, colours, shown, line_width, paper=None, title=''):
    """The scene as a one-page vector PDF, never with the grid."""
    scale, (pw, ph) = paper_fit(scene, paper)
    x1, y1, x2, y2 = _area(scene)
    try:                            # QPdfWriter reports a file it can't write only by failing later
        with open(path, 'ab'):
            pass
    except OSError as e:
        raise OSError(f'{os.path.basename(path)} could not be written (open in another program?)') from e
    pdf = QPdfWriter(path)
    pdf.setCreator('KIOT')
    pdf.setTitle(title)
    pdf.setResolution(1200)
    size = QPageSize(QSizeF(min(pw, ph), max(pw, ph)), QPageSize.Millimeter, paper or '', QPageSize.ExactMatch)
    pdf.setPageLayout(QPageLayout(size, QPageLayout.Landscape if pw > ph else QPageLayout.Portrait,
                                  QMarginsF(0, 0, 0, 0)))
    p = QPainter()
    if not p.begin(pdf):
        raise OSError(f'{os.path.basename(path)} could not be written')
    dot = 1200 / 25.4               # per mm
    s = scale * MM * dot            # per OrCAD unit
    p.translate((pw * dot - (x2 - x1) * s) / 2, (ph * dot - (y2 - y1) * s) / 2)
    p.scale(s, s)
    p.translate(-x1, -y1)
    Drawing(scene.items, colours, line_width, _keep(shown)).paint(p, s, 3)
    p.end()


def export_svg(scene, path, colours, shown, line_width, layers, title=''):
    """The scene as an SVG with a layer per kind of object (Inkscape's), those not shown on
    screen hidden, and a small panel to switch them in a browser. layers: [(key, label)]."""
    x1, y1, x2, y2 = _area(scene)
    w, h = x2 - x1, y2 - y1
    n = lambda v: f'{v:.3f}'.rstrip('0').rstrip('.') if v % 1 else str(int(v))
    with open(FONT_FILE, 'rb') as f:
        font = base64.b64encode(f.read()).decode()
    _, adv, cap, _ = text_font()
    groups = {}
    for it in scene.items:
        s, c = it.shape, colours[it.colour]
        k = s[0]
        lw = n(line_width)
        if k == 'line':
            dash = ' stroke-dasharray="5 4"' if s[6] else ''
            e = f'<line x1="{n(s[1])}" y1="{n(s[2])}" x2="{n(s[3])}" y2="{n(s[4])}" stroke="{c}" ' \
                f'stroke-width="{n(s[5] * line_width)}"{dash}/>'
        elif k == 'path':
            pts = ' '.join(f'{n(a)},{n(b)}' for a, b in s[1])
            e = f'<{"polygon" if s[2] else "polyline"} points="{pts}" stroke="{c}" stroke-width="{lw}" ' \
                f'fill="{c if s[3] else "none"}"/>'
        elif k == 'circle':
            e = f'<circle cx="{n(s[1])}" cy="{n(s[2])}" r="{n(s[3])}" stroke="{c}" stroke-width="{lw}" ' \
                f'fill="{c if s[4] else "none"}"/>'
        else:
            _, x, y, text, mils, align, angle, italic = s
            chars, bars, x0, cell, sx, sy = text_layout(text, mils, align)
            if not chars.strip():
                continue
            size = sy * EM
            stretch = sx / sy
            if angle:
                xs = ' '.join(['0'] * len(chars))
                at = f'x="{xs}" y="' + ' '.join(n(i * LAYOUT_CELL * mils) for i in range(len(chars))) + '"'
            else:
                at = 'x="' + ' '.join(n((x0 + i * cell) / stretch) for i in range(len(chars))) + '"'
            e = f'<g transform="translate({n(x)} {n(y)})"><text transform="scale({stretch:.4f} 1)" {at} font-size="{size:.3f}" ' \
                f'fill="{c}"{" font-style=" + chr(34) + "italic" + chr(34) if italic else ""}>' \
                f'{escape(chars)}</text>'
            for a, b, by in bar_lines(bars, x0, cell, mils, angle):
                e += f'<line x1="{n(a)}" y1="{n(by)}" x2="{n(b)}" y2="{n(by)}" ' \
                     f'stroke="{c}" stroke-width="{n(0.7 * line_width)}"/>'
            e += '</g>'
        groups.setdefault(it.layer, []).append(e)
    used = [(k, label) for k, label in layers if k in groups]
    used += [(k, k.capitalize()) for k in groups if k not in dict(layers)]
    panel = []
    for i, (k, label) in enumerate(used):
        y = 14 + 11 * i
        panel.append(f'<g onclick="t(\'{k}\',this)" style="cursor:pointer" opacity="{1 if shown.get(k, True) else .35}">'
                     f'<rect x="4" y="{y - 7}" width="96" height="10" fill="#fff"/>'
                     f'<text x="8" y="{y}" font-size="7" fill="#000" stroke="none">{escape(label)}</text></g>')
    out = [f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" '
           f'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="{n(w * MM)}mm" height="{n(h * MM)}mm" '
           f'viewBox="{n(x1)} {n(y1)} {n(w)} {n(h)}">',
           f'<title>{escape(title)}</title>',
           f'<style>@font-face{{font-family:"Ulticap Stroke";src:url(data:font/ttf;base64,{font})}}'
           f'text{{font-family:"Ulticap Stroke",monospace;white-space:pre}}line,polyline,polygon,circle'
           f'{{stroke-linecap:round;stroke-linejoin:round}}#panel{{display:none}}@media print{{#panel{{display:none'
           f'!important}}}}</style>',
           f'<rect x="{n(x1)}" y="{n(y1)}" width="{n(w)}" height="{n(h)}" fill="{colours["background"]}"/>']
    for k, label in used:
        hide = '' if shown.get(k, True) else ' style="display:none"'
        out.append(f'<g id="{k}" inkscape:groupmode="layer" inkscape:label="{escape(label)}"{hide}>')
        out += groups[k]
        out.append('</g>')
    out.append(f'<g id="panel" transform="translate({n(x1)} {n(y1)})"><g onclick="p()" style="cursor:pointer">'
               f'<rect x="1" y="1" width="30" height="8" rx="1" fill="#fff" stroke="#888" stroke-width=".5"/>'
               f'<text x="3" y="7" font-size="6">Layers</text></g><g id="list" style="display:none">'
               f'<rect x="1" y="10" width="102" height="{8 + 11 * len(used)}" fill="#fff" stroke="#888" '
               f'stroke-width=".5"/><g transform="translate(0 8)">{"".join(panel)}</g></g></g>')
    out.append('<script><![CDATA[var d=document,L=d.getElementById("list");d.getElementById("panel").style.display='
               '"inline";function p(){L.style.display=L.style.display=="none"?"":"none"}function t(k,e){'
               'var g=d.getElementById(k),h=g.style.display=="none";g.style.display=h?"":"none";'
               'e.setAttribute("opacity",h?1:.35)}]]></script>\n</svg>\n')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out))
