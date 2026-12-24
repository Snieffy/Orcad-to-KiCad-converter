# OrCAD SDT III `.SCH` File Format

Description of the binary schematic files written by OrCAD/SDT III V3.20 for DOS (DRAFT, 1985–1988). It is derived from real schematics, from test sheets made for the purpose in OrCAD, and from OrCAD's own PostScript plots of the same sheets. Converting every schematic to KiCad gives the same nets as OrCAD. The library format is described in [FILEFORMAT_ORCAD_LIB.md](FILEFORMAT_ORCAD_LIB.md), the configuration file in [FILEFORMAT_ORCAD_OVL.md](FILEFORMAT_ORCAD_OVL.md).

## Contents

- [About this document](#about-this-document)
- [1. File layout](#1-file-layout)
- [2. Header](#2-header)
- [3. Records](#3-records)
- [4. TITLE BLOCK (TAG = 0x00)](#4-title-block-tag--0x00)
- [5. SHEET (TAG = 0x01)](#5-sheet-tag--0x01)
- [6. PART (TAG = 0x02)](#6-part-tag--0x02)
- [7. Wires, buses, junctions, bus entries, dashed lines](#7-wires-buses-junctions-bus-entries-dashed-lines)
- [8. Module ports, labels, power objects, text](#8-module-ports-labels-power-objects-text)
- [9. Part-name list](#9-part-name-list)
- [10. Connectivity rules](#10-connectivity-rules)
- [11. Worked example](#11-worked-example)
- [Appendix A. Unknowns and forms never seen](#appendix-a-unknowns-and-forms-never-seen)

---

## About this document

**Scope.** All files examined were written by SDT III V3.20, or by an earlier version and read by V3.20. The files carry no version number. One difference between versions was found: see the TEXT record (§8.4).

**Conventions.**

- All integers are little endian and unaligned.
- Coordinates are signed 16-bit integers in **OrCAD units** of 0.01 inch (10 mil), with x to the right and **y down**. The editing grid is 10 units (0.1").
- Text is in the DOS character set (code page 437). The file stores no field names: the names used here describe what a field means.
- "Not seen" marks a form that no file examined contains.

**Notation** used in the layout tables:

| Notation | Meaning |
|---|---|
| `u8`, `u16`, `u32` | unsigned 8-, 16-, 32-bit integer |
| `i16` | signed 16-bit integer |
| `pstr` | Pascal string: `u8` length *n*, then *n* characters, no terminator |
| `slot[n]` | a `pstr` stored in a fixed field of *n* bytes (length byte included); bytes after the string are left over from earlier values and must be ignored |
| `pt` | a point: `i16` x, `i16` y |

---

## 1. File layout

A schematic file is a short header, a stream of records and a list of library part names. One file holds one sheet. A hierarchical design is a root file with SHEET records that name the files of the sub-sheets.

![The layout of a .SCH file](assets/orcad_sch_file_map.svg)

*Figure 1. The layout of a `.SCH` file.*

```
0x00  "Schematic FILE" CR LF 1A  00 00 00 00 00
0x16  u32  offset of the part-name list - 0x20
0x1A  pt   cursor position when saved
0x1E  u16  zoom level when saved
0x20  record stream
        TITLE BLOCK (TAG = 0x00)          always first
        drawing records (TAG = 0x01-0x0B) in drawing order
        END (TAG = 0x0F)                  body length 0
....  part-name list                      one pstr per PART record
```

## 2. Header

| Offset | Type | Value | Meaning |
|---|---|---|---|
| 0x00 | 17 bytes | `"Schematic FILE"` 0D 0A 1A | signature |
| 0x11 | 5 bytes | 0 | |
| 0x16 | `u32` | | offset of the part-name list, minus 0x20 (the list starts right after END) |
| 0x1A | `pt` | | cursor position when the file was saved |
| 0x1E | `u16` | 1, 2, 5, ... | zoom level when the file was saved |
| 0x20 | | | first record |

## 3. Records

Every record is a `u8` **TAG**, a `u16` body length and the body. The TAG says what the record is: TAG = 0x0B, for example, is a TEXT record. Only the low 4 bits of the TAG give the record type, so readers mask it with 0x0F (see §8.4 for bit 4). Section headings below give each record's TAG.

| TAG | Record | Section |
|---|---|---|
| 0x00 | TITLE BLOCK | §4 |
| 0x01 | SHEET (hierarchical sheet symbol) | §5 |
| 0x02 | PART | §6 |
| 0x03 | WIRE | §7 |
| 0x04 | BUS | §7 |
| 0x05 | JUNCTION | §7 |
| 0x06 | MODULE PORT | §8.1 |
| 0x07 | LABEL | §8.2 |
| 0x08 | BUS ENTRY | §7 |
| 0x09 | DASHED LINE | §7 |
| 0x0A | POWER | §8.3 |
| 0x0B | TEXT | §8.4 |
| 0x0C | MARKER | not seen (Appendix A) |
| 0x0F | END | body length 0; the part-name list follows |

The drawing records appear in the order the objects were placed.

## 4. TITLE BLOCK (TAG = 0x00)

Always the first record, body length 0x14F (335).

| Offset | Type | Meaning |
|---|---|---|
| 0 | `u16` | sheet number |
| 2 | `u16` | number of sheets |
| 4 | `u8` | bits 0–3: sheet size, 0–4 = A–E; bit 7: title block hidden |
| 5 | `slot[19]` | date |
| 24 | `slot[37]` | document number |
| 61 | `slot[4]` | revision |
| 65 | `slot[45]` | title |
| 110 | `slot[45]` | organization |
| 155 | `slot[45]` | address line 1 |
| 200 | `slot[45]` | address line 2 |
| 245 | `slot[45]` | address line 3 |
| 290 | `slot[45]` | address line 4 |

The sheet numbers are typed in by the user and are not always right. The sizes A–E are defined in the configuration file, not in the schematic (FILEFORMAT_ORCAD_OVL.md, Template Table).

## 5. SHEET (TAG = 0x01)

A hierarchical sheet symbol: a box that stands for a sub-sheet, with its nets on the left and right edges.

| Offset | Type | Meaning |
|---|---|---|
| 0 | `pt` | top-left corner |
| 4 | `i16` | width |
| 6 | `i16` | height |
| 8 | `u32` | time stamp (same format as in PART, §6) |
| 12 | `u8` | number of sheet nets *n* |
| 13 | `pstr` | file name of the sub-sheet (e.g. `CPU.SCH`) |
| | `pstr` | sheet name |
| | *n* × net | see below |

Sheet net:

| Type | Meaning |
|---|---|
| `i16` | x of the net name text, measured from the sheet edge. Positive (+11 = 0.11" inside the left edge) for a net on the left edge; negative for a net on the right edge: 0.10" plus 0.08" per character back from it (−34 for a name of three characters), whatever the text size. The sign gives the side. |
| `i16` | y offset from the top of the sheet: the text baseline |
| `u8` | type (table below) |
| `pstr` | net name |

| Type | Meaning |
|---|---|
| 0 | unspecified |
| 1 | output |
| 2 | input |
| 3 | bidirectional |

DRAFT draws the type as a filled symbol just inside the edge, 0.08" wide and high: unspecified a square, output a triangle pointing left, input a triangle pointing right, bidirectional a diamond (seen on the left edge).

The connection point is on the sheet edge, 0.04" above the stored y offset. A sheet net connects to the MODULE PORT of the same name in the sub-sheet. Verified with nets on both edges.

## 6. PART (TAG = 0x02)

A placed library part.

| Offset | Type | Meaning |
|---|---|---|
| 0 | `pt` | position: top-left corner of the body before rotation |
| 4 | `pt` | reference text offset from its default position (0, 0 = default) |
| 8 | `pt` | value text offset from its default position |
| 12 | `u8` | orientation (table below) |
| 13 | `u8` | flags (table below) |
| 14 | `u8` | user-field visibility: bit *n* set = field *n*+1 hidden |
| 15 | `u8` | 0 |
| 16 | `u8` | number of the library in DRAFT's library list that the part came from |
| 17 | `u8` | 0xFF |
| 18 | `u16` | index entry number of the part in that library (1-based, alphabetical) |
| 20 | `u16`, `u16` | far pointer (offset, segment) to the part in DRAFT's memory cache |
| 24 | `u32` | time stamp, increases with every part placed |
| 28 | `pstr` | reference, including the device letter (e.g. `IC1A`) |
| | `pstr` | value |
| | 8 × field | only with flag 0x40: user fields 1–8, each `pt` offset + `pstr` text (empty = length 0) |

Orientation byte (offset 12):

| Bits | Meaning |
|---|---|
| 0–4 | device in the package: 1 = A, 2 = B, ... |
| 5–6 | rotation: 0, 90, 180, 270° counter-clockwise |
| 7 | mirror (left–right), applied before the rotation |

Verified against one part placed in all 8 orientations.

Flags (offset 13):

| Bit | Meaning |
|---|---|
| 0x01 | placed in its CONVERT (DeMorgan) form |
| 0x02 | reference hidden |
| 0x04 | value hidden |
| 0x40 | user fields follow |
| 0x80 | multi-part package: the device letter is shown |

Offsets 16–23 are DRAFT's run-time link to the library. DRAFT rewrites them on every save, so they change when a sheet is saved with another library list. Parts are identified by the part-name list (§9).

Default text positions: the reference and value are placed by OrCAD according to the sides of the placed body that carry pins. Measured from the plots (all references and values match):

| Pins on | Reference at | Value at |
|---|---|---|
| top and bottom, not right | (W + 0.08", 0.08") | (W + 0.08", 0.18") |
| top and bottom and right | (W + 0.08", −0.12") | (W + 0.08", H + 0.08") |
| bottom only | (0.06", −0.12") | (0.06", −0.02") |
| top only | (0.06", H + 0.08") | (0.06", H + 0.18") |
| other | (0.06", −0.02") | (0.06", H + 0.08") |

W and H are the placed body's width and height; positions are from its top-left corner, to the text baseline.

## 7. Wires, buses, junctions, bus entries, dashed lines

| TAG | Record | Body |
|---|---|---|
| 0x03 | WIRE | `pt` start, `pt` end |
| 0x04 | BUS | `pt` start, `pt` end |
| 0x05 | JUNCTION | `pt` |
| 0x08 | BUS ENTRY | `pt`, `u8` type |
| 0x09 | DASHED LINE | `pt` start, `pt` end (graphics only) |

Bus entry type:

| Bits | Meaning |
|---|---|
| 0 | direction: 0 = other end at (x − 0.1", y + 0.1"); 1 = other end at (x − 0.1", y − 0.1") |
| 1 | 0 = wire-to-bus entry; 1 = bus-to-bus entry (drawn as bus) |

## 8. Module ports, labels, power objects, text

### 8.1 MODULE PORT (TAG = 0x06)

The connection of a sub-sheet to the SHEET net of the same name on its parent.

| Offset | Type | Meaning |
|---|---|---|
| 0 | `pt` | left end of the port |
| 4 | `u8` | body width (OrCAD units) |
| 5 | `u8` | type and style (tables below) |
| 6 | `pstr` | name |

| Bits 6–7 | Type |
|---|---|
| 0x00 | unspecified |
| 0x40 | output |
| 0x80 | input |
| 0xC0 | bidirectional |

| Bits 4–5 | Style (pointed ends) |
|---|---|
| 0x00 | none |
| 0x10 | left |
| 0x20 | right |
| 0x30 | both |

Each pointed end adds 0.1" to the drawn length. A wire connects at either end of the port. DRAFT's defaults are input = right, output = left, bidirectional = both, unspecified = none. Verified against all 16 type/style combinations.

### 8.2 LABEL (TAG = 0x07)

| Offset | Type | Meaning |
|---|---|---|
| 0 | `pt` | position (start of the text baseline) |
| 4 | `i16` | size and orientation: 0 or positive = horizontal, negative = vertical; only 1 and −1 were seen. A larger value is probably a multiple of the Template Table's text size |
| 6 | `pstr` | net name |

A label names the wire or bus it touches.

### 8.3 POWER (TAG = 0x0A)

A power or ground symbol, built into DRAFT (not in a library).

| Offset | Type | Meaning |
|---|---|---|
| 0 | `pt` | connection point |
| 4 | `u8` | style and direction (tables below) |
| 5 | `pstr` | net name |

| Bits 0–1 | Style |
|---|---|
| 0 | circle |
| 1 | arrow |
| 2 | bar |
| 3 | wave |

| Bits 2–3 | Direction the symbol points |
|---|---|
| 0 | up |
| 1 | down |
| 2 | left |
| 3 | right |

The symbol reaches at most 0.10" from the connection point (a bar is 0.06" wide). The name is always horizontal; its position is not stored. As found from OrCAD's screen and plots, relative to the connection point, to the text baseline:

| Direction | Name |
|---|---|
| up | centred, 0.12" above |
| down | centred, 0.20" below |
| left | ends 0.12" to the left, 0.04" below |
| right | starts 0.12" to the right, 0.04" below |

### 8.4 TEXT (TAG = 0x0B)

| Offset | Type | Meaning |
|---|---|---|
| 0 | `pt` | position (start of the text baseline) |
| 4 | `i16` | size and orientation, as LABEL |
| 6 | `pstr` | text |

Some TEXT records written by another OrCAD version have bit 4 (0x10) of the TAG set: their TAG byte is 0x1B instead of 0x0B. V3.20 writes 0x0B again when the file is saved; the bit has no visible effect.

Text sizes on screen and in plots come from the Template Table of the configuration file, per sheet size (FILEFORMAT_ORCAD_OVL.md).

### 8.5 Backslashes in names

An inverted signal is commonly written with a backslash, as `WR\`. In a sheet's names (labels, module ports, sheet nets, power objects) the backslash is an ordinary character: it is stored as typed, belongs to the name when nets are compared, and DRAFT shows it as a backslash. Only the pin names of library parts are drawn with a real bar (FILEFORMAT_ORCAD_LIB.md, §5).

## 9. Part-name list

Right after END: one `pstr` per PART record, in the order of the PART records, holding the name of the part in the library. The schematic stores no symbol graphics, so the libraries are needed to draw it. A name of a prefix library can carry the family prefix (`74LS00` for the library part `00`; see FILEFORMAT_ORCAD_LIB.md).

## 10. Connectivity rules

| Rule | Detail |
|---|---|
| Wire contact | Anything that touches a wire anywhere along it is connected to it: pin ends, wire ends, labels, power objects, ports, bus entries. Not only at wire ends. |
| Crossing wires | Only connected by a JUNCTION. |
| Labels | A LABEL names the wire or bus it touches; equal names on one sheet are one net. |
| Power objects | All POWER objects with the same name are one net, on all sheets. |
| Invisible power pins | A part's PWR pins (hidden) join the net of their name, on all sheets. They also connect to a wire or pin that touches their position on the body edge. |
| Hierarchy | A SHEET net connects to the MODULE PORT of the same name in the sub-sheet. |
| Buses | A bus carries the nets named by its labels (e.g. `D[0..7]`); bus entries join a wire to a bus. |

## 11. Worked example

A small two-sheet design, root sheet, 721 bytes. The files are in the `examples` folder: [SAMPLE04.SCH](examples/SAMPLE04.SCH) (the root sheet shown here), [S04_A.SCH](examples/S04_A.SCH) (its sub-sheet) and the project library [SAMPLE04.LIB](examples/SAMPLE04.LIB). The root contains a gate placed in its DeMorgan form, a part with one pin, a sheet part, three power objects, wires, a hierarchical sheet with five nets and a label. Every byte is shown, except the empty bytes of the title block.

| Offset | Bytes | Field | Value |
|---|---|---|---|
| 0x000 | `53 63 68 65 6D 61 74 69 63 20 46 49 4C 45 0D 0A 1A` | signature | "Schematic FILE" |
| 0x011 | `00 00 00 00 00` | | |
| 0x016 | `A1 02 00 00` | part-name list offset − 0x20 | 0x2A1 (list at 0x2C1) |
| 0x01A | `6C 02 0E 01` | cursor | (620, 270) = (6.2", 2.7") |
| 0x01E | `01 00` | zoom | 1 |
| 0x020 | `00 4F 01` | **TITLE BLOCK**, length 335 | |
| 0x023 | `00 00 00 00` | sheet, number of sheets | 0, 0 (not filled in) |
| 0x027 | `00` | size, visible | A, shown |
| 0x028 | `12 20 44 65 63 ... 32 30 32 36` | date `slot[19]` | " December 16, 2026" |
| 0x03B–0x171 | `00 ...` | other slots | all empty |
| 0x172 | `02 27 00` | **PART**, length 39 | |
| 0x175 | `2C 01 D2 00` | position | (300, 210) |
| 0x179 | `00 00 00 00 00 00 00 00` | reference, value offsets | default |
| 0x181 | `01` | orientation | device A, 0°, not mirrored |
| 0x182 | `81` | flags | 0x80 multi-part, 0x01 DeMorgan form |
| 0x183 | `00 00` | field visibility, 0 | |
| 0x185 | `00 FF 01 00 02 00 75 2B` | library link | library 0, entry 1, cache 2B75:0002 |
| 0x18D | `01 5A FF D7` | time stamp | |
| 0x191 | `03 55 31 41` | reference | "U1A" |
| 0x195 | `06 37 34 4C 53 30 38` | value | "74LS08" |
| 0x19C | `02 22 00` | **PART**, length 34 | "U2", value "OE", at (290, 300), entry 7 |
| 0x1C1 | `02 27 00` | **PART**, length 39 | "SHP1", value "SHEPA", at (290, 480), entry 8 |
| 0x1EB | `0A 0A 00` | **POWER**, length 10 | |
| 0x1EE | `FE 01 22 01` | connection point | (510, 290) |
| 0x1F2 | `00` | style, direction | circle, up |
| 0x1F3 | `04 2B 32 34 56` | name | "+24V" |
| 0x1F8 | `0A 09 00 E4 02 4A 01 06 03 47 4E 44` | **POWER** | (740, 330), `06` = bar, down, "GND" |
| 0x204 | `0A 09 00 FE 01 40 01 00 03 2B 35 56` | **POWER** | (510, 320), circle, up, "+5V" |
| 0x210 | `03 08 00 FE 01 22 01 30 02 22 01` | **WIRE** | (510, 290) – (560, 290) |
| 0x21B | `03 08 00 ...` | **WIRE** × 3 | to the "+5V" net and to "GND" |
| 0x23C | `01 4F 00` | **SHEET**, length 79 | |
| 0x23F | `30 02 FA 00 82 00 64 00` | position, size | (560, 250), 130 × 100 |
| 0x247 | `EF 8A 00 D8` | time stamp | |
| 0x24B | `05` | number of nets | 5 |
| 0x24C | `09 53 30 34 5F 41 2E 53 43 48` | file name | "S04_A.SCH" |
| 0x256 | `09 53 55 42 5F 53 48 45 45 54` | sheet name | "SUB_SHEET" |
| 0x260 | `0B 00 2C 00 00 04 2B 32 34 56` | net 1 | x +11 (left edge), y 44, unspecified, "+24V" |
| 0x26A | `0B 00 4A 00 00 03 2B 35 56` | net 2 | left edge, y 74, unspecified, "+5V" |
| 0x273 | `DE FF 4A 00 00 03 47 4E 44` | net 3 | x −34 (right edge), y 74, unspecified, "GND" |
| 0x27C | `DE FF 0E 00 02 03 53 43 4C` | net 4 | right edge, y 14, input, "SCL" |
| 0x285 | `DE FF 2C 00 03 03 53 44 41` | net 5 | right edge, y 44, bidirectional, "SDA" |
| 0x28E | `03 08 00 ...` | **WIRE** × 2 | from the sheet's SDA and SCL nets |
| 0x2A4 | `07 0A 00 C6 02 04 01 01 00 03 53 43 4C` | **LABEL** | (710, 260), horizontal, "SCL" |
| 0x2B1 | `07 0A 00 C6 02 22 01 01 00 03 53 44 41` | **LABEL** | (710, 290), "SDA" |
| 0x2BE | `0F 00 00` | **END** | |
| 0x2C1 | `06 37 34 4C 53 30 38` | part name 1 | "74LS08" |
| 0x2C8 | `02 4F 45` | part name 2 | "OE" |
| 0x2CB | `05 53 48 45 50 41` | part name 3 | "SHEPA" (end of file at 0x2D1) |

---

## Appendix A. Unknowns and forms never seen

| Item | Status |
|---|---|
| MARKER record (0x0C) | Never seen. SDT III's ERC is an external program (ERC.EXE) and writes no markers into the sheet. |
| PART offset 15 | Always 0. |
| TAG bit 4 on TEXT | Written by another OrCAD version; no visible effect (§8.4). |

Everything else in every file examined is described above.
