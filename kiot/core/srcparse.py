# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""Parse OrCAD SDT III library source (.SRC, as written by DECOMP) into dicts."""
import re

PIN_TYPES = ('IN', 'OUT', 'I/O', 'OC', 'OE', 'PAS', 'PWR', 'HIZ')


def strip_comments(t):
    return re.sub(r'\{[^}]*\}', ' ', t)


def tokenize(line):
    toks = []
    i = 0
    while i < len(line):
        c = line[i]
        if c.isspace():
            i += 1
        elif c == "'":
            j = i + 1
            s = ''
            while j < len(line):
                if line[j] == "'":
                    if j + 1 < len(line) and line[j + 1] == "'":
                        s += "'"
                        j += 2
                        continue
                    break
                s += line[j]
                j += 1
            toks.append(('S', s))
            i = j + 1
        else:
            j = i
            while j < len(line) and not line[j].isspace() and line[j] != "'":
                j += 1
            toks.append(('W', line[i:j]))
            i = j
    return toks


def parse(path):
    raw = open(path, 'rb').read().split(b'\x1a')[0].decode('latin-1').replace('\r', '')
    lines = []
    for ln in raw.split('\n'):
        # bitmap rows: keep the part after the closing comment
        m = re.match(r'^\{\s*[\d.]+\}([.#]*)\s*$', ln)
        if m:
            lines.append(('BMP', m.group(1)))
            continue
        ln = strip_comments(ln).rstrip()
        if ln.strip():
            lines.append(('TXT', ln))
    parts = []
    i = 0
    # skip PREFIX ... END
    prefixes = []
    if i < len(lines) and lines[i][1].strip() == 'PREFIX':
        i += 1
        while lines[i][1].strip() != 'END':
            prefixes.append(lines[i][1].strip())
            i += 1
        i += 1
    cur = None
    mode = None  # 'pins', 'cpins', 'vec', 'cvec'
    while i < len(lines):
        kind, ln = lines[i]
        i += 1
        if kind == 'BMP':
            tgt = cur['convert'] if mode in ('cpins', 'cbmp') else cur
            tgt.setdefault('bitmap', []).append(ln)
            mode = 'cbmp' if mode in ('cpins', 'cbmp') else 'bmp'
            continue
        toks = tokenize(ln)
        t0 = toks[0]
        if t0[0] == 'S' and (mode in (None, 'pins', 'bmp', 'cbmp', 'cpins', 'vecend') or cur is None):
            # new part (names) unless we are inside a part header
            if cur is None or mode != 'names':
                cur = {'names': [], 'ref': None, 'pins': [], 'vectors': None}
                parts.append(cur)
                mode = 'names'
            cur['names'] += [s for k, s in toks if k == 'S']
            continue
        if mode == 'names' and t0[0] == 'S':
            cur['names'] += [s for k, s in toks if k == 'S']
            continue
        w = t0[1]
        if w == 'REFERENCE':
            cur['ref'] = toks[1][1]
            continue
        if mode == 'names' and re.match(r'^\d+$', w):
            cur['x'], cur['y'] = int(toks[0][1]), int(toks[1][1])
            cur['ppp'] = toks[2][1]  # number or GRIDARRAY
            mode = 'pins'
            continue
        if w == 'SheetPath':
            cur['sheetpath'] = toks[1][1]
            continue
        if w == 'CONVERT':
            if len(toks) > 1:
                cur['convert'] = {'ref': toks[1][1]}
                mode = 'vecend'
            else:
                cur['convert'] = {'pins': []}
                mode = 'cpins'
            continue
        if w == 'BITMAP' and len(toks) > 1:
            (cur['convert'] if mode == 'cpins' else cur)['bitmap_ref'] = toks[1][1]
            continue
        if w == 'VECTOR':
            vec = []
            tgt = cur['convert'] if mode in ('cpins', 'cbmp') else cur
            tgt['vectors'] = vec
            while True:
                kind2, l2 = lines[i]
                i += 1
                tk = l2.split()
                if tk[0] == 'END':
                    break
                if tk[0] == 'TEXT':
                    m = re.match(r"\s*TEXT\s+(\S+)\s+(\S+)\s+(\S+)\s+'(.*)'\s*$", l2)
                    vec.append(('TEXT', m.group(1), m.group(2), m.group(3), m.group(4)))
                else:
                    vec.append(tuple(tk))
            continue
        if re.match(r'^[LRTB]\d+$', w):
            pin = {'pos': w, 'nums': [], 'mods': [], 'type': None, 'name': None}
            for k, s in toks[1:]:
                if k == 'S':
                    pin['name'] = s
                elif s.upper() in PIN_TYPES:
                    pin['type'] = s.upper()
                elif s in ('DOT', 'CLK', 'SHORT'):
                    pin['mods'].append(s)
                else:
                    pin['nums'].append(s)
            (cur['convert']['pins'] if mode in ('cpins',) else cur['pins']).append(pin)
            continue
        raise ValueError(f'{path}: cannot parse line {ln!r}')
    return {'prefixes': prefixes, 'parts': parts}


if __name__ == '__main__':
    import sys
    d = parse(sys.argv[1])
    for p in d['parts']:
        print(p['names'], p.get('ref'), p.get('x'), p.get('y'), p.get('ppp'), len(p['pins']),
              'bmp' if p.get('bitmap') else '', 'vec' if p.get('vectors') else '',
              'conv' if p.get('convert') else '')
