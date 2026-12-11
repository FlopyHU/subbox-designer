<p align="center">
  <img src="assets/logo.png" alt="SubBox Designer Logo" width="180" />
</p>

<h1 align="center">SubBox Designer</h1>

<p align="center">
  <strong>Zero-dependency subwoofer enclosure calculator, interactive 3D viewer, and CNC/woodshop cut-list exporter.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8%2B-blue?style=flat-square&logo=python" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/GUI-Tkinter%20(Stdlib)-007ACC?style=flat-square" alt="Tkinter Stdlib" />
  <img src="https://img.shields.io/badge/Dependencies-Zero%20External%20Packages-brightgreen?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/License-Custom%20MIT%20(FlopyHU)-amber?style=flat-square" alt="Custom MIT License" />
</p>

---

## Overview

**SubBox Designer** is a lightweight, self-contained desktop CAD and acoustic calculation tool built purely with Python's standard library and `tkinter`. Rather than relying on rough approximations, it models every panel, slot-port wall, brace, and driver in 3D space so your **net internal volume** and **port tuning frequency** reflect real-world woodworking geometry.

---

## Features at a Glance

| Category | Capabilities |
| :--- | :--- |
| **Exact Volume Engine** | Calculates gross internal cavity minus slot-port air volume, port walls (divider + side cheeks), internal braces, and driver displacement. Uses exact 3D axis-aligned box union volume math (`union_volume`) so overlapping parts are never double-subtracted. |
| **Slot-Port & Tuning Solver** | Supports slot ports along `bottom`, `top`, `left`, or `right` walls, full-width or offset with cheeks, and optional baffle-thickness contribution. Automatically solves required port length for your target tuning ($F_b$) while accounting for the shrinking net volume. |
| **Target Volume Solver** | Set a target net volume (in litres) and choose which outside axis (`width`, `height`, or `depth`) to solve for automatically without losing your tuning setup. |
| **Interactive 3D & 2D Views** | **3D Viewport:** Left-drag to rotate, right/middle-drag to pan, scroll to zoom, double-click to reset, toggle X-ray mode, slide exploded view, or hide individual panels/components.<br>**2D Sections:** Slice live cross-sections along X (side), Y (top), and Z (front) with dimension labels. |
| **Project Save & Load (`.json`)** | Save your full enclosure configuration to a `.json` project file and reopen it anytime to iterate on builds, share specs, or archive custom enclosures. |
| **Woodshop & CNC Exports** | Export formatted **Cut Lists** (`.txt` and `.csv`) with exact cutout coordinates and total panel area ($m^2$), plus nested sheet layouts in **SVG** and **R12 ASCII DXF** with configurable sheet size, kerf, and margin. |

---

## Quick Start

### Prerequisites
- **Python 3.8 or higher**
- **Tkinter** (included by default on Windows and macOS; on Debian/Ubuntu Linux, install via `sudo apt install python3-tk`)

### Running the Program

Once you download `subbox_designer.py` from the repository and have Python installed, you can run it in either of two ways:

1. **Double-click `subbox_designer.py`** directly in your file explorer (or run `python subbox_designer.py` from a terminal).
2. **Understand the two windows:** When launched, you will see a **command prompt (console) window** alongside the **Tkinter graphical window**.
   - **Python console:** Runs the background math, volume/tuning solver, and file export logic.
   - **Tkinter window:** Renders the visual interface, 3D/2D canvases, and controls.
   - **Closing behavior:** Closing **either** window (the console or the GUI) exits the entire program immediately.

## License

This project is licensed under **FlopyHU's Custom MIT License (Attribution & Commercial Restrictions)** — free to use, modify, and fork with visible credit to **FlopyHU**, while prohibiting commercial resale as-is or with minor changes. See the [LICENSE](LICENSE) file for the full terms.

```bash
git clone [https://github.com/FlopyHU/subbox-designer.git](https://github.com/FlopyHU/subbox-designer.git)
cd subbox-designer
python subbox_designer.py
