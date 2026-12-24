# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""KIOT on the command line (python kiot.py, see --help).

A schematic (.SCH, the root sheet) converts to a KiCad 9 project in <name>_KiCad next to it; a
library (.LIB or .SRC) converts on its own into KIOT's library folder (Documents/KIOT/Symbols,
or KIOT_LIBRARY_FOLDER, or kiot.ini's [folders] libraries). Settings: the design's own
(<name>_KiCad/<name>_kiot.ini), else kiot.ini, else kiot_defaults.ini; --settings forces one.
--paper, --ovl, --sheet-size and --font change them for this run only. A drawing that doesn't fit its
frame grows it (the window asks first); when libraries hold different symbols of one name, the
design's earlier choice is used, else the first library in alphabetical order (the window lets
you pick).
"""
import argparse
import os
import sys

from kiot import LONG_NAME, SCOPE, VERSION
from kiot.core import fonts, settings as kset
from kiot.core.templates import parse_size, table_for


def parser():
    ap = argparse.ArgumentParser(
        prog='kiot.py', description=f'{LONG_NAME} {VERSION}: {SCOPE} to KiCad 9.',
        epilog=__doc__.split('\n\n', 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='+', metavar='FILE',
                    help='an OrCAD schematic (.SCH, the root sheet) or library (.LIB, .SRC)')
    ap.add_argument('-o', '--out', metavar='FOLDER',
                    help='output folder (default: <name>_KiCad next to the schematic; for a library '
                         "KIOT's library folder, Symbols)")
    ap.add_argument('--libraries', metavar='FOLDER',
                    help="the folder whose libraries a design's parts are taken from (default: the "
                         "design's setting, else the schematic's own folder)")
    ap.add_argument('--subfolders', action='store_true',
                    help="search the library folder's subfolders too (default: the design's setting)")
    ap.add_argument('--settings', choices=kset.SOURCES,
                    help="which settings to use: the design's own, kiot.ini or the defaults "
                         "(default: the first of these that is there)")
    ap.add_argument('--paper', choices=kset.STANDARDS,
                    help='paper for size letters A-E: ANSI A-E or ISO A4-A0, for this run')
    ap.add_argument('--ovl', metavar='ORCADSDT.OVL',
                    help="read the worksheet sizes from this ORCADSDT.OVL, for this run ('' = "
                         "OrCAD's installed sizes)")
    ap.add_argument('--sheet-size', action='append', default=[], metavar='L=WxH',
                    help='worksheet size of letter L in inches, e.g. A=11.2x7.75, for this run (repeatable)')
    ap.add_argument('--font', metavar='NAME',
                    help='font of the converted texts, for this run: "KiCad Font", "Ulticap Stroke" or any '
                         'installed font')
    ap.add_argument('--yes', action='store_true',
                    help='replace a library already in the library folder without asking')
    ap.add_argument('-q', '--quiet', action='store_true', help='only warnings and errors')
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    say = (lambda m: m.startswith(('WARNING', 'ERROR')) and print(m)) if a.quiet else print
    sizes = {}
    for v in a.sheet_size:
        try:
            L, wh = v.split('=', 1)
            sizes[L.strip().upper()] = parse_size(wh)
        except ValueError:
            sys.exit(f'--sheet-size {v}: give it as A=11.2x7.75')
    status = 0
    for f in a.files:
        if not os.path.isfile(f):
            print(f'ERROR {f}: not found')
            status = 1
            continue
        ext = os.path.splitext(f)[1].upper()
        try:
            if ext in ('.LIB', '.SRC'):
                from kiot.schematic.library import convert_library

                def replace(target, was):
                    if a.yes:
                        return True
                    if not sys.stdin.isatty():
                        return False
                    ans = input(f'{os.path.basename(target)} is already there'
                                + (f' (converted from {was})' if was else '')
                                + '. Replace it? [y = yes, a = all, N = no] ').strip().lower()
                    if ans in ('a', 'all'):
                        a.yes = True
                    return ans in ('y', 'yes', 'a', 'all')
                font = kset.load(None, None if a.settings == 'design' else a.settings)[0]['font']
                convert_library(f, a.out, replace, say, fonts.usable(a.font or font, print))
            else:
                from kiot.schematic.converter import run
                notes = []
                cfg, src = kset.load(f, a.settings, a.out, notes)
                for n in notes:
                    say(f'NOTE {n}')
                say(f'Settings: {kset.SOURCE_NAMES[src]}')
                if a.paper:
                    cfg['standard'] = a.paper
                if a.ovl is not None:
                    cfg['ovl'] = os.path.abspath(a.ovl) if a.ovl else ''
                cfg['sizes'].update(sizes)
                if a.font:
                    cfg['font'] = fonts.clean(a.font)
                if a.libraries:
                    cfg['library_folder'] = os.path.abspath(a.libraries)
                if a.subfolders:
                    cfg['library_subfolders'] = True
                table_for(cfg['ovl'], cfg['sizes'])         # a missing or wrong OVL: stop here
                run(os.path.abspath(f), a.out, cfg, say=say)
        except (OSError, ValueError) as e:
            print(f'ERROR {os.path.basename(f)}: {e}')
            status = 1
    return status


if __name__ == '__main__':
    sys.exit(main())
