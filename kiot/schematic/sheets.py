# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/schematic/sheets.py -- One OrCAD sheet (.SCH) and its sub-sheets as KiCad schematics

Converter.convert writes the root sheet and, through its sheet symbols, every sub-sheet; parts
come from a kiot.core.libraries.Libraries; the frame and page of each sheet from
kiot.schematic.paper. Coordinates keep matching OrCAD's (one fixed offset per sheet: OrCAD's frame
centred on the page).
"""
import os
import re

from kiot.core.fonts import KICAD_FONT
from kiot.core.orcadsch import Schematic
from kiot.core.templates import SIZE_LETTER, default_templates
from kiot.schematic.paper import sheet_layout
from kiot.schematic.symbols import (CAP, CHAR_CELL, FONT8, LAYOUT_CELL, LIBNICK, SymbolWriter, font, kicad_orient,
                                    MAX_MILS, mm, overbar, pin_geom, power_symbol, pwr_geom, q, sym_name,
                                    transform, uid, TEXT_MM, FONT6)
from kiot.schematic import kicad9


def text_layout(sides, bw, bh):
    """Default reference and value position (offsets from the placed body's top-left), as
    OrCAD places them, by which sides of the placed part carry (non-power) pins.
    Verified against OrCAD PostScript plots: 381/381 references, 301/301 values."""
    T, B, R = 'T' in sides, 'B' in sides, 'R' in sides
    if T and B:
        return ((bw + 8, 8), (bw + 8, 18)) if not R else ((bw + 8, -12), (bw + 8, bh + 8))
    if B:
        return (6, -12), (6, -2)
    if T:
        return (6, bh + 8), (6, bh + 18)
    return (6, -2), (6, bh + 8)


# KiCad draws a symbol's fields through the symbol's orientation. To show a field as plain
# horizontal text growing right/up from its anchor (OrCAD style), the stored angle and
# justification must undo that orientation. Measured with kicad-cli 7 SVG export.
FIELD_FIX = {(0, ''): (0, 'left bottom'), (0, 'y'): (0, 'right bottom'),
             (90, ''): (90, 'right top'), (90, 'y'): (90, 'left top'),
             (180, ''): (0, 'right top'), (180, 'y'): (0, 'left top'),
             (270, ''): (90, 'left bottom'), (270, 'y'): (90, 'right bottom')}


def field_fix(ang, mir, just='left bottom'):
    """(stored angle, justify) that shows a symbol field horizontally with screen
    justification `just` ('left|right|center' + optional 'top|bottom')."""
    fa, fj = FIELD_FIX[(ang % 360, mir or '')]
    hflip = fj.split()[0] == 'right'
    vflip = fj.split()[1] == 'top'
    out = []
    for w in just.split():
        if w in ('left', 'right'):
            out.append(w if not hflip else ('right' if w == 'left' else 'left'))
        elif w in ('top', 'bottom'):
            out.append(w if not vflip else ('bottom' if w == 'top' else 'top'))
    return fa, ' '.join(out)


_ROT_SIDE = {'L': 'LBRT', 'B': 'BRTL', 'R': 'RTLB', 'T': 'TLBR'}


def placed_sides(lp, style, rot, mirror):
    out = set()
    for pin in style.get('pins') or lp['pins']:
        if pin['type'] == 'PWR':
            continue
        sd = pin['pos'][0]
        if mirror and sd in 'LR':
            sd = 'R' if sd == 'L' else 'L'
        out.add(_ROT_SIDE[sd][rot % 4])
    return out


def base_ref(p, ppp):
    """OrCAD stores 'IC1A' for device A of IC1; KiCad adds the unit letter itself."""
    r = p.ref
    if r and ppp > 1 and p.device >= 1 and r[-1:].upper() == chr(64 + p.device) and len(r) > 1:
        return r[:-1]
    return r


def shift_schematic(sch, dx, dy):
    """Move every placed object of a parsed schematic by (dx, dy)."""
    for p in sch.parts:
        p.x += dx
        p.y += dy
    sch.wires = [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in sch.wires]
    sch.buses = [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in sch.buses]
    sch.dashed = [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in sch.dashed]
    sch.junctions = [(a + dx, b + dy) for a, b in sch.junctions]
    for lst in (sch.ports, sch.labels, sch.entries, sch.powers, sch.texts, sch.sheets):
        for o in lst:
            o['x'] += dx
            o['y'] += dy


def size_letter(sch):
    s = sch.title.get('size', 0)
    return SIZE_LETTER[s] if isinstance(s, int) and 0 <= s < len(SIZE_LETTER) else 'A'


def drawing_boxes(sch, part_boxes=(), ts=None):
    """Bounding boxes (x1, y1, x2, y2) of everything drawn, in OrCAD units from OrCAD (0,0).
    ts: the sheet's Template Table column (text sizes, mils), for text widths."""
    ts = ts or default_templates()['A']

    bx = [(min(v[0], v[2]), min(v[1], v[3]), max(v[0], v[2]), max(v[1], v[3]))
          for v in sch.wires + sch.buses + sch.dashed]
    bx += [(x, y, x, y) for x, y in sch.junctions]
    for lst, row in ((sch.labels, 'Label'), (sch.texts, 'Comment Text')):
        for t in lst:
            sz = ts[row] * max(abs(t['size']), 1)
            w, h = CHAR_CELL * sz * len(t['text']), sz / 10
            if t['size'] >= 0:
                bx.append((t['x'], t['y'] - h, t['x'] + w, t['y']))
            else:
                # a label goes left of its line in KiCad, a text right of its point
                left = lst is sch.labels
                bx.append((t['x'] - h * left, t['y'], t['x'] + h * (not left), t['y'] + w))
    for pw in sch.powers:
        # the symbol (0.1") and its text: centred above or below it, or on its far side
        x, y, orient = pw['x'], pw['y'], (pw['type'] >> 2) & 3
        w, room = CHAR_CELL * ts['Power Text'] * len(pw['name']), LAYOUT_CELL * ts['Power Text'] * len(pw['name'])
        a = (x - room / 2, x - room / 2, x - 12 - room, x + 12)[orient]
        bx.append((min(a, x - 10), y - 20 if orient == 0 else y - 6, max(a + w, x + 10), y + 20 if orient == 1 else y + 6))
    for e in sch.entries:
        bx.append((e['x'] - 10, e['y'] - 10, e['x'] + 10, e['y'] + 10))
    for pt in sch.ports:
        w = max(pt.get('width', 0), CHAR_CELL * ts['Module Text'] * len(pt['name']))
        bx.append((pt['x'], pt['y'] - 5, pt['x'] + w + 20, pt['y'] + 5))
    for sh in sch.sheets:
        bx.append((sh['x'], sh['y'], sh['x'] + sh['w'], sh['y'] + sh['h']))
    bx += list(part_boxes)
    return bx




# ---------------------------------------------------------------- placement
# Bus entry: a 0.1" diagonal from (x,y) to (x+dx,y+dy); either end may be the bus side.
# Types 0/1 verified on 150+ entries in real designs; 2/3 from few samples.
# Type bit 0: direction (0: down-left, 1: up-left); bit 1: bus-to-bus diagonal (drawn as bus).
ENTRY_DIR = {0: (-10, 10), 1: (-10, -10), 2: (-10, 10), 3: (-10, -10)}


# Module port type byte: bits 6-7 = type (0x00 unspecified, 0x40 output, 0x80 input,
# 0xC0 bidirectional), bits 4-5 = style, which ends are pointed (0x10 left, 0x20 right,
# 0x30 both, 0x00 none). Verified with sample05 (all 16 combinations).
PORT_TYPE = {0x00: 'passive', 0x40: 'output', 0x80: 'input', 0xC0: 'bidirectional'}


def port_shape(t):
    return PORT_TYPE[t & 0xC0]


def port_length(pt):
    t = pt['type']
    return pt['width'] + (10 if t & 0x10 else 0) + (10 if t & 0x20 else 0)


def port_connection(pt, wire_ends):
    """X of the port's connection point. Ports are drawn left to right from (x, y) and
    connect at whichever end a wire reaches (the right end if neither or both)."""
    x0, y0, ln = pt['x'], pt['y'], port_length(pt)
    if (x0, y0) in wire_ends and (x0 + ln, y0) not in wire_ends:
        return x0
    return x0 + ln



def fix_bus_range(name):
    """OrCAD accepts NAME[0...5]; KiCad only NAME[0..5]."""
    return re.sub(r'\[(\d+)\.{3,}(\d+)\]', r'[\1..\2]', name)


def on_segment(pt, s):
    (x, y), (x1, y1, x2, y2) = pt, s
    return (x - x1) * (y2 - y1) == (y - y1) * (x2 - x1) and min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)


def split_segments(segs, pts):
    """Split horizontal/vertical/diagonal segments at points lying strictly inside them."""
    out = []
    for (x1, y1, x2, y2) in segs:
        inner = []
        for (x, y) in pts:
            if (x, y) in ((x1, y1), (x2, y2)):
                continue
            if (x - x1) * (y2 - y1) == (y - y1) * (x2 - x1) and min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2):
                inner.append((x, y))
        inner.sort(key=lambda p: abs(p[0] - x1) + abs(p[1] - y1))
        chain = [(x1, y1)] + inner + [(x2, y2)]
        out.extend((a[0], a[1], b[0], b[1]) for a, b in zip(chain, chain[1:]))
    return out



class Converter:
    """Converts one design. libs: a kiot.core.libraries.Libraries (or a list of loaded
    libraries, the first one first). grow: the window's question when a drawing doesn't fit
    its frame (kiot.schematic.paper.sheet_layout)."""

    def __init__(self, libs, warn=print, templates=None, standard='ansi', grow=None, font=KICAD_FONT):
        from kiot.core.libraries import Libraries, simple
        self.libs = libs if isinstance(libs, Libraries) else simple(libs)
        self.tt = templates or default_templates()
        self.standard = standard
        self.font = font
        self.grow = grow
        self.layouts = []
        self.log = []
        self.warn = lambda msg: (self.log.append(msg), warn(msg))
        self.where = ''
        self.on_sheet = None        # on_sheet(path): called as each sheet is converted
        self.used_symbols = {}          # symbol name -> its (symbol ...) for the project library
        self.sw = SymbolWriter()

    def pin_points(self, p, lp):
        """Sheet coordinates of a placed part's (visible) pin connection points."""
        W, H = lp['x'] * 10, lp['y'] * 10
        style = lp['convert'] if (p.convert and lp.get('convert') and lp['convert'].get('pins')) else lp
        pts = []
        for pin in style.get('pins') or lp['pins']:
            if pin['type'] == 'PWR':
                continue
            (tx, ty), _, _ = pin_geom(pin, W, H)
            tx, ty = transform(tx, ty, W, H, p.rot, p.mirror)
            pts.append((p.x + tx, p.y + ty))
        return pts

    def clean(self, sch, fname):
        """Fix things KiCad would misread, and log each fix."""
        seen, keep = set(), []
        for l in sch.labels:
            k = (l['x'], l['y'], l['text'])
            if k in seen:
                self.warn(f'{fname}: label {l["text"]!r} placed twice at ({l["x"] / 100:.2f}", '
                          f'{l["y"] / 100:.2f}"); duplicate removed')
                continue
            seen.add(k); keep.append(l)
        sch.labels = keep
        for kind, lst, key in (('label', sch.labels, 'text'), ('module port', sch.ports, 'name')):
            for o in lst:
                fixed = fix_bus_range(o[key])
                if fixed != o[key]:
                    self.warn(f'{fname}: {kind} {o[key]!r} renamed to {fixed!r} (KiCad bus range syntax)')
                    o[key] = fixed
        for sh in sch.sheets:
            for n in sh['nets']:
                fixed = fix_bus_range(n['name'])
                if fixed != n['name']:
                    self.warn(f'{fname}: sheet net {n["name"]!r} renamed to {fixed!r} (KiCad bus range syntax)')
                    n['name'] = fixed

    def pwr_points(self, p, lp):
        """Sheet coordinates of a placed part's invisible power pins (on the body edge)."""
        W, H = lp['x'] * 10, lp['y'] * 10
        style = lp['convert'] if (p.convert and lp.get('convert') and lp['convert'].get('pins')) else lp
        pts = []
        for pin in style.get('pins') or lp['pins']:
            if pin['type'] == 'PWR':
                (tx, ty), _, _ = pwr_geom(pin, W, H)
                tx, ty = transform(tx, ty, W, H, p.rot, p.mirror)
                pts.append((p.x + tx, p.y + ty))
        return pts

    def power_pin_clashes(self, p, lp, occupied, segs):
        """Indexes of power pins whose OrCAD position, in this placement, lands on a wire,
        bus, pin, junction, label or power object."""
        W, H = lp['x'] * 10, lp['y'] * 10
        out = set()
        for k, pin in enumerate(lp['pins']):
            if pin['type'] != 'PWR':
                continue
            (tx, ty), _, _ = pwr_geom(pin, W, H)
            tx, ty = transform(tx, ty, W, H, p.rot, p.mirror)
            pt = (p.x + tx, p.y + ty)
            if pt in occupied or any(on_segment(pt, w) for w in segs):
                out.add(k)
        return out

    def part_boxes(self, sch):
        """Body bounding boxes of the placed parts (OrCAD units)."""
        out = []
        for p in sch.parts:
            hit = self.find(p.libname)
            if hit:
                W, H = hit[1]['x'] * 10, hit[1]['y'] * 10
                cs = [transform(cx, cy, W, H, p.rot, p.mirror) for cx in (0, W) for cy in (0, H)]
                out.append((p.x + min(c[0] for c in cs), p.y + min(c[1] for c in cs),
                            p.x + max(c[0] for c in cs), p.y + max(c[1] for c in cs)))
        return out

    def measure(self, sch_path):
        """(size letter, drawing boxes) of one sheet, as convert() measures it (nothing logged,
        nothing written): to ask about every sheet that doesn't fit before converting."""
        sch = Schematic(sch_path)
        warn, self.warn = self.warn, (lambda m: None)
        try:
            self.clean(sch, os.path.basename(sch_path))
        finally:
            self.warn = warn
        L = size_letter(sch)
        return L, drawing_boxes(sch, self.part_boxes(sch), self.tt[L])

    def find(self, name):
        """(lib, part, name) of a placed part's library name, or None (Libraries.find)."""
        return self.libs.find(name, self.where)

    def convert(self, sch_path, out_dir, project=None, done=None, child=False, inst_path=None):
        if done is None:      # root sheet: reset per-project state
            done = set()
            self.page, self.pages, self.pwr, self.sheets_seen = 1, [], 0, []
            self.written = []
        if self.on_sheet:
            self.on_sheet(sch_path)
        sch = Schematic(sch_path)
        self.where = os.path.basename(sch_path).upper()
        self.clean(sch, os.path.basename(sch_path))
        base = os.path.splitext(os.path.basename(sch_path))[0].upper()
        L = size_letter(sch)
        ts = self.tt[L]
        lay = sheet_layout(L, drawing_boxes(sch, self.part_boxes(sch), ts), self.tt, self.standard,
                           self.grow, os.path.basename(sch_path).upper())
        lay['sheet'] = base
        for n in lay['notes']:
            self.warn(f'{base}: {n}')
        self.layouts.append(lay)
        # OrCAD's frame centred on the paper; coordinates keep matching OrCAD (one fixed offset)
        shift_schematic(sch, *lay['shift'])
        fz = lambda row: font(ts[row] * TEXT_MM)
        self.sw.pin_fonts = (font(ts['Pin Name'] * TEXT_MM), font(ts['Pin Number'] * TEXT_MM))
        self.sheets_seen.append(sch)
        project = project or base
        out_path = os.path.join(out_dir, base + '.kicad_sch')
        done.add(base)
        root_uuid = uid()
        inst_path = inst_path or '/' + root_uuid
        Y = lambda v: mm(v)
        body = []
        libsyms = {}
        missing = set()
        pin_pts = []
        # everything an invisible power pin could accidentally touch in KiCad
        occupied = set(sch.junctions) | {(l['x'], l['y']) for l in sch.labels} | {(pw['x'], pw['y']) for pw in sch.powers}
        for p in sch.parts:
            hit = self.find(p.libname)
            if hit:
                occupied |= set(self.pin_points(p, hit[1]))
        segs = sch.wires + sch.buses

        # parts
        noref = 0
        for p in sch.parts:
            hit = self.find(p.libname)
            if not hit:
                missing.add(p.libname)
                continue
            lib, lp, lname = hit
            sname = sym_name(p.libname)
            pin_pts.extend(self.pin_points(p, lp))
            pin_pts.extend(self.pwr_points(p, lp))   # wires touching them are split there too
            clash = set()   # hidden power pins are never displaced (they connect where they touch)
            if clash:
                self.warn(f'{base}: {p.ref or p.libname}: a wire or pin touches hidden power pin(s) '
                          f'{sorted(clash)}; using a symbol copy with those pins moved off-grid')
                # this placement has a wire/pin where an invisible OrCAD power pin sits:
                # use a variant of the symbol with those power pins parked off-grid
                sname = f'{sname}__PWR{"_".join(map(str, sorted(clash)))}'
            if sname not in libsyms:
                libsyms[sname] = self.sw.symbol(lp, p.libname, LIBNICK + ':', frozenset(clash), sname)
            if sname not in self.used_symbols:      # the design's project library
                self.used_symbols[sname] = self.sw.symbol(lp, p.libname, '', frozenset(clash), sname)
            W, H = lp['x'] * 10, lp['y'] * 10
            # KiCad instance position = where the symbol origin (body top-left before transform) lands
            ox, oy = transform(0, 0, W, H, p.rot, p.mirror)
            ang, mir = kicad_orient(p.rot, p.mirror)
            x, y = p.x + ox, p.y + oy
            ppp = 1 if lp['ppp'] == 'GRIDARRAY' else int(lp['ppp'])
            unit = p.device if ppp > 1 and p.device >= 1 else 1
            conv = 2 if (p.convert and lp.get('convert')) else 1
            ref = base_ref(p, ppp)
            hide_ref = ' hide' if (p.flags & 0x02) else ''
            if not ref:
                noref += 1
                ref = f'#{sname[:8]}{noref}'   # OrCAD part without reference (e.g. GND SIGNAL)
                hide_ref = ' hide'
            val = p.value or p.libname
            mirs = f' (mirror {mir})' if mir else ''
            bw, bh = (H, W) if p.rot % 2 else (W, H)
            st = lp['convert'] if (conv == 2 and lp['convert'].get('pins')) else lp
            (rdx, rdy), (vdx, vdy) = text_layout(placed_sides(lp, st, p.rot, p.mirror), bw, bh)
            rpos = (p.x + rdx + (p.rx or 0), p.y + rdy + (p.ry or 0))
            vpos = (p.x + vdx + (p.vx or 0), p.y + vdy + (p.vy or 0))
            hide_val = ' hide' if (p.flags & 0x04) else ''
            f6 = font(FONT6)
            fa, fj = FIELD_FIX[(ang % 360, mir or '')]
            props = [f'(property "Reference" {q(ref)} (at {mm(rpos[0])} {mm(rpos[1])} {fa}) (effects {fz("Part Reference")} (justify {fj}){hide_ref}))',
                     f'(property "Value" {q(val)} (at {mm(vpos[0])} {mm(vpos[1])} {fa}) (effects {fz("Part Value")} (justify {fj}){hide_val}))',
                     f'(property "Footprint" "" (at {mm(x)} {mm(y)} 0) (effects {f6} hide))',
                     f'(property "OrCAD_Part" {q(p.libname)} (at {mm(x)} {mm(y)} 0) (effects {f6} hide))']
            for k, (fx, fy, fs, vis) in enumerate(p.fields, start=1):
                if fs:
                    # part fields stack under the value, 0.1" per field slot
                    props.append(f'(property {q("Field%d" % k)} {q(fs)} (at {mm(p.x + vdx + fx)} {mm(p.y + vdy + 10 * k + fy)} {fa}) '
                                 f'(effects {fz("Part Field %d" % k) if k <= 8 else f6} (justify {fj}){"" if vis else " hide"}))')
            body.append(f'(symbol (lib_id {q(LIBNICK + ":" + sname)}) (at {mm(x)} {mm(y)} {ang}){mirs} (unit {unit}) (convert {conv})\n'
                        f'  (in_bom yes) (on_board yes) (dnp no) (uuid {uid()})\n  ' + '\n  '.join(props) +
                        f'\n  (instances (project {q(project)} (path {q(inst_path)} (reference {q(ref)}) (unit {unit}))))\n)')

        # power objects: text is never rotated; position measured from OrCAD plots
        for pw in sch.powers:
            self.pwr += 1
            pref = f'#PWR{self.pwr:03d}'
            style, orient = pw['type'] & 3, (pw['type'] >> 2) & 3
            sn, sym = power_symbol(pw['name'], style, orient)
            libsyms['power:' + sn] = sym
            ang = {0: 0, 1: 180, 2: 90, 3: 270}[orient]
            px, py = pw['x'], pw['y']
            # KiCad centres the name on the symbol, or starts (ends) it beside the symbol, so it is
            # right whatever the font. The heights are of the middle of the capitals.
            half = CAP * ts['Power Text'] / 2
            tx, ty, fa, just = {0: (px, py - 12 - half, 0, ''), 1: (px, py + 20 - half, 0, ''),
                                2: (px - 12, py, 90, 'left'), 3: (px + 12, py, 90, 'left')}[orient]
            body.append(f'(symbol (lib_id {q("power:" + sn)}) (at {mm(px)} {mm(py)} {ang}) (unit 1) (convert 1)\n'
                        f'  (in_bom yes) (on_board yes) (dnp no) (uuid {uid()})\n'
                        f'  (property "Reference" {q(pref)} (at {mm(px)} {mm(py)} 0) (effects {font(FONT8)} hide))\n'
                        f'  (property "Value" {q(pw["name"])} (at {mm(tx)} {mm(ty)} {fa}) (effects {fz("Power Text")}{f" (justify {just})" if just else ""}))\n'
                        f'  (instances (project {q(project)} (path {q(inst_path)} (reference {q(pref)}) (unit 1))))\n)')

        stroke = '(stroke (width 0) (type default))'
        wire_ends = {(v[0], v[1]) for v in sch.wires + sch.buses} | {(v[2], v[3]) for v in sch.wires + sch.buses}
        # OrCAD connects anything touching a wire anywhere along it; KiCad only at wire ends.
        # Split wires at every connection point that lies inside a segment (never at crossings).
        cpts = set(pin_pts) | set(sch.junctions)
        cpts |= {(w[0], w[1]) for w in sch.wires} | {(w[2], w[3]) for w in sch.wires}
        cpts |= {(pw['x'], pw['y']) for pw in sch.powers}     # labels connect mid-wire in KiCad too
        cpts |= {(e['x'], e['y']) for e in sch.entries}
        cpts |= {(e['x'] + ENTRY_DIR[e['type'] & 3][0], e['y'] + ENTRY_DIR[e['type'] & 3][1]) for e in sch.entries}
        cpts |= {(port_connection(pt, wire_ends), pt['y']) for pt in sch.ports}
        for (x1, y1, x2, y2) in split_segments(sch.wires, cpts):
            body.append(f'(wire (pts (xy {mm(x1)} {mm(y1)}) (xy {mm(x2)} {mm(y2)})) {stroke} (uuid {uid()}))')
        bpts = {(b[0], b[1]) for b in sch.buses} | {(b[2], b[3]) for b in sch.buses} | set(sch.junctions)
        bpts |= {(e['x'], e['y']) for e in sch.entries}
        bpts |= {(e['x'] + ENTRY_DIR[e['type'] & 3][0], e['y'] + ENTRY_DIR[e['type'] & 3][1]) for e in sch.entries}
        bus_diag = [(e['x'], e['y'], e['x'] + ENTRY_DIR[e['type'] & 3][0], e['y'] + ENTRY_DIR[e['type'] & 3][1])
                    for e in sch.entries if e['type'] & 2]
        for (x1, y1, x2, y2) in split_segments(sch.buses, bpts) + bus_diag:
            body.append(f'(bus (pts (xy {mm(x1)} {mm(y1)}) (xy {mm(x2)} {mm(y2)})) {stroke} (uuid {uid()}))')
        for e in sch.entries:
            if e['type'] & 2:
                continue
            sx, sy = ENTRY_DIR[e['type'] & 3]
            body.append(f'(bus_entry (at {mm(e["x"])} {mm(e["y"])}) (size {mm(sx)} {mm(sy)}) {stroke} (uuid {uid()}))')
        for (x, y) in sch.junctions:
            body.append(f'(junction (at {mm(x)} {mm(y)}) (diameter 0) (color 0 0 0 0) (uuid {uid()}))')
        for (x1, y1, x2, y2) in sch.dashed:
            body.append(f'(polyline (pts (xy {mm(x1)} {mm(y1)}) (xy {mm(x2)} {mm(y2)})) (stroke (width 0) (type dash)) (uuid {uid()}))')
        for l in sch.labels:
            # vertical: downwards from its point, as OrCAD's; KiCad turns the letters, OrCAD doesn't
            ang, just = (0, 'left bottom') if l['size'] >= 0 else (270, 'right bottom')
            body.append(f'(label {q(overbar(l["text"]))} (at {mm(l["x"])} {mm(l["y"])} {ang}) (fields_autoplaced) '
                        f'(effects {font(min(ts["Label"], MAX_MILS) * TEXT_MM * max(abs(l["size"]), 1))} (justify {just})) (uuid {uid()}))')
        for t in sch.texts:
            ang, just = (0, 'left bottom') if t['size'] >= 0 else (90, 'right top')
            body.append(f'(text {q(t["text"])} (at {mm(t["x"])} {mm(t["y"])} {ang}) '
                        f'(effects {font(ts["Comment Text"] * TEXT_MM * max(abs(t["size"]), 1))} (justify {just})) (uuid {uid()}))')
        for pt in sch.ports:
            x0, y0, ln, sh_ = pt['x'], pt['y'], port_length(pt), port_shape(pt['type'])
            cx = port_connection(pt, wire_ends)
            # KiCad label: angle 180 = connection on the right, body to the left; 0 = the reverse
            ang = 180 if cx > x0 else 0
            kind = 'hierarchical_label' if child else 'global_label'
            extra = '' if child else (f'\n  (property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {mm(cx)} {mm(y0)} 0) '
                                      f'(effects {font(FONT6)} hide))')
            body.append(f'({kind} {q(overbar(pt["name"]))} (shape {sh_}) (at {mm(cx)} {mm(y0)} {ang}) '
                        f'(fields_autoplaced) (effects {fz("Module Text")} (justify {"right" if ang == 180 else "left"})) (uuid {uid()}){extra})')
        for sh in sch.sheets:
            cname = os.path.splitext(os.path.basename(sh['file']))[0].upper()
            pins = []
            for n in sh['nets']:
                px = sh['x'] if n['side'] == 'L' else sh['x'] + sh['w']
                py = sh['y'] + n['y'] - 4
                typ = {0: 'passive', 1: 'output', 2: 'input', 3: 'bidirectional'}.get(n['type'], 'passive')
                pins.append(f'(pin {q(overbar(n["name"]))} {typ} (at {mm(px)} {mm(py)} {180 if n["side"] == "L" else 0}) '
                            f'(effects {fz("Sheet Net")} (justify {"left" if n["side"] == "L" else "right"})) (uuid {uid()}))')
            sheet_uuid = uid()
            self.page += 1
            page = self.page
            self.pages.append((inst_path + '/' + sheet_uuid, page))
            body.append(f'(sheet (at {mm(sh["x"])} {mm(sh["y"])}) (size {mm(sh["w"])} {mm(sh["h"])}) (fields_autoplaced)\n'
                        f'  {stroke} (fill (color 0 0 0 0.0000)) (uuid {sheet_uuid})\n'
                        f'  (property "Sheetname" {q(sh["name"])} (at {mm(sh["x"])} {mm(sh["y"] - 2)} 0) (effects {fz("Sheet Name")} (justify left bottom)))\n'
                        f'  (property "Sheetfile" {q(cname + ".kicad_sch")} (at {mm(sh["x"])} {mm(sh["y"] + sh["h"] + 5)} 0) (effects (font (size 1.27 1.27)) (justify left top) hide))\n  '
                        + '\n  '.join(pins) +
                        f'\n  (instances (project {q(project)} (path {q(inst_path)} (page {q(str(page))}))))\n)')
            cpath = os.path.join(os.path.dirname(sch_path), sh['file'])
            if not os.path.exists(cpath):
                # case-insensitive lookup
                for f in os.listdir(os.path.dirname(sch_path) or '.'):
                    if f.upper() == os.path.basename(sh['file']).upper():
                        cpath = os.path.join(os.path.dirname(sch_path), f)
            if cname not in done and os.path.exists(cpath):
                self.convert(cpath, out_dir, project, done, child=True, inst_path=inst_path + '/' + sheet_uuid)
            elif cname not in done:
                self.warn(f'{base}: sheet file {sh["file"]} not found')

        t = sch.title
        tb = [f'(title {q(t.get("title", ""))})', f'(date {q(t.get("date", ""))})', f'(rev {q(t.get("rev", ""))})',
              f'(company {q(t.get("org", ""))})']
        cm = [t.get('docno', '')] + [t.get(k, '') for k in ('addr1', 'addr2', 'addr3', 'addr4')] + [size_letter(sch)]
        for i, c in enumerate(cm, start=1):
            if c:
                tb.append(f'(comment {i} {q(c)})')
        doc = [f'(kicad_sch (version 20230121) (generator kiot)\n(uuid {root_uuid})\n'
               f'(paper {q(lay["paper"]) if lay["paper"] else f'"User" {mm(lay["pw"])} {mm(lay["ph"])}'})\n(title_block ' + ' '.join(tb) + ')\n(lib_symbols\n' +
               '\n'.join(libsyms.values()) + '\n)\n' + '\n'.join(body) +
               ('' if child else '\n(sheet_instances (path "/" (page "1")))') + '\n)\n']
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write(kicad9.to_kicad9(''.join(doc), self.font))
        self.written.append(out_path)
        for m in sorted(missing):
            self.warn(f'{base}: part {m!r} not found in the given libraries')
        return out_path, sch




def list_sheets(sch, depth=0, seen=None):
    """The design's sheets, root first, without converting: [(file name, size letter, depth,
    path or None when the file is missing)]."""
    seen = set() if seen is None else seen
    s = Schematic(sch)
    out = [(os.path.basename(sch).upper(), size_letter(s), depth, sch)]
    seen.add(os.path.basename(sch).upper())
    d = os.path.dirname(sch)
    names = {f.upper(): f for f in os.listdir(d or '.')}
    for sh in s.sheets:
        n = re.split(r'[\\/:]', sh['file'])[-1].upper()
        if n in seen:
            continue
        if n in names:
            out += list_sheets(os.path.join(d, names[n]), depth + 1, seen)
        else:
            seen.add(n)
            out.append((n, '?', depth + 1, None))
    return out


def placed_parts(sch_paths):
    """The parts placed on these sheets: {NAME: (library name as placed, [sheet file names],
    number of placements, {sheet: [references]})}, in order of first use."""
    out = {}
    for p in sch_paths:
        sheet = os.path.basename(p).upper()
        for part in Schematic(p).parts:
            name, sheets, n, refs = out.get(part.libname.upper(), (part.libname, [], 0, {}))
            if sheet not in sheets:
                sheets.append(sheet)
            refs.setdefault(sheet, []).append(part.ref or '?')
            out[part.libname.upper()] = (name, sheets, n + 1, refs)
    return out
