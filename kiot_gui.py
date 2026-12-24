# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""The KIOT window: python kiot_gui.py [file.SCH | file.LIB | file.SRC]

Starts kiot.gui.app from the KIOT folder."""
import os
import runpy
import sys

if __name__ == '__main__':
    # This folder, also when Python leaves it off the path (python -I, -P).
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    runpy.run_module('kiot.gui.app', run_name='__main__', alter_sys=True)
