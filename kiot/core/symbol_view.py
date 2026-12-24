# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/symbol_view.py -- An OrCAD library part as drawing items, for showing it on screen

shapes() turns a part (as kiot.core.orcadlib / libraries read it) into simple items in OrCAD
units (0.01", Y down, (0,0) = the body's top-left corner), drawn the way the converter draws
the KiCad symbol: the body from the part's vectors (else its bitmap, traced; else a box), the
pin stubs with their dot and clock marks, pin numbers, and pin names on a box-shaped part. The
window's library picker draws them on a Tk canvas (kiot.gui.dialogs.draw_shapes); the viewer
will do the same.

Items:  ('line', x1, y1, x2, y2)    ('circle', cx, cy, r, filled)
        ('arc', cx, cy, r, start_deg, extent_deg)   (degrees counter-clockwise, screen Y down)
        ('poly', [(x, y), ...], filled)
        ('text', x, y, text, size, anchor)          (anchor as Tk's: 'w', 'e', 'n', 's', 'center')
"""
import math

from kiot.schematic.symbols import arc_mid, bar_chars, fill_regions, pin_geom, trace_bitmap


def _angle(cx, cy, x, y):
    return math.degrees(math.atan2(-(y - cy), x - cx))       # screen Y down -> CCW degrees


def body(part, style):
    """The body items of one body style (part, or its 'convert' dict)."""
    W, H = part['x'] * 10, part['y'] * 10
    out = []
    vecs, bmp = style.get('vectors'), style.get('bitmap')
    if vecs:
        polys, circles = fill_regions(vecs)
        for v in vecs:
            k = v[0]
            if k == 'TEXT':
                out.append(('text', float(v[1]) * 10, float(v[2]) * 10, v[4], 5 * int(v[3]), 'sw'))
                continue
            if k == 'FILL':
                continue
            f = [round(float(t) * 10) for t in v[1:]]
            if k == 'LINE':
                out.append(('line',) + tuple(f[:4]))
            elif k == 'CIRCLE':
                out.append(('circle', f[0], f[1], f[2], (f[0], f[1], f[2]) in circles))
            elif k == 'ARC':
                cx, cy, sx, sy, ex, ey, r = f
                sx, sy, ex, ey = cx + sx, cy + sy, cx + ex, cy + ey
                mx, my = arc_mid(cx, cy, sx, sy, ex, ey, r)
                a1, am, a2 = (_angle(cx, cy, x, y) for x, y in ((sx, sy), (mx, my), (ex, ey)))
                ext = (a2 - a1) % 360
                if not ((am - a1) % 360) <= ext:         # the minor arc goes the other way
                    ext -= 360
                out.append(('arc', cx, cy, r, a1, ext))
        for poly in polys:
            out.append(('poly', poly, True))
    elif bmp:
        for (c1, r1), (c2, r2) in trace_bitmap(bmp):
            out.append(('line', c1, r1, c2, r2) if (c1, r1) != (c2, r2) else ('circle', c1, r1, 0.5, True))
    else:
        out.append(('poly', [(0, 0), (W, 0), (W, H), (0, H)], False))
    return out


def absent(part, pin, unit):
    """True for a pin this device of the package doesn't have: number 0, where another device
    has a number (an op-amp's supply pins, on device A only). OrCAD doesn't draw it."""
    nums = pin['nums']
    return (str(part['ppp']).isdigit() and int(part['ppp']) > 1 and len(set(nums)) > 1
            and nums[min(max(unit, 1), len(nums)) - 1] == '0')


def shapes(part, convert=False, unit=1):
    """Drawing items for a part: body style convert (DeMorgan) when it has one, unit (1 = A)
    for the pin numbers. Hidden (PWR) pins are left out, as OrCAD and KiCad hide them."""
    style = part['convert'] if convert and part.get('convert') else part
    W, H = part['x'] * 10, part['y'] * 10
    out = body(part, style)
    is_box = not style.get('vectors') and not style.get('bitmap')
    for k, pin in enumerate(style.get('pins') or part['pins']):
        if pin['type'] == 'PWR' or absent(part, pin, unit):
            continue
        (tx, ty), ln, _ = pin_geom(pin, W, H)
        side = pin['pos'][0]
        dx, dy = {'L': (1, 0), 'R': (-1, 0), 'T': (0, 1), 'B': (0, -1)}[side]
        bx, by = tx + dx * ln, ty + dy * ln                     # where the pin meets the body
        dot = 'DOT' in pin['mods']
        if dot:
            r = min(4, ln / 3)
            out.append(('circle', bx - dx * r, by - dy * r, r, False))
            out.append(('line', tx, ty, bx - dx * 2 * r, by - dy * 2 * r))
        else:
            out.append(('line', tx, ty, bx, by))
        if 'CLK' in pin['mods']:
            px, py = -dy, dx
            out.append(('poly', [(bx + px * 4, by + py * 4), (bx + dx * 6, by + dy * 6),
                                 (bx - px * 4, by - py * 4)], False))
        nums = pin['nums']
        num = nums[min(unit, len(nums)) - 1] if part['ppp'] not in ('0', 'GRIDARRAY') else \
            (nums[0] if nums else str(k + 1))
        if part['ppp'] != '0' and num and num != '0':
            if side in 'LR':
                out.append(('text', (tx + bx) / 2, ty - 2, num, 6, 's'))
            else:
                out.append(('text', tx + 2, (ty + by) / 2, num, 6, 'w'))
        name = ''.join(ch for ch, _ in bar_chars(pin['name'] or '', True))
        if is_box and name:
            anchor = {'L': 'w', 'R': 'e', 'T': 'n', 'B': 's'}[side]
            out.append(('text', bx + dx * 4, by + dy * 4, name, 6, anchor))
    return out


def extent(items):
    """(x1, y1, x2, y2) round the items (texts by their anchor point only)."""
    xs, ys = [], []
    for it in items:
        k = it[0]
        if k == 'line':
            xs += [it[1], it[3]]
            ys += [it[2], it[4]]
        elif k in ('circle', 'arc'):
            xs += [it[1] - it[3], it[1] + it[3]]
            ys += [it[2] - it[3], it[2] + it[3]]
        elif k == 'poly':
            xs += [p[0] for p in it[1]]
            ys += [p[1] for p in it[1]]
        elif k == 'text':
            xs.append(it[1])
            ys.append(it[2])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 10, 10)
