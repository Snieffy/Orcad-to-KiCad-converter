# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/scene.py -- An OrCAD sheet, or a library part, as drawing items (no window code)

A scene is a list of Items in OrCAD units (0.01", Y down, (0,0) = OrCAD's own). Each has the
layer it is shown with, the colour item it is drawn in (kiot.viewer.colours) and its owner, the
object it belongs to: ('part', 3), ('wire', 12), ... Positions and text sizes are the ones the
converter uses, measured from OrCAD's plots, so the viewer and the KiCad sheets agree.

Shapes:  ('line', x1, y1, x2, y2, weight, dashed)      weight: 1 thin, 3 a bus
         ('path', [(x, y), ...], closed, filled)
         ('circle', cx, cy, r, filled)
         ('text', x, y, text, mils, align, angle, italic)   baseline; align 'l' 'c' 'r'; mils: the
                                                   Template Table size; angle 90: vertical, as
                                                   OrCAD does: upright characters, downwards
"""
import math
import os
import re
from collections import namedtuple

from kiot.core.orcadsch import Schematic
from kiot.core.symbol_view import absent, body
from kiot.core.templates import default_templates
from kiot.schematic.drawing_sheet import TB_LINES, TB_TEXT, TB_TITLE_LINES, TB_TITLE_TEXT, tb_layout
from kiot.schematic.paper import sheet_layout
from kiot.schematic.sheets import (ENTRY_DIR, drawing_boxes, placed_sides, port_length, size_letter,
                                   text_layout)
from kiot.schematic.symbols import (CAP, CHAR_CELL, LAYOUT_CELL, MAX_MILS, bar_chars, pin_geom, pwr_geom,
                                     transform)

Item = namedtuple('Item', 'layer colour shape owner')
BAR = '\u0305'              # follows a character with a bar over it (the combining overline)
BLANK = 0.28                # of a character's cell, on the right of the character
BODY_TEXT = 5 / CAP         # mils of a library part's TEXT of size 1 (0.05" high)
HIDDEN_LAYER = 'hidden'


def dos(text):
    """A text of an OrCAD file (read byte by byte) in the DOS character set, code page 437."""
    if text.isascii():
        return text
    return ''.join(ch if ord(ch) < 128 else bytes([ord(ch)]).decode('cp437') if ord(ch) < 256 else ch
                   for ch in text)


def barred(name, pin=False):
    """An OrCAD name as a scene's text: a BAR after each character with a bar over it."""
    return ''.join(ch + BAR if bar else ch for ch, bar in bar_chars(name, pin))


def bar_split(text):
    """(text without its BARs, [(first, last + 1) of the characters under each bar])."""
    if BAR not in text:
        return text, []
    out, bars = '', []
    for ch in text:
        if ch != BAR:
            out += ch
        elif bars and bars[-1][1] == len(out) - 1:
            bars[-1] = bars[-1][0], len(out)
        else:
            bars.append((len(out) - 1, len(out)))
    return out, bars


def text_width(text, mils):
    return CHAR_CELL * mils * len(bar_split(text)[0])


def ink_width(text, mils):
    """A text's width without the blank after its last character: what is aligned right or centred."""
    return text_width(text, mils) - BLANK * CHAR_CELL * mils if text else 0


def shape_box(s):
    """(x1, y1, x2, y2) round a shape."""
    k = s[0]
    if k == 'line':
        return min(s[1], s[3]), min(s[2], s[4]), max(s[1], s[3]), max(s[2], s[4])
    if k == 'path':
        xs, ys = [p[0] for p in s[1]], [p[1] for p in s[1]]
        return min(xs), min(ys), max(xs), max(ys)
    if k == 'circle':
        return s[1] - s[3], s[2] - s[3], s[1] + s[3], s[2] + s[3]
    _, x, y, text, mils, align, angle, _ = s
    w, h = text_width(text, mils), CAP * mils
    if angle:
        n = len(bar_split(text)[0])
        return x, y - h, x + CHAR_CELL * mils, y + (n - 1) * LAYOUT_CELL * mils
    a = {'l': 0, 'c': -w / 2, 'r': -w}[align]
    return x + a, y - h, x + a + w, y


def union(boxes):
    boxes = list(boxes)
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


_bodies = {}


def _body(lp, style):
    """symbol_view.body, worked out once per part and form (FILL regions take time)."""
    key = id(style)
    if key not in _bodies:
        _bodies[key] = (style, body(lp, style))       # the style is kept, so its id stays its own
    return _bodies[key][1]


def style_of(lp, convert):
    return lp['convert'] if convert and lp.get('convert') else lp


def pins_of(lp, convert):
    return style_of(lp, convert).get('pins') or lp['pins']


def devices(lp):
    """Number of devices in the package (1 for a GRIDARRAY or a part without pin numbers)."""
    return int(lp['ppp']) if str(lp['ppp']).isdigit() and int(lp['ppp']) else 1


def pin_number(lp, pin, device, index):
    if lp['ppp'] == '0':
        return ''
    nums = pin['nums']
    if not nums:
        return ''
    return nums[0] if lp['ppp'] == 'GRIDARRAY' else nums[min(max(device, 1), len(nums)) - 1]


def part_items(lp, x0=0, y0=0, rot=0, mirror=False, convert=False, device=1, owner=None, sizes=None):
    """A library part placed at (x0, y0): body, pins, pin names and numbers, and its invisible
    power pins and pin ends on their own layers."""
    sizes = sizes or default_templates()['A']
    W, H = lp['x'] * 10, lp['y'] * 10
    st = style_of(lp, convert)
    out = []
    add = lambda layer, colour, *shape: out.append(Item(layer, colour, shape, owner))

    def T(x, y):
        a, b = transform(x, y, W, H, rot, mirror)
        return x0 + a, y0 + b

    for it in _body(lp, st):
        k = it[0]
        if k == 'line':
            add('body', 'body', 'line', *T(it[1], it[2]), *T(it[3], it[4]), 1, False)
        elif k == 'poly':
            add('body', 'body', 'path', [T(*p) for p in it[1]], True, it[2])
        elif k == 'circle':
            add('body', 'body', 'circle', *T(it[1], it[2]), it[3], it[4])
        elif k == 'arc':
            _, cx, cy, r, a, e = it
            n = max(8, int(abs(e) / 6))
            pts = [(cx + r * math.cos(math.radians(a + e * i / n)), cy - r * math.sin(math.radians(a + e * i / n)))
                   for i in range(n + 1)]
            add('body', 'body', 'path', [T(*p) for p in pts], False, False)
        elif k == 'text':
            add('body', 'body', 'text', *T(it[1], it[2]), dos(it[3]), it[4] / 5 * BODY_TEXT, 'l', 0, False)
    box = not st.get('vectors') and not st.get('bitmap')
    for k, pin in enumerate(pins_of(lp, convert)):
        if absent(lp, pin, device):
            continue
        power = pin['type'] == 'PWR'
        (tx, ty), ln, _ = (pwr_geom if power else pin_geom)(pin, W, H)
        dx, dy = {'L': (1, 0), 'R': (-1, 0), 'T': (0, 1), 'B': (0, -1)}[pin['pos'][0]]
        a, b, u = T(tx, ty), T(tx + dx * ln, ty + dy * ln), T(tx + dx, ty + dy)
        ux, uy = u[0] - a[0], u[1] - a[1]             # from the pin's end to the body
        num = pin_number(lp, pin, device, k)
        name = barred(dos(pin['name'] or ''), True)
        if power:
            r = 2.2
            add('pwrpins', 'pwrpin', 'path', [(a[0] - r, a[1] - r), (a[0] + r, a[1] - r), (a[0] + r, a[1] + r),
                                              (a[0] - r, a[1] + r)], True, False)
            add('pwrpins', 'pwrpin', 'text', a[0] + (4 if ux >= 0 else -4), a[1] + (9 if uy < 0 else -4),
                name + (f' ({num})' if num else ''), 45, 'l' if ux >= 0 else 'r', 0, True)
            continue
        r = 1.6
        add('pinends', 'pinend', 'path', [(a[0] - r, a[1] - r), (a[0] + r, a[1] - r), (a[0] + r, a[1] + r),
                                          (a[0] - r, a[1] + r)], True, False)
        if 'DOT' in pin['mods']:
            r = min(4, ln / 3)
            add('body', 'body', 'circle', b[0] - ux * r, b[1] - uy * r, r, False)
            add('body', 'body', 'line', *a, b[0] - ux * 2 * r, b[1] - uy * 2 * r, 1, False)
        else:
            add('body', 'body', 'line', *a, *b, 1, False)
        if 'CLK' in pin['mods']:
            add('body', 'body', 'path', [(b[0] - uy * 4, b[1] + ux * 4), (b[0] + ux * 6, b[1] + uy * 6),
                                         (b[0] + uy * 4, b[1] - ux * 4)], False, False)
        if num and num != '0':
            # against the body; on a long pin, as a diode's, 0.1" farther out, as on OrCAD's screen
            size, more = sizes['Pin Number'], min(max(ln - 10, 0), 10)
            if ux:
                nx, ny = b[0] - 2 - more - ink_width(num, size) if ux > 0 else b[0] + 2 + more, b[1] - 2
            else:                                                   # beside the pin, horizontal too
                nx, ny = b[0] + 2, b[1] + 2 + more + CAP * size if uy < 0 else b[1] - 2 - more
            add('numbers', 'number', 'text', nx, ny, num, size, 'l', 0, False)
        if box and name:
            size = sizes['Pin Name']
            if ux:
                add('names', 'name', 'text', b[0] + 7 if ux > 0 else b[0] - 6 - ink_width(name, size), b[1] + 3,
                    name, size, 'l', 0, False)
            else:
                rest = LAYOUT_CELL * size * (len(bar_split(name)[0]) - 1)
                add('names', 'name', 'text', b[0] - 3, b[1] + 6 + CAP * size if uy > 0 else b[1] - 6 - rest,
                    name, size, 'l', 90, False)
    return out


def pin_ends(lp, p):
    """[(index, pin, (x, y))] of a placed part's visible pins."""
    W, H = lp['x'] * 10, lp['y'] * 10
    out = []
    for k, pin in enumerate(pins_of(lp, p.convert)):
        if pin['type'] != 'PWR' and not absent(lp, pin, p.device):
            (tx, ty), _, _ = pin_geom(pin, W, H)
            tx, ty = transform(tx, ty, W, H, p.rot, p.mirror)
            out.append((k, pin, (p.x + tx, p.y + ty)))
    return out


def port_points(p):
    """The outline of a module port: OrCAD units, pointed where its style says so."""
    x, y, w, t = p['x'], p['y'], p['width'], p['type']
    x1 = x + (10 if t & 0x10 else 0)
    x2, e = x1 + w, x + port_length(p)
    return ([(x1, y - 5), (x2, y - 5)] + ([(e, y)] if t & 0x20 else []) + [(x2, y + 5), (x1, y + 5)]
            + ([(x, y)] if t & 0x10 else []))


NET_SHAPES = {0: [(0, -4), (8, -4), (8, 4), (0, 4)], 1: [(8, -4), (0, 0), (8, 4)],
              2: [(0, -4), (8, 0), (0, 4)], 3: [(0, 0), (4, -4), (8, 0), (4, 4)]}


class SheetScene:
    """One sheet drawn. libs: a kiot.core.libraries.Libraries; templates: the Template Table in
    use; standard: the paper, as the conversion would use it."""
    kind = 'sheet'

    def __init__(self, path, libs, templates=None, standard='ansi', number=1):
        self.path, self.libs = path, libs
        self.sch = sch = Schematic(path)
        self.letter = size_letter(sch)
        tt = templates or default_templates()
        sizes = tt[self.letter]
        ts = self.sizes = {k: v if k == 'Title Block' else min(v, MAX_MILS) for k, v in sizes.items()}
        self.items = []
        self.missing = []           # library names no library holds
        self.hits = []              # per part: (lib, part, name) or None
        self.boxes = []             # per part: the body's box on the sheet
        self.messages = []
        where = os.path.basename(path).upper()
        add = lambda layer, colour, owner, *shape: self.items.append(Item(layer, colour, shape, owner))

        for i, sh in enumerate(sch.sheets):
            o = ('sheet', i)
            x, y, w, h = sh['x'], sh['y'], sh['w'], sh['h']
            add('sheets', 'sheet', o, 'path', [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True, False)
            add('sheets', 'sheetname', o, 'text', x + 2, y - 2, dos(sh['name']), ts['Sheet Name'], 'l', 0, False)
            for n in sh['nets']:
                left = n['side'] == 'L'
                e, s, py = (x, 1, y + n['y'] - 4) if left else (x + w, -1, y + n['y'] - 4)
                add('sheets', 'sheetnet', o, 'path', [(e + s * a, py + b) for a, b in NET_SHAPES.get(n['type'], NET_SHAPES[0])],
                    True, True)
                name = barred(dos(n['name']))
                # OrCAD keeps where a name starts, for characters 0.08" wide: on the right it is to end there
                tx = e + n['x'] + (0 if left else 8 * len(n['name']) - ink_width(name, ts['Sheet Net']))
                add('sheets', 'sheetnet', o, 'text', tx, py + 4, name, ts['Sheet Net'], 'l', 0, False)
        for i, w in enumerate(sch.buses):
            add('buses', 'bus', ('bus', i), 'line', *w, 3, False)
        for i, w in enumerate(sch.wires):
            add('wires', 'wire', ('wire', i), 'line', *w, 1, False)
        for i, e in enumerate(sch.entries):
            dx, dy = ENTRY_DIR[e['type'] & 3]
            to_bus = bool(e['type'] & 2)
            add('buses', 'bus' if to_bus else 'wire', ('entry', i), 'line', e['x'], e['y'], e['x'] + dx, e['y'] + dy,
                3 if to_bus else 1, False)
        for i, w in enumerate(sch.dashed):
            add('dashed', 'dashed', ('dashed', i), 'line', *w, 1, True)
        for i, (x, y) in enumerate(sch.junctions):
            add('junctions', 'junction', ('junction', i), 'circle', x, y, 2, True)
        for i, p in enumerate(sch.parts):
            self._part(i, p, where, ts)
        for i, q in enumerate(sch.powers):
            self._power(i, q, ts)
        for lst, kind, row in ((sch.labels, 'label', 'Label'), (sch.texts, 'text', 'Comment Text')):
            for i, l in enumerate(lst):
                up = l['size'] >= 0
                add(kind + 's', kind, (kind, i), 'text', l['x'] + (2 if up else 3), l['y'] - (2 if up else 0),
                    barred(dos(l['text'])) if kind == 'label' else dos(l['text']),
                    ts[row] * max(1, abs(l['size'])), 'l', 0 if up else 90, False)
        for i, p in enumerate(sch.ports):
            pts = port_points(p)
            add('ports', 'port', ('port', i), 'path', pts, True, False)
            add('ports', 'porttext', ('port', i), 'text', p['x'] + (13 if p['type'] & 0x10 else 3), p['y'] + 4,
                barred(dos(p['name'])), ts['Module Text'], 'l', 0, False)
        self.layout = sheet_layout(self.letter, drawing_boxes(sch, [b for b, h in zip(self.boxes, self.hits) if h], sizes),
                                   tt, standard)
        self._frame(ts)
        for kind, d in ([('record type %d' % t, d) for t, d in sch.unknown] + [('marker', d) for d in sch.markers]):
            self.messages.append(f'{where}: an object KIOT does not know ({kind}, {len(d)} bytes) is not drawn')
        for m in self.missing:
            self.messages.append(f'{where}: part {dos(m)} is in no library; drawn as a marked box')
        self.extent = union([self.frame] + [shape_box(it.shape) for it in self.items])

    # ── parts, power objects, frame ─────────────────────────────────────────
    def _part(self, i, p, where, ts):
        o = ('part', i)
        add = lambda layer, colour, *shape: self.items.append(Item(layer, colour, shape, o))
        hit = self.libs.find(p.libname, where)
        self.hits.append(hit)
        if hit:
            lp = hit[1]
            self.items += part_items(lp, p.x, p.y, p.rot, p.mirror, p.convert, max(1, p.device), o, ts)
            W, H = lp['x'] * 10, lp['y'] * 10
            sides = placed_sides(lp, style_of(lp, p.convert), p.rot, p.mirror)
        else:
            if p.libname not in self.missing:
                self.missing.append(p.libname)
            W = H = 40
            x, y = p.x, p.y
            add('body', 'missing', 'path', [(x, y), (x + W, y), (x + W, y + H), (x, y + H)], True, False)
            add('body', 'missing', 'line', x, y, x + W, y + H, 1, True)
            add('body', 'missing', 'line', x, y + H, x + W, y, 1, True)
            add('body', 'missing', 'text', x + W + 4, y + H / 2 + 2, dos(p.libname) + ' ?', ts['Part Value'], 'l', 0, True)
            sides = set()
        w, h = (H, W) if p.rot % 2 else (W, H)
        self.boxes.append((p.x, p.y, p.x + w, p.y + h))
        (rx, ry), (vx, vy) = text_layout(sides, w, h)

        def show(layer, colour, x, y, text, row, hidden):
            if text:
                add(HIDDEN_LAYER if hidden else layer, colour, 'text', x, y, dos(text), ts[row], 'l', 0, hidden)
        # their places are kept relative to the body's size, not known for a missing part
        mrx, mry, mvx, mvy = (p.rx, p.ry, p.vx, p.vy) if hit else (0, 0, 0, 0)
        show('refs', 'ref', p.x + rx + mrx, p.y + ry + mry, p.ref, 'Part Reference', p.flags & 0x02)
        show('values', 'value', p.x + vx + mvx, p.y + vy + mvy, p.value, 'Part Value', p.flags & 0x04)
        for k, (fx, fy, text, visible) in enumerate(p.fields, start=1):
            if not hit:
                fx = fy = 0
            show('fields', f'field{k}', p.x + vx + fx, p.y + vy + 10 * k + fy, text, f'Part Field {k}', not visible)

    def _power(self, i, q, ts):
        o = ('power', i)
        add = lambda colour, *shape: self.items.append(Item('power', colour, shape, o))
        style, orient = q['type'] & 3, (q['type'] >> 2) & 3
        x, y = q['x'], q['y']
        ux, uy = ((0, -1), (0, 1), (-1, 0), (1, 0))[orient]
        A = lambda a, b=0: (x + ux * a - uy * b, y + uy * a + ux * b)
        if style == 0:
            add('power', 'line', x, y, *A(4), 1, False)
            add('power', 'circle', *A(7), 3, False)
        elif style == 1:
            add('power', 'line', x, y, *A(3), 1, False)
            add('power', 'path', [A(3, -3), A(10), A(3, 3)], True, False)
        elif style == 2:
            add('power', 'line', x, y, *A(10), 1, False)
            add('power', 'line', *A(10, -3), *A(10, 3), 1, False)
        else:
            add('power', 'line', x, y, *A(5), 1, False)
            wave = [A(5 + 2.5 * math.sin(math.radians(k * 30)), -5 + k * 10 / 12) for k in range(13)]
            add('power', 'path', wave, False, False)
        tx, ty, al = ((x, y - 12, 'c'), (x, y + 20, 'c'), (x - 12, y + 4, 'r'), (x + 12, y + 4, 'l'))[orient]
        name, size = dos(q['name']), ts['Power Text']
        tx -= {'l': 0, 'c': 0.5, 'r': 1}[al] * ink_width(name, size)
        add('powertext', 'text', tx, ty, name, size, 'l', 0, False)

    def _frame(self, ts):
        lay = self.layout
        fw, fh = lay['fw'], lay['fh']
        x1, y1 = -(fw % 10), -(fh % 10)
        self.frame = (x1, y1, x1 + fw, y1 + fh)
        x2, y2 = self.frame[2:]
        add = lambda colour, *shape: self.items.append(Item('frame', colour, shape, None))
        add('title', 'path', [(x1, y1), (x2, y1), (x2, y2), (x1, y2)], True, False)
        t = self.sch.title
        if not t.get('visible', True):
            return
        rows, title, top = tb_layout({k for k in ('title', 'org', 'addr1', 'addr2', 'addr3', 'addr4') if t.get(k)}
                                     | {'org'})
        for a, b, c, d in TB_LINES + (TB_TITLE_LINES if title else []) + [(0, top, 359, top), (359, top, 359, 0)]:
            add('title', 'line', x2 - a, y2 - b, x2 - c, y2 - d, 1, False)
        value = {'${TITLE}': t.get('title', ''), '${ISSUE_DATE}': t.get('date', ''), '${#}': str(t.get('sheet', '')),
                 '${##}': str(t.get('nsheets', '')), '${COMMENT6}': self.letter, '${COMMENT1}': t.get('docno', ''),
                 '${REVISION}': t.get('rev', '')}
        texts = [(value.get(s, s), x, y, j) for s, x, y, j in TB_TEXT + (TB_TITLE_TEXT if title else [])]
        texts += [(t.get(k, ''), 179.5, y, 'center') for k, y in rows]
        for s, x, y, j in texts:
            if s:
                # OrCAD's columns are 0.08" wide whatever the text size: date and sheet numbers are
                # right-aligned in 18 and 5 characters
                s, size = dos(s), ts['Title Block']
                tx = x2 - x
                if x == 304:
                    tx = x2 - 309 + (18 - len(s)) * CHAR_CELL * size
                elif j == 'right':
                    tx = x2 - (113 if x == 75 else 41) + (5 - len(s)) * CHAR_CELL * size
                elif j == 'center':
                    tx -= 1.5 + 4 * len(s) if len(s) > 1 else 3.5
                add('titletext', 'text', tx, y2 - y, s, size, 'l', 0, False)

    # ── what the window asks ────────────────────────────────────────────────
    def owner_box(self, owner):
        return union(shape_box(it.shape) for it in self.items
                     if it.owner == owner and it.layer not in (HIDDEN_LAYER, 'pwrpins'))

    def smallest_text(self, layers=None):
        """The smallest text size shown, in mils (None without texts)."""
        return min((it.shape[4] for it in self.items if it.shape[0] == 'text' and it.shape[3]
                    and (layers is None or it.layer in layers)), default=None)


class PartScene:
    """A library part on its own. form: 'normal', 'demorgan' or 'both' (side by side)."""
    kind = 'part'

    def __init__(self, lib, part, name, device=1, form='both'):
        self.lib, self.part, self.name, self.device = lib, part, name, device
        self.items, self.messages, self.missing = [], [], []
        has = bool(part.get('convert'))
        forms = [False, True] if has and form == 'both' else [has and form == 'demorgan']
        x = 0
        W = part['x'] * 10
        ref = (part.get('ref') or 'U') + '?'
        if devices(part) > 1:
            ref += chr(64 + device)
        for convert in forms:
            items = part_items(part, x, 0, convert=convert, device=device, owner=('part', int(convert)))
            b = union(shape_box(it.shape) for it in items)
            if x:                               # the second form clear of the first
                shift = self.items_right + 30 - b[0]
                items = part_items(part, x + shift, 0, convert=convert, device=device, owner=('part', int(convert)))
                b = union(shape_box(it.shape) for it in items)
                x += shift
            if len(forms) > 1:
                items.append(Item('caption', 'caption', ('text', x + W / 2, b[1] - 14, 'DeMorgan' if convert else 'Normal',
                                                         60, 'c', 0, False), None))
            items.append(Item('caption', 'ref', ('text', x + W / 2, b[3] + 16, ref, 60, 'c', 0, False), None))
            self.items += items
            self.items_right = b[2]
            x += W + 1
        self.extent = union(shape_box(it.shape) for it in self.items)
        self.frame = None

    def owner_box(self, owner):
        return union(shape_box(it.shape) for it in self.items if it.owner == owner)

    smallest_text = SheetScene.smallest_text


# ── the design's sheets ──────────────────────────────────────────────────────

SheetNode = namedtuple('SheetNode', 'file name path children')


def _find(folder, name):
    base = re.split(r'[\\/:]', name)[-1].upper()
    try:
        return next((os.path.join(folder, f) for f in sorted(os.listdir(folder or '.')) if f.upper() == base), None)
    except OSError:
        return None


def sheet_tree(path, name='', above=()):
    """The hierarchy below a sheet: SheetNode(file, sheet name, path or None, children). A sheet
    placed twice is there twice; one that holds itself is not followed."""
    key = os.path.basename(path).upper()
    children = []
    folder = os.path.dirname(path)
    try:
        sheets = Schematic(path).sheets
    except Exception:
        sheets = []
    for sh in sheets:
        p = _find(folder, sh['file'])
        base = re.split(r'[\\/:]', sh['file'])[-1].upper()
        if p and base not in above + (key,):
            children.append(sheet_tree(p, dos(sh['name']), above + (key,)))
        else:
            children.append(SheetNode(base, dos(sh['name']), None, []))
    return SheetNode(key, name, path, children)


def sheet_paths(node):
    """Every sheet file of the tree once, in order."""
    out = []

    def walk(n):
        if n.path and n.path not in out:
            out.append(n.path)
        for c in n.children:
            walk(c)
    walk(node)
    return out


def child_path(sheet_path, sheet):
    """The file of a sheet symbol, or None when it isn't there."""
    return _find(os.path.dirname(sheet_path), sheet['file'])


def library_pins(lp, device=1, convert=False):
    """[(number, name, type, shape)] for the Pins table."""
    return [(pin_number(lp, p, device, k), dos(p['name'] or ''), p['type'], ' '.join(p['mods']))
            for k, p in enumerate(pins_of(lp, convert)) if not absent(lp, p, device)]
