# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""Reader for OrCAD SDT III binary libraries (.LIB)."""
import struct

PIN_TYPES = ['IN', 'I/O', 'OUT', 'OC', 'PAS', 'HIZ', 'OE', 'PWR']  # bits 5-7 of pin flags (to verify OC/HIZ/OE)


class LibError(Exception):
    pass


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def i16(b, o):
    return struct.unpack_from('<h', b, o)[0]


def fmt(v):
    """coordinate in 0.01 inch -> SRC style string (+1.3)"""
    s = '-' if v < 0 else '+'
    v = abs(v)
    return f'{s}{v // 10}.{v % 10}'


class Library:
    def __init__(self, path):
        b = self.b = open(path, 'rb').read()
        if not b.startswith(b'LIBRARY OBJECT'):
            raise LibError(f'{path}: not an OrCAD library')
        isz = u16(b, 0x1b)
        o = 0x1d + isz
        nsz = u16(b, o)
        self.names_tab = b[o + 2:o + 2 + nsz]
        tab = o + 2 + nsz                        # 64 byte hash table, then prefix table
        self.prefixes = []
        for k in range(16):
            pre = b[tab + 64 + 8 * k:tab + 72 + 8 * k]
            sh = b[tab + 192 + 8 * k:tab + 200 + 8 * k]
            if pre[0]:
                self.prefixes.append((pre[1:1 + pre[0]].decode('latin-1'), sh[1:1 + sh[0]].decode('latin-1')))
        self.base = o + 2 + nsz + 320            # part section: u16 size + records
        psz = u16(b, self.base)
        self.bpool = self.base + 2 + psz          # bitmap section: u16 size + data
        bsz = u16(b, self.bpool)
        self.vpool = self.bpool + 2 + bsz         # vector section: u16 size + data
        vsz = u16(b, self.vpool)
        self.spool = self.vpool + 2 + vsz         # sheet-path section: u16 per index entry, u16 size + strings
        self.index = []
        self.variants = {}                         # name -> prefixes it exists with (prefix libraries)
        self.sheetpaths = {}                       # name -> schematic file of a sheet part
        nidx = isz // 8
        for k, i in enumerate(range(0x1d + 8, 0x1d + isz, 8), start=1):
            _, nofs, dofs, mask = struct.unpack_from('<HHHH', b, i)
            n = self.names_tab[nofs]
            name = self.names_tab[nofs + 1:nofs + 1 + n].decode('latin-1')
            self.index.append((name, dofs))
            # bit (15 - j) set: the part exists with prefix j (e.g. 00A -> 74LS00A, 74HCT00A, ...)
            if self.prefixes:
                self.variants[name] = [pre for j, (pre, _) in enumerate(self.prefixes) if mask & (0x8000 >> j)]
            if self.spool + 2 * nidx + 2 <= len(b):
                sp = u16(b, self.spool + 2 * k)
                if sp != 0xFFFF:
                    s0 = self.spool + 2 * nidx + 2 + sp
                    self.sheetpaths[name] = b[s0 + 1:s0 + 1 + b[s0]].decode('latin-1')
        self.unknown_ops = set()
        self.parts = []
        # group aliases: several names can point at the same record
        by_ofs = {}
        for name, d in self.index:
            by_ofs.setdefault(d, []).append(name)
        for d in sorted(by_ofs):
            p = self.read_part(d)
            p['names'] = by_ofs[d]
            self.parts.append(p)

    # --- helpers -----------------------------------------------------
    def read_bitmap(self, ofs, xs, ys):
        b = self.b
        data = self.bpool + 2 + ofs
        w, h = xs + 1, ys + 1
        rb = (w + 7) // 8
        rows = []
        for r in range(h):
            row = b[data + r * rb:data + (r + 1) * rb]
            bits = ''.join('#' if row[c // 8] & (0x80 >> (c % 8)) else '.' for c in range(w))
            rows.append(bits)
        vecofs = u16(b, data - 2)
        return rows, vecofs

    def read_vectors(self, ofs):
        b = self.b
        p = self.vpool + ofs
        ln = u16(b, p)
        end = p + 2 + ln
        q = p + 2
        out = []
        while q < end:
            op = b[q]
            q += 1
            if op == 0:
                break
            if op == 1:
                out.append(('LINE',) + tuple(fmt(i16(b, q + 2 * k)) for k in range(4)))
                q += 8
            elif op == 2:
                out.append(('CIRCLE',) + tuple(fmt(i16(b, q + 2 * k)) for k in range(3)))
                q += 6
            elif op == 3:
                x, y, size = fmt(i16(b, q)), fmt(i16(b, q + 2)), b[q + 4]
                n = b[q + 5]
                out.append(('TEXT', x, y, str(size), b[q + 6:q + 6 + n].decode('latin-1')))
                q += 6 + n
            elif op == 4:
                out.append(('ARC',) + tuple(fmt(i16(b, q + 2 * k)) for k in range(7)))
                q += 14
            elif op == 5:
                out.append(('FILL',) + tuple(fmt(i16(b, q + 2 * k)) for k in range(2)))
                q += 4
            else:
                self.unknown_ops.add(op)
                out.append(('?%d' % op, b[q:end].hex(' ')))
                break
        return out

    def read_pins(self, r, q, npins, ppp, grid=False):
        pins = []
        for _ in range(npins):
            pos, fl = r[q], r[q + 1]
            n = r[q + 2]
            name = r[q + 3:q + 3 + n]
            q += 3 + n
            if grid:
                nums = [r[q + 1:q + 1 + r[q]].decode('latin-1')]
                q += 1 + r[q]
            else:
                nums = list(r[q:q + ppp])
                q += ppp
            if pos & 0x80:
                side = 'T' if fl & 1 else 'B'
            else:
                side = 'R' if fl & 1 else 'L'
            mods = []
            if fl & 0x08:
                mods.append('DOT')
            if fl & 0x04:
                mods.append('CLK')
            if fl & 0x10:
                mods.append('SHORT')
            # overbar: chars with bit 7 set -> char + '\'
            nm = ''.join((chr(c & 0x7f) + '\\') if c & 0x80 else chr(c) for c in name)
            pins.append({'pos': f'{side}{pos & 0x7f}', 'nums': [str(x) for x in nums],
                         'mods': mods, 'type': PIN_TYPES[fl >> 5], 'name': nm, 'rawfl': fl})
        return pins, q

    # --- part record --------------------------------------------------
    def read_part(self, d):
        b = self.b
        p = self.base + d
        ln = u16(b, p)
        r = b[p + 2:p + 2 + ln]
        xs, ys, pppb, fl, npins = struct.unpack_from('<HHBBH', r, 0)
        ppp = pppb & 0x1f
        has_conv = bool(fl & 0x02)        # flag 0x02: a CONVERT (DeMorgan) form follows
        has_bmp = bool(fl & 0x04)
        nofs = 4 if has_bmp else 1
        nsets = 2 if has_conv else 1
        ofs = struct.unpack_from('<%dH' % (nofs * nsets), r, 8)
        q = 8 + 2 * nofs * nsets
        ref = r[q + 1:q + 1 + r[q]].decode('latin-1')
        q += 1 + r[q]
        grid = bool(fl & 0x80)
        part = {'x': xs // 10, 'y': ys // 10, 'ppp': 'GRIDARRAY' if grid else str(ppp), 'ref': ref or None,
                'rawppp': pppb, 'rawfl': fl, 'ofs': ofs}
        part['pins'], q = self.read_pins(r, q, npins, ppp, grid)
        if has_conv:
            cp, q = self.read_pins(r, q, npins, ppp, grid)
            part['convert'] = {'pins': cp}
        part['tail'] = r[q:].hex(' ')
        if has_bmp:
            part['bitmap'], vo = self.read_bitmap(ofs[1], xs, ys)
            if vo != 0xffff:
                part['vectors'] = self.read_vectors(vo)
            if has_conv:
                part['convert']['bitmap'], vo = self.read_bitmap(ofs[5], xs, ys)
                if vo != 0xffff:
                    part['convert']['vectors'] = self.read_vectors(vo)
        return part


if __name__ == '__main__':
    import sys
    lib = Library(sys.argv[1])
    for p in lib.parts:
        print(p['names'], p['ref'], p['x'], p['y'], p['ppp'], hex(p['rawppp']), hex(p['rawfl']),
              len(p['pins']), 'bmp' if p.get('bitmap') else '', len(p.get('vectors') or []), p['tail'])
    print('unknown vector ops:', lib.unknown_ops)
