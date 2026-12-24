# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/templates.py -- OrCAD's worksheet Template Table and the paper standards

The .SCH stores only the size letter (A-E). The sizes belong to OrCAD's worksheet Template
Table (set with CONFIGSD), stored in ORCADSDT.OVL at offset 0x8B1: 27 rows x 5 columns (A..E)
of little-endian uint16, in mils. OrCAD plots the frame at worksheet - 2 x Border Width;
OrCAD (0,0) is the frame's top-left corner, moved down/right by the part of the frame size
that is not a whole 0.1" (A 11.0 x 7.55": 0.05" down), so the frame's bottom-right corner is
on the 0.1" grid. Plot text sizes are 0.75 x the table value (0.080" -> 1.524 mm).

Units: the table is in mils; the converter works in OrCAD units (0.01").
"""
import math
import os
import re
import struct

SIZE_LETTER = 'ABCDE'
TT_OFFSET = 0x8B1
TT_ROWS = ('Horizontal', 'Vertical', 'Pin to Pin', 'Pin Number', 'Pin Name', 'Part Reference',
           'Part Value', 'Part Field 1', 'Part Field 2', 'Part Field 3', 'Part Field 4',
           'Part Field 5', 'Part Field 6', 'Part Field 7', 'Part Field 8', 'Power Text',
           'Sheet Name', 'Sheet Net', 'Module Text', 'Label', 'Comment Text', 'Title Block',
           'Border Text', 'Border Width', 'Plot X Offset', 'Plot Y Offset', 'Roll Form Size')
# OrCAD's own defaults (ORCADSDT.OVL as installed): every text 0.060", border 0.1"
ORCAD_DEFAULT_SIZES = {'A': (9700, 7200), 'B': (15200, 9700), 'C': (20200, 15200),
                       'D': (32200, 20200), 'E': (42200, 32200)}

# Paper: size letter A..E -> ANSI A..E or ISO A4..A0 (landscape; OrCAD units = 0.01")
PAPERS = {'ansi': [('A', 1100, 850), ('B', 1700, 1100), ('C', 2200, 1700), ('D', 3400, 2200),
                   ('E', 4400, 3400)],
          'iso': [('A4', 297 / .254, 210 / .254), ('A3', 420 / .254, 297 / .254),
                  ('A2', 594 / .254, 420 / .254), ('A1', 841 / .254, 594 / .254),
                  ('A0', 1189 / .254, 841 / .254)]}
STANDARD_NAMES = {'ansi': 'ANSI A-E', 'iso': 'ISO A4-A0'}


def default_templates():
    """OrCAD's installed Template Table: {letter: {row name: mils}}."""
    out = {}
    for L, (w, h) in ORCAD_DEFAULT_SIZES.items():
        t = {r: 60 for r in TT_ROWS}
        t.update({'Horizontal': w, 'Vertical': h, 'Pin to Pin': 100, 'Border Width': 100,
                  'Plot X Offset': 0, 'Plot Y Offset': 0, 'Roll Form Size': 0})
        out[L] = t
    return out


def read_ovl(path):
    """Template Table of an ORCADSDT.OVL: {letter: {row name: mils}}. ValueError when the
    file holds no Template Table where OrCAD SDT III keeps it."""
    with open(path, 'rb') as f:
        d = f.read()
    try:
        v = struct.unpack_from('<%dH' % (5 * len(TT_ROWS)), d, TT_OFFSET)
    except struct.error:
        raise ValueError(f'{os.path.basename(path)}: too short for an ORCADSDT.OVL') from None
    out = {L: {r: v[i * 5 + k] for i, r in enumerate(TT_ROWS)} for k, L in enumerate(SIZE_LETTER)}
    for L, t in out.items():     # sanity check: CONFIGSD allows sizes up to 64 x 64"
        if not (1000 <= t['Horizontal'] <= 64000 and 1000 <= t['Vertical'] <= 64000
                and t['Border Width'] <= 2000 and 10 <= t['Label'] <= 1000):
            raise ValueError(f'{os.path.basename(path)}: no OrCAD SDT III Template Table at '
                             f'0x{TT_OFFSET:X}')
    return out


def parse_size(v):
    """'11.2 x 7.75' (inches) -> (11200, 7750) mils."""
    w, h = re.split(r'\s*[xX*]\s*', v.strip())
    w, h = round(float(w) * 1000), round(float(h) * 1000)
    if not (1000 <= w <= 64000 and 1000 <= h <= 64000):
        raise ValueError(f'{v!r}: a worksheet is 1 to 64 inches each way')
    return w, h


def format_size(wh):
    """(11200, 7750) mils -> '11.2 x 7.75'."""
    return f'{wh[0] / 1000:g} x {wh[1] / 1000:g}'


def table_for(ovl, sizes=None):
    """The Template Table in use: from the OVL (else OrCAD's installed defaults), with the
    worksheet sizes `sizes` ({letter: (w, h) mils}) override. Returns (table, description).
    FileNotFoundError / ValueError for an OVL that is missing or not one."""
    if ovl and not os.path.isfile(ovl):
        raise FileNotFoundError(f'ORCADSDT.OVL not found: {ovl}')
    tt = read_ovl(ovl) if ovl else default_templates()
    src = [f'Template Table: {os.path.basename(ovl) if ovl else "OrCAD installed defaults"}']
    for L, (w, h) in sorted((sizes or {}).items()):
        tt[L]['Horizontal'], tt[L]['Vertical'] = w, h
        src.append(f'worksheet {L} set to {w / 1000:g} x {h / 1000:g}"')
    return tt, '; '.join(src)


def frame_of(t):
    """(frame w, frame h, border) in OrCAD units for one Template Table column."""
    bw = t['Border Width'] / 10
    return t['Horizontal'] / 10 - 2 * bw, t['Vertical'] / 10 - 2 * bw, bw


def own_paper(L, standard):
    """(name, w, h) of the paper size letter L is printed on (OrCAD units)."""
    return PAPERS[standard][SIZE_LETTER.index(L)]


def page_for(L, ww, wh, standard):
    """The page for a worksheet ww x wh (OrCAD units) of size letter L: the letter's own paper
    of the standard when the worksheet fits on it, else that paper enlarged at its own
    width-to-height ratio just enough to hold the worksheet (a KiCad "User" page, sides on
    whole 0.01"). OrCAD's Border Width round the frame is then the smallest margin; a page
    never jumps to a larger standard size. Returns (name or None, w, h, scale)."""
    name, pw, ph = own_paper(L, standard)
    if ww <= pw + 1e-6 and wh <= ph + 1e-6:
        return name, pw, ph, 1.0
    s = max(ww / pw, wh / ph)
    return None, max(math.ceil(pw * s - 1e-6), math.ceil(ww - 1e-6)), \
        max(math.ceil(ph * s - 1e-6), math.ceil(wh - 1e-6)), s
