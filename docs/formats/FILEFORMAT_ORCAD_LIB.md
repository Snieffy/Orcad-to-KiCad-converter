# OrCAD SDT III `.LIB` File Format

Description of the binary part libraries of OrCAD/SDT III V3.20 for DOS, as written by COMPOSER (from source) and LIBARCH (archive of the parts used in a design), and read by DRAFT. It is derived from real libraries and checked against OrCAD's own decompiler (DECOMP): every part of every library with a DECOMP source reads back identically (243 of 243 parts), and the large stock libraries (TTL, IC74XX, DEVICE, MOTO) parse with no bytes left over. The schematic format is described in [FILEFORMAT_ORCAD_SCH.md](FILEFORMAT_ORCAD_SCH.md), the configuration file in [FILEFORMAT_ORCAD_OVL.md](FILEFORMAT_ORCAD_OVL.md).

## Contents

- [About this document](#about-this-document)
- [1. File layout](#1-file-layout)
- [2. Header and index](#2-header-and-index)
- [3. Name table, hash table, PREFIX block](#3-name-table-hash-table-prefix-block)
- [4. Part records](#4-part-records)
- [5. Pins](#5-pins)
- [6. Bitmaps](#6-bitmaps)
- [7. Vectors](#7-vectors)
- [8. Sheet paths](#8-sheet-paths)
- [9. Library source (DECOMP / COMPOSER)](#9-library-source-decomp--composer)
- [10. Worked example](#10-worked-example)
- [Appendix A. Unknowns](#appendix-a-unknowns)

---

## About this document

**Conventions.**

- All integers are little endian and unaligned.
- Part sizes are in OrCAD units of 0.01" (always multiples of 10); pin positions are in grid units of 0.1" along a side; vector coordinates are signed 16-bit in 0.01" from the body's top-left corner, y down.
- Text is in the DOS character set (code page 437).
- "Offset" in a section means: from the section's own `u16` size field.

**Notation**:

| Notation | Meaning |
|---|---|
| `u8`, `u16` | unsigned 8-, 16-bit integer |
| `i16` | signed 16-bit integer |
| `pstr` | Pascal string: `u8` length *n*, then *n* characters |
| `pstr8` | a `pstr` in a fixed 8-byte field |

---

## 1. File layout

![The layout of a .LIB file](assets/orcad_lib_file_map.svg)

*Figure 1. The layout of a `.LIB` file.*

```
0x00  "LIBRARY OBJECT" CR LF 1A, zeros       signature
0x19  u16 = 6
0x1B  u16  index size (8 bytes per entry, dummy entry included)
0x1D  index entries
      u16 size + name table
      hash table          64 bytes
      PREFIX block        16 prefixes + 16 shorthands, 8 bytes each
      u16 size + part records
      u16 size + bitmap blocks
      u16 size + vector blocks
      u16 per index entry + u16 size + sheet paths
```

Each section follows the previous one directly; the sizes are the only way to find the next.

## 2. Header and index

| Offset | Type | Value | Meaning |
|---|---|---|---|
| 0x00 | 17 bytes | `"LIBRARY OBJECT"` 0D 0A 1A | signature |
| 0x11 | 8 bytes | 0 | |
| 0x19 | `u16` | 6 | constant in every library |
| 0x1B | `u16` | | index size in bytes = 8 × (number of names + 1) |
| 0x1D | | | index entries |

Index entry, 8 bytes. The first entry is a dummy (name offset 0 = the empty name); entry numbers count from it, so the first real name is entry 1. Entries are sorted by name.

| Offset | Type | Meaning |
|---|---|---|
| 0 | `u16` | next entry in the same hash bucket (0 = end of chain) |
| 2 | `u16` | offset of the name in the name table, counted from the first name (after the size field) |
| 4 | `u16` | offset of the part record, counted from the part section's size field |
| 6 | `u16` | prefix mask (§3.3); 0 in libraries without a PREFIX block |

Several names can point at the same part record: aliases.

## 3. Name table, hash table, PREFIX block

### 3.1 Name table

`u16` size, then the names as `pstr`, starting with the empty name of the dummy entry (one 0 byte).

### 3.2 Hash table

64 bytes: 32 × `u16`, the number of the first index entry of each hash bucket (0 = empty). Entries of one bucket are chained through the index (§2). The hash function is only needed to write a library; a reader can scan the index.

### 3.3 PREFIX block and prefix mask

16 × `pstr8` prefixes, then 16 × `pstr8` shorthands. Only the family libraries (TTL, IC74XX) use them:

| j | Prefix | Shorthand |
|---|---|---|
| 0 | 74LS | LS |
| 1 | 74S | S |
| 2 | 74ALS | ALS |
| 3 | 74AS | AS |
| 4 | 74HCT | HCT |
| 5 | 74HC | HC |
| 6 | 74ACT | ACT |
| 7 | 74AC | AC |
| 8 | 74AHCT | AHCT |
| 9 | 74F | F |
| 10 | 74 | |

*(IC74XX; TTL also has 74FCT and 74C.)*

Such a library stores its parts without the family prefix (`00`, `00A`). A part name in a schematic (`74LS00A`) is found by removing a known prefix. The index entry's prefix mask lists the families a part exists in: bit (15 − j) set = prefix j. Example: `00A` in IC74XX has mask 0x8C20 = bits 15, 11, 10 and 5 = 74LS, 74HCT, 74HC and 74, the four choices DRAFT offers when getting `00A`.

## 4. Part records

The part section is a `u16` size followed by the part records. A part record:

| Offset | Type | Meaning |
|---|---|---|
| 0 | `u16` | record length (from offset 2) |
| 2 | `u16` | body width X, 0.01" |
| 4 | `u16` | body height Y, 0.01" |
| 6 | `u8` | bits 0–4: parts per package (0 = pin numbers not shown); bits 5–7: often set on parts with a CONVERT form, but not reliably (a part with a CONVERT form can have only 0x20 here): use flag 0x02 (offset 7) instead; their meaning is not known (Appendix A) |
| 7 | `u8` | flags (table below) |
| 8 | `u16` | pin count *n* (per form) |
| 10 | `u16` × *k* | offsets: block part *k* = 1; graphic part *k* = 4, where the last three point at the full-size bitmap and its two smaller copies in the bitmap section (§6); doubled with a CONVERT form |
| | `pstr` | reference prefix (e.g. `U`; empty = DRAFT's default) |
| | *n* × pin | pins of the normal form (§5) |
| | *n* × pin | pins of the CONVERT form, if any |

Flags (offset 7):

| Bit | Meaning |
|---|---|
| 0x01 | seen only on some parts with a CONVERT form (Appendix A) |
| 0x02 | has a CONVERT form: a second set of offsets, pins and graphics follows (set on every part that has one) |
| 0x04 | graphic part: has bitmaps (and usually vectors) |
| 0x08 | has non-PWR pins on the left side |
| 0x10 | has non-PWR pins on the bottom |
| 0x20 | has non-PWR pins on the right side |
| 0x40 | has non-PWR pins on the top |
| 0x80 | GRIDARRAY: pin numbers are strings (e.g. `A1` on a PGA) |

The side bits match the pins in every part of every library. A part without bitmap (flag 0x04 clear) is drawn as a rectangle of X × Y (block part). A sheet part has no pins and a sheet path (§8).

## 5. Pins

| Offset | Type | Meaning |
|---|---|---|
| 0 | `u8` | bit 7: 0 = left/right side, 1 = top/bottom side; bits 0–6: position along the side, in 0.1" from the top or left corner |
| 1 | `u8` | flags (table below) |
| 2 | `pstr` | pin name; a character with bit 7 set is shown with an overbar |
| | `u8` × parts per package | the pin number in each device of the package; for GRIDARRAY instead one `pstr` |

Pin flags:

| Bits | Meaning |
|---|---|
| 0x01 | right side (with bit 7 of the position: top side) |
| 0x04 | CLK: clock wedge |
| 0x08 | DOT: inversion bubble |
| 0x10 | SHORT: pin length 0.1" instead of 0.3" |
| bits 5–7 | type (table below) |

| Type | SRC keyword | Meaning |
|---|---|---|
| 0 | IN | input |
| 1 | I/O | bidirectional |
| 2 | OUT | output |
| 3 | OC | open collector |
| 4 | PAS | passive |
| 5 | HIZ | three-state |
| 6 | OE | open emitter |
| 7 | PWR | power: invisible, joins the net of its name |

All eight types are confirmed against DECOMP. A pin's connection point is at its outer end, 0.3" (SHORT: 0.1") outside the body. A PWR pin is not drawn and has no stub: it sits on the body edge.

A pin present in every device of a package with the same number (supply pins) is shared by all devices. **Pin number 0** in one device, while another device has a number there, means that this device doesn't have the pin: DRAFT doesn't draw it, and nothing connects to it. An example is a dual op-amp with visible supply pins on device A only, `B1 4 0` and `T1 8 0`; the short lines still seen there on device B belong to the part's own drawing.

**Overbars.** The bar is a matter of single characters: each character with bit 7 set has one, so `ALE/PROG` with a bar over `PROG` only has bit 7 set on four of its eight characters. DECOMP writes a backslash after each of them: `'ALE/P\R\O\G\'`. Texts on a sheet have no such bit (FILEFORMAT_ORCAD_SCH.md, §8.5).

## 6. Bitmaps

DRAFT draws graphic parts from bitmaps. Per form of a graphic part, the bitmap section holds:

| Item | Type | Meaning |
|---|---|---|
| | `u16` | offset of the part's vector block in the vector section (0xFFFF = none) |
| offset 1 | bits | the full-size bitmap: (X + 1) × (Y + 1) pixels of 0.01", 1 bit per pixel, MSB first, each row padded to whole bytes |
| offsets 2, 3 | bits | smaller copies of the same drawing, used when DRAFT zooms out |

Bitmap offsets count from the first byte after the section's size field. A reader that draws from the vectors only needs the `u16` just before the full-size bitmap.

## 7. Vectors

The same graphics as vectors, used for plotting. Vector block: `u16` length, then operations, ending with 0x00.

| Op | SRC keyword | Arguments (`i16` unless noted) |
|---|---|---|
| 0x00 | END | |
| 0x01 | LINE | x1, y1, x2, y2 |
| 0x02 | CIRCLE | cx, cy, r |
| 0x03 | TEXT | x, y, `u8` size, `pstr` text |
| 0x04 | ARC | cx, cy, start dx, dy, end dx, dy, r |
| 0x05 | FILL | x, y: seed point; the closed region around it is filled |

## 8. Sheet paths

After the vector section: one `u16` per index entry (dummy included), 0xFFFF = no sheet path, otherwise an offset into the strings that follow; then a `u16` size and the paths as `pstr`. A part with a path is a **sheet part** (SRC keyword `SheetPath`): a part that stands for a schematic, e.g. `C:\ORCAD\APPS\DESIGN\DESIGN.SCH`. Libraries without sheet parts end with *n* × 0xFFFF and a size of 0.

## 9. Library source (DECOMP / COMPOSER)

DECOMP writes a library as text; COMPOSER compiles that text into a library.

| Keyword | Meaning |
|---|---|
| `PREFIX` ... `END` | prefix lines `'74LS' 'LS'`, at the top of the file |
| `'name'` | one or more aliases start a part |
| `REFERENCE 'U'` | reference prefix |
| `{X Size =} 6 {Y Size =} 4 {Parts per Package =} 4` | body size in 0.1", devices per package |
| `GRIDARRAY` | pin numbers are strings |
| `SheetPath 'file'` | sheet part |
| `L1 1 4 9 12 DOT CLK SHORT IN 'name'` | pin: side and position, numbers per device, modifiers, type, name; number 0 = not in that device; a `\` in the name puts a bar over the character before it |
| `CONVERT` | the DeMorgan form follows (its own pins and graphics) |
| `BITMAP` | rows of `#` and `.` |
| `VECTOR` ... `END` | LINE, CIRCLE, TEXT, ARC, FILL in 0.1" with one decimal (`+0.3`) |

## 10. Worked example

The start of a small project library (2,914 bytes, 8 parts) and one complete part: `OE`, a block part with one open-emitter pin. The library is [examples/SAMPLE04.LIB](examples/SAMPLE04.LIB), with its DECOMP source [examples/SAMPLE04.SRC](examples/SAMPLE04.SRC) to compare against.

| Offset | Bytes | Field | Value |
|---|---|---|---|
| 0x000 | `4C 49 42 52 41 52 59 20 4F 42 4A 45 43 54 0D 0A 1A` | signature | "LIBRARY OBJECT" |
| 0x011 | `00` × 8 | | |
| 0x019 | `06 00` | constant | 6 |
| 0x01B | `48 00` | index size | 72 = 9 entries (dummy + 8 names) |
| 0x01D | `00 00 00 00 FF FF 00 00` | entry 0 | dummy |
| 0x025 | `00 00 01 00 02 00 00 00` | entry 1 | name at 1 ("74LS08"), record at 2 |
| 0x02D–0x054 | | entries 2–6 | BRIDGE, CAPACITOR POL, FUSE, HEADER 6, LM7805 |
| 0x055 | `00 00 32 00 79 00 00 00` | entry 7 | no chain, name at 0x32 ("OE"), record at 0x79, mask 0 |
| 0x05D | `00 00 35 00 8C 00 00 00` | entry 8 | "SHEPA", record at 0x8C |
| 0x065 | `3B 00` | name table size | 59 |
| 0x067 | `00 06 37 34 4C 53 30 38 06 42 52 ...` | names | "", "74LS08", "BRIDGE", ... |
| 0x0A2 | `00 00 ... 05 00 07 00 08 00 ...` | hash table | 32 bucket heads |
| 0x0E2 | `00` × 256 | PREFIX block | none |
| 0x1E2 | `7A 01` | part section size | 378 |
| 0x25B | `11 00` | **part record "OE"** (0x1E2 + 0x79), length | 17 |
| 0x25D | `50 00 82 00` | X, Y | 0.8" × 1.3" |
| 0x261 | `01` | parts per package | 1, no CONVERT |
| 0x262 | `20` | flags | 0x20: pins on the right; block part |
| 0x263 | `01 00` | pin count | 1 |
| 0x265 | `84 00` | offset | (block part: one offset) |
| 0x267 | `00` | reference prefix | empty |
| 0x268 | `02` | pin position | left/right side, position 2 (0.2" from the top) |
| 0x269 | `D1` | pin flags | 0x01 right, 0x10 SHORT, type 6 = OE |
| 0x26A | `02 4F 45` | pin name | "OE" |
| 0x26D | `01` | pin number | 1 |
| 0x35E | `2A 07` | bitmap section size | 1834 |
| 0xA8A | `9B 00` | vector section size | 155 |
| 0xB27 | `FF FF` × 8, `00 00` | sheet-path offsets | entries 0–7 none; entry 8 (SHEPA) at 0 |
| 0xB39 | `27 00` | sheet-path size | 39 |
| 0xB3B | `26 43 3A 5C ...` | path | `C:\ORCAD\APPS\EXAMPLE1\SHEPA\SHEPA.SCH` (end of file) |

The DECOMP source of the same part:

```
'OE'
{X Size =}   8      {Y Size =}  13      {Parts per Package =}   1
R2      1 SHORT   OE  'OE'
```

---

## Appendix A. Unknowns

| Item | Status |
|---|---|
| Part flag 0x01 | Set on some parts that have a CONVERT form (resistors, some op-amps and TTL gates), not on others; no difference in pins or graphics found. Not needed to read or draw a part. |
| First offset of a part record | The first `u16` of the offsets at part offset 10 (and the 5th with CONVERT) points to nothing a reader needs; its meaning is not known. |
| Part offset 6, bits 5–7 | Set on most parts with a CONVERT form, in various combinations (0x20, 0x40, 0x60, 0xA0, 0xC0, 0xE0 seen), never without one. Not needed: flag 0x02 tells whether a CONVERT form follows. |
| Header word at 0x19 | Always 6. |
| Hash function | Not decoded; only needed to write a library. The buckets hold index entry numbers. |
