# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/gui/app.py -- The KIOT window (python kiot_gui.py), in KIUT's style

One window for one file: an OrCAD schematic (.SCH, the root sheet; its sub-sheets are found by
themselves) or an OrCAD library (.LIB, .SRC) converted on its own.

- A design: its parts come from its own library (<name>.LIB, else <name>.SRC) and the libraries
  in the library folder (by default the schematic's own folder); the KiCad project goes to
  <name>_KiCad next to the schematic. Opening it lists its sheets and libraries in the log.
- A library: <name>.kicad_sym goes to KIOT's library folder, Symbols (File -> Library output
  folder...).

Settings (as KIUT's): the design's own (<name>_KiCad/<name>_kiot.ini), the current ones (kiot.ini,
the last used) or the defaults (kiot_defaults.ini) -- the selector, Design / Current / Defaults.
Opening a design takes its own when it has them, else the current ones. A value changed by hand
makes the set the current one (written at once). A design's first conversion writes its own
copy; after that only "Save as the design's settings" does (and the design's choices: a size
remembered from the pop-up, a library picked for a part).

Open in Viewer hands what is open to the KIOT Viewer, and the viewer its files to this window
(kiot.core.handoff); there is one KIOT window: a second start gives its files to the first.

The conversion runs in a thread of its own; its questions -- a drawing that doesn't fit its
frame (GrowDialog), libraries that hold different symbols of a part (PickDialog) -- come back to
the window through a queue, and the thread waits for the answer.
"""
import argparse
import importlib.util
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from kiot import APP_DIR, LONG_NAME, NAME, REPOSITORY, SCOPE, VERSION
from kiot.core import folders, fonts, handoff, settings as kset
from kiot.core.job import Cancelled, UseOvl
from kiot.core.libraries import Libraries, load_library
from kiot.core.templates import (ORCAD_DEFAULT_SIZES, SIZE_LETTER, STANDARD_NAMES, format_size,
                                 own_paper, page_for, read_ovl)
from kiot.gui.common import (FONT_LINE, LOG_BG, LOG_FG, ORANGE, TAGS, Tooltip, font_list, installed_fonts,
                             is_monospaced, line_tag, next_font, open_with_system)
from kiot.gui.dialogs import (FramesDialog, LibraryFolderDialog, PartsDialog, ReplaceDialog, TableDialog,
                              base_table)

TITLE = f'{NAME} — KiCad OrCAD Tool'
POLL_MS = 50
WHEN = {'ask': 'Ask (pop-up)', 'grow': 'Grow without asking'}
SOURCE_LABELS = (('design', 'Design'), ('kiot', 'Current'), ('default', 'Defaults'))
SCH_TYPES = ('.SCH',)
LIB_TYPES = ('.LIB', '.SRC')


class App(tk.Tk):
    def __init__(self, paths=(), viewer=None):
        super().__init__()
        self.title(TITLE)
        self.q = queue.Queue()
        self.busy = False
        self.kind = None                # 'design' or 'libraries'
        self.path = None                # a design's root schematic
        self.inputs = []                # what is open: the schematic, or the libraries
        self.opened = []                # the same as given: a folder stays a folder
        self.viewer = viewer            # the id of the window's own viewer
        self.viewer_started = (None, 0)     # its process and when, until it listens
        self.lib_folder = ''            # a design's library folder
        self.pending_choices = {}       # library choices made before the design's first conversion
        self.lib_parts = {}             # parts per library opened (the progress bar's weights)
        self.last_output = None         # a library conversion's .kicad_sym
        self.kicad_exe = kset.window_get('kicad')
        self.last_dir = kset.window_get('last_folder')
        self.tooltips_var = tk.BooleanVar(value=kset.window_get('tooltips', 'yes').lower() in kset.YES)
        notes = []
        self.cfg, src = kset.load(None, None, None, notes)
        self.source_var = tk.StringVar(value=src)
        self._build()
        self.geometry(kset.window_get('geometry') or '1000x900')
        self.minsize(900, 740)
        self.protocol('WM_DELETE_WINDOW', self.on_exit)
        self.say(f'{LONG_NAME} {VERSION}: {SCOPE} to KiCad 9.')
        self.say('Open a schematic (the root sheet) or a library with File → Open… or Browse….')
        for n in notes:
            self.say(f'NOTE {n}')
        self.show_settings()
        self.after(POLL_MS, self.poll)
        self.listener = handoff.Listener(handoff.WINDOW, self.handle_offer)
        self.listener.start()
        if paths:
            self.after(10, lambda: self.open_inputs(list(paths)))

    # ── building ────────────────────────────────────────────────────────────
    def tip(self, widget, text):
        Tooltip(self, widget, text)

    def _build(self):
        menu = tk.Menu(self)
        fm = tk.Menu(menu, tearoff=0)
        fm.add_command(label='Open…', command=self.browse)
        fm.add_separator()
        fm.add_command(label='Library output folder…', command=self.choose_library_root)
        fm.add_command(label='KiCad program…', command=self.choose_kicad)
        fm.add_command(label='Save log…', command=self.save_log)
        fm.add_separator()
        fm.add_command(label='Exit', command=self.on_exit)
        menu.add_cascade(label='File', menu=fm)
        sm = tk.Menu(menu, tearoff=0)
        sm.add_command(label='View Template Table…', command=lambda: TableDialog(self, self.table()))
        sm.add_separator()
        sm.add_command(label="Save as the design's settings", command=self.save_design)
        sm.add_command(label='Open the KIOT folder (kiot.ini)', command=lambda: open_with_system(str(APP_DIR)))
        menu.add_cascade(label='Settings', menu=sm)
        hm = tk.Menu(menu, tearoff=0)
        hm.add_command(label='KIOT help', command=lambda: self.help('README.md'))
        hm.add_command(label='KIOT Viewer', command=lambda: self.help('docs/VIEWER.md'))
        hm.add_command(label='Settings', command=lambda: self.help('docs/SETTINGS.md'))
        hm.add_command(label='OrCAD SDT III file formats', command=lambda: self.help('docs/formats/README.md'))
        hm.add_separator()
        hm.add_command(label='Command line usage', command=self.usage)
        hm.add_command(label='About KIOT', command=self.about)
        menu.add_cascade(label='Help', menu=hm)
        self.config(menu=menu)

        outer = ttk.Frame(self, padding=8)
        outer.pack(fill='both', expand=True)
        # Design
        des = ttk.LabelFrame(outer, text='Design', padding=6)
        des.pack(fill='x')
        des.columnconfigure(1, weight=1)
        ttk.Label(des, text='File(s):').grid(row=0, column=0, sticky='w')
        self.file_var = tk.StringVar()
        e = ttk.Entry(des, textvariable=self.file_var)
        e.grid(row=0, column=1, sticky='ew', padx=6)
        e.bind('<Return>', lambda _e: self.open_inputs(self.file_var.get()))
        self.file_var.trace_add('write', lambda *_: self.update_state())
        self.tip(e, 'One schematic (.SCH, the root sheet: its sub-sheets are found by themselves), or one or '
                    'more libraries (.LIB, .SRC; separate them with ;) or a folder of libraries, each library '
                    'converted on its own. KIOT recognises which. Type and press Enter, or use Browse… '
                    '(files) or Folder… (a folder of libraries).')
        ttk.Button(des, text='Browse…', command=self.browse, width=10).grid(row=0, column=2)
        fb = ttk.Button(des, text='Folder…', command=self.browse_folder, width=10)
        fb.grid(row=0, column=3, padx=(4, 0))
        self.tip(fb, 'A folder of libraries: every library in it is converted on its own (its .LIB '
                     'files, else its .SRC files).')
        ttk.Label(des, text='Libraries:').grid(row=1, column=0, sticky='w', pady=(4, 0))
        self.libdir_var = tk.StringVar()
        le = ttk.Entry(des, textvariable=self.libdir_var, state='readonly')
        le.grid(row=1, column=1, sticky='ew', padx=6, pady=(4, 0))
        self.tip(le, "Where the design's parts are taken from. The design's own <name>.LIB (else <name>.SRC) always "
                     "comes first, whatever the library folder; the parts it doesn't hold come from the library "
                     "folder: its .LIB files, or its .SRC files when it holds no .LIB (never both). By default "
                     "that is the schematic's own folder.")
        self.libdir_button = ttk.Button(des, text='Change…', command=self.choose_lib_folder, width=10)
        self.tip(self.libdir_button, 'Choose the library folder, and whether its subfolders count.')
        self.libdir_button.grid(row=1, column=2, pady=(4, 0))
        self.choices_button = ttk.Button(des, text='Symbols…', command=self.choose_parts, width=10)
        self.choices_button.grid(row=1, column=3, padx=(6, 0), pady=(4, 0))
        self.tip(self.choices_button, lambda: 'Choose which library each part takes its symbol from, where '
                 'libraries of the library folder hold it with different symbols. The choices are kept in the '
                 'design\'s settings ([parts]); Convert only asks for parts that have none.'
                 + ('' if self.symbol_rows else ' Greyed out: no part of this design has such a choice.'))
        ttk.Label(des, text='Output:').grid(row=2, column=0, sticky='w', pady=(6, 0))
        self.out_var = tk.StringVar()
        ol = ttk.Label(des, textvariable=self.out_var, foreground='#1f3f7a')
        ol.grid(row=2, column=1, sticky='w', padx=6, pady=(6, 0))
        self.subfolders_var = tk.BooleanVar(value=False)     # set in the library folder pop-up
        self.symbol_rows = 0
        self.libs_log = None        # (start, end) of the library lines in the log
        self.tip(ol, "A design's KiCad project goes to <name>_KiCad next to the schematic; a library goes "
                     "to KIOT's library folder, Symbols (File → Library output folder…).")

        # Settings
        st = ttk.LabelFrame(outer, text='Settings', padding=6)
        st.pack(fill='x', pady=(6, 0))
        tips = {'design': "The design's own settings (<name>_KiCad/<name>_kiot.ini), written by its first "
                          'conversion.',
                'kiot': 'The current settings: the last used (kiot.ini next to kiot.py); the command line '
                        'reads them too.',
                'default': 'The default settings (kiot_defaults.ini next to kiot.py).'}
        self.source_buttons = {}
        for value, text in SOURCE_LABELS:
            rb = ttk.Radiobutton(st, text=text, value=value, variable=self.source_var, command=self.on_source)
            rb.pack(side='left', padx=(0, 14))
            self.tip(rb, tips[value])
            self.source_buttons[value] = rb
        self.save_button = ttk.Button(st, text="Save as the design's settings", command=self.save_design)
        self.save_button.pack(side='right')
        self.tip(self.save_button, "Save the settings shown as the design's own (<name>_KiCad/<name>_kiot.ini).")

        # Sheet & paper: the inputs on the left, the sizes table on the right
        sp = ttk.LabelFrame(outer, text='Sheet & paper', padding=6)
        sp.pack(fill='x', pady=(6, 0))
        sp.columnconfigure(0, weight=1)
        left = ttk.Frame(sp)
        left.grid(row=0, column=0, rowspan=3, sticky='nsew', padx=(0, 10))
        left.columnconfigure(1, weight=1)
        ttk.Label(left, text='Paper:').grid(row=0, column=0, sticky='w')
        pf = ttk.Frame(left)
        pf.grid(row=0, column=1, columnspan=2, sticky='w')
        self.std_var = tk.StringVar()
        for v in ('ansi', 'iso'):
            ttk.Radiobutton(pf, text=STANDARD_NAMES[v].replace('-', '–'), value=v, variable=self.std_var,
                            command=lambda: self.changed('standard', self.std_var.get())).pack(side='left', padx=(6, 10))
        self.tip(pf, 'The paper each OrCAD size letter is printed on: A–E = ANSI A–E or ISO A4, A3, A2, A1, '
                     "A0. OrCAD's frame is centred on it. A worksheet larger than its paper gets that paper "
                     'enlarged at its own ratio, never a larger paper size.')
        ttk.Label(left, text='Template Table:').grid(row=1, column=0, sticky='w', pady=(8, 0))
        self.ovl_var = tk.StringVar()
        oe = ttk.Entry(left, textvariable=self.ovl_var, state='readonly')
        oe.grid(row=1, column=1, sticky='ew', padx=6, pady=(8, 0))
        self.tip(oe, "ORCADSDT.OVL: OrCAD's settings file, which holds the worksheet sizes (CONFIGSD's "
                     "Template Table). Without it, OrCAD's installed sizes are used.")
        ttk.Button(left, text='Browse…', command=self.choose_ovl, width=10).grid(row=1, column=2, pady=(8, 0))
        self.no_ovl_var = tk.BooleanVar()
        ttk.Checkbutton(left, text="No OVL: use OrCAD's installed sizes", variable=self.no_ovl_var,
                        command=self.on_no_ovl).grid(row=2, column=1, columnspan=2, sticky='w', padx=6, pady=(2, 0))
        ttk.Label(left, text="When a drawing doesn't fit:").grid(row=3, column=0, sticky='w', pady=(10, 0))
        self.when_var = tk.StringVar()
        wc = ttk.Combobox(left, textvariable=self.when_var, values=tuple(WHEN.values()), state='readonly', width=20)
        wc.grid(row=3, column=1, sticky='w', padx=6, pady=(10, 0))
        wc.bind('<<ComboboxSelected>>', lambda _e: self.changed(
            'when_too_small', next(k for k, v in WHEN.items() if v == self.when_var.get())))
        self.tip(wc, "The frame then grows at its own width-to-height ratio. Ask: before converting, one pop-up "
                     "shows every sheet that doesn't fit with its new frame, which you can make larger, and "
                     "offers to choose ORCADSDT.OVL. Grow without asking: as the command line does; the log "
                     "says so.")
        vt = ttk.Button(left, text='View Template Table…', command=lambda: TableDialog(self, self.table()))
        vt.grid(row=4, column=0, columnspan=3, sticky='w', pady=(12, 0))
        self.tip(vt, 'Every row of the Template Table in use (text sizes, border width, plot offsets).')
        ttk.Label(left, text='Font:').grid(row=5, column=0, sticky='w', pady=(12, 0))
        ff = ttk.Frame(left)
        ff.grid(row=5, column=1, columnspan=2, sticky='ew', padx=(6, 0), pady=(12, 0))
        self.font_var = tk.StringVar()
        self.fonts, self.mono = None, {}        # the installed fonts, once listed; which are monospaced
        self.font_box = ttk.Combobox(ff, textvariable=self.font_var, state='readonly', width=20,
                                     postcommand=self.fill_fonts)
        self.font_box.bind('<<ComboboxSelected>>', lambda _e: self.on_font())
        self.font_box.bind('<KeyPress>', self.font_key)
        self.tip(self.font_box, "The font of the converted texts, in designs and libraries. KiCad Font is KiCad's own; "
                                'Ulticap Stroke looks as OrCAD on a DOS screen and comes with KIOT, in its fonts folder. '
                                'Any font but KiCad Font must be installed on every computer that opens the files. '
                                'KiCad 9 draws pin names and numbers in its own Default Font whatever is chosen.')
        self.mono_var = tk.BooleanVar(value=False)
        mb = ttk.Checkbutton(ff, text='Monospace', variable=self.mono_var, command=self.fill_fonts)
        mb.pack(side='right', padx=(8, 0))
        self.font_box.pack(side='left', fill='x', expand=True)
        self.tip(mb, 'List monospaced fonts only.')
        # the sizes table: worksheet editable, the rest worked out
        tb = ttk.Frame(sp)
        tb.grid(row=0, column=1, sticky='ne')
        for c, h in enumerate(('Size', 'Worksheet (in)', 'Frame', 'Margins', 'Page')):
            ttk.Label(tb, text=h, font=('TkDefaultFont', 9, 'bold')).grid(row=0, column=c, sticky='w', padx=4)
        self.size_vars, self.size_cells = {}, {}
        for r, L in enumerate(SIZE_LETTER, start=1):
            ttk.Label(tb, text=L, font=('TkDefaultFont', 9, 'bold')).grid(row=r, column=0, padx=4)
            row = ttk.Frame(tb)
            row.grid(row=r, column=1, sticky='w', padx=4, pady=1)
            vw, vh = tk.StringVar(), tk.StringVar()
            for var, sep in ((vw, ' × '), (vh, '')):
                en = ttk.Entry(row, textvariable=var, width=5, justify='right')
                en.pack(side='left')
                en.bind('<Return>', lambda _e: self.commit_sizes())
                en.bind('<FocusOut>', lambda _e: self.commit_sizes())
                if sep:
                    ttk.Label(row, text=sep).pack(side='left')
                var.trace_add('write', lambda *_: self.preview_sizes())
            self.size_vars[L] = (vw, vh)
            cells = [tk.Label(tb, anchor='w') for _ in range(3)]
            for c, lab in zip((2, 3, 4), cells):
                lab.grid(row=r, column=c, sticky='w', padx=4)
            Tooltip(self, cells[2], (lambda L=L: self.page_tip(L)))
            self.size_cells[L] = cells
        self.tip(tb, 'Edit a worksheet size in the table (Enter, or leave the field). Margins: left-right / '
                     'top-bottom. Orange page: the paper enlarged at its own ratio (hover for the size).')
        under = ttk.Frame(sp)
        under.grid(row=1, column=1, sticky='e', pady=(6, 0))
        ttk.Label(under, text='Sizes:').pack(side='left', padx=(0, 6))
        rb = ttk.Button(under, text='Reload from OVL', command=self.reload_sizes)
        rb.pack(side='left')
        self.tip(rb, "The worksheet sizes of the ORCADSDT.OVL in use (OrCAD's installed sizes without one).")
        ttk.Button(under, text="Reset to OrCAD's", command=self.reset_sizes).pack(side='left', padx=(4, 0))
        under = ttk.Frame(sp)
        under.grid(row=2, column=1, sticky='e', pady=(4, 0))
        ttk.Label(under, text='Save sizes for:').pack(side='left', padx=(0, 6))
        self.sizes_where = tk.StringVar(value='kiot')
        self.where_design = ttk.Radiobutton(under, text='This design', value='design', variable=self.sizes_where,
                                            command=self.where_changed)
        self.where_design.pack(side='left')
        self.tip(self.where_design, "An edited size is saved in the design's own settings "
                                    "(<name>_KiCad/<name>_kiot.ini), with the other settings shown.")
        we = ttk.Radiobutton(under, text='Every design', value='kiot', variable=self.sizes_where,
                             command=self.where_changed)
        we.pack(side='left', padx=(8, 0))
        self.tip(we, 'An edited size is saved in the current settings (kiot.ini), for every design.')

        # buttons
        act = ttk.Frame(outer)
        act.pack(fill='x', pady=(8, 4))
        self.convert_button = ttk.Button(act, text='▶  Convert', command=self.convert)
        self.convert_button.pack(side='left')
        self.tip(self.convert_button, 'Convert the file shown into the output folder.')
        self.kicad_button = ttk.Button(act, text='Open in KiCad', command=self.open_in_kicad)
        self.kicad_button.pack(side='left', padx=(6, 0))
        self.tip(self.kicad_button, lambda: "Open the converted design's KiCad project with "
                 + (self.kicad_exe or 'the program the system opens .kicad_pro files with')
                 + ' (File → KiCad program…).')
        self.folder_button = ttk.Button(act, text='Open output folder', command=self.open_out)
        self.folder_button.pack(side='left', padx=(6, 0))
        self.log_button = ttk.Button(act, text='Open log', command=self.open_log)
        self.log_button.pack(side='left', padx=(6, 0))
        self.tip(self.log_button, "The conversion's log file (<name>_conversion.log, or a library's <name>.log).")
        self.compare_button = ttk.Button(act, text='Compare netlists', command=self.compare)
        self.compare_button.pack(side='right')
        self.tip(self.compare_button, "Check the converted design's nets against the OrCAD drawing: KiCad's "
                                      'kicad-cli exports the netlist, KIOT compares it with the nets of the '
                                      'OrCAD sheets.')
        self.viewer_button = ttk.Button(act, text='Open in Viewer', command=self.open_in_viewer)
        self.viewer_button.pack(side='right', padx=6)
        self.tip(self.viewer_button, 'Show the schematic, or the libraries, in the KIOT Viewer as OrCAD draws them, with the '
                                     'library folder and symbol choices set here.')
        # log
        lf = ttk.LabelFrame(outer, text='Log', padding=4)
        lf.pack(fill='both', expand=True)
        self.log = tk.Text(lf, bg=LOG_BG, fg=LOG_FG, insertbackground=LOG_FG, height=8, wrap='word',
                           font=('Consolas', 9), relief='flat', state='disabled')
        sb = ttk.Scrollbar(lf, command=self.log.yview)
        self.log.config(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.log.pack(fill='both', expand=True)
        for tag, colour in TAGS.items():
            self.log.tag_config(tag, foreground=colour)
        bar = ttk.Frame(outer)
        bar.pack(fill='x', pady=(4, 0))
        self.status = tk.StringVar(value='Ready')
        ttk.Label(bar, textvariable=self.status, relief='sunken', anchor='w').pack(side='left', fill='x', expand=True)
        # the progress of a conversion: shown while one runs
        self.progress_bar = ttk.Progressbar(bar, length=220, mode='determinate')
        self.cancel_button = ttk.Button(bar, text='Cancel', width=8, command=self.cancel_work)
        self.cancel_event = threading.Event()
        ttk.Checkbutton(bar, text='Show tooltips', variable=self.tooltips_var,
                        command=self.save_window).pack(side='right', padx=(8, 0))

    # ── what is open ────────────────────────────────────────────────────────
    def is_design(self):
        return self.kind == 'design'

    def is_library(self):
        return self.kind == 'libraries'

    def design_open(self):
        return self.is_design()

    def out_dir(self):
        if self.is_design():
            return kset.default_out_dir(self.path)
        if self.is_library():
            return folders.symbols_folder()
        return ''

    def design_ini(self):
        return kset.design_file(self.path) if self.is_design() else None

    def project_file(self):
        if not self.is_design():
            return None
        p = os.path.join(self.out_dir(), kset.design_name(self.path) + '.kicad_pro')
        return p if os.path.isfile(p) else None

    def log_file(self):
        if self.is_design():
            p = os.path.join(self.out_dir(), kset.design_name(self.path) + '_conversion.log')
        elif self.is_library():
            last = self.last_output or self.inputs[-1]
            p = os.path.join(self.out_dir(), os.path.splitext(os.path.basename(last))[0] + '.log')
        else:
            return None
        return p if os.path.isfile(p) else None

    # ── settings ────────────────────────────────────────────────────────────
    def table(self):
        tt, _, _ = base_table(self.cfg['ovl'])
        tt = {L: dict(t) for L, t in tt.items()}
        for L, (w, h) in self.cfg['sizes'].items():
            tt[L]['Horizontal'], tt[L]['Vertical'] = w, h
        return tt

    def show_settings(self):
        s = self.cfg
        self.std_var.set(s['standard'])
        self.ovl_var.set(s['ovl'] or "(none: OrCAD's installed sizes)")
        self.no_ovl_var.set(not s['ovl'])
        self.when_var.set(WHEN.get(s['when_too_small'], WHEN['ask']))
        self.font_var.set(s['font'])
        base, _, err = base_table(s['ovl'])
        self.showing = True
        for L, (vw, vh) in self.size_vars.items():
            w, h = s['sizes'].get(L, (base[L]['Horizontal'], base[L]['Vertical']))
            vw.set(f'{w / 1000:.2f}')
            vh.set(f'{h / 1000:.2f}')
        self.showing = False
        self.preview_sizes()
        if err:
            self.say(f"WARNING {err}; OrCAD's installed sizes are shown")
        self.update_state()

    def entered_sizes(self):
        """The table's worksheet sizes that differ from the Template Table: ({letter: (w, h)},
        None), or (None, the letter of a size that can't be read)."""
        base, _, _ = base_table(self.cfg['ovl'])
        out = {}
        for L, (vw, vh) in self.size_vars.items():
            try:
                w, h = round(float(vw.get()) * 1000), round(float(vh.get()) * 1000)
            except ValueError:
                return None, L
            if not (1000 <= w <= 64000 and 1000 <= h <= 64000):
                return None, L
            if (w, h) != (base[L]['Horizontal'], base[L]['Vertical']):
                out[L] = (w, h)
        return out, None

    def preview_sizes(self):
        """Frame, margins and page of the sizes as typed."""
        if getattr(self, 'showing', False):
            return
        base, _, _ = base_table(self.cfg['ovl'])
        std = self.cfg['standard']
        self.page_tips = {}
        for L, (vw, vh) in self.size_vars.items():
            cells = self.size_cells[L]
            try:
                ww, wh = round(float(vw.get()) * 1000), round(float(vh.get()) * 1000)
                assert 1000 <= ww <= 64000 and 1000 <= wh <= 64000
            except (ValueError, AssertionError):
                cells[0].config(text='1 to 64″', fg=ORANGE)
                cells[1].config(text='')
                cells[2].config(text='')
                continue
            bw = base[L]['Border Width']
            fw, fh = ww - 2 * bw, wh - 2 * bw
            name, pw, ph, scale = page_for(L, ww / 10, wh / 10, std)
            own = own_paper(L, std)[0]
            fg = ORANGE if name is None else 'black'
            cells[0].config(text=f'{fw / 1000:.2f} × {fh / 1000:.2f}″', fg=fg)
            cells[1].config(text=f'{(pw - fw / 10) / 200:.2f} / {(ph - fh / 10) / 200:.2f}″', fg=fg)
            cells[2].config(text=name if name else f'{own} +{(scale - 1) * 100:.0f}%', fg=fg)
            self.page_tips[L] = (f'{std.upper()} {name}: {pw / 100:.2f} × {ph / 100:.2f}″' if name else
                                 f'{std.upper()} {own} enlarged at its own ratio to {pw / 100:.2f} × '
                                 f'{ph / 100:.2f}″, so the {ww / 1000:.2f} × {wh / 1000:.2f}″ worksheet fits; '
                                 f'it prints on {own} at {100 / scale:.0f}%.')

    def page_tip(self, L):
        return getattr(self, 'page_tips', {}).get(L, '')

    def commit_sizes(self):
        """An edited size (Enter, or leaving the field): saved where Save sizes for points."""
        sizes, bad = self.entered_sizes()
        if sizes is None or sizes == self.cfg['sizes']:
            return
        self.set_sizes(sizes)

    def set_sizes(self, sizes):
        self.cfg['sizes'] = dict(sizes)
        self.save_sizes()

    def save_sizes(self):
        if self.sizes_where.get() == 'design' and self.is_design():
            self.save_design()
        else:
            self.source_var.set('kiot')
            self.write_current()
            self.say('Settings saved: the worksheet sizes, in kiot.ini (every design)')
            self.show_settings()

    def where_changed(self):
        """Save sizes for changed: the sizes shown are saved there too."""
        sizes, bad = self.entered_sizes()
        if sizes is not None:
            self.cfg['sizes'] = sizes
            self.save_sizes()

    def reload_sizes(self):
        self.set_sizes({})

    def reset_sizes(self):
        base, _, _ = base_table(self.cfg['ovl'])
        self.set_sizes({L: wh for L, wh in ORCAD_DEFAULT_SIZES.items()
                        if wh != (base[L]['Horizontal'], base[L]['Vertical'])})

    def changed(self, key, value):
        """A value changed by hand: it joins the current settings (written at once)."""
        self.cfg[key] = value
        self.source_var.set('kiot')
        self.write_current()
        self.show_settings()

    # ── the font ────────────────────────────────────────────────────────────
    def fill_fonts(self):
        if self.fonts is None:
            self.fonts = installed_fonts(self)
        names = self.fonts
        if self.mono_var.get():
            for f in names:
                if f not in self.mono:
                    self.mono[f] = is_monospaced(self, f)
            names = [f for f in names if self.mono[f]]
        self.font_box['values'] = font_list((fonts.KICAD_FONT, fonts.ULTICAP_STROKE), names)

    def on_font(self):
        name = self.font_var.get()
        if name == FONT_LINE or name == self.cfg['font']:
            self.font_var.set(self.cfg['font'])
            return
        self.changed('font', name)
        if name == fonts.ULTICAP_STROKE and not fonts.ulticap_installed():
            self.say(f'WARNING {fonts.NOT_INSTALLED}. Until then a conversion uses KiCad Font.')

    def check_font(self):
        """Before a conversion: say when the font isn't installed here (Ulticap Stroke: the
        conversion says so itself)."""
        self.fonts = installed_fonts(self)
        name = self.cfg['font']
        if name not in self.fonts + [fonts.KICAD_FONT, fonts.ULTICAP_STROKE]:
            self.say(f'WARNING the font {name} is not installed on this computer: KiCad shows another one in its place')

    def font_key(self, e):
        """A letter: the next font that begins with it."""
        if len(e.char) != 1 or not e.char.isprintable() or e.char == ' ':
            return None
        self.fill_fonts()
        name = next_font(self.font_box['values'], self.font_var.get(), e.char)
        if name:
            self.font_var.set(name)
            self.on_font()
        return 'break'

    def write_current(self):
        try:
            kset.write(kset.SETTINGS_FILE, self.cfg, design=False)
        except OSError as e:
            self.say(f'WARNING could not write {kset.SETTINGS_FILE}: {e}')

    def on_source(self):
        src = self.source_var.get()
        notes = []
        if src == 'design' and self.is_design():
            s = kset.read(self.design_ini(), kset.defaults(notes), notes)
        elif src == 'kiot':
            s = kset.read(kset.SETTINGS_FILE, kset.defaults(notes), notes)
        else:
            s = kset.defaults(notes)
        for n in notes:
            self.say(f'NOTE {n}')
        self.cfg = s or kset.defaults()
        self.status.set(f'Showing {kset.SOURCE_NAMES[src]} settings')
        self.show_settings()

    def save_design(self):
        if not self.is_design():
            messagebox.showinfo('Save settings', 'Open a schematic first.', parent=self)
            return
        path = self.design_ini()
        own = kset.read(path) or {}
        cfg = kset.copy(self.cfg)
        cfg['parts'] = own.get('parts', {})
        cfg['library_folder'] = self.lib_folder_setting()
        cfg['library_subfolders'] = self.subfolders_var.get()
        try:
            kset.write(path, cfg)
        except OSError as e:
            messagebox.showerror('Save settings', str(e), parent=self)
            return
        self.source_var.set('design')
        self.say(f'Settings saved: {path}')
        self.show_settings()

    def choose_ovl(self):
        p = filedialog.askopenfilename(parent=self, title='ORCADSDT.OVL',
                                       initialdir=os.path.dirname(self.cfg['ovl']) if self.cfg['ovl'] else self.last_dir or None,
                                       filetypes=(('OrCAD overlay', '*.OVL *.ovl'), ('All files', '*.*')))
        if p:
            self.use_ovl(p)

    def use_ovl(self, p):
        try:
            read_ovl(p)
        except (OSError, ValueError) as e:
            messagebox.showerror('Template Table', str(e), parent=self)
            return False
        self.changed('ovl', os.path.abspath(p))
        return True

    def on_no_ovl(self):
        if self.no_ovl_var.get():
            self.changed('ovl', '')
        else:
            self.no_ovl_var.set(True)
            self.choose_ovl()

    # ── opening ─────────────────────────────────────────────────────────────
    def browse_folder(self):
        d = filedialog.askdirectory(parent=self, title='A folder of OrCAD libraries',
                                    initialdir=self.last_dir or None)
        if d:
            self.open_inputs([d])

    def browse(self):
        ps = filedialog.askopenfilenames(parent=self, title='OrCAD schematic (root sheet), or libraries',
                                         initialdir=self.last_dir or None,
                                         filetypes=(('OrCAD schematic or library', '*.SCH *.sch *.LIB *.lib *.SRC *.src'),
                                                    ('OrCAD schematic', '*.SCH *.sch'),
                                                    ('OrCAD library', '*.LIB *.lib *.SRC *.src'), ('All files', '*.*')))
        if ps:
            self.open_inputs(list(ps))

    @staticmethod
    def parse_inputs(text):
        """The File(s) field as paths (separated by ';')."""
        return [os.path.abspath(t.strip().strip('"')) for t in text.split(';') if t.strip().strip('"')]

    def open_inputs(self, paths):
        """Open what the File(s) field names, recognised by itself: one schematic (a design),
        one or more libraries (.LIB, .SRC: converted on their own), or a folder (every library
        in it). Returns whether it was opened."""
        if self.busy:
            return False
        if isinstance(paths, str):
            paths = self.parse_inputs(paths)
        paths = [os.path.abspath(p) for p in paths]
        if not paths:
            self.reset_inputs()
            messagebox.showinfo('Open', 'Choose a schematic, one or more libraries, or a folder of libraries '
                                        'first (Browse… or Folder…).', parent=self)
            return False
        missing = [p for p in paths if not os.path.exists(p)]
        if missing:
            messagebox.showerror('Open', 'Not found:\n' + '\n'.join(missing), parent=self)
            return False
        kinds = {'folder' if os.path.isdir(p) else
                 'design' if os.path.splitext(p)[1].upper() in SCH_TYPES else
                 'library' if os.path.splitext(p)[1].upper() in LIB_TYPES else 'other' for p in paths}
        if 'other' in kinds:
            bad = [os.path.basename(p) for p in paths if not os.path.isdir(p) and
                   os.path.splitext(p)[1].upper() not in SCH_TYPES + LIB_TYPES]
            messagebox.showerror('Open', 'KIOT reads OrCAD schematics (.SCH) and libraries (.LIB, .SRC), '
                                         'not: ' + ', '.join(bad), parent=self)
            return False
        if len(kinds) > 1 or (kinds & {'design', 'folder'} and len(paths) > 1):
            label = {'design': 'schematics', 'library': 'libraries', 'folder': 'folders'}
            given = []
            for k in ('design', 'library', 'folder'):
                ns = [os.path.basename(p.rstrip('/\\')) for p in paths if
                      ('folder' if os.path.isdir(p) else 'design' if os.path.splitext(p)[1].upper() in SCH_TYPES
                       else 'library') == k]
                if ns:
                    given.append(f'{label[k]}: ' + ', '.join(ns[:3]) + (f' and {len(ns) - 3} more' if len(ns) > 3 else ''))
            messagebox.showerror('Open', 'One kind of input at a time: one schematic (the root sheet), or one '
                                         'or more libraries (.LIB, .SRC), or one folder of libraries.\n\n'
                                         f'Given: {"; ".join(given)}.', parent=self)
            return False
        kind = kinds.pop()
        if kind == 'design':
            ok = self.open_design(paths[0])
        elif kind == 'folder':
            from kiot.schematic.library import folder_files
            lkind, libs, notes = folder_files(paths[0])
            if not libs:
                messagebox.showerror('Open', f'No OrCAD library (.LIB, .SRC) in\n{paths[0]}', parent=self)
                return False
            ok = self.open_libraries(libs, folder=paths[0], notes=notes)
        else:
            ok = self.open_libraries(paths)
        if ok:
            self.opened = paths
        return ok

    def reset_inputs(self):
        self.kind, self.path, self.inputs, self.last_output = None, None, [], None
        self.opened = []
        self.file_var.set('')
        self.libdir_var.set('')
        self.update_state()

    def open_design(self, p):
        from kiot.schematic.sheets import list_sheets
        try:
            sheets = list_sheets(p)
        except Exception as e:      # not an OrCAD SDT III schematic
            messagebox.showerror('Open', f'{os.path.basename(p)} could not be read as an OrCAD SDT III '
                                         f'schematic:\n{e}', parent=self)
            return False
        self.kind, self.path, self.inputs, self.last_output = 'design', p, [p], None
        self.pending_choices = {}
        self.last_dir = os.path.dirname(p)
        self.file_var.set(p)
        notes = []
        self.cfg, src = kset.load(p, None, None, notes)
        own = kset.read(self.design_ini()) if os.path.isfile(self.design_ini()) else None
        saved = (own or {}).get('library_folder')
        self.lib_folder = saved or os.path.dirname(p)
        self.subfolders_var.set(bool((own or {}).get('library_subfolders')))
        self.source_var.set(src)
        self.sizes_where.set('design' if os.path.isfile(self.design_ini()) else 'kiot')
        self.clear_log()
        self.say(f'── {os.path.basename(p)}: {len(sheets)} sheet{"s" if len(sheets) != 1 else ""}')
        for name, L, depth, path in sheets:
            self.say('   ' + '    ' * depth + f'{name}  ' + (f'size {L}' if path else 'NOT FOUND')
                     + ('  (root)' if depth == 0 else ''))
        for n in notes:
            self.say(f'NOTE {n}')
        self.say(f'Settings: {kset.SOURCE_NAMES[src]}')
        self.libs_log = None
        self.show_settings()
        self.update()
        from kiot.core.libraries import design_library
        if not saved and not design_library(p)[0]:
            # no library of its own and no folder chosen before: ask for one first
            last = kset.window_get('library_folder')
            d = LibraryFolderDialog(self, p, last if last and os.path.isdir(last) else self.lib_folder,
                                    kset.window_get('library_subfolders') == 'yes', auto=True)
            self.wait_window(d)
            if isinstance(d.result, tuple):
                self.set_lib_folder(*d.result)
        self.show_libraries()
        self.status.set(f'{os.path.basename(p)}: {len(sheets)} sheet(s); {kset.SOURCE_NAMES[src]} settings')
        self.save_window()
        return True

    def show_libraries(self):
        """List the design's libraries in the log: in place of the earlier list when nothing was
        logged after it."""
        if self.libs_log and self.log.index('end-1c') == self.libs_log[1]:
            self.log.config(state='normal')
            self.log.delete(self.libs_log[0], 'end-1c')
            self.log.config(state='disabled')
        start = self.log.index('end-1c')
        lines = []
        libs = Libraries.for_design(self.path, self.lib_folder, say=lines.append,
                                    subfolders=self.subfolders_var.get())
        for m in lines + libs.describe():
            self.say(m)
        folder = self.lib_folder + ('   (with subfolders)' if self.subfolders_var.get() else '')
        if libs.own:            # it comes first; the folder is for the parts it doesn't hold
            here = os.path.normcase(os.path.abspath(self.lib_folder)) == \
                os.path.normcase(os.path.dirname(os.path.abspath(self.path)))
            folder = f"{libs.own.name} (the design's own)" + (f', then {folder}' if libs.libs or not here else '')
        self.libdir_var.set(folder)
        self.libs_preview = libs
        self.libs_log = (start, self.log.index('end-1c'))
        try:
            from kiot.schematic.sheets import list_sheets, placed_parts
            self.symbol_rows = len(libs.plan(placed_parts([q for _, _, _, q in list_sheets(self.path) if q]))[1])
        except Exception:
            self.symbol_rows = 0
        self.update_state()

    def open_libraries(self, paths, folder=None, notes=()):
        """One or more libraries, converted on their own."""
        from kiot.schematic.library import planned
        good, lines, rows = [], [], []
        show = len(paths) > 8 and not self.busy
        if show:
            self.progress_start()
        for k, p in enumerate(paths):
            if show:
                self.progress_step(k, len(paths), f'Reading library {k + 1} of {len(paths)}: {os.path.basename(p)}')
                self.update()
            try:
                lib = load_library(p)
            except Exception as e:
                lines.append(f'WARNING {os.path.basename(p)}: not read as an OrCAD SDT III library ({e}); left out')
                continue
            good.append(p)
            self.lib_parts[p] = len(lib.parts)
            names = sum(len(x['names']) for x in lib.parts)
            pre = ', '.join(x for x, _ in lib.prefixes if x) if lib.prefixes else ''
            rows.append((os.path.basename(p), len(lib.parts), names, pre))
        if show:
            self.progress_end()
        if rows:      # the counts in columns, right-aligned
            wn = max(len(r[0]) for r in rows)
            wp = max(len(str(r[1])) for r in rows)
            wa = max(len(str(r[2])) for r in rows)
            for n, k, a, pre in rows:
                lines.append(f'   {n:<{wn}}  {k:>{wp}} part{"s" if k != 1 else " "}, {a:>{wa}} name'
                             f'{"s" if a != 1 else ""}' + (f'; prefixes {pre}' if pre else ''))
        if not good:
            messagebox.showerror('Open', 'None of these reads as an OrCAD SDT III library.', parent=self)
            return False
        self.kind, self.path, self.inputs, self.last_output = 'libraries', None, good, None
        self.last_dir = folder or os.path.dirname(good[0])
        self.file_var.set(folder if folder else '; '.join(good))
        self.libdir_var.set('')
        self.clear_log()
        n = len(good)
        self.say(f'── {"Folder " + folder + ": " if folder else ""}{n} OrCAD librar{"ies" if n != 1 else "y"}, '
                 f'each converted on its own')
        for m in lines:
            self.say(m)
        for m in notes:
            self.say(f'NOTE {m}')
        self.say(f'Output: {os.path.dirname(planned(good[0]))} (<name>.kicad_sym and <name>.log, one sym-lib-table)')
        self.status.set(f'{n} librar{"ies" if n != 1 else "y"}')
        self.update_state()
        self.save_window()
        return True

    def lib_folder_setting(self):
        """The library folder as the design's settings keep it ('' = the schematic's folder)."""
        if not self.is_design() or os.path.normcase(os.path.abspath(self.lib_folder)) == \
                os.path.normcase(os.path.dirname(self.path)):
            return ''
        return self.lib_folder

    def choose_lib_folder(self):
        """Change…: the library folder pop-up."""
        if not self.is_design() or self.busy:
            return
        d = LibraryFolderDialog(self, self.path, self.lib_folder, self.subfolders_var.get(), auto=False)
        self.wait_window(d)
        if not isinstance(d.result, tuple):
            return
        self.set_lib_folder(*d.result)
        self.show_libraries()

    def set_lib_folder(self, folder, subfolders):
        """A library folder chosen in the pop-up: kept in the design's settings (when it has them)
        and in kiot.ini as the one to offer next time."""
        self.lib_folder = os.path.abspath(folder)
        self.subfolders_var.set(bool(subfolders))
        yes = 'yes' if subfolders else 'no'
        try:
            kset.update(kset.SETTINGS_FILE, 'window', {'library_folder': self.lib_folder, 'library_subfolders': yes})
        except OSError:
            pass
        if os.path.isfile(self.design_ini()):
            try:
                kset.update(self.design_ini(), 'libraries', {'folder': self.lib_folder_setting(), 'subfolders': yes})
            except OSError as e:
                self.say(f'WARNING could not write {self.design_ini()}: {e}')

    def design_choices(self):
        """The design's library choices: its settings' [parts], with those made here before its
        first conversion."""
        own = kset.read(self.design_ini()) if os.path.isfile(self.design_ini()) else None
        return {**(own or {}).get('parts', {}), **self.pending_choices}

    def choose_parts(self):
        """The Choose the libraries dialog for every part with a choice, the earlier ones filled in."""
        if not self.is_design() or self.busy:
            return
        from kiot.schematic.sheets import list_sheets, placed_parts
        libs = Libraries.for_design(self.path, self.lib_folder, self.design_choices(), say=lambda _m: None,
                                    subfolders=self.subfolders_var.get())
        missing, rows = libs.plan(placed_parts([p for _, _, _, p in list_sheets(self.path) if p]))
        if not rows:
            messagebox.showinfo('Library choices', 'No part needs a choice: each part is in one library of '
                                'the library folder, or the libraries that hold it have the same symbol.'
                                + (f'\n\n{len(missing)} part(s) are in no library.' if missing else ''),
                                parent=self)
            return
        d = PartsDialog(self, rows, convert=False)
        self.wait_window(d)
        if d.result is None:
            return
        new = {}
        for i, lib in d.result.items():
            for n in rows[i]['names']:
                new[n.upper()] = lib
        for n, lib in sorted(new.items()):
            self.say(f'{n}: {lib}')
        if os.path.isfile(self.design_ini()):
            try:
                kset.update(self.design_ini(), 'parts', new)
                self.say(f'Settings saved: library choices in {os.path.basename(self.design_ini())}')
            except OSError as e:
                self.say(f'WARNING could not write {self.design_ini()}: {e}')
        else:
            self.pending_choices.update(new)
            self.say('Library choices kept for the first conversion.')

    def update_state(self):
        self.out_var.set(self.out_dir() or '—')
        idle = not self.busy
        on = lambda b, ok: b.state(['!disabled'] if ok and idle else ['disabled'])
        on(self.convert_button, bool(self.file_var.get().strip()))
        pro = self.project_file()
        on(self.kicad_button, pro)
        on(self.compare_button, pro)
        on(self.viewer_button, self.kind)
        on(self.folder_button, os.path.isdir(self.out_dir()) if self.kind else False)
        on(self.log_button, self.log_file())
        on(self.save_button, self.is_design())
        on(self.libdir_button, self.is_design())
        on(self.choices_button, self.is_design() and self.symbol_rows)
        self.where_design.state(['!disabled'] if self.is_design() else ['disabled'])
        if not self.is_design() and self.sizes_where.get() == 'design':
            self.sizes_where.set('kiot')
        self.source_buttons['design'].state(
            ['!disabled'] if self.is_design() and os.path.isfile(self.design_ini()) else ['disabled'])

    # ── progress ────────────────────────────────────────────────────────────
    def progress_start(self, cancel=False):
        """Show the progress bar (and Cancel, for a run that can stop between steps)."""
        self.cancel_event.clear()
        self.progress_bar.config(mode='determinate', value=0, maximum=1)
        self.progress_bar.pack(side='left', padx=(6, 0))
        if cancel:
            self.cancel_button.state(['!disabled'])
            self.cancel_button.pack(side='left', padx=(4, 0))

    def progress_step(self, step, steps, text):
        """step of steps done (steps 0: not known yet) and what is being done now."""
        if steps:
            if str(self.progress_bar.cget('mode')) != 'determinate':
                self.progress_bar.stop()
                self.progress_bar.config(mode='determinate')
            self.progress_bar.config(maximum=steps, value=step)
        elif str(self.progress_bar.cget('mode')) != 'indeterminate':
            self.progress_bar.config(mode='indeterminate')
            self.progress_bar.start(15)
        if self.cancel_event.is_set():
            text += ' (cancelling after this one)'
        self.status.set(text)

    def progress_end(self):
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.cancel_button.pack_forget()

    def cancel_work(self):
        self.cancel_event.set()
        self.cancel_button.state(['disabled'])
        self.status.set('Cancelling after this library…')

    # ── converting ──────────────────────────────────────────────────────────
    def convert(self):
        if self.busy:
            return
        # Convert takes what the File(s) field names now: opened first when it changed
        wanted = self.parse_inputs(self.file_var.get())
        shown = self.opened
        if not wanted:
            self.reset_inputs()
            messagebox.showinfo('Convert', 'The File(s) field is empty: choose a schematic, one or more '
                                           'libraries, or a folder of libraries first.', parent=self)
            return
        if [os.path.normcase(p) for p in wanted] != [os.path.normcase(p) for p in shown] or not self.kind:
            if not self.open_inputs(wanted):
                return
        if self.is_library():
            return self.convert_libraries(list(self.inputs))
        self.check_font()
        cfg = kset.copy(self.cfg)
        cfg['library_folder'] = self.lib_folder_setting()
        cfg['library_subfolders'] = self.subfolders_var.get()
        cfg['parts'] = self.design_choices()       # the design's choices, whatever the set shown
        sch, out = self.path, self.out_dir()
        self.busy = True
        self.update_state()
        self.clear_log()
        self.status.set('Converting…')
        self.progress_start()
        remembered = {}

        def ask(kind, info):
            """The conversion's questions, each asked once before anything is written."""
            ev, box = threading.Event(), {}
            self.q.put(('ask', kind, info, ev, box, bool(cfg['ovl'])))
            ev.wait()
            r = box['result']
            if kind == 'missing':
                return r
            if kind == 'parts':
                if r is None:
                    raise Cancelled()
                return r
            what, value = r
            if what == 'cancel':
                raise Cancelled()
            if what == 'ovl':
                raise UseOvl(value)
            if what == 'keep':
                return {i['sheet']: None for i in info['sheets']}
            if box.get('remember'):
                for i in info['sheets']:
                    w, h = value[i['sheet']]
                    bw = i['border']
                    ws = (round((w + 2 * bw) * 10), round((h + 2 * bw) * 10))
                    old = remembered.get(i['letter'], (0, 0))
                    remembered[i['letter']] = (max(old[0], ws[0]), max(old[1], ws[1]))
            return value

        def work():
            try:
                from kiot.schematic.converter import run
                r = run(sch, out, cfg, ask, lambda m: self.q.put(('line', m)),
                        progress=lambda *a: self.q.put(('progress',) + a))
                self.q.put(('done', r, remembered))
            except Cancelled:
                self.q.put(('cancelled',))
            except UseOvl as e:
                self.q.put(('ovl', e.args[0]))
            except Exception:
                self.q.put(('error', traceback.format_exc()))

        threading.Thread(target=work, daemon=True).start()

    def answer(self, kind, info, box, ovl_set):
        """Ask the user one of the conversion's questions (the window's thread)."""
        if kind == 'missing':
            names = info['names']
            shown = ', '.join(names[:24]) + (f' and {len(names) - 24} more' if len(names) > 24 else '')
            box['result'] = messagebox.askyesno(
                'Parts not found',
                f'{len(names)} part{"s" if len(names) != 1 else ""} of this design {"are" if len(names) != 1 else "is"} '
                f'in no library:\n\n{shown}\n\nThey would be left out of the KiCad schematic. Convert anyway?\n\n'
                f'(No: go back and choose the library folder with Libraries → Change….)',
                icon='warning', default='no', parent=self)
        elif kind == 'replace':
            d = ReplaceDialog(self, info['text'], more=info['more'])
            self.wait_window(d)
            box['result'] = d.result
        elif kind == 'parts':
            d = PartsDialog(self, info['rows'])
            self.wait_window(d)
            box['result'] = d.result
        else:
            d = FramesDialog(self, info['sheets'], ovl_set)
            self.wait_window(d)
            box['result'], box['remember'] = d.result, d.remember

    def poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == 'line':
                    self.say(item[1])
                elif kind == 'progress':
                    if self.busy:
                        self.progress_step(*item[1:])
                elif kind == 'libsdone':
                    _, done, n, out, stopped, counts = item
                    if stopped:
                        self.say('Cancelled: this library and the ones after it were not converted.')
                    self.say(f'Done: {done} of {n} librar{"ies" if n != 1 else "y"} converted into {out}')
                    if done:
                        self.say(f'{done:,} librar{"ies" if done != 1 else "y"}, {counts["parts"]:,} '
                                 f'part{"s" if counts["parts"] != 1 else ""}, {counts["symbols"]:,} '
                                 f'symbol{"s" if counts["symbols"] != 1 else ""} converted')
                    self.status.set(f'{done} library conversion{"s" if done != 1 else ""} done'
                                    + (' (cancelled)' if stopped else ''))
                    self.finish()
                elif kind == 'offer':
                    self.receive(*item[1:])
                elif kind == 'ask':
                    _, what, info, ev, box, ovl_set = item
                    try:
                        self.answer(what, info, box, ovl_set)
                    finally:
                        box.setdefault('result', {'parts': None, 'replace': 'cancel'}.get(what, ('cancel', None)))
                        ev.set()
                elif kind == 'done':
                    _, r, remembered = item
                    if remembered:
                        try:
                            kset.update(r['design_ini'], 'worksheet',
                                        {L: format_size(wh) for L, wh in remembered.items()})
                            for L, wh in sorted(remembered.items()):
                                self.say(f'Settings saved: worksheet {L} = {format_size(wh)}" in '
                                         f'{os.path.basename(r["design_ini"])}')
                        except OSError as e:
                            self.say(f'WARNING could not write {r["design_ini"]}: {e}')
                    self.pending_choices = {}
                    self.say('Conversion done.')
                    self.finish()
                    self.status.set('Conversion done')
                    if remembered or self.source_var.get() == 'design':
                        self.reload_design_settings()
                elif kind == 'ovl':
                    self.finish()
                    path = item[1]
                    if self.use_ovl(path):
                        if self.is_design() and os.path.isfile(self.design_ini()):
                            kset.update(self.design_ini(), 'paper', {'ovl': path})
                        self.say(f'ORCADSDT.OVL chosen: {path}; converting again with its sizes.')
                        self.after(100, self.convert)
                elif kind == 'cancelled':
                    self.say('Cancelled: nothing was written.')
                    self.status.set('Cancelled')
                    self.finish()
                elif kind == 'error':
                    self.say('ERROR ' + item[1])
                    self.status.set('Conversion failed: see the log')
                    self.finish()
                elif kind == 'compare':
                    self.say(item[1])
                elif kind == 'compared':
                    self.status.set(item[1])
                    self.finish()
        except queue.Empty:
            pass
        self.after(POLL_MS, self.poll)

    def reload_design_settings(self):
        s = kset.read(self.design_ini(), kset.defaults())
        if s:
            self.cfg = s
            self.source_var.set('design')
            self.show_settings()

    def finish(self):
        self.progress_end()
        self.busy = False
        self.update_state()

    # ── library-only ────────────────────────────────────────────────────────
    def convert_libraries(self, paths):
        """Convert each library on its own, a little at a time between the window's own work
        (some 40 ms of converting, then the window redraws): the log shows each line as it
        comes, the bar moves on per part over all the libraries, and Cancel stops after the
        library being converted."""
        from kiot.schematic.library import convert_steps
        out = folders.symbols_folder()
        if not folders.writable(out):
            messagebox.showerror('Library output folder', folders.READ_ONLY.format(folder=out), parent=self)
            return
        self.busy = True
        self.update_state()
        self.progress_start(cancel=len(paths) > 1)
        n = len(paths)
        weight = [max(self.lib_parts.get(p, 1), 1) for p in paths]      # the bar: parts, all libraries
        total = sum(weight)
        run = {'k': 0, 'steps': None, 'done': 0, 'all': False, 'stop': False, 'before': 0}
        counts = {'parts': 0, 'symbols': 0}
        self.check_font()
        font = fonts.usable(self.cfg['font'], self.say)

        def replace(target, was):
            if run['all']:
                return True
            d = ReplaceDialog(self, f'{os.path.basename(target)} is already in\n{os.path.dirname(target)}'
                              + (f'\n(converted from {was})' if was else '') + '.\n\nReplace it?',
                              more=n - run['k'] > 1)
            self.wait_window(d)
            run['all'] = d.result == 'all'
            run['stop'] = d.result == 'cancel'
            return d.result in ('yes', 'all')

        def end(stopped):
            self.progress_step(total, total, 'Done')
            self.q.put(('libsdone', run['done'], n, out, stopped, counts))

        def tick():
            until = time.monotonic() + 0.04
            while time.monotonic() < until:
                k = run['k']
                if run['steps'] is None:
                    if k == n:
                        return end(False)
                    run['steps'] = convert_steps(paths[k], out, replace, self.say, counts, font)
                    self.progress_step(run['before'], total, f'Converting library {k + 1} of {n}: '
                                                             f'{os.path.basename(paths[k])}')
                try:
                    i, parts = next(run['steps'])
                    if parts:
                        self.progress_step(run['before'] + weight[k] * i / parts, total,
                                           f'Converting library {k + 1} of {n}: {os.path.basename(paths[k])} '
                                           f'(part {i} of {parts})')
                    continue
                except StopIteration as e:
                    if e.value:
                        run['done'] += 1
                        self.last_output = paths[k]
                except Exception as e:
                    self.say(f'ERROR {os.path.basename(paths[k])}: {e}')
                run['steps'] = None
                run['before'] += weight[k]
                run['k'] = k + 1
                if (run['stop'] or self.cancel_event.is_set()) and k + 1 < n:
                    return end(True)
            self.after(1, tick)

        self.after(1, tick)

    def choose_library_root(self):
        cur = folders.library_root()
        p = filedialog.askdirectory(parent=self, title="KIOT's library folder (Symbols goes inside)",
                                    initialdir=cur if os.path.isdir(cur) else None)
        if not p:
            return
        kset.update(kset.SETTINGS_FILE, folders.SECTION, {folders.KEY: os.path.abspath(p)})
        self.say(f'Library output folder: {os.path.join(os.path.abspath(p), folders.SYMBOLS)}'
                 + (f' (NOTE {folders.ENV} is set and wins for now)' if os.environ.get(folders.ENV) else ''))
        self.update_state()

    # ── results ─────────────────────────────────────────────────────────────
    def open_in_kicad(self):
        pro = self.project_file()
        if not pro:
            return
        if self.kicad_exe:
            try:
                subprocess.Popen([self.kicad_exe, pro])
                return
            except OSError as e:
                self.say(f'WARNING {self.kicad_exe}: {e}')
        if not open_with_system(pro):
            messagebox.showerror('Open in KiCad', 'No program opens .kicad_pro files; choose KiCad with '
                                                  'File → KiCad program….', parent=self)

    def open_out(self):
        if os.path.isdir(self.out_dir()):
            open_with_system(self.out_dir())

    def open_log(self):
        p = self.log_file()
        if p:
            open_with_system(p)

    def choose_kicad(self):
        p = filedialog.askopenfilename(parent=self, title='KiCad program (kicad.exe)')
        self.kicad_exe = p or ''
        self.save_window()

    def kicad_cli(self):
        if self.kicad_exe:
            d = os.path.dirname(self.kicad_exe)
            for n in ('kicad-cli.exe', 'kicad-cli'):
                if os.path.isfile(os.path.join(d, n)):
                    return os.path.join(d, n)
        found = shutil.which('kicad-cli')
        if found:
            return found
        for d in (r'C:\Program Files\KiCad\9.0\bin', r'C:\Program Files\KiCad\10.0\bin'):
            if os.path.isfile(os.path.join(d, 'kicad-cli.exe')):
                return os.path.join(d, 'kicad-cli.exe')
        return None

    def compare(self):
        pro = self.project_file()
        cli = self.kicad_cli()
        if not pro:
            return
        if not cli:
            messagebox.showinfo('Compare netlists', "kicad-cli wasn't found. Choose KiCad with File → KiCad "
                                                    "program…; kicad-cli lies next to it.", parent=self)
            return
        sch_k = os.path.splitext(pro)[0] + '.kicad_sch'
        sch, out = self.path, self.out_dir()
        self.busy = True
        self.update_state()
        self.status.set('Comparing netlists…')
        self.say('── Compare netlists')

        def work():
            with tempfile.TemporaryDirectory() as tmp:
                net = os.path.join(tmp, 'design.net')
                try:
                    r = subprocess.run([cli, 'sch', 'export', 'netlist', '-o', net, sch_k],
                                       capture_output=True, text=True, timeout=300)
                    if r.returncode or not os.path.isfile(net):
                        self.q.put(('compare', 'ERROR kicad-cli: ' + (r.stderr or r.stdout).strip()))
                        self.q.put(('compared', 'Compare failed: see the log'))
                        return
                    tool = os.path.join(str(APP_DIR), 'kiot', 'tools', 'check_connectivity.py')
                    r = subprocess.run([sys.executable, tool, sch, net, '-o', out],
                                       capture_output=True, text=True, timeout=300)
                    for line in (r.stdout + r.stderr).splitlines():
                        self.q.put(('compare', line))
                    self.q.put(('compared', 'Netlists compared'))
                except Exception as e:
                    self.q.put(('compare', f'ERROR {e}'))
                    self.q.put(('compared', 'Compare failed: see the log'))

        threading.Thread(target=work, daemon=True).start()

    # ── the viewer ──────────────────────────────────────────────────────────
    def open_in_viewer(self):
        """Show what is open in the window's own viewer, started when it isn't there."""
        if self.busy or not self.kind:
            return
        if importlib.util.find_spec('PySide6') is None:
            messagebox.showinfo('Open in Viewer', f'The KIOT Viewer needs PySide6. Install it once with\n\n'
                                f'"{sys.executable}" -m pip install PySide6\n\nThe converter works without it.', parent=self)
            return
        options = {}
        if self.is_design():
            options = {'folder': self.lib_folder, 'subfolders': bool(self.subfolders_var.get()),
                       'parts': self.design_choices()}
        proc, since = self.viewer_started
        if self.viewer:
            reply = handoff.offer(handoff.viewer_channel(self.viewer), self.opened, None, options)
            if reply in (handoff.OPENED, handoff.SHOWN):
                self.viewer_started = (None, 0)
                return
            if reply:
                self.say(f'WARNING the viewer could not open it: {reply}')
                return
            if proc and proc.poll() is None and time.time() - since < 15:
                self.status.set('The viewer is starting…')
                return
        self.viewer = handoff.new_viewer_id()
        try:
            proc = subprocess.Popen([sys.executable, str(APP_DIR / 'kiot_viewer.py'), '--channel', self.viewer,
                                     '--options', json.dumps(options), *self.opened], cwd=str(APP_DIR))
        except OSError as e:
            messagebox.showerror('Open in Viewer', f'The viewer could not be started: {e}', parent=self)
            return
        self.viewer_started = (proc, time.time())
        self.status.set('The viewer is starting…')
        self.after(4000, lambda: self.check_viewer(proc))

    def check_viewer(self, proc):
        if proc.poll():
            self.say('WARNING the viewer stopped right after its start; run python kiot_viewer.py in a command window '
                     'to see why.')
            self.status.set('The viewer could not be started')
        elif self.status.get() == 'The viewer is starting…':
            self.status.set('Ready')

    def handle_offer(self, paths, sender, _options):
        """In the listening thread: the window's own thread answers."""
        ev, box = threading.Event(), {}
        self.q.put(('offer', paths, sender, ev, box))
        ev.wait(handoff.REPLY_TIMEOUT - 1)
        box['late'] = not ev.is_set()
        return box.get('reply', handoff.BUSY)

    def receive(self, paths, sender, ev, box):
        """Files from a viewer, or from a second start of KIOT: answered first, opened then (opening
        may ask something)."""
        if box.get('late'):
            return
        same = bool(paths) and handoff.same_files(paths, self.opened)
        blocked = self.busy or self.grab_current() is not None
        box['reply'] = handoff.SHOWN if same or not paths else handoff.BUSY if blocked else handoff.OPENED
        ev.set()
        if sender and box['reply'] != handoff.BUSY:
            self.viewer = sender
        if self.state() == 'iconic':
            self.deiconify()
        self.lift()
        self.focus_force()
        if box['reply'] == handoff.OPENED:
            self.after(10, lambda: self.open_inputs(paths))

    # ── log ─────────────────────────────────────────────────────────────────
    def say(self, line):
        self.log.config(state='normal')
        self.log.insert('end', line + '\n', line_tag(line))
        self.log.see('end')
        self.log.config(state='disabled')

    def clear_log(self):
        self.log.config(state='normal')
        self.log.delete('1.0', 'end')
        self.log.config(state='disabled')

    def save_log(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension='.txt', title='Save log',
                                         filetypes=(('Text', '*.txt'), ('All files', '*.*')))
        if p:
            with open(p, 'w', encoding='utf-8') as f:
                f.write(self.log.get('1.0', 'end'))

    # ── window ──────────────────────────────────────────────────────────────
    def save_window(self):
        try:
            kset.update(kset.SETTINGS_FILE, 'window', {
                'geometry': self.geometry(), 'tooltips': 'yes' if self.tooltips_var.get() else 'no',
                'kicad': self.kicad_exe or '', 'last_folder': self.last_dir or ''})
        except OSError:
            pass

    def help(self, name):
        """A document of the KIOT folder in the browser, as a web page (kiot.core.docs_html)."""
        from kiot.core import docs_html
        try:
            docs_html.open_document(APP_DIR, name)
        except (OSError, KeyError) as e:
            messagebox.showerror('Help', f'{name} could not be shown: {e}', parent=self)

    def usage(self):
        from kiot import cli
        messagebox.showinfo('Command line', 'python kiot.py FILE [options]\n\n' + cli.__doc__.split('\n\n', 1)[1].strip()
                            + '\n\npython kiot.py --help lists every option.', parent=self)

    def about(self):
        messagebox.showinfo('About KIOT', f'{LONG_NAME} {VERSION}\n\nConverts {SCOPE} to KiCad 9.\n\n'
                                          f'GNU General Public License version 3 or later.\n{REPOSITORY}',
                            parent=self)

    def on_exit(self):
        if self.busy and not messagebox.askyesno('Exit', 'A conversion is running. Exit anyway?', parent=self):
            return
        self.save_window()
        self.listener.stop()
        self.destroy()


def main():
    ap = argparse.ArgumentParser(prog='kiot_gui.py', description='The KIOT window.')
    ap.add_argument('files', nargs='*', help='a .SCH, or .LIB / .SRC files, or a folder with libraries')
    ap.add_argument('--viewer', help=argparse.SUPPRESS)         # the viewer that starts it
    a = ap.parse_args()
    paths = [os.path.abspath(p) for p in a.files]
    # one KIOT window: files go to the one that is open
    reply = handoff.offer(handoff.WINDOW, paths, a.viewer)
    if reply == handoff.BUSY and paths:
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(TITLE, 'KIOT is busy: try again when it has finished.', parent=root)
    if reply is None:
        App(paths, a.viewer).mainloop()


if __name__ == '__main__':
    main()
