# KIOT: OrCAD SDT III designs to KiCad
**Version:** 1.0 | **Python:** 3.12+ | **License:** GPLv3 | **Target:** KiCad 9

><ins>**Legal Notice**</ins>\
[KIOT](https://github.com/Snieffy/Orcad-to-KiCad-converter) is a functional acronym for <ins>**Ki**</ins>Cad <ins>**O**</ins>rCAD <ins>**T**</ins>ool.\
This is an independent, open-source project and is not affiliated with, sponsored by, or endorsed by any companies sharing a similar name.\
[OrCAD](https://www.cadence.com/) is a product and trademark of Cadence Design Systems (formerly OrCAD Systems Corporation).\
[KiCad](https://www.kicad.org/) is a free software suite for electronic design automation.\
This tool is provided "as-is" for file migration purposes only.

Python program to convert OrCAD/SDT III schematics and part libraries to KiCad. Independent tool
for legacy design migration.

KIOT converts the schematics (`.SCH`) and part libraries (`.LIB`, and their source `.SRC`) of
**OrCAD/SDT III V3.20 for DOS** into KiCad 9 projects and symbol libraries. This version handles
OrCAD SDT III schematics and libraries only. Its viewer shows them as OrCAD draws them, without
converting.

![The KIOT window](docs/assets/kiot_main.png)

---

## Contents

### In this README

- [What KIOT converts](#what-kiot-converts)
- [Requirements and installation](#requirements-and-installation)
- [Quick start](#quick-start)
- [The KIOT window](#the-kiot-window)
- [The KIOT Viewer](#the-kiot-viewer)
- [Libraries](#libraries)
- [Sheet and paper sizes](#sheet-and-paper-sizes)
- [Fonts](#fonts)
- [The command line](#the-command-line)
- [Where the files go](#where-the-files-go)
- [The KIOT folder](#the-kiot-folder)
- [License and Originality](#license-and-originality)
- [Contributing](#contributing)

### More documents

| Document | What it covers |
|---|---|
| [The KIOT Viewer](docs/VIEWER.md) | looking at schematics and libraries: sheets, nets, layers, export to SVG, PNG and PDF |
| [Settings](docs/SETTINGS.md) | every setting, its default and what it does; how a sheet's frame and page are chosen |
| [File formats](docs/formats/README.md) | the OrCAD SDT III file formats, as found by research |
| [Schematic (.SCH)](docs/formats/FILEFORMAT_ORCAD_SCH.md) | DRAFT's binary schematics |
| [Library (.LIB, .SRC)](docs/formats/FILEFORMAT_ORCAD_LIB.md) | the binary part libraries and their DECOMP source |
| [Configuration (ORCADSDT.OVL)](docs/formats/FILEFORMAT_ORCAD_OVL.md) | the settings CONFIGSD keeps in the overlay, the Template Table among them |

---

## What KIOT converts

**Designs.** An OrCAD SDT III schematic, flat or hierarchical (give the root sheet: the sub-sheets
are found from it), to a KiCad 9 project:
- every sheet to a `.kicad_sch`, the hierarchy kept, with KiCad's sheet numbering;
- parts with their DeMorgan (convert) bodies, multi-part packages, hidden power pins, pin shapes
  (dot, clock, short), parts' fields and references;
- wires, buses, bus entries, junctions, labels, module ports, power objects, dashed lines and text;
- the title block, in a drawing sheet `<name>.kicad_wks` made from OrCAD's own;
- the sheet sizes of OrCAD's Template Table, read from `ORCADSDT.OVL` when you have it;
- the parts used, as the project's symbol library `<name>.kicad_sym` with its `sym-lib-table`.

The coordinates stay OrCAD's, so a converted sheet looks like the OrCAD sheet. Only a wire's label is
made a little smaller where OrCAD's is 80 mil: 70 mil, so that the bar over a name stays clear of a
wire 0.10" above it. An inverted signal's backslash, as in `WR\`, becomes KiCad's bar over the name.
The placed symbols are embedded in the schematic, as KiCad does; the project library holds the same
symbols for further use.

**Libraries.** OrCAD part libraries, binary `.LIB` or DECOMP source `.SRC`, one or more or a whole
folder, each to a KiCad symbol library `<name>.kicad_sym`, all in one `sym-lib-table`.

**Checked.** *Compare netlists* checks a converted design against OrCAD: KiCad's `kicad-cli`
exports the netlist of the KiCad schematic, and KIOT compares it with the nets it finds in the
OrCAD sheets. Every test design converts with no net differences.

[↑ Contents](#contents)

---

## Requirements and installation

- **Python 3.12** or later, with tkinter (the KIOT window)
- **KiCad 9**, and its `kicad-cli` for *Compare netlists*
- **PySide6** for the KIOT Viewer only: `pip install PySide6`. The converter works without it

tkinter comes with the standard Python installer on Windows and macOS; on Linux it is usually a
package of its own:

```
sudo apt install python3-tk
```

Download or clone the repository and run KIOT from its folder; nothing else needs installing.

**One settings file comes with KIOT**: `kiot_defaults.ini`, the default settings. KIOT writes
`kiot.ini` (the current settings and the window's own) in its folder the first time it has
something to keep, and a design's own `<name>_kiot.ini` in its output folder; the viewer keeps its own `kiot_viewer.ini`. Unpacking a newer
KIOT over an older one therefore never replaces your settings. Every setting is explained in
[docs/SETTINGS.md](docs/SETTINGS.md).

[↑ Contents](#contents)

---

## Quick start

```
python kiot_gui.py                    # the KIOT window
python kiot_gui.py DESIGN.SCH         # ... with a design opened in it
python kiot_viewer.py DESIGN.SCH      # the KIOT Viewer: a design, or libraries, shown
python kiot.py DESIGN.SCH             # the command line: writes DESIGN_KiCad/ next to DESIGN.SCH
python kiot.py PARTS.LIB              # a library on its own: Documents/KIOT/Symbols/PARTS.kicad_sym
```

Then open `DESIGN_KiCad/DESIGN.kicad_pro` in KiCad, or press *Open in KiCad* in the window.

[↑ Contents](#contents)

---

## The KIOT window

```
python kiot_gui.py [<file>]
```

From top to bottom:

**Design.** *File(s)* takes what is to be converted, chosen with *Browse…* (files), *Folder…* (a
folder of libraries) or typed, and KIOT recognises what it is:

| File(s) | Converts to |
|---|---|
| one schematic `.SCH` (for a hierarchy, its root sheet) | its KiCad project, in `<name>_KiCad` next to it |
| one or more libraries (`.LIB`, `.SRC`), separated by `;` when typed | a `.kicad_sym` each, in KIOT's library folder |
| a folder (*Folder…*) | every library in it: its `.LIB` files, or its `.SRC` files when it has no `.LIB` |
| anything else (a schematic with a library, two schematics) | refused, with the reason |

*Convert* always converts what the field shows: a name typed or changed there is opened first.
Opening a design lists its sheets and its libraries in the log. *Libraries* shows where the
design's parts are taken from: its own library when it has one, and the library folder
(*Change…*); *Symbols…* chooses the library a part takes its symbol from where several libraries
hold it (see [Libraries](#libraries)); *Output* shows where the conversion goes.

**Settings.** Which settings the window shows and a conversion uses: **Design** (the design's own,
`<name>_kiot.ini`, written by its first conversion), **Current** (`kiot.ini`: as last used or
changed here) or **Defaults**. Changing a value by hand makes the set the current one.
**Save as the design's settings** makes the settings shown the design's own.

**Sheet & paper.** The paper the size letters are printed on, the Template Table and the sizes of
the worksheets: see [Sheet and paper sizes](#sheet-and-paper-sizes). **Font** below them is the font of
the converted texts: see [Fonts](#fonts).

**▶ Convert** runs the conversion. Everything KIOT needs to ask is asked before anything is
written, each question once for the whole design: parts found in no library, the library to take a
part from when libraries differ, and the sheets whose drawing doesn't fit OrCAD's frame. **Open in
KiCad** opens the project, with the KiCad program chosen in *File → KiCad program…*, else the
program your system opens `.kicad_pro` files with. **Open output folder** and **Open log** show
what was written. **Open in Viewer** shows the design, or the libraries, in the
[KIOT Viewer](#the-kiot-viewer). **Compare netlists** checks the converted design's nets against the
OrCAD sheets.

While a conversion runs, a **progress bar** in the status line at the bottom follows it: per sheet
for a design, part by part for libraries converted on their own (the log shows each line as it comes). A batch of libraries has a
**Cancel** button next to the bar, which stops after the library being converted; the ones before
it stay converted.

**Log.** What KIOT reports, coloured by kind (warnings, notes); a design's log is also saved as
`<name>_conversion.log` in its output folder.

**Menus**
- **File:** *Open…*, *Library output folder…* (where
  libraries converted on their own go), *KiCad program…*, *Save log…*, *Exit*.
- **Settings:** *View Template Table…*, *Save as the design's settings*, *Open the KIOT folder*.
- **Help:** this README, the viewer, the settings, the file formats, the command line, *About KIOT*. The
  documents open as web pages in your browser: KIOT renders them from the `.md` files in its folder
  each time, so nothing else is needed to read them, also without a connection.

[↑ Contents](#contents)

---

## The KIOT Viewer

```
python kiot_viewer.py [<file>]
```

![The KIOT Viewer](docs/assets/viewer_main.png)

Shows OrCAD schematics and libraries as OrCAD draws them, without converting them:

- a design's sheets, components and nets; click a net to highlight it, with its pins and the other
  sheets it is on, and double-click it in the list to go there;
- the netlist of the whole design, to look through, copy or export (Tango format);
- the parts of a library, with their devices, DeMorgan forms and pins;
- layers to show or hide, invisible power pins and hidden texts among them;
- *Find* over all sheets;
- export to SVG, PNG and PDF, of one sheet or all.

**Open in Viewer** in the KIOT window and **Open in Converter** in the viewer switch from one to the
other with the same design or libraries. The viewer uses the library folder and symbol choices set
in the KIOT window, and never changes a file. It is described in [docs/VIEWER.md](docs/VIEWER.md).

[↑ Contents](#contents)

---

## Libraries

A design's parts are taken from:

1. **the design's own library**: `<name>.LIB` next to the root sheet, or else a valid
   `<name>.SRC`. It always comes first, whatever the library folder: the folder is only used for
   parts it doesn't hold. The *Libraries* field then starts with its name. OrCAD's LIBARCH writes this archive of every part a design uses, so with it
   nothing else is needed;
2. **the library folder** (*Libraries* in the window, the schematic's own folder unless chosen):
   its `.LIB` files, or its `.SRC` files when it has no `.LIB`, never a mix of both. With
   **Include subfolders**, the libraries in its subfolders are used too, at any depth, each
   named with its path (`OLDLIB/DISCRETE.LIB`); the *Libraries* field then says *(with
   subfolders)*. Both are kept per design.

The folder and *Include subfolders* are chosen in one pop-up: with **Change…** next to
*Libraries*, and by itself when a design is opened that has no library of its own and no library
folder chosen before. It offers the library folder used last; *Open without libraries* opens the
design as it is.

The log lists the libraries found, eight names to a line, once: changing the folder replaces the
list. When there is no library at all, the log says so in a WARNING. *Convert* then first lists the parts found in no library and asks whether to
convert without them or go back and choose the library folder.

When several libraries of the folder hold a part, and their symbols differ, the choice is yours.
One dialog lists every such part, before converting:

![Choose the libraries](docs/assets/kiot_parts.png)

- **Parts**: one row per library part; names that are aliases of one part share a row, so every
  part that uses the same symbol is chosen once.
- **Libraries holding it**: the libraries that hold the part selected. Libraries with the same
  number hold the same symbol. Clicking a library chooses it.
- The symbol of the library chosen is drawn on the right, with its details, the references that
  use it on each sheet and, where it has one, its DeMorgan body.

The library you choose is filled in, marked *auto*, for every part still open that it holds, and
you can still change each one. *Convert* is possible once every part has a library. The choices
are remembered in the design's settings (`[parts]`) and not asked again; libraries that hold the
same symbol are never asked about. **Symbols…**, next to *Libraries*, opens the dialog at any time
with the choices made so far, to change them, for example after moving the libraries; it is greyed
out when no part of the design has such a choice. A choice
whose library is no longer in the library folder is asked again.

[↑ Contents](#contents)

---

## Sheet and paper sizes

![Sheet and paper](docs/assets/kiot_sheet_paper.png)

OrCAD's sheets have a size letter, A to E. The size of each letter's worksheet comes from OrCAD's
**Template Table** (CONFIGSD), kept in `ORCADSDT.OVL`: choose that file in *Template Table*, or tick
*No OVL* to use OrCAD's installed sizes. **Paper** says what each letter is printed on: ANSI A–E
or ISO A4–A0.

The table shows each letter's worksheet, the frame KiCad draws (the worksheet less OrCAD's border),
the margins on the paper and the page. A worksheet size can be edited in the table (Enter, or
leave the field); it is saved at once, where **Save sizes for** says: *This design* or *Every design*. **Reload from OVL** and
**Reset to OrCAD's** go back to the Template Table's sizes or OrCAD's installed ones. *View
Template Table…* shows all rows of the table in use.

A frame always keeps its own width-to-height ratio. The page is the letter's own paper; when the
worksheet doesn't fit on it, the page is that paper enlarged at its own ratio (shown in orange, as
a KiCad "User" page that prints on the real paper slightly reduced). A page never jumps to a larger
paper size.

**When a drawing doesn't fit** its frame, almost always because it was drawn with another Template
Table, KIOT asks once, before converting, for every sheet concerned:

![Drawings that don't fit](docs/assets/kiot_frames.png)

The new frame of each sheet is proposed; it can be made wider (the height follows the ratio), never
narrower than the drawing needs. *Grow and continue* uses them, *Keep OrCAD's frames* converts
without growing, and *Choose ORCADSDT.OVL…* (when no OVL is chosen) starts again with the sizes of
the OVL the design was drawn with. *Remember for this design* keeps the new worksheet sizes in the
design's settings. With *When a drawing doesn't fit: Grow*, the frames grow without asking, as on
the command line. The details are in [docs/SETTINGS.md](docs/SETTINGS.md#how-a-sheets-frame-and-page-are-chosen).

[↑ Contents](#contents)

---

## Fonts

**Font**, under *View Template Table…*, is the font of every converted text, in designs and in libraries
converted on their own. Its list starts with the two below, installed or not, then has every font
installed on the computer; tick **Monospace** to list only the monospaced ones. A letter typed in the
list goes to the next font that begins with it.

| Font | |
|---|---|
| **KiCad Font** (default) | KiCad's own; nothing to install |
| **Ulticap Stroke** | looks as OrCAD does on a DOS screen; comes with KIOT: `fonts/UlticapStroke-Regular.ttf` |

Every font but KiCad's own must be installed on each computer that opens the KiCad files:

- **Windows:** right-click the file → **Install**.
- **macOS:** double-click the file → **Install Font**.
- **Linux:** copy it to `~/.local/share/fonts/`, then run `fc-cache -f`.

Restart KIOT and KiCad afterwards. While Ulticap Stroke isn't installed, a conversion uses KiCad's own
font instead, with a warning in the log.

**Pin names and numbers.** KiCad 9 draws these in its own **Default Font**, whatever font the schematic
names. To have them in the same font, set *Preferences → Preferences → Schematic Editor → Display Options
→ Default font* in KiCad; it then holds for every schematic opened on that computer.

The [KIOT Viewer](#the-kiot-viewer) always uses Ulticap Stroke, and needs no installing for it.

[↑ Contents](#contents)

---

## The command line

```
python kiot.py FILE [FILE ...] [options]
```

| Argument | Description |
|---|---|
| `FILE` | an OrCAD schematic (`.SCH`, the root sheet), or one or more libraries (`.LIB`, `.SRC`) |
| `-o FOLDER` | the output folder (default: `<name>_KiCad` next to the schematic; for a library, KIOT's library folder) |
| `--libraries FOLDER` | the folder whose libraries the design's parts are taken from |
| `--subfolders` | search the library folder's subfolders too |
| `--settings design\|kiot\|default` | which settings: the design's own, `kiot.ini`, or the defaults. Without it: the first of these that is there |
| `--paper ansi\|iso` | the paper of the size letters, for this run |
| `--ovl ORCADSDT.OVL` | the Template Table to use, for this run (`''`: OrCAD's installed sizes) |
| `--sheet-size L=WxH` | a worksheet size in inches, e.g. `A=11.2x7.75`, for this run (repeatable) |
| `--font NAME` | the font of the converted texts, for this run: `"KiCad Font"`, `"Ulticap Stroke"` or another |
| `--yes` | replace a library already in the library folder without asking |
| `-q` | only warnings and errors |

The command line asks nothing about a design: a drawing that doesn't fit grows its frame, and when
libraries hold different symbols of one name it takes the design's earlier choice, else the first
library in alphabetical order. Both are reported.

```
python kiot.py DESIGN.SCH
python kiot.py DESIGN.SCH --paper iso --ovl ORCADSDT.OVL
python kiot.py DESIGN.SCH --libraries LIBS
python kiot.py TTL.LIB DEVICE.LIB
```

[↑ Contents](#contents)

---

## Where the files go

```
<folder of the design>/
    <name>.SCH (+ sub-sheets), <name>.LIB     your originals: never written
    <name>_KiCad/        the KiCad project: a .kicad_sch per sheet, <name>.kicad_pro,
                         <name>.kicad_wks, the project library <name>.kicad_sym,
                         sym-lib-table, <name>_kiot.ini, <name>_conversion.log

Documents/KIOT/          KIOT's library folder
    Symbols/             libraries converted on their own: a .kicad_sym and a .log each,
                         one sym-lib-table
```

KIOT's library folder can be chosen in the window (*File → Library output folder…*, kept in
`kiot.ini`, for `kiot.py` too) or for one run with the environment variable
`KIOT_LIBRARY_FOLDER`. A library already there is only replaced after asking: *Replace*,
*Replace all* (every library of this run), *Skip* or *Cancel*.

[↑ Contents](#contents)

---

## The KIOT folder

| File or folder | |
|---|---|
| `kiot_gui.py` | the KIOT window |
| `kiot_viewer.py` | the KIOT Viewer |
| `kiot.py` | the command line |
| `kiot_defaults.ini` | the default settings |
| `kiot/` | the code: `core/` (readers, settings, libraries), `schematic/` (the conversion), `gui/` (the window), `viewer/` (the viewer), `tools/` (the netlist check) |
| `fonts/` | the font Ulticap Stroke |
| `docs/` | the documentation, its images in `docs/assets/`; the file formats in `docs/formats/` |
| `requirements.txt` | what KIOT needs: PySide6, for the viewer only |

[↑ Contents](#contents)

---

## License and Originality

This project is licensed under the **GNU General Public License v3.0 (GPLv3)**: see [LICENSE](LICENSE).

This software is an original work. KIOT contains no OrCAD code, and no part of it was translated
from OrCAD's programs; no proprietary algorithms or confidential materials were used.
The viewer's font, Ulticap Stroke (in `fonts/`), was made from the screen font of Ulticap,
the DOS schematic program; it is the one KIUT comes with.

- **Research:**\
  OrCAD never published its SDT III file formats. They were found by studying real schematics and
  libraries, test sheets made for the purpose in OrCAD, OrCAD's own PostScript plots of the same
  sheets, and OrCAD's library decompiler (DECOMP): every library part with a DECOMP source reads
  back identically. The formats found are described in the [file format documents](docs/formats/README.md).
- **Code and documentation:**\
  KIOT was written by an AI assistant (Claude, by Anthropic), working from the author's test
  data, findings and design decisions. The author supplied the real OrCAD designs, ran the tests in
  OrCAD and KiCad, and decided how each problem was to be solved.

[↑ Contents](#contents)

---

## Contributing

Contributions are welcome! If you find designs or libraries that KIOT reads wrongly, please open an
issue or submit a pull request.\
As this project is GPLv3, all derivatives must remain open and free.

[↑ Contents](#contents)
