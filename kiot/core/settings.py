# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/settings.py -- KIOT's conversion settings: what they are, where they are kept, which
ones a run uses (as KIUT keeps its own)

- kiot_defaults.ini, next to kiot.py: the default settings (comes with KIOT; edit it to change
  them). Without it, or for a value it can't give, the built-in ones.
- kiot.ini, next to kiot.py: the current settings, the last used (written by the KIOT window;
  it also keeps the window's own [window] section and [folders] libraries).
- <name>_KiCad/<name>_kiot.ini: the design's own copy, written by its first conversion. It
  also remembers the design's choices: worksheet sizes set from the pop-up, and which library
  a part is taken from when several libraries hold different symbols of that name ([parts]).

A run uses, without --settings, the design's copy, else kiot.ini, else the defaults;
--settings design|kiot|default forces one. Every setting is explained in docs/SETTINGS.md.

The settings, as a dict:
  standard        'ansi' | 'iso'   paper for size letters A-E (ANSI A-E, ISO A4-A0)
  ovl             path of ORCADSDT.OVL ('' = OrCAD's installed Template Table)
  when_too_small  'ask' | 'grow'   the window's pop-up when a drawing reaches past its frame
  font            the font of the converted texts: 'KiCad Font' or an installed font's name
  sizes           {letter: (w, h)} worksheet sizes in mils that override the Template Table
  library_folder  the folder whose libraries a design's parts are taken from ('' = the
                  schematic's own folder)
  library_subfolders  True: the library folder's subfolders are searched too
  parts           {PART NAME: library file name} picked when libraries disagree
"""
import configparser
import os

from kiot import APP_DIR
from kiot.core.fonts import KICAD_FONT, clean
from kiot.core.templates import SIZE_LETTER, format_size, parse_size

SETTINGS_FILE = str(APP_DIR / 'kiot.ini')
DEFAULTS_FILE = str(APP_DIR / 'kiot_defaults.ini')
SOURCES = ('design', 'kiot', 'default')
SOURCE_NAMES = {'design': "the design's own", 'kiot': 'the current (kiot.ini)',
                'default': 'the default'}
HEADER = '; KIOT settings -- every setting is explained in docs/SETTINGS.md\n'
YES = ('1', 'yes', 'true', 'on')
STANDARDS = ('ansi', 'iso')
WHEN = ('ask', 'grow')
BUILTIN = {'standard': 'ansi', 'ovl': '', 'when_too_small': 'ask', 'font': KICAD_FONT, 'sizes': {},
           'library_folder': '', 'library_subfolders': False, 'parts': {}}
KICAD_FOLDER_SUFFIX = '_KiCad'


def copy(cfg):
    """A copy of settings cfg that shares no dict with it."""
    out = dict(cfg)
    out['sizes'] = dict(cfg.get('sizes') or {})
    out['parts'] = dict(cfg.get('parts') or {})
    return out


def design_name(sch):
    """A design's name: its root schematic's file name without extension, upper case (as
    OrCAD's own file names)."""
    return os.path.splitext(os.path.basename(sch))[0].upper()


def default_out_dir(sch):
    """Where a design's KiCad files go: <name>_KiCad next to the root schematic (as KIUT)."""
    return os.path.join(os.path.dirname(os.path.abspath(sch)), design_name(sch) + KICAD_FOLDER_SUFFIX)


def design_file(sch, out_dir=None):
    """The design's own settings file: <output folder>/<name>_kiot.ini."""
    return os.path.join(out_dir or default_out_dir(sch), design_name(sch) + '_kiot.ini')


def _parser():
    c = configparser.ConfigParser(interpolation=None)
    c.optionxform = str            # keep the keys' case ([parts] names)
    return c


def read(path, base=None, notes=None):
    """The settings one file holds, over `base` (default: the built-in ones); None when there
    is no such file. A value that can't be read keeps base's, with a note."""
    if not path or not os.path.isfile(path):
        return None
    notes = notes if notes is not None else []
    out = copy(base or BUILTIN)
    c = _parser()
    try:
        c.read(path, encoding='utf-8')
    except (OSError, configparser.Error, UnicodeDecodeError) as e:
        notes.append(f'{os.path.basename(path)} could not be read ({e}); not used')
        return None
    name = os.path.basename(path)
    get = lambda s, k: c.get(s, k, fallback=None)
    v = get('paper', 'standard')
    if v is not None:
        if v.strip().lower() in STANDARDS:
            out['standard'] = v.strip().lower()
        elif v.strip():
            notes.append(f'{name}: [paper] standard = {v!r} is not ansi or iso; kept {out["standard"]}')
    v = get('paper', 'ovl')
    if v is not None:
        v = v.strip()
        out['ovl'] = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(path)), v)) if v else ''
    v = get('paper', 'when_too_small')
    if v is not None and v.strip():
        if v.strip().lower() in WHEN:
            out['when_too_small'] = v.strip().lower()
        else:
            notes.append(f'{name}: [paper] when_too_small = {v!r} is not ask or grow; kept {out["when_too_small"]}')
    v = get('text', 'font')
    if v is not None and v.strip():
        out['font'] = clean(v)
    if c.has_section('worksheet'):
        sizes = {}
        for L, v in c.items('worksheet'):
            if L.upper() in SIZE_LETTER and v.strip():
                try:
                    sizes[L.upper()] = parse_size(v)
                except ValueError:
                    notes.append(f'{name}: [worksheet] {L} = {v!r} is not a size such as 11.2 x 7.75; left out')
        out['sizes'] = sizes
    v = get('libraries', 'folder')
    if v is not None:
        v = v.strip()
        out['library_folder'] = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(path)), v)) if v else ''
    v = get('libraries', 'subfolders')
    if v is not None and v.strip():
        out['library_subfolders'] = v.strip().lower() in YES
    if c.has_section('parts'):
        out['parts'] = {k.upper(): v.strip() for k, v in c.items('parts') if v.strip()}
    return out


def defaults(notes=None):
    """kiot_defaults.ini over the built-in settings (the built-in ones without it)."""
    return read(DEFAULTS_FILE, BUILTIN, notes) or copy(BUILTIN)


def load(sch=None, source=None, out_dir=None, notes=None):
    """The settings a run uses: source 'design', 'kiot' or 'default'; None = the design's copy,
    else kiot.ini, else the defaults. A forced source that isn't there falls back the same way,
    with a note. Returns (settings, the source used)."""
    notes = notes if notes is not None else []
    base = defaults(notes)
    order = {'design': ['design', 'kiot', 'default'], 'kiot': ['kiot', 'default'],
             'default': ['default']}[source or 'design']
    for src in order:
        if src == 'design':
            cfg = read(design_file(sch, out_dir), base, notes) if sch else None
        elif src == 'kiot':
            cfg = read(SETTINGS_FILE, base, notes)
        else:
            cfg = copy(base)
        if cfg is not None:
            if source and src != source:
                notes.append(f'no {SOURCE_NAMES[source]} settings; using {SOURCE_NAMES[src]}')
            if src != 'design':
                # what only belongs to one design: never taken over from another file
                cfg['parts'], cfg['library_folder'], cfg['library_subfolders'] = {}, '', False
            return cfg, src
    return copy(base), 'default'


def _rel(path, folder):
    """path as written into a settings file in folder: as given (absolute)."""
    return path or ''


def write(path, cfg, design=True):
    """Write settings cfg into the file at path, keeping its other sections ([window],
    [folders]) and their keys. design: also [libraries] and [parts] (a design's own)."""
    c = _parser()
    if os.path.isfile(path):
        try:
            c.read(path, encoding='utf-8')
        except (configparser.Error, UnicodeDecodeError):
            c = _parser()
    for sec in ('paper', 'text', 'worksheet') + (('libraries', 'parts') if design else ()):
        if c.has_section(sec):
            c.remove_section(sec)
        c.add_section(sec)
    folder = os.path.dirname(os.path.abspath(path))
    c.set('paper', 'standard', cfg['standard'])
    c.set('paper', 'ovl', _rel(cfg['ovl'], folder))
    c.set('paper', 'when_too_small', cfg['when_too_small'])
    c.set('text', 'font', cfg['font'])
    for L, wh in sorted(cfg['sizes'].items()):
        c.set('worksheet', L, format_size(wh))
    if design:
        c.set('libraries', 'folder', _rel(cfg.get('library_folder', ''), folder))
        c.set('libraries', 'subfolders', 'yes' if cfg.get('library_subfolders') else 'no')
        for k, v in sorted(cfg.get('parts', {}).items()):
            c.set('parts', k, v)
    os.makedirs(folder, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(HEADER)
        c.write(f)


def update(path, section, values):
    """Set keys of one section of a settings file, leaving the rest as it is (the design's
    remembered choices)."""
    c = _parser()
    if os.path.isfile(path):
        c.read(path, encoding='utf-8')
    if not c.has_section(section):
        c.add_section(section)
    for k, v in values.items():
        c.set(section, k, v)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(HEADER)
        c.write(f)


def window_get(key, default=''):
    """A value of kiot.ini's [window] section (the window's own)."""
    c = _parser()
    try:
        c.read(SETTINGS_FILE, encoding='utf-8')
    except (OSError, configparser.Error, UnicodeDecodeError):
        return default
    return c.get('window', key, fallback=default)


def defaults_text():
    """The text of kiot_defaults.ini with the built-in values."""
    return (HEADER.replace('settings', 'default settings', 1) +
            '; Change a value to change a default; a setting left out takes the built-in one.\n\n'
            '[paper]\n'
            '; Paper each OrCAD size letter is printed on: ansi (A-E = ANSI A, B, C, D, E) or iso\n'
            '; (A-E = ISO A4, A3, A2, A1, A0).\n'
            'standard = ansi\n'
            "; OrCAD's ORCADSDT.OVL to read the worksheet sizes (the Template Table) from; empty:\n"
            "; OrCAD's installed sizes (A 9.7 x 7.2\", B 15.2 x 9.7\", ...).\n"
            'ovl =\n'
            "; When a drawing reaches past its frame, the window asks (ask) or grows the frame\n"
            '; without asking (grow). The command line always grows.\n'
            'when_too_small = ask\n\n'
            '[text]\n'
            "; Font of the converted texts: KiCad Font (KiCad's own), Ulticap Stroke (comes with KIOT,\n"
            '; in fonts/) or any other font. It must be installed where the KiCad files are opened.\n'
            'font = KiCad Font\n\n'
            '[worksheet]\n'
            '; Worksheet size per size letter in inches, over the Template Table, e.g.\n'
            '; A = 11.2 x 7.75\n')
