# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/folders.py -- Where a library-only conversion goes (as KIUT's library folder)

A library converted on its own (a .LIB or .SRC opened instead of a schematic) goes into KIOT's
library folder, by default Documents/KIOT in the user's folder, subfolder created when needed:

  Symbols/     <name>.kicad_sym and <name>.log per library, one sym-lib-table for all

ready to be copied to KiCad or added to its library tables. A design stays next to its files:
its KiCad project, with its own project library, goes to <name>_KiCad next to the schematic.
The originals are never written.

The library folder: the environment variable KIOT_LIBRARY_FOLDER when set (one run, a script),
else kiot.ini's [folders] libraries (the window's File -> Library output folder...), else the
default.
"""
import configparser
import os

ENV = 'KIOT_LIBRARY_FOLDER'
SECTION, KEY = 'folders', 'libraries'
SYMBOLS = 'Symbols'


def default_root():
    """Documents/KIOT in the user's folder."""
    return os.path.join(os.path.expanduser('~'), 'Documents', 'KIOT')


def stored(ini=None):
    """kiot.ini's [folders] libraries ('' when not set)."""
    if ini is None:
        from kiot.core.settings import SETTINGS_FILE as ini
    c = configparser.ConfigParser(interpolation=None)
    try:
        c.read(ini, encoding='utf-8')
    except (OSError, configparser.Error, UnicodeDecodeError):
        return ''
    return c.get(SECTION, KEY, fallback='').strip()


def library_root(ini=None):
    """The library folder: KIOT_LIBRARY_FOLDER, else kiot.ini's, else the default."""
    text = os.environ.get(ENV, '').strip() or stored(ini)
    return os.path.expanduser(text) if text else default_root()


def symbols_folder(ini=None):
    """Where converted symbol libraries go: <library folder>/Symbols."""
    return os.path.join(library_root(ini), SYMBOLS)


def writable(folder):
    """Whether folder can be written to, or made: its nearest existing parent tried."""
    p = os.path.abspath(folder)
    while not os.path.exists(p) and os.path.dirname(p) != p:
        p = os.path.dirname(p)
    return os.path.isdir(p) and os.access(p, os.W_OK)


READ_ONLY = ("KIOT's library folder cannot be written to:\n{folder}\n\nChoose another one: the "
             "window's File -> Library output folder..., or kiot.ini's [folders] libraries.")
