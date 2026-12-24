# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/viewer/nets.py -- The nets of a design, for the viewer's Nets tab and net highlight

The nets are worked out by the same code Compare netlists checks a conversion with
(kiot.tools.check_connectivity), over the whole hierarchy, so a net keeps its identity from one
sheet to the next. Buses are listed too: the bus lines that touch each other, named by the
labels on them. A bus goes on to another sheet through a sheet symbol's net and the module port of
that name on its sheet.
"""
import os
import re
from collections import namedtuple

from kiot.core.orcadsch import Schematic
from kiot.schematic.sheets import ENTRY_DIR, base_ref, port_connection
from kiot.tools.check_connectivity import UF, on_seg, orcad_nets
from kiot.viewer.scene import child_path, devices, dos, pin_ends, pin_number, pins_of

# owners: the objects of the net on this sheet, as scene owners; pins: ['IC2-22', ...];
# points: where its pins and sheet nets are; others: file names of the other sheets it is on
# names: every name it has in the design, the one in `name` first; by_name: with more than one, {NAME in
# capitals: Part} of those on this sheet
Net = namedtuple('Net', 'id name owners pins points others bus names by_name')
Part = namedtuple('Part', 'owners pins points')
NAMES = ('net', 'lab', 'port')          # the nodes of orcad_nets that join by name
FIRST = {'GND': 0, 'VCC': 1}            # the names a net is called by when it has them


def name_key(text):
    """Sort key: D2 before D10."""
    return tuple((0, int(t), '') if t.isdigit() else (1, 0, t.upper()) for t in re.split(r'(\d+)', text) if t)


def in_order(names):
    """The texts of (rank, key, text) names, each once, whatever its case: GND or VCC first, then
    the one used most (a name is in the list once for each time it is used)."""
    use = {}
    for rank, key, text in sorted(names):
        use.setdefault(text.upper(), [0, rank, key, text])[0] += 1
    return [u[3] for _, u in sorted(use.items(), key=lambda e: (FIRST.get(e[0], 2), -e[1][0], e[1][1:]))]


class Joins(UF):
    """The union-find of orcad_nets, which also keeps what is joined without names: a piece is
    what wires, junctions and pins connect by touching."""

    def __init__(self):
        super().__init__()
        self.pieces = UF()
        self.tied = []                  # (a node of NAMES, the wire or pin it is on)

    def u(self, a, b):
        super().u(a, b)
        if a[0] in NAMES or b[0] in NAMES:
            if b[0] not in NAMES:
                self.tied.append((a, b))
            elif a[0] not in NAMES:
                self.tied.append((b, a))
        else:
            self.pieces.u(a, b)


class DesignNets:
    """The nets of the design with root sheet `root`. libs: kiot.core.libraries.Libraries."""

    def __init__(self, root, libs):
        self.libs = libs
        self.uf = Joins()
        self.sheets = {}            # normalised path -> (tag, Schematic)
        self.paths = {}             # normalised path -> path
        self._links = None          # the buses of every sheet joined, made when first needed
        self._cache = {}
        self._walk(root, '', ())
        self._where()

    def find(self, name):           # what orcad_nets asks its converter for
        return self.libs.find(name)

    @staticmethod
    def _key(path):
        return os.path.normcase(os.path.abspath(path))

    def _walk(self, path, tag, above):
        key = self._key(path)
        if key in above:
            return
        sch = Schematic(path)
        orcad_nets(sch, self, self.uf, tag)
        if key in self.sheets:      # a sheet used twice: shown with the nets of its first use
            return
        self.sheets[key], self.paths[key] = (tag, sch), path
        for sh in sch.sheets:
            p = child_path(path, sh)
            if p:
                self._walk(p, tag + '/' + sh['file'].upper(), above + (key,))

    def _where(self):
        """Per net: the names it has, once for each use, and the sheets it is on; per piece of a
        net: the names on it."""
        self.on, self.names, self.piece_names, self.first = {}, {}, {}, {}
        for name, node in self.uf.tied:
            self.piece_names.setdefault(self.uf.pieces.f(node), set()).add(dos(name[-1]).upper())
        for number, (key, (tag, sch)) in enumerate(self.sheets.items(), start=1):
            f = os.path.basename(key).upper()

            def note(node, rank, text):
                if node in self.uf.p:
                    g = self.uf.f(node)
                    self.names.setdefault(g, []).append((rank, name_key(text), text))
                    self.first.setdefault((g, text.upper()), number if rank else 0)
                    self.on.setdefault(g, {})[f] = True
            for w in sch.wires:
                if ('w', tag, w) in self.uf.p:
                    self.on.setdefault(self.uf.f(('w', tag, w)), {})[f] = True
            for q in sch.powers:
                note(('net', q['name']), 0, dos(q['name']))
            for l in sch.labels:
                note(('lab', tag, l['text'].upper()), 1, dos(l['text']))
            for p in sch.ports:
                note(('port', tag, p['name'].upper()), 2, dos(p['name']))
        for node in list(self.uf.p):            # a name that only invisible power pins have
            if node[0] == 'net' and (self.uf.f(node), dos(node[1]).upper()) not in self.first:
                g, text = self.uf.f(node), dos(node[1])
                self.names.setdefault(g, []).append((0, name_key(text), text))
                self.first[g, text.upper()] = 0

    def known_as(self, g):
        """(the name of a net, the number of the first sheet it has it on: 0 for a power name, which
        is the same net on every sheet); ('', 0) without a name."""
        names = self.names_of(g)
        return (names[0], self.first[g, names[0].upper()]) if names else ('', 0)

    def names_of(self, g):
        return in_order(self.names.get(g, ()))

    def on_sheet(self, path):
        """{net id: Net} of one sheet; the unnamed ones have the name ''."""
        key = self._key(path)
        if key in self._cache:
            return self._cache[key]
        if key not in self.sheets:
            return {}
        tag, sch = self.sheets[key]
        uf, f = self.uf, os.path.basename(key).upper()
        nets, parts = {}, {}

        def add(node, owner=None, point=None, pin=None):
            if node not in uf.p:
                return
            o, pts, pins = nets.setdefault(uf.f(node), (set(), set(), set()))
            if owner:
                o.add(owner)
            if point:
                pts.add(point)
            if pin:
                pins.add(pin)
            # the names it is there under: a label's own, a wire's those on the wires it touches
            on = {dos(node[-1]).upper()} if node[0] in NAMES else self.piece_names.get(uf.pieces.f(node), {''})
            parts.setdefault(uf.f(node), []).append((on, owner, point, pin))
        for i, w in enumerate(sch.wires):
            add(('w', tag, w), ('wire', i))
        for i, l in enumerate(sch.labels):
            add(('lab', tag, l['text'].upper()), ('label', i))
        for i, q in enumerate(sch.powers):
            add(('net', q['name']), ('power', i))
        for i, p in enumerate(sch.ports):
            add(('port', tag, p['name'].upper()), ('port', i))
        wire_at = {}                # the wires through a point, asked for many points
        # by row and column first: most wires are horizontal or vertical
        rows, cols, rest = {}, {}, []
        for w in sch.wires:
            if w[1] == w[3]:
                rows.setdefault(w[1], []).append(w)
            elif w[0] == w[2]:
                cols.setdefault(w[0], []).append(w)
            else:
                rest.append(w)

        def through(pt):
            if pt not in wire_at:
                wire_at[pt] = [w for w in rows.get(pt[1], []) + cols.get(pt[0], []) + rest if on_seg(pt, w)]
            return wire_at[pt]
        for i, j in enumerate(sch.junctions):
            for w in through(j)[:1]:
                add(('w', tag, w), ('junction', i))
        for i, e in enumerate(sch.entries):
            dx, dy = ENTRY_DIR[e['type'] & 3]
            if not e['type'] & 2:
                for pt in ((e['x'], e['y']), (e['x'] + dx, e['y'] + dy)):
                    for w in through(pt)[:1]:
                        add(('w', tag, w), ('entry', i))
        for p in sch.parts:
            hit = self.libs.find(p.libname)
            if not hit or not p.ref:
                continue
            ref = base_ref(p, devices(hit[1]))
            for k, pin, pt in pin_ends(hit[1], p):
                num = pin_number(hit[1], pin, p.device, k) or str(k + 1)
                add(('pin', ref, num), None, pt, f'{dos(ref)}-{num}')
            for k, pin in enumerate(pins_of(hit[1], p.convert)):      # the invisible power pins
                num = pin_number(hit[1], pin, p.device, k)
                if pin['type'] == 'PWR' and num and num != '0':
                    add(('pin', ref, num), None, None, f'{dos(ref)}-{num}')
        for sh in sch.sheets:
            for n in sh['nets']:
                pt = (sh['x'] if n['side'] == 'L' else sh['x'] + sh['w'], sh['y'] + n['y'] - 4)
                for w in through(pt)[:1]:
                    add(('w', tag, w), None, pt)
        out = {}
        for g, (owners, points, pins) in nets.items():
            if not points and not pins and all(o[0] in ('label', 'port') for o in owners):
                continue            # a bus label (the bus itself is listed), or one that touches nothing
            others = [s for s in self.on.get(g, {}) if s != f]
            names = self.names_of(g)
            out[g] = Net(g, names[0] if names else '', owners, sorted(pins, key=name_key), points, others, False, names,
                         self._by_name(names, parts[g]))
        out.update(self._buses(key))
        self._cache[key] = out
        return out

    @staticmethod
    def _by_name(names, parts):
        """{NAME: Part}: what of a net with several names is there under each."""
        out = {}
        for on, owner, point, pin in parts if len(names) > 1 else ():
            for name in on:
                p = out.setdefault(name or names[0].upper(), Part(set(), set(), set()))
                for kept, value in zip(p, (owner, pin, point)):
                    if value:
                        kept.add(value)
        return {k: Part(p.owners, sorted(p.pins, key=name_key), p.points) for k, p in out.items()}

    def _buses(self, key):
        """{net id: Net} of a sheet's buses. Bus lines apart on this sheet but joined by way of
        another one are one bus."""
        if self._links is None:
            self._links, self._groups = UF(), {}
            for k in self.sheets:
                self._groups[k] = self._bus_groups(k)
            self._bus_on = {}
            for node in list(self._links.p):
                self._bus_on.setdefault(self._links.f(node), set()).add(node[1])
        f = os.path.basename(key).upper()
        joined = {}
        for node, owners, names, points in self._groups[key]:
            g = self._links.f(node)
            o, n, p = joined.setdefault(g, (set(), [], set()))
            o |= owners
            n += names
            p |= points
        out = {}
        for g, (owners, names, points) in joined.items():
            others = sorted({os.path.basename(k).upper() for k in self._bus_on[g]} - {f}, key=name_key)
            names = in_order(names)
            out[('bus', g)] = Net(('bus', g), names[0] if names else '', owners, [], points, others, True, names, {})
        return out

    def _bus_groups(self, key):
        """[(node, owners, names, points)] of the bus lines that touch on one sheet, and their
        links to the sheets below."""
        _, sch = self.sheets[key]
        link = self._links
        child = {}
        for i, sh in enumerate(sch.sheets):
            p = child_path(self.paths[key], sh)
            child[i] = self._key(p) if p and self._key(p) in self.sheets else None
        uf = UF()
        lines = [(('bus', i), b) for i, b in enumerate(sch.buses)]
        lines += [(('entry', i), (e['x'], e['y'], e['x'] + ENTRY_DIR[e['type'] & 3][0],
                                  e['y'] + ENTRY_DIR[e['type'] & 3][1]))
                  for i, e in enumerate(sch.entries) if e['type'] & 2]
        ends = lambda b: ((b[0], b[1]), (b[2], b[3]))
        for i, (oa, a) in enumerate(lines):
            uf.f(oa)
            for ob, b in lines[i + 1:]:
                if any(on_seg(p, b) for p in ends(a)) or any(on_seg(p, a) for p in ends(b)):
                    uf.u(oa, ob)
        for j in sch.junctions:
            on = [o for o, b in lines if on_seg(j, b)]
            for o in on[1:]:
                uf.u(on[0], o)
        groups = {}
        for o, b in lines:
            groups.setdefault(uf.f(o), []).append((o, b))
        wire_ends = {p for _, b in lines for p in ends(b)}
        out = []
        for g, members in groups.items():
            node = ('bus', key, g)
            link.f(node)
            owners = {o for o, _ in members}
            names = []
            on = lambda pt: any(on_seg(pt, b) for _, b in members)
            for i, l in enumerate(sch.labels):
                if on((l['x'], l['y'])):
                    owners.add(('label', i))
                    names.append((1, name_key(l['text']), dos(l['text'])))
            for i, p in enumerate(sch.ports):
                if on((port_connection(p, wire_ends), p['y'])):
                    owners.add(('port', i))
                    names.append((2, name_key(p['name']), dos(p['name'])))
                    link.u(node, ('port', key, p['name'].upper()))
            points = set()
            for s, sh in enumerate(sch.sheets):
                for n in sh['nets']:
                    pt = (sh['x'] if n['side'] == 'L' else sh['x'] + sh['w'], sh['y'] + n['y'] - 4)
                    if on(pt):
                        points.add(pt)
                        names.append((3, name_key(n['name']), dos(n['name'])))
                        name = n['name'].upper()
                        if child[s] and any(p['name'].upper() == name for p in self.sheets[child[s]][1].ports):
                            link.u(node, ('port', child[s], name))
            out.append((node, owners, names, points))
        return out
