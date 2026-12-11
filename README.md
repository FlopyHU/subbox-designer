<p align="center">
  <img src="assets/logo.png" alt="SubBox Designer Logo" width="180" />
</p>

<h1 align="center">SubBox Designer</h1>

<p align="center">
  <strong>Zero-dependency subwoofer enclosure calculator, interactive 3D viewer, and CNC/woodshop cut-list exporter.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8%2B-blue?style=flat-square&logo=python" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/Dependencies-None%20(Stdlib%20%2B%20Tkinter)-brightgreen?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/License-MIT-amber?style=flat-square" alt="MIT License" />
</p>

---

## Overview

**SubBox Designer** is a lightweight, self-contained desktop CAD and acoustic calculation tool built purely with Python's standard library and `tkinter`. Unlike simple web calculators that rely on rough approximations, SubBox Designer models every panel, port wall, brace, and driver as exact 3D bounding volumes so your **net internal volume** and **port tuning frequency** reflect real-world woodworking geometry.

## Key Features

- **Exact Net Internal Volume Calculation**
  - Computes gross internal cavity minus slot-port air channel, port walls (divider + side cheeks), internal bracing, and driver displacement.
  - Uses exact 3D axis-aligned box union volume math (`union_volume`), ensuring overlapping braces and port walls are never double-subtracted.
- **Realistic Slot-Port Acoustic Modeling & Auto-Solver**
  - Models slot ports along any wall (`bottom`, `top`, `left`, `right`), full-width or offset with side cheeks, and optionally includes baffle thickness in effective port length.
  - Automatically solves required internal port length from your target tuning frequency ($F_b$), dynamically accounting for the shrinking net volume as the port grows.
- **Target Volume Dimension Solver**
  - Enter a desired target net volume (in litres) and choose which external axis (`width`, `height`, or `depth`) to adjust—SubBox Designer solves the exact outer dimension while keeping port tuning locked.
- **Interactive 3D Viewport & 2D Cross-Sections**
  - **3D View:** Orbit (left-drag), pan (right-drag), zoom (scroll wheel), X-ray transparency mode, exploded assembly slider, and individual panel/component visibility toggles.
  - **2D Sections:** Live cross-sectional slices along X (side), Y (top), and Z (front) axes with dimension callouts.
- **Woodshop & CNC Export Suite**
  - **Cut List (`.txt` & `.csv`):** Complete panel dimensions, quantities, total surface area ($m^2$), and exact circle/rectangle cutout coordinates.
  - **Nested Sheet Layout (`.svg` & `.dxf`):** Automatic shelf-nesting onto standard plywood/MDF sheets with configurable saw kerf and edge margins, ready for CNC routers (R12 ASCII DXF) or shop printing (SVG).
  - **Project Files (`.json`):** Save and reload enclosure designs cleanly.

---

## Quick Start

### Prerequisites
- **Python 3.8 or higher**
- **Tkinter** (included by default on Windows and macOS; on Debian/Ubuntu Linux, install via `sudo apt install python3-tk`)

### Installation & Running

```bash
git clone [https://github.com/FlopyHU/subbox-designer.git](https://github.com/FlopyHU/subbox-designer.git)
cd subbox-designer
python subbox_designer.py
