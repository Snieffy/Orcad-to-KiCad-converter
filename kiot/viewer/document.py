# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/document.py -- What the viewer has open: a design, or libraries (no window code)

A design uses what its conversion would: its settings (the design's own, else kiot.ini, else
the defaults) for the Template Table and paper, its own library and its library folder, and the
library chosen for each part. Nothing is ever written to the design or its settings.
"""
import os

from kiot.core import settings as kset
from kiot.core.libraries import Libraries, design_library, folder_libraries, load_library
from kiot.core.templates import default_templates, table_for
from kiot.viewer import settings as vset
from kiot.viewer.colours import INSTALLED, item_colours
from kiot.viewer.nets import DesignNets
from kiot.viewer.scene import SheetScene, sheet_paths, sheet_tree

SCH_TYPES, LIB_TYPES = ('.SCH',), ('.LIB', '.SRC')


def kind_of(path):
    if os.path.isdir(path):
        return 'folder'
    ext = os.path.splitext(path)[1].upper()
    return 'design' if ext in SCH_TYPES else 'library' if ext in LIB_TYPES else 'other'


class Design:
    """A design. options: what the KIOT window hands over with it, {'folder', 'subfolders',
    'parts'}: its library folder and symbol choices, also those not saved yet."""

    def __init__(self, root, options=None):
        self.root = os.path.abspath(root)
        self.options = options or {}
        self.name = os.path.basename(root).upper()
        self.scenes = {}
        self._nets = None
        self.messages = []
        notes = []
        self.cfg, _ = kset.load(self.root, notes=notes)
        own = kset.design_file(self.root)
        self.design_cfg = kset.read(own) if os.path.isfile(own) else None
        try:
            self.templates, _ = table_for(self.cfg['ovl'], self.cfg['sizes'])
            ovl = self.cfg['ovl']
        except (OSError, ValueError) as e:
            notes.append(f"{e}; OrCAD's installed sizes and colours are used")
            self.templates, _ = table_for('', self.cfg['sizes'])
            ovl = ''
        self.colours, self.colours_from = item_colours(ovl)
        self.messages += notes
        self.tree = sheet_tree(self.root)
        self.paths = sheet_paths(self.tree)
        self.libs = Libraries()
        self.lib_folder, self.lib_subfolders, self.library_messages = '', False, []
        self._reading = list(self.messages)
        for n in self._missing(self.tree):
            self._reading.append(f'sheet file {n} not found')

    def _missing(self, node):
        out = [] if node.path else [node.file]
        for c in node.children:
            out += [n for n in self._missing(c) if n not in out]
        return out

    def folder(self):
        """(folder, subfolders) of the design's libraries when it is known: handed over by the
        KIOT window, else the design's settings, else chosen in the viewer before; None when it
        has to be asked for (as the KIOT window does: no library of its own and none chosen)."""
        if self.options.get('folder'):
            return self.options['folder'], bool(self.options.get('subfolders'))
        if self.design_cfg and self.design_cfg.get('library_folder'):
            return self.design_cfg['library_folder'], self.design_cfg.get('library_subfolders', False)
        kept = vset.library_folder(self.root)
        if kept and (not kept[0] or os.path.isdir(kept[0])):
            return kept[0] or os.path.dirname(self.root), kept[1]
        if self.design_cfg or design_library(self.root)[0]:
            return os.path.dirname(self.root), bool(self.design_cfg and self.design_cfg.get('library_subfolders'))
        return None

    def load_libraries(self, folder, subfolders):
        """The design's libraries, read; the sheets are drawn anew with them."""
        choices = {**(self.design_cfg or {}).get('parts', {}), **(self.options.get('parts') or {})}
        lines = []
        self.lib_folder, self.lib_subfolders = folder, subfolders
        self.libs = Libraries.for_design(self.root, folder, choices, lines.append, subfolders)
        self.library_messages = lines
        self.scenes, self._nets = {}, None

    def scene(self, path):
        if path not in self.scenes:
            self.scenes[path] = SheetScene(path, self.libs, self.templates, self.cfg['standard'])
        return self.scenes[path]

    @property
    def nets(self):
        if self._nets is None:
            self._nets = DesignNets(self.root, self.libs)
        return self._nets

    def reading_messages(self):
        """What reading the design had to say, for the sheets shown so far."""
        out = self._reading + self.library_messages
        for s in self.scenes.values():
            out += s.messages
        return list(dict.fromkeys(out))


class LibrarySet:
    """Libraries opened on their own, or a design's (libs: already read)."""

    def __init__(self, paths=(), libs=None, title=''):
        self.messages = []
        self.libs = list(libs or [])
        for p in paths:
            if kind_of(p) == 'folder':
                _, libs, other = folder_libraries(p, notes=self.messages)
                self.libs += libs
                if other:
                    self.messages.append(f'{other} library file(s) of the other kind (.LIB / .SRC) not shown')
                continue
            try:
                self.libs.append(load_library(p))
            except Exception as e:
                self.messages.append(f'{os.path.basename(p)}: not read as an OrCAD SDT III library ({e})')
        self.title = title or (self.libs[0].name if len(self.libs) == 1 else f'{len(self.libs)} libraries')
        self.colours, self.colours_from = dict(INSTALLED), "OrCAD's installed colours"
        self.templates = default_templates()
        cfg, _ = kset.load()
        if cfg.get('ovl'):
            self.colours, self.colours_from = item_colours(cfg['ovl'])

    def reading_messages(self):
        return self.messages
