# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/schematic/converter.py -- One OrCAD SDT III design to a KiCad 9 project

run() converts a root schematic with its sub-sheets into <name>_KiCad next to it (or another
output folder):

  <NAME>.kicad_pro, <NAME>.kicad_sch (+ one .kicad_sch per sub-sheet)
  <NAME>.kicad_wks      OrCAD's frame and title block (kiot.schematic.drawing_sheet)
  <NAME>.kicad_sym      the project library: every symbol the design places, listed in the
                        folder's sym-lib-table under the nickname <NAME>
  <NAME>_conversion.log the report
  <NAME>_kiot.ini       the design's own settings, written by its first conversion

The placed symbols keep the lib_id "OrCAD:<name>" (a nickname no table lists) and each
.kicad_sch keeps its own copy of them, as KIUT does: linking them to the project library stays
the user's own step in KiCad, so "Update symbols from library" never changes a converted design
behind the user's back.
"""
import os

from kiot import LONG_NAME, VERSION
from kiot.core import fonts, kicad_project, settings as kset
from kiot.core.libraries import Libraries
from kiot.core.templates import table_for, PAPERS
from kiot.schematic import kicad9
from kiot.schematic.drawing_sheet import TB_ORG_FIELDS, write_worksheet
from kiot.core.job import Cancelled
from kiot.schematic.paper import fit_info
from kiot.schematic.sheets import Converter, list_sheets, placed_parts, size_letter


def layout_line(l, standard):
    page = (f'{standard.upper()} {l["paper"]}' if l['paper'] else
            f'{l["pw"] / 100:g} x {l["ph"] / 100:g}" (enlarged {standard.upper()} {l["own"]})')
    return (f'{l["sheet"]}: size {l["letter"]}, frame {l["fw"] / 100:g} x {l["fh"] / 100:g}"'
            f'{" (grown)" if l["grown"] else ""}, page {page}')


def run(sch, out_dir=None, cfg=None, ask=None, say=print, libraries=None, progress=None):
    """Convert one design (module doc) with settings cfg (kiot.core.settings; default: the ones
    a run uses). say gets each line of the report.

    ask: the window's questions, asked once each before anything is written (None: the
    command line's answers, logged). ask(kind, info) with kind
      'missing'  info: {'names': [part names no library holds]} -> True to go on
      'parts'    info: {'rows': Libraries.plan rows} -> {row index: library file name}
      'frames'   info: {'sheets': [paper.fit_info dicts]} -> {sheet: (w, h) or None (keep)}
    and may raise Cancelled or UseOvl. progress(step, steps, text), when given, follows the
    work: every sheet is checked, then converted (2 steps a sheet). Returns a dict: pro, log, out_dir, layouts, libraries,
    new_choices, design_ini."""
    cfg = kset.copy(cfg or kset.load(sch)[0])
    if cfg['standard'] not in PAPERS:
        raise ValueError(f"unknown paper standard {cfg['standard']!r} (ansi or iso)")
    tt, src = table_for(cfg['ovl'], cfg['sizes'])
    out_dir = out_dir or kset.default_out_dir(sch)
    report = []

    def tell(m):
        report.append(m)
        say(m)

    tell(f'{LONG_NAME} {VERSION}: {os.path.basename(sch)} -> {out_dir}')
    tell(f'{src}; paper {cfg["standard"].upper()}')
    font = fonts.usable(cfg['font'], tell)
    tell(f'Font: {font}')
    progress = progress or (lambda step, steps, text: None)
    progress(0, 0, 'Reading the libraries…')
    libs = libraries or Libraries.for_design(sch, cfg['library_folder'] or None, cfg['parts'], tell,
                                                  cfg.get('library_subfolders', False))
    if libraries is None:
        for line in libs.describe():
            tell(line)
    # the questions, all before converting
    sheet_paths = [p for _, _, _, p in list_sheets(sch) if p]
    missing, rows = libs.plan(placed_parts(sheet_paths))
    if missing:
        tell(f'WARNING {len(missing)} part{"s" if len(missing) != 1 else ""} found in no library: '
             + ', '.join(sorted(missing)))
        if ask and not ask('missing', {'names': sorted(missing)}):
            raise Cancelled()
    if ask and any(not r['choice'] for r in rows):     # earlier choices are not asked again
        answers = ask('parts', {'rows': rows}) or {}
        for i, lib in answers.items():
            libs.choose(rows[i]['names'], lib)
    conv = Converter(libs, warn=lambda m: tell(f'NOTE {m}'), templates=tt,
                     standard=cfg['standard'], font=font)
    unfit = []
    steps = 2 * len(sheet_paths)
    for k, p in enumerate(sheet_paths):
        progress(k, steps, f'Checking sheet {k + 1} of {len(sheet_paths)}: {os.path.basename(p).upper()}')
        L, boxes = conv.measure(p)
        info = fit_info(L, boxes, tt, cfg['standard'], os.path.basename(p).upper())
        if info:
            unfit.append(info)
    frames = {}
    if unfit and ask and cfg['when_too_small'] == 'ask':
        frames = ask('frames', {'sheets': unfit}) or {}
    conv.grow = lambda info: frames.get(info['sheet'], info['proposal'])
    os.makedirs(out_dir, exist_ok=True)
    seen = []

    def on_sheet(p):
        seen.append(p)
        k = min(len(seen), len(sheet_paths))
        progress(len(sheet_paths) + k - 1, steps,
                 f'Converting sheet {k} of {len(sheet_paths)}: {os.path.basename(p).upper()}')
    conv.on_sheet = on_sheet
    path, _ = conv.convert(sch, out_dir)
    progress(steps, steps, 'Writing the project…')
    for l in conv.layouts:
        tell(layout_line(l, cfg['standard']))
    used = lambda sh: tuple(k for k in ('title',) + TB_ORG_FIELDS if sh.title.get(k, '').strip())
    fields = used(conv.sheets_seen[0])
    for sh in conv.sheets_seen[1:]:
        if used(sh) != fields:
            tell(f'NOTE {os.path.basename(sh.path)}: uses other title/organisation/address fields '
                 f'than the root sheet; the title block follows the root sheet')
    base = os.path.splitext(os.path.basename(path))[0]
    wks = base + '.kicad_wks'
    write_worksheet(os.path.join(out_dir, wks), fields, conv.layouts,
                    tt[size_letter(conv.sheets_seen[0])]['Title Block'], font)
    pro = os.path.join(out_dir, base + '.kicad_pro')
    kicad9.write_project(pro, wks, [('/' + base, 1)] + conv.pages)
    # the project library: the symbols the design places
    if conv.used_symbols:
        sym = os.path.join(out_dir, base + '.kicad_sym')
        kicad9.write_symbol_library(sym, list(conv.used_symbols.values()), font)
        table, done, listed = kicad_project.update_lib_table(
            out_dir, 'sym', kicad_project.kicad_name(base), f'${{KIPRJMOD}}/{base}.kicad_sym',
            kicad_project.source_descr(f'the design {os.path.basename(sch)}'))
        tell(f'Project library: {base}.kicad_sym ({len(conv.used_symbols)} symbols), '
             f'sym-lib-table {done}' + (f' (library "{kicad_project.kicad_name(base)}")' if listed else ''))
    for lib_name, parts in sorted(libs.used.items()):
        tell(f'{len(parts)} part{"s" if len(parts) != 1 else ""} taken from {lib_name}')
    written = [os.path.basename(p) for p in conv.written]
    tell(f'Written: {", ".join(written)}, {wks}, {base}.kicad_pro')
    # the design's own settings
    dini = kset.design_file(sch, out_dir)
    if libs.new_choices or not os.path.isfile(dini):
        try:
            if not os.path.isfile(dini):
                own = kset.copy(cfg)
                own['parts'] = dict(libs.choices)
                if own['library_folder'] and os.path.normcase(os.path.abspath(own['library_folder'])) == \
                        os.path.normcase(os.path.dirname(os.path.abspath(sch))):
                    own['library_folder'] = ''
                kset.write(dini, own)
                tell(f"Settings saved: {os.path.basename(dini)} (the design's own, first conversion)")
            else:
                kset.update(dini, 'parts', libs.new_choices)
                tell(f"Settings saved: {os.path.basename(dini)} (library choices)")
        except OSError as e:
            tell(f'WARNING could not write {dini}: {e}')
    logp = os.path.join(out_dir, base + '_conversion.log')
    notes = sum(1 for m in report if m.startswith(('NOTE', 'WARNING')))
    tell(f'Log: {os.path.basename(logp)} ({notes} note{"s" if notes != 1 else ""})')
    with open(logp, 'w', encoding='utf-8') as f:
        f.write(''.join(m + '\n' for m in report))
    return {'pro': pro, 'log': logp, 'out_dir': out_dir, 'layouts': conv.layouts,
            'libraries': libs, 'new_choices': dict(libs.new_choices), 'design_ini': dini}
