# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/fonts.py -- The font of the converted texts: KiCad's own, or any installed one

KiCad brings no fonts of its own besides its stroke font: a text's face only works where that font
is installed. Ulticap Stroke comes with KIOT (fonts/) and has to be installed for KiCad; the viewer
loads it from there by itself.
"""
import os
import sys
from pathlib import Path

from kiot import APP_DIR

KICAD_FONT = 'KiCad Font'
ULTICAP_STROKE = 'Ulticap Stroke'
ULTICAP_FILE = str(APP_DIR / 'fonts' / 'UlticapStroke-Regular.ttf')
NOT_INSTALLED = (f'{ULTICAP_STROKE} is not installed on this computer: install {os.path.basename(ULTICAP_FILE)} from '
                 f"KIOT's fonts folder (see Fonts in the README)")


def clean(name):
    """A font's name as the settings keep it: empty, or KiCad's own in any case: KICAD_FONT."""
    name = ' '.join((name or '').split())
    for known in (KICAD_FONT, ULTICAP_STROKE):
        if name.lower() == known.lower():
            return known
    return name or KICAD_FONT


def face(name):
    """What a (font ...) of a KiCad file starts with for this font: nothing for KiCad's own."""
    name = clean(name)
    if name == KICAD_FONT:
        return ''
    return '(face "' + name.replace('\\', '\\\\').replace('"', '\\"') + '") '


def font_folders():
    """Where fonts are installed on this system, for everyone and for this user."""
    home = Path.home()
    if sys.platform.startswith('win'):
        out = [Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts']
        local = os.environ.get('LOCALAPPDATA')
        return out + ([Path(local) / 'Microsoft' / 'Windows' / 'Fonts'] if local else [])
    if sys.platform == 'darwin':
        return [Path('/Library/Fonts'), home / 'Library' / 'Fonts']
    return [Path('/usr/share/fonts'), Path('/usr/local/share/fonts'), home / '.local' / 'share' / 'fonts',
            home / '.fonts']


def ulticap_installed():
    """Whether Ulticap Stroke is installed, by its file, so the command line can tell too."""
    # Windows adds _0, _1 ... to the name of a font installed again
    wanted = os.path.splitext(os.path.basename(ULTICAP_FILE))[0].lower()
    for folder in font_folders():
        for _, _, files in os.walk(folder):
            if any(f.lower().startswith(wanted) and f.lower().endswith('.ttf') for f in files):
                return True
    return False


def usable(name, tell):
    """The font to write: Ulticap Stroke only where it is installed, else KiCad's own, with a
    warning; any other as it is."""
    name = clean(name)
    if name == ULTICAP_STROKE and not ulticap_installed():
        tell(f"WARNING {NOT_INSTALLED}; KiCad's own font is used")
        return KICAD_FONT
    return name
