# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/schematic/library.py -- An OrCAD library converted on its own (as KIUT's library-only
conversion)

A .LIB, or DECOMP's .SRC source of one, becomes <name>.kicad_sym with its report <name>.log in
KIOT's library folder, Symbols (kiot.core.folders: by default Documents/KIOT/Symbols), listed in
that folder's one sym-lib-table under the nickname <name>; every other entry of the table is
kept. A library of the same name that is already there is only replaced after asking. Every
part becomes one symbol per name (an alias is a symbol of its own); a prefix library's parts
keep their base names (00, not 74LS00), and the log lists the prefixes. The original files are
never written.
"""
import os

from kiot import LONG_NAME, VERSION
from kiot.core import folders, fonts, kicad_project
from kiot.core.libraries import LIB, SRC, folder_libraries, load_library
from kiot.schematic import kicad9


def library_name(path):
    """The name a library is converted under: its file name without extension."""
    return os.path.splitext(os.path.basename(path))[0]


def planned(path, out_folder=None):
    """The .kicad_sym a library conversion writes."""
    return os.path.join(out_folder or folders.symbols_folder(), library_name(path) + '.kicad_sym')


def convert_library(path, out_folder=None, replace=None, say=print, font=fonts.KICAD_FONT):
    """Convert one library (module doc). replace(existing .kicad_sym, the file it was converted
    from or None) -> bool is asked when the library is already there; None: not replaced.
    Returns the .kicad_sym written, or None."""
    steps = convert_steps(path, out_folder, replace, say, font=font)
    while True:
        try:
            next(steps)
        except StopIteration as e:
            return e.value


def convert_steps(path, out_folder=None, replace=None, say=print, counts=None, font=fonts.KICAD_FONT):
    """convert_library() in small steps, for a window that stays live: a generator that yields
    (parts done, parts) after each part and returns what convert_library returns. The report's
    lines are said as they come. counts, a dict, gets the parts and symbols written added to
    its 'parts' and 'symbols'. font: the texts'; whether it is installed is the caller's to check."""
    out_folder = out_folder or folders.symbols_folder()
    if not folders.writable(out_folder):
        raise PermissionError(folders.READ_ONLY.format(folder=out_folder))
    name = library_name(path)
    nick = kicad_project.kicad_name(name)
    target = os.path.join(out_folder, name + '.kicad_sym')
    report = []

    def tell(m):
        report.append(m)
        say(m)
    tell(f'{LONG_NAME} {VERSION}: {os.path.basename(path)} -> {target}')
    lib = load_library(path)
    if os.path.exists(target):
        was = kicad_project.lib_source(out_folder, 'sym', nick)
        if not (replace and replace(target, was)):
            say(f'NOTE {name}.kicad_sym is already in {out_folder}' +
                (f' (from {was})' if was else '') + '; not replaced')
            return None
    os.makedirs(out_folder, exist_ok=True)
    syms = []
    yield 0, len(lib.parts)
    for done, got in enumerate(kicad9.library_symbol_steps(lib), start=1):
        syms.extend(got)
        yield done, len(lib.parts)
    kicad9.write_symbol_library(target, [s for _, _, s in syms], font)
    tell(f'{len(lib.parts)} parts, {len(syms)} symbols (an alias is a symbol of its own)')
    if counts is not None:
        counts['parts'] = counts.get('parts', 0) + len(lib.parts)
        counts['symbols'] = counts.get('symbols', 0) + len(syms)
    if lib.prefixes:
        tell('Prefix library: the parts keep their base names; prefixes ' +
             ', '.join(p for p, _ in lib.prefixes if p))
    for n, k, _ in syms:
        if n != k:
            tell(f'{n} written as {k} (a character KiCad refuses, or a name taken)')
    table, done, listed = kicad_project.update_lib_table(
        out_folder, 'sym', nick, f'${{KIPRJMOD}}/{name}.kicad_sym', kicad_project.source_descr(path))
    tell(f'Symbol library table: {table} {done}' + (f' (library "{nick}")' if listed else ''))
    with open(os.path.join(out_folder, name + '.log'), 'w', encoding='utf-8') as f:
        f.write(''.join(m + '\n' for m in report))
    return target


def folder_files(folder):
    """The libraries of a folder a "convert every library" run takes: its .LIB files, or its
    .SRC files when it holds none (never both). Returns (kind, [path], [notes])."""
    notes = []
    kind, libs, other = folder_libraries(folder, None, (), notes)
    if other:
        notes.append(f'{other} {(SRC if kind == LIB else LIB)[1:]} file{"s" if other != 1 else ""} '
                     f'left out: .LIB and .SRC libraries are never mixed')
    return kind, [l.path for l in libs], notes
