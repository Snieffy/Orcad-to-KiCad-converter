# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""Compare connectivity: nets computed from the OrCAD geometry versus the netlist
KiCad produces from the converted schematic (kicad-cli sch export netlist).

Usage: python -m kiot.tools.check_connectivity ORCAD.SCH KICAD.net [-l LIB ...] [-o OUTDIR]
The window's Compare netlists runs it."""
import sys, os, re, argparse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from kiot.core.orcadsch import Schematic
from kiot.core.libraries import load_library
from kiot.schematic.sheets import Converter, base_ref, port_connection
from kiot.schematic.symbols import transform, pin_geom, pwr_geom


class UF:
    def __init__(self):
        self.p = {}

    def f(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def u(self, a, b):
        self.p[self.f(a)] = self.f(b)


def on_seg(pt, s):
    (x, y), (x1, y1, x2, y2) = pt, s
    if (x - x1) * (y2 - y1) != (y - y1) * (x2 - x1):
        return False
    return min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)


def orcad_nets(sch, conv, uf=None, tag=''):
    """Union-find of OrCAD connectivity for one sheet. Wires and labels are local to the
    sheet (keyed by tag); part pins and power names are global; module ports are keyed
    ('port', tag, NAME) so a parent sheet's net pins can join them."""
    top = uf is None
    uf = uf or UF()
    W_ = lambda w: ('w', tag, w)
    segs = [('w', i, w) for i, w in enumerate(sch.wires)]
    pins = {}  # (ref, num) -> point
    pwr_pts = []  # (power net name, point): invisible power pins, on the body edge
    for p in sch.parts:
        hit = conv.find(p.libname)
        if not hit:
            continue
        lp = hit[1]
        W, H = lp['x'] * 10, lp['y'] * 10
        ppp = 1 if lp['ppp'] == 'GRIDARRAY' else int(lp['ppp'])
        style = lp['convert'] if (p.convert and lp.get('convert') and lp['convert'].get('pins')) else lp
        for k, pin in enumerate(style.get('pins') or lp['pins']):
            if ppp == 0:
                num = str(k + 1)
            elif ppp == 1 or lp['ppp'] == 'GRIDARRAY':
                num = pin['nums'][0]
            else:
                num = pin['nums'][max(p.device, 1) - 1]
            if pin['type'] == 'PWR':
                (tx, ty), _, _ = pwr_geom(pin, W, H)
                tx, ty = transform(tx, ty, W, H, p.rot, p.mirror)
                pwr_pts.append((pin['name'], (p.x + tx, p.y + ty)))
            if num == '0':
                continue
            if not p.ref:
                continue   # ref-less parts become virtual '#' symbols in KiCad (no netlist entry)
            ref = base_ref(p, ppp)
            if pin['type'] == 'PWR':
                uf.u(('pin', ref, num), ('net', pin['name']))
                continue
            (tx, ty), _, _ = pin_geom(pin, W, H)
            tx, ty = transform(tx, ty, W, H, p.rot, p.mirror)
            pins[(ref, num)] = (p.x + tx, p.y + ty)
    pts = list(pins.items())
    # wires: connect touching wires
    for i, a in enumerate(sch.wires):
        for b in sch.wires[i + 1:]:
            for e in ((a[0], a[1]), (a[2], a[3])):
                if on_seg(e, b):
                    uf.u(W_(a), W_(b))
            for e in ((b[0], b[1]), (b[2], b[3])):
                if on_seg(e, a):
                    uf.u(W_(a), W_(b))
    # junction dots join everything passing through them (crossing wires included)
    for j in sch.junctions:
        on = [w for w in sch.wires if on_seg(j, w)]
        for w in on[1:]:
            uf.u(W_(on[0]), W_(w))
    for (ref, num), pt in pts:
        uf.f(('pin', ref, num))
        for w in sch.wires:
            if on_seg(pt, w):
                uf.u(('pin', ref, num), W_(w))
        for (r2, n2), pt2 in pts:
            if pt2 == pt and (r2, n2) != (ref, num):
                uf.u(('pin', ref, num), ('pin', r2, n2))
    for name, pt in pwr_pts:   # an invisible power pin also connects to what touches it
        for w in sch.wires:
            if on_seg(pt, w):
                uf.u(('net', name), W_(w))
        for (ref, num), pt2 in pts:
            if pt2 == pt:
                uf.u(('net', name), ('pin', ref, num))
    for l in sch.labels:
        for w in sch.wires:
            if on_seg((l['x'], l['y']), w):
                uf.u(('lab', tag, l['text'].upper()), W_(w))
    for pw in sch.powers:
        for w in sch.wires:
            if on_seg((pw['x'], pw['y']), w):
                uf.u(('net', pw['name']), W_(w))
        for (ref, num), pt in pts:
            if pt == (pw['x'], pw['y']):
                uf.u(('net', pw['name']), ('pin', ref, num))
    ends = {(v[0], v[1]) for v in sch.wires + sch.buses} | {(v[2], v[3]) for v in sch.wires + sch.buses}
    for pt in sch.ports:
        c = (port_connection(pt, ends), pt['y'])
        for w in sch.wires:
            if on_seg(c, w):
                uf.u(('port', tag, pt['name'].upper()), W_(w))
    for sh in sch.sheets:
        ctag = tag + '/' + sh['file'].upper()
        for n in sh['nets']:
            c = (sh['x'] if n['side'] == 'L' else sh['x'] + sh['w'], sh['y'] + n['y'] - 4)
            for w in sch.wires + sch.buses:
                if on_seg(c, w):
                    uf.u(('port', ctag, n['name'].upper()), W_(w))
            m = re.match(r'^(.*)\[(\d+)\.\.(\d+)\]$', n['name'].upper())
            if m:   # bus port: members connect by name across the sheet boundary
                a_, b_ = sorted((int(m.group(2)), int(m.group(3))))
                for i in range(a_, b_ + 1):
                    uf.u(('lab', ctag, f'{m.group(1)}{i}'), ('lab', tag, f'{m.group(1)}{i}'))
    if not top:
        return uf
    return groups_of(uf)


def groups_of(uf):
    groups = {}
    for k in list(uf.p):
        if k[0] == 'pin':
            groups.setdefault(uf.f(k), set()).add((k[1], k[2]))
    return [g for g in groups.values()]


def hier_nets(root_path, conv):
    """Connectivity of a whole hierarchy: each sheet's ports join the parent's sheet net pins."""
    uf = UF()
    def walk(path, tag, seen):
        sch = Schematic(path)
        orcad_nets(sch, conv, uf, tag)
        d = os.path.dirname(path) or '.'
        for sh in sch.sheets:
            f = next((os.path.join(d, x) for x in os.listdir(d) if x.upper() == os.path.basename(sh['file']).upper()), None)
            ctag = tag + '/' + sh['file'].upper()
            if f and ctag not in seen:
                seen.add(ctag)
                walk(f, ctag, seen)
    walk(root_path, '', set())
    return groups_of(uf)


def kicad_nets(path):
    t = open(path).read()
    nets = []
    for m in re.finditer(r'\(net \(code "?\d+"?\) \(name "([^"]*)"\)(.*?)\)\s*(?=\(net |\)\s*\)\s*$)', t, re.S):
        nodes = set(re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', m.group(2)))
        nets.append(nodes)
    return nets


def compare(on, kn):
    def owner(groups):
        d = {}
        for i, g in enumerate(groups):
            for pin in g:
                d[pin] = i
        return d
    oo, ko = owner(on), owner(kn)
    bad = 0
    pins = [p for p in oo if p in ko]
    # two pins together in one, apart in the other
    issues = []
    for g in on:
        g2 = [p for p in g if p in ko]
        if len({ko[p] for p in g2}) > 1:
            parts = {}
            for p in g2:
                parts.setdefault(ko[p], []).append(p)
            issues.append(('split in KiCad', [sorted(v) for v in parts.values()]))
    for g in kn:
        g2 = [p for p in g if p in oo]
        if len({oo[p] for p in g2}) > 1:
            issues.append(('merged in KiCad', sorted(g2)))
    missing = [p for p in oo if p not in ko]
    return len(pins), issues, missing


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Compare the nets of an OrCAD design with the KiCad '
                                             'netlist of its conversion.')
    ap.add_argument('sch')
    ap.add_argument('net')
    ap.add_argument('-l', '--lib', action='append', default=[],
                    help='libraries to use, the first one first (default: those the conversion '
                         "used: the design's own library, its library folder and remembered choices)")
    ap.add_argument('-o', '--out', help="the conversion's output folder (default <name>_KiCad)")
    a = ap.parse_args()
    if a.lib:
        libs = [load_library(p) for p in a.lib]
    else:
        from kiot.core import settings as kset
        from kiot.core.libraries import Libraries
        cfg, _ = kset.load(a.sch, None, a.out)
        libs = Libraries.for_design(a.sch, cfg['library_folder'] or None, cfg['parts'],
                                     subfolders=cfg.get('library_subfolders', False))
    conv = Converter(libs, warn=lambda *x: None)
    on = hier_nets(a.sch, conv)
    kn = kicad_nets(a.net)
    n, issues, missing = compare(on, kn)
    print(f'{os.path.basename(a.sch)}: {n} pins compared, {len(issues)} net differences, {len(missing)} pins missing in KiCad netlist')
    for i in issues[:15]:
        print('  ', i[0], i[1][:12])
    if missing:
        print('   missing:', missing[:15])
