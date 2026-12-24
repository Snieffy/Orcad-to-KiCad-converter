# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""Reader for OrCAD SDT III binary schematics (.SCH)."""
import struct


class SchError(Exception):
    pass


def _pstr(b, o):
    n = b[o]
    return b[o + 1:o + 1 + n].decode('latin-1'), o + 1 + n


class Part:
    pass


class Schematic:
    def __init__(self, path):
        b = open(path, 'rb').read()
        if not b.startswith(b'Schematic FILE'):
            raise SchError(f'{path}: not an OrCAD schematic')
        self.path = path
        self.cursor = struct.unpack_from('<hh', b, 0x1a)
        self.parts, self.wires, self.buses, self.junctions = [], [], [], []
        self.ports, self.labels, self.entries, self.dashed = [], [], [], []
        self.powers, self.texts, self.sheets, self.markers = [], [], [], []
        self.title = {}
        self.unknown = []
        o = 0x20
        while o < len(b):
            tag = b[o] & 0x0f
            ln = struct.unpack_from('<H', b, o + 1)[0]
            body = b[o + 3:o + 3 + ln]
            o += 3 + ln
            if tag == 15:
                break
            self._record(tag, body)
        names = []
        while o < len(b):
            s, o = _pstr(b, o)
            names.append(s)
        if len(names) != len(self.parts):
            raise SchError(f'{path}: {len(self.parts)} parts but {len(names)} part names')
        for p, n in zip(self.parts, names):
            p.libname = n

    def _record(self, tag, d):
        h = lambda o, n=1: struct.unpack_from('<%dh' % n, d, o)
        if tag == 0:
            sheet, nsheets, size = struct.unpack_from('<HHB', d, 0)
            t = {'sheet': sheet, 'nsheets': nsheets, 'size': size & 0x0f, 'visible': not (size & 0x80)}
            o = 5
            keys = ['date', 'docno', 'rev', 'title', 'org', 'addr1', 'addr2', 'addr3', 'addr4']
            slots = [19, 37, 4, 45, 45, 45, 45, 45, 45]  # slot sizes incl. length byte (from SDT4 doc)
            for k, sz in zip(keys, slots):
                if o >= len(d):
                    break
                n = min(d[o], sz - 1)
                t[k] = d[o + 1:o + 1 + n].decode('latin-1').strip()
                o += sz
            self.title = t
        elif tag == 2:
            p = Part()
            p.x, p.y, p.rx, p.ry, p.vx, p.vy = h(0, 6)
            ob = d[12]
            p.device = ob & 0x1f
            p.rot = (ob >> 5) & 3
            p.mirror = bool(ob & 0x80)
            p.flags = d[13]
            p.fieldvis = d[14]
            p.convert = bool(p.flags & 0x01)
            p.raw = d[12:28]
            p.ref, o = _pstr(d, 28)
            p.value, o = _pstr(d, o)
            p.fields = []
            if p.flags & 0x40:
                for k in range(8):
                    fx, fy = struct.unpack_from('<hh', d, o)
                    s, o = _pstr(d, o + 4)
                    p.fields.append((fx, fy, s, not (p.fieldvis & (1 << k))))
            self.parts.append(p)
        elif tag == 3:
            self.wires.append(h(0, 4))
        elif tag == 4:
            self.buses.append(h(0, 4))
        elif tag == 5:
            self.junctions.append(h(0, 2))
        elif tag == 6:
            x, y = h(0, 2)
            self.ports.append({'x': x, 'y': y, 'width': d[4], 'type': d[5], 'name': _pstr(d, 6)[0]})
        elif tag == 7:
            x, y, s = h(0, 3)
            self.labels.append({'x': x, 'y': y, 'size': s, 'text': _pstr(d, 6)[0]})
        elif tag == 8:
            x, y = h(0, 2)
            self.entries.append({'x': x, 'y': y, 'type': d[4]})
        elif tag == 9:
            self.dashed.append(h(0, 4))
        elif tag == 10:
            x, y = h(0, 2)
            self.powers.append({'x': x, 'y': y, 'type': d[4], 'name': _pstr(d, 5)[0]})
        elif tag == 11:
            x, y, s = h(0, 3)
            self.texts.append({'x': x, 'y': y, 'size': s, 'text': _pstr(d, 6)[0]})
        elif tag == 1:
            x, y, w, hh = h(0, 4)
            nnets = d[12]
            fname, o = _pstr(d, 13)
            sname, o = _pstr(d, o)
            nets = []
            for _ in range(nnets):
                # i16 x of the net name text from the sheet edge: inside the left edge (+0.11")
                # for a left-side net, negative (back from the right edge) for a right-side net
                xo, yo = struct.unpack_from('<hh', d, o)
                typ = d[o + 4]
                name, o = _pstr(d, o + 5)
                nets.append({'side': 'R' if xo < 0 else 'L', 'x': xo, 'y': yo, 'type': typ, 'name': name})
            self.sheets.append({'x': x, 'y': y, 'w': w, 'h': hh, 'file': fname, 'name': sname, 'nets': nets})
        elif tag == 12:
            self.markers.append(d)
        else:
            self.unknown.append((tag, d))


if __name__ == '__main__':
    import sys
    s = Schematic(sys.argv[1])
    print(s.title)
    print(len(s.parts), 'parts', len(s.wires), 'wires', len(s.buses), 'buses', len(s.junctions), 'junctions',
          len(s.ports), 'ports', len(s.labels), 'labels', len(s.powers), 'powers', len(s.texts), 'texts',
          len(s.sheets), 'sheets', len(s.markers), 'markers', len(s.unknown), 'unknown')
    for sh in s.sheets:
        print(sh)
    for p in s.ports:
        print('port', p)
    for l in s.labels[:5]:
        print('label', l)
    for e in s.entries[:3]:
        print('entry', e)
