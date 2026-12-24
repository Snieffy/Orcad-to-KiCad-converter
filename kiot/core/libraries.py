# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/libraries.py -- The OrCAD libraries a design's parts are taken from

A library is a compiled OrCAD .LIB or DECOMP's .SRC source of one (same parts). A design uses:

1. its own library: <name>.LIB next to the root schematic, else a <name>.SRC there that reads
   as a library (else the same in the library folder). Its parts always come first.
2. every library in the library folder (by default the schematic's own folder): the .LIB files,
   or the .SRC files when the folder holds no .LIB -- never both, as a .SRC is usually the source
   of a .LIB of the same parts. When the design's own library is a .SRC, the folder's .SRC files
   are used. A file that doesn't read as an OrCAD SDT III library is skipped, with a note.

A part the design's own library doesn't hold is looked up in the folder's libraries. When
several hold it and their symbols differ, the choice is the user's: the window shows a picker
with a drawing of each candidate (kiot.core.symbol_view) for all such parts at once, before
converting; the design remembers the answers
(its <name>_kiot.ini, [parts]); the command line takes the first library in alphabetical order
and says so. Identical copies are taken without asking. Prefix libraries (one part, several
prefixes: 00 -> 74LS00, 74HC00, ...) are matched as OrCAD does.
"""
import os

from kiot.core.orcadlib import Library, LibError
from kiot.core.srcparse import parse as parse_src

LIB, SRC = '.LIB', '.SRC'


class SrcLibrary:
    """A library read from an OrCAD .SRC source file (the same structure as orcadlib.Library)."""

    def __init__(self, path):
        d = parse_src(path)
        self.parts = d['parts']
        self.prefixes = [(a.strip("'"), '') for a in d['prefixes']]


def kind_of(path):
    return SRC if path.upper().endswith(SRC) else LIB


def load_library(path):
    """A .LIB or .SRC, read. Raises LibError, ValueError, OSError for a file that isn't one."""
    lib = SrcLibrary(path) if kind_of(path) == SRC else Library(path)
    if not lib.parts:
        raise LibError(f'{os.path.basename(path)}: holds no parts')
    lib.path = os.path.abspath(path)
    lib.name = os.path.basename(path)
    lib.lookup = {}
    for p in lib.parts:
        for n in p['names']:
            lib.lookup.setdefault(n.upper(), (lib, p, n))
    return lib


def try_load(path, notes):
    try:
        return load_library(path)
    except (LibError, ValueError, OSError, IndexError, KeyError) as e:
        notes.append(f'{os.path.basename(path)}: not read as an OrCAD SDT III library ({e}); skipped')
        return None
    except Exception as e:            # a damaged file: never stops a conversion
        notes.append(f'{os.path.basename(path)}: not read as an OrCAD SDT III library '
                     f'({type(e).__name__}); skipped')
        return None


def _files(folder, subfolders=False):
    """{NAME IN UPPER CASE: file name} of a folder; with subfolders, every file below it too,
    named by its path from the folder ('OLDLIB/DISCRETE.LIB')."""
    if not subfolders:
        try:
            return {f.upper(): f for f in os.listdir(folder)}
        except OSError:
            return {}
    out = {}
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        rel = os.path.relpath(root, folder)
        for f in files:
            r = f if rel == '.' else os.path.join(rel, f).replace(os.sep, '/')
            out[r.upper()] = r
    return out


def design_library(sch, folder=None, notes=None):
    """The design's own library: <name>.LIB, else a <name>.SRC that reads as a library; looked
    for next to the schematic, then in the library folder. Returns (path, library) or
    (None, None)."""
    notes = notes if notes is not None else []
    base = os.path.splitext(os.path.basename(sch))[0].upper()
    places = [os.path.dirname(os.path.abspath(sch))]
    if folder and os.path.abspath(folder) not in places:
        places.append(os.path.abspath(folder))
    for d in places:
        names = _files(d)
        for ext in (LIB, SRC):
            if base + ext in names:
                p = os.path.join(d, names[base + ext])
                lib = try_load(p, notes)
                if lib:
                    return p, lib
    return None, None


def folder_libraries(folder, kind=None, exclude=(), notes=None, subfolders=False):
    """The libraries of a library folder, in alphabetical order: its .LIB files, or its .SRC
    files when it holds no .LIB (kind forces one); with subfolders, those below it too, the
    folder's own first, each named by its path from the folder. Returns (kind, [library],
    number of files of the other kind left out)."""
    notes = notes if notes is not None else []
    names = _files(folder, subfolders)
    ex = {os.path.normcase(os.path.abspath(p)) for p in exclude if p}
    of = lambda ext: sorted(n for n in names if n.endswith(ext)
                            and os.path.normcase(os.path.abspath(os.path.join(folder, names[n]))) not in ex)
    if kind is None:
        kind = LIB if of(LIB) else SRC
    other = SRC if kind == LIB else LIB
    libs = []
    for n in sorted(of(kind), key=lambda n: ('/' in n, n.rpartition('/')[0], n)):
        lib = try_load(os.path.join(folder, names[n]), notes)
        if lib:
            lib.name = names[n] if '/' in n else lib.name
            libs.append(lib)
    return kind, libs, len(of(other))


def find_in(lib, name):
    """(lib, part, name) when lib holds the part `name` (or it as a prefix part), else None."""
    key = name.upper()
    if key in lib.lookup:
        return lib.lookup[key]
    for pre, _ in lib.prefixes:              # prefix libraries: 74LS00 -> 00
        if pre and key.startswith(pre.upper()) and key[len(pre):] in lib.lookup:
            return lib.lookup[key[len(pre):]]
    return None


def same_symbol(a, b):
    """Whether two library parts draw the same symbol (every field but the names)."""
    strip = lambda p: {k: v for k, v in p.items() if k != 'names'}
    return strip(a) == strip(b)


class Libraries:
    """The libraries of one design and the part lookup a conversion uses.

    choices: {PART NAME: library file name} remembered for this design.
    say: report lines. The window asks for every choice at once before converting (plan,
    choose); find() then uses the choices, else the first library (the command line)."""

    def __init__(self, own=None, libs=(), choices=None, say=None):
        self.own = own
        self.libs = list(libs)
        self.choices = {k.upper(): v for k, v in (choices or {}).items()}
        self.new_choices = {}
        self.say = say or (lambda m: None)
        self.cache = {}
        self.used = {}              # library name -> set of part names taken from it

    @classmethod
    def for_design(cls, sch, folder=None, choices=None, say=None, subfolders=False):
        """The libraries of a design (module doc). Report lines go to say."""
        say = say or (lambda m: None)
        notes = []
        folder = folder or os.path.dirname(os.path.abspath(sch))
        own_path, own = design_library(sch, folder, notes)
        kind = (SRC if own_path.upper().endswith(SRC) else LIB) if own_path else None
        kind, libs, other = folder_libraries(folder, kind, [own_path], notes, subfolders)
        for n in notes:
            say(f'NOTE {n}')
        self = cls(own, libs, choices, say)
        self.folder, self.kind, self.other, self.subfolders = folder, kind, other, subfolders
        return self

    def describe(self):
        """Lines for the log: which libraries are used. The library folder's files follow on
        lines of their own, 8 names in 14-character columns (DOS 8.3 names line up, 2 spaces apart)."""
        out = []
        if not self.own and not self.libs:
            out.append(f'WARNING No library found: no <name>.LIB or <name>.SRC next to the schematic, '
                       f'and no .LIB or .SRC in the library folder {self.folder}. Every part will be missing: '
                       f'choose a library folder.')
            return out
        out.append(f'Design library: {self.own.name}' if self.own else
                   'Design library: NOT FOUND (no <name>.LIB or <name>.SRC next to the schematic)')
        n = len(self.libs)
        other = 'other ' if self.own else ''
        out.append(f'Library folder: {self.folder}' + (' and its subfolders' if self.subfolders else '') + (
            f' ({n} {other}{self.kind[1:]} librar{"ies" if n != 1 else "y"}):' if n else
            f' (no {other}{self.kind[1:]} libraries)'))
        by_dir = {}
        for l in self.libs:
            d, _, n = l.name.rpartition('/')
            by_dir.setdefault(d, []).append(n)
        for d, names in by_dir.items():
            if d:
                out.append(f'   {d}/')
            ind = '      ' if d else '   '
            for i in range(0, len(names), 8):
                out.append(ind + ''.join(f'{x:<14}' for x in names[i:i + 8]).rstrip())
        if self.other:
            out.append(f'NOTE {self.other} {(SRC if self.kind == LIB else LIB)[1:]} file'
                       f'{"s" if self.other != 1 else ""} in the library folder not used: '
                       f'.LIB and .SRC libraries are never mixed')
        return out

    def all(self):
        return ([self.own] if self.own else []) + self.libs

    def groups_for(self, name):
        """The folder's libraries that hold `name` (not the design's own), as
        [[hit, [library names with this same symbol]]], one entry per different symbol."""
        groups = []
        for h in (find_in(l, name) for l in self.libs):
            if h:
                g = next((g for g in groups if same_symbol(g[0][1], h[1])), None)
                if g:
                    g[1].append(h[0].name)
                else:
                    groups.append([h, [h[0].name]])
        return groups

    def plan(self, placed):
        """Before converting: what the placed parts need. placed: {NAME: (library name as placed,
        [sheets], count)}. Returns (missing names, rows): rows are the parts several libraries
        hold with different symbols, one row per library part -- names that are aliases of one
        part in every library share a row -- as dicts: names, placed, sheets, groups (as
        groups_for), choice (the design's earlier choice, or None)."""
        missing, rows, by_sig = [], [], {}
        for key, (name, sheets, count, *more) in placed.items():
            refs = more[0] if more else {}
            if self.own and find_in(self.own, name):
                continue
            groups = self.groups_for(name)
            if not groups:
                missing.append(name)
                continue
            if len(groups) == 1:
                continue
            sig = tuple(id(find_in(l, name)[1]) if find_in(l, name) else None for l in self.libs)
            row = by_sig.get(sig)
            if row is None:
                kept = self.choices.get(key)
                held = {n.upper() for g in groups for n in g[1]}
                row = {'names': [], 'placed': 0, 'sheets': [], 'refs': {}, 'groups': groups,
                       'choice': kept if kept and kept.upper() in held else None}
                by_sig[sig] = row
                rows.append(row)
            row['names'].append(name)
            row['placed'] += count
            row['sheets'] += [s for s in sheets if s not in row['sheets']]
            for sh, rr in refs.items():
                row['refs'].setdefault(sh, []).extend(rr)
        return missing, rows

    def choose(self, names, library, new=True):
        """Use `library` (a file name) for these part names (the window's dialog, or a choice
        remembered)."""
        for n in names:
            self.choices[n.upper()] = library
            if new:
                self.new_choices[n.upper()] = library
            self.cache.pop(n.upper(), None)

    def find(self, name, where=''):
        """(lib, part, name as the library has it) for a placed part's library name, or None.
        The design's own library first; then the one library of the folder that holds it, or
        all of them with the same symbol; else the design's choice; else the first."""
        key = name.upper()
        if key in self.cache:
            return self.cache[key]
        hit = find_in(self.own, name) if self.own else None
        if not hit:
            groups = self.groups_for(name)
            if len(groups) == 1:
                hit = groups[0][0]
            elif groups:
                hit = self._chosen(key, name, groups)
        self.cache[key] = hit
        if hit:
            self.used.setdefault(hit[0].name, set()).add(key)
        return hit

    def _chosen(self, key, name, groups):
        label = lambda g: g[1][0] + (f' (same in {", ".join(g[1][1:])})' if len(g[1]) > 1 else '')
        kept = self.choices.get(key)
        if kept:
            for g in groups:
                if kept.upper() in (n.upper() for n in g[1]):
                    how = 'your choice, remembered for this design' if key in self.new_choices else \
                        "the design's choice"
                    self.say(f'{name}: taken from {kept} ({how}; {len(groups)} different symbols)')
                    return g[0]
            self.say(f'NOTE {name}: the library chosen for it before, {kept}, no longer holds it')
        c = groups[0][0]
        self.say(f'NOTE {name}: the libraries hold {len(groups)} different symbols of this name '
                 f'({"; ".join(label(g) for g in groups)}); took {c[0].name} (the first). '
                 f'The window lets you choose.')
        return c


def simple(libs):
    """A Libraries over given library objects or paths, the first one first (tools, tests)."""
    objs = [load_library(l) if isinstance(l, str) else l for l in libs]
    return Libraries(objs[0] if objs else None, objs[1:])
