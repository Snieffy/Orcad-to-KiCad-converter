# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/schematic/symbols.py -- OrCAD library parts as KiCad symbols

Units: OrCAD uses 0.01 inch with Y down. KiCad schematics use mm with Y down; KiCad symbol
libraries use mm with Y up. The writer produces KiCad 7 syntax, which kicad9.to_kicad9 turns into
KiCad 9's.
"""
import math
import re
import uuid

MM = 0.254            # one OrCAD unit (0.01") in mm
PIN_TYPE = {'IN': 'input', 'OUT': 'output', 'I/O': 'bidirectional', 'OC': 'open_collector',
            'OE': 'open_emitter', 'PAS': 'passive', 'HIZ': 'tri_state', 'PWR': 'power_in'}

# Text: OrCAD plots Courier at 0.75 x the Template Table size; KiCad size in mm per mil.
TEXT_MM = 0.01905
CAP = 0.075           # plotted capital height (OrCAD units) per mil of text size
CHAR_CELL = 1 / 12    # OrCAD character advance (OrCAD units) per mil of text size: Courier, 0.0667" at 0.080"
# The wider cell OrCAD reserves per character: right-aligned and centred texts are placed with it,
# and the characters of a vertical text are this far apart (0.106" at 0.080")
LAYOUT_CELL = 0.1325
# Sizes used where the Template Table has no row (hidden fields), and for the symbol library
MAX_MILS = 70       # the largest label (and the viewer's largest text outside the title block): the bar over
                    # one of OrCAD's 80 mil lies exactly on the next 0.10" line, on top of a wire there
FONT8, FONT6 = 80 * TEXT_MM, 60 * TEXT_MM


FONT_ASPECT = 1.21


def font(mmsize):
    # OrCAD plots Courier: wider than KiCad's stroke font at the same height
    return f'(font (size {mmsize:g} {round(mmsize * FONT_ASPECT, 3):g}))'


LIBNICK = 'OrCAD'


def mm(v):
    r = round(v * MM, 4)
    return ('%.4f' % r).rstrip('0').rstrip('.') if r != int(r) else str(int(r))


def q(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def uid():
    return str(uuid.uuid4())


def bar_chars(s, pin=False):
    """[(character, whether it has a bar over it)] of an OrCAD name. A backslash marks the one
    character before it. In a pin name (pin) that is all: OrCAD draws the bars. On a sheet it
    draws the backslash itself, and there WR\\, a name with a single backslash at its end, is
    how an inverted signal is written: the bar goes over the whole name."""
    if not pin and s.find('\\') == len(s) - 1 > 0:
        return [(ch, True) for ch in s[:-1]]
    out = []
    i = 0
    while i < len(s):
        bar = s[i + 1:i + 2] == '\\'
        out.append((s[i], bar))
        i += 1 + bar
    return out


def overbar(s, pin=False):
    """An OrCAD name in KiCad's notation: the pin name A\\B\\/C -> ~{AB}/C, the label WR\\ -> ~{WR}."""
    out, on = '', False
    for ch, bar in bar_chars(s, pin):
        if bar != on:
            out += '~{' if bar else '}'
        out, on = out + ch, bar
    return out + ('}' if on else '')



# ---------------------------------------------------------------- bitmap tracing
def trace_bitmap(rows):
    """Turn a pixel bitmap into line segments (pixel coordinates, Y down).

    Greedy cover: take maximal straight runs (horizontal, vertical, both diagonals),
    longest first, and keep a run if it covers a pixel not yet covered.
    """
    pix = {(c, r) for r, row in enumerate(rows) for c, ch in enumerate(row) if ch == '#'}
    runs = []
    for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
        for (c, r) in pix:
            if (c - dx, r - dy) in pix:
                continue  # not a run start
            pts = [(c, r)]
            while (pts[-1][0] + dx, pts[-1][1] + dy) in pix:
                pts.append((pts[-1][0] + dx, pts[-1][1] + dy))
            runs.append(pts)
    runs.sort(key=lambda p: -len(p))
    covered, segs = set(), []
    for pts in runs:
        new = [p for p in pts if p not in covered]
        if not new:
            continue
        if len(pts) == 1 or len(new) * 3 >= len(pts) or len(pts) >= 3:
            covered.update(pts)
            segs.append((pts[0], pts[-1]))
    return segs


def arc_mid(cx, cy, sx, sy, ex, ey, r):
    """Mid point of the minor arc from start to end around centre (all in same units)."""
    a1 = math.atan2(sy - cy, sx - cx)
    a2 = math.atan2(ey - cy, ex - cx)
    d = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
    am = a1 + d / 2
    return cx + r * math.cos(am), cy + r * math.sin(am)


# ---------------------------------------------------------------- symbols
def pwr_geom(pin, W, H):
    """Invisible (PWR) pin: OrCAD draws no stub, the connection point is on the body edge."""
    (tx, ty), ln, ang = pin_geom(pin, W, H)
    side = pin['pos'][0]
    if side == 'L':
        tx += ln
    elif side == 'R':
        tx -= ln
    elif side == 'T':
        ty += ln
    else:
        ty -= ln
    return (tx, ty), 0, ang


def pin_geom(pin, W, H):
    """Return tip (x,y) in OrCAD units (Y down), length, KiCad lib angle."""
    side = pin['pos'][0]
    n = int(pin['pos'][1:]) * 10
    ln = 10 if 'SHORT' in pin['mods'] else 30
    if side == 'L':
        return (-ln, n), ln, 0
    if side == 'R':
        return (W + ln, n), ln, 180
    if side == 'T':
        return (n, -ln), ln, 270
    return (n, H + ln), ln, 90


def pin_shape(mods):
    if 'DOT' in mods and 'CLK' in mods:
        return 'inverted_clock'
    if 'DOT' in mods:
        return 'inverted'
    if 'CLK' in mods:
        return 'clock'
    return 'line'


# KiCad's own list (common/lib_id.cpp, KiCad 9 and its development code): a library item's name
# can't hold control characters or : \\ < > " (':' separates library and item). '/' too, as KIUT
# does (older KiCad refused it). $ % * ? | & and spaces stay: a symbol name is no file name.
_ILLEGAL_SYMBOL = re.compile(r'[\\/:"<>\x00-\x1f]')


def sym_name(name):
    """A symbol's name as KiCad takes it: every character KiCad refuses in a library item's
    name (and '/') becomes '_' (the original OrCAD name is kept in the Value field). The same
    rule as KIUT's kicad_symbol_name."""
    return _ILLEGAL_SYMBOL.sub('_', name) or '_'


class SymbolWriter:
    def __init__(self):
        self.stroke = '(stroke (width 0.1524) (type default))'
        self.pin_fonts = (font(FONT6), font(FONT6))     # (pin name, pin number)
        self.drawn = {}         # body graphics per body style: an alias shares its part's

    def graphics(self, part, style, W, H, warn):
        """Body graphics for one body style (part or its convert dict)."""
        key = (id(style), W, H)
        if key not in self.drawn:
            self.drawn[key] = (style, self._graphics(part, style, W, H, warn))
        return list(self.drawn[key][1])

    def _graphics(self, part, style, W, H, warn):
        g = []
        P = lambda x, y: f'(xy {mm(x)} {mm(-y)})'
        vecs = style.get('vectors')
        bmp = style.get('bitmap')
        if vecs:
            fills = [v for v in vecs if v[0] == 'FILL']
            fill_polys, fill_circles = fill_regions(vecs)
            for v in vecs:
                k = v[0]
                f = [round(float(t) * 10) for t in v[1:]] if k not in ('TEXT',) else None
                if k == 'LINE':
                    g.append(f'(polyline (pts {P(f[0], f[1])} {P(f[2], f[3])}) {self.stroke} (fill (type none)))')
                elif k == 'CIRCLE':
                    cx, cy, r = f
                    filled = (cx, cy, r) in fill_circles
                    g.append(f'(circle (center {mm(cx)} {mm(-cy)}) (radius {mm(r)}) {self.stroke} '
                             f'(fill (type {"outline" if filled else "none"})))')
                elif k == 'ARC':
                    cx, cy, sx, sy, ex, ey, r = f
                    sx, sy, ex, ey = cx + sx, cy + sy, cx + ex, cy + ey
                    mx, my = arc_mid(cx, cy, sx, sy, ex, ey, r)
                    g.append(f'(arc (start {mm(sx)} {mm(-sy)}) (mid {mm(mx)} {mm(-my)}) (end {mm(ex)} {mm(-ey)}) '
                             f'{self.stroke} (fill (type none)))')
                elif k == 'TEXT':
                    x, y, size, txt = float(v[1]) * 10, float(v[2]) * 10, int(v[3]), v[4]
                    g.append(f'(text {q(txt)} (at {mm(x)} {mm(-y)} 0) (effects (font (size {mm(5 * size)} {mm(5 * size)})) (justify left bottom)))')
                elif k == 'FILL':
                    pass  # flood fills: see fill_regions()
            for poly in fill_polys:
                g.append('(polyline (pts ' + ' '.join(P(x, y) for x, y in poly + [poly[0]]) + f') {self.stroke} (fill (type outline)))')
        elif bmp:
            for (c1, r1), (c2, r2) in trace_bitmap(bmp):
                if (c1, r1) == (c2, r2):
                    g.append(f'(circle (center {mm(c1)} {mm(-r1)}) (radius 0.0635) {self.stroke} (fill (type outline)))')
                else:
                    g.append(f'(polyline (pts {P(c1, r1)} {P(c2, r2)}) {self.stroke} (fill (type none)))')
        else:
            g.append(f'(rectangle (start 0 0) (end {mm(W)} {mm(-H)}) {self.stroke} (fill (type background)))')
        return g

    def pin(self, pin, num, W, H, hidden=False, slot=0, park=False):
        (tx, ty), ln, ang = (pwr_geom if hidden else pin_geom)(pin, W, H)
        if hidden and park:
            # OrCAD power pins are invisible and join their net by name only. Their stored
            # position often coincides with a visible pin, so park them off-grid inside the body
            # (never reached by a wire) with zero length; KiCad joins hidden power_in pins by name.
            tx, ty, ln, ang = 5 + 10 * slot, 5, 0, 270
        name = overbar(pin['name'] or '', True) or '~'
        hide = ' hide' if hidden else ''
        return (f'(pin {PIN_TYPE.get(pin["type"], "passive")} {pin_shape(pin["mods"])} '
                f'(at {mm(tx)} {mm(-ty)} {ang}) (length {mm(ln)}){hide} '
                f'(name {q(name)} (effects {self.pin_fonts[0]})) '
                f'(number {q(num)} (effects {self.pin_fonts[1]})))')

    def symbol(self, part, name, libprefix='', park_extra=frozenset(), ident=None):
        """Return the KiCad (symbol ...) s-expression for an OrCAD library part.
        park_extra: indexes (in the part's pin list) of power pins to park off-grid even
        though their OrCAD position is free in the symbol (a placement touches a wire there)."""
        ident = ident or sym_name(name)
        W, H = part['x'] * 10, part['y'] * 10
        grid = part['ppp'] == 'GRIDARRAY'
        ppp = 1 if grid else int(part['ppp'])
        units = max(ppp, 1)
        is_block = not part.get('vectors') and not part.get('bitmap')
        ref = part['ref'] if part['ref'] is not None else ('U' if ppp >= 1 or grid else '')
        styles = [part] + ([part['convert']] if part.get('convert') else [])
        out = [f'(symbol {q(libprefix + ident)}']
        if not is_block:
            out.append('(pin_names (offset 0.254) hide)')
        else:
            out.append('(pin_names (offset 0.762))')
        if ppp == 0:
            out.append('(pin_numbers hide)')
        out.append('(in_bom yes) (on_board yes)')
        out.append(f'(property "Reference" {q(ref)} (at 0 {mm(15)} 0) (effects (font (size 1.27 1.27)) (justify left bottom)))')
        out.append(f'(property "Value" {q(name)} (at 0 {mm(-H - 25)} 0) (effects (font (size 1.27 1.27)) (justify left bottom)))')
        out.append('(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
        out.append('(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
        sn = ident
        style_pins = []
        for si, st in enumerate(styles, start=1):
            pins = st.get('pins') or part['pins']
            body = self.graphics(part, st, W, H, None)
            out.append(f'(symbol {q(f"{sn}_0_{si}")} ' + ' '.join(body) + ')')
            # pins: common ones (same number in every unit) go to unit 0
            per_unit = {u: [] for u in range(units + 1)}
            pwr = [p_ for p_ in pins if p_['type'] == 'PWR']
            # power pins keep their OrCAD position, unless it coincides with a visible pin
            # (or an earlier power pin): KiCad would then join those two nets
            taken = {pin_geom(p_, W, H)[0] for p_ in pins if p_['type'] != 'PWR'}
            park = {}
            for p_ in pwr:
                tip = pwr_geom(p_, W, H)[0]
                park[id(p_)] = False   # never displaced: OrCAD position on the body edge
                taken.add(tip)
            for pin in pins:
                hidden = pin['type'] == 'PWR'
                slot = pwr.index(pin) if hidden else 0
                if grid:
                    per_unit[0].append(self.pin(pin, pin['nums'][0], W, H, hidden, slot, park.get(id(pin), False)))
                elif ppp == 0:
                    per_unit[0].append(self.pin(pin, str(pins.index(pin) + 1), W, H, hidden, slot, park.get(id(pin), False)))
                elif ppp == 1 or len(set(pin['nums'])) == 1:
                    per_unit[0 if units > 1 else 1].append(self.pin(pin, pin['nums'][0], W, H, hidden, slot, park.get(id(pin), False)))
                else:
                    for u, n in enumerate(pin['nums'], start=1):
                        if n != '0':
                            per_unit[u].append(self.pin(pin, n, W, H, hidden, slot, park.get(id(pin), False)))
            style_pins.append(per_unit)
        # pins that are the same in both body styles (e.g. hidden power pins of a DeMorgan
        # part) go to body style 0, KiCad's "all body styles"; otherwise ERC thinks the
        # unplaced units of the other style miss their power pins
        common = {}
        if len(style_pins) == 2:
            for u in style_pins[0]:
                common[u] = [x for x in style_pins[0][u] if x in style_pins[1][u]]
            if any(common.values()):
                for u, pl in common.items():
                    if pl:
                        out.append(f'(symbol {q(f"{sn}_{u}_0")} ' + ' '.join(pl) + ')')
        for si, per_unit in enumerate(style_pins, start=1):
            for u, pl in per_unit.items():
                pl = [x for x in pl if x not in common.get(u, ())]
                if pl:
                    out.append(f'(symbol {q(f"{sn}_{u}_{si}")} ' + ' '.join(pl) + ')')
        out.append(')')
        return '\n'.join(x for x in out if x)


# ---------------------------------------------------------------- power symbols
def power_symbol(name, style, orient):
    """KiCad power symbol for an OrCAD built-in power object.
    style: 0 circle, 1 arrow, 2 bar, 3 wave. orient: 0 top, 1 bottom, 2 left, 3 right
    (direction in which the symbol points away from the wire). Drawn pointing up; the
    instance is rotated."""
    sn = f'PWR_{style}_{sym_name(name)}'
    s = '(stroke (width 0.1524) (type default))'
    if style == 0:      # circle
        g = [f'(polyline (pts (xy 0 0) (xy 0 1.016)) {s} (fill (type none)))',
             f'(circle (center 0 1.778) (radius 0.762) {s} (fill (type none)))']
    elif style == 1:    # arrow
        g = [f'(polyline (pts (xy 0 0) (xy 0 0.762)) {s} (fill (type none)))',
             f'(polyline (pts (xy -0.762 0.762) (xy 0 2.54) (xy 0.762 0.762) (xy -0.762 0.762)) {s} (fill (type none)))']
    elif style == 2:    # bar (GND)
        g = [f'(polyline (pts (xy 0 0) (xy 0 2.54)) {s} (fill (type none)))',
             f'(polyline (pts (xy -0.762 2.54) (xy 0.762 2.54)) {s} (fill (type none)))']
    else:               # wave (not seen in the samples yet)
        g = [f'(polyline (pts (xy 0 0) (xy 0 1.27)) {s} (fill (type none)))',
             f'(arc (start -1.27 1.27) (mid -0.635 1.905) (end 0 1.27) {s} (fill (type none)))',
             f'(arc (start 0 1.27) (mid 0.635 0.635) (end 1.27 1.27) {s} (fill (type none)))']
    sym = (f'(symbol {q("power:" + sn)} (power) (pin_names (offset 0)) (in_bom yes) (on_board yes)\n'
           f'(property "Reference" "#PWR" (at 0 -3.81 0) (effects (font (size 1.27 1.27)) hide))\n'
           f'(property "Value" {q(name)} (at 0 3.556 0) (effects (font (size 1.27 1.27))))\n'
           f'(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
           f'(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
           f'(symbol {q(sn + "_0_1")} ' + ' '.join(g) + ')\n'
           f'(symbol {q(sn + "_1_1")} (pin power_in line (at 0 0 90) (length 0) hide '
           f'(name {q(name)} (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27))))))\n)')
    return sn, sym


def fill_regions(vecs):
    """OrCAD FILL x,y is a flood fill from a seed point. Find, for each seed, the smallest
    closed region around it: a face of the planar graph of the body's lines (arcs as short
    chords) or a circle. Returns (polygons as [(x, y)...] in OrCAD units, filled circles)."""
    from fractions import Fraction as F
    seeds = [(round(float(v[1]) * 10), round(float(v[2]) * 10)) for v in vecs if v[0] == 'FILL']
    if not seeds:
        return [], set()
    segs, circles = [], []
    for v in vecs:
        if v[0] == 'LINE':
            x1, y1, x2, y2 = (round(float(t) * 10) for t in v[1:5])
            if (x1, y1) != (x2, y2):
                segs.append(((F(x1), F(y1)), (F(x2), F(y2))))
        elif v[0] == 'CIRCLE':
            circles.append(tuple(round(float(t) * 10) for t in v[1:4]))
        elif v[0] == 'ARC':
            cx, cy, sx, sy, ex, ey, r = (round(float(t) * 10) for t in v[1:8])
            a0, a1 = math.atan2(sy, sx), math.atan2(ey, ex)
            if a1 <= a0:
                a1 += 2 * math.pi
            n = 12
            pts = [(F(cx + sx), F(cy + sy))] + [
                (F(round(cx + r * math.cos(a0 + (a1 - a0) * i / n), 3)), F(round(cy + r * math.sin(a0 + (a1 - a0) * i / n), 3)))
                for i in range(1, n)] + [(F(cx + ex), F(cy + ey))]
            segs += [(pts[i], pts[i + 1]) for i in range(n)]
    # split segments at every intersection / touching endpoint
    cuts = [set([a, b]) for a, b in segs]
    for i, (a, b) in enumerate(segs):
        for j in range(i + 1, len(segs)):
            c, d = segs[j]
            r_ = (b[0] - a[0], b[1] - a[1]); s_ = (d[0] - c[0], d[1] - c[1])
            den = r_[0] * s_[1] - r_[1] * s_[0]
            qp = (c[0] - a[0], c[1] - a[1])
            if den == 0:
                if qp[0] * r_[1] - qp[1] * r_[0] != 0:
                    continue          # parallel, not collinear
                for pt in (c, d):     # collinear overlap: endpoints inside the other
                    if min(a[0], b[0]) <= pt[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= pt[1] <= max(a[1], b[1]):
                        cuts[i].add(pt)
                for pt in (a, b):
                    if min(c[0], d[0]) <= pt[0] <= max(c[0], d[0]) and min(c[1], d[1]) <= pt[1] <= max(c[1], d[1]):
                        cuts[j].add(pt)
                continue
            t = (qp[0] * s_[1] - qp[1] * s_[0]) / den
            u = (qp[0] * r_[1] - qp[1] * r_[0]) / den
            if 0 <= t <= 1 and 0 <= u <= 1:
                pt = (a[0] + t * r_[0], a[1] + t * r_[1])
                cuts[i].add(pt); cuts[j].add(pt)
    adj = {}
    for (a, b), cs in zip(segs, cuts):
        key = (lambda pt: (pt[0] - a[0]) * (b[0] - a[0]) + (pt[1] - a[1]) * (b[1] - a[1]))
        cs = sorted(cs, key=key)
        for p_, q_ in zip(cs, cs[1:]):
            if p_ != q_:
                adj.setdefault(p_, set()).add(q_); adj.setdefault(q_, set()).add(p_)
    ang = lambda u, v: math.atan2(float(v[1] - u[1]), float(v[0] - u[0]))
    order = {u: sorted(vs, key=lambda v: ang(u, v)) for u, vs in adj.items()}
    faces, used = [], set()
    for u in adj:
        for v in adj[u]:
            if (u, v) in used:
                continue
            face, e = [], (u, v)
            while e not in used and len(face) < 2000:
                used.add(e)
                face.append(e[0])
                a, b = e
                nb = order[b]
                i = nb.index(a)
                e = (b, nb[i - 1])      # next edge: turn as far as possible one way
            area = sum(face[i][0] * face[(i + 1) % len(face)][1] - face[(i + 1) % len(face)][0] * face[i][1]
                       for i in range(len(face))) / 2
            if area > 0:
                faces.append((area, face))
    def inside(pt, poly):
        x, y = pt; c = False
        for i in range(len(poly)):
            (x1, y1), (x2, y2) = poly[i], poly[i - 1]
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                c = not c
        return c
    polys, fcirc = [], set()
    for sd in seeds:
        best = None
        for area, face in faces:
            if inside(sd, face) and (best is None or area < best[0]):
                best = (area, face)
        for c in circles:
            if (sd[0] - c[0]) ** 2 + (sd[1] - c[1]) ** 2 < c[2] ** 2 and (best is None or math.pi * c[2] ** 2 < best[0]):
                best = (math.pi * c[2] ** 2, c)
        if best is None:
            continue
        if isinstance(best[1], tuple):
            fcirc.add(best[1])
        else:
            poly = [(float(x), float(y)) for x, y in best[1]]
            if poly not in polys:
                polys.append(poly)
    return polys, fcirc



def transform(px, py, W, H, rot, mirror):
    """OrCAD placement: mirror left-right inside the body box, then rotate CCW in
    90 degree steps, keeping the body box's top-left corner at the part position."""
    if mirror:
        px = W - px
    w, h = W, H
    for _ in range(rot):
        px, py = py, w - px
        w, h = h, w
    return px, py


def kicad_orient(rot, mirror):
    """KiCad (angle, mirror) giving the same linear map as OrCAD (rot, mirror).
    Determined by testing against KiCad's netlist (see check_connectivity)."""
    if not mirror:
        return (rot * 90) % 360, None
    return (-rot * 90) % 360, 'y'

