# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/schematic/kicad9.py -- The KiCad project file, symbol libraries and the KiCad 9 format
"""
import re
import json
import os

from kiot.core import fonts
from kiot.schematic.symbols import SymbolWriter, sym_name

# tuned for converted 1980s schematics), except pin_to_pin stays a warning: OrCAD has no
# open-collector pin type, so wired-OR outputs are typed Output.
ERC_RULE_SEVERITIES = {
    "bus_definition_conflict": "error", "bus_entry_needed": "error", "bus_to_bus_conflict": "error",
    "bus_to_net_conflict": "error", "different_unit_footprint": "error", "different_unit_net": "error",
    "duplicate_reference": "error", "duplicate_sheet_names": "error", "endpoint_off_grid": "ignore",
    "extra_units": "error", "footprint_filter": "ignore", "footprint_link_issues": "ignore",
    "four_way_junction": "ignore", "global_label_dangling": "warning", "hier_label_mismatch": "error",
    "label_dangling": "error", "label_multiple_wires": "warning", "lib_symbol_issues": "ignore",
    "lib_symbol_mismatch": "ignore", "missing_bidi_pin": "warning", "missing_input_pin": "warning",
    "missing_power_pin": "error", "missing_unit": "ignore", "multiple_net_names": "warning",
    "net_not_bus_member": "warning", "no_connect_connected": "warning", "no_connect_dangling": "warning",
    "pin_not_connected": "ignore", "pin_not_driven": "warning", "pin_to_pin": "warning",
    "power_pin_not_driven": "warning", "same_local_global_label": "warning",
    "similar_label_and_power": "warning", "similar_labels": "warning", "similar_power": "warning",
    "simulation_model_issue": "ignore", "single_global_label": "ignore", "unannotated": "error",
    "unconnected_wire_endpoint": "ignore", "undefined_netclass": "error", "unit_value_mismatch": "error",
    "unresolved_variable": "error", "wire_dangling": "error",
}


# KiCad's default pin conflict map, except Output-Output = warning (wired-OR, see above)
ERC_PIN_MAP = [[0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2], [0, 1, 0, 1, 0, 0, 1, 0, 2, 2, 2, 2],
               [0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 2], [0, 1, 0, 0, 0, 0, 1, 1, 2, 1, 1, 2],
               [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2], [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2],
               [1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 2], [0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 2],
               [0, 2, 1, 2, 0, 0, 1, 0, 2, 2, 2, 2], [0, 2, 0, 1, 0, 0, 1, 0, 2, 0, 0, 2],
               [0, 2, 1, 1, 0, 0, 1, 0, 2, 0, 0, 2], [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2]]


def write_project(path, wks_name, pages):
    name = os.path.basename(path)
    d = {'meta': {'filename': name, 'version': 3},
         'erc': {'erc_exclusions': [], 'meta': {'version': 0}, 'pin_map': ERC_PIN_MAP,
                 'rule_severities': dict(ERC_RULE_SEVERITIES)},
         'schematic': {'page_layout_descr_file': wks_name, 'drawing': {}, 'legacy_lib_dir': '', 'legacy_lib_list': []},
         'sheets': [[u.split('/')[-1], n] for u, n in pages],
         'text_variables': {}}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=2)


# ---------------------------------------------------------------- KiCad 9 output
# The writer produces KiCad 7 syntax (which the locally available kicad-cli 7 can load for
# verification); to_kicad9() rewrites it into the KiCad 9 file format (as written by
# KiCad 9.0: quoted uuids, (hide yes) flags, generator_version, embedded_fonts).
KICAD9_SCH = '20250114'
KICAD9_SYM = '20241209'


_KICAD7 = re.compile(r'"(?:\\.|[^"\\])*"'          # a string: copied verbatim
                     r'|(?<=[ \n])hide(?=[ )\n])'
                     r'| \(convert 1\)'                 # base body style is the default
                     r'|\(fields_autoplaced\)'
                     r'|\(uuid (?!")([^)]*)\)'
                     r'|\(font (?=\(size )')


def _kicad9_token(m, face):
    t = m.group(0)
    if t[0] == '"':
        return t
    if t == '(font ':
        return t + face
    if t == 'hide':
        return '(hide yes)'
    if t == ' (convert 1)':
        return ''
    if t == '(fields_autoplaced)':
        return '(fields_autoplaced yes)'
    return f'(uuid "{m.group(1)}")'


def to_kicad9(text, font=fonts.KICAD_FONT):
    """The writer's text as a KiCad 9 file, every text in the font named."""
    face = fonts.face(font)
    t = _KICAD7.sub(lambda m: _kicad9_token(m, face), text)
    t = t.replace('(kicad_sch (version 20230121) (generator kiot)',
                  f'(kicad_sch (version {KICAD9_SCH}) (generator "kiot") (generator_version "9.0")', 1)
    t = t.replace('(kicad_symbol_lib (version 20220914) (generator kiot)',
                  f'(kicad_symbol_lib (version {KICAD9_SYM}) (generator "kiot") (generator_version "9.0")', 1)
    t = t.rstrip()
    assert t.endswith(')')
    if t.startswith('(kicad_symbol_lib'):
        # a symbol library has no library-level (embedded_fonts): KiCad 9 refuses the file
        return t + '\n'
    return t[:-1].rstrip() + '\n(embedded_fonts no)\n)\n'


def write_symbol_library(path, symbols, font=fonts.KICAD_FONT):
    """Write symbols ((symbol ...) texts, KiCad 7 syntax as SymbolWriter makes them) as a KiCad 9
    symbol library."""
    text = '(kicad_symbol_lib (version 20220914) (generator kiot)\n' + '\n'.join(symbols) + '\n)\n'
    with open(path, 'w', encoding='utf-8') as f:
        f.write(to_kicad9(text, font))


def library_symbols(lib):
    """Every part of an OrCAD library as KiCad symbols, one per name (an alias is a symbol of
    its own): [(name, KiCad name, (symbol ...))]."""
    out = []
    for got in library_symbol_steps(lib):
        out.extend(got)
    return out


def library_symbol_steps(lib):
    """library_symbols() one part at a time: yields the part's [(name, KiCad name, (symbol ...))]."""
    sw = SymbolWriter()
    seen = set()
    for p in lib.parts:
        got = []
        for n in p['names']:
            ident = sym_name(n)
            k, i = ident, 2
            while k.upper() in seen:
                k, i = f'{ident}_{i}', i + 1
            seen.add(k.upper())
            got.append((n, k, sw.symbol(p, n, ident=k)))
        yield got
