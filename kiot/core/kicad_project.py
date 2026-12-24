# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/kicad_project.py -- KiCad library tables (taken over from KIUT)

- kicad_name: a design or library name as a KiCad library nickname;
- lib_table / update_lib_table: an entry added to or replaced in a folder's sym-lib-table,
  every other entry kept, a file that isn't such a table left alone; lib_source: the file an
  entry was converted from, as its description records it.
"""
import re
from pathlib import Path
from typing import Optional, Tuple

SYM_LIB_TABLE = 'sym-lib-table'

# What a nickname can't hold (it names files): KiCad's item separator ':', path separators,
# what Windows file names refuse, and $ % (they start a variable in KiCad's paths, shells and
# batch files; KiCad's development code refuses them in file names). As KIUT's kicad_name.
_ILLEGAL = re.compile(r'[\\/:*?"<>|$%\x00-\x1f]')


def kicad_name(name: str) -> str:
    """A design or library name as a KiCad library nickname: every character KiCad or a file
    name refuses becomes '_'."""
    return _ILLEGAL.sub('_', name) or '_'


# A table's kind: its file name, its first token, and what it lists.
_TABLES = {
    'sym': (SYM_LIB_TABLE, 'sym_lib_table', 'symbol'),
}

SOURCE_PREFIX = 'Converted by KIOT from '
def source_descr(source) -> str:
    """A table entry's description naming the file a library was converted
    from (forward slashes, no quotes: a KiCad string)."""
    return f'{SOURCE_PREFIX}{str(source).replace(chr(92), "/").replace(chr(34), "")}'


def lib_source(folder, kind: str, nickname: str) -> Optional[str]:
    """The file the library nickname in folder's table of this kind was
    converted from, as its entry's description records it; None when the
    table, the entry or the record isn't there."""
    try:
        text = (Path(folder) / _TABLES[kind][0]).read_text(encoding='utf-8')
    except OSError:
        return None
    m = re.search(r'\(name "' + re.escape(nickname) + r'"\).*?\(descr "' + re.escape(SOURCE_PREFIX)
                  + r'([^"]*)"\)', text)
    return m.group(1) if m else None


def lib_table(kind: str, existing: Optional[str], nickname: str, uri: str,
              descr: str) -> Tuple[Optional[str], str]:
    """A library table (kind 'sym', 'fp' or 'dbl') with the entry nickname -> uri
    added or replaced, every other entry kept. Returns (text, what was
    done); text is None when an existing file is not a table of this kind,
    or not laid out as KiCad writes it: it is then left alone."""
    _, token, what = _TABLES[kind]
    entry = (f'\t(lib (name "{nickname}")(type "KiCad")(uri "{uri}")(options "")'
             f'(descr "{descr}"))')
    if existing is None or not existing.strip():
        return f'({token}\n\t(version 7)\n{entry}\n)\n', 'created'
    if not existing.lstrip().startswith(f'({token}'):
        return None, f'not a {what} library table: left unchanged'
    lines = existing.rstrip('\n').split('\n')
    mine = [i for i, ln in enumerate(lines) if f'(name "{nickname}")' in ln]
    if mine:
        if lines[mine[0]].strip() == entry.strip():
            return existing, 'unchanged'
        lines[mine[0]] = entry
        return '\n'.join(lines) + '\n', 'updated'
    closing = [i for i, ln in enumerate(lines) if ln.strip() == ')']
    if not closing:                                 # KiCad closes the table on a line of its own
        return None, 'not laid out as KiCad writes it: left unchanged'
    lines.insert(closing[-1], entry)
    return '\n'.join(lines) + '\n', 'updated'


def update_lib_table(folder, kind: str, nickname: str, uri: str,
                     descr: str) -> Tuple[Path, str, bool]:
    """List nickname -> uri in folder's table of this kind (lib_table),
    written only when it changes. Returns (the table's path, what was done,
    whether the table lists the library)."""
    table = Path(folder) / _TABLES[kind][0]
    try:
        existing = table.read_text(encoding='utf-8')
    except OSError:
        existing = None
    text, done = lib_table(kind, existing, nickname, uri, descr)
    if text is not None and text != existing:
        table.write_text(text, encoding='utf-8')
    return table, done, text is not None


