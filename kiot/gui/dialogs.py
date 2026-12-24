# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/gui/dialogs.py -- The KIOT window's dialogs

- TableDialog: all 27 rows of the Template Table in use, read only (View Template Table...);
- FramesDialog: every sheet whose drawing reaches past its frame, at once, before converting
  (grow only, at the frame's ratio), with the hint to choose ORCADSDT.OVL when none is set;
- PartsDialog: every part that libraries of the library folder hold with different symbols,
  at once, before converting: a library per part, each candidate drawn
  (kiot.core.symbol_view).
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from kiot.core.symbol_view import extent, shapes
from kiot.core.templates import SIZE_LETTER, TT_ROWS, default_templates, own_paper, page_for, read_ovl
from kiot.gui.common import GREY, ORANGE, center_over, warning_icon
from kiot.schematic.paper import ratio_frame


def base_table(ovl):
    """OrCAD's Template Table: from the OVL, else the installed defaults. (table, source, error)"""
    if ovl:
        try:
            return read_ovl(ovl), 'OVL', None
        except (OSError, ValueError) as e:
            return default_templates(), 'OrCAD', str(e)
    return default_templates(), 'OrCAD', None


def page_text(L, ww, wh, standard):
    """(paper, margins, enlarged?) shown for a worksheet ww x wh (mils) of letter L."""
    name, pw, ph, scale = page_for(L, ww / 10, wh / 10, standard)
    own = own_paper(L, standard)[0]
    paper = f'{standard.upper()} {name}' if name else \
        f'{pw / 100:.2f} × {ph / 100:.2f}″ (enlarged {own}, prints at {100 / scale:.0f}%)'
    return paper, pw, ph, name is None


def size_rows(tt, sizes, standard, source):
    """One row per size letter: (letter, worksheet, frame, margins, paper, text, from) as shown,
    plus whether the page had to be enlarged."""
    rows = []
    for L in SIZE_LETTER:
        t = tt[L]
        ww, wh = sizes.get(L, (t['Horizontal'], t['Vertical']))
        bw = t['Border Width']
        fw, fh = ww - 2 * bw, wh - 2 * bw
        paper, pw, ph, grown = page_text(L, ww, wh, standard)
        lr, tb = (pw - fw / 10) / 200, (ph - fh / 10) / 200
        rows.append(((L, f'{ww / 1000:.2f} × {wh / 1000:.2f}″', f'{fw / 1000:.2f} × {fh / 1000:.2f}″',
                      f'{lr:.2f} / {tb:.2f}″', paper, f'{t["Label"] / 1000:.3f}″',
                      'ini' if L in sizes else source), grown))
    return rows


class TableDialog(tk.Toplevel):
    """All 27 rows of a Template Table, read only."""

    def __init__(self, parent, tt):
        super().__init__(parent)
        self.title('Template Table (all rows, inches)')
        self.transient(parent)
        tv = ttk.Treeview(self, columns=('row',) + tuple(SIZE_LETTER), show='headings', height=27)
        tv.heading('row', text='Item')
        tv.column('row', width=150)
        for L in SIZE_LETTER:
            tv.heading(L, text=L)
            tv.column(L, width=70, anchor='e')
        for r in TT_ROWS:
            tv.insert('', 'end', values=(r,) + tuple(f'{tt[L][r] / 1000:.3f}' for L in SIZE_LETTER))
        tv.pack(fill='both', expand=True, padx=8, pady=8)
        ttk.Button(self, text='Close', command=self.destroy).pack(pady=(0, 8))
        center_over(self, parent)


# ── the libraries' different symbols ─────────────────────────────────────────

def draw_shapes(canvas, items, width, height, pad=16):
    """Draw kiot.core.symbol_view items on a canvas, scaled to fit width x height."""
    x1, y1, x2, y2 = extent(items)
    s = min((width - 2 * pad) / max(x2 - x1, 1), (height - 2 * pad) / max(y2 - y1, 1), 6)
    ox = (width - (x2 - x1) * s) / 2 - x1 * s
    oy = (height - (y2 - y1) * s) / 2 - y1 * s
    X, Y = (lambda x: ox + x * s), (lambda y: oy + y * s)
    ink, lw = '#8b0000', max(1, round(s / 3))
    for it in items:
        k = it[0]
        if k == 'line':
            canvas.create_line(X(it[1]), Y(it[2]), X(it[3]), Y(it[4]), fill=ink, width=lw, capstyle='round')
        elif k == 'circle':
            _, cx, cy, r, filled = it
            canvas.create_oval(X(cx - r), Y(cy - r), X(cx + r), Y(cy + r), outline=ink, width=lw,
                               fill=ink if filled else '')
        elif k == 'arc':
            _, cx, cy, r, start, ext = it
            canvas.create_arc(X(cx - r), Y(cy - r), X(cx + r), Y(cy + r), start=start, extent=ext,
                              style='arc', outline=ink, width=lw)
        elif k == 'poly':
            pts = [c for x, y in it[1] for c in (X(x), Y(y))]
            canvas.create_polygon(*pts, outline=ink, width=lw, fill='#ffffc2' if not it[2] else ink)
        elif k == 'text':
            _, x, y, text, size, anchor = it
            canvas.create_text(X(x), Y(y), text=text, anchor=anchor, fill='#006400',
                               font=('Courier', max(6, round(size * s * 0.75))))




class PartsDialog(tk.Toplevel):
    """Every part several libraries hold with different symbols, at once. Left: the parts, one
    row per library part (aliases share a row), with the library chosen; middle: the libraries
    that hold the selected part (a number per different symbol: the same number = the same
    symbol); right: the symbol of the selected library. Choosing a library for a part fills it
    in, marked auto, for every open part that library holds; an auto part follows its source
    part until it is chosen itself. Clicking a library chooses it. self.result: {row index: library file name}, or None
    (cancelled)."""

    W, H = 380, 300

    def __init__(self, app, rows, convert=True):
        super().__init__(app)
        self.rows, self.result = rows, None
        self.lib = [r['choice'] for r in rows]
        self.how = ['design' if r['choice'] else '' for r in rows]
        self.src = [None] * len(rows)
        self.title('Choose the libraries')
        self.transient(app)
        self.protocol('WM_DELETE_WINDOW', self.cancel)
        f = ttk.Frame(self, padding=12)
        f.pack(fill='both', expand=True)
        top = ttk.Frame(f)
        top.pack(fill='x')
        warning_icon(top).pack(side='left', anchor='n', padx=(0, 10))
        n = len(rows)
        ttk.Label(top, wraplength=820, justify='left',
                  text=f'{n} part{"s are" if n != 1 else " is"} in several libraries of the library folder, '
                       f'with different symbols, and not in the design\'s own library. Click a part, then the '
                       f'library to take it from: its symbol is shown. A library you choose is filled in (auto) '
                       f'for the other open parts it holds; you can still change each one. The choices are '
                       f'remembered for this design.').pack(side='left', fill='x')
        body = ttk.Frame(f)
        body.pack(fill='both', expand=True, pady=(10, 0))
        left = ttk.Frame(body)
        left.pack(side='left', fill='both', expand=True)
        ttk.Label(left, text='Parts', font=('TkDefaultFont', 9, 'bold')).pack(anchor='w')
        self.tv = ttk.Treeview(left, columns=('part', 'n', 'lib', 'how'), show='headings', height=14,
                               selectmode='browse')
        for c, h, w in (('part', 'Part', 130), ('n', 'Placed', 50), ('lib', 'Library', 150), ('how', '', 54)):
            self.tv.heading(c, text=h, anchor='w')
            self.tv.column(c, width=w, anchor='w', stretch=c == 'part')
        self.tv.tag_configure('open', foreground=ORANGE)
        self.tv.pack(fill='both', expand=True)
        self.tv.bind('<<TreeviewSelect>>', lambda _e: self.on_part())
        mid = ttk.Frame(body)
        mid.pack(side='left', fill='y', padx=10)
        ttk.Label(mid, text='Libraries holding it', font=('TkDefaultFont', 9, 'bold')).pack(anchor='w')
        self.lb = tk.Listbox(mid, width=30, height=14, activestyle='none', exportselection=False,
                             font=('Courier', 10))
        self.lb.pack(fill='y', expand=True)
        self.lb.bind('<<ListboxSelect>>', lambda _e: self.use())
        ttk.Label(mid, text='Click a library to use it.\nSame number: same symbol.', foreground=GREY,
                  justify='left').pack(anchor='w')
        right = ttk.Frame(body)
        right.pack(side='left', fill='both')
        self.head = tk.StringVar()
        ttk.Label(right, textvariable=self.head, font=('TkDefaultFont', 9, 'bold')).pack(anchor='w')
        self.canvas = tk.Canvas(right, width=self.W, height=self.H, bg='white', relief='solid', bd=1,
                                highlightthickness=0)
        self.canvas.pack()
        self.detail = tk.StringVar()
        ttk.Label(right, textvariable=self.detail, foreground=GREY, wraplength=self.W).pack(anchor='w', pady=(4, 0))
        self.convert_var = tk.BooleanVar(value=False)
        self.convert_cb = ttk.Checkbutton(right, text='Show the DeMorgan (convert) body',
                                          variable=self.convert_var, command=self.on_lib)
        self.convert_cb.pack(anchor='w')
        b = ttk.Frame(f)
        b.pack(fill='x', pady=(12, 0))
        self.status = tk.StringVar()
        ttk.Label(b, textvariable=self.status).pack(side='left')
        ttk.Button(b, text='Cancel conversion' if convert else 'Cancel', command=self.cancel).pack(side='right', padx=3)
        self.ok_b = ttk.Button(b, text='Convert' if convert else 'Save the choices', command=self.ok, default='active')
        self.ok_b.pack(side='right', padx=3)
        self.bind('<Escape>', lambda _e: self.cancel())
        for i in range(len(rows)):
            self.tv.insert('', 'end', iid=str(i))
        self.refresh()
        first = next((i for i in range(len(rows)) if not self.lib[i]), 0)
        self.tv.selection_set(str(first))
        self.tv.see(str(first))
        center_over(self, app)
        self.grab_set()

    def libraries(self, i):
        """[(group number, library name, hit)] of row i, in the folder's order."""
        out = []
        for k, (hit, names) in enumerate(self.rows[i]['groups'], start=1):
            for n in names:
                out.append((k, n, hit))
        return sorted(out, key=lambda t: t[1].upper())

    def refresh(self):
        for i, r in enumerate(self.rows):
            how = {'chosen': 'chosen', 'auto': 'auto', 'design': 'earlier'}.get(self.how[i], '')
            self.tv.item(str(i), values=(' / '.join(r['names']), r['placed'], self.lib[i] or '—', how),
                         tags=() if self.lib[i] else ('open',))
        left = sum(1 for x in self.lib if not x)
        self.status.set(f'{left} part{"s" if left != 1 else ""} still to choose' if left else
                        'Every part has a library.')
        self.ok_b.state(['disabled'] if left else ['!disabled'])

    def row(self):
        sel = self.tv.selection()
        return int(sel[0]) if sel else None

    def on_part(self):
        i = self.row()
        if i is None:
            return
        self.lb.delete(0, 'end')
        libs = self.libraries(i)
        pick = None
        for k, (g, n, _) in enumerate(libs):
            self.lb.insert('end', f' {g}  {n}')
            if self.lib[i] and n.upper() == self.lib[i].upper():
                pick = k
        if pick is None:
            self.canvas.delete('all')
            self.head.set(' / '.join(self.rows[i]['names']))
            self.canvas.create_text(self.W // 2, self.H // 2, text='Click a library to use it',
                                    fill=GREY)
            self.detail.set(self.placed_text(self.rows[i]))
            self.convert_cb.state(['disabled'])
            return
        self.lb.selection_set(pick)
        self.lb.see(pick)
        self.on_lib()

    def on_lib(self):
        i, sel = self.row(), self.lb.curselection()
        if i is None or not sel:
            return
        g, n, (lib, part, name) = self.libraries(i)[sel[0]]
        has_convert = bool(part.get('convert'))
        self.convert_cb.state(['!disabled'] if has_convert else ['disabled'])
        self.head.set(f'{name} in {n}')
        self.canvas.delete('all')
        draw_shapes(self.canvas, shapes(part, self.convert_var.get() and has_convert), self.W, self.H)
        pins = [p for p in part['pins'] if p['type'] != 'PWR']
        pwr = [p['name'] for p in part['pins'] if p['type'] == 'PWR']
        r = self.rows[i]
        self.detail.set(f'Body {part["x"] / 10:g} × {part["y"] / 10:g}″, {len(pins)} pins'
                        + (f', hidden power pins {", ".join(pwr)}' if pwr else '')
                        + f', {part["ppp"]} part{"s" if part["ppp"] != "1" else ""} per package'
                        + (', DeMorgan body' if has_convert else '') + '. ' + self.placed_text(r))

    @staticmethod
    def placed_text(r):
        """Where the part is placed: its references per sheet."""
        refs = r.get('refs') or {}
        cut = lambda rr: ', '.join(rr[:12]) + (f' and {len(rr) - 12} more' if len(rr) > 12 else '')
        where = '; '.join(f'{cut(refs[s])} on {s}' for s in r['sheets'] if refs.get(s)) or \
            ', '.join(r['sheets'])
        return f'Placed {r["placed"]}×: {where}.'

    def holds(self, j, libname):
        return any(libname.upper() == n.upper() for _, names in self.rows[j]['groups'] for n in names)

    def use(self):
        i, sel = self.row(), self.lb.curselection()
        if i is None or not sel:
            return
        lib = self.libraries(i)[sel[0]][1]
        self.lib[i], self.how[i], self.src[i] = lib, 'chosen', None
        for j in range(len(self.rows)):
            if j == i:
                continue
            if not self.lib[j] or (self.how[j] == 'auto' and self.src[j] == i):
                if self.holds(j, lib):
                    self.lib[j], self.how[j], self.src[j] = lib, 'auto', i
                elif self.how[j] == 'auto':
                    self.lib[j], self.how[j], self.src[j] = None, '', None
        self.refresh()
        self.on_lib()

    def ok(self):
        if any(not x for x in self.lib):
            return
        self.result = {i: lib for i, lib in enumerate(self.lib)}
        self.grab_release()
        self.destroy()

    def cancel(self):
        self.result = None
        self.grab_release()
        self.destroy()


# ── the library folder of a design ────────────────────────────────────────────

class LibraryFolderDialog(tk.Toplevel):
    """The library folder of a design and whether its subfolders count. auto: opened by itself
    because the design has no library of its own. self.result: (folder, subfolders), 'none'
    (auto: open without libraries) or None (cancelled)."""

    def __init__(self, app, design, folder, subfolders, auto):
        super().__init__(app)
        self.result = 'none' if auto else None
        self.title('Library folder')
        self.transient(app)
        self.resizable(False, False)
        self.protocol('WM_DELETE_WINDOW', self.cancel)
        f = ttk.Frame(self, padding=14)
        f.pack(fill='both', expand=True)
        top = ttk.Frame(f)
        top.pack(fill='x')
        base = os.path.splitext(os.path.basename(design))[0]
        if auto:
            warning_icon(top).pack(side='left', anchor='n', padx=(0, 10))
            text = (f'There is no {base}.LIB or {base}.SRC next to the schematic, so the parts of this design '
                    f'must come from a library folder: its .LIB files, or its .SRC files when it has no .LIB.')
        else:
            text = (f'The folder whose libraries the parts of {base} are taken from: its .LIB files, or its '
                    f'.SRC files when it has no .LIB. The design\'s own {base}.LIB (or .SRC) always comes first.')
        ttk.Label(top, text=text, wraplength=560, justify='left').pack(side='left', fill='x')
        row = ttk.Frame(f)
        row.pack(fill='x', pady=(12, 0))
        ttk.Label(row, text='Library folder:').pack(side='left')
        self.folder_var = tk.StringVar(value=folder)
        ttk.Entry(row, textvariable=self.folder_var, width=56).pack(side='left', padx=6, fill='x', expand=True)
        self.browse_b = ttk.Button(row, text='Browse…', command=self.browse)
        self.browse_b.pack(side='left')
        self.sub_var = tk.BooleanVar(value=subfolders)
        ttk.Checkbutton(f, text='Include subfolders (at any depth; a library there is named with its path, '
                                'e.g. OLDLIB/DISCRETE.LIB)', variable=self.sub_var).pack(anchor='w', pady=(8, 0))
        b = ttk.Frame(f)
        b.pack(anchor='e', pady=(14, 0))
        ttk.Button(b, text='Use this folder', command=self.ok, default='active').pack(side='left', padx=3)
        ttk.Button(b, text='Open without libraries' if auto else 'Cancel', command=self.cancel).pack(side='left', padx=3)
        self.bind('<Return>', lambda _e: self.ok())
        self.bind('<Escape>', lambda _e: self.cancel())
        self.auto = auto
        center_over(self, app)
        self.browse_b.focus_set()
        self.grab_set()

    def browse(self):
        p = filedialog.askdirectory(parent=self, title='Library folder', initialdir=self.folder_var.get() or None)
        if p:
            self.folder_var.set(os.path.abspath(p))

    def ok(self):
        p = self.folder_var.get().strip()
        if not os.path.isdir(p):
            messagebox.showerror('Library folder', f'Not a folder:\n{p}', parent=self)
            return
        self.finish((os.path.abspath(p), self.sub_var.get()))

    def cancel(self):
        self.finish('none' if self.auto else None)

    def finish(self, result):
        self.result = result
        self.grab_release()
        self.destroy()


# ── a library that is already there ──────────────────────────────────────────

class ReplaceDialog(tk.Toplevel):
    """Replace a converted library already in the library folder? self.result: 'yes', 'all'
    (this one and every other one of this run), 'no' (skip it) or 'cancel' (stop the run)."""

    def __init__(self, app, text, more):
        super().__init__(app)
        self.result = 'cancel'
        self.title('Replace library?')
        self.transient(app)
        self.resizable(False, False)
        self.protocol('WM_DELETE_WINDOW', lambda: self.finish('cancel'))
        f = ttk.Frame(self, padding=14)
        f.pack(fill='both', expand=True)
        top = ttk.Frame(f)
        top.pack(fill='x')
        warning_icon(top).pack(side='left', anchor='n', padx=(0, 10))
        ttk.Label(top, text=text, justify='left', wraplength=560).pack(side='left', fill='x')
        b = ttk.Frame(f)
        b.pack(anchor='e', pady=(14, 0))
        ttk.Button(b, text='Replace', command=lambda: self.finish('yes'), default='active').pack(side='left', padx=3)
        if more:
            ttk.Button(b, text='Replace all', command=lambda: self.finish('all')).pack(side='left', padx=3)
        ttk.Button(b, text='Skip', command=lambda: self.finish('no')).pack(side='left', padx=3)
        ttk.Button(b, text='Cancel', command=lambda: self.finish('cancel')).pack(side='left', padx=3)
        self.bind('<Return>', lambda _e: self.finish('yes'))
        self.bind('<Escape>', lambda _e: self.finish('cancel'))
        center_over(self, app)
        self.grab_set()

    def finish(self, result):
        self.result = result
        self.grab_release()
        self.destroy()


# ── every sheet that doesn't fit its frame ───────────────────────────────────

class FramesDialog(tk.Toplevel):
    """Every sheet whose drawing reaches past OrCAD's frame, at once. Per sheet the new frame:
    the width can be raised (the height follows the frame's ratio), never lowered below what
    the drawing needs; the page it gives is shown. self.result: ('grow', {sheet: (w, h)}),
    ('keep', None), ('ovl', path) or ('cancel', None); self.remember: the tick."""

    def __init__(self, app, infos, ovl_set):
        super().__init__(app)
        self.infos = infos
        self.result, self.remember = ('cancel', None), False
        self.title("Drawings that don't fit their sheet")
        self.transient(app)
        self.resizable(False, False)
        self.protocol('WM_DELETE_WINDOW', self.cancel)
        f = ttk.Frame(self, padding=14)
        f.pack(fill='both', expand=True)
        top = ttk.Frame(f)
        top.pack(fill='x')
        warning_icon(top).pack(side='left', anchor='n', padx=(0, 10))
        n = len(infos)
        ttk.Label(top, wraplength=720, justify='left',
                  text=f'The drawing of {n} sheet{"s" if n != 1 else ""} reaches past OrCAD\'s frame for its '
                       f'size. The frame then grows at its own width-to-height ratio; you can make it wider '
                       f'(the height follows), never narrower than the drawing needs.').pack(side='left', fill='x')
        if not ovl_set:
            hint = ttk.Frame(f, padding=(0, 8, 0, 0))
            hint.pack(fill='x')
            ttk.Label(hint, wraplength=760, justify='left', foreground=ORANGE,
                      text="No ORCADSDT.OVL is selected, so these are OrCAD's installed sizes. The sheets may "
                           "have been drawn with another Template Table: choose the ORCADSDT.OVL of the OrCAD "
                           "they were drawn with, and the conversion starts again with its sizes.").pack(anchor='w')
            ttk.Button(hint, text='Choose ORCADSDT.OVL…', command=self.choose_ovl).pack(anchor='w', pady=(4, 0))
        g = ttk.Frame(f)
        g.pack(fill='x', pady=(12, 6))
        for c, h in enumerate(('Sheet', 'Size', "OrCAD's frame", 'Drawing reaches', 'New frame width',
                               'Height', 'Page')):
            ttk.Label(g, text=h, font=('TkDefaultFont', 9, 'bold')).grid(row=0, column=c, sticky='w', padx=5)
        self.vars, self.heights, self.pages, self.page_labels = [], [], [], []
        for r, info in enumerate(infos, start=1):
            (fw, fh), (ex, ey), (nw, nh) = info['frame'], info['reach'], info['proposal']
            ttk.Label(g, text=info['sheet']).grid(row=r, column=0, sticky='w', padx=5, pady=1)
            ttk.Label(g, text=info['letter']).grid(row=r, column=1, sticky='w', padx=5)
            ttk.Label(g, text=f'{fw / 100:.2f} × {fh / 100:.2f}″').grid(row=r, column=2, sticky='w', padx=5)
            ttk.Label(g, text=f'{ex / 100:.2f} × {ey / 100:.2f}″').grid(row=r, column=3, sticky='w', padx=5)
            v = tk.StringVar(value=f'{nw / 100:.2f}')
            ttk.Entry(g, textvariable=v, width=7, justify='right').grid(row=r, column=4, sticky='w', padx=5)
            h, pg = tk.StringVar(), tk.StringVar()
            ttk.Label(g, textvariable=h).grid(row=r, column=5, sticky='w', padx=5)
            pl = tk.Label(g, textvariable=pg, anchor='w')
            pl.grid(row=r, column=6, sticky='w', padx=5)
            self.page_labels.append((pl, pl.cget('fg')))
            self.vars.append(v)
            self.heights.append(h)
            self.pages.append(pg)
            v.trace_add('write', lambda *_: self.update_result())
        self.remember_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text='Remember for this design: per size letter, the largest new worksheet '
                                '(every sheet of that size then gets it)',
                        variable=self.remember_var).pack(anchor='w', pady=(6, 0))
        b = ttk.Frame(f)
        b.pack(anchor='e', pady=(14, 0))
        ttk.Button(b, text='Grow and continue', command=self.grow, default='active').pack(side='left', padx=3)
        ttk.Button(b, text="Keep OrCAD's frames", command=lambda: self.finish(('keep', None))).pack(side='left', padx=3)
        ttk.Button(b, text='Cancel conversion', command=self.cancel).pack(side='left', padx=3)
        self.bind('<Return>', lambda _e: self.grow())
        self.bind('<Escape>', lambda _e: self.cancel())
        self.update_result()
        center_over(self, app)
        self.grab_set()

    def value(self, k):
        info = self.infos[k]
        try:
            w = round(float(self.vars[k].get()) * 100)
        except ValueError:
            return None
        nw, nh = info['proposal']
        if w < nw:
            return None
        fw, fh = info['frame']
        w, h = ratio_frame(fw, fh, w)
        return w, max(h, nh)

    def update_result(self):
        for k, info in enumerate(self.infos):
            v = self.value(k)
            if v is None:
                self.heights[k].set('')
                self.pages[k].set(f'at least {info["proposal"][0] / 100:.2f}″ wide')
                continue
            self.heights[k].set(f'{v[1] / 100:.2f}″')
            bw, std, L = info['border'], info['standard'], info['letter']
            name, pw, ph, scale = page_for(L, v[0] + 2 * bw, v[1] + 2 * bw, std)
            own = own_paper(L, std)[0]
            self.pages[k].set(f'{std.upper()} {name}' if name else
                              f'{std.upper()} {own} +{(scale - 1) * 100:.0f}%  ({pw / 100:.2f} × {ph / 100:.2f}″)')
            pl, fg = self.page_labels[k]
            pl.config(fg=fg if name else ORANGE)

    def finish(self, result):
        self.result = result
        self.remember = self.remember_var.get()
        self.grab_release()
        self.destroy()

    def grow(self):
        vals = [self.value(k) for k in range(len(self.infos))]
        if any(v is None for v in vals):
            messagebox.showerror('Frame size', 'A frame can only grow: enter at least the width shown.',
                                 parent=self)
            return
        self.finish(('grow', {info['sheet']: v for info, v in zip(self.infos, vals)}))

    def choose_ovl(self):
        p = filedialog.askopenfilename(parent=self, title='ORCADSDT.OVL',
                                       filetypes=(('OrCAD overlay', '*.OVL *.ovl'), ('All files', '*.*')))
        if not p:
            return
        try:
            read_ovl(p)
        except (OSError, ValueError) as e:
            messagebox.showerror('ORCADSDT.OVL', str(e), parent=self)
            return
        self.finish(('ovl', os.path.abspath(p)))

    def cancel(self):
        self.finish(('cancel', None))
