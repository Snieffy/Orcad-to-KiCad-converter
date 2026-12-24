# OrCAD SDT III `ORCADSDT.OVL` Configuration Format

Description of the settings that OrCAD/SDT III V3.20 for DOS keeps in its overlay file `ORCADSDT.OVL`. The OVL is part of the program (an overlay of DRAFT); the configuration program CONFIGSD writes the user's settings into fixed places inside it. Only those places are described here. They are derived by comparing copies of the file before and after changing one setting at a time in CONFIGSD, and checked against CONFIGSD's own screens: every Template Table value and every colour shown there is found at the offsets below. The schematic and library formats are described in [FILEFORMAT_ORCAD_SCH.md](FILEFORMAT_ORCAD_SCH.md) and [FILEFORMAT_ORCAD_LIB.md](FILEFORMAT_ORCAD_LIB.md).

## Contents

- [About this document](#about-this-document)
- [1. File layout](#1-file-layout)
- [2. Directories and drivers](#2-directories-and-drivers)
- [3. Key Fields](#3-key-fields)
- [4. Part field names](#4-part-field-names)
- [5. Color / Plotter table](#5-color--plotter-table)
- [6. Template Table](#6-template-table)
- [7. Plot geometry](#7-plot-geometry)
- [8. Worked example](#8-worked-example)
- [Appendix A. Unknowns](#appendix-a-unknowns)

---

## About this document

**Scope.** The offsets are those of the V3.20 file, 27,776 bytes long. Another version of the program has its settings at other offsets; a reader should check the file size, and can check the Template Table for plausible values (sizes between 1" and 64", text sizes between 0.01" and 1").

**Conventions.**

- All integers are little endian and unaligned.
- Lengths are in mils (0.001"), unlike the schematic, which uses 0.01".
- Text is in the DOS character set (code page 437).

**Notation**:

| Notation | Meaning |
|---|---|
| `u8`, `u16` | unsigned 8-, 16-bit integer |
| `cstr[n]` | text in a fixed field of *n* bytes, ended by a 0 byte |

---

## 1. File layout

![The configuration areas of ORCADSDT.OVL](assets/orcad_ovl_map.svg)

*Figure 1. The configuration areas of `ORCADSDT.OVL`.*

```
0x0000  program code and data (copyright text at 0x206)
0x0266  directories and drivers          cstr fields
0x05A6  Key Fields                       13 x cstr[32]
0x07AA  part field names                  8 x cstr[16]
0x082A  Color / Plotter table             4 x 32 u8
0x08B1  Template Table                   27 rows x 5 sizes, u16
0x09BF  program code and data
```

| Offset | Size | Area |
|---|---|---|
| 0x266 | 0x340 | directories, drivers, libraries, macro file |
| 0x5A6 | 13 × 32 | Key Fields |
| 0x7AA | 8 × 16 | part field names |
| 0x82A | 4 × 32 | Color / Plotter table: colours, pens, velocities, widths |
| 0x8B1 | 27 × 5 × 2 | Template Table: sheet sizes, text sizes, border, plot offsets |

## 2. Directories and drivers

| Offset | Type | Setting | Example |
|---|---|---|---|
| 0x266 | `cstr[64]` | driver directory | `C:\ORCAD\DRIVER\` |
| 0x2A6 | `cstr[16]` | display driver | `VGA640.DRV` |
| 0x2B6 | `cstr[16]` | printer driver | `HPLASER4.DRV` |
| 0x2C6 | `cstr[16]` | plotter driver | `PSCRIPT.DRV` |
| 0x2D6 | `cstr[64]` | design directory | `C:\ORCAD\APPS\` |
| 0x316 | `cstr[64]` | library directory | `C:\ORCAD\LIB\` |
| 0x356 | `cstr` list | libraries loaded by DRAFT, in order | `GRAPHIC.LIB` |
| 0x556 | `cstr` | macro file | `C:\ORCAD\MACRO.MAC` |

The examples are OrCAD's installation defaults. As installed, every field is empty. The bytes after a field's 0 byte are often left over from earlier values (spaces, parts of older paths) and must be ignored.

## 3. Key Fields

13 × `cstr[32]` at 0x5A6. Each holds the key-field setting of one processing tool, as typed in CONFIGSD; empty means the tool's default.

| # | Offset | Tool | Setting |
|---|---|---|---|
| 1 | 0x5A6 | ANNOTATE | Part Value Combine |
| 2 | 0x5C6 | FLDSTUFF | Combine for Value |
| 3–10 | 0x5E6–0x6C6 | FLDSTUFF | Combine for Part Field 1–8 |
| 11 | 0x6E6 | NETLIST | Part Value Combine |
| 12 | 0x706 | NETLIST | Module Value Combine |
| 13 | 0x726 | PARTLIST | Part Value Combine |

## 4. Part field names

8 × `cstr[16]` at 0x7AA: the names DRAFT shows for user fields 1–8 of a part. Defaults `Part Field 1` to `Part Field 8`.

## 5. Color / Plotter table

Four arrays of 32 `u8`, one entry per drawing item:

| Offset | Array | Values | Default |
|---|---|---|---|
| 0x82A | colour | palette number (table below) | per item |
| 0x84A | pen | plotter pen number | 1 |
| 0x86A | velocity | pen speed, 0 = the plotter's default | 0 |
| 0x88A | width | pen width in mils | 10 |

The items, in CONFIGSD's order, with the colours of the installed file:

| # | Item | Colour | | # | Item | Colour |
|---|---|---|---|---|---|---|
| 0 | Part Body | 4 red | | 15 | Junction | 2 green |
| 1 | Pin Number | 2 green | | 16 | Power Object | 4 red |
| 2 | Pin Name | 6 brown | | 17 | Power Text | 8 light gray |
| 3 | Part Reference | 8 light gray | | 18 | Sheet Body | 3 cyan |
| 4 | Part Value | 8 light gray | | 19 | Sheet Name | 13 light magenta |
| 5–12 | Part Field 1–8 | 8 light gray | | 20 | Sheet Net | 10 light green |
| 13 | Wire | 6 brown | | 21 | Module Port | 8 light gray |
| 14 | Bus | 1 blue | | 22 | Module Text | 4 red |
| | | | | 23 | Label | 8 light gray |
| | | | | 24 | Comment Text | 9 light blue |
| | | | | 25 | Dashed Line | 9 light blue |
| | | | | 26 | Title Block | 4 red |
| | | | | 27 | Title Text | 8 light gray |
| | | | | 28 | Command Prompt | 15 white |
| | | | | 29 | Grid Dots | 7 dark gray |

Entries 30 and 31 are not used (15).

The palette is the 16-colour EGA/VGA palette, numbered as in OrCAD's legend:

| # | Colour | # | Colour |
|---|---|---|---|
| 0 | black | 8 | light gray |
| 1 | blue | 9 | light blue |
| 2 | green | 10 | light green |
| 3 | cyan | 11 | light cyan |
| 4 | red | 12 | light red |
| 5 | magenta | 13 | light magenta |
| 6 | brown | 14 | yellow |
| 7 | dark gray | 15 | white |

Note that 7 and 8 are swapped compared with the usual EGA order (where 7 is light gray and 8 dark gray).

## 6. Template Table

27 rows × 5 columns of `u16` in mils at 0x8B1, row by row: the value of row *r* (1–27) for sheet size *s* (A = 0 … E = 4) is at 0x8B1 + 10 × (*r* − 1) + 2 × *s*. The table ends at 0x9BF.

| Row | Name | Meaning | Installed default (A–E) |
|---|---|---|---|
| 1 | Horizontal | worksheet width | 9700, 15200, 20200, 32200, 42200 |
| 2 | Vertical | worksheet height | 7200, 9700, 15200, 20200, 32200 |
| 3 | Pin to Pin | pin spacing | 100 |
| 4 | Pin Number | text size | 60 |
| 5 | Pin Name | text size | 60 |
| 6 | Part Reference | text size | 60 |
| 7 | Part Value | text size | 60 |
| 8–15 | Part Field 1–8 | text size | 60 |
| 16 | Power Text | text size | 60 |
| 17 | Sheet Name | text size | 60 |
| 18 | Sheet Net | text size | 60 |
| 19 | Module Text | text size | 60 |
| 20 | Label | text size | 60 |
| 21 | Comment Text | text size | 60 |
| 22 | Title Block | text size | 60 |
| 23 | Border Text | text size of the border | 60 |
| 24 | Border Width | width of the border around the frame | 100 |
| 25 | Plot X Offset | plot shift | 0 |
| 26 | Plot Y Offset | plot shift | 0 |
| 27 | Roll Form Size | paper length for roll-fed plotters | 0 |

The installed worksheet sizes, in inches:

| Size | Worksheet | Frame (border 0.1") |
|---|---|---|
| A | 9.7 × 7.2 | 9.5 × 7.0 |
| B | 15.2 × 9.7 | 15.0 × 9.5 |
| C | 20.2 × 15.2 | 20.0 × 15.0 |
| D | 32.2 × 20.2 | 32.0 × 20.0 |
| E | 42.2 × 32.2 | 42.0 × 32.0 |

## 7. Plot geometry

Measured on OrCAD's own PostScript plots:

| Quantity | Rule | Example |
|---|---|---|
| Frame | worksheet − 2 × Border Width, centred on the worksheet | worksheet 11.2 × 7.75", border 0.1": frame 11.0 × 7.55" |
| Drawing origin | the frame's top-left corner, moved right and down by the part of the frame size that is not a whole 0.1", so that the bottom-right corner is on the grid | 7.55" → origin 0.05" down; 11.0" → no shift |
| Plotted text height | 0.75 × the Template Table size | 0.080" plots as 0.060" |
| Character advance | 0.833 × the Template Table size (Courier, whose characters are 0.6 × the font's size wide) | 0.0667" at 0.080" |
| Character cell | 1.325 × the Template Table size: what OrCAD reserves per character when it right-aligns or centres pin names and power texts | 0.106" at 0.080" |
| Vertical text | the characters upright, one below the other, one character cell apart, downwards from the text's point | 0.106" at 0.080" |

## 8. Worked example

The first two rows of a Template Table in which size B was changed for ISO A3 paper, as CONFIGSD shows them and as they are stored. The settings areas of this file are in [examples/ORCADSDT_OVL_settings.txt](examples/ORCADSDT_OVL_settings.txt) as a hex dump (the rest of the OVL is OrCAD program code and is not included):

| Row | A | B | C | D | E |
|---|---|---|---|---|---|
| Horizontal | 9.7 | 15.5 | 20.2 | 32.2 | 42.2 |
| Vertical | 7.2 | 11.2 | 15.2 | 20.2 | 32.2 |

| Offset | Bytes | Row, size | Value (mils) |
|---|---|---|---|
| 0x8B1 | `E4 25` | Horizontal, A | 0x25E4 = 9700 |
| 0x8B3 | `8C 3C` | Horizontal, B | 0x3C8C = 15500 |
| 0x8B5 | `E8 4E` | Horizontal, C | 20200 |
| 0x8B7 | `C8 7D` | Horizontal, D | 32200 |
| 0x8B9 | `D8 A4` | Horizontal, E | 42200 |
| 0x8BB | `20 1C` | Vertical, A | 0x1C20 = 7200 |
| 0x8BD | `C0 2B` | Vertical, B | 0x2BC0 = 11200 |
| 0x8BF | `60 3B` | Vertical, C | 15200 |
| … | | | |
| 0x997 | `64 00` | Border Width, A (row 24: 0x8B1 + 10 × 23) | 100 |

Size B then plots a frame of 15.3 × 11.0" (worksheet less 2 × 0.1"): both are whole multiples of 0.1", so the drawing origin is the frame's top-left corner.

The colour table of the same file: the byte at 0x82A + 13 (Wire) is `0E`, so wires are drawn yellow instead of the installed brown (`06`).

---

## Appendix A. Unknowns

| Item | Status |
|---|---|
| Rest of the file | Program code and data; no other differences were found between the copies compared. |
| Library list layout at 0x356 | Only lists of one library were examined; the slot width per library is not known. |
| 0x456–0x555 | Holds left-over path fragments; no setting found there. |
