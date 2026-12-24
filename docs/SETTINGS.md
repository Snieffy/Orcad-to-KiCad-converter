# KIOT settings

KIOT keeps every conversion setting in a settings file, as KIUT does.

| File | Where | What it holds |
|---|---|---|
| `kiot_defaults.ini` | next to `kiot.py` | The default settings. It comes with KIOT; edit it to change a default. |
| `kiot.ini` | next to `kiot.py` | The current settings, the last used. The window writes it; it also keeps the window's own `[window]` section and `[folders] libraries`. |
| `<name>_kiot.ini` | in the design's `<name>_KiCad` folder | The design's own copy, written by its first conversion. It also remembers the design's choices. |

A conversion uses the design's own settings when they exist, else `kiot.ini`, else the defaults. On the command line, `--settings design|kiot|default` forces one. In the window, the selector Design / Current / Defaults shows one set; a value changed by hand makes it the current set, and **Save as the design's settings** makes it the design's own. An edited worksheet size is saved at once, where *Save sizes for* says: **This design** (the design's own file) or **Every design** (`kiot.ini`).

## [paper]

| Key | Values | Meaning |
|---|---|---|
| `standard` | `ansi` (default), `iso` | The paper each OrCAD size letter is printed on: A–E = ANSI A–E, or ISO A4, A3, A2, A1, A0. |
| `ovl` | a path, or empty | OrCAD's `ORCADSDT.OVL`, to read the worksheet sizes (CONFIGSD's Template Table) from. Empty: OrCAD's installed sizes (A 9.7 × 7.2″, B 15.2 × 9.7″, C 20.2 × 15.2″, D 32.2 × 20.2″, E 42.2 × 32.2″). |
| `when_too_small` | `ask` (default), `grow` | When a drawing reaches past its frame, the window asks before converting, in one pop-up for every sheet that doesn't fit, or grows the frames without asking. The command line always grows. |

## [text]

| Key | Values | Meaning |
|---|---|---|
| `font` | `KiCad Font` (default), `Ulticap Stroke`, or any font's name | The font of the converted texts; `--font` on the command line. See [Fonts](../README.md#fonts). |

## [worksheet]

One key per size letter, in inches, over the Template Table: `A = 11.2 x 7.75`. Editing a size in the window's size table writes it, and so does the pop-up's **Remember for this design**. **Reset to OrCAD's** and **Reload from OVL** take the keys away again.

## [libraries] (a design's own file only)

| Key | Meaning |
|---|---|
| `folder` | The folder whose libraries the design's parts are taken from. Empty: the schematic's own folder. |
| `subfolders` | `no` (default) or `yes`: also the libraries in the folder's subfolders, at any depth, each named with its path (`OLDLIB/DISCRETE.LIB`). The window's **Include subfolders**, in the library folder pop-up (**Change…**); `--subfolders` on the command line. |

## [parts] (a design's own file only)

`PART NAME = LIBRARY FILE`: the library chosen for a part that several libraries of the library folder hold with different symbols. The window's *Choose the libraries* dialog writes it (at Convert, or with **Symbols…** next to *Libraries*) and Convert does not ask again for a part that has a choice whose library is still in the library folder; the command line reads it (without a choice it takes the first library in alphabetical order). To choose again, use **Symbols…**.

## [folders] (kiot.ini only)

| Key | Meaning |
|---|---|
| `libraries` | KIOT's library folder for libraries converted on their own (its `Symbols` subfolder). Empty: `Documents/KIOT`. The environment variable `KIOT_LIBRARY_FOLDER` wins over it. |

## How a sheet's frame and page are chosen

- **Frame.** The frame is OrCAD's worksheet less the Border Width (0.1″) on each side. If the drawing reaches past it, the frame grows, never shrinks, at its own width-to-height ratio and in whole 0.1″ steps, until the drawing fits with 0.05″ clear.
- **Page.** The page is the size letter's own paper (for example ISO A4) when the worksheet fits on it. Otherwise it is that paper enlarged at its own ratio, just enough to hold the worksheet: a KiCad "User" page that prints on the real paper slightly reduced. A page never jumps to a larger paper size, and OrCAD's border is the smallest margin.
- **Why a frame grows.** Almost always because the sheet was drawn with another Template Table than the one in use, for example a modified `ORCADSDT.OVL`. With the right OVL, nothing grows. The pop-up offers to choose it.

KiCad has one set of margins per project, so when sheets of one design have different margins, each side takes the smallest; those sheets get a slightly larger frame.
