# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/gui/common.py -- What the KIOT window and its dialogs share: the log colours (KIUT's),
tooltips, placing a dialog, opening a file with the system's program, inch formatting.
"""
import os
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont

LOG_BG, LOG_FG = '#1e1e1e', '#d4d4d4'
TAGS = {'info': '#9cdcfe', 'ok': '#4ec9b0', 'warn': '#dcdcaa', 'err': '#f44747', 'head': '#c586c0',
        'plain': LOG_FG}
ORANGE = '#c05a00'
GREY = '#4a4a4a'


def line_tag(line):
    s = line.lstrip()
    if s.startswith(('ERROR', 'Traceback')):
        return 'err'
    if s.startswith(('WARNING', 'Cancelled')):
        return 'warn'
    if s.startswith('NOTE'):
        return 'info'
    if s.startswith(('Conversion done', 'Done', 'Settings saved', 'Written')) or \
            ' 0 net differences' in s:
        return 'ok'
    if s.startswith(('KIOT', '──')):
        return 'head'
    return 'plain'


def inch(units, digits=2):
    """OrCAD units (0.01") as inches."""
    return f'{units / 100:.{digits}f}'


class Tooltip:
    """A tooltip on a widget, shown while the window's Show tooltips is on."""

    def __init__(self, app, widget, text):
        self.app, self.widget, self.text, self.tip = app, widget, text, None
        widget.bind('<Enter>', self.show, add='+')
        widget.bind('<Leave>', self.hide, add='+')

    def show(self, _e=None):
        if not self.app.tooltips_var.get() or self.tip:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f'+{x}+{y}')
        text = self.text() if callable(self.text) else self.text
        tk.Label(self.tip, text=text, justify='left', background='#ffffe1', relief='solid',
                 borderwidth=1, wraplength=380, padx=4, pady=2).pack()

    def hide(self, _e=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


FONT_LINE = '─' * 24            # between the fonts always on top of the list and the others


def installed_fonts(root):
    """The installed font families, sorted, without Windows' vertical (@) ones."""
    return sorted({f for f in tkfont.families(root) if f.strip() and not f.startswith('@')}, key=str.lower)


def is_monospaced(root, family):
    f = tkfont.Font(root, family=family, size=20)
    return f.measure('i') == f.measure('W') == f.measure('.')


def font_list(top, fonts):
    """The list as shown: the fonts of `top`, installed or not, a line, then the others."""
    return list(top) + [FONT_LINE] + [f for f in fonts if f not in top]


def next_font(values, current, ch):
    """The next font after current, from the start again at the end, whose name begins with ch."""
    values = [v for v in values if v != FONT_LINE]
    k = values.index(current) + 1 if current in values else 0
    return next((v for v in values[k:] + values[:k] if v.lower().startswith(ch.lower())), None)


def center_over(win, parent):
    win.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - win.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - win.winfo_reqheight()) // 3
    win.geometry(f'+{max(x, 0)}+{max(y, 0)}')


def open_with_system(target):
    try:
        if sys.platform.startswith('win'):
            os.startfile(target)            # noqa: Windows only
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', target])
        else:
            subprocess.Popen(['xdg-open', target])
        return True
    except OSError:
        return False


def warning_icon(parent):
    """The yellow warning triangle the pop-ups show."""
    c = tk.Canvas(parent, width=34, height=32, highlightthickness=0, bg=parent.winfo_toplevel().cget('bg'))
    c.create_polygon(17, 2, 32, 30, 2, 30, fill='#f2b705', outline='#8a6500')
    c.create_line(17, 11, 17, 21, width=3)
    c.create_line(17, 24, 17, 27, width=3)
    return c
