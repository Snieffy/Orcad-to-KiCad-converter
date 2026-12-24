# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/colours.py -- What each kind of object is drawn in

OrCAD gives every drawing item a colour of the 16-colour EGA palette (CONFIGSD's Color table).
item_colours() takes them from the design's ORCADSDT.OVL when there is one, else OrCAD's
installed ones. SCREEN has the palette for the dark background, PAPER the same colours darkened
to be legible on white (the white background, the SVG and PDF exports).
"""
import os

# FILEFORMAT_ORCAD_OVL.md, section 5: 32 colour bytes at 0x82A, by item number
COLOUR_OFFSET = 0x82A
OVL_SIZE = 27776            # V3.20's file; another version keeps its settings elsewhere
ITEMS = {'body': 0, 'number': 1, 'name': 2, 'ref': 3, 'value': 4, 'field1': 5, 'field2': 6, 'field3': 7,
         'field4': 8, 'field5': 9, 'field6': 10, 'field7': 11, 'field8': 12, 'wire': 13, 'bus': 14,
         'junction': 15, 'power': 16, 'powertext': 17, 'sheet': 18, 'sheetname': 19, 'sheetnet': 20,
         'port': 21, 'porttext': 22, 'label': 23, 'text': 24, 'dashed': 25, 'title': 26, 'titletext': 27,
         'grid': 29}
INSTALLED = {'body': 4, 'number': 2, 'name': 6, 'ref': 8, 'value': 8, 'field1': 8, 'field2': 8, 'field3': 8,
             'field4': 8, 'field5': 8, 'field6': 8, 'field7': 8, 'field8': 8, 'wire': 6, 'bus': 1, 'junction': 2,
             'power': 4, 'powertext': 8, 'sheet': 3, 'sheetname': 13, 'sheetnet': 10, 'port': 8, 'porttext': 4,
             'label': 8, 'text': 9, 'dashed': 9, 'title': 4, 'titletext': 8, 'grid': 7}
# OrCAD's numbering: 7 = dark gray, 8 = light gray. Blue and dark gray a little lighter than
# EGA's, which hardly show on the viewer's background; black objects are drawn dark gray.
SCREEN = ('#5a5a5a', '#2a2aff', '#00aa00', '#00aaaa', '#aa0000', '#aa00aa', '#aa5500', '#6a6a6a',
          '#aaaaaa', '#5555ff', '#55ff55', '#55ffff', '#ff5555', '#ff55ff', '#ffff55', '#ffffff')
PAPER = ('#000000', '#00008b', '#006400', '#006666', '#8b0000', '#800080', '#7a3d00', '#555555',
         '#303030', '#2020c0', '#007700', '#007777', '#c02020', '#a000a0', '#6b6000', '#000000')
BACKGROUND = {'dark': '#1e1e1e', 'light': '#ffffff'}
GRID = {'dark': '#2c2c34', 'light': '#dcdce4'}
# the viewer's own marks, not OrCAD's
EXTRA = {'dark': {'hidden': '#c8c8c8', 'pwrpin': '#d67b20', 'pinend': '#22b2e1', 'missing': '#ff4444',
                  'caption': '#cccccc', 'net': '#ffd75a', 'nettext': '#ffffff', 'net2': '#ff6ac1', 'select': '#22b2e1',
                  'origin': '#7d93a8', 'relative': '#ffd700'},
         'light': {'hidden': '#606060', 'pwrpin': '#b05a00', 'pinend': '#0077aa', 'missing': '#d00000',
                   'caption': '#303030', 'net': '#e07800', 'nettext': '#000000', 'net2': '#c0007a', 'select': '#0077aa',
                   'origin': '#7d93a8', 'relative': '#b07a00'}}


def read_ovl_colours(path):
    """{item: palette number} of an ORCADSDT.OVL, or None when it isn't V3.20's file or its
    colour table can't be right."""
    try:
        if os.path.getsize(path) != OVL_SIZE:
            return None
        with open(path, 'rb') as f:
            f.seek(COLOUR_OFFSET)
            d = f.read(32)
    except OSError:
        return None
    if len(d) < 32 or any(b > 15 for b in d):
        return None
    return {k: d[i] for k, i in ITEMS.items()}


def item_colours(ovl=None):
    """({item: palette number}, where they come from)."""
    c = read_ovl_colours(ovl) if ovl else None
    return (c, os.path.basename(ovl)) if c else (dict(INSTALLED), "OrCAD's installed colours")


def palette(items, theme, mono=False):
    """{item: '#rrggbb'} on a 'dark' or 'light' background; mono: all black."""
    table = SCREEN if theme == 'dark' else PAPER
    out = {k: table[n] for k, n in items.items()}
    out.update(EXTRA[theme])
    if mono:
        out = {k: '#000000' for k in out}
    out['grid'] = GRID[theme]
    out['background'] = BACKGROUND[theme]
    return out
