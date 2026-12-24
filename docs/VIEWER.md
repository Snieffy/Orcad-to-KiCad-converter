# The KIOT Viewer

The KIOT Viewer shows OrCAD SDT III schematics (`.SCH`) and part libraries (`.LIB`, `.SRC`) as
OrCAD draws them, without converting them first, and exports them as SVG, PNG and PDF. It is a
program of its own, next to the KIOT window; nothing it does changes a file or a conversion.

![The KIOT Viewer](assets/viewer_main.png)

---

## Contents

[↑ README contents](../README.md#contents)

- [Starting it](#starting-it)
- [The parts' libraries](#the-parts-libraries)
- [Finding your way](#finding-your-way)
- [Layers and colours](#layers-and-colours)
- [Selecting](#selecting)
- [Looking into libraries](#looking-into-libraries)
- [Export](#export)
- [Netlist](#netlist)
- [Line width and texts](#line-width-and-texts)
- [Its settings file](#its-settings-file)

## Starting it

```
python kiot_viewer.py                    # File → Open… to choose what to show
python kiot_viewer.py DESIGN.SCH         # a design: give its root sheet
python kiot_viewer.py TTL.LIB            # a library, or several, or a folder with libraries
```

- **From the KIOT window:** **Open in Viewer** shows the design or the libraries open there. The
  viewer stays open: the next *Open in Viewer* uses it again.
- **Back to the KIOT window:** **Open in Converter** (toolbar) opens what the viewer shows in the
  KIOT window, which is started when it isn't open.
- **File → Open…** takes one schematic, or one or more libraries; *Open library folder…* every
  library of a folder: its `.LIB` files, or its `.SRC` files when it has no `.LIB`. Files can also be
  dropped on the window. **File → Open Recent** lists the last ten.
- **File → Reload** (**F5**) reads the files again after another program changed them.
- The viewer needs PySide6 (`pip install PySide6`); without it, it says so and stops.

[↑ Contents](#contents)

---

## The parts' libraries

An OrCAD schematic names its parts but doesn't hold their drawings: those are in the libraries. The
viewer takes them from where a conversion would (see [Libraries](../README.md#libraries)):

| Library folder used | When |
|---|---|
| the one of the KIOT window, with the symbols chosen there (*Symbols…*) | opened with *Open in Viewer* |
| the one in the design's settings, with its symbol choices | the design was converted before |
| the one chosen in the viewer before | *Library folder…* was used for this design |
| the schematic's own folder | the design has its own library, `<name>.LIB` or `<name>.SRC` |
| the one you choose in the pop-up | none of these |

*File → Library folder…* chooses another folder for the design shown. The viewer keeps that choice
for itself: it doesn't change the design's conversion settings.

A part that no library holds is drawn as a red box with a cross and its name, and is orange in the
Components list; the status bar counts them, and *View → Reading messages…* lists them. The size and
pins of such a part are not known, so its texts are put next to the box.

[↑ Contents](#contents)

---

## Finding your way

**The canvas.**

| Mouse or key | |
|---|---|
| wheel | zoom, centred on the cursor |
| right or middle drag | pan |
| right-click | a menu for the object there, with **Back** and **Fit**: see [Selecting](#selecting) |
| **F** | fit the selection in the window; again, or with nothing selected, the whole sheet or part. The toolbar's fit button always takes the whole sheet or part |
| **O** | OrCAD's origin (0,0) to the middle |
| **C** | crosshair across the whole window |
| **T** | black or white background |
| **Space** | a relative origin at the cursor: the status bar shows the position from there as *rel* |
| **+** / **-** | the next larger or smaller snap grid |
| **B** or Backspace | back to the sheet or part shown before |
| **Ctrl+N** | the design's [netlist](#netlist) |
| **Esc** | clear the selection |
| **Q** | quit |

The status bar shows the cursor's position in inches and mm, measured as OrCAD does, from the top
left corner. **Units** (toolbar) sets which of the two comes first and the units of **Snap** and
**Line width**. Snap is the grid the cursor jumps to: OrCAD's own is 0.10 inch. It changes nothing in
the drawing, but a click takes the wire the cursor's cross is on (see [Selecting](#selecting)).

Two small crosses mark where positions are measured from: a grey-blue one at OrCAD's origin (0,0) of a
sheet, and a yellow one at the relative origin once **Space** has set it.

**Sheets.** The *Sheets* panel shows the design's sheets, at every level, each with its name and its
file; one whose file isn't there is orange. Click a sheet to show it. **Double-clicking** a sheet
symbol on the canvas opens its sheet; **B** goes back.

**Components and Nets.** Two tabs below the Sheets panel. *Components* lists the parts of the sheet
shown, with their values: click one to zoom to it. *Nets* lists the sheet's nets and buses by name,
the nets without a name last, each with all the pins it connects on this sheet:
`ALE  CO6-25, IC2-48, IC3-11`, or `(no name)  C14-1, IC2-34, XT1-2` (a schematic holds no net numbers).
Click one to highlight it. Widen the pane, or use the scroll bar below the list, to read a long line.

A net with several names has a line for each, one below the other:

```
GND  C1-2, C2-2, IC3-10 …
└ VR-  BT1-3, CO5-3, IC2-58
└ GA  BT1-3, CO5-3, CO9-2 …
```

GND comes first when it is one of them, or VCC, and then the name used most. Each line lists the pins
connected under that name; pins on the wire where the names meet are under all of them. *(not on this
sheet)* follows a name that only other sheets have.

**Netlist…**, beside the tabs, shows the netlist of the whole design: see [Netlist](#netlist).

**Find** (**Ctrl+F**) searches every sheet of the design as you type: net and bus names, the parts'
references, values, library names and part fields, sheet names and comment texts. Step through the
results with the arrow keys, Enter or the mouse wheel, each shown on its sheet; **Esc** closes the
list. With libraries open, it searches the part names.

**View** menu: *Side pane* hides or shows the panels on the left; *Schematic info…* gives the title
block's data, the frame's size, the libraries and the number of each kind of object; *Reading
messages…* lists what reading the files had to say.

[↑ Contents](#contents)

---

## Layers and colours

The **Layers** panel shows or hides each kind of object; the squares show their colours. It only
changes what is shown. Three layers are off at first:

| Layer | Shows |
|---|---|
| *Hidden texts* | references, values and part fields that OrCAD keeps but doesn't show, in italics |
| *Invisible power pins* | the power pins a part has but OrCAD doesn't draw: a square at the pin, its name (the net it connects to) and number |
| *Pin ends* | a small square where a wire connects to a pin |

**Colours.** The colours are the ones OrCAD was installed with or, when an `ORCADSDT.OVL` is chosen
in the KIOT window (*Template Table*), the colours set in that file. On the white background, and in
the PDF and SVG exports, each has a darker shade that reads well on white.

[↑ Contents](#contents)

---

## Selecting

**A net.** Click a wire, label, module port or power object, or a name in the *Nets* list: the whole
net is highlighted, the rest of the sheet dimmed, its pins on this sheet marked with circles. The
status bar lists the pins and the other sheets the net is on. The net stays selected when you go to
one of those sheets. Of a net with several names, what is connected under the name you clicked has the
highlight colour, and what is connected under its other names a second one (pink, or purple on white);
clicking its wire where the names meet takes the first name. The nets are the ones *Compare netlists* checks a conversion with, invisible
power pins included. Buses can be selected in the same way: a bus goes on to another sheet through a
sheet symbol's net and the module port of that name.

**To its other sheets.** Double-click a net or bus in the *Nets* list to go to the other sheet it is on;
when it is on several, a menu asks which, with the names a net of several has there. The net stays
selected, by its name on that sheet: `T0` on the main sheet is `DIR` on the sub-sheet. A name marked
*(not on this sheet)* is one the net has on other sheets only. **B** goes back.

![A net selected](assets/viewer_net.png)

**A part or sheet symbol.** Click it: the status bar gives a part's reference, value, part fields and
the library it comes from.

**Several close together.** When more than one net, bus, part or sheet symbol is under the cursor, a
list opens to choose from; each is shown on the sheet while the mouse is on its line. **Esc**, or a
click beside the list, leaves the selection as it was.

**What a click takes.** The cross on the canvas jumps to the snap grid, so the mouse itself is often a
little beside it. A wire or bus the cross is on is always taken; a part is only offered with it when
the mouse is inside the part's body. Where the cross is on no wire, the click takes what is right under
the mouse: a part's body, pins or texts, a label, a power object or a port; and when nothing is, what is
within a few pixels. The dashed box round a selected part only shows how far its texts reach; it is not
an area to click in. With Snap off, or coarser than 0.10 inch, only the mouse's own place counts.

**Right-click** (without moving the mouse) for what can be done with the object there; with several
close together, each has its own submenu:

| On | |
|---|---|
| a part | *Open in its library*: shows the part in the library it was taken from |
| a sheet symbol | *Open this sheet* |
| a net | *Copy the pin list*, *Go to sheet …* for each other sheet it is on |
| a bus | *Go to sheet …* for each other sheet it goes on to |
| anywhere | *Back* (**B**): the sheet or part shown before |
| anywhere, with something selected | *Fit selection* (**F**): zooms to it; *Fit sheet*: the whole sheet |
| anywhere, with nothing selected | *Fit* (**F**): the whole sheet or part |

[↑ Contents](#contents)

---

## Looking into libraries

![A library](assets/viewer_library.png)

The **Libraries** panel lists the parts of each library, every name a part has on a line of its own:
`14 = 04` says that 14 is another name of part 04. Type in the field above to keep only the names
that hold those characters.

Above the drawing are buttons for what the part has:

| Buttons | Shown when | |
|---|---|---|
| **Device** A, B, C … | the package holds more than one | the pin numbers of that device |
| **Form** Normal, DeMorgan, Both | the part has a DeMorgan (convert) form | that form, or both side by side |

*Pins* lists the pins with their number, name, type and shape (`DOT`, `CLK`, `SHORT`). *Part info*
gives the part's other names, its names with the library's prefixes, its reference letter, the size
of its body and the number of devices. The invisible power pins are shown here unless you switch
their layer off.

A part opened from a schematic (*Open in its library*) shows its own device; the list then holds all
libraries of the design. **B** goes back to the schematic.

[↑ Contents](#contents)

---

## Export

*File → Export as PNG…, SVG…, PDF…*, or the toolbar's three export buttons: the sheet or part shown,
or **All sheets** of a design, one file per sheet, named as the sheet's file. Existing files are only
replaced after asking. An export never includes a selection.

| | SVG | PNG | PDF |
|---|---|---|---|
| **For** | editing, scaling, the web | documents, slides, quick sharing | printing, archiving |
| **Kind** | vector | image, 300 dpi | vector, one page |
| **Colours** | on white | OrCAD's screen colours, on black | on white, or **Black on white** (monochrome) |
| **Page** | the sheet's own size | the sheet's own size | the sheet's own size, or **Fit to** A0–A5 or ANSI A–E |
| **Layers** | the layers shown on screen | chosen with **Layers…** | chosen with **Layers…**; never the grid |

- **SVG** keeps every layer as a layer of its own (as Inkscape does); those not shown on screen are
  there, but hidden. Opened in a web browser, the *Layers* button in its corner switches them on and
  off. The font is embedded; Inkscape uses installed fonts only.
- **PNG** and **PDF** each remember their own choice of layers, whatever the screen shows.
- **Fit to** (PDF) scales the sheet to the paper, landscape or portrait as the sheet is; *Natural
  size* leaves it as it is. The line beside it tells the scale and the height of the smallest text,
  in orange when the sheet is reduced below 60 %, or enlarged on paper larger than it needs.

![Export as PDF](assets/viewer_export_pdf.png)

A file that is open in another program (a PDF in a PDF reader) can't be written: the viewer says so,
and the export can be repeated once it is closed.

[↑ Contents](#contents)

---

## Netlist

*View → Netlist…* (**Ctrl+N**), or **Netlist…** beside the *Nets* tab, shows the netlist of the whole
design in the Tango format, as OrCAD's own netlist program writes it. **Find** looks for a net, part or
value in it (Enter for the next), **Copy** puts all of it on the clipboard and **Export…** writes it to
a file, `<name>.TAN` next to the schematic unless you choose another.

![The netlist](assets/viewer_netlist.png)

| In the file | |
|---|---|
| `[` … `]` | a part: its reference, then its value twice (as package and as comment); three empty lines |
| `(` … `)` | a net: its name, then each pin as `IC2,26` |

| Net | Its name in the netlist |
|---|---|
| named by a power object | as it is: `GND` |
| named by a label or module port | the name and the number of the first sheet that has it: `ALE-1` |
| without a name | a number, `N00001` and up; OrCAD's own numbers can differ |
| with several names | the first one in the *Nets* list |

A pin that is connected to nothing is left out. The pins of a part that no library holds are not known;
the window names those parts above the text.

[↑ Contents](#contents)

---

## Line width and texts

**Line width** (toolbar) sets how thick lines are, on screen and in every export; a bus is three
times as wide. The default is 5 mil. It is the viewer's own setting and doesn't change a conversion.

The texts have the sizes of the Template Table in use, but outside the title block no more than 70 mil:
OrCAD's own 80 would put the bar over a wire's label on the wire 0.10" above it. Characters are as wide as
OrCAD plots them, and pin names and numbers stand against the part's outline as on OrCAD's screen.
A vertical text has upright letters, one below the other, as OrCAD writes it.

A pin that a device of a package doesn't have (number 0 in the library, as the supply pins of an op-amp's
second half) isn't drawn, nor listed; what the part's own drawing shows there stays.

**Bars over names.** In a pin name OrCAD marks each character that has a bar: `ALE/P\R\O\G\` has one over
PROG only. On a sheet OrCAD shows the backslashes as they are. The viewer, and a conversion, draw the bar
there too, by the same rule; a name with a single backslash at its end, as `WR\`, gets it over the whole
name.

The font is Ulticap Stroke, which comes with KIOT and needs no installing.

[↑ Contents](#contents)

---

## Its settings file

The viewer keeps its settings in `kiot_viewer.ini` in the KIOT folder, written the first time it has
something to keep. Without it, its defaults apply. Nothing in it changes a conversion.

| Section | Holds |
|---|---|
| `[window]` | the window's size and place, background, units, snap, line width, crosshair, tooltips |
| `[layers]`, `[layers library]` | the layers shown, of sheets and of library parts |
| `[layers PNG]`, `[layers PDF]`, and the same with `library` | the layers of the exports |
| `[export]` | the PDF's paper and *Black on white* |
| `[libraries]` | the library folders chosen in the viewer, per design, and the last one |
| `[recent]` | the recent files |

[↑ Contents](#contents)
