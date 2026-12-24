# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""KIOT on the command line: python kiot.py <file.SCH | file.LIB | file.SRC> [options].

Starts kiot.cli from the KIOT folder. python kiot.py --help lists the options; the settings
are explained in docs/SETTINGS.md."""
import os
import runpy
import sys

if __name__ == '__main__':
    # This folder, also when Python leaves it off the path (python -I, -P).
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    runpy.run_module('kiot.cli', run_name='__main__', alter_sys=True)
