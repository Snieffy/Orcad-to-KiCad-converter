# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/settings.py -- The viewer's own settings: kiot_viewer.ini in the KIOT folder

Written when there is something to keep; without it the defaults apply. Nothing in it changes a
conversion. docs/VIEWER.md lists its sections.
"""
import configparser
import json
import os

from kiot import APP_DIR

FILE = str(APP_DIR / 'kiot_viewer.ini')
RECENT_MAX = 10


def _read():
    c = configparser.ConfigParser(interpolation=None)
    c.optionxform = str
    try:
        c.read(FILE, encoding='utf-8')
    except (OSError, configparser.Error, UnicodeDecodeError):
        pass
    return c


def _write(c):
    try:
        with open(FILE, 'w', encoding='utf-8') as f:
            f.write('; The KIOT Viewer\'s own settings (docs/VIEWER.md); they never change a conversion\n')
            c.write(f)
    except OSError:
        pass                        # a KIOT folder that can't be written: nothing is kept


def get(section, key, default=''):
    return _read().get(section, key, fallback=default)


def put(section, values, replace=False):
    c = _read()
    if replace and c.has_section(section):
        c.remove_section(section)
    if not c.has_section(section):
        c.add_section(section)
    for k, v in values.items():
        c.set(section, k, str(v))
    _write(c)


def number(section, key, default, lo, hi):
    try:
        v = float(get(section, key, default))
    except ValueError:
        return default
    return v if lo <= v <= hi else default


def layers(section, defaults):
    """{layer: shown} of a section, the defaults for what it doesn't name."""
    c = _read()
    out = dict(defaults)
    if c.has_section(section):
        for k, v in c.items(section):
            if k in out:
                out[k] = v.strip().lower() in ('1', 'yes', 'true', 'on')
    return out


def put_layers(section, shown):
    put(section, {k: 'yes' if v else 'no' for k, v in shown.items()}, replace=True)


def recent():
    c = _read()
    items = [c.get('recent', f'file{i}', fallback='') for i in range(1, RECENT_MAX + 1)]
    return [p for p in items if p]


def put_recent(paths):
    put('recent', {f'file{i}': p for i, p in enumerate(paths[:RECENT_MAX], start=1)}, replace=True)


def add_recent(path):
    path = os.path.abspath(path)
    same = lambda p: os.path.normcase(p) == os.path.normcase(path)
    put_recent([path] + [p for p in recent() if not same(p)])


def _folders():
    try:
        d = json.loads(get('libraries', 'folders', '{}'))
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def library_folder(design):
    """(folder, subfolders) chosen in the viewer for a design, or None. folder '' = opened
    without libraries."""
    v = _folders().get(os.path.normcase(os.path.abspath(design)))
    return (v[0], bool(v[1])) if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) else None


def put_library_folder(design, folder, subfolders):
    d = _folders()
    key = os.path.normcase(os.path.abspath(design))
    d.pop(key, None)
    d[key] = [folder, bool(subfolders)]
    d = dict(list(d.items())[-50:])
    put('libraries', {'folders': json.dumps(d), 'last': folder, 'last_subfolders': 'yes' if subfolders else 'no'})
