# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""KIOT: KiCad import of OrCAD schematics and symbol libraries.

This version handles OrCAD SDT III (the DOS OrCAD/SDT) schematics (.SCH) and libraries
(.LIB, or DECOMP's .SRC source). The code, in one package:

- kiot.core:      the OrCAD readers (SCH, LIB, SRC, the OVL's Template Table), settings,
                  folders, libraries and the symbol drawing shared by the window and viewer
- kiot.schematic: the converter (schematics and symbol libraries -> KiCad 9)
- kiot.gui:       the KIOT window (Tk)
- kiot.viewer:    the KIOT Viewer (PySide6), a program of its own
- kiot.tools:     Compare netlists (check_connectivity)

The programs are started from the files in the KIOT folder (kiot.py, kiot_gui.py,
kiot_viewer.py), which is also where the settings files are kept: kiot_defaults.ini (shipped),
kiot.ini (the last used settings, written by the window) and kiot_viewer.ini (the viewer's own).
"""
from pathlib import Path

# The KIOT folder: the start files, and the settings files next to them.
APP_DIR = Path(__file__).resolve().parent.parent

NAME = 'KIOT'
LONG_NAME = 'KIOT - KiCad OrCAD Tool'
VERSION = '1.0'
SCOPE = 'OrCAD SDT III schematics (.SCH) and libraries (.LIB / .SRC)'
REPOSITORY = 'https://github.com/Snieffy/Orcad-to-KiCad-converter'
