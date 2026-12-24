# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/panels.py -- The viewer's layers list and its dialogs: export, library folder, texts
"""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QRadioButton, QVBoxLayout, QWidget)

from kiot.viewer.render import PAPERS_MM, STAND_IN, fit_hint

# (key, label, colour item, indent, shown at first)
SHEET_LAYERS = (
    ('frame', 'Frame && title block', 'title', 0, True), ('grid', 'Grid (0.1")', None, 0, True),
    ('wires', 'Wires', 'wire', 0, True), ('buses', 'Buses && bus entries', 'bus', 0, True),
    ('junctions', 'Junctions', 'junction', 0, True), ('labels', 'Labels', 'label', 0, True),
    ('ports', 'Module ports', 'port', 0, True), ('power', 'Power objects', 'power', 0, True),
    ('sheets', 'Sheet symbols', 'sheet', 0, True), ('body', 'Parts', 'body', 0, True),
    ('names', 'Pin names', 'name', 1, True), ('numbers', 'Pin numbers', 'number', 1, True),
    ('refs', 'Reference', 'ref', 1, True), ('values', 'Value', 'value', 1, True),
    ('fields', 'Part fields 1–8', 'field1', 1, True), ('hidden', 'Hidden texts', 'hidden', 1, False),
    ('pwrpins', 'Invisible power pins', 'pwrpin', 1, False), ('texts', 'Comment text', 'text', 0, True),
    ('dashed', 'Dashed lines', 'dashed', 0, True), ('pinends', 'Pin ends', 'pinend', 0, False))
PART_LAYERS = (
    ('grid', 'Grid (0.1")', None, 0, True), ('body', 'Body', 'body', 0, True),
    ('names', 'Pin names', 'name', 0, True), ('numbers', 'Pin numbers', 'number', 0, True),
    ('pwrpins', 'Invisible power pins', 'pwrpin', 0, True), ('pinends', 'Pin ends', 'pinend', 0, False))
PART_TEXTS = ('names', 'numbers', 'refs', 'values', 'fields', 'hidden', 'pwrpins')   # shown with the parts only


def mono_css():
    """The font of the window's own columns of text."""
    return 'font-family:' + ','.join(f'"{f}"' for f in STAND_IN) + ',monospace;'


def defaults(layers):
    return {k: on for k, _, _, _, on in layers}


def effective(shown):
    """The layers drawn: a part's texts go with the parts."""
    out = dict(shown)
    if not out.get('body', True):
        out.update({k: False for k in PART_TEXTS + ('pinends',)})
    return out


class Row(QWidget):
    clicked = Signal(str)

    def __init__(self, key, label, indent):
        super().__init__()
        self.key = key
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName('row')
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet('#row:hover{background:#333337;}')
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2 + 16 * indent, 1, 2, 1)
        lay.setSpacing(6)
        self.swatch = QLabel()
        self.swatch.setFixedSize(10, 10)
        self.text = QLabel(label.replace('&&', '&'))
        lay.addWidget(self.swatch)
        lay.addWidget(self.text)
        lay.addStretch()

    def show_state(self, on, colour):
        self.swatch.setStyleSheet(f'background:{colour if on else "#333333"};border:1px solid #555;')
        self.text.setStyleSheet(f'color:{"#cccccc" if on else "#7a7a7a"};')

    def mousePressEvent(self, _e):
        self.clicked.emit(self.key)


class LayerPanel(QWidget):
    """The layers with their colours; a click shows or hides one."""
    changed = Signal()

    def __init__(self, layers, shown):
        super().__init__()
        self.layers, self.shown = layers, shown
        self.colours = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QLabel('<b>Layers</b> <span style="font-size:9px">(click to toggle)</span>')
        lay.addWidget(head)
        self.rows = {}
        for key, label, _, indent, _ in layers:
            r = self.rows[key] = Row(key, label, indent)
            r.clicked.connect(self.toggle)
            lay.addWidget(r)

    def toggle(self, key):
        self.shown[key] = not self.shown[key]
        self.refresh(self.colours)
        self.changed.emit()

    def refresh(self, colours):
        self.colours = colours
        on = effective(self.shown)
        for key, _, item, _, _ in self.layers:
            c = colours.get(item, '#777777') if item else '#55555c'
            self.rows[key].show_state(on[key], c)


class LayersDialog(QDialog):
    """The layers of the PNG and PDF exports."""

    def __init__(self, parent, layers, shown, fmt):
        super().__init__(parent)
        self.setWindowTitle(f'Layers of the {fmt} export')
        lay = QVBoxLayout(self)
        self.boxes = {}
        for key, label, _, indent, _ in layers:
            if key == 'grid' and fmt == 'PDF':
                continue
            b = self.boxes[key] = QCheckBox(label)
            b.setChecked(shown[key])
            row = QHBoxLayout()
            row.addSpacing(18 * indent)
            row.addWidget(b)
            lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        return {k: b.isChecked() for k, b in self.boxes.items()}


class ExportDialog(QDialog):
    """Export as SVG, PNG or PDF: which sheets, where to, and the PDF's paper and colours."""

    def __init__(self, parent, fmt, scene, sheets, default, shown, layers, paper='', mono=False):
        super().__init__(parent)
        self.setWindowTitle(f'Export as {fmt}')
        self.fmt, self.scene, self.shown, self.layers = fmt, scene, dict(shown), layers
        self.default = default              # the file for the current sheet
        g = QGridLayout(self)
        g.setColumnStretch(1, 1)
        self.current = QRadioButton('Current sheet')
        self.all = QRadioButton(f'All sheets ({sheets})')
        self.current.setChecked(True)
        if sheets > 1:
            row = QHBoxLayout()
            row.addWidget(self.current)
            row.addWidget(self.all)
            row.addStretch()
            g.addWidget(QLabel('Export:'), 0, 0)
            g.addLayout(row, 0, 1, 1, 2)
        self.where = QLabel('File:')
        self.path = QLineEdit(default)
        self.path.setMinimumWidth(430)
        browse = QPushButton('Browse…')
        browse.setAutoDefault(False)
        browse.clicked.connect(self.browse)
        g.addWidget(self.where, 1, 0)
        g.addWidget(self.path, 1, 1)
        g.addWidget(browse, 1, 2)
        self.paper = QComboBox()
        self.paper.addItem('Natural size', '')
        for n, (w, h) in PAPERS_MM.items():
            self.paper.addItem(n, n)
        i = self.paper.findData(paper)
        self.paper.setCurrentIndex(max(i, 0))
        self.mono = QCheckBox('Black on white (monochrome)')
        self.mono.setChecked(mono)
        self.hint = QLabel()
        if fmt == 'PDF':
            row = QHBoxLayout()
            row.addWidget(self.paper)
            row.addWidget(self.hint)
            row.addStretch()
            g.addWidget(QLabel('Fit to:'), 2, 0)
            g.addLayout(row, 2, 1, 1, 2)
            g.addWidget(self.mono, 3, 1, 1, 2)
        note = {'SVG': 'On white; every layer is a layer of its own, shown or hidden as on screen.',
                'PNG': '300 dpi, in the colours of the black background.', 'PDF': ''}[fmt]
        if note:
            g.addWidget(QLabel(note), 3, 1, 1, 2)
        bb = QDialogButtonBox()
        ok = bb.addButton('Export', QDialogButtonBox.AcceptRole)
        ok.setDefault(True)
        bb.addButton(QDialogButtonBox.Cancel)
        if fmt != 'SVG':
            b = bb.addButton('Layers…', QDialogButtonBox.ActionRole)
            b.setAutoDefault(False)
            b.clicked.connect(self.choose_layers)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        g.addWidget(bb, 4, 0, 1, 3)
        self.all.toggled.connect(self.scope)
        self.paper.currentIndexChanged.connect(self.update_hint)
        self.update_hint()

    def scope(self, every):
        self.where.setText('Folder:' if every else 'File:')
        p = self.path.text().strip()
        self.path.setText(os.path.dirname(p) if every else os.path.join(p, os.path.basename(self.default)))

    def update_hint(self):
        text, warn = fit_hint(self.scene, self.paper.currentData(), effective(self.shown))
        self.hint.setText(text)
        self.hint.setStyleSheet('color:#e08a2e;' if warn else '')

    def choose_layers(self):
        d = LayersDialog(self, self.layers, self.shown, self.fmt)
        if d.exec():
            self.shown.update(d.values())
            self.update_hint()

    def browse(self):
        if self.all.isChecked():
            p = QFileDialog.getExistingDirectory(self, 'Folder for the files', self.path.text())
        else:
            p, _ = QFileDialog.getSaveFileName(self, f'Export as {self.fmt}', self.path.text(),
                                               f'{self.fmt} (*.{self.fmt.lower()})',
                                               options=QFileDialog.DontConfirmOverwrite)
        if p:
            self.path.setText(os.path.normpath(p))

    def accept(self):
        p = self.path.text().strip()
        folder = p if self.all.isChecked() else os.path.dirname(p)
        if not p or not os.path.isdir(folder or '.'):
            QMessageBox.warning(self, 'Export', f'There is no folder\n{folder or p}')
            return
        if not self.all.isChecked() and not p.lower().endswith('.' + self.fmt.lower()):
            self.path.setText(p + '.' + self.fmt.lower())
        super().accept()


class LibraryFolderDialog(QDialog):
    """The library folder of a design, as the KIOT window's pop-up. auto: opened by itself
    because the design has no library of its own. result_: (folder, subfolders), 'none' or None."""

    def __init__(self, parent, design, folder, subfolders, auto):
        super().__init__(parent)
        self.setWindowTitle('Library folder')
        self.result_ = 'none' if auto else None
        base = os.path.splitext(os.path.basename(design))[0]
        text = (f'There is no {base}.LIB or {base}.SRC next to the schematic, so the symbols of its parts must come '
                f'from a library folder: its .LIB files, or its .SRC files when it has no .LIB.') if auto else \
            (f'The folder whose libraries the parts of {base} are drawn from: its .LIB files, or its .SRC files when '
             f'it has no .LIB. The design\'s own {base}.LIB (or .SRC) always comes first. This is for the viewer '
             f'only: it does not change the design\'s conversion settings.')
        lay = QVBoxLayout(self)
        l = QLabel(text)
        l.setWordWrap(True)
        l.setMinimumWidth(520)
        lay.addWidget(l)
        row = QHBoxLayout()
        row.addWidget(QLabel('Library folder:'))
        self.folder = QLineEdit(folder)
        row.addWidget(self.folder)
        b = QPushButton('Browse…')
        b.setAutoDefault(False)
        b.clicked.connect(self.browse)
        row.addWidget(b)
        lay.addLayout(row)
        self.sub = QCheckBox('Include subfolders (at any depth)')
        self.sub.setChecked(subfolders)
        lay.addWidget(self.sub)
        bb = QDialogButtonBox()
        bb.addButton('Use this folder', QDialogButtonBox.AcceptRole)
        bb.addButton('Open without libraries' if auto else 'Cancel', QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def browse(self):
        p = QFileDialog.getExistingDirectory(self, 'Library folder', self.folder.text())
        if p:
            self.folder.setText(os.path.normpath(p))

    def accept(self):
        p = self.folder.text().strip()
        if not os.path.isdir(p):
            QMessageBox.warning(self, 'Library folder', f'Not a folder:\n{p}')
            return
        self.result_ = (os.path.abspath(p), self.sub.isChecked())
        super().accept()


class TextDialog(QDialog):
    """Some text to read (reading messages, the shortcuts)."""

    def __init__(self, parent, title, text, width=720, height=420):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(width, height)
        lay = QVBoxLayout(self)
        t = QPlainTextEdit(text)
        t.setReadOnly(True)
        t.setStyleSheet(mono_css() + 'font-size:12px;')
        lay.addWidget(t)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class NetlistDialog(QDialog):
    """A design's netlist to read, search, copy and export. text: as it is written by
    write(path, text); path: the file proposed."""

    def __init__(self, parent, design, n, text, path, write):
        super().__init__(parent)
        self.setWindowTitle(f'Netlist of {design} (Tango format)')
        self.resize(560, 680)
        self.netlist, self.path, self.write = text, path, write
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel(f'{len(n.parts)} parts, {len(n.nets)} nets, {sum(len(p) for _, p in n.nets)} pins'))
        row.addStretch()
        row.addWidget(QLabel('Find:'))
        self.find = QLineEdit()
        self.find.setClearButtonEnabled(True)
        self.find.setPlaceholderText('net, part or value; Enter for the next')
        self.find.setMinimumWidth(240)
        self.find.textChanged.connect(lambda: self.search(True))
        self.find.returnPressed.connect(self.search)
        row.addWidget(self.find)
        lay.addLayout(row)
        if n.missing:
            some = ', '.join(n.missing[:12]) + (f' and {len(n.missing) - 12} more' if len(n.missing) > 12 else '')
            l = QLabel(f'The pins of these parts are not in it, as no library holds them: {some}')
            l.setStyleSheet('color:#e08a2e;')
            l.setWordWrap(True)
            lay.addWidget(l)
        self.text = QPlainTextEdit(text)
        self.text.setReadOnly(True)
        self.text.setStyleSheet(mono_css() + 'font-size:12px;selection-background-color:#0e639c;selection-color:white;')
        lay.addWidget(self.text)
        bb = QDialogButtonBox()
        for label, slot in (('Export…', self.export), ('Copy', self.copy)):
            b = bb.addButton(label, QDialogButtonBox.ActionRole)
            b.setAutoDefault(False)
            b.clicked.connect(slot)
        bb.addButton(QDialogButtonBox.Close).setAutoDefault(False)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.find.setFocus()

    def search(self, start=False):
        """The next place that holds the text of Find, or with start the first."""
        t = self.find.text()
        if start or not self.text.find(t):
            self.text.moveCursor(QTextCursor.Start)
            if t:
                self.text.find(t)

    def copy(self):
        QApplication.clipboard().setText(self.netlist)

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, 'Export the netlist', self.path,
                                           'Tango netlist (*.TAN *.tan *.NET *.net);;All files (*)')
        if not p:
            return
        try:
            self.write(p, self.netlist)
        except OSError as e:
            QMessageBox.warning(self, 'Netlist', f'{os.path.basename(p)} could not be written:\n{e.strerror or e}')
            return
        self.path = p
        QMessageBox.information(self, 'Netlist', f'Exported:\n{os.path.normpath(p)}')


def separator():
    f = QFrame()
    f.setFrameShape(QFrame.VLine)
    f.setStyleSheet('color:#666;')
    return f
