# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/netlist.py -- The netlist of a design in the Tango format (no window code)

As OrCAD's NETLIST writes it: each part between [ and ], with its reference and twice its value (as
the package and as the comment), then each net between ( and ), with its name and its pins. OrCAD's
names: a power object's as it is, a label's followed by the number of its sheet (RESET-1), and a
number for a net without a name (N00012). A net with a single pin is left out.
"""
from collections import namedtuple

from kiot.schematic.sheets import base_ref
from kiot.viewer.nets import name_key
from kiot.viewer.scene import devices, dos

Netlist = namedtuple('Netlist', 'parts nets missing')   # [(reference, value)], [(name, [(reference, pin)])],
                                                        # [reference of a part no library holds]


def netlist(nets):
    """The Netlist of a kiot.viewer.nets.DesignNets."""
    parts, missing = {}, []
    for _, sch in nets.sheets.values():
        for p in sch.parts:
            if p.ref:
                hit = nets.libs.find(p.libname)
                ref = dos(base_ref(p, devices(hit[1])) if hit else p.ref)
                parts.setdefault(ref, dos(p.value or p.libname))
                if not hit and ref not in missing:
                    missing.append(ref)
    pins = {}
    for node in list(nets.uf.p):
        if node[0] == 'pin':
            pins.setdefault(nets.uf.f(node), set()).add((dos(node[1]), node[2]))
    named, unnamed = [], []
    for g, on in pins.items():
        if len(on) > 1:
            on = sorted(on, key=lambda p: (name_key(p[0]), name_key(p[1])))
            name, sheet = nets.known_as(g)
            if not name:
                unnamed.append((name_key(on[0][0]) + name_key(on[0][1]), on))
            else:
                named.append((not sheet, sheet, name_key(name), f'{name}-{sheet}' if sheet else name, on))
    out = [(f'N{i:05d}', on) for i, (_, on) in enumerate(sorted(unnamed), start=1)]
    used = {}
    for *_, name, on in sorted(named):
        n = used[name.upper()] = used.get(name.upper(), 0) + 1
        out.append((name if n == 1 else f'{name}_{n}', on))         # the same name on nets that never meet
    return Netlist(sorted(parts.items(), key=lambda p: (p[1], name_key(p[0]))), out, missing)


def tango(n):
    """A Netlist as the text of a Tango netlist file."""
    lines = []
    for ref, value in n.parts:
        lines += ['[', ref, value, value, '', '', '', ']']
    for name, pins in n.nets:
        lines += ['(', name] + [f'{ref},{pin}' for ref, pin in pins] + [')']
    return '\n'.join(lines) + '\n'


def write_tango(path, text):
    """Written as a DOS program reads it: code page 437, lines ending in CR LF."""
    with open(path, 'w', encoding='cp437', errors='replace', newline='\r\n') as f:
        f.write(text)
