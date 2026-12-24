# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/window.py -- The KIOT Viewer's window (python kiot_viewer.py)

Two views in one window: a design's sheets (layers, sheets, components and nets on the left) and
libraries (their parts, the pins and data of one, and its devices and forms above the drawing).
Reading is kiot.viewer.document's, drawing kiot.viewer.canvas's; the converter's window is
reached through kiot.core.handoff. docs/VIEWER.md is the manual.
"""
import argparse
import json
import os
import subprocess
import sys

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCursor, QIcon, QKeySequence, QColor, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QProgressDialog, QPushButton, QSplitter, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QTabWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from kiot import APP_DIR, NAME, REPOSITORY, VERSION
from kiot.core import handoff
from kiot.core import settings as kset
from kiot.viewer import colours as vcol, render, settings as vset
from kiot.viewer.canvas import Canvas
from kiot.viewer.document import Design, LibrarySet, kind_of
from kiot.viewer.icons import icon_bytes
from kiot.viewer.netlist import netlist, tango, write_tango
from kiot.viewer.nets import Part, name_key
from kiot.viewer.panels import (PART_LAYERS, SHEET_LAYERS, ExportDialog, LayerPanel, LibraryFolderDialog, NetlistDialog,
                                TextDialog, defaults, effective, mono_css)
from kiot.viewer.scene import (PartScene, child_path, devices, dos, library_pins, shape_box, union)

TITLE = f'{NAME} Viewer'
SNAPS = (0, 1, 5, 10, 50, 100)                      # OrCAD units
WIDTHS = (5, 7, 10, 12, 15, 20)                     # mil
MAX_HITS = 300
PIN_TYPES = {'IN': 'input', 'OUT': 'output', 'I/O': 'bidirectional', 'OC': 'open collector', 'OE': 'open emitter',
             'PAS': 'passive', 'HIZ': 'tri-state', 'PWR': 'power'}
LIST = ('{background:#1e1e1e;color:#cccccc;border:1px solid #444;font-size:12px;}')
STYLE = ('QMainWindow{background:#252526;} #pane{background:#252526;} #pane QLabel{color:#cccccc;font-size:12px;}'
         f'QTreeWidget{LIST} QTreeWidget::item:selected{{background:#f0f0f0;color:#101010;}}'
         f'QTableWidget{LIST} QTableWidget{{gridline-color:#333;}}'
         'QHeaderView::section{background:#2d2d2d;color:#ccc;border:none;padding:2px;}'
         'QTabWidget::pane{border:1px solid #444;} QTabBar::tab{background:#2d2d2d;color:#ccc;padding:3px 8px;}'
         'QTabBar::tab:selected{background:#1e1e1e;color:#fff;}'
         '#filter{background:#1e1e1e;color:#ccc;border:1px solid #444;padding:2px;}'
         '#tools{background:#2d2d30;} #tools QLabel{color:white;}'
         '#tools QToolButton{border:none;padding:3px;} #tools QToolButton:hover{background:#45454a;}'
         '#tools QToolButton:checked{background:#0e639c;} #tools QToolButton:disabled{background:none;}'
         '#tools QPushButton,#partbar QPushButton{color:white;background:#3a3a3e;border:1px solid #666;padding:3px 9px;}'
         '#tools QPushButton{border-radius:3px;} #tools QPushButton:hover,#partbar QPushButton:hover{background:#48484e;}'
         '#tools QPushButton:disabled{color:#777;}'
         '#partbar QPushButton:checked{background:#0e639c;} #partbar{background:#252526;} #partbar QLabel{color:white;}'
         '#status{background:#141428;} #status QLabel{color:#9cdcfe;font-size:11px;}'
         'QSplitter::handle{background:#555;}')


class Tree(QTreeWidget):
    """A list whose letter keys stay the window's (F, C, B, Q ...)."""

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setUniformRowHeights(True)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.header().setStretchLastSection(False)      # as wide as the longest line: a scroll bar when needed
        self.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.header().setResizeContentsPrecision(-1)
        self.setTextElideMode(Qt.ElideNone)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.header().setMinimumSectionSize(self.viewport().width())    # the selection bar across the pane

    def scrollTo(self, index, hint=QAbstractItemView.EnsureVisible):
        """Up or down only: a long line stays where it was scrolled to."""
        bar = self.horizontalScrollBar()
        at = bar.value()
        super().scrollTo(index, hint)
        bar.setValue(at)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_PageUp, Qt.Key_PageDown,
                       Qt.Key_Home, Qt.Key_End, Qt.Key_Return, Qt.Key_Enter):
            super().keyPressEvent(e)
        else:
            e.ignore()


def segment_distance(x, y, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    d = dx * dx + dy * dy
    t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / d)) if d else 0
    return ((x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2) ** 0.5


def pick(scene, x, y, px, shown):
    """(objects right at a point, objects within a few pixels of it), each the likeliest first:
    lines, then texts, ports and power objects, then parts (the smallest first), then sheet
    symbols. px: the size of a pixel, OrCAD units."""
    found = []                  # (distance, kind, size, owner)
    for it in scene.items:
        o, s = it.owner, it.shape
        if not o or not shown.get(it.layer, True):
            continue
        if s[0] == 'line' and o[0] not in ('part', 'sheet', 'power'):
            found.append((segment_distance(x, y, *s[1:5]) - 0.5, 0, 0, o))
            continue
        a, b, c, d = shape_box(s)
        found.append((max(a - x, x - c, b - y, y - d, 0), {'part': 2, 'sheet': 3}.get(o[0], 1), (c - a) * (d - b), o))
    if shown.get('body', True):
        for i, (a, b, c, d) in enumerate(scene.boxes):
            if a <= x <= c and b <= y <= d:
                found.append((0, 2, (c - a) * (d - b), ('part', i)))
    found.sort(key=lambda f: f[1:3] + f[:1])
    return [list(dict.fromkeys(f[3] for f in found if f[0] <= n * px)) for n in (1.5, 5)]


class Window(QMainWindow):
    received = Signal(list, object, dict)       # from the converter, by the listening thread

    def __init__(self, viewer_id):
        super().__init__()
        self.viewer_id = viewer_id
        self.design = None              # the design open
        self.set = None                 # the libraries open (a design's own, or on their own)
        self.set_paths = []             # the files or folder they were opened from
        self.mode = 'sheet'
        self.path = None                # the sheet shown
        self.part = None                # (library, part, name) shown
        self.device, self.form = 1, 'both'
        self.selected = None            # ('net', id) / ('part', i) / ('sheet', i)
        self.history = []
        self._index = None              # what Find searches
        self._filling = False
        self.theme = vset.get('window', 'theme', 'dark')
        self.theme = self.theme if self.theme in ('dark', 'light') else 'dark'
        self.tooltips = vset.get('window', 'tooltips', 'yes') == 'yes'
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)
        self._build()
        self._menus()
        self.received.connect(self.receive)
        self.filter_tips()
        self.resize(1360, 900)
        try:
            w, h, x, y = (int(v) for v in vset.get('window', 'geometry').split(','))
            self.resize(w, h)
            if any(s.availableGeometry().contains(x + 40, y + 40) for s in QApplication.screens()):
                self.move(x, y)
        except ValueError:
            pass
        if vset.get('window', 'maximized') == 'yes':
            self.setWindowState(Qt.WindowMaximized)
        self.show_mode()

    # ── building ────────────────────────────────────────────────────────────
    def icon(self, name):
        pm = QPixmap()
        pm.loadFromData(icon_bytes(name))
        return QIcon(pm)

    def _tool(self, name, tip, slot, check=False):
        b = QToolButton()
        b.setIcon(self.icon(name))
        b.setIconSize(QSize(20, 20))
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCheckable(check)
        b.clicked.connect(slot)
        self.tools.addWidget(b)
        return b

    def _sep(self):
        f = QFrame()
        f.setFixedSize(1, 20)
        f.setStyleSheet('background:#777;')
        self.tools.addSpacing(3)
        self.tools.addWidget(f)
        self.tools.addSpacing(3)

    def _combo(self, label, entries, value, slot, tip):
        self.tools.addWidget(QLabel(f' {label}:'))
        c = QComboBox()
        for text, data in entries:
            c.addItem(text, data)
        c.setCurrentIndex(max(c.findData(value), 0))
        c.setToolTip(tip)
        c.setFocusPolicy(Qt.ClickFocus)
        c.currentIndexChanged.connect(slot)
        self.tools.addWidget(c)
        return c

    def _build(self):
        body = QWidget()
        self.setCentralWidget(body)
        col = QVBoxLayout(body)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        bar = QWidget(objectName='tools')
        self.tools = QHBoxLayout(bar)
        self.tools.setContentsMargins(6, 3, 6, 3)
        self.tools.setSpacing(4)
        self._tool('open', 'Open a schematic or libraries (Ctrl+O)', self.browse)
        self._sep()
        self.exports = [self._tool('export_png', 'Export as PNG…', lambda: self.export('PNG')),
                        self._tool('export_svg', 'Export as SVG…', lambda: self.export('SVG')),
                        self._tool('export_pdf', 'Export as PDF…', lambda: self.export('PDF'))]
        self._sep()
        self.converter = QPushButton(self.icon('launch_gui'), 'Open in Converter')
        self.converter.setToolTip('Open this design, or these libraries, in the KIOT window to convert them')
        self.converter.setFocusPolicy(Qt.NoFocus)
        self.converter.clicked.connect(self.open_in_converter)
        self.tools.addWidget(self.converter)
        self._sep()
        self._tool('fit_sheet', 'Fit the whole sheet or part in the window', lambda: self.canvas.fit())
        self._tool('origin', "Bring OrCAD's origin (0,0) to the middle (O)", lambda: self.canvas.show_origin())
        self._sep()
        self.cross = self._tool('crosshair', 'Full-size crosshair (C)', self.toggle_crosshair, True)
        self._sep()
        self.theme_button = self._tool('theme_' + self.theme, 'Black or white background (T)', self.toggle_theme)
        self._sep()
        self.units = vset.get('window', 'units', 'in')
        self.units = self.units if self.units in ('in', 'mm') else 'in'
        snap = int(vset.number('window', 'snap', 10, 0, 100))
        self.snap = self._combo('Snap', [('', s) for s in SNAPS], snap, self.snap_changed,
                                'The grid the cursor jumps to (+ and −)')
        self.unit = self._combo('Units', [('inch', 'in'), ('mm', 'mm')], self.units, self.units_changed,
                                'The units of Snap and Line width, and the first line of the coordinates')
        self._name_snaps()
        width = int(vset.number('window', 'line_width', 5, 5, 20))
        self.width_ = self._combo('Line width', [(f'{w} mil', w) for w in WIDTHS], width, self.width_changed,
                                  'The width of the lines, on screen and in the exports; a bus is three times as wide')
        self._name_widths()
        self._sep()
        self.tools.addWidget(QLabel(' Find:'))
        self.find = QLineEdit()
        self.find.setMaximumWidth(260)
        self.find.setMinimumWidth(120)
        self.find.setClearButtonEnabled(True)
        self.find.setToolTip('Find in every sheet of the design, or in the libraries (Ctrl+F); Enter or ↓ for the next')
        self.find.textChanged.connect(self.search)
        self.find.installEventFilter(self)
        self.tools.addWidget(self.find, 1)
        self.tools.addStretch(1)
        col.addWidget(bar)

        self.split = QSplitter(Qt.Horizontal)
        self.split.setHandleWidth(3)
        col.addWidget(self.split, 1)
        self.pane = QStackedWidget(objectName='pane')
        self.pane.addWidget(self._sheet_pane())
        self.pane.addWidget(self._library_pane())
        self.split.addWidget(self.pane)
        right = QWidget()
        rcol = QVBoxLayout(right)
        rcol.setContentsMargins(0, 0, 0, 0)
        rcol.setSpacing(0)
        self.partbar = QWidget(objectName='partbar')
        self.partrow = QHBoxLayout(self.partbar)
        self.partrow.setContentsMargins(10, 5, 10, 5)
        self.partrow.setSpacing(4)
        rcol.addWidget(self.partbar)
        self.canvas = Canvas()
        self.canvas.snap = float(self.snap.currentData())
        self.canvas.line_width = self.width_.currentData() / 10
        self.canvas.crosshair = vset.get('window', 'crosshair') == 'yes'
        self.cross.setChecked(self.canvas.crosshair)
        self.canvas.moved.connect(self.show_position)
        self.canvas.clicked.connect(self.on_click)
        self.canvas.double_clicked.connect(self.on_double_click)
        self.canvas.context.connect(self.on_context)
        rcol.addWidget(self.canvas, 1)
        self.split.addWidget(right)
        self.split.setStretchFactor(1, 1)
        self.split.setCollapsible(1, False)
        self.split.setSizes([int(vset.number('window', 'pane', 250, 150, 900)), 1100])

        status = QWidget(objectName='status')
        row = QHBoxLayout(status)
        row.setContentsMargins(12, 5, 12, 5)
        self.position, self.info = QLabel(), QLabel()
        for l in (self.position, self.info):
            l.setStyleSheet(mono_css())
        row.addWidget(self.position)
        row.addStretch()
        row.addWidget(self.info)
        col.addWidget(status)

        self.hits = QListWidget(self)
        self.hits.setStyleSheet('QListWidget{background:#1e1e1e;color:#ddd;border:1px solid #888;font-size:12px;}'
                                'QListWidget::item:selected{background:#0e639c;color:white;}')
        self.hits.setFocusPolicy(Qt.NoFocus)
        self.hits.itemClicked.connect(lambda _i: (self.go_hit(), self.hits.hide()))
        self.hits.hide()

    def _pane(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(3)
        return w, lay

    def _sheet_pane(self):
        w, lay = self._pane()
        self.layers = LayerPanel(SHEET_LAYERS, vset.layers('layers', defaults(SHEET_LAYERS)))
        self.layers.changed.connect(self.layers_changed)
        lay.addWidget(self.layers)
        lay.addSpacing(4)
        lay.addWidget(QLabel('<b>Sheets</b>'))
        self.sheets = Tree()
        self.sheets.currentItemChanged.connect(self.on_sheet_item)
        lay.addWidget(self.sheets, 1)
        self.tabs = QTabWidget()
        self.components, self.netlist = Tree(), Tree()
        for t in (self.components, self.netlist):
            t.setRootIsDecorated(False)
        self.components.currentItemChanged.connect(self.on_component)
        self.components.itemClicked.connect(lambda i, _c: self.on_component(i))
        self.netlist.currentItemChanged.connect(self.on_net_item)
        self.netlist.itemClicked.connect(lambda i, _c: self.on_net_item(i))
        self.netlist.itemDoubleClicked.connect(self.on_net_double)
        self.tabs.addTab(self.components, 'Components')
        self.tabs.addTab(self.netlist, 'Nets')
        b = self.netlist_button = QPushButton('Netlist…')
        b.setToolTip("The netlist of the whole design in the Tango format, to read or to export (Ctrl+N)")
        b.setFocusPolicy(Qt.NoFocus)
        b.setStyleSheet('QPushButton{background:#2d2d2d;color:#ccc;border:1px solid #555;padding:1px 7px;}'
                        'QPushButton:hover{background:#45454a;}')
        b.clicked.connect(self.show_netlist)
        self.tabs.setCornerWidget(b)
        lay.addWidget(self.tabs, 4)
        return w

    def _library_pane(self):
        w, lay = self._pane()
        lay.addWidget(QLabel('<b>Libraries</b>'))
        self.filter = QLineEdit(objectName='filter')
        self.filter.setPlaceholderText('filter parts…')
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.filter_parts)
        lay.addWidget(self.filter)
        self.parts = Tree()
        self.parts.currentItemChanged.connect(self.on_part_item)
        lay.addWidget(self.parts, 1)
        self.part_layers = LayerPanel(PART_LAYERS, vset.layers('layers library', defaults(PART_LAYERS)))
        self.part_layers.changed.connect(self.layers_changed)
        lay.addWidget(self.part_layers)
        tabs = QTabWidget()
        self.pins = QTableWidget(0, 4)
        self.pins.setHorizontalHeaderLabels(['Pin', 'Name', 'Type', 'Shape'])
        self.pins.verticalHeader().hide()
        self.pins.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.pins.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.pins.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for c, wd in ((0, 38), (2, 50), (3, 66)):
            self.pins.setColumnWidth(c, wd)
        self.partinfo = QLabel()
        self.partinfo.setWordWrap(True)
        self.partinfo.setAlignment(Qt.AlignTop)
        self.partinfo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.partinfo.setStyleSheet('padding:4px;')
        tabs.addTab(self.pins, 'Pins')
        tabs.addTab(self.partinfo, 'Part info')
        tabs.setFixedHeight(200)
        lay.addWidget(tabs)
        return w

    def _menus(self):
        def act(menu, text, slot, key=None):
            a = QAction(text, self)
            a.triggered.connect(lambda _c=False: slot())
            if key:
                a.setShortcut(QKeySequence(key))
            menu.addAction(a)
            return a
        m = self.menuBar().addMenu('&File')
        act(m, 'Open…', self.browse, 'Ctrl+O')
        act(m, 'Open library folder…', self.browse_folder)
        self.recent = m.addMenu('Open Recent')
        self.recent.aboutToShow.connect(self._recent_menu)
        m.addSeparator()
        self.folder_action = act(m, "Library folder…", self.change_folder)
        self.reload_action = act(m, 'Reload', self.reload, 'F5')
        m.addSeparator()
        self.export_actions = [act(m, f'Export as {f}…', lambda f=f: self.export(f)) for f in ('PNG', 'SVG', 'PDF')]
        m.addSeparator()
        act(m, 'Exit', self.close, 'Ctrl+Q')
        m = self.menuBar().addMenu('&View')
        self.back_action = act(m, 'Back\tB', self.back)
        act(m, 'Fit\tF', self.fit)
        m.addSeparator()
        self.pane_action = act(m, 'Side pane', lambda: self.pane.setVisible(self.pane_action.isChecked()))
        self.pane_action.setCheckable(True)
        self.pane_action.setChecked(True)
        self.tips_action = act(m, 'Show tooltips', self.toggle_tips)
        self.tips_action.setCheckable(True)
        self.tips_action.setChecked(self.tooltips)
        m.addSeparator()
        self.info_action = act(m, 'Schematic info…', self.show_info)
        self.netlist_action = act(m, 'Netlist…', self.show_netlist, 'Ctrl+N')
        self.messages_action = act(m, 'Reading messages…', self.show_messages)
        m = self.menuBar().addMenu('&Help')
        act(m, 'Viewer documentation', lambda: self.help('docs/VIEWER.md'), 'F1')
        act(m, 'KIOT help', lambda: self.help('README.md'))
        act(m, 'Shortcuts…', lambda: TextDialog(self, 'Shortcuts', SHORTCUTS, 560, 460).exec())
        m.addSeparator()
        act(m, 'About', self.about)
        a = QAction(self)
        a.setShortcut(QKeySequence('Ctrl+F'))
        a.triggered.connect(lambda: (self.find.setFocus(), self.find.selectAll()))
        self.addAction(a)

    def _recent_menu(self):
        self.recent.clear()
        for p in vset.recent():
            a = self.recent.addAction(p.replace('&', '&&'))
            a.triggered.connect(lambda _c=False, p=p: self.open_recent(p))
        if not self.recent.isEmpty():
            self.recent.addSeparator()
            self.recent.addAction('Clear list').triggered.connect(lambda _c=False: vset.put_recent([]))
        else:
            self.recent.addAction('(none)').setEnabled(False)

    # ── opening ─────────────────────────────────────────────────────────────
    def _start_folder(self):
        r = next((os.path.dirname(p) if not os.path.isdir(p) else p for p in vset.recent()), '')
        return r if os.path.isdir(r) else ''

    def browse(self):
        ps, _ = QFileDialog.getOpenFileNames(self, 'Open', self._start_folder(),
                                             'OrCAD SDT III (*.SCH *.sch *.LIB *.lib *.SRC *.src);;'
                                             'Schematics (*.SCH *.sch);;Libraries (*.LIB *.lib *.SRC *.src);;All files (*)')
        if ps:
            self.open_paths(ps)

    def browse_folder(self):
        p = QFileDialog.getExistingDirectory(self, 'Open the libraries of a folder', self._start_folder())
        if p:
            self.open_paths([os.path.normpath(p)])

    def open_recent(self, p):
        if os.path.exists(p):
            self.open_paths([p])
        else:
            QMessageBox.warning(self, TITLE, f'No longer there:\n{p}')
            vset.put_recent([q for q in vset.recent() if q != p])

    def open_paths(self, paths, options=None):
        """A schematic, or libraries, or a folder of libraries."""
        sch = [p for p in paths if kind_of(p) == 'design']
        bad = [p for p in paths if kind_of(p) == 'other' or not os.path.exists(p)]
        if bad:
            QMessageBox.warning(self, TITLE, 'Not an OrCAD SDT III schematic (.SCH) or library (.LIB, .SRC):\n'
                                + '\n'.join(bad[:10]))
            return False
        if len(sch) > 1 or (sch and len(paths) > 1):
            QMessageBox.warning(self, TITLE, 'Open one schematic (its other sheets are found by themselves), or one or '
                                             'more libraries.')
            return False
        return self.open_design(sch[0], options) if sch else self.open_libraries(paths)

    def open_design(self, path, options=None, keep=None):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            d = Design(path, options)
            d.scene(d.paths[0])                 # a file that isn't a schematic fails here
            d.scenes = {}
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, TITLE, f'{os.path.basename(path)} is not read as an OrCAD SDT III schematic:\n'
                                              f'{e or type(e).__name__}')
            return False
        QApplication.restoreOverrideCursor()
        where = d.folder()
        if where is None:
            last = vset.get('libraries', 'last') or kset.window_get('library_folder')
            last = last if last and os.path.isdir(last) else os.path.dirname(d.root)
            sub = vset.get('libraries', 'last_subfolders') if vset.get('libraries', 'last') else ''
            dlg = LibraryFolderDialog(self, path, last, sub == 'yes', True)
            dlg.exec()
            if dlg.result_ == 'none':
                where = (os.path.dirname(d.root), False)
            else:
                where = dlg.result_
                vset.put_library_folder(d.root, *where)
        self._load(d, *where)
        self.design, self.set, self.set_paths = d, None, []
        self.history, self.selected, self._index = [], None, None
        self.mode = 'sheet'
        self.find.clear()
        vset.add_recent(d.root)
        self._fill_sheets()
        path = keep if keep in d.paths else d.paths[0]
        self.show_sheet(path, remember=False)
        return True

    def _load(self, design, folder, subfolders):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            design.load_libraries(folder, subfolders)
        finally:
            QApplication.restoreOverrideCursor()

    def open_libraries(self, paths):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            s = LibrarySet(paths)
        finally:
            QApplication.restoreOverrideCursor()
        if not s.libs:
            QMessageBox.critical(self, TITLE, '\n'.join(s.messages) or 'There are no OrCAD libraries (.LIB or .SRC) there.')
            return False
        self.design, self.set, self.set_paths = None, s, [os.path.abspath(p) for p in paths]
        self.history, self.selected, self._index, self.path = [], None, None, None
        self.mode = 'library'
        self.find.clear()
        if len(paths) == 1:
            vset.add_recent(paths[0])
        self._fill_libraries()
        lib = s.libs[0]
        self.show_part(lib, self._names(lib)[0], remember=False)
        return True

    def reload(self):
        """Read everything again: files changed by another program."""
        if self.design:
            place, view = self.place(), (self.canvas.scale, self.canvas.ox, self.canvas.oy)
            old = self.design
            if not self.open_design(old.root, {**old.options, 'folder': old.lib_folder,
                                               'subfolders': old.lib_subfolders}, self.path):
                return
            if place[0] == 'sheet' and place[1] == self.path:
                c = self.canvas
                c.scale, c.ox, c.oy = view
                c.redraw()
        elif self.set:
            name = self.part and (self.part[0].name, self.part[2])
            if self.open_libraries(self.set_paths) and name:
                self.show_part_named(*name)

    def change_folder(self):
        d = self.design
        dlg = LibraryFolderDialog(self, d.root, d.lib_folder, d.lib_subfolders, False)
        if dlg.exec():
            vset.put_library_folder(d.root, *dlg.result_)
            d.options = {**d.options, 'folder': dlg.result_[0], 'subfolders': dlg.result_[1]}
            self._load(d, *dlg.result_)
            self.set, self._index, self.history = None, None, []
            self.selected = None
            self.show_sheet(self.path, remember=False)

    # ── where we are ────────────────────────────────────────────────────────
    def place(self):
        return ('sheet', self.path) if self.mode == 'sheet' else ('library', self.part)

    def back(self):
        if self.history:
            mode, what = self.history.pop()
            if mode == 'sheet':
                self.show_sheet(what, remember=False)
            else:
                self.show_part(what[0], what[2], remember=False)

    def _remember(self, new):
        if self.place()[1] and self.place() != new:
            self.history.append(self.place())
            del self.history[:-100]

    def show_mode(self):
        """The window's parts for what is shown."""
        lib = self.mode == 'library'
        if self.pane.currentIndex() != int(lib):
            self.pane.setCurrentIndex(int(lib))
            self.canvas.setFocus()
        self.partbar.setVisible(lib)
        self.find.setPlaceholderText('part name / alias…' if lib else 'net / part / value / text…')
        doc = self.document()
        for w in self.exports + self.export_actions + [self.converter, self.find, self.info_action,
                                                       self.messages_action, self.reload_action]:
            w.setEnabled(doc is not None)
        for w in (self.folder_action, self.netlist_action, self.netlist_button):
            w.setEnabled(self.design is not None and not lib)
        self.info_action.setText('Library info…' if lib else 'Schematic info…')
        self.back_action.setEnabled(bool(self.history))
        name = '' if doc is None else os.path.basename(self.path).upper() if not lib else self.part[0].name
        if self.design and (lib or self.path != self.design.root):
            name += f'  ({self.design.name})'
        self.setWindowTitle(f'{TITLE} — {name}' if name else TITLE)
        self.apply_look()
        self.show_position()
        self.show_status()

    def document(self):
        return self.set if self.mode == 'library' else self.design

    def panel(self):
        return self.part_layers if self.mode == 'library' else self.layers

    def colours(self, theme=None, mono=False):
        doc = self.document()
        return vcol.palette(doc.colours if doc else vcol.INSTALLED, theme or self.theme, mono)

    def apply_look(self):
        c = self.canvas
        c.colours, c.shown = self.colours(), effective(self.panel().shown)
        self.panel().refresh(self.colours('dark'))
        c.redraw()

    # ── a design's sheets ───────────────────────────────────────────────────
    def _fill_sheets(self):
        self._filling = True
        self.sheets.clear()

        def add(parent, node):
            text = f'{node.name}  ({node.file})' if node.name else node.file
            it = QTreeWidgetItem([text if node.path else text + '  — not found'])
            it.setData(0, Qt.UserRole, node.path)
            if not node.path:
                it.setForeground(0, QColor('#e08a2e'))
            (parent.addChild if parent else self.sheets.addTopLevelItem)(it)
            for n in node.children:
                add(it, n)
            it.setExpanded(True)
        add(None, self.design.tree)
        self._filling = False

    def sheet_name(self, path):
        """'I/O (IO.SCH)' for a sheet file's name or path."""
        base = os.path.basename(path).upper()

        def look(n):
            if n.file == base:
                return n
            return next((f for f in map(look, n.children) if f), None)
        n = look(self.design.tree)
        return f'{n.name} ({base})' if n and n.name else base

    def show_sheet(self, path, remember=True):
        if remember:
            self._remember(('sheet', path))
        try:
            scene = self.design.scene(path)
        except Exception as e:
            QMessageBox.critical(self, TITLE, f'{os.path.basename(path)} is not read as an OrCAD SDT III schematic:\n'
                                              f'{e or type(e).__name__}')
            return False
        other = path != self.path
        self.mode, self.path = 'sheet', path
        self._filling = True
        cur = self.sheets.currentItem()
        if not cur or cur.data(0, Qt.UserRole) != path:
            it = self._sheet_item(path)
            if it:
                self.sheets.setCurrentItem(it)
        self.components.clear()
        for i in sorted(range(len(scene.sch.parts)), key=lambda i: name_key(scene.sch.parts[i].ref or '~')):
            p = scene.sch.parts[i]
            it = QTreeWidgetItem([f'{dos(p.ref) or "(no reference)"}   {dos(p.value or p.libname)}'])
            it.setData(0, Qt.UserRole, i)
            if not scene.hits[i]:
                it.setForeground(0, QColor('#e08a2e'))
                it.setToolTip(0, f'{dos(p.libname)} is in no library')
            self.components.addTopLevelItem(it)
        self.netlist.clear()
        nets = self.design.nets.on_sheet(path)
        also = {n.id: ', '.join(map(self.sheet_name, self.sheets_of(n))) for n in nets.values() if n.others}
        for n in sorted(nets.values(), key=lambda n: (not n.name, name_key(n.name or (n.pins or [''])[0]))):
            if n.name or len(n.pins) > 1:
                for k, name in enumerate(n.names or ['(no name)']):         # the names of one net together
                    here = n.by_name.get(name.upper()) if n.by_name else n
                    pins = here.pins if here else []
                    it = QTreeWidgetItem([('└ ' if k else '') + name + (
                        '   (bus)' if n.bus else f'  {", ".join(pins)}' if pins else '' if here else '   (not on this sheet)')])
                    it.setData(0, Qt.UserRole, (n.id, name if n.by_name else None))
                    if n.others:
                        it.setToolTip(0, f'Also on {also[n.id]}. Double-click to go there.')
                    self.netlist.addTopLevelItem(it)
        self._filling = False
        self.canvas.set_scene(scene)
        if self.selected and (self.selected[0] != 'net' or self.selected[1] not in nets) and other:
            self.selected = None
        self.show_mode()
        self.show_selection()
        return True

    def _sheet_item(self, path):
        todo = [self.sheets.topLevelItem(0)]
        while todo:
            it = todo.pop(0)
            if it.data(0, Qt.UserRole) == path:
                return it
            todo += [it.child(i) for i in range(it.childCount())]
        return None

    def on_sheet_item(self, it, _old=None):
        if it and not self._filling:
            p = it.data(0, Qt.UserRole)
            if p and (p != self.path or self.mode != 'sheet'):
                self.show_sheet(p)

    def on_component(self, it, _old=None):
        if it and not self._filling:
            i = it.data(0, Qt.UserRole)
            self.select(('part', i))
            self.canvas.zoom_to(self.canvas.scene.owner_box(('part', i)) or self.canvas.scene.boxes[i])

    def on_net_item(self, it, _old=None):
        if it and not self._filling:
            self.select(('net', *it.data(0, Qt.UserRole)))
            self.show_net()

    def sheets_of(self, n):
        """The paths of the other sheets a net or bus is on."""
        return [p for p in self.design.paths if p != self.path and os.path.basename(p).upper() in n.others]

    def names_on(self, path, n):
        """The names of a net with several that one sheet uses."""
        there = self.design.nets.on_sheet(path).get(n.id)
        return [t for t in n.names if there and t.upper() in there.by_name]

    def on_net_double(self, it, _column=0):
        """Go to the other sheet the net is on, or ask which."""
        sel = ('net', *it.data(0, Qt.UserRole))
        n = self.design.nets.on_sheet(self.path)[sel[1]]
        to = self.sheets_of(n)
        if len(to) == 1:            # after this event: going there fills the list anew
            QTimer.singleShot(0, lambda: self.go_to_sheet(to[0], sel))
        elif to:
            m, at = QMenu(self), QCursor.pos()
            m.addAction(f'{sel[2] or n.name or "(no name)"} is also on:'.replace('&', '&&')).setEnabled(False)
            for p in to:
                names = ', '.join(self.names_on(p, n))
                m.addAction((self.sheet_name(p) + (f'   as {names}' if names else '')).replace('&', '&&')).triggered.connect(
                    lambda _c=False, p=p: self.go_to_sheet(p, sel))
            QTimer.singleShot(0, lambda: m.exec(at))

    # ── selecting ───────────────────────────────────────────────────────────
    # a net selected: ('net', id, the name selected of a net with several, else None)
    def net_title(self, n, name=None):
        """'GA (= GND = VR-)' for the net GND by its name GA."""
        name = name or n.name
        more = ' = '.join(t for t in n.names if t != name)
        return (name or '(no name)') + (f' (= {more})' if more else '')

    def net_at(self, owner):
        nets = self.design.nets.on_sheet(self.path).values()
        found = [n for n in nets if owner in n.owners]
        if not found:
            return None
        n = min(found, key=lambda n: not n.bus)
        name = next((t for t in n.names if t.upper() in n.by_name and owner in n.by_name[t.upper()].owners), None)
        return 'net', n.id, name

    def _net_parts(self, sel):
        """(net, what of it has the name selected, what has only its other names or None)."""
        n = self.design.nets.on_sheet(self.path)[sel[1]]
        name = sel[2] if len(sel) > 2 else None
        if not n.by_name or not name:
            return n, n, None
        part = n.by_name.get(name.upper()) or Part(set(), [], set())
        return n, part, Part(n.owners - part.owners, [], n.points - part.points)

    def select(self, what):
        self.selected = what
        self.show_selection()

    def show_selection(self):
        """The selection on the canvas, in the lists and in the status bar."""
        if self.mode != 'sheet' or not self.canvas.scene:
            return
        c, sel = self.canvas, self.selected
        cur = {self.components: None, self.netlist: None}
        if not sel:
            c.select(None)
        elif sel[0] == 'net':
            n, part, rest = self._net_parts(sel)
            c.select(part.owners, c.colours['net'], part.points,
                     others=(rest.owners, c.colours['net2'], rest.points) if rest else None)
            cur[self.netlist] = (n.id, sel[2] if n.by_name and len(sel) > 2 else None)
        else:
            c.select({sel}, None, (), c.scene.owner_box(sel))
            if sel[0] == 'part':
                cur[self.components] = sel[1]
        self._filling = True
        for tree, data in cur.items():
            rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
                    if data is not None and tree.topLevelItem(i).data(0, Qt.UserRole) == data]
            # a bus with several names has a line for each: stay on the one clicked
            it = tree.currentItem() if tree.currentItem() in rows else rows[0] if rows else None
            tree.setCurrentItem(it)
            if it is None:
                tree.clearSelection()
            else:
                self.tabs.setCurrentWidget(tree)
        self._filling = False
        self.show_status()

    def show_net(self):
        """Bring the net into view when some of it is out of sight."""
        n, part, _ = self._net_parts(self.selected)
        n = part if part.owners or part.points else n
        c = self.canvas
        boxes = [c.scene.owner_box(o) for o in n.owners] + [(x, y, x, y) for x, y in n.points]
        b = union(b for b in boxes if b)
        if not b:
            return
        x1, y1 = -c.ox / c.scale, -c.oy / c.scale
        x2, y2 = x1 + c.width() / c.scale, y1 + c.height() / c.scale
        if b[0] < x1 or b[1] < y1 or b[2] > x2 or b[3] > y2:
            c.show_box((b[0] - 40, b[1] - 40, b[2] + 40, b[3] + 40), 0, 3)

    def picked(self, x, y):
        """What can be selected at a point, the likeliest first: a net counts once, whichever of
        its objects are there. The cross on the canvas counts first, as it jumps to the snap
        grid, where the wires are, while the mouse itself is beside it: a wire the cross is on
        is taken, with a part only when the mouse is inside its body. Without a wire there it
        is what is under the mouse, else what is within a few pixels of it."""
        c = self.canvas

        def what(objects):
            found = {}
            for s in map(self._selection_for, objects):
                if s:
                    found.setdefault(s[:2], s)
            return list(found.values())
        line = lambda o: o[0] in ('wire', 'bus', 'entry')
        at, near = pick(c.scene, x, y, 1 / c.scale, c.shown)
        cross = pick(c.scene, *c.snap_to(x, y), 1 / c.scale, c.shown)[0] if c.snap <= 10 else at
        wires = what(filter(line, cross)) or what(filter(line, at))
        if wires:
            inside = [('part', i) for i, (x1, y1, x2, y2) in enumerate(c.scene.boxes)
                      if x1 < x < x2 and y1 < y < y2 and c.shown.get('body', True)]
            return wires + inside
        return what(at) or what(near)

    def title_of(self, sel):
        sch = self.canvas.scene.sch
        if sel[0] == 'part':
            p = sch.parts[sel[1]]
            return f'Part {dos(p.ref) or "(no reference)"}   {dos(p.value or p.libname)}'
        if sel[0] == 'sheet':
            return f'Sheet symbol {dos(sch.sheets[sel[1]]["name"])}'
        n = self.design.nets.on_sheet(self.path)[sel[1]]
        pins = ', '.join(n.pins[:4]) + (f' and {len(n.pins) - 4} more' if len(n.pins) > 4 else '')
        return ('Bus ' if n.bus else 'Net ') + (self.net_title(n, sel[2]) if n.name else f'(no name)  {pins}')

    def on_click(self, x, y):
        self.hits.hide()
        if self.mode != 'sheet':
            return
        found = self.picked(x, y)
        if len(found) < 2:
            self.select(found[0] if found else None)
            return
        before = self.selected          # several: choose one, shown while the mouse is on it
        m = QMenu(self)
        for sel in found:
            a = m.addAction(self.title_of(sel).replace('&', '&&'))
            a.setData(sel)
            a.hovered.connect(lambda sel=sel: self.select(sel))
        a = m.exec(QCursor.pos())
        self.select(a.data() if a else before)

    def _selection_for(self, o):
        if o and o[0] in ('part', 'sheet'):
            return o
        return self.net_at(o) if o else None

    def on_double_click(self, x, y):
        if self.mode == 'sheet':
            o = next((s for s in self.picked(x, y) if s[0] == 'sheet'), None)
            if o:
                self.enter(o[1])
            else:                           # two quick clicks in one place
                self.on_click(x, y)

    def enter(self, i):
        sh = self.canvas.scene.sch.sheets[i]
        p = child_path(self.path, sh)
        if p:
            p = next((q for q in self.design.paths if handoff.same_file(p, q)), p)
            self.show_sheet(p)
        else:
            QMessageBox.information(self, TITLE, f'The sheet file {dos(sh["file"])} is not next to the schematic.')

    def fit(self):
        """The selection in the window; again, or with nothing selected, the whole sheet."""
        c = self.canvas
        view = c.scale, c.ox, c.oy
        if not self.fit_selection() or view == (c.scale, c.ox, c.oy):
            c.fit()

    def selection_box(self):
        """The box round what is selected or found; None without."""
        c = self.canvas
        if self.mode != 'sheet' or not c.scene or not c.selection:
            return None
        owners, _, points, _, others = c.selection
        if others and not owners:           # a name that isn't on this sheet: the rest of its net
            owners, _, points = others
        boxes = [c.scene.owner_box(o) for o in owners] + [(x, y, x, y) for x, y in points]
        return union(b for b in boxes if b)

    def fit_selection(self):
        b = self.selection_box()
        if b:
            self.canvas.show_box(b, 0.1, 8)
        return bool(b)

    def on_context(self, x, y, at):
        m = QMenu(self)
        found = self.picked(x, y) if self.mode == 'sheet' else []
        if len(found) == 1:
            self.select(found[0])
            self._object_menu(m, found[0])
        for sel in found if len(found) > 1 else []:         # one submenu for each
            sub = m.addMenu(self.title_of(sel).replace('&', '&&'))
            sub.addAction('Select').triggered.connect(lambda _c=False, sel=sel: self.select(sel))
            self._object_menu(sub, sel)
        if found:
            m.addSeparator()
        if self.history:
            m.addAction('Back\tB').triggered.connect(self.back)
        if self.selection_box():
            m.addAction('Fit selection\tF').triggered.connect(self.fit_selection)
            m.addAction('Fit sheet').triggered.connect(self.canvas.fit)
        else:
            m.addAction('Fit\tF').triggered.connect(self.canvas.fit)
        m.exec(at)

    def _object_menu(self, m, sel):
        """What can be done with one object, added to menu m."""
        if sel[0] == 'part':
            hit = self.canvas.scene.hits[sel[1]]
            a = m.addAction(f'Open in its library ({hit[0].name})' if hit else 'In no library')
            a.setEnabled(bool(hit))
            a.triggered.connect(lambda: self.open_in_library(sel[1]))
            return
        if sel[0] == 'sheet':
            m.addAction('Open this sheet').triggered.connect(lambda: self.enter(sel[1]))
            return
        n = self.design.nets.on_sheet(self.path)[sel[1]]
        if not n.bus:
            a = m.addAction('Copy the pin list')
            a.setEnabled(bool(n.pins))
            a.triggered.connect(lambda: QApplication.clipboard().setText(f'{self.net_title(n)}: {", ".join(n.pins)}'))
        for f in n.others:
            p = next((q for q in self.design.paths if os.path.basename(q).upper() == f), None)
            if p:
                m.addAction(f'Go to sheet {self.sheet_name(f)}').triggered.connect(
                    lambda _c=False, p=p: self.go_to_sheet(p, sel))
        if n.bus and not n.others:
            m.addAction('Bus on this sheet only').setEnabled(False)

    def go_to_sheet(self, path, sel):
        """Another sheet of a net or bus, which stays selected there; by a name it has there."""
        self.select(sel)
        if self.show_sheet(path) and len(sel) > 2 and sel[2]:
            names = self.names_on(path, self.design.nets.on_sheet(path)[sel[1]])
            if names and sel[2] not in names:
                self.select(('net', sel[1], names[0]))
        if self.netlist.currentItem():
            self.netlist.scrollTo(self.netlist.currentIndex(), QAbstractItemView.PositionAtCenter)

    # ── libraries ───────────────────────────────────────────────────────────
    @staticmethod
    def _names(lib):
        return sorted((n for p in lib.parts for n in p['names']), key=name_key)

    def _fill_libraries(self):
        self._filling = True
        self.filter.clear()
        self.parts.clear()
        self.items = {}
        one = len(self.set.libs) == 1
        for lib in self.set.libs:
            names = self._names(lib)
            top = QTreeWidgetItem([f'{lib.name}   ({len(lib.parts)} part{"s" if len(lib.parts) != 1 else ""}, '
                                   f'{len(names)} name{"s" if len(names) != 1 else ""})'])
            rows = []
            for n in names:
                first = lib.lookup[n.upper()][1]['names'][0]
                it = QTreeWidgetItem([dos(n) + (f'   = {dos(first)}' if n != first else '')])
                it.setData(0, Qt.UserRole, (lib.name, n))
                self.items.setdefault((lib.name, n.upper()), it)
                rows.append(it)
            top.addChildren(rows)
            self.parts.addTopLevelItem(top)
            top.setExpanded(one)
        self._filling = False

    def filter_parts(self, text):
        t = text.strip().upper()
        for i in range(self.parts.topLevelItemCount()):
            top = self.parts.topLevelItem(i)
            n = 0
            for k in range(top.childCount()):
                it = top.child(k)
                hide = bool(t) and t not in it.text(0).upper()
                it.setHidden(hide)
                n += not hide
            top.setHidden(not n)
            if t:
                top.setExpanded(n <= 200 or self.parts.topLevelItemCount() == 1)

    def on_part_item(self, it, _old=None):
        d = it.data(0, Qt.UserRole) if it else None
        if d and not self._filling:
            self.show_part_named(*d)

    def show_part_named(self, libname, name):
        lib = next((l for l in self.set.libs if l.name == libname), None)
        if lib and name.upper() in lib.lookup:
            self.show_part(lib, name)

    def open_in_library(self, i):
        p = self.canvas.scene.sch.parts[i]
        lib, _, name = self.canvas.scene.hits[i]
        self.device = max(1, p.device)
        self.form = 'demorgan' if p.convert else 'both'
        self.show_part(lib, name, keep=True)

    def show_part(self, lib, name, remember=True, keep=False):
        part = lib.lookup[name.upper()][1]
        new = (lib, part, name)
        if remember:
            self._remember(('library', new))
        if self.set is None:                    # a design's libraries, the first time
            d = self.design
            self.set = LibrarySet(libs=d.libs.all(), title=d.name)
            self.set.colours, self.set.colours_from = d.colours, d.colours_from
            self._fill_libraries()
        if self.mode != 'library':
            self._index = None
        self.mode, self.part = 'library', new
        if not keep:
            self.device = 1
            self.form = self.form if self.form == 'normal' else 'both'
        it = self.items.get((lib.name, name.upper()))
        self._filling = True
        if it and it is not self.parts.currentItem():     # clicked in the list: it is there already
            if it.isHidden():
                self.filter.clear()
            it.parent().setExpanded(True)
            self.parts.setCurrentItem(it)
            self.parts.scrollToItem(it, QAbstractItemView.PositionAtCenter)
        self._filling = False
        self._part_bar()
        self.draw_part()

    def _part_bar(self):
        while self.partrow.count():
            it = self.partrow.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        lib, part, name = self.part
        title = QLabel()
        title.setTextFormat(Qt.PlainText)
        title.setText(dos(name))
        title.setStyleSheet('font-size:14px;font-weight:bold;')
        self.partrow.addWidget(title)
        self.partrow.addSpacing(8)
        self.partrow.addWidget(QLabel(lib.name))
        self.partrow.addSpacing(18)

        def buttons(label, entries, value, set_):
            self.partrow.addWidget(QLabel(label))
            group = []
            for text, v in entries:
                b = QPushButton(text)
                b.setCheckable(True)
                b.setChecked(v == value)
                b.setFocusPolicy(Qt.NoFocus)
                group.append(b)

                def press(_c=False, v=v, b=b):
                    for o in group:
                        o.setChecked(o is b)
                    set_(v)
                    self.draw_part()
                b.clicked.connect(press)
                self.partrow.addWidget(b)
            self.partrow.addSpacing(18)
        n = devices(part)
        if n > 1:
            buttons('Device:', [(chr(64 + i) if i <= 26 else str(i), i) for i in range(1, n + 1)], self.device,
                    lambda v: setattr(self, 'device', v))
        if part.get('convert'):
            buttons('Form:', [('Normal', 'normal'), ('DeMorgan', 'demorgan'), ('Both', 'both')], self.form,
                    lambda v: setattr(self, 'form', v))
        self.partrow.addStretch()

    def draw_part(self):
        lib, part, name = self.part
        self.canvas.set_scene(PartScene(lib, part, name, min(self.device, devices(part)), self.form))
        pins = library_pins(part, self.device, self.form == 'demorgan')
        self.pins.setRowCount(len(pins))
        for r, row in enumerate(pins):
            self.pins.setRowHeight(r, 20)
            for c, text in enumerate(row):
                it = QTableWidgetItem(text)
                if c == 2 and text in PIN_TYPES:
                    it.setToolTip(PIN_TYPES[text])
                self.pins.setItem(r, c, it)
        esc = lambda s: dos(s).replace('&', '&amp;').replace('<', '&lt;')
        others = [n for n in part['names'] if n != name]
        pre = [p + name for p, _ in lib.prefixes if p] if name[:1].isdigit() else []
        rows = [('Also named', ', '.join(map(esc, others))), ('With a prefix', ', '.join(map(esc, pre))),
                ('Reference', esc(part.get('ref') or 'U') + '?'),
                ('Body', f'{part["x"] / 10:g} × {part["y"] / 10:g} in'),
                ('Devices per package', 'grid array (one)' if part['ppp'] == 'GRIDARRAY' else str(devices(part))),
                ('DeMorgan form', 'yes' if part.get('convert') else 'no'),
                ('Sheet path', esc(getattr(lib, 'sheetpaths', {}).get(name, '')))]
        self.partinfo.setText('<br>'.join(f'<b>{k}:</b> {v}' for k, v in rows if v))
        self.show_mode()

    # ── status bar ──────────────────────────────────────────────────────────
    def show_position(self):
        at = self.canvas.snapped()
        if at is None:
            self.position.setText('abs\nrel' if self.document() else '\n')
            return
        o = self.canvas.origin or (0.0, 0.0)
        inch = [at[0] / 100, at[1] / 100, (at[0] - o[0]) / 100, (at[1] - o[1]) / 100]
        a, b, c, d = inch
        line = {'in': f'{a:+8.2f}{b:+8.2f} in   |   rel{c:+8.2f}{d:+8.2f} in',
                'mm': '{:+8.2f}{:+8.2f} mm   |   rel{:+8.2f}{:+8.2f} mm'.format(*(v * 25.4 for v in inch))}
        first, second = ('in', 'mm') if self.units == 'in' else ('mm', 'in')
        self.position.setText(f'abs{line[first]}\n   {line[second].replace("rel", "   ")}')

    def show_status(self):
        s = self.canvas.scene
        if self.document() is None:
            self.info.setText('Open a schematic or a library (Ctrl+O)\n')
            return
        cut = lambda t, n=100: t if len(t) <= n else t[:n - 2].rstrip(' ,') + ' …'
        if self.mode == 'library':
            lib, part, name = self.part
            dev = f', device {chr(64 + self.device)}' if devices(part) > 1 else ''
            pins = library_pins(part, self.device, self.form == 'demorgan')
            power = [f'{n or "?"} {num}'.strip() for num, n, t, _ in pins if t == 'PWR']
            text = f'{lib.name}   part {dos(name)}{dev}\n'
            nums = [num for num, _, t, _ in pins if t != 'PWR' and num]
            self.info.setText(text + cut((f'pins {", ".join(nums)}' if nums else f'{len(pins)} pins')
                                         + (f'   power: {", ".join(power)}' if power else '')))
            return
        d, sel = self.design, self.selected
        if sel and sel[0] == 'net':
            n, part, _ = self._net_parts(sel)
            what = 'Bus' if n.bus else 'Net'
            line = f'{what} {self.net_title(n, sel[2])}' + (f': {", ".join(part.pins)} on this sheet' if part.pins else '')
            rest = 'also on sheet ' + ', '.join(self.sheet_name(f) for f in n.others) if n.others else \
                'on this sheet only'
            self.info.setText(cut(line) + '\n' + cut(rest))
        elif sel and sel[0] == 'part':
            p, hit = s.sch.parts[sel[1]], s.hits[sel[1]]
            f = [dos(t) for _, _, t, _ in p.fields if t]
            self.info.setText(cut(f'{dos(p.ref)}   {dos(p.value)}' + (f'   fields: {", ".join(f)}' if f else '')) + '\n'
                              + (f'part {dos(hit[2])} of {hit[0].name}' if hit else f'part {dos(p.libname)}: in no library'))
        elif sel:
            sh = s.sch.sheets[sel[1]]
            self.info.setText(f'Sheet symbol {dos(sh["name"])}\n{dos(sh["file"])} (double-click to open)')
        else:
            libs = d.libs.all()
            names = libs[0].name if len(libs) == 1 else f'{libs[0].name} and {len(libs) - 1} more' if d.libs.own else \
                f'{len(libs)} libraries' if libs else 'none'
            lost = sum(1 for h in s.hits if not h)
            self.info.setText(f'Sheet {d.paths.index(self.path) + 1} of {len(d.paths)}    size {s.letter}    '
                              f'libraries: {names}\n{len(s.hits)} parts, ' +
                              ('all found' if not lost else f'{lost} in no library: {cut(", ".join(map(dos, s.missing)), 60)}'))

    # ── toolbar ─────────────────────────────────────────────────────────────
    def _name_snaps(self):
        for i, s in enumerate(SNAPS):
            self.snap.setItemText(i, 'Off' if not s else f'{s / 100:.2f} in' if self.units == 'in' else f'{s * .254:g} mm')

    def _name_widths(self):
        for i, w in enumerate(WIDTHS):
            self.width_.setItemText(i, f'{w} mil' if self.units == 'in' else f'{w * .0254:.2f} mm')

    def snap_changed(self):
        self.canvas.snap = float(self.snap.currentData())
        self.canvas.update()
        self.canvas.setFocus()

    def units_changed(self):
        self.units = self.unit.currentData()
        self._name_snaps()
        self._name_widths()
        self.show_position()
        self.canvas.setFocus()

    def width_changed(self):
        self.canvas.line_width = self.width_.currentData() / 10
        self.canvas.redraw()
        self.canvas.setFocus()

    def toggle_crosshair(self):
        self.canvas.crosshair = not self.canvas.crosshair
        self.cross.setChecked(self.canvas.crosshair)
        self.canvas.update()

    def toggle_theme(self):
        self.theme = 'light' if self.theme == 'dark' else 'dark'
        self.theme_button.setIcon(self.icon('theme_' + self.theme))
        self.apply_look()
        self.show_selection()

    def layers_changed(self):
        self.canvas.shown = effective(self.panel().shown)
        self.canvas.redraw()
        vset.put_layers('layers library' if self.mode == 'library' else 'layers', self.panel().shown)

    def toggle_tips(self):
        self.tooltips = self.tips_action.isChecked()
        self.filter_tips()

    def filter_tips(self):
        """Tooltips are stopped for the whole program at once; with them on nothing is filtered."""
        app = QApplication.instance()
        app.removeEventFilter(self)
        if not self.tooltips:
            app.installEventFilter(self)

    # ── finding ─────────────────────────────────────────────────────────────
    def index(self):
        """[(text to search, line in the list, where to go)]."""
        if self._index is not None:
            return self._index
        out = []
        if self.mode == 'library':
            for lib in self.set.libs:
                for n in self._names(lib):
                    first = lib.lookup[n.upper()][1]['names'][0]
                    out.append((n.upper(), f'{dos(n)}' + (f' = {dos(first)}' if n != first else '') + f'   {lib.name}',
                                ('library', lib, n)))
        else:
            many = len(self.design.paths) > 1
            for path in self.design.paths:
                try:
                    s = self.design.scene(path)
                except Exception:
                    continue
                f = f'   — {os.path.basename(path).upper()}' if many else ''
                for n in sorted(self.design.nets.on_sheet(path).values(), key=lambda n: name_key(n.name)):
                    for name in n.names if n.by_name else [n.name] if n.name else []:
                        if not n.by_name or name.upper() in n.by_name:
                            out.append((name.upper() if n.by_name else '\n'.join(n.names).upper(),
                                        f'{"Bus" if n.bus else "Net"} {self.net_title(n, name)}{f}',
                                        ('sheet', path, ('net', n.id, name if n.by_name else None))))
                for i, p in enumerate(s.sch.parts):
                    fields = [t for _, _, t, _ in p.fields if t]
                    text = '\n'.join(dos(t) for t in [p.ref, p.value, p.libname] + fields).upper()
                    lib = f' [{dos(p.libname)}]' if p.libname != p.value else ''
                    out.append((text, f'{dos(p.ref)}   {dos(p.value)}{lib}{f}', ('sheet', path, ('part', i))))
                for i, sh in enumerate(s.sch.sheets):
                    out.append((dos(sh['name'] + '\n' + sh['file']).upper(),
                                f'Sheet {dos(sh["name"])} ({dos(sh["file"])}){f}', ('sheet', path, ('sheet', i))))
                for i, t in enumerate(s.sch.texts):
                    out.append((dos(t['text']).upper(), f'Text “{dos(t["text"])}”{f}', ('sheet', path, ('text', i))))
        self._index = out
        return out

    def search(self, text):
        t = text.strip().upper()
        self.hits.clear()
        if not t or self.document() is None:
            self.hits.hide()
            return
        found = [(not e[0].startswith(t), k, e) for k, e in enumerate(self.index()) if t in e[0]]
        found.sort(key=lambda f: f[:2])
        for _, _, (_, line, go) in found[:MAX_HITS]:
            it = QListWidgetItem(line)
            it.setData(Qt.UserRole, go)
            self.hits.addItem(it)
        if not found or len(found) > MAX_HITS:
            it = QListWidgetItem('nothing found' if not found else f'… {len(found) - MAX_HITS} more')
            it.setFlags(Qt.NoItemFlags)
            self.hits.addItem(it)
        at = self.find.mapTo(self, self.find.rect().bottomLeft())
        w = max(self.find.width(), 340)
        self.hits.setGeometry(min(at.x(), self.width() - w - 4), at.y() + 2, w, min(self.hits.count(), 18) * 19 + 6)
        self.hits.show()
        self.hits.raise_()

    def step_hit(self, by):
        n = self.hits.count()
        if not n:
            return
        if self.hits.isHidden():
            self.search(self.find.text())
        self.hits.setCurrentRow(max(0, min(n - 1, self.hits.currentRow() + by)))
        self.go_hit()

    def go_hit(self):
        it = self.hits.currentItem()
        go = it.data(Qt.UserRole) if it else None
        if not go:
            return
        if go[0] == 'library':
            if self.part[0] is not go[1] or self.part[2] != go[2]:
                self.show_part(go[1], go[2])
            return
        _, path, what = go
        if self.path != path and not self.show_sheet(path):
            return
        c = self.canvas
        if what[0] == 'net':
            self.select(what)
            self.show_net()
        elif what[0] == 'text':
            self.select(None)
            b = c.scene.owner_box(what)
            c.select({what}, None, (), b)
            c.zoom_to(b)
        else:
            self.select(what)
            c.zoom_to(c.scene.owner_box(what))

    def eventFilter(self, obj, e):
        if obj is getattr(self, 'find', None):
            if e.type() == QEvent.KeyPress:
                k = e.key()
                if k in (Qt.Key_Down, Qt.Key_Up, Qt.Key_Return, Qt.Key_Enter):
                    self.step_hit(-1 if k == Qt.Key_Up else 1)
                    return True
                if k == Qt.Key_Escape:
                    self.hits.hide()
                    self.canvas.setFocus()
                    return True
            elif e.type() == QEvent.Wheel and self.hits.isVisible():
                self.step_hit(-1 if e.angleDelta().y() > 0 else 1)
                return True
            elif e.type() == QEvent.FocusOut:
                QTimer.singleShot(150, lambda: None if self.find.hasFocus() else self.hits.hide())
        elif e.type() == QEvent.ToolTip and not self.tooltips:
            return True
        return super().eventFilter(obj, e)

    # ── keys, files dropped on the window ───────────────────────────────────
    def keyPressEvent(self, e):
        k, c = e.key(), self.canvas
        if e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return super().keyPressEvent(e)
        if k == Qt.Key_F:
            self.fit()
        elif k == Qt.Key_C:
            self.toggle_crosshair()
        elif k == Qt.Key_T:
            self.toggle_theme()
        elif k == Qt.Key_O:
            c.show_origin()
        elif k in (Qt.Key_B, Qt.Key_Backspace):
            self.back()
        elif k == Qt.Key_Space:
            c.origin = c.snapped()
            c.update()
            self.show_position()
        elif k == Qt.Key_Escape:
            if self.hits.isVisible():
                self.hits.hide()
            elif self.mode == 'sheet':
                self.select(None)
        elif k in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            i = self.snap.currentIndex() + (-1 if k == Qt.Key_Minus else 1)
            self.snap.setCurrentIndex(max(0, min(i, self.snap.count() - 1)))
        elif k == Qt.Key_Q:
            self.close()
        else:
            super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        ps = [os.path.normpath(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        if ps:
            self.open_paths(ps)

    # ── export ──────────────────────────────────────────────────────────────
    def export(self, fmt):
        scene, lib = self.canvas.scene, self.mode == 'library'
        ext = '.' + fmt.lower()
        if lib:
            base = ''.join(c if c not in '\\/:*?"<>|' else '_' for c in dos(self.part[2])) + ext
            # next to the library, or the design
            folder = os.path.dirname(self.design.root if self.design else self.part[0].path)
        else:
            base = os.path.splitext(os.path.basename(self.path))[0] + ext
            folder = os.path.dirname(self.path)
        layers = PART_LAYERS if lib else SHEET_LAYERS
        section = f'layers {"library " if lib else ""}{fmt}'
        shown = self.panel().shown if fmt == 'SVG' else vset.layers(section, self.panel().shown)
        sheets = 1 if lib else len(self.design.paths)
        dlg = ExportDialog(self, fmt, scene, sheets, os.path.join(folder, base), shown, layers,
                           vset.get('export', 'paper'), vset.get('export', 'monochrome') == 'yes')
        if not dlg.exec():
            return
        paper, mono = dlg.paper.currentData(), dlg.mono.isChecked()
        if fmt != 'SVG':
            vset.put_layers(section, dlg.shown)
        if fmt == 'PDF':
            vset.put('export', {'paper': paper, 'monochrome': 'yes' if mono else 'no'})
        target = dlg.path.text().strip()
        if dlg.all.isChecked():
            jobs = [(p, os.path.join(target, os.path.splitext(os.path.basename(p))[0] + ext)) for p in self.design.paths]
        else:
            jobs = [(None, target)]
        there = [t for _, t in jobs if os.path.exists(t)]
        if there and QMessageBox.question(
                self, TITLE, ('This file exists already; replace it?\n' if len(there) == 1 else
                              f'These {len(there)} files exist already; replace them?\n')
                + '\n'.join(os.path.basename(t) for t in there[:12]) + ('\n…' if len(there) > 12 else '')) \
                != QMessageBox.Yes:
            return
        bar = QProgressDialog(f'Exporting as {fmt}…', 'Cancel', 0, len(jobs), self)
        bar.setWindowTitle(TITLE)
        bar.setWindowModality(Qt.WindowModal)
        bar.setMinimumDuration(400)
        shown, done, failed, note = effective(dlg.shown), 0, [], ''
        for i, (p, t) in enumerate(jobs):
            bar.setValue(i)
            QApplication.processEvents()
            if bar.wasCanceled():
                break
            try:
                s = self.design.scene(p) if p else scene
                title = os.path.splitext(os.path.basename(t))[0]
                if fmt == 'PNG':
                    dpi = render.export_png(s, t, self.colours('dark'), shown, self.canvas.line_width)
                    if dpi < render.PNG_DPI:
                        note = f'\nA very large sheet: {dpi} dpi instead of {render.PNG_DPI}.'
                elif fmt == 'PDF':
                    render.export_pdf(s, t, self.colours('light', mono), shown, self.canvas.line_width, paper, title)
                else:
                    render.export_svg(s, t, self.colours('light'), shown, self.canvas.line_width,
                                      [(k, l.replace('&&', '&')) for k, l, *_ in layers], title)
                done += 1
            except Exception as e:
                failed.append(f'{os.path.basename(t)}: {e}')
        bar.setValue(len(jobs))
        bar.close()
        if failed:
            QMessageBox.warning(self, TITLE, f'{done} of {len(jobs)} exported. Not written:\n' + '\n'.join(failed))
        else:
            where = jobs[0][1] if len(jobs) == 1 else f'{done} files in {target}'
            QMessageBox.information(self, TITLE, f'Exported:\n{where}{note}')

    # ── the converter ───────────────────────────────────────────────────────
    def open_in_converter(self):
        paths = [self.design.root] if self.design else self.set_paths
        reply = handoff.offer(handoff.WINDOW, paths, self.viewer_id)
        if reply is None:
            exe = sys.executable
            w = os.path.join(os.path.dirname(exe), 'pythonw.exe')
            if sys.platform == 'win32' and os.path.isfile(w):
                exe = w
            try:
                subprocess.Popen([exe, str(APP_DIR / 'kiot_gui.py'), '--viewer', self.viewer_id, *paths],
                                 cwd=str(APP_DIR))
            except OSError as e:
                QMessageBox.critical(self, TITLE, f'The KIOT window could not be started:\n{e}')
        elif reply == handoff.BUSY:
            QMessageBox.information(self, TITLE, 'KIOT is busy: try again when it has finished.')
        elif reply not in (handoff.OPENED, handoff.SHOWN):
            QMessageBox.warning(self, TITLE, reply)

    def open_now(self):
        return [self.design.root] if self.design else self.set_paths

    def handle(self, paths, sender, options):
        """In the listening thread: the reply at once, the opening in the window's own."""
        reply = handoff.SHOWN if paths and handoff.same_files(paths, self.open_now()) else handoff.OPENED
        self.received.emit(paths, sender, options)
        return reply

    def receive(self, paths, sender, options):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if QApplication.activeModalWidget():        # a dialog is open: when it is closed
            QTimer.singleShot(300, lambda: self.receive(paths, sender, options))
            return
        if not paths:
            return
        if handoff.same_files(paths, self.open_now()):
            d = self.design
            if d and options.get('folder') and (options, True) != (d.options, True):
                self.open_design(d.root, options, self.path)        # its libraries were changed meanwhile
            elif d and self.mode != 'sheet':
                self.show_sheet(self.path)
            return
        self.open_paths(paths, options)

    # ── dialogs ─────────────────────────────────────────────────────────────
    def show_info(self):
        doc = self.document()
        if self.mode == 'library':
            lines = [f'{l.name}: {len(l.parts)} parts, {len(self._names(l))} names' +
                     (f', prefixes {", ".join(p for p, _ in l.prefixes if p)}' if any(p for p, _ in l.prefixes) else '')
                     for l in doc.libs]
            lines += ['', f'Colours: {doc.colours_from}']
            TextDialog(self, 'Library info', '\n'.join(lines)).exec()
            return
        s = self.canvas.scene
        t, sch = s.sch.title, s.sch
        x1, y1, x2, y2 = s.frame
        rows = [('File', os.path.basename(self.path).upper()), ('Title', dos(t.get('title', ''))),
                ('Document number', dos(t.get('docno', ''))), ('Revision', dos(t.get('rev', ''))),
                ('Date', dos(t.get('date', ''))), ('Sheet', f'{t.get("sheet", "")} of {t.get("nsheets", "")}'),
                ('Size', f'{s.letter}, frame {(x2 - x1) / 100:.1f} × {(y2 - y1) / 100:.1f} in '
                         f'({(x2 - x1) * .254:.0f} × {(y2 - y1) * .254:.0f} mm)'),
                ('Colours', doc.colours_from), ('Library folder', doc.lib_folder + (' and its subfolders' if doc.lib_subfolders else '')),
                ('Libraries', ', '.join(l.name for l in doc.libs.all()) or 'none'),
                ('', ''), ('Parts', f'{len(sch.parts)}'), ('In no library', ', '.join(map(dos, s.missing)) or 'none'),
                ('Wires', len(sch.wires)), ('Buses', len(sch.buses)), ('Bus entries', len(sch.entries)),
                ('Junctions', len(sch.junctions)), ('Labels', len(sch.labels)), ('Module ports', len(sch.ports)),
                ('Power objects', len(sch.powers)), ('Sheet symbols', len(sch.sheets)), ('Texts', len(sch.texts)),
                ('Dashed lines', len(sch.dashed))]
        TextDialog(self, 'Schematic info', '\n'.join(f'{k + ":" if k else "":<18}{v}' for k, v in rows)).exec()

    def show_netlist(self):
        """The whole design's netlist, with its export."""
        d = self.design
        if not d or self.mode != 'sheet':
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = netlist(d.nets)
        finally:
            QApplication.restoreOverrideCursor()
        NetlistDialog(self, d.name, n, tango(n), os.path.splitext(d.root)[0] + '.TAN', write_tango).exec()

    def show_messages(self):
        m = self.document().reading_messages()
        TextDialog(self, 'Reading messages', '\n'.join(m) or 'Nothing to report.').exec()

    def help(self, name):
        from kiot.core import docs_html
        try:
            docs_html.open_document(APP_DIR, name)
        except OSError as e:
            QMessageBox.warning(self, TITLE, f'{name} could not be shown:\n{e}')

    def about(self):
        QMessageBox.about(self, 'About', f'<b>{TITLE} {VERSION}</b><br>OrCAD SDT III schematics (.SCH) and libraries '
                                         f'(.LIB / .SRC) as OrCAD draws them.<br><br>Copyright (C) 2026 Snieffy<br>'
                                         f'GNU General Public License version 3 or later<br>'
                                         f'<a href="{REPOSITORY}">{REPOSITORY}</a><br><br>'
                                         f'Texts: Ulticap Stroke')

    def closeEvent(self, e):
        g = self.normalGeometry() if self.isMaximized() else self.geometry()
        vset.put('window', {'geometry': f'{g.width()},{g.height()},{self.x()},{self.y()}',
                            'maximized': 'yes' if self.isMaximized() else 'no', 'theme': self.theme,
                            'units': self.units, 'snap': self.snap.currentData(),
                            'line_width': self.width_.currentData(),
                            'crosshair': 'yes' if self.canvas.crosshair else 'no',
                            'tooltips': 'yes' if self.tooltips else 'no', 'pane': self.split.sizes()[0] or 250})
        super().closeEvent(e)


SHORTCUTS = '''Wheel               zoom at the cursor
Right or middle     drag to move the drawing
Click               select a net, bus, part or sheet symbol; a list to choose
                    from when several are close together
Double-click        open a sheet symbol's sheet
Right-click         what can be done with the object there, Back and Fit

F                   fit the selection in the window; again, or with
                    nothing selected, the whole sheet or part
O                   OrCAD's origin (0,0) to the middle
C                   full-size crosshair
T                   black or white background
B, Backspace        back to where you were
Space               relative origin (rel) at the cursor
+  -                larger or smaller snap grid
Esc                 clear the selection, close the find list
Q, Ctrl+Q           close the viewer

Ctrl+O              open
Ctrl+F              find; Enter or Down for the next, Up for the one before
Ctrl+N              the design's netlist (Tango), to read or export
F5                  read the files again
F1                  the manual'''


def main(argv=None):
    ap = argparse.ArgumentParser(prog='kiot_viewer.py', description='OrCAD SDT III schematics and libraries, shown.')
    ap.add_argument('files', nargs='*', help='a .SCH, or .LIB / .SRC files, or a folder with libraries')
    ap.add_argument('--channel', help=argparse.SUPPRESS)        # given by the KIOT window
    ap.add_argument('--options', help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    try:
        options = json.loads(a.options) if a.options else {}
    except ValueError:
        options = {}
    if sys.platform == 'win32':
        try:                                # its own button on the taskbar
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('kiot.viewer')
        except Exception:
            pass
    app = QApplication(sys.argv[:1])
    app.setApplicationName(TITLE)
    app.setStyle('Fusion')
    w = Window(a.channel or handoff.new_viewer_id())
    listener = handoff.Listener(handoff.viewer_channel(w.viewer_id), w.handle)
    listener.start()
    w.show()
    w.canvas.setFocus()
    if a.files:
        QTimer.singleShot(0, lambda: w.open_paths(a.files, options))
    code = app.exec()
    listener.stop()
    return code


if __name__ == '__main__':
    sys.exit(main())
