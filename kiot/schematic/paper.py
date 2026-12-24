# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/schematic/paper.py -- Each sheet's frame and page

A sheet's size letter (A-E) gives OrCAD's worksheet from the Template Table; the frame is the
worksheet less OrCAD's Border Width on each side, and it is centred on the page. The rule:

- Frame: OrCAD's, unless the drawing reaches past it. Then it grows, never shrinks, at its own
  width-to-height ratio, in whole 0.1" steps (so its bottom-right corner stays on OrCAD's 0.1"
  grid), until the drawing fits with 0.05" clear.
- Page: the letter's own paper of the standard (ANSI A-E or ISO A4-A0) when the worksheet (the
  frame plus the border) fits on it. Otherwise that paper, enlarged at its own ratio just enough
  to hold the worksheet: a KiCad "User" page that prints on the real paper slightly reduced.
  A page never jumps to a larger standard size, and it only grows when it has to: the border is
  the smallest margin.

A frame that has to grow usually means the sheet was drawn with another Template Table than
the one in use (a modified ORCADSDT.OVL): the window's pop-up says so.
"""
import math

from kiot.core.templates import frame_of, own_paper, page_for


def floor5(v):
    return math.floor(v / 5 + 1e-9) * 5


def ratio_frame(fw, fh, w):
    """The frame of width at least w that keeps OrCAD's frame fw x fh ratio, both sides grown
    in whole 0.1" steps (the height rounded up). Returns (w, h), OrCAD units."""
    w = fw + max(0, math.ceil((w - fw) / 10 - 1e-9) * 10)
    h = fh + max(0, math.ceil((w * fh / fw - fh) / 10 - 1e-9) * 10)
    return w, h


def grow_frame(fw, fh, ex, ey):
    """The smallest frame, grown at its own width-to-height ratio in whole 0.1" steps, that
    holds a drawing reaching (ex, ey) with 0.05" clear. Returns (w, h), OrCAD units."""
    mw = fw + max(0, math.ceil((ex + 5 - fw) / 10) * 10)
    mh = fh + max(0, math.ceil((ey + 5 - fh) / 10) * 10)
    if mw / fw >= mh / fh:
        w, h = ratio_frame(fw, fh, mw)
    else:
        # the height decides: the smallest width whose ratio height holds mh
        w = mw
        while ratio_frame(fw, fh, w)[1] < mh:
            w += 10
        w, h = ratio_frame(fw, fh, w)
    return w, max(h, mh)


def fit_info(L, boxes, tt, standard, sheet=''):
    """Whether a sheet's drawing fits OrCAD's frame: None when it does, else the dict the
    window's question gets (sheet, letter, frame, reach, proposal, border, standard)."""
    fw, fh, bw = frame_of(tt[L])
    ox, oy = fw % 10, fh % 10
    ex = max([0] + [b[2] for b in boxes]) + ox
    ey = max([0] + [b[3] for b in boxes]) + oy
    if ex <= fw and ey <= fh:
        return None
    return {'sheet': sheet, 'letter': L, 'frame': (fw, fh), 'reach': (ex, ey),
            'proposal': grow_frame(fw, fh, ex, ey), 'border': bw, 'standard': standard}


def sheet_layout(L, boxes, tt, standard, grow=None, sheet=''):
    """Frame, origin and page for a sheet of size letter L whose drawing has the bounding boxes
    `boxes` (OrCAD units, from OrCAD (0,0)), by the module's rule. `grow`, when given, is asked
    first when the frame has to grow (the window's pop-up): it gets a dict describing the case
    and returns the frame (w, h) to use (never below the proposal; the height follows the
    width), or None to keep OrCAD's frame; it may raise Cancelled or UseOvl. Returns a dict,
    sizes in OrCAD units."""
    fw, fh, bw = frame_of(tt[L])
    ofw, ofh = fw, fh
    ox, oy = fw % 10, fh % 10            # OrCAD (0,0) inside the frame
    ex = max([0] + [b[2] for b in boxes]) + ox
    ey = max([0] + [b[3] for b in boxes]) + oy
    notes = []
    grown = False
    if ex > fw or ey > fh:
        nw, nh = grow_frame(fw, fh, ex, ey)
        choice = (nw, nh)
        if grow:
            choice = grow({'sheet': sheet, 'letter': L, 'frame': (fw, fh), 'reach': (ex, ey),
                           'proposal': (nw, nh), 'border': bw, 'standard': standard})
            if choice is not None:
                w, h = ratio_frame(fw, fh, max(nw, choice[0]))
                choice = (w, max(h, nh))
        was = f'drawing reaches past the OrCAD size {L} frame ({fw / 100:g} x {fh / 100:g}")'
        if choice is None:
            notes.append(f'{was}; frame kept as chosen')
        else:
            notes.append(f'{was}; frame enlarged to {choice[0] / 100:g} x {choice[1] / 100:g}" '
                         f'(same width-to-height ratio)')
            fw, fh = choice
            grown = True
    ww, wh = fw + 2 * bw, fh + 2 * bw     # worksheet
    name, pw, ph, scale = page_for(L, ww, wh, standard)
    own = own_paper(L, standard)[0]
    if name is None:
        notes.append(f'worksheet {ww / 100:g} x {wh / 100:g}" is larger than {standard.upper()} {own}; '
                     f'page enlarged at the {own} ratio to {pw / 100:g} x {ph / 100:g}" '
                     f'(prints on {own} at {100 / scale:.0f}%)')
    left, top = floor5((pw - fw) / 2), floor5((ph - fh) / 2)
    return {'letter': L, 'paper': name, 'own': own, 'pw': pw, 'ph': ph, 'fw': fw, 'fh': fh,
            'orcad_frame': (ofw, ofh), 'grown': grown, 'scale': scale, 'border': bw,
            'left': left, 'top': top, 'right': pw - fw - left, 'bottom': ph - fh - top,
            'shift': (left + ox, top + oy), 'notes': notes}


def preview(L, tt, standard, frame=None):
    """What a frame (default OrCAD's) of size letter L gives: (worksheet w, h, page name or
    None, page w, h, scale), OrCAD units (the pop-up and the sizes table)."""
    fw, fh, bw = frame_of(tt[L])
    if frame:
        fw, fh = frame
    ww, wh = fw + 2 * bw, fh + 2 * bw
    name, pw, ph, scale = page_for(L, ww, wh, standard)
    return ww, wh, name, pw, ph, scale
