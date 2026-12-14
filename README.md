<p align="center">
  <img src="assets/logo1.png" alt="SubBox Designer Logo" width="180" />
</p>

<h1 align="center">SubBox Designer</h1>

<p align="center">
  <strong>Subwoofer enclosure designer with a real net-volume engine, slot and L ports, an interactive 3D view and woodshop exports.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Status-Work%20In%20Progress-orange?style=flat-square" alt="Status: Work In Progress" />
  <img src="https://img.shields.io/badge/Python-3.8%2B-blue?style=flat-square&logo=python" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/GUI-Tkinter%20(Stdlib)-007ACC?style=flat-square" alt="Tkinter" />
  <img src="https://img.shields.io/badge/Dependencies-None%20required-brightgreen?style=flat-square" alt="No required dependencies" />
  <img src="https://img.shields.io/badge/License-Custom%20MIT%20(FlopyHU)-amber?style=flat-square" alt="Custom MIT License" />
</p>

> **Work in progress.** Expect changes. Free Build mode in particular is still unfinished, and there are known bugs still in the program, expect bugs till the final version. Two main known bugs are: Pipe ports are not supported yet, and on Slot ported subs, the exported PDF does not calculate the port width, so you manually need to substract your port width from the front panel (if the port opening is located on the front panel).

---

## Why this exists

I use [WinISD](https://www.linearteam.org/) for the acoustic side (Thiele/Small alignment, target volume, tuning). It is great at that, but it does not know how a box is physically built. Web calculators like SubboxPRO only do straight pipe ports and do not subtract the real wood of a slot port, so the finished internal volume always ends up smaller than planned and the tuning drifts.

SubBox Designer models every panel, port wall, brace and driver in 3D, so the **net internal volume** and the **tuning frequency** are the real ones. Take the target volume and tuning from WinISD, then build the box here.

---

## Features

### Volume engine
- Net volume = gross inside volume minus port air, port walls (divider and cheeks), braces and driver displacement
- Overlapping parts are counted once (exact box-union volume), never subtracted twice
- Live volume bar at the top: net, port air, port walls, braces, drivers
- Warnings when something does not fit (port too long for the box, cheeks that do not fit, unreachable tuning)

### Box
- Outside width, height and depth, inset or capped construction
- Separate thickness for sides, baffle layers (double baffle supported) and back
- One or more drivers with cut-out, flange diameter, mounting depth, displacement, X/Y shift

### Ports
- Slot port on the bottom, top, left or right wall
- Straight or **L-shaped** port, with the turn direction selectable
- Corner style: square, 45 degree outer, or 45 degree on both corners (constant channel width)
- Slot height, width, offset or full width, divider/cheek thickness
- Port length solved automatically from the tuning frequency, using the shrinking net volume, or entered by hand
- Baffle thickness can count towards port length, adjustable end correction
- Port parts stay between the top and bottom panels and inside the box

### Solvers
- Auto port length for a target tuning
- Target volume solver: pick a net volume and an outside axis to solve for

### 3D and sections
- Rotate, pan and zoom, presets (iso, front 3D, front, side, top, back)
- Solid and X-ray, exploded view, hide any panel or part, show or hide port air
- Dimension labels on the model, double-click one to edit it (box size and port measurements)
- Cut-away section views along side, top and front with a position slider

### Editing
- Click any number to type it, or use the arrows
- Changes update the model and volumes straight away
- "?" hints on parameters

### Projects
- Home screen with your projects, each with a small 3D picture of the box from the front corner
- New project wizard (sealed, ported slot, ported pipe, free build)
- Projects are saved as `.json` in `Documents/SubBoxDesigner/projects`
- Asks before closing with unsaved changes

### Exports
- Cut list as `.txt` and `.csv` with cut-out positions and total panel area
- Sheet layout (nested on your sheet size, with kerf and margin) as `.svg` and `.dxf`
- A4 PDF: summary, outside views, cut-away sections, report, cut list and one page per sheet
- Export All writes everything into one folder

### App
- Light, dark and system theme
- Animated start screen
- Creates a desktop shortcut on first start (Settings can recreate it)
- Settings saved in `settings.json` in the app data folder

---

## Getting started

### Requirements
- Python 3.8 or newer
- Tkinter (included on Windows and macOS; on Debian/Ubuntu: `sudo apt install python3-tk`)
- Optional: Pillow, only for loading JPG logos

### Run

```bash
git clone https://github.com/FlopyHU/subbox-designer.git
cd subbox-designer
python subbox_designer.py
```

Keep the `assets` folder next to the script. It looks for `logo1.png`, then `logo.png`, `icon.png` and so on. An `assets/icon.ico` is used for the Windows window and shortcut icon.

On Windows the console window hides itself. Closing the app window exits the program.

---

## How to use it

1. Get the target net volume and tuning frequency from WinISD.
2. Start a new project and pick the box type.
3. Enter the outside size and panel thicknesses.
4. Set the driver cut-out and the slot port. Leave auto length on to hit your tuning.
5. Check the NET volume at the top and any warnings. Adjust the size or use the target volume solver.
6. Look at the 3D view and the sections, edit dimensions by double-clicking them.
7. Export the cut list, sheet layout or PDF and take it to the saw.

## Controls

| Where | Action |
| :--- | :--- |
| 3D view | Left-drag rotate, right or middle drag pan, wheel zoom, double-click reset |
| 3D view | Double-click a dimension label to edit it |
| Number field | Click to type, arrows to step |
| Sheet layout | Mouse wheel scrolls |

---

## License

FlopyHU's Custom MIT License (attribution and commercial restrictions): free to use, modify and fork with visible credit to **FlopyHU**. Commercial resale as-is or with minor changes is not allowed. See [LICENSE](LICENSE).
