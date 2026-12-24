# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""The KIOT Viewer: python kiot_viewer.py [file.SCH | file.LIB | file.SRC ...]

OrCAD SDT III schematics and libraries shown as OrCAD draws them; needs PySide6. Starts
kiot.viewer.window from the KIOT folder."""
import importlib.util
import os
import runpy
import sys

if __name__ == '__main__':
    # This folder, also when Python leaves it off the path (python -I, -P).
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if importlib.util.find_spec('PySide6') is None:
        text = (f'The KIOT Viewer needs PySide6. Install it once with\n\n    "{sys.executable}" -m pip install PySide6\n\n'
                f'The converter works without it.')
        if sys.stderr:
            print(text, file=sys.stderr)
        try:
            from tkinter import Tk, messagebox
            root = Tk()
            root.withdraw()
            messagebox.showerror('KIOT Viewer', text)
        except Exception:
            pass
        sys.exit(1)
    runpy.run_module('kiot.viewer.window', run_name='__main__', alter_sys=True)
