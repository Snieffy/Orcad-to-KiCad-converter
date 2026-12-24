# OrCAD SDT III file formats

The file formats of OrCAD/SDT III V3.20 for DOS that KIOT reads, as found by research: OrCAD
never published them. Each document has a figure of the file's layout, a table for every record
and a worked example, byte by byte.

| Document | What it covers |
|---|---|
| [Schematic (.SCH)](FILEFORMAT_ORCAD_SCH.md) | DRAFT's binary schematics: header, title block, sheets, parts, wires, buses, labels, module ports, power objects, text, and how OrCAD connects them |
| [Library (.LIB) and its source (.SRC)](FILEFORMAT_ORCAD_LIB.md) | COMPOSER's and LIBARCH's binary part libraries: index, name and hash tables, parts, pins, bitmaps, vectors, sheet paths; and the DECOMP / COMPOSER source text |
| [Configuration (ORCADSDT.OVL)](FILEFORMAT_ORCAD_OVL.md) | the settings CONFIGSD writes into the overlay: directories, key fields, part field names, colours, the Template Table (worksheet sizes) and the plot geometry |

The files of the worked examples are in the `examples` folder: a small two-sheet design
(`SAMPLE04.SCH`, `S04_A.SCH`), its library (`SAMPLE04.LIB`) with the library's DECOMP source
(`SAMPLE04.SRC`), and a hex dump of the settings areas of an `ORCADSDT.OVL`
(`ORCADSDT_OVL_settings.txt`; the rest of the OVL is OrCAD's program code and is not included).

[KIOT's README](../../README.md)
