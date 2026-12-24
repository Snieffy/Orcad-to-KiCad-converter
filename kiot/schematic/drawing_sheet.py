# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/schematic/drawing_sheet.py -- OrCAD's frame and title block as a KiCad drawing sheet
(<name>.kicad_wks)
"""
from kiot.core import fonts
from kiot.schematic.symbols import FONT_ASPECT, TEXT_MM, mm, q

# OrCAD's title block, measured from OrCAD PostScript plots (sample02/sample03), in OrCAD
# units from the frame's bottom-right corner (x to the left, y up). Fixed width 3.59";
# the organisation/address part (0.48") is only present when one of those fields is used.
TB_LINES = [(0, 11, 359, 11), (163, 0, 163, 11), (28, 11, 28, 41), (0, 41, 359, 41),
            (323, 41, 323, 11)]
# Title row (0.30"), only when the sheet title is non-blank (SHEET_A..E plots have none)
TB_TITLE_LINES = [(359, 71, 0, 71)]
TB_TITLE_TEXT = [('Title', 357, 61, 'left'), ('${TITLE}', 179.5, 47, 'center')]
TB_TEXT = [('Date:', 357, 2, 'left'), ('${ISSUE_DATE}', 304, 2, 'left'), ('Sheet', 161, 2, 'left'),
           ('${#}', 75, 2, 'right'), ('of', 65, 2, 'left'), ('${##}', 4, 2, 'right'),
           ('Size', 357, 32, 'left'), ('Document Number', 321, 32, 'left'), ('REV', 26, 32, 'left'),
           ('${COMMENT6}', 341, 17, 'center'), ('${COMMENT1}', 175.5, 17, 'center'), ('${REVISION}', 14, 17, 'center')]
TB_ORG_FIELDS = ('org', 'addr1', 'addr2', 'addr3', 'addr4')
TB_FIELD_VAR = {'org': '${COMPANY}', 'addr1': '${COMMENT2}', 'addr2': '${COMMENT3}',
                'addr3': '${COMMENT4}', 'addr4': '${COMMENT5}'}


def tb_layout(fields):
    """Rows of OrCAD's title block above the Size/Document row (top at 0.41"), as measured
    from the sample02/sample03 and SHEET_A..E plots: a Title row (0.30") if the title is
    non-blank, each non-blank address line 0.12" (Address 4 lowest), and the organisation
    row (0.24", text 0.08" up) which is always there, also when blank.
    Returns ([(field, text y)], title row?, box top)."""
    base = 71 if 'title' in fields else 41
    rows, y = [], base + 2
    for k in ('addr4', 'addr3', 'addr2', 'addr1'):
        if k in fields:
            rows.append((k, y))
            y += 12
    n = len(rows)
    if 'org' in fields:
        rows.append(('org', base + 8 + 12 * n))
    return rows, 'title' in fields, base + 24 + 12 * n


def write_worksheet(path, fields=(), layouts=(), tb_mils=80, font=fonts.KICAD_FONT):
    """KiCad drawing sheet reproducing OrCAD's frame and title block; `fields` = the
    non-blank organisation/address fields (each adds a row). The frame is the margins'
    inner rectangle: KiCad has one set of margins per project, so with sheets of several
    sizes each side takes the smallest margin (those sheets get a slightly larger frame)."""
    side = lambda k: mm(min([l[k] for l in layouts] or [40]))
    rows, title, top = tb_layout(set(fields))
    fs = tb_mils * TEXT_MM
    o = ['(kicad_wks (version 20231118) (generator "kiot") (generator_version "9.0")',
         f'(setup (textsize {fs:.3f} {fs:.3f}) (linewidth 0.15) (textlinewidth 0.15) '
         f'(left_margin {side("left")}) (right_margin {side("right")}) (top_margin {side("top")}) (bottom_margin {side("bottom")}))',
         '(rect (name "frame") (start 0 0 ltcorner) (end 0 0 rbcorner))']
    for x1, y1, x2, y2 in TB_LINES + (TB_TITLE_LINES if title else []) + [(0, top, 359, top), (359, top, 359, 0)]:
        o.append(f'(line (name "") (start {mm(x1)} {mm(y1)}) (end {mm(x2)} {mm(y2)}))')
    texts = TB_TEXT + (TB_TITLE_TEXT if title else []) + [(TB_FIELD_VAR[k], 179.5, y, 'center') for k, y in rows]
    for t, x, y, j in texts:
        o.append(f'(tbtext {q(t)} (name "") (pos {mm(x)} {mm(y)}) (font {fonts.face(font)}(size {fs * FONT_ASPECT:.3f} {fs:.3f})) '
                 f'(justify {j} bottom))')
    o.append(')')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(o) + '\n')


# ERC rule severities written to the project: KIUT's set (kiuc_writer.py _ERC_RULE_SEVERITIES,
