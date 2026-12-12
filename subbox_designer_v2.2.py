#!/usr/bin/env python3
"""
SubBox Designer - subwoofer enclosure calculator, 3D viewer and cut-list exporter
=================================================================================

"""
import csv
import json
import math
import os
import sys
import platform
import subprocess
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, font as tkfont
except Exception:
    tk = ttk = filedialog = messagebox = tkfont = None

try:
    from fpdf import FPDF
except Exception:
    FPDF = None

C_AIR = 343.0
LITRE = 1e6
EPS = 1e-6

APP_NAME = "SubBox Designer"
APP_AUTHOR = "FlopyHU"
PROJECT_DIR_NAME = "SubBoxDesigner"

class SplashScreen:
    def __init__(self, root, logo_path=None):
        self.root = root
        self.window = tk.Toplevel(root)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        w, h = 480, 280
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        self.window.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

        bg = "#1e1e2e"
        self.window.configure(bg=bg)

        main = tk.Frame(self.window, bg=bg)
        main.pack(fill="both", expand=True, padx=20, pady=20)

        if logo_path and os.path.exists(logo_path):
            try:
                from PIL import Image, ImageTk
                img = Image.open(logo_path)
                img.thumbnail((120, 120), Image.LANCZOS)
                self.logo_img = ImageTk.PhotoImage(img)
                tk.Label(main, image=self.logo_img, bg=bg).pack(pady=(10, 5))
            except Exception:
                tk.Label(main, text="🔊", font=("Arial", 48), bg=bg, fg="#4a9eff").pack(pady=(10, 5))
        else:
            tk.Label(main, text="🔊", font=("Arial", 48), bg=bg, fg="#4a9eff").pack(pady=(10, 5))

        tk.Label(main, text=APP_NAME, font=("Arial", 22, "bold"), bg=bg, fg="white").pack()
        tk.Label(main, text=f"By {APP_AUTHOR}", font=("Arial", 11), bg=bg, fg="#8888aa").pack(pady=(0, 15))

        self.progress = ttk.Progressbar(main, mode="indeterminate", length=300)
        self.progress.pack(pady=10)
        self.progress.start(15)

        self.status = tk.Label(main, text="Loading...", font=("Arial", 9), bg=bg, fg="#aaaaaa")
        self.status.pack()

    def update_status(self, text):
        try:
            if self.window.winfo_exists():
                self.status.config(text=text)
                self.window.update_idletasks()
        except Exception:
            pass

    def close(self):
        try:
            if self.window.winfo_exists():
                self.progress.stop()
                self.window.destroy()
        except Exception:
            pass


class HomeScreen:
    def __init__(self, root, on_new, on_open, on_settings, on_quit, logo_path=None):
        self.root = root
        self.on_new = on_new
        self.on_open = on_open
        self.on_settings = on_settings
        self.on_quit = on_quit
        self.logo_path = logo_path
        self.projects_dir = get_documents_dir() / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.previews_dir = get_app_data_dir() / "previews"
        self.previews_dir.mkdir(exist_ok=True)

        self.window = tk.Toplevel(root)
        self.window.title(APP_NAME)
        self.window.geometry("900x650")
        self.window.minsize(800, 550)
        self.window.protocol("WM_DELETE_WINDOW", on_quit)

        try:
            if logo_path and os.path.exists(logo_path):
                from PIL import Image, ImageTk
                img = Image.open(logo_path)
                img = img.resize((32, 32), Image.LANCZOS)
                self.window.iconphoto(True, ImageTk.PhotoImage(img))
        except Exception:
            pass

        self._build_ui()
        self._load_projects()

    def _build_ui(self):
        bg = "#f5f5f7"
        self.window.configure(bg=bg)

        # header
        header = tk.Frame(self.window, bg="#1e1e2e", height=100)
        header.pack(fill="x")
        header.pack_propagate(False)

        left_h = tk.Frame(header, bg="#1e1e2e")
        left_h.pack(side="left", padx=30, pady=15)

        if self.logo_path and os.path.exists(self.logo_path):
            try:
                from PIL import Image, ImageTk
                img = Image.open(self.logo_path)
                img.thumbnail((64, 64), Image.LANCZOS)
                self.header_logo = ImageTk.PhotoImage(img)
                tk.Label(left_h, image=self.header_logo, bg="#1e1e2e").pack(side="left", padx=(0, 15))
            except Exception:
                tk.Label(left_h, text="🔊", font=("Arial", 32), bg="#1e1e2e", fg="#4a9eff").pack(side="left", padx=(0, 15))
        else:
            tk.Label(left_h, text="🔊", font=("Arial", 32), bg="#1e1e2e", fg="#4a9eff").pack(side="left", padx=(0, 15))

        tk.Label(left_h, text=APP_NAME, font=("Arial", 24, "bold"), bg="#1e1e2e", fg="white").pack(side="left", anchor="s", pady=(0, 2))
        tk.Label(left_h, text="Professional Subwoofer Enclosure Designer", font=("Arial", 11), bg="#1e1e2e", fg="#8888aa").pack(side="left", anchor="n")

        right_h = tk.Frame(header, bg="#1e1e2e")
        right_h.pack(side="right", padx=30, pady=15)
        ttk.Button(right_h, text="Settings", command=self.on_settings).pack(side="right", padx=5)
        ttk.Button(right_h, text="Quit", command=self.on_quit).pack(side="right", padx=5)

        # main content
        main = tk.Frame(self.window, bg=bg)
        main.pack(fill="both", expand=True, padx=30, pady=20)

        # left: actions
        left = tk.Frame(main, bg=bg)
        left.pack(side="left", fill="y", padx=(0, 30))

        tk.Label(left, text="Get Started", font=("Arial", 16, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w", pady=(0, 10))

        btn_new = tk.Button(left, text="➕  New Project", font=("Arial", 12), bg="#4a9eff", fg="white",
                            activebackground="#3a8eef", activeforeground="white", bd=0, padx=20, pady=12,
                            cursor="hand2", command=self._new_project_wizard)
        btn_new.pack(fill="x", pady=5)

        btn_open = tk.Button(left, text="📁  Open Project", font=("Arial", 12), bg="#e8e8ed", fg="#1e1e2e",
                             activebackground="#d8d8dd", activeforeground="#1e1e2e", bd=0, padx=20, pady=12,
                             cursor="hand2", command=self.on_open)
        btn_open.pack(fill="x", pady=5)

        tk.Label(left, text="Recent Projects", font=("Arial", 13, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w", pady=(25, 10))

        self.recent_frame = tk.Frame(left, bg=bg)
        self.recent_frame.pack(fill="x")

        # right: project list with previews
        right = tk.Frame(main, bg=bg)
        right.pack(side="left", fill="both", expand=True)

        tk.Label(right, text="Your Projects", font=("Arial", 16, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w", pady=(0, 10))

        # canvas with scrollbar for project cards
        self.proj_canvas = tk.Canvas(right, bg=bg, highlightthickness=0)
        proj_sb = ttk.Scrollbar(right, orient="vertical", command=self.proj_canvas.yview)
        self.proj_inner = tk.Frame(self.proj_canvas, bg=bg)
        self.proj_inner.bind("<Configure>", lambda e: self.proj_canvas.configure(scrollregion=self.proj_canvas.bbox("all")))
        self.proj_canvas.create_window((0, 0), window=self.proj_inner, anchor="nw")
        self.proj_canvas.configure(yscrollcommand=proj_sb.set)
        self.proj_canvas.pack(side="left", fill="both", expand=True)
        proj_sb.pack(side="right", fill="y")

        def wheel(e):
            self.proj_canvas.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")
        self.proj_canvas.bind("<Enter>", lambda e: (self.proj_canvas.bind_all("<MouseWheel>", wheel),
                                                      self.proj_canvas.bind_all("<Button-4>", wheel),
                                                      self.proj_canvas.bind_all("<Button-5>", wheel)))
        self.proj_canvas.bind("<Leave>", lambda e: (self.proj_canvas.unbind_all("<MouseWheel>"),
                                                     self.proj_canvas.unbind_all("<Button-4>"),
                                                     self.proj_canvas.unbind_all("<Button-5>")))

        # footer
        footer = tk.Frame(self.window, bg="#e8e8ed", height=40)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        tk.Label(footer, text=f"{APP_NAME} v2.0  |  By {APP_AUTHOR}", font=("Arial", 9), bg="#e8e8ed", fg="#666").pack(side="left", padx=15, pady=8)

    def _load_projects(self):
        for w in self.proj_inner.winfo_children():
            w.destroy()
        for w in self.recent_frame.winfo_children():
            w.destroy()

        projects = []
        for f in sorted(self.projects_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                with open(f, "r") as fh:
                    data = json.load(f)
                projects.append((f, data))
            except Exception:
                pass

        if not projects:
            tk.Label(self.proj_inner, text="No projects yet. Click 'New Project' to start.",
                     font=("Arial", 11), bg="#f5f5f7", fg="#888").pack(pady=40)
            tk.Label(self.recent_frame, text="No recent projects", font=("Arial", 10), bg="#f5f5f7", fg="#888").pack(anchor="w")
            return

        for i, (path, data) in enumerate(projects[:8]):
            self._add_project_card(self.proj_inner, path, data, i < 4)

        for path, data in projects[:4]:
            self._add_recent_item(path, data)

    def _add_project_card(self, parent, path, data, show_preview=True):
        card = tk.Frame(parent, bg="white", bd=1, relief="solid", highlightbackground="#ddd", highlightthickness=1)
        card.pack(fill="x", pady=6, padx=2)
        card.bind("<Button-1>", lambda e, p=path: self._open_project(p))
        for child in card.winfo_children():
            child.bind("<Button-1>", lambda e, p=path: self._open_project(p))

        inner = tk.Frame(card, bg="white")
        inner.pack(fill="x", padx=12, pady=10)

        if show_preview:
            preview_path = self.previews_dir / f"{path.stem}_preview.png"
            if preview_path.exists():
                try:
                    from PIL import Image, ImageTk
                    img = Image.open(preview_path)
                    img.thumbnail((180, 120), Image.LANCZOS)
                    photo = ImageTk.PhotoImage(img)
                    lbl = tk.Label(inner, image=photo, bg="white", cursor="hand2")
                    lbl.image = photo
                    lbl.pack(side="left", padx=(0, 15))
                    lbl.bind("<Button-1>", lambda e, p=path: self._open_project(p))
                except Exception:
                    pass

        info = tk.Frame(inner, bg="white")
        info.pack(side="left", fill="x", expand=True)

        name = data.get("name", path.stem)
        tk.Label(info, text=name, font=("Arial", 12, "bold"), bg="white", fg="#1e1e2e").pack(anchor="w")

        details = []
        if data.get("port_on"):
            shape = data.get("port_shape", "straight")
            details.append(f"{shape.capitalize()} port" + (" (L)" if shape == "L" else ""))
        else:
            details.append("Sealed")
        details.append(f'{data.get("width", 0):.0f}×{data.get("height", 0):.0f}×{data.get("depth", 0):.0f} mm')
        if data.get("n_drivers", 1) > 1:
            details.append(f'{data.get("n_drivers")} drivers')
        tk.Label(info, text="  •  ".join(details), font=("Arial", 9), bg="white", fg="#666").pack(anchor="w", pady=2)

        mtime = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        tk.Label(info, text=f"Modified: {mtime}", font=("Arial", 8), bg="white", fg="#999").pack(anchor="w")

        btn_frame = tk.Frame(info, bg="white")
        btn_frame.pack(anchor="e", pady=5)
        tk.Button(btn_frame, text="Open", font=("Arial", 9), bg="#4a9eff", fg="white", bd=0, padx=12, pady=4,
                  cursor="hand2", command=lambda p=path: self._open_project(p)).pack(side="left", padx=3)
        tk.Button(btn_frame, text="Delete", font=("Arial", 9), bg="#ff4444", fg="white", bd=0, padx=12, pady=4,
                  cursor="hand2", command=lambda p=path: self._delete_project(p)).pack(side="left", padx=3)

    def _add_recent_item(self, path, data):
        item = tk.Frame(self.recent_frame, bg="#f5f5f7", cursor="hand2")
        item.pack(fill="x", pady=3)
        item.bind("<Button-1>", lambda e, p=path: self._open_project(p))
        tk.Label(item, text=data.get("name", path.stem), font=("Arial", 10), bg="#f5f5f7", fg="#1e1e2e").pack(anchor="w", padx=5)
        tk.Label(item, text=f"{data.get('width',0):.0f}×{data.get('height',0):.0f}×{data.get('depth',0):.0f} mm",
                 font=("Arial", 8), bg="#f5f5f7", fg="#888").pack(anchor="w", padx=5)

    def _new_project_wizard(self):
        wizard = ProjectWizard(self.root, self.on_new, self.logo_path, parent=self.window)
        self.window.wait_window(wizard.window)
        if not wizard.cancelled:
            result = wizard.result_params
            self.window.destroy()
            self.on_new(result)

    def _open_project(self, path):
        self.on_open(path)
        self.window.destroy()

    def _delete_project(self, path):
        if messagebox.askyesno("Delete Project", f"Delete '{path.stem}'? This cannot be undone."):
            try:
                path.unlink()
                preview = self.previews_dir / f"{path.stem}_preview.png"
                if preview.exists():
                    preview.unlink()
                self._load_projects()
            except Exception as e:
                messagebox.showerror("Error", f"Could not delete: {e}")


class ProjectWizard:
    def __init__(self, root, on_create, logo_path=None, parent=None):
        self.root = root
        self.parent = parent or root
        self.on_create = on_create
        self.logo_path = logo_path
        self.cancelled = True
        self.result_params = None

        self.window = tk.Toplevel(root)
        self.window.title("New Project")
        self.window.geometry("520x580")
        self.window.resizable(False, False)
        # parent must be a visible window, a transient of a withdrawn root never shows up on Windows
        self.window.transient(self.parent)
        self.window.protocol("WM_DELETE_WINDOW", self._cancel)

        try:
            if logo_path and os.path.exists(logo_path):
                from PIL import Image, ImageTk
                img = Image.open(logo_path)
                img = img.resize((32, 32), Image.LANCZOS)
                self.window.iconphoto(True, ImageTk.PhotoImage(img))
        except Exception:
            pass

        self._build_ui()
        self.window.update_idletasks()
        px = self.parent.winfo_rootx() + max(0, (self.parent.winfo_width() - 520) // 2)
        py = self.parent.winfo_rooty() + max(0, (self.parent.winfo_height() - 580) // 3)
        self.window.geometry("520x580+%d+%d" % (px, py))
        self.window.lift()
        self.window.focus_force()
        try:
            self.window.grab_set()
        except tk.TclError:
            pass

    def _build_ui(self):
        bg = "#f5f5f7"
        self.window.configure(bg=bg)

        header = tk.Frame(self.window, bg="#1e1e2e", height=80)
        header.pack(fill="x")
        header.pack_propagate(False)

        if self.logo_path and os.path.exists(self.logo_path):
            try:
                from PIL import Image, ImageTk
                img = Image.open(self.logo_path)
                img.thumbnail((48, 48), Image.LANCZOS)
                self.wiz_logo = ImageTk.PhotoImage(img)
                tk.Label(header, image=self.wiz_logo, bg="#1e1e2e").pack(side="left", padx=20, pady=10)
            except Exception:
                pass
        tk.Label(header, text="New Project Wizard", font=("Arial", 18, "bold"), bg="#1e1e2e", fg="white").pack(side="left", pady=20)

        main = tk.Frame(self.window, bg=bg)
        main.pack(fill="both", expand=True, padx=30, pady=20)

        tk.Label(main, text="Project Name", font=("Arial", 11, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w")
        self.name_var = tk.StringVar(value="My Subwoofer")
        ttk.Entry(main, textvariable=self.name_var, width=40, font=("Arial", 11)).pack(fill="x", pady=(2, 15))

        tk.Label(main, text="Enclosure Type", font=("Arial", 11, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w")

        self.type_var = tk.StringVar(value="ported_slot")
        types = [
            ("ported_slot", "Slot Ported", "Rectangular slot port, straight or L-shape"),
            ("ported_round", "Round Ported", "Circular PVC/ABS pipe port"),
            ("sealed", "Sealed", "No port, airtight enclosure"),
            ("free", "Free Build (YOLO)", "Build piece by piece - full manual control"),
        ]
        for val, label, desc in types:
            row = tk.Frame(main, bg=bg, cursor="hand2")
            row.pack(fill="x", pady=4)
            row.bind("<Button-1>", lambda e, v=val: self.type_var.set(v))
            rb = tk.Radiobutton(row, text=label, variable=self.type_var, value=val, bg=bg, font=("Arial", 11),
                                activebackground=bg, selectcolor=bg, anchor="w")
            rb.pack(side="left", fill="x", expand=True)
            rb.bind("<Button-1>", lambda e, v=val: self.type_var.set(v))
            tk.Label(row, text=desc, font=("Arial", 9), bg=bg, fg="#888").pack(side="right", padx=10)

        # preset dimensions based on type
        tk.Label(main, text="Quick Start Preset", font=("Arial", 11, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w", pady=(15, 5))
        self.preset_var = tk.StringVar(value="custom")
        presets = [("custom", "Custom dimensions"), ("small", "Small (8\" driver, ~30L)"), ("medium", "Medium (12\" driver, ~75L)"), ("large", "Large (15\" driver, ~150L)")]
        for val, label in presets:
            rb = tk.Radiobutton(main, text=label, variable=self.preset_var, value=val, bg=bg, font=("Arial", 10),
                                activebackground=bg, selectcolor=bg, anchor="w")
            rb.pack(anchor="w", padx=20)

        btn_frame = tk.Frame(main, bg=bg)
        btn_frame.pack(fill="x", pady=20)
        ttk.Button(btn_frame, text="Cancel", command=self._cancel).pack(side="right", padx=5)
        ttk.Button(btn_frame, text="Create", command=self._create).pack(side="right")

    def _create(self):
        self.cancelled = False
        self.result_params = {
            "name": self.name_var.get().strip() or "My Subwoofer",
            "type": self.type_var.get(),
            "preset": self.preset_var.get(),
        }
        self.window.destroy()

    def _cancel(self):
        self.cancelled = True
        self.window.destroy()


from datetime import datetime


class SettingsDialog:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("Settings")
        self.window.geometry("580x500")
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.grab_set()

        nb = ttk.Notebook(self.window)
        nb.pack(fill="both", expand=True, padx=10, pady=10)

        # General tab
        gen = tk.Frame(nb)
        nb.add(gen, text="General")
        self._build_general(gen)

        # Units tab
        units = tk.Frame(nb)
        nb.add(units, text="Units")
        self._build_units(units)

        # About/Readme tab
        about = tk.Frame(nb)
        nb.add(about, text="About / Readme")
        self._build_about(about)

    def _build_general(self, parent):
        bg = "#f5f5f7"
        parent.configure(bg=bg)

        tk.Label(parent, text="General Settings", font=("Arial", 13, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w", padx=20, pady=15)

        self.theme_var = tk.StringVar(value="system")
        ttk.Label(parent, text="Theme:").pack(anchor="w", padx=20)
        ttk.Combobox(parent, textvariable=self.theme_var, values=["system", "light", "dark"], state="readonly", width=20).pack(anchor="w", padx=20, pady=5)

        self.autosave_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(parent, text="Auto-save project on changes", variable=self.autosave_var).pack(anchor="w", padx=20, pady=10)

        self.confirm_exit_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(parent, text="Confirm exit with unsaved changes", variable=self.confirm_exit_var).pack(anchor="w", padx=20, pady=5)

        ttk.Label(parent, text="Project folder:").pack(anchor="w", padx=20, pady=(15, 0))
        folder_frame = tk.Frame(parent, bg=bg)
        folder_frame.pack(anchor="w", padx=20, fill="x")
        self.folder_var = tk.StringVar(value=str(get_documents_dir()))
        ttk.Entry(folder_frame, textvariable=self.folder_var, width=50, state="readonly").pack(side="left")
        ttk.Button(folder_frame, text="Open", command=lambda: self._open_folder(self.folder_var.get())).pack(side="left", padx=5)

        tk.Label(parent, text="Note: GPU acceleration is not available in this version.\nAll rendering uses CPU (tkinter Canvas).", font=("Arial", 9), bg=bg, fg="#888", justify="left").pack(anchor="w", padx=20, pady=20)

    def _build_units(self, parent):
        bg = "#f5f5f7"
        parent.configure(bg=bg)
        tk.Label(parent, text="Units & Precision", font=("Arial", 13, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w", padx=20, pady=15)
        self.units_var = tk.StringVar(value="mm")
        ttk.Label(parent, text="Default length unit:").pack(anchor="w", padx=20)
        ttk.Combobox(parent, textvariable=self.units_var, values=["mm", "cm", "inches"], state="readonly", width=15).pack(anchor="w", padx=20, pady=5)
        self.decimals_var = tk.IntVar(value=2)
        ttk.Label(parent, text="Display decimals:").pack(anchor="w", padx=20, pady=(10, 0))
        ttk.Spinbox(parent, from_=0, to=4, textvariable=self.decimals_var, width=5).pack(anchor="w", padx=20, pady=5)

    def _build_about(self, parent):
        bg = "#f5f5f7"
        parent.configure(bg=bg)

        readme = f"""{APP_NAME} v2.0
By {APP_AUTHOR}

A professional subwoofer enclosure designer with:
• Real NET internal volume calculation (gross minus port air, port walls, braces, driver displacement)
• Exact union volume handling - overlaps counted once
• Slot ports (straight or L-shape with 45° corner)
• Round pipe ports
• Auto port length solver from tuning frequency
• 3D interactive view (rotate, zoom, pan, explode)
• 2D section views (side, top, front)
• Cut list export (TXT, CSV)
• Sheet layout export (SVG, DXF) with nesting
• Professional PDF documentation export
• Project management with previews
• Free Build mode for custom designs

PARAMETERS:
- Box size: outside dimensions in mm
- Style: inset (baffle/back between sides) or capped (full size)
- Material: panel thicknesses in mm
- Drivers: count, cutout/flange diameter, mount depth, displacement
- Slot port: wall, shape (straight/L), turn direction, height, width, offset, wall thickness
- Port auto: solves length for target tuning using net volume
- Bracing: count, size, axis, position
- Sheet: dimensions, kerf, margin for nesting

VOLUME CALCULATION:
1. Gross cavity = inside dimensions
2. Subtract port air channel volume
3. Subtract port divider + cheeks volume
4. Subtract brace volume
5. Add back overlaps (union correction)
6. Subtract driver displacement
7. Result = NET volume

PORT TUNING:
Uses standard Helmholtz formula with end correction.
For L-ports: total length = L1 + L2 + corner equivalent.
Auto-solver iterates to match target frequency.

FILES:
- Projects saved as JSON in Documents/SubBoxDesigner/projects/
- Previews saved as PNG in AppData/SubBoxDesigner/previews/
- Exports: TXT, CSV, SVG, DXF, PDF

SHORTCUTS:
- 3D view: Drag = rotate, Right-drag = pan, Wheel = zoom, Double-click = reset
- Section view: Select view type, drag slider for cut position
- Click any number field to edit in-place with arrow buttons
"""

        txt = tk.Text(parent, wrap="word", font=("Consolas", 9), bg="white", fg="#1e1e2e", padx=15, pady=15)
        txt.pack(fill="both", expand=True, padx=10, pady=10)
        txt.insert("1.0", readme)
        txt.config(state="disabled")

        sb = ttk.Scrollbar(parent, orient="vertical", command=txt.yview)
        sb.pack(side="right", fill="y", padx=(0, 10), pady=10)
        txt.configure(yscrollcommand=sb.set)

    def _open_folder(self, path):
        try:
            if platform.system() == "Windows":
                os.startfile(path)
            elif platform.system() == "Darwin":
                subprocess.run(["open", path])
            else:
                subprocess.run(["xdg-open", path])
        except Exception:
            pass


class PDFExport:
    def __init__(self, design):
        self.d = design
        self.p = design.p
        self.v = design.vol
        self.t = design.tune
        self.project_name = getattr(self.p, 'name', 'Unnamed')

    def export(self, path):
        if FPDF is None:
            raise RuntimeError("fpdf2 not installed. Run: pip install fpdf2")

        pdf = FPDF(unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=20)
        pdf.set_margins(20, 15, 20)

        # Cover page
        pdf.add_page()
        self._cover_page(pdf)

        # Specifications summary page
        pdf.add_page()
        self._specs_page(pdf)

        # 3-view orthographic
        pdf.add_page()
        self._orthographic_page(pdf)

        # Volume breakdown table
        pdf.add_page()
        self._volume_table(pdf)

        # Port tuning sheet
        if self.p.port_on:
            pdf.add_page()
            self._port_tuning_page(pdf)

        # Cut list table
        pdf.add_page()
        self._cutlist_page(pdf)

        # Sheet layout thumbnails
        pdf.add_page()
        self._sheet_layout_page(pdf)

        pdf.output(path)

    def _draw_header(self, pdf, title):
        """Draw a consistent page header"""
        pdf.set_font("Helvetica", "B", 16)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(74, 158, 255)
        pdf.set_line_width(0.6)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(6)

    def _draw_footer(self, pdf, page_title=""):
        """Draw a consistent page footer"""
        pdf.set_y(-15)
        pdf.set_font("Helvetica", "I", 7)
        pdf.set_text_color(140, 140, 160)
        pdf.cell(0, 5, f"{APP_NAME} v2.0 by {APP_AUTHOR}  |  {self.project_name}  |  {datetime.now().strftime('%Y-%m-%d')}", align="C")

    def _cover_page(self, pdf):
        # Background accent line
        pdf.set_draw_color(74, 158, 255)
        pdf.set_line_width(3)
        pdf.line(pdf.l_margin, 25, pdf.w - pdf.r_margin, 25)

        pdf.ln(35)
        pdf.set_font("Helvetica", "B", 36)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 18, APP_NAME, align="C", new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 16)
        pdf.set_text_color(100, 100, 120)
        pdf.cell(0, 10, "Subwoofer Enclosure Design Documentation", align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(15)

        # Project info box
        pdf.set_draw_color(74, 158, 255)
        pdf.set_line_width(0.5)
        x = pdf.l_margin + 20
        y = pdf.get_y()
        w = pdf.w - 2 * pdf.l_margin - 40
        h = 70
        pdf.rect(x, y, w, h)
        pdf.set_xy(x + 10, y + 10)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 8, f"Project: {self.project_name}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(x + 10)
        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(60, 60, 80)
        pdf.cell(0, 7, f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(x + 10)
        pdf.cell(0, 7, f"Generated by {APP_NAME} v2.0 by {APP_AUTHOR}", new_x="LMARGIN", new_y="NEXT")

        pdf.ln(25)

        # Key specifications table
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 8, "Key Specifications", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

        specs = [
            ("Outside Dimensions", f"{self.p.width:.0f} x {self.p.height:.0f} x {self.p.depth:.0f} mm (W x H x D)"),
            ("Internal Dimensions", f"{self.v['cavity'][0]:.0f} x {self.v['cavity'][1]:.0f} x {self.v['cavity'][2]:.0f} mm"),
            ("Construction Style", self.p.style.capitalize()),
            ("Panel Thickness", f"Sides/Top/Bottom: {self.p.t_side:.1f} mm  |  Baffle: {self.p.t_baffle_layer * max(1, int(self.p.baffle_layers)):.1f} mm  |  Back: {self.p.t_back:.1f} mm"),
            ("NET Volume", f"{self.v['net']/LITRE:.2f} L ({self.v['net']/28316846.6:.3f} ft3)"),
            ("Gross Volume", f"{self.v['gross']/LITRE:.2f} L"),
        ]
        if self.p.port_on:
            shape = getattr(self.p, "port_shape", "straight")
            total_len = self.p.port_len + getattr(self.p, "port_len2", 0)
            specs.extend([
                ("Port Type", f"Slot port - {shape.capitalize()}{' (L-shape)' if shape == 'L' else ''}"),
                ("Port Wall", self.p.port_wall.capitalize()),
                ("Slot Opening", f"{self.t['pw']:.0f} x {self.p.port_h:.0f} mm"),
                ("Port Length", f"{total_len:.0f} mm total"),
                ("Tuning Frequency", f"{self.t['fb']:.1f} Hz (target: {self.p.tune_hz:.1f} Hz)"),
            ])
        else:
            specs.append(("Enclosure Type", "Sealed"))

        if self.p.n_drivers > 0:
            specs.append(("Drivers", f"{self.p.n_drivers} x {self.p.cutout_d:.0f} mm cutout"))

        # Draw specs as a nice table
        col1_w = 55
        col2_w = pdf.w - pdf.l_margin - pdf.r_margin - col1_w
        for label, val in specs:
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(60, 60, 80)
            pdf.set_x(pdf.l_margin + 10)
            pdf.cell(col1_w, 6, label + ":", new_x="END")
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(30, 30, 50)
            pdf.cell(col2_w, 6, val, new_x="LMARGIN", new_y="NEXT")

        pdf.ln(10)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(120, 120, 140)
        pdf.cell(0, 5, "This document contains the complete design specification for the subwoofer enclosure.", align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.cell(0, 5, "All dimensions in millimetres unless otherwise noted.", align="C", new_x="LMARGIN", new_y="NEXT")

    def _specs_page(self, pdf):
        self._draw_header(pdf, "Design Specifications")
        self._draw_footer(pdf)

        # Material & Construction
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 7, "Material & Construction", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        mat_data = [
            ("Side / Top / Bottom Thickness", f"{self.p.t_side:.1f} mm"),
            ("Baffle Layer Thickness", f"{self.p.t_baffle_layer:.1f} mm"),
            ("Baffle Layers", f"{int(self.p.baffle_layers)}"),
            ("Total Baffle Thickness", f"{self.p.t_baffle_layer * max(1, int(self.p.baffle_layers)):.1f} mm"),
            ("Back Panel Thickness", f"{self.p.t_back:.1f} mm"),
            ("Construction Style", self.p.style.capitalize()),
        ]

        col1_w = 60
        col2_w = pdf.w - pdf.l_margin - pdf.r_margin - col1_w
        for i, (label, val) in enumerate(mat_data):
            fill = i % 2 == 0
            if fill:
                pdf.set_fill_color(245, 248, 255)
            else:
                pdf.set_fill_color(255, 255, 255)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(60, 60, 80)
            pdf.set_x(pdf.l_margin + 10)
            pdf.cell(col1_w, 6, label, border=1, fill=fill, new_x="END")
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(30, 30, 50)
            pdf.cell(col2_w, 6, val, border=1, fill=fill, new_x="LMARGIN", new_y="NEXT")

        pdf.ln(8)

        # Driver specifications
        if self.p.n_drivers > 0:
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(30, 30, 50)
            pdf.cell(0, 7, "Driver Specifications", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)

            drv_data = [
                ("Number of Drivers", f"{int(self.p.n_drivers)}"),
                ("Cutout Diameter", f"{self.p.cutout_d:.1f} mm"),
                ("Flange/Basket Diameter", f"{self.p.basket_d:.1f} mm"),
                ("Mounting Depth", f"{self.p.mount_depth:.1f} mm"),
                ("Displacement (each)", f"{self.p.driver_disp_l:.2f} L"),
                ("Total Displacement", f"{self.p.driver_disp_l * self.p.n_drivers:.2f} L"),
                ("X Offset", f"{self.p.driver_x_off:.1f} mm"),
                ("Y Offset", f"{self.p.driver_y_off:.1f} mm"),
            ]

            for i, (label, val) in enumerate(drv_data):
                fill = i % 2 == 0
                if fill:
                    pdf.set_fill_color(245, 248, 255)
                else:
                    pdf.set_fill_color(255, 255, 255)
                pdf.set_font("Helvetica", "", 9)
                pdf.set_text_color(60, 60, 80)
                pdf.set_x(pdf.l_margin + 10)
                pdf.cell(col1_w, 6, label, border=1, fill=fill, new_x="END")
                pdf.set_font("Helvetica", "B", 9)
                pdf.set_text_color(30, 30, 50)
                pdf.cell(col2_w, 6, val, border=1, fill=fill, new_x="LMARGIN", new_y="NEXT")

        pdf.ln(8)

        # Sheet & Cutting
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 7, "Sheet & Cutting Parameters", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        sheet_data = [
            ("Sheet Size", f"{self.p.sheet_w:.0f} x {self.p.sheet_h:.0f} mm"),
            ("Saw Kerf", f"{self.p.kerf:.1f} mm"),
            ("Edge Margin", f"{self.p.margin:.1f} mm"),
        ]

        for i, (label, val) in enumerate(sheet_data):
            fill = i % 2 == 0
            if fill:
                pdf.set_fill_color(245, 248, 255)
            else:
                pdf.set_fill_color(255, 255, 255)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(60, 60, 80)
            pdf.set_x(pdf.l_margin + 10)
            pdf.cell(col1_w, 6, label, border=1, fill=fill, new_x="END")
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(30, 30, 50)
            pdf.cell(col2_w, 6, val, border=1, fill=fill, new_x="LMARGIN", new_y="NEXT")

    def _orthographic_page(self, pdf):
        self._draw_header(pdf, "Orthographic Views")
        self._draw_footer(pdf)

        views = [
            ("Front View", "front", self.p.width, self.p.height),
            ("Side View", "side", self.p.depth, self.p.height),
            ("Top View", "top", self.p.width, self.p.depth),
        ]

        y_start = pdf.get_y()
        max_ph = 0

        for i, (title, view, w, h) in enumerate(views):
            if i > 0:
                pdf.set_y(y_start)
                pdf.set_x(pdf.l_margin + (i % 2) * (pdf.w - pdf.l_margin - pdf.r_margin) / 2 + 5)

            self._draw_view_box(pdf, title, view, w, h)
            ph = h * min(70 / w, 50 / h) * 0.9
            max_ph = max(max_ph, ph)

        pdf.set_y(y_start + max_ph + 20)

        # Isometric view description
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 7, "Isometric View", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(60, 60, 80)
        pdf.multi_cell(0, 5, "Use the 3D viewer in the application to rotate, zoom, and pan the isometric view. "
            "The orthographic views above show the principal dimensions. "
            "Internal cavity is shown as a dashed rectangle where applicable.")

    def _draw_view_box(self, pdf, title, view, w_mm, h_mm):
        # Calculate scale to fit in available space
        avail_w = (pdf.w - pdf.l_margin - pdf.r_margin) / 2 - 10
        avail_h = 70
        scale = min(avail_w / w_mm, avail_h / h_mm) * 0.95
        pw = w_mm * scale
        ph = h_mm * scale

        x = pdf.get_x()
        y = pdf.get_y()

        # Title
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(pw, 5, title, align="C", new_x="LMARGIN", new_y="NEXT")

        # Outer box
        pdf.set_draw_color(60, 60, 80)
        pdf.set_line_width(0.5)
        pdf.rect(x, y, pw, ph)

        # Internal cavity (dashed)
        # Use design cavity which has full 6-tuple: (cx0, cy0, cz0, cx1, cy1, cz1)
        cav = self.d.cavity
        cx0, cy0, cz0, cx1, cy1, cz1 = cav
        if view == "front":
            ic_w = (cx1 - cx0) * scale
            ic_h = (cy1 - cy0) * scale
            ix = x + (pw - ic_w) / 2
            iy = y + (ph - ic_h) / 2
        elif view == "side":
            ic_w = (cz1 - cz0) * scale
            ic_h = (cy1 - cy0) * scale
            ix = x + (pw - ic_w) / 2
            iy = y + (ph - ic_h) / 2
        else:  # top
            ic_w = (cx1 - cx0) * scale
            ic_h = (cz1 - cz0) * scale
            ix = x + (pw - ic_w) / 2
            iy = y + (ph - ic_h) / 2

        pdf.set_draw_color(74, 158, 255)
        pdf.set_line_width(0.4)
        # Draw dashed rectangle
        self._draw_dashed_rect(pdf, ix, iy, ic_w, ic_h)

        # Port slot indicator if applicable
        if self.p.port_on and self.d.slot_rect:
            slot = self.d.slot_rect
            if view == "front" and self.p.port_wall in ("bottom", "top"):
                sx = x + (slot[0] - cx0) * scale
                sw = (slot[2] - slot[0]) * scale
                sy = y + ph - (slot[1] - cy0) * scale - 3
                pdf.set_fill_color(100, 200, 100)
                pdf.set_draw_color(60, 150, 60)
                pdf.rect(sx, sy, sw, 3, style="FD")
            elif view == "side" and self.p.port_wall in ("bottom", "top"):
                sx = x + 5
                sw = pw - 10
                sy = y + ph - 3
                pdf.set_fill_color(100, 200, 100)
                pdf.set_draw_color(60, 150, 60)
                pdf.rect(sx, sy, sw, 3, style="FD")

        # Dimension lines
        pdf.set_font("Helvetica", "", 7)
        pdf.set_text_color(60, 60, 80)
        pdf.set_draw_color(100, 100, 120)
        pdf.set_line_width(0.2)

        # Horizontal dimension
        dim_y = y + ph + 4
        pdf.line(x, dim_y, x + pw, dim_y)
        pdf.line(x, dim_y - 1, x, dim_y + 2)
        pdf.line(x + pw, dim_y - 1, x + pw, dim_y + 2)
        pdf.set_xy(x, dim_y + 2)
        pdf.cell(pw, 4, f"{w_mm:.0f} mm", align="C")

        # Vertical dimension
        dim_x = x - 6
        pdf.line(dim_x, y, dim_x, y + ph)
        pdf.line(dim_x - 1, y, dim_x + 2, y)
        pdf.line(dim_x - 1, y + ph, dim_x + 2, y + ph)
        pdf.set_xy(dim_x - 18, y)
        pdf.cell(16, ph, f"{h_mm:.0f} mm", align="C")

        pdf.set_xy(x, y + ph + 10)

    def _draw_dashed_rect(self, pdf, x, y, w, h, dash=2, gap=2):
        """Draw a dashed rectangle"""
        cx, cy = x, y
        draw_on = True
        # Top
        while cx < x + w:
            nx = min(cx + (dash if draw_on else gap), x + w)
            if draw_on:
                pdf.line(cx, cy, nx, cy)
            cx = nx
            draw_on = not draw_on
        # Right
        while cy < y + h:
            ny = min(cy + (dash if draw_on else gap), y + h)
            if draw_on:
                pdf.line(cx, cy, cx, ny)
            cy = ny
            draw_on = not draw_on
        # Bottom
        while cx > x:
            nx = max(cx - (dash if draw_on else gap), x)
            if draw_on:
                pdf.line(cx, cy, nx, cy)
            cx = nx
            draw_on = not draw_on
        # Left
        while cy > y:
            ny = max(cy - (dash if draw_on else gap), y)
            if draw_on:
                pdf.line(cx, cy, cx, ny)
            cy = ny
            draw_on = not draw_on

    def _volume_table(self, pdf):
        self._draw_header(pdf, "Volume Breakdown")
        self._draw_footer(pdf)

        L = lambda x: x / LITRE

        headers = ["Component", "Volume (L)", "Volume (ft3)", "% of Gross"]
        widths = [85, 35, 35, 35]

        data = [
            ("Outside volume (total)", L(self.v["external"]), self.v["external"] / 28316846.6, "-"),
            ("Gross internal cavity", L(self.v["gross"]), self.v["gross"] / 28316846.6, "100.0%"),
        ]

        # Subtractions
        if self.v["port_air"] > 0:
            data.append(("  - Slot port air channel", -L(self.v["port_air"]), -self.v["port_air"] / 28316846.6, f"{100*self.v['port_air']/self.v['gross']:.1f}%"))
        if self.v["port_walls"] > 0:
            data.append(("  - Port walls (divider + cheeks)", -L(self.v["port_walls"]), -self.v["port_walls"] / 28316846.6, f"{100*self.v['port_walls']/self.v['gross']:.1f}%"))
        if self.v["braces"] > 0:
            data.append(("  - Braces", -L(self.v["braces"]), -self.v["braces"] / 28316846.6, f"{100*self.v['braces']/self.v['gross']:.1f}%"))
        if self.v["overlap"] > 0:
            data.append(("  - Overlap correction", -L(self.v["overlap"]), -self.v["overlap"] / 28316846.6, f"{100*self.v['overlap']/self.v['gross']:.1f}%"))
        if self.v["drivers"] > 0:
            data.append(("  - Driver displacement", -L(self.v["drivers"]), -self.v["drivers"] / 28316846.6, f"{100*self.v['drivers']/self.v['gross']:.1f}%"))

        data.append(("NET INTERNAL VOLUME", L(self.v["net"]), self.v["net"] / 28316846.6, f"{100*self.v['net']/self.v['gross']:.1f}%"))

        # Header
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(74, 158, 255)
        pdf.set_text_color(255, 255, 255)
        pdf.set_draw_color(74, 158, 255)
        for i, h in enumerate(headers):
            pdf.cell(widths[i], 7, h, border=1, align="C", fill=True)
        pdf.ln()

        # Data rows
        pdf.set_draw_color(200, 200, 220)
        for i, row in enumerate(data):
            is_net = i == len(data) - 1
            is_sub = row[0].startswith("  -")

            if is_net:
                pdf.set_font("Helvetica", "B", 9)
                pdf.set_fill_color(230, 245, 255)
                pdf.set_text_color(30, 30, 50)
                fill = True
            elif is_sub:
                pdf.set_font("Helvetica", "", 8)
                pdf.set_fill_color(255, 255, 255)
                pdf.set_text_color(80, 80, 100)
                fill = False
            else:
                pdf.set_font("Helvetica", "", 9)
                pdf.set_fill_color(245, 248, 255) if i % 2 == 0 else pdf.set_fill_color(255, 255, 255)
                pdf.set_text_color(30, 30, 50)
                fill = True

            for j, val in enumerate(row):
                align = "L" if j == 0 else "C"
                if isinstance(val, float):
                    if val < 0:
                        display = f"-{abs(val):.2f}"
                    else:
                        display = f"{val:.2f}"
                else:
                    display = str(val)
                pdf.cell(widths[j], 6, display, border=1, align=align, fill=fill)
            pdf.ln()

        # Summary note
        pdf.ln(4)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(100, 100, 120)
        pdf.multi_cell(0, 4, "Note: All volumes calculated using exact union of overlapping parts. "
            "Negative values indicate volume subtracted from gross cavity. "
            "NET volume = Gross cavity - all internal obstructions + overlap correction.")

    def _port_tuning_page(self, pdf):
        self._draw_header(pdf, "Port Tuning Analysis")
        self._draw_footer(pdf)

        shape = getattr(self.p, "port_shape", "straight")
        turn = getattr(self.p, "port_turn", "left")

        # Port geometry
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 7, "Port Geometry", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        geo_data = [
            ("Port Shape", shape.capitalize() + (" (L-shape, 45 deg corners)" if shape == "L" else " (straight)")),
            ("Port Wall", self.p.port_wall.capitalize()),
            ("Turn Direction", turn.capitalize()) if shape == "L" else None,
            ("Slot Opening (W x H)", f"{self.t['pw']:.0f} x {self.p.port_h:.0f} mm"),
            ("Slot Area", f"{self.t['S']/100:.1f} cm2"),
            ("Port Wall Thickness", f"{self.p.port_t:.0f} mm"),
            ("Segment 1 Length", f"{self.p.port_len:.1f} mm"),
            ("Segment 2 Length", f"{getattr(self.p, 'port_len2', 0):.1f} mm") if shape == "L" else None,
            ("Total Geometric Length", f"{self.t['L_geo']:.1f} mm"),
            ("Baffle Thickness Counted", "Yes" if self.p.port_through_baffle else "No"),
            ("End Correction Factor", f"{self.p.end_k:.2f} x radius"),
        ]

        col1_w = 60
        col2_w = pdf.w - pdf.l_margin - pdf.r_margin - col1_w
        for label, val in geo_data:
            if val is None:
                continue
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(60, 60, 80)
            pdf.set_x(pdf.l_margin + 10)
            pdf.cell(col1_w, 6, label + ":", new_x="END")
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(30, 30, 50)
            pdf.cell(col2_w, 6, val, new_x="LMARGIN", new_y="NEXT")

        pdf.ln(6)

        # Tuning results
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 7, "Tuning Results", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        tune_data = [
            ("Target Tuning Frequency", f"{self.p.tune_hz:.1f} Hz"),
            ("Achieved Tuning Frequency", f"{self.t['fb']:.1f} Hz"),
            ("Frequency Error", f"{abs(self.t['fb'] - self.p.tune_hz):.1f} Hz"),
            ("Required Port Length (inside)", f"{self.t['req_inside']:.1f} mm"),
            ("Port Velocity @ Xmax", f"{self._calc_port_velocity():.1f} m/s" if self._calc_port_velocity() > 0 else "N/A"),
        ]

        for label, val in tune_data:
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(60, 60, 80)
            pdf.set_x(pdf.l_margin + 10)
            pdf.cell(col1_w, 6, label + ":", new_x="END")
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(30, 30, 50)
            pdf.cell(col2_w, 6, val, new_x="LMARGIN", new_y="NEXT")

        pdf.ln(6)

        # Notes
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 7, "Notes", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        notes = [
            "The geometric port length includes the straight segments and 45-degree corner miters.",
            "For L-ports, each 45-degree corner adds approximately 0.5-0.7 x port height to effective length.",
            "End correction accounts for the radiation mass at the port mouth (flanged + free end).",
            "If auto-length is enabled, the port length is solved iteratively to match the target frequency.",
            "Port velocity should ideally stay below 17 m/s (10% of speed of sound) to avoid chuffing.",
        ]

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(60, 60, 80)
        for note in notes:
            pdf.set_x(pdf.l_margin + 10)
            pdf.cell(4, 4, "-", new_x="END")
            pdf.multi_cell(col1_w + col2_w - 4, 4, note)
            pdf.ln(1)

    def _calc_port_velocity(self):
        """Estimate port velocity at driver Xmax"""
        try:
            if not self.p.port_on or not hasattr(self.d, 'drivers') or not self.d.drivers:
                return 0
            Sd = math.pi * (self.p.cutout_d / 2) ** 2 * 1e-6  # m2
            # Estimate Xmax from mount_depth (rough approximation)
            xmax = max(1, self.p.mount_depth - 20) * 1e-3  # m
            fs = self.p.tune_hz
            Vd = Sd * xmax  # m3
            Umax = 2 * math.pi * fs * Vd  # m3/s
            Sp = self.t['S'] * 1e-6  # m2
            v = Umax / Sp  # m/s
            return v
        except Exception:
            return 0

    def _cutlist_page(self, pdf):
        self._draw_header(pdf, "Cut List")
        self._draw_footer(pdf)

        parts = make_parts(self.d)

        headers = ["Part", "Qty", "Width (mm)", "Height (mm)", "Thickness (mm)", "Notes"]
        widths = [48, 12, 28, 28, 28, 46]

        # Header
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(74, 158, 255)
        pdf.set_text_color(255, 255, 255)
        pdf.set_draw_color(74, 158, 255)
        for i, h in enumerate(headers):
            pdf.cell(widths[i], 6, h, border=1, align="C", fill=True)
        pdf.ln()

        # Data rows
        pdf.set_draw_color(200, 200, 220)
        for i, q in enumerate(parts):
            fill = i % 2 == 0
            if fill:
                pdf.set_fill_color(245, 248, 255)
            else:
                pdf.set_fill_color(255, 255, 255)
            pdf.set_font("Helvetica", "", 7.5)
            pdf.set_text_color(30, 30, 50)

            row = [
                q["name"][:26],
                str(q["qty"]),
                f"{q['w']:.1f}",
                f"{q['h']:.1f}",
                f"{q['t']:.1f}",
                q["note"][:38]
            ]
            for j, val in enumerate(row):
                align = "L" if j in (0, 5) else "C"
                pdf.cell(widths[j], 5.5, val, border=1, align=align, fill=fill)
            pdf.ln()

            # Cutouts
            for c in q["cutouts"]:
                pdf.set_font("Helvetica", "I", 6.5)
                pdf.set_text_color(100, 100, 120)
                if c["type"] == "circle":
                    cut = f"    - {c['label']}: dia {c['d']:.1f} mm @ ({c['cx']:.1f}, {c['cy']:.1f})"
                else:
                    cut = f"    - {c['label']}: {c['w']:.1f}x{c['h']:.1f} mm @ ({c['x']:.1f}, {c['y']:.1f})"
                pdf.cell(sum(widths), 4.5, cut, new_x="LMARGIN", new_y="NEXT")

        pdf.ln(3)
        total_area = sum(q["w"] * q["h"] * q["qty"] for q in parts) / 1e6
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(30, 30, 50)
        pdf.cell(0, 6, f"Total Panel Area: {total_area:.3f} m2  ({total_area * 10.764:.2f} ft2)", new_x="LMARGIN", new_y="NEXT")

    def _sheet_layout_page(self, pdf):
        self._draw_header(pdf, "Sheet Layout (Optimized Nesting)")
        self._draw_footer(pdf)

        parts = make_parts(self.d)
        sheets = nest(parts, self.p.sheet_w, self.p.sheet_h, self.p.kerf, self.p.margin)

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(60, 60, 80)
        pdf.cell(0, 5, f"Sheet size: {self.p.sheet_w:.0f} x {self.p.sheet_h:.0f} mm  |  Kerf: {self.p.kerf:.1f} mm  |  Margin: {self.p.margin:.1f} mm", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

        for i, sh in enumerate(sheets):
            # Check if we need a new page
            if pdf.get_y() > pdf.h - 60:
                pdf.add_page()
                self._draw_footer(pdf)

            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(30, 30, 50)
            pdf.cell(0, 7, f"Sheet {i+1}: {sh['w']:.0f} x {sh['h']:.0f} mm  ({sh['used']*100:.0f}% utilized)", new_x="LMARGIN", new_y="NEXT")

            if sh["oversize"]:
                pdf.set_font("Helvetica", "B", 9)
                pdf.set_text_color(200, 60, 60)
                pdf.cell(0, 5, "  WARNING: Contains oversize parts - manual layout required!", new_x="LMARGIN", new_y="NEXT")

            pdf.ln(2)

            # Draw sheet outline and parts
            scale = min(170 / sh["w"], 75 / sh["h"]) * 0.9
            x0 = pdf.l_margin + 10
            y0 = pdf.get_y() + 5

            # Sheet outline
            pdf.set_draw_color(60, 60, 80)
            pdf.set_line_width(0.5)
            pdf.rect(x0, y0, sh["w"] * scale, sh["h"] * scale)

            # Grid lines (subtle)
            pdf.set_draw_color(220, 220, 230)
            pdf.set_line_width(0.1)
            grid_step = 100  # mm
            for gx in range(0, int(sh["w"]) + 1, grid_step):
                if gx > 0:
                    pdf.line(x0 + gx * scale, y0, x0 + gx * scale, y0 + sh["h"] * scale)
            for gy in range(0, int(sh["h"]) + 1, grid_step):
                if gy > 0:
                    pdf.line(x0, y0 + gy * scale, x0 + sh["w"] * scale, y0 + gy * scale)

            # Parts
            pdf.set_draw_color(34, 34, 34)
            pdf.set_line_width(0.2)
            for it in sh["items"]:
                ix = x0 + it["x"] * scale
                iy = y0 + it["y"] * scale
                iw = it["pw"] * scale
                ih = it["ph"] * scale

                # Part fill
                pdf.set_fill_color(232, 201, 154)
                pdf.rect(ix, iy, iw, ih, style="FD")

                # Part label
                if iw > 12 and ih > 6:
                    pdf.set_font("Helvetica", "", max(5, min(7, ih / 2.5)))
                    pdf.set_text_color(34, 34, 34)
                    pdf.set_xy(ix + 1, iy + 1)
                    pdf.cell(iw - 2, ih - 2, it["label"][:18], align="C")

            pdf.set_y(y0 + sh["h"] * scale + 8)

        pdf.ln(5)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(100, 100, 120)
        pdf.multi_cell(0, 4, "Nesting performed using shelf-packing algorithm. Parts are arranged to minimize "
            "sheet count and waste. Verify all dimensions before cutting. "
            "Add appropriate allowances for saw kerf and edge margin as specified above.")


def get_app_data_dir():
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
    elif system == "Darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    path = Path(base) / PROJECT_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    (path / "projects").mkdir(exist_ok=True)
    (path / "previews").mkdir(exist_ok=True)
    return path

def get_documents_dir():
    system = platform.system()
    if system == "Windows":
        return Path(os.environ.get("USERPROFILE", "~")) / "Documents" / PROJECT_DIR_NAME
    elif system == "Darwin":
        return Path.home() / "Documents" / PROJECT_DIR_NAME
    else:
        return Path.home() / "Documents" / PROJECT_DIR_NAME


class Tooltip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_window = None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)
        widget.bind("<ButtonPress>", self.hide)

    def show(self, event=None):
        if self.tip_window or not self.text:
            return
        x, y, _, _ = self.widget.bbox("insert") if hasattr(self.widget, "bbox") else (0, 0, 0, 0)
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 20
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(tw, text=self.text, justify="left", background="#ffffe0", relief="solid", borderwidth=1,
                         font=("Arial", 9), wraplength=300, padx=6, pady=4)
        label.pack()

    def hide(self, event=None):
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None


class ClickEdit(ttk.Frame):
    def __init__(self, parent, variable, step=1.0, decimals=2, min_val=None, max_val=None, tooltip="", **kw):
        super().__init__(parent, **kw)
        self.var = variable
        self.step = step
        self.decimals = decimals
        self.min_val = min_val
        self.max_val = max_val
        self.tooltip_text = tooltip
        self._editing = False

        self.label = ttk.Label(self, text="", font=("Arial", 10), cursor="hand2")
        self.label.pack(side="left", padx=(0, 4))
        self.label.bind("<Button-1>", self._start_edit)
        self.label.bind("<Enter>", lambda e: self.label.config(foreground="#0066cc"))
        self.label.bind("<Leave>", lambda e: self.label.config(foreground="black"))

        self.btn_up = ttk.Button(self, text="▲", width=2, command=self._inc)
        self.btn_up.pack(side="left", padx=(0, 1))
        self.btn_down = ttk.Button(self, text="▼", width=2, command=self._dec)
        self.btn_down.pack(side="left")

        self.entry = None
        self._update_display()
        if tooltip:
            Tooltip(self.label, tooltip)
            Tooltip(self.btn_up, tooltip)
            Tooltip(self.btn_down, tooltip)

    def _update_display(self):
        try:
            val = float(self.var.get())
            fmt = f"{{:.{self.decimals}f}}".format(val).rstrip("0").rstrip(".")
        except Exception:
            fmt = str(self.var.get())
        self.label.config(text=fmt)

    def _start_edit(self, event):
        if self._editing:
            return
        self._editing = True
        self.label.pack_forget()
        self.btn_up.pack_forget()
        self.btn_down.pack_forget()
        self.entry = ttk.Entry(self, width=10, justify="right", font=("Arial", 10))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.insert(0, self.var.get())
        self.entry.select_range(0, "end")
        self.entry.focus_set()
        self.entry.bind("<Return>", self._commit)
        self.entry.bind("<FocusOut>", self._commit)
        self.entry.bind("<Escape>", self._cancel)
        self.entry.bind("<Up>", lambda e: self._inc_entry())
        self.entry.bind("<Down>", lambda e: self._dec_entry())

    def _inc_entry(self):
        try:
            val = float(self.entry.get()) + self.step
            if self.max_val is not None:
                val = min(val, self.max_val)
            self.entry.delete(0, "end")
            self.entry.insert(0, f"{val:.{self.decimals}f}".rstrip("0").rstrip("."))
        except Exception:
            pass

    def _dec_entry(self):
        try:
            val = float(self.entry.get()) - self.step
            if self.min_val is not None:
                val = max(val, self.min_val)
            self.entry.delete(0, "end")
            self.entry.insert(0, f"{val:.{self.decimals}f}".rstrip("0").rstrip("."))
        except Exception:
            pass

    def _inc(self):
        try:
            val = float(self.var.get()) + self.step
            if self.max_val is not None:
                val = min(val, self.max_val)
            self.var.set(f"{val:.{self.decimals}f}".rstrip("0").rstrip("."))
            self._update_display()
        except Exception:
            pass

    def _dec(self):
        try:
            val = float(self.var.get()) - self.step
            if self.min_val is not None:
                val = max(val, self.min_val)
            self.var.set(f"{val:.{self.decimals}f}".rstrip("0").rstrip("."))
            self._update_display()
        except Exception:
            pass

    def _commit(self, event=None):
        if not self._editing or not self.entry:
            return
        try:
            val = float(self.entry.get().replace(",", "."))
            if self.min_val is not None:
                val = max(val, self.min_val)
            if self.max_val is not None:
                val = min(val, self.max_val)
            self.var.set(f"{val:.{self.decimals}f}".rstrip("0").rstrip("."))
        except Exception:
            pass
        self._finish_edit()

    def _cancel(self, event=None):
        self._finish_edit()

    def _finish_edit(self):
        if self.entry:
            self.entry.destroy()
            self.entry = None
        self._editing = False
        self.label.pack(side="left", padx=(0, 4))
        self.btn_up.pack(side="left", padx=(0, 1))
        self.btn_down.pack(side="left")
        self._update_display()

    def set_state(self, enabled):
        state = "normal" if enabled else "disabled"
        self.label.config(state=state)
        self.btn_up.config(state=state)
        self.btn_down.config(state=state)
        if self.entry:
            self.entry.config(state=state)


# ----------------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------------
@dataclass
class Params:
    # outside size (mm)
    width: float = 600.0
    height: float = 420.0
    depth: float = 400.0
    style: str = "inset"
    # material (mm)
    t_side: float = 18.0
    t_baffle_layer: float = 18.0
    baffle_layers: int = 1
    t_back: float = 18.0
    # drivers
    n_drivers: int = 1
    cutout_d: float = 280.0
    basket_d: float = 315.0
    mount_depth: float = 150.0
    driver_disp_l: float = 1.5
    driver_x_off: float = 0.0
    driver_y_off: float = 0.0
    # slot port
    port_on: bool = True
    port_shape: str = "straight"    # straight | L
    port_wall: str = "bottom"       # bottom / top / left / right
    port_corner: str = "45 both"    # L-port corner: square | 45 outer | 45 both
    port_turn: str = "left"         # for L-port: left / right (turn direction from baffle)
    port_h: float = 45.0
    port_full: bool = False
    port_w: float = 200.0
    port_off: float = 182.0
    port_t: float = 18.0
    port_len: float = 250.0         # first segment length (from baffle)
    port_len2: float = 200.0        # second segment length (after corner)
    port_auto: bool = True
    tune_hz: float = 32.0
    end_k: float = 1.46
    port_through_baffle: bool = True
    # bracing
    brace_n: int = 0
    brace_a: float = 20.0
    brace_b: float = 40.0
    brace_axis: str = "x"
    brace_pos: float = 0.5
    # solver
    target_l: float = 75.0
    solve_axis: str = "depth"
    # sheet / export
    sheet_w: float = 2440.0
    sheet_h: float = 1220.0
    kerf: float = 3.0
    margin: float = 5.0


def params_to_dict(p):
    return {f.name: getattr(p, f.name) for f in fields(p)}


def params_from_dict(d):
    base = Params()
    for f in fields(base):
        if f.name in d:
            try:
                setattr(base, f.name, type(getattr(base, f.name))(d[f.name]))
            except Exception:
                pass
    return base


# ----------------------------------------------------------------------------
# Box maths
# ----------------------------------------------------------------------------
def box_vol(b):
    return max(0.0, b[3] - b[0]) * max(0.0, b[4] - b[1]) * max(0.0, b[5] - b[2])


def clip_box(b, c):
    return (max(b[0], c[0]), max(b[1], c[1]), max(b[2], c[2]),
            min(b[3], c[3]), min(b[4], c[4]), min(b[5], c[5]))


def boxes_overlap(a, b):
    return (min(a[3], b[3]) - max(a[0], b[0]) > 1e-9 and
            min(a[4], b[4]) - max(a[1], b[1]) > 1e-9 and
            min(a[5], b[5]) - max(a[2], b[2]) > 1e-9)


def union_volume(boxes):
    """Exact volume of the union of axis aligned boxes (mm^3)."""
    boxes = [b for b in boxes if box_vol(b) > 0]
    if not boxes:
        return 0.0
    disjoint = True
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if boxes_overlap(boxes[i], boxes[j]):
                disjoint = False
                break
        if not disjoint:
            break
    if disjoint:
        return sum(box_vol(b) for b in boxes)
    xs = sorted({v for b in boxes for v in (b[0], b[3])})
    ys = sorted({v for b in boxes for v in (b[1], b[4])})
    zs = sorted({v for b in boxes for v in (b[2], b[5])})
    total = 0.0
    for i in range(len(xs) - 1):
        xm = (xs[i] + xs[i + 1]) / 2
        bx = [b for b in boxes if b[0] <= xm < b[3]]
        if not bx:
            continue
        for j in range(len(ys) - 1):
            ym = (ys[j] + ys[j + 1]) / 2
            by = [b for b in bx if b[1] <= ym < b[4]]
            if not by:
                continue
            for k in range(len(zs) - 1):
                zm = (zs[k] + zs[k + 1]) / 2
                if any(b[2] <= zm < b[5] for b in by):
                    total += (xs[i + 1] - xs[i]) * (ys[j + 1] - ys[j]) * (zs[k + 1] - zs[k])
    return total


# ----------------------------------------------------------------------------
# Design model
# ----------------------------------------------------------------------------
class DesignError(Exception):
    pass


@dataclass
class Item:
    name: str
    kind: str                 # panel | port | air | brace | driver
    group: str                # top bottom left right front back port brace driver
    box: tuple                # x0,y0,z0,x1,y1,z1   (x width, y height, z depth; front baffle at z=0)
    explode: tuple = (0, 0, 0)
    displaces: bool = False
    shape: str = "box"        # box | cyl (cylinder along z, box = bounding box)
    faces: tuple = None       # ready made (normal, verts) faces, used for the 45 degree wedge


@dataclass
class Design:
    p: Params
    items: list
    cavity: tuple
    tb: float
    drivers: list             # [(cx, cy)] world coordinates on the baffle
    slot_rect: tuple          # (x0, y0, x1, y1) or None
    vol: dict
    tune: dict
    warnings: list
    parts_geom: dict = field(default_factory=dict)


def _poly_prism(poly, P, s0, s1):
    """Extrude a flat outline (u, v) from s0 to s1. P(u, v, s) gives the world point."""
    pts = []
    for q in poly:
        if not pts or abs(q[0] - pts[-1][0]) + abs(q[1] - pts[-1][1]) > 1e-9:
            pts.append(q)
    if abs(pts[0][0] - pts[-1][0]) + abs(pts[0][1] - pts[-1][1]) < 1e-9:
        pts.pop()
    n = len(pts)
    if sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) < 0:
        pts.reverse()

    def unit(a, b):
        d = [b[k] - a[k] for k in range(3)]
        ln = math.sqrt(sum(x * x for x in d)) or 1.0
        return tuple(x / ln for x in d)

    out = []
    for i in range(n):
        (u0, v0), (u1, v1) = pts[i], pts[(i + 1) % n]
        nu, nv = v1 - v0, -(u1 - u0)
        ln = math.hypot(nu, nv) or 1.0
        mu, mv = (u0 + u1) / 2, (v0 + v1) / 2
        out.append((unit(P(mu, mv, s0), P(mu + nu / ln, mv + nv / ln, s0)),
                    [P(u0, v0, s0), P(u1, v1, s0), P(u1, v1, s1), P(u0, v0, s1)]))
    ds = unit(P(pts[0][0], pts[0][1], s0), P(pts[0][0], pts[0][1], s1))
    out.append((tuple(-x for x in ds), [P(u, v, s0) for u, v in pts]))
    out.append((ds, [P(u, v, s1) for u, v in pts]))
    return out


def _port_geometry(p, cav, tb):
    """Return port geometry for straight or multi-fold L-port.
    Returns dict with keys: air_boxes, div_boxes, cheek_boxes, slot_rect, span, pw, off, div_span, turn_pts, segments, wall, turn, shape, total_L"""
    cx0, cy0, cz0, cx1, cy1, cz1 = cav
    wall = p.port_wall
    shape = getattr(p, "port_shape", "straight")
    turn = getattr(p, "port_turn", "left")
    span = (cx1 - cx0) if wall in ("bottom", "top") else (cy1 - cy0)
    if p.port_full:
        pw, off = span, 0.0
    else:
        pw = max(1.0, min(p.port_w, span))
        off = max(0.0, min(p.port_off, span - pw))
    ph, pt = p.port_h, p.port_t

    def lb(s0, s1, g0, g1, z0_, z1_):
        if wall == "bottom":
            return (cx0 + s0, cy0 + g0, z0_, cx0 + s1, cy0 + g1, z1_)
        if wall == "top":
            return (cx0 + s0, cy1 - g1, z0_, cx0 + s1, cy1 - g0, z1_)
        if wall == "left":
            return (cx0 + g0, cy0 + s0, z0_, cx0 + g1, cy0 + s1, z1_)
        return (cx1 - g1, cy0 + s0, z0_, cx1 - g0, cy0 + s1, z1_)

    def wall_normal():
        if wall == "bottom":
            return (0, 1, 0)
        if wall == "top":
            return (0, -1, 0)
        if wall == "left":
            return (1, 0, 0)
        return (-1, 0, 0)

    left_cheek = off > EPS
    right_cheek = off + pw < span - EPS
    div_s0 = off - (pt if left_cheek else 0)
    div_s1 = off + pw + (pt if right_cheek else 0)

    def norm(box):
        """Normalize box coordinates so x0<=x1, y0<=y1, z0<=z1"""
        x0, y0, z0, x1, y1, z1 = box
        return (min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1))

    air_boxes = []
    div_boxes = []
    cheek_boxes = []
    end_boxes = []
    wedge_faces = None
    wedge_box = None
    vis_air = vis_div = vis_cheek = None
    a45 = b45 = 0.0
    segments = []  # list of (type, start_pos, end_pos, direction, z0, z1)

    if shape == "straight":
        L1 = max(0.0, p.port_len)
        L2 = 0.0
        z0, z1 = cz0, cz0 + L1
        air_boxes.append(norm(lb(off, off + pw, 0, ph, z0, z1)))
        div_boxes.append(norm(lb(div_s0, div_s1, ph, ph + pt, z0, z1)))
        if left_cheek:
            cheek_boxes.append(norm(lb(off - pt, off, 0, ph, z0, z1)))
        if right_cheek:
            cheek_boxes.append(norm(lb(off + pw, off + pw + pt, 0, ph, z0, z1)))
        slot_rect = (air_boxes[0][0], air_boxes[0][1], air_boxes[0][3], air_boxes[0][4])
        segments.append(("straight", 0, L1, "z", z0, z1))
        total_L = L1
    else:
        # L port: leg 1 runs back along the wall, leg 2 turns into the box (away from the wall).
        # The turn happens in the depth / wall-normal plane, the slot width stays along the wall.
        depth = cz1 - cz0
        h, t = ph, pt
        len1 = max(h + t + 1.0, min(p.port_len, depth))
        len2 = max(h + t + 1.0, getattr(p, "port_len2", 0.0))
        to_back = len1 >= depth - 0.5
        corner = getattr(p, "port_corner", "45 both")
        k45 = 2 - math.sqrt(2)
        if corner == "square":
            a45 = b45 = 0.0
        elif corner == "45 outer":
            a45, b45 = k45 * h, 0.0
        else:
            b45 = min(t, 0.5 * h)          # inside corner of the divider
            a45 = b45 + k45 * h            # outside wedge, keeps the channel width constant
        a45 = min(a45, len1 - 1.0, len2 - 1.0)
        zb = cz0
        sides = []
        if left_cheek:
            sides.append((off - pt, off))
        if right_cheek:
            sides.append((off + pw, off + pw + pt))
        air_boxes.append(norm(lb(off, off + pw, 0, h, zb, zb + len1)))
        air_boxes.append(norm(lb(off, off + pw, h, len2, zb + len1 - h, zb + len1)))
        div_boxes.append(norm(lb(div_s0, div_s1, h, h + t, zb, zb + len1 - h)))
        div_boxes.append(norm(lb(div_s0, div_s1, h + t, len2, zb + len1 - h - t, zb + len1 - h)))
        for sa, sb in sides:
            cheek_boxes.append(norm(lb(sa, sb, 0, h, zb, zb + len1)))
            cheek_boxes.append(norm(lb(sa, sb, h, len2, zb + len1 - h, zb + len1)))
        if not to_back:
            end_boxes.append(norm(lb(div_s0, div_s1, 0, len2, zb + len1, zb + len1 + t)))

        def P(u, v, sv):
            return lb(sv, sv, v, v, zb + u, zb + u)[:3]

        inner = [(len1 - h, h + b45), (len1 - h - b45, h)] if b45 > 0 else [(len1 - h, h)]
        air_poly = [(0, 0)] + ([(len1 - a45, 0), (len1, a45)] if a45 > 0 else [(len1, 0)]) + [(len1, len2), (len1 - h, len2)] + inner + [(0, h)]
        div_poly = [(0, h), (len1 - h - b45, h), (len1 - h, h + b45), (len1 - h, len2), (len1 - h - t, len2),
                    (len1 - h - t, h + t), (0, h + t)]
        cheek_poly = [(0, 0), (len1, 0), (len1, len2), (len1 - h, len2)] + inner + [(0, h)]
        vis_air = [_poly_prism(air_poly, P, off, off + pw), "hidden"]
        vis_div = [_poly_prism(div_poly, P, div_s0, div_s1), "hidden"]
        vis_cheek = []
        for sa, sb in sides:
            vis_cheek += [_poly_prism(cheek_poly, P, sa, sb), "hidden"]
        if a45 > 0:
            wedge_faces = _poly_prism([(len1 - a45, 0), (len1, 0), (len1, a45)], P, off, off + pw)
            wedge_box = norm(lb(off, off + pw, 0, a45, zb + len1 - a45, zb + len1))
        corner_cut = (1 - math.sqrt(2) / 2) * h if corner != "square" else 0.0
        total_L = (len1 - h / 2) + (len2 - h / 2) - corner_cut
        L1, L2 = len1, len2
        slot_rect = (air_boxes[0][0], air_boxes[0][1], air_boxes[0][3], air_boxes[0][4])
        segments.append(("straight", off, off + pw, "z", zb, zb + len1))

    return dict(
        air_boxes=air_boxes,
        div_boxes=div_boxes,
        cheek_boxes=cheek_boxes,
        slot_rect=slot_rect,
        span=span,
        pw=pw,
        off=off,
        div_span=(div_s0, div_s1),
        end_boxes=end_boxes,
        wedge_faces=wedge_faces,
        wedge_box=wedge_box,
        vis_air=vis_air, vis_div=vis_div, vis_cheek=vis_cheek,
        a45=a45, b45=b45,
        segments=segments,
        L1=L1,
        L2=L2,
        total_L=total_L,
        wall=wall,
        turn=turn,
        shape=shape,
    )


def tuning_freq(S_mm2, L_geo_mm, Vb_mm3, k):
    S = S_mm2 * 1e-6
    a = math.sqrt(S / math.pi)
    L = L_geo_mm * 1e-3 + k * a
    V = Vb_mm3 * 1e-9
    if V <= 0 or L <= 0 or S <= 0:
        return 0.0
    return C_AIR / (2 * math.pi) * math.sqrt(S / (V * L))


def length_for_tuning(S_mm2, fb, Vb_mm3, k):
    """Geometric port length (mm, incl. baffle if counted) that gives tuning fb."""
    S = S_mm2 * 1e-6
    a = math.sqrt(S / math.pi)
    V = Vb_mm3 * 1e-9
    if V <= 0 or fb <= 0:
        return 0.0
    leff = S * C_AIR ** 2 / (4 * math.pi ** 2 * fb ** 2 * V)
    return (leff - k * a) * 1000.0


def _attach(item, vis, i):
    # L port parts are measured as boxes but drawn from their real outline
    if not vis or i >= len(vis):
        return
    if vis[i] == "hidden":
        item.shape = "hidden"
    else:
        item.faces, item.shape = vis[i], "faces"


def build(p):
    """Build the full design for the parameters exactly as given (port_len used as is)."""
    W, H, D = float(p.width), float(p.height), float(p.depth)
    ts, tk_, nl = float(p.t_side), float(p.t_back), max(1, int(p.baffle_layers))
    tb = float(p.t_baffle_layer) * nl
    if min(W, H, D) <= 0 or min(ts, tk_, tb) <= 0:
        raise DesignError("Sizes and thicknesses must be positive.")
    cav = (ts, ts, tb, W - ts, H - ts, D - tk_)
    if cav[3] - cav[0] < 5 or cav[4] - cav[1] < 5 or cav[5] - cav[2] < 5:
        raise DesignError("The panels are thicker than the box - no internal space left.")
    cx0, cy0, cz0, cx1, cy1, cz1 = cav
    warn = []
    items = []

    # --- structural panels
    if p.style == "capped":
        pan = [("Bottom", "bottom", (0, 0, tb, W, ts, D - tk_), (0, -1, 0)),
               ("Top", "top", (0, H - ts, tb, W, H, D - tk_), (0, 1, 0)),
               ("Left side", "left", (0, ts, tb, ts, H - ts, D - tk_), (-1, 0, 0)),
               ("Right side", "right", (W - ts, ts, tb, W, H - ts, D - tk_), (1, 0, 0)),
               ("Front baffle", "front", (0, 0, 0, W, H, tb), (0, 0, -1)),
               ("Back", "back", (0, 0, D - tk_, W, H, D), (0, 0, 1))]
    else:
        pan = [("Bottom", "bottom", (0, 0, 0, W, ts, D), (0, -1, 0)),
               ("Top", "top", (0, H - ts, 0, W, H, D), (0, 1, 0)),
               ("Left side", "left", (0, ts, 0, ts, H - ts, D), (-1, 0, 0)),
               ("Right side", "right", (W - ts, ts, 0, W, H - ts, D), (1, 0, 0)),
               ("Front baffle", "front", (ts, ts, 0, W - ts, H - ts, tb), (0, 0, -1)),
               ("Back", "back", (ts, ts, D - tk_, W - ts, H - ts, D), (0, 0, 1))]
    for name, grp, box, ex in pan:
        items.append(Item(name, "panel", grp, box, ex))

    # --- slot port
    slot_rect = None
    tune = {"fb": 0.0, "S": 0.0, "L_geo": 0.0, "req_inside": 0.0}
    disp_boxes = []
    pg = {}
    fx0, fy0, fx1, fy1 = cx0, cy0, cx1, cy1
    if p.port_on:
        if p.port_h <= 0 or p.port_t <= 0:
            raise DesignError("Port height and port wall thickness must be positive.")
        pg = _port_geometry(p, cav, tb)
        ext = (cy1 - cy0) if p.port_wall in ("bottom", "top") else (cx1 - cx0)
        if p.port_h + p.port_t >= ext - 20:
            warn.append("The slot (opening + divider) leaves almost no room for the driver.")

        def wall_explode(w):
            # port parts move outwards with the wall they sit on, half as far as the panel itself
            return {"bottom": (0, -0.5, 0), "top": (0, 0.5, 0), "left": (-0.5, 0, 0), "right": (0.5, 0, 0)}[w]

        base_exd = wall_explode(p.port_wall)
        shape = pg["shape"]
        wall = pg["wall"]

        # Air boxes - all explode along wall normal except corners which explode up
        for i, air_box in enumerate(pg["air_boxes"]):
            seg_type = pg["segments"][i][0] if i < len(pg["segments"]) else "straight"
            if seg_type == "corner":
                exd = (0, 0, 1)  # corners explode upward
            else:
                exd = base_exd
            name = "Port air channel" if i == 0 else ("Port air corner" if seg_type == "corner" else f"Port air channel {i+1}")
            it_ = Item(name, "air", "port", air_box, exd, True)
            _attach(it_, pg["vis_air"], i)
            items.append(it_)

        # Divider boxes
        for i, div_box in enumerate(pg["div_boxes"]):
            seg_type = pg["segments"][i][0] if i < len(pg["segments"]) else "straight"
            if seg_type == "corner":
                exd = (0, 0, 1)
            else:
                exd = base_exd
            name = "Port divider" if i == 0 else ("Port corner divider" if seg_type == "corner" else f"Port divider {i+1}")
            it_ = Item(name, "port", "port", div_box, exd, True)
            _attach(it_, pg["vis_div"], i)
            items.append(it_)

        # Cheek boxes
        cheek_idx = 0
        for i, cheek_box in enumerate(pg["cheek_boxes"]):
            # Cheeks follow their parent segment
            seg_idx = min(i // 2, len(pg["segments"]) - 1) if pg["segments"] else 0
            seg_type = pg["segments"][seg_idx][0] if seg_idx < len(pg["segments"]) else "straight"
            if seg_type == "corner":
                exd = (0, 0, 1)
            else:
                exd = base_exd
            it_ = Item("Port cheek %d" % (cheek_idx + 1), "port", "port", cheek_box, exd, True)
            _attach(it_, pg["vis_cheek"], i)
            items.append(it_)
            cheek_idx += 1

        for eb in pg["end_boxes"]:
            items.append(Item("Port end wall", "port", "port", eb, base_exd, True))
        if pg["wedge_faces"]:
            items.append(Item("Port 45 deg wedge", "port", "port", pg["wedge_box"], base_exd, False, "faces", pg["wedge_faces"]))
        slot_rect = pg["slot_rect"]
        S = pg["pw"] * p.port_h
        L_geo = pg["total_L"] + (tb if p.port_through_baffle else 0.0)
        tune["S"], tune["L_geo"], tune["pw"] = S, L_geo, pg["pw"]
        pg = dict(pg, ncheeks=len(pg["cheek_boxes"]))

        max_depth = cz1 - cz0
        if shape == "L":
            ext_n = (cx1 - cx0) if wall in ("left", "right") else (cy1 - cy0)
            if pg["L2"] > ext_n + 1e-6:
                warn.append("Leg 2 is %.0f mm but the box is only %.0f mm across - it cannot be built." % (pg["L2"], ext_n))
        elif pg["total_L"] > max_depth + 1e-6:
            warn.append("Port is %.0f mm long but only %.0f mm of depth is available - it will fold to fit."
                        % (pg["total_L"], max_depth))

        if p.port_wall == "bottom":
            fy0 = cy0 + p.port_h + p.port_t
        elif p.port_wall == "top":
            fy1 = cy1 - p.port_h - p.port_t
        elif p.port_wall == "left":
            fx0 = cx0 + p.port_h + p.port_t
        else:
            fx1 = cx1 - p.port_h - p.port_t

    # --- drivers
    n = max(0, int(p.n_drivers))
    drivers = []
    r_cut = p.cutout_d / 2.0
    for i in range(n):
        x = fx0 + (i + 0.5) * (fx1 - fx0) / n + p.driver_x_off
        y = (fy0 + fy1) / 2.0 + p.driver_y_off
        drivers.append((x, y))
        items.append(Item("Driver %d" % (i + 1), "driver", "driver",
                          (x - r_cut, y - r_cut, cz0, x + r_cut, y + r_cut, cz0 + p.mount_depth),
                          (0, 0, -1), False, "cyl"))
    pan_rect = (cx0, cy0, cx1, cy1) if p.style != "capped" else (0, 0, W, H)
    for i, (x, y) in enumerate(drivers):
        rf = p.basket_d / 2.0
        if x - rf < pan_rect[0] - EPS or x + rf > pan_rect[2] + EPS or y - rf < pan_rect[1] - EPS or y + rf > pan_rect[3] + EPS:
            warn.append("Driver %d flange does not fit on the baffle (%.0f mm flange)." % (i + 1, p.basket_d))
        if x - r_cut < cx0 - EPS or x + r_cut > cx1 + EPS or y - r_cut < cy0 - EPS or y + r_cut > cy1 + EPS:
            warn.append("Driver %d hole reaches outside the internal area." % (i + 1))
        if slot_rect:
            qx = min(max(x, slot_rect[0]), slot_rect[2])
            qy = min(max(y, slot_rect[1]), slot_rect[3])
            if math.hypot(x - qx, y - qy) < r_cut + 3:
                warn.append("Driver %d hole overlaps the slot port opening." % (i + 1))
        if i > 0 and abs(x - drivers[i - 1][0]) < p.basket_d:
            warn.append("Drivers %d and %d flanges overlap." % (i, i + 1))
    if p.mount_depth > cz1 - cz0:
        warn.append("Driver mounting depth (%.0f mm) is deeper than the internal depth (%.0f mm)."
                    % (p.mount_depth, cz1 - cz0))

    # --- braces
    nb = max(0, int(p.brace_n))
    for i in range(nb):
        f = (i + 1) / (nb + 1.0)
        a, b = p.brace_a, p.brace_b
        pos = min(max(p.brace_pos, 0.0), 1.0)
        if p.brace_axis == "x":
            zc = cz0 + f * (cz1 - cz0)
            yc = cy0 + pos * (cy1 - cy0)
            box = (cx0, yc - a / 2, zc - b / 2, cx1, yc + a / 2, zc + b / 2)
        elif p.brace_axis == "y":
            zc = cz0 + f * (cz1 - cz0)
            xc = cx0 + pos * (cx1 - cx0)
            box = (xc - a / 2, cy0, zc - b / 2, xc + a / 2, cy1, zc + b / 2)
        else:
            xc = cx0 + f * (cx1 - cx0)
            yc = cy0 + pos * (cy1 - cy0)
            box = (xc - a / 2, yc - b / 2, cz0, xc + a / 2, yc + b / 2, cz1)
        items.append(Item("Brace %d" % (i + 1), "brace", "brace", box, (0, 1, 0), True))
    for it in items:
        if it.kind == "brace":
            for d_ in [x for x in items if x.kind == "driver"]:
                if boxes_overlap(it.box, d_.box):
                    warn.append("%s runs through %s." % (it.name, d_.name))
            for q in [x for x in items if x.kind in ("port", "air")]:
                if boxes_overlap(it.box, q.box):
                    warn.append("%s overlaps the port (counted once in the volume)." % it.name)
                    break

    # --- volumes
    gross = box_vol(cav)
    clipped = {it.name: clip_box(it.box, cav) for it in items if it.displaces}
    v_air = sum(box_vol(clipped[i.name]) for i in items if i.kind == "air" and i.displaces)
    v_port = sum(box_vol(clipped[i.name]) for i in items if i.kind == "port" and i.displaces)
    v_brace = sum(box_vol(clipped[i.name]) for i in items if i.kind == "brace" and i.displaces)
    v_union = union_volume(list(clipped.values()))
    v_overlap = (v_air + v_port + v_brace) - v_union
    v_drv = n * p.driver_disp_l * LITRE
    net = gross - v_union - v_drv
    vol = dict(external=W * H * D, gross=gross, port_air=v_air, port_walls=v_port,
               braces=v_brace, overlap=v_overlap, drivers=v_drv, net=net,
               cavity=(cx1 - cx0, cy1 - cy0, cz1 - cz0))
    if net <= 0:
        raise DesignError("Nothing is left of the internal volume.")
    if p.port_on:
        tune["fb"] = tuning_freq(tune["S"], tune["L_geo"], net, p.end_k)
        req = length_for_tuning(tune["S"], p.tune_hz, net, p.end_k)
        tune["req_inside"] = req - (tb if p.port_through_baffle else 0.0)
    return Design(p, items, cav, tb, drivers, slot_rect, vol, tune, warn, pg)


def resolve(p):
    """Like build(), but when port_auto is on the port length is solved for the
    target tuning using the NET volume (which itself depends on the port length)."""
    if not (p.port_on and p.port_auto):
        return build(p)

    shape = getattr(p, "port_shape", "straight")
    if shape == "straight":
        try:
            d0 = build(replace(p, port_len=1.0))
        except DesignError:
            raise
        lo, hi = 1.0, max(2.0, d0.cavity[5] - d0.cavity[2])

        def fb(L):
            return build(replace(p, port_len=L)).tune["fb"]

        if fb(hi) > p.tune_hz:
            d = build(replace(p, port_len=hi))
            d.warnings.append("Slot is too big/too short to reach %.1f Hz in a straight run: needs about %.0f mm "
                              "(only %.0f mm fits). Fold the port, make the slot smaller, or accept %.1f Hz."
                              % (p.tune_hz, d.tune["req_inside"], hi, d.tune["fb"]))
            return d
        if fb(lo) < p.tune_hz:
            d = build(replace(p, port_len=lo))
            d.warnings.append("Slot is too small to tune this high: even a very short port tunes to %.1f Hz."
                              % d.tune["fb"])
            return d
        for _ in range(60):
            mid = (lo + hi) / 2
            if fb(mid) > p.tune_hz:
                lo = mid
            else:
                hi = mid
        return build(replace(p, port_len=(lo + hi) / 2))
    else:
        # L port: leg 1 runs to the back, the tuning is solved on leg 2
        d0 = build(replace(p, port_len=1e6, port_len2=1.0))
        depth = d0.cavity[5] - d0.cavity[2]
        ext = (d0.cavity[3] - d0.cavity[0]) if p.port_wall in ("left", "right") else (d0.cavity[4] - d0.cavity[1])
        q = replace(p, port_len=depth)
        lo, hi = p.port_h + p.port_t + 1.0, max(p.port_h + p.port_t + 2.0, ext)

        def fb2(v):
            return build(replace(q, port_len2=v)).tune["fb"]

        if fb2(hi) > p.tune_hz:
            d = build(replace(q, port_len2=hi))
            d.warnings.append("The L port cannot reach %.1f Hz in this box: with leg 2 as long as the box is wide it tunes to %.1f Hz. "
                              "Make the slot smaller or the box bigger." % (p.tune_hz, d.tune["fb"]))
            return d
        if fb2(lo) < p.tune_hz:
            d = build(replace(q, port_len2=lo))
            d.warnings.append("Slot is too small to tune this high: even the shortest L port tunes to %.1f Hz." % d.tune["fb"])
            return d
        for _ in range(60):
            mid = (lo + hi) / 2
            if fb2(mid) > p.tune_hz:
                lo = mid
            else:
                hi = mid
        return build(replace(q, port_len2=(lo + hi) / 2))


def solve_dimension(p, axis, target_l):
    """Find the value of one outside dimension (width/height/depth) that gives the
    requested NET volume (litres).  Returns (value_mm, design)."""
    target = target_l * LITRE

    def net(v):
        try:
            return resolve(replace(p, **{axis: v})).vol["net"]
        except DesignError:
            return -1.0

    lo, hi = 50.0, 4000.0
    if net(hi) < target:
        raise DesignError("Target is too big to reach by changing %s alone." % axis)
    if net(lo) > target:
        raise DesignError("Target is too small to reach by changing %s alone." % axis)
    for _ in range(80):
        mid = (lo + hi) / 2
        if net(mid) < target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-7:
            break
    v = (lo + hi) / 2
    return v, resolve(replace(p, **{axis: v}))


# ----------------------------------------------------------------------------
# Parts / cut list / nesting / exports
# ----------------------------------------------------------------------------
def make_parts(d):
    """List of parts to cut.  Each part: name, w (x), h (y), t, qty, cutouts, note.
    Cut-out coordinates are measured from the bottom-left corner of the part
    (the baffle as seen from the FRONT)."""
    p = d.p
    W, H, D = p.width, p.height, p.depth
    ts, tk_, tb = p.t_side, p.t_back, d.tb
    nl = max(1, int(p.baffle_layers))
    parts = []

    def add(name, w, h, t, qty, cut=None, note=""):
        parts.append(dict(name=name, w=round(w, 3), h=round(h, 3), t=round(t, 3), qty=qty,
                          cutouts=cut or [], note=note))

    if p.style == "capped":
        dd = D - tb - tk_
        add("Top / Bottom", W, dd, ts, 2, note="full width, between baffle and back")
        add("Side", H - 2 * ts, dd, ts, 2, note="between top and bottom")
        fw, fh, ox, oy = W, H, 0.0, 0.0
    else:
        add("Top / Bottom", W, D, ts, 2, note="full width, full depth")
        add("Side", H - 2 * ts, D, ts, 2, note="between top and bottom")
        fw, fh, ox, oy = W - 2 * ts, H - 2 * ts, ts, ts
    cut = []
    for i, (x, y) in enumerate(d.drivers):
        cut.append(dict(type="circle", cx=x - ox, cy=y - oy, d=p.cutout_d, label="driver %d hole" % (i + 1)))
    if d.slot_rect:
        x0, y0, x1, y1 = d.slot_rect
        cut.append(dict(type="rect", x=x0 - ox, y=y0 - oy, w=x1 - x0, h=y1 - y0, label="port slot"))
    note = "cut-outs measured from bottom-left, seen from the front"
    if nl > 1:
        note += "; %d layers, same cut-outs (enlarge the inner layers' driver hole if the basket needs room)" % nl
    add("Front baffle" + (" layer" if nl > 1 else ""), fw, fh, p.t_baffle_layer, nl, cut, note)
    add("Back", fw, fh, tk_, 1)
    if p.port_on and d.parts_geom:
        g = d.parts_geom
        shape = getattr(p, "port_shape", "straight")
        if shape == "straight":
            L = p.port_len
            add("Port divider", g["div_span"][1] - g["div_span"][0], L, p.port_t, 1,
                note="runs back from the baffle, flush with the slot edge")
            if g["ncheeks"]:
                add("Port cheek", p.port_h, L, p.port_t, g["ncheeks"], note="side wall of the slot")
        else:
            L1, L2 = g["L1"], g["L2"]
            h, t = p.port_h, p.port_t
            div_w = g["div_span"][1] - g["div_span"][0]
            b45 = g["b45"]
            add("Port divider (leg 1)", div_w, L1 - h, t, 1,
                note="runs back from the baffle" + ("; mitre the inside end at 45 deg, %.0f mm" % b45 if b45 else ""))
            add("Port divider (leg 2)", div_w, L2 - h - t, t, 1, note="after the corner, sits across the box")
            if g["ncheeks"]:
                add("Port cheek (L-shaped)", L1, L2, t, g["ncheeks"],
                    note="cut an L: %.0f x %.0f mm blank, leg width %.0f mm" % (L1, L2, h))
            if g["end_boxes"]:
                add("Port end wall", div_w, L2, t, 1, note="closes the end of leg 1")
            if g["a45"] > 0:
                add("Port 45 deg wedge", g["pw"], g["a45"], g["a45"], 1,
                    note="triangle with two equal legs, fills the outside of the corner")
    if p.brace_n > 0:
        cx0, cy0, cz0, cx1, cy1, cz1 = d.cavity
        span = {"x": cx1 - cx0, "y": cy1 - cy0, "z": cz1 - cz0}[p.brace_axis]
        add("Brace", span, p.brace_a, p.brace_b, int(p.brace_n), note="cut to fit between the panels")
    return parts


def _f(v, n=1):
    return ("%." + str(n) + "f") % v


def report_text(d):
    p, v = d.p, d.vol
    L = lambda x: x / LITRE
    out = []
    out.append("SUBWOOFER BOX REPORT")
    out.append("=" * 60)
    out.append("Outside size : %s x %s x %s mm  (W x H x D)" % (_f(p.width), _f(p.height), _f(p.depth)))
    cw, ch, cdp = v["cavity"]
    out.append("Inside size  : %s x %s x %s mm" % (_f(cw), _f(ch), _f(cdp)))
    out.append("Panels       : sides/top/bottom %s, baffle %s x %s, back %s mm, style '%s'"
               % (_f(p.t_side), _f(p.t_baffle_layer), int(p.baffle_layers), _f(p.t_back), p.style))
    out.append("")
    out.append("VOLUME (litres)")
    out.append("  Outside volume                 %9.2f" % L(v["external"]))
    out.append("  Gross inside (cavity)          %9.2f" % L(v["gross"]))
    out.append("  - slot port air channel        %9.2f" % L(v["port_air"]))
    out.append("  - port divider / cheeks        %9.2f" % L(v["port_walls"]))
    out.append("  - braces                       %9.2f" % L(v["braces"]))
    if v["overlap"] > 1:
        out.append("  + overlap counted twice above  %9.2f" % L(v["overlap"]))
    out.append("  - driver displacement (x%d)     %9.2f" % (int(p.n_drivers), L(v["drivers"])))
    out.append("  = NET volume                   %9.2f L   (%.3f ft3)" % (L(v["net"]), v["net"] / 28316846.6))
    if p.port_on:
        t = d.tune
        shape = getattr(p, "port_shape", "straight")
        out.append("")
        if shape == "straight":
            out.append("SLOT PORT (%s wall, straight)" % p.port_wall)
            out.append("  Opening      : %s x %s mm   area %.1f cm2" % (_f(t["pw"]), _f(p.port_h), t["S"] / 100.0))
            out.append("  Length       : %s mm inside the box%s" % (_f(p.port_len),
                       " + %s mm baffle" % _f(d.tb) if p.port_through_baffle else ""))
        else:
            out.append("SLOT PORT (%s wall, L-shape, 45 degree corner)" % p.port_wall)
            out.append("  Opening      : %s x %s mm   area %.1f cm2" % (_f(t["pw"]), _f(p.port_h), t["S"] / 100.0))
            out.append("  Leg 1 length : %s mm" % _f(d.parts_geom["L1"]))
            out.append("  Leg 2 length : %s mm" % _f(d.parts_geom["L2"]))
            out.append("  Centre-line length : %s mm inside the box%s" % (_f(d.parts_geom["total_L"]),
                       " + %s mm baffle" % _f(d.tb) if p.port_through_baffle else ""))
        out.append("  Tuning       : %.1f Hz at %.2f L net  (target %.1f Hz)" % (t["fb"], L(v["net"]), p.tune_hz))
        out.append("  Length for target tuning: %s mm inside" % _f(t["req_inside"]))
    if d.warnings:
        out.append("")
        out.append("WARNINGS")
        for w in d.warnings:
            out.append("  ! " + w)
    return "\n".join(out)


def cutlist_text(d, parts):
    lines = [report_text(d), "", "CUT LIST (all in mm)", "-" * 78,
             "%-22s %3s %9s %9s %7s   %s" % ("Part", "Qty", "x size", "y size", "Thick", "Note"), "-" * 78]
    for q in parts:
        lines.append("%-22s %3d %9s %9s %7s   %s" % (q["name"], q["qty"], _f(q["w"]), _f(q["h"]), _f(q["t"]), q["note"]))
    lines.append("")
    for q in parts:
        for c in q["cutouts"]:
            if c["type"] == "circle":
                lines.append("%s: %s  dia %s  centre x=%s y=%s" % (q["name"], c["label"], _f(c["d"]), _f(c["cx"]), _f(c["cy"])))
            else:
                lines.append("%s: %s  %s x %s  from x=%s y=%s" % (q["name"], c["label"], _f(c["w"]), _f(c["h"]), _f(c["x"]), _f(c["y"])))
    area = sum(q["w"] * q["h"] * q["qty"] for q in parts) / 1e6
    lines.append("")
    lines.append("Total panel area: %.3f m2" % area)
    return "\n".join(lines)


def write_csv(path, parts):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["part", "qty", "x_mm", "y_mm", "thickness_mm", "note", "cutouts"])
        for q in parts:
            co = "; ".join(("%s dia %.1f at %.1f,%.1f" % (c["label"], c["d"], c["cx"], c["cy"])) if c["type"] == "circle"
                           else ("%s %.1fx%.1f at %.1f,%.1f" % (c["label"], c["w"], c["h"], c["x"], c["y"]))
                           for c in q["cutouts"])
            w.writerow([q["name"], q["qty"], q["w"], q["h"], q["t"], q["note"], co])


def nest(parts, sheet_w, sheet_h, kerf, margin):
    """Simple shelf nesting.  Returns list of sheets; each has items with x,y (top-left,
    y down), pw, ph (placed size), rot (True = rotated 90 degrees)."""
    insts = []
    for q in parts:
        for i in range(q["qty"]):
            label = q["name"] + (" %d/%d" % (i + 1, q["qty"]) if q["qty"] > 1 else "")
            insts.append(dict(part=q, label=label))
    usable_w, usable_h = sheet_w - 2 * margin, sheet_h - 2 * margin
    landscape = sheet_w >= sheet_h
    for it in insts:
        w, h = it["part"]["w"], it["part"]["h"]
        rot = (h > w) if landscape else (w > h)
        pw, ph = (h, w) if rot else (w, h)
        if pw > usable_w + EPS or ph > usable_h + EPS:
            rot = not rot
            pw, ph = (h, w) if rot else (w, h)
        it.update(rot=rot, pw=pw, ph=ph, oversize=(pw > usable_w + EPS or ph > usable_h + EPS))
    insts.sort(key=lambda i: (-i["ph"], -i["pw"]))
    sheets = []

    def new_sheet(w=sheet_w, h=sheet_h, over=False):
        s = dict(w=w, h=h, items=[], x=margin, y=margin, shelf=0.0, oversize=over)
        sheets.append(s)
        return s

    s = new_sheet()
    for it in insts:
        if it["oversize"]:
            o = new_sheet(it["pw"] + 2 * margin, it["ph"] + 2 * margin, True)
            it.update(x=margin, y=margin)
            o["items"].append(it)
            continue
        while True:
            if s["x"] + it["pw"] <= sheet_w - margin + EPS and s["y"] + it["ph"] <= sheet_h - margin + EPS:
                it.update(x=s["x"], y=s["y"])
                s["items"].append(it)
                s["x"] += it["pw"] + kerf
                s["shelf"] = max(s["shelf"], it["ph"])
                break
            if s["shelf"] > 0 and s["y"] + s["shelf"] + kerf + it["ph"] <= sheet_h - margin + EPS:
                s["y"] += s["shelf"] + kerf
                s["x"], s["shelf"] = margin, 0.0
                continue
            s = new_sheet()
    for sh in sheets:
        sh["used"] = sum(i["pw"] * i["ph"] for i in sh["items"]) / (sh["w"] * sh["h"])
    return sheets


def _placed_cutouts(it):
    """Cut-out shapes of a placed item in sheet coordinates (y down)."""
    q = it["part"]
    w, h = q["w"], q["h"]
    pw, ph = it["pw"], it["ph"]
    shapes = []
    for c in q["cutouts"]:
        if c["type"] == "circle":
            cx, cy = (c["cy"], w - c["cx"]) if it["rot"] else (c["cx"], c["cy"])
            shapes.append(("circle", it["x"] + cx, it["y"] + ph - cy, c["d"] / 2.0))
        else:
            if it["rot"]:
                x, y, rw, rh = c["y"], w - (c["x"] + c["w"]), c["h"], c["w"]
            else:
                x, y, rw, rh = c["x"], c["y"], c["w"], c["h"]
            shapes.append(("rect", it["x"] + x, it["y"] + ph - (y + rh), rw, rh))
    return shapes


def write_svg(path, sheets, title="SubBox"):
    gap = 120.0
    tw = max(s["w"] for s in sheets)
    th = sum(s["h"] for s in sheets) + gap * len(sheets)
    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<svg xmlns="http://www.w3.org/2000/svg" width="%.1fmm" height="%.1fmm" viewBox="0 0 %.1f %.1f" '
         'font-family="Arial, sans-serif">' % (tw, th, tw, th),
         '<rect width="100%" height="100%" fill="white"/>']
    y0 = 0.0
    for n, s in enumerate(sheets, 1):
        o.append('<text x="0" y="%.1f" font-size="30" fill="#333">%s - sheet %d  (%.0f x %.0f mm, %.0f%% used)%s</text>'
                 % (y0 + 70, title, n, s["w"], s["h"], s["used"] * 100, "  OVERSIZE PART" if s["oversize"] else ""))
        y0 += gap
        o.append('<g transform="translate(0,%.1f)">' % y0)
        o.append('<rect x="0" y="0" width="%.1f" height="%.1f" fill="#f4efe6" stroke="#999" stroke-width="2"/>' % (s["w"], s["h"]))
        for it in s["items"]:
            o.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#e8c99a" stroke="#222" stroke-width="1"/>'
                     % (it["x"], it["y"], it["pw"], it["ph"]))
            for sh in _placed_cutouts(it):
                if sh[0] == "circle":
                    o.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="#f4efe6" stroke="#c0392b" stroke-width="1"/>' % sh[1:])
                else:
                    o.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#f4efe6" stroke="#c0392b" stroke-width="1"/>' % sh[1:])
            q = it["part"]
            fs = max(6.0, min(18.0, it["ph"] / 6.0, it["pw"] / (max(len(it["label"]), 10) * 0.6)))
            tx, ty = it["x"] + 6, it["y"] + fs + 4
            o.append('<text x="%.1f" y="%.1f" font-size="%.1f" fill="#222">%s</text>' % (tx, ty, fs, it["label"]))
            o.append('<text x="%.1f" y="%.1f" font-size="%.1f" fill="#222">%s x %s x %s%s</text>'
                     % (tx, ty + fs * 1.2, fs, _f(q["w"]), _f(q["h"]), _f(q["t"]), " (rotated)" if it["rot"] else ""))
        o.append("</g>")
        y0 += s["h"]
    o.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(o))


def write_dxf(path, sheets):
    """Minimal ASCII DXF (R12 style): LINE / CIRCLE / TEXT on layers SHEET, CUT, HOLES, LABEL.  Y is up."""
    e = []

    def line(layer, x1, y1, x2, y2):
        e.extend(["0", "LINE", "8", layer, "10", "%.4f" % x1, "20", "%.4f" % y1, "30", "0",
                  "11", "%.4f" % x2, "21", "%.4f" % y2, "31", "0"])

    def rect(layer, x, y, w, h):
        line(layer, x, y, x + w, y)
        line(layer, x + w, y, x + w, y + h)
        line(layer, x + w, y + h, x, y + h)
        line(layer, x, y + h, x, y)

    def circle(layer, cx, cy, r):
        e.extend(["0", "CIRCLE", "8", layer, "10", "%.4f" % cx, "20", "%.4f" % cy, "30", "0", "40", "%.4f" % r])

    def text(layer, x, y, h, s):
        e.extend(["0", "TEXT", "8", layer, "10", "%.4f" % x, "20", "%.4f" % y, "30", "0", "40", "%.3f" % h, "1", s])

    xo = 0.0
    for n, s in enumerate(sheets, 1):
        rect("SHEET", xo, 0, s["w"], s["h"])
        text("LABEL", xo, s["h"] + 20, 25, "Sheet %d  %.0f x %.0f" % (n, s["w"], s["h"]))
        for it in s["items"]:
            yb = s["h"] - (it["y"] + it["ph"])           # flip: DXF y is up
            rect("CUT", xo + it["x"], yb, it["pw"], it["ph"])
            for sh in _placed_cutouts(it):
                if sh[0] == "circle":
                    circle("HOLES", xo + sh[1], s["h"] - sh[2], sh[3])
                else:
                    rect("HOLES", xo + sh[1], s["h"] - (sh[2] + sh[4]), sh[3], sh[4])
            fs = max(6.0, min(18.0, it["ph"] / 6.0, it["pw"] / (max(len(it["label"]), 10) * 0.6)))
            text("LABEL", xo + it["x"] + 6, yb + it["ph"] - fs - 6, fs, it["label"])
        xo += s["w"] + 200
    head = ["0", "SECTION", "2", "TABLES",
            "0", "TABLE", "2", "LTYPE", "70", "1",
            "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Solid line", "72", "65", "73", "0", "40", "0.0",
            "0", "ENDTAB",
            "0", "TABLE", "2", "LAYER", "70", "4"]
    for name, col in (("SHEET", 8), ("CUT", 7), ("HOLES", 1), ("LABEL", 3)):
        head += ["0", "LAYER", "2", name, "70", "0", "62", str(col), "6", "CONTINUOUS"]
    head += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    with open(path, "w", encoding="ascii", errors="replace") as fh:
        fh.write("\n".join(head + e + ["0", "ENDSEC", "0", "EOF"]) + "\n")


# ----------------------------------------------------------------------------
# Rendering (works on anything that has Canvas-like create_* methods)
# ----------------------------------------------------------------------------
BASE_COL = {"panel": (214, 176, 120), "air": (110, 190, 255), "port": (226, 136, 52),
            "brace": (150, 98, 52), "driver": (70, 70, 76)}
PANEL_GROUPS = ["top", "bottom", "left", "right", "front", "back"]


def _hex(rgb, k=1.0):
    r, g, b = [max(0, min(255, int(c * k))) for c in rgb]
    return "#%02x%02x%02x" % (r, g, b)


class View:
    def __init__(self):
        self.reset()

    def reset(self):
        self.yaw, self.pitch, self.zoom, self.px, self.py = -142.0, 26.0, 1.0, 0.0, 0.0

    def preset(self, name):
        self.px = self.py = 0.0
        self.yaw, self.pitch = {"front": (0.0, 0.0), "side": (-90.0, 0.0), "top": (0.0, 89.0),
                                "iso": (-142.0, 26.0), "front3d": (-35.0, 24.0), "back": (180.0, 0.0)}[name]


def _box_faces(b):
    x0, y0, z0, x1, y1, z1 = b
    return [((0, 0, -1), [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]),
            ((0, 0, 1), [(x0, y0, z1), (x0, y1, z1), (x1, y1, z1), (x1, y0, z1)]),
            ((-1, 0, 0), [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)]),
            ((1, 0, 0), [(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)]),
            ((0, -1, 0), [(x0, y0, z0), (x0, y0, z1), (x1, y0, z1), (x1, y0, z0)]),
            ((0, 1, 0), [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)])]


def _cyl_faces(cx, cy, z0, z1, r, n=40):
    faces = []
    pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        am = 2 * math.pi * (i + 0.5) / n
        faces.append(((math.cos(am), math.sin(am), 0), [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)]))
    faces.append(((0, 0, -1), [(x, y, z0) for x, y in pts]))
    faces.append(((0, 0, 1), [(x, y, z1) for x, y in pts]))
    return faces


def _circle_pts(cx, cy, z, r, n=48):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n), z) for i in range(n)]


def scene(d, view, w, h, mode="solid", hidden=(), explode=0.0, show_air=True, dims=True):
    """Return (polys, texts).  polys: (key, [(x,y)...], fill, outline, stipple, width)"""
    p = d.p
    W, H, D = p.width, p.height, p.depth
    ctr = (W / 2.0, H / 2.0, D / 2.0)
    yaw, pit = math.radians(view.yaw), math.radians(view.pitch)
    cy_, sy_, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pit), math.sin(pit)

    def rot(x, y, z):
        x1 = x * cy_ - z * sy_
        z1 = x * sy_ + z * cy_
        return x1, y * cp + z1 * sp, -y * sp + z1 * cp

    diag = math.sqrt(W * W + H * H + D * D)
    dist = 2.6 * diag
    scale = 0.62 * min(w, h) / diag * view.zoom
    ox, oy = w / 2.0 + view.px, h / 2.0 + view.py

    def vs(pt, off):                       # world -> view space
        return rot(pt[0] + off[0] - ctr[0], pt[1] + off[1] - ctr[1], pt[2] + off[2] - ctr[2])

    def scr(v):
        f = dist / max(1.0, dist + v[2])
        return (ox + scale * v[0] * f, oy - scale * v[1] * f)

    light = (-0.45, 0.65, -0.62)
    ln = math.sqrt(sum(c * c for c in light))
    light = tuple(c / ln for c in light)
    polys = []
    baffle_keys = {}
    baffle_off = (0, 0, 0)

    def emit(faces, off, rgb, kind, tag=None, fill_on=True, stip="", width=1):
        for nrm, verts in faces:
            vv = [vs(v, off) for v in verts]
            cen = tuple(sum(c[i] for c in vv) / len(vv) for i in range(3))
            n = rot(*nrm)
            if sum(n[i] * (cen[i] - (0, 0, -dist)[i]) for i in range(3)) >= 0:
                continue
            k = max(0.0, sum(n[i] * light[i] for i in range(3)))
            fill = _hex(rgb, 0.62 + 0.45 * k) if fill_on else ""
            key = math.sqrt(cen[0] ** 2 + cen[1] ** 2 + (cen[2] + dist) ** 2)
            polys.append((key, [scr(c) for c in vv], fill, "#3b2f22" if kind != "air" else "#2478b8", stip, width))
            if tag is not None:
                baffle_keys[(tag, nrm)] = key

    order = {"panel": 0, "brace": 1, "port": 1, "driver": 2, "air": 3}
    for it in sorted(d.items, key=lambda i: order.get(i.kind, 0)):
        if it.kind == "panel" and it.group in hidden:
            continue
        if it.kind == "air" and not show_air:
            continue
        if it.kind in ("port", "air") and "port" in hidden:
            continue
        if it.kind == "brace" and "brace" in hidden:
            continue
        if it.shape == "hidden":
            continue
        off = tuple(c * explode for c in it.explode)
        if it.group == "front":
            baffle_off = off
        if it.kind == "driver":
            x0, y0, z0, x1, y1, z1 = it.box
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            emit(_cyl_faces(cx, cy, z0, z1, (x1 - x0) / 2 * 0.9), off, BASE_COL["driver"], "driver")
        elif it.kind == "air":
            emit(it.faces or _box_faces(it.box), off, BASE_COL["air"], "air", stip="gray50")
        elif it.kind == "panel":
            if mode == "xray":
                emit(_box_faces(it.box), off, BASE_COL["panel"], "panel", tag=it.group, fill_on=True, stip="gray25")
            else:
                emit(_box_faces(it.box), off, BASE_COL["panel"], "panel", tag=it.group)
        elif it.faces:
            emit(it.faces, off, BASE_COL["port"], "port")
        else:
            emit(_box_faces(it.box), off, BASE_COL[it.kind], it.kind)

    # holes (decals) on the baffle, both faces
    if "front" not in hidden and any(i.group == "front" for i in d.items):
        bf = next(i for i in d.items if i.group == "front")
        tb = d.tb
        zf = bf.box[2]
        for face_z, nrm in ((zf, (0, 0, -1)), (zf + tb, (0, 0, 1))):
            key = baffle_keys.get(("front", nrm))
            if key is None:
                continue
            shapes = []
            for (x, y) in d.drivers:
                if nrm == (0, 0, -1):
                    shapes.append(("ring", _circle_pts(x, y, face_z, p.basket_d / 2.0)))
                shapes.append(("hole", _circle_pts(x, y, face_z, p.cutout_d / 2.0)))
            if d.slot_rect:
                x0, y0, x1, y1 = d.slot_rect
                shapes.append(("slot", [(x0, y0, face_z), (x1, y0, face_z), (x1, y1, face_z), (x0, y1, face_z)]))
            for kind, pts in shapes:
                sp_ = [scr(vs(v, baffle_off)) for v in pts]
                if kind == "ring":
                    polys.append((key - 0.01, sp_, "", "#6b563a", "", 1))
                elif kind == "hole":
                    polys.append((key - 0.02, sp_, "#202226", "#000000", "", 1))
                else:
                    polys.append((key - 0.02, sp_, "#0f2a40", "#2478b8", "", 2))
    polys.sort(key=lambda t: -t[0])

    texts = []
    dim_labels = []  # (x, y, param_key, value, label_rect) for clickable dimensions
    if dims:
        def lab(a, b, s, param_key, dx=0, dy=0):
            va, vb = scr(vs(a, (0, 0, 0))), scr(vs(b, (0, 0, 0)))
            cx, cy = (va[0] + vb[0]) / 2 + dx, (va[1] + vb[1]) / 2 + dy
            texts.append((cx, cy, s))
            # Store clickable area (approximate)
            dim_labels.append((cx - 30, cy - 10, cx + 30, cy + 10, param_key, s))
        lab((0, 0, 0), (W, 0, 0), "%g" % W, "width", 0, 14)
        lab((0, 0, 0), (0, H, 0), "%g" % H, "height", -22, 0)
        lab((0, 0, 0), (0, 0, D), "%g" % D, "depth", -18, 8)
    return polys, texts, dim_labels


def draw_scene(cv, d, view, w, h, **kw):
    cv.delete("all")
    polys, texts, dim_labels = scene(d, view, w, h, **kw)
    for key, pts, fill, outline, stip, width in polys:
        flat = [c for pt in pts for c in pt]
        opt = dict(fill=fill, outline=outline, width=width)
        if stip:
            opt["stipple"] = stip
        cv.create_polygon(*flat, **opt)
    for x, y, s in texts:
        cv.create_text(x, y, text=s + " mm", fill="#555", font=("Arial", 9), tags="dim_label")
    for x0, y0, x1, y1, param_key, value in dim_labels:
        # Invisible rectangle for hit-testing
        cv.create_rectangle(x0, y0, x1, y1, fill="", outline="", tags=("dim_hit", param_key))
    cv.create_text(10, 10, anchor="nw", fill="#333", font=("Arial", 10, "bold"),
                   text="NET %.2f L   (gross %.2f L)" % (d.vol["net"] / LITRE, d.vol["gross"] / LITRE))


SEC_COL = {"panel": "#d6b078", "air": "#8fd0ff", "port": "#e28834", "brace": "#966234", "driver": "#4a4a50"}


def section_range(d, view):
    W, H, D = d.p.width, d.p.height, d.p.depth
    return {"side": (0.0, W), "top": (0.0, H), "front": (0.0, D)}[view]


def draw_section(cv, d, view, pos, w, h):
    """view 'side' = cut at x, 'top' = cut at y, 'front' = cut at z."""
    cv.delete("all")
    p = d.p
    W, H, D = p.width, p.height, p.depth
    if view == "side":
        ax_h, ax_v, cut, hl, vl, flip_v = 2, 1, 0, D, H, False
        title = "Side section at x = %.0f mm  (front baffle on the left)" % pos
    elif view == "top":
        ax_h, ax_v, cut, hl, vl, flip_v = 0, 2, 1, W, D, True
        title = "Top section at y = %.0f mm  (front baffle at the bottom)" % pos
    else:
        ax_h, ax_v, cut, hl, vl, flip_v = 0, 1, 2, W, H, False
        title = "Front section at z = %.0f mm  (looking at the back from the baffle side)" % pos
    pad = 46
    s = min((w - 2 * pad) / hl, (h - 2 * pad - 20) / vl)
    x_off = (w - hl * s) / 2.0
    y_off = (h - vl * s) / 2.0 + 10

    def X(v):
        return x_off + v * s

    def Y(v):
        return y_off + (v if flip_v else vl - v) * s

    def rect(h0, h1, v0, v1, **kw):
        a, b = X(h0), X(h1)
        c, e = Y(v0), Y(v1)
        cv.create_rectangle(min(a, b), min(c, e), max(a, b), max(c, e), **kw)

    cv.create_text(10, 8, anchor="nw", text=title, fill="#333", font=("Arial", 10, "bold"))
    rect(0, hl, 0, vl, outline="#bbb", fill="#fafafa", dash=(3, 3))
    order = {"panel": 0, "brace": 1, "port": 1, "driver": 2, "air": 3}
    for it in sorted(d.items, key=lambda i: order.get(i.kind, 0)):
        b = it.box
        lo, hi = b[cut], b[cut + 3]
        if not (lo - 1e-9 <= pos < hi - 1e-9 or (abs(hi - lo) < 1e-9)):
            continue
        h0, h1, v0, v1 = b[ax_h], b[ax_h + 3], b[ax_v], b[ax_v + 3]
        if it.kind == "driver":
            cc = [(b[i] + b[i + 3]) / 2 for i in range(3)]
            r = (b[3] - b[0]) / 2 * 0.9
            dd = abs(pos - cc[cut]) if cut in (0, 1) else 0
            if cut in (0, 1):
                if dd >= r:
                    continue
                half = math.sqrt(r * r - dd * dd)
                if cut == 0:
                    v0, v1 = cc[1] - half, cc[1] + half
                else:
                    h0, h1 = cc[0] - half, cc[0] + half
            else:
                a = [h0, h1]
                cx_, cy_ = cc[0], cc[1]
                cv.create_oval(X(cx_ - r), Y(cy_ - r), X(cx_ + r), Y(cy_ + r), fill=SEC_COL["driver"], outline="#222")
                continue
        stip = {}
        rect(h0, h1, v0, v1, fill=SEC_COL[it.kind], outline="#2b2b2b" if it.kind != "air" else "#2478b8", **stip)
        if it.kind == "air" and (h1 - h0) * s > 40 and abs(v1 - v0) * s > 10:
            cv.create_text(X((h0 + h1) / 2), Y((v0 + v1) / 2), text="port air", fill="#0b4a7a", font=("Arial", 9))
    # dimension annotations
    cv.create_text(X(hl / 2), y_off + vl * s + 22, text="%g mm" % hl, fill="#555", font=("Arial", 9))
    cv.create_text(x_off - 28, y_off + vl * s / 2, text="%g" % vl, fill="#555", font=("Arial", 9), angle=90)
    cw, ch, cd = d.vol["cavity"]
    cv.create_text(w - 10, 8, anchor="ne", fill="#333", font=("Arial", 9),
                   text="Inside %.0f x %.0f x %.0f mm\nNET %.2f L" % (cw, ch, cd, d.vol["net"] / LITRE))


def draw_volume_bar(cv, d, w, h):
    cv.delete("all")
    v = d.vol
    tot = v["gross"]
    segs = [("net", v["net"], "#4caf50"), ("port air", v["port_air"], "#6ec6ff"),
            ("port walls", v["port_walls"], "#e28834"), ("braces", max(0.0, v["braces"] - v["overlap"]), "#966234"),
            ("drivers", v["drivers"], "#6a5acd")]
    x = 6.0
    bw = w - 12
    for name, val, col in segs:
        sw = bw * val / tot
        if sw <= 0.5:
            continue
        cv.create_rectangle(x, 6, x + sw, h - 20, fill=col, outline="white")
        if sw > 34:
            cv.create_text(x + sw / 2, (h - 14) / 2 + 3, text="%.1f" % (val / LITRE), fill="white", font=("Arial", 9, "bold"))
        x += sw
    lx = 6
    for name, val, col in segs:
        cv.create_rectangle(lx, h - 14, lx + 9, h - 5, fill=col, outline="")
        cv.create_text(lx + 12, h - 10, anchor="w", text="%s %.1f L" % (name, val / LITRE), fill="#444", font=("Arial", 8))
        lx += 12 + 7 * len("%s %.1f L" % (name, val / LITRE)) + 10


def draw_sheets(cv, sheets, w):
    cv.delete("all")
    if not sheets:
        return 10
    pad = 12
    s = (w - 2 * pad) / max(sh["w"] for sh in sheets)
    y = pad
    for n, sh in enumerate(sheets, 1):
        cv.create_text(pad, y, anchor="nw", fill="#333", font=("Arial", 10, "bold"),
                       text="Sheet %d  -  %.0f x %.0f mm  -  %.0f%% used%s" % (
                           n, sh["w"], sh["h"], sh["used"] * 100, "   (OVERSIZE PART)" if sh["oversize"] else ""))
        y += 18
        cv.create_rectangle(pad, y, pad + sh["w"] * s, y + sh["h"] * s, fill="#f4efe6", outline="#888")
        for it in sh["items"]:
            x0, y0 = pad + it["x"] * s, y + it["y"] * s
            cv.create_rectangle(x0, y0, x0 + it["pw"] * s, y0 + it["ph"] * s, fill="#e8c99a", outline="#222")
            for c in _placed_cutouts(it):
                if c[0] == "circle":
                    cv.create_oval(pad + (c[1] - c[3]) * s, y + (c[2] - c[3]) * s, pad + (c[1] + c[3]) * s,
                                   y + (c[2] + c[3]) * s, fill="#f4efe6", outline="#c0392b")
                else:
                    cv.create_rectangle(pad + c[1] * s, y + c[2] * s, pad + (c[1] + c[3]) * s, y + (c[2] + c[4]) * s,
                                        fill="#f4efe6", outline="#c0392b")
            if it["pw"] * s > 60 and it["ph"] * s > 26:
                cv.create_text(x0 + 4, y0 + 3, anchor="nw", font=("Arial", 8), fill="#222",
                               text="%s\n%.0f x %.0f" % (it["label"], it["part"]["w"], it["part"]["h"]))
        y += sh["h"] * s + 22
    return y


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------
def F(key, label):
    return ("f", key, label, None)


def I(key, label):
    return ("i", key, label, None)


def B(key, label):
    return ("b", key, label, None)


def C(key, label, choices):
    return ("c", key, label, choices)


SECTIONS = [
    ("Box size (outside, mm)", [F("width", "Width"), F("height", "Height"), F("depth", "Depth"),
                                C("style", "Construction", ["inset", "capped"])]),
    ("Material thickness (mm)", [F("t_side", "Top / bottom / sides"), F("t_baffle_layer", "Baffle (per layer)"),
                                 I("baffle_layers", "Baffle layers"), F("t_back", "Back")]),
    ("Driver(s)", [I("n_drivers", "Number of drivers"), F("cutout_d", "Cut-out diameter"),
                   F("basket_d", "Flange diameter"), F("mount_depth", "Mounting depth"),
                   F("driver_disp_l", "Displacement each (L)"), F("driver_x_off", "Shift X"), F("driver_y_off", "Shift Y")]),
    ("Slot port", [B("port_on", "Slot port on"),
                   C("port_shape", "Port shape", ["straight", "L"]),
                   C("port_wall", "Slot runs along", ["bottom", "top", "left", "right"]),
                   C("port_corner", "L-port corner", ["square", "45 outer", "45 both"]),
                   F("port_h", "Slot opening height"), B("port_full", "Slot spans full width"),
                   F("port_w", "Slot width"), F("port_off", "Slot offset"), F("port_t", "Divider / cheek thickness"),
                   B("port_auto", "Auto length from tuning"), F("tune_hz", "Tuning (Hz)"),
                   F("port_len", "Port length (seg 1)"), F("port_len2", "Port length (seg 2)"),
                   B("port_through_baffle", "Baffle counts as port length"),
                   F("end_k", "End correction (x radius)")]),
    ("Bracing", [I("brace_n", "Number of braces"), F("brace_a", "Brace size A"), F("brace_b", "Brace size B"),
                 C("brace_axis", "Brace runs along", ["x", "y", "z"]), F("brace_pos", "Position 0..1")]),
    ("Sheet / cutting", [F("sheet_w", "Sheet length"), F("sheet_h", "Sheet width"), F("kerf", "Saw kerf"),
                         F("margin", "Edge margin")]),
]


class App:
    def __init__(self, root):
        self.root = root
        self.root.withdraw()  # Hide until splash done
        self.root.title(APP_NAME)
        self.root.geometry("1400x900")
        self.root.minsize(1100, 700)

        self.p = Params()
        self.d = None
        self.parts = []
        self.sheets = []
        self.view = View()
        self.vars = {}
        self.entries = {}
        self.click_edits = {}
        self.tooltips = {}
        self._busy = False
        self._after = None
        self._drag = None
        self.dirty = False
        self.project_path = None
        self.project_name = "Untitled"

        self.mode = tk.StringVar(value="solid")
        self.explode = tk.DoubleVar(value=0.0)
        self.show_air = tk.BooleanVar(value=True)
        self.hide = {g: tk.BooleanVar(value=(g in ("right", "back"))) for g in PANEL_GROUPS + ["port", "brace"]}
        self.sec_view = tk.StringVar(value="side")
        self.sec_pos = tk.DoubleVar(value=300.0)
        self.target_var = tk.StringVar(value="75")
        self.axis_var = tk.StringVar(value="depth")
        self.free_build_mode = tk.BooleanVar(value=False)

        self.logo_path = self._find_logo()
        self._show_splash()

    def _find_logo(self):
        for name in ("logo.png", "logo1.png", "logo2.png", "logo2.jpeg"):
            p = Path(__file__).parent / name
            if p.exists():
                return str(p)
        return None

    def _show_splash(self):
        self.splash = SplashScreen(self.root, self.logo_path)
        self.root.after(100, self._init_after_splash)

    def _init_after_splash(self):
        self.splash.update_status("Loading geometry engine...")
        self.root.after(50, self._init_ui)

    def _init_ui(self):
        self.splash.update_status("Building interface...")
        self.splash.update_status("Loading project list...")
        self._build_main_ui()
        self.root.after(50, self._show_home)

    def _show_home(self):
        self.splash.close()
        HomeScreen(
            self.root,
            on_new=self._on_new_project,
            on_open=self._on_open_project,
            on_settings=self._open_settings,
            on_quit=self._on_quit,
            logo_path=self.logo_path,
        )

    def _on_new_project(self, wizard_result=None):
        self.p = Params()
        self.d = None
        self.parts = []
        self.sheets = []
        self.project_path = None
        self.project_name = "Untitled"
        self.dirty = False
        if wizard_result:
            self._apply_wizard_preset(wizard_result)
        self._create_main_window()
        self._show_root()
        self.sync_vars_from_params()
        self.update_all()

    def _show_root(self):
        self.root.deiconify()
        try:
            self.root.state("zoomed")
        except tk.TclError:
            try:
                self.root.attributes("-zoomed", True)
            except tk.TclError:
                pass
        self.root.update_idletasks()
        try:
            self._pw.sashpos(0, max(440, int(self.root.winfo_width() * 0.27)))
        except Exception:
            pass

    def _apply_wizard_preset(self, wiz):
        self.project_name = wiz["name"]
        ptype = wiz["type"]
        preset = wiz["preset"]

        if preset == "small":
            base = dict(width=450, height=350, depth=300, n_drivers=1, cutout_d=180, basket_d=210, mount_depth=100, driver_disp_l=0.8)
        elif preset == "medium":
            base = dict(width=600, height=420, depth=400, n_drivers=1, cutout_d=280, basket_d=315, mount_depth=150, driver_disp_l=1.5)
        elif preset == "large":
            base = dict(width=800, height=550, depth=500, n_drivers=1, cutout_d=380, basket_d=420, mount_depth=200, driver_disp_l=3.0)
        else:
            base = {}

        if ptype == "sealed":
            base.update(port_on=False)
        elif ptype == "ported_round":
            base.update(port_on=True, port_shape="straight", port_wall="bottom", port_h=50, port_w=100, port_t=18, port_len=200, port_auto=True, tune_hz=35)
        elif ptype == "ported_slot":
            base.update(port_on=True, port_shape="straight", port_wall="bottom", port_h=45, port_w=200, port_t=18, port_len=250, port_auto=True, tune_hz=32)
        elif ptype == "free":
            base.update(port_on=False)

        for k, v in base.items():
            if hasattr(self.p, k):
                setattr(self.p, k, v)

    def _on_open_project(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(
                title="Open Project",
                initialdir=str(get_documents_dir() / "projects"),
                filetypes=[("SubBox Project", "*.json")]
            )
        if not path:
            return
        try:
            with open(path, "r") as fh:
                data = json.load(fh)
            self.p = params_from_dict(data)
            self.project_path = Path(path)
            self.project_name = self.project_path.stem
            self.dirty = False
        except Exception as e:
            messagebox.showerror("Error", f"Could not load project: {e}")
            return
        self._create_main_window()
        self._show_root()
        self.sync_vars_from_params()
        self.update_all()

    def _create_main_window(self):
        self._build_main_ui()
        self._setup_bindings()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_main_ui(self):
        # Clear any existing widgets
        for w in self.root.winfo_children():
            w.destroy()

        # Menu bar
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="New Project", command=self._new_project_wizard, accelerator="Ctrl+N")
        file_menu.add_command(label="Open Project...", command=self._on_open_project, accelerator="Ctrl+O")
        file_menu.add_separator()
        file_menu.add_command(label="Save", command=self._save_project, accelerator="Ctrl+S")
        file_menu.add_command(label="Save As...", command=self._save_project_as, accelerator="Ctrl+Shift+S")
        file_menu.add_separator()
        file_menu.add_command(label="Export PDF", command=self._export_pdf, accelerator="Ctrl+P")
        file_menu.add_command(label="Export All...", command=self.export_all)
        file_menu.add_separator()
        file_menu.add_command(label="Home Screen", command=self._show_home_from_main)
        file_menu.add_command(label="Quit", command=self._on_close)

        edit_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Edit", menu=edit_menu)
        edit_menu.add_command(label="Reset to Defaults", command=self.reset_defaults)
        edit_menu.add_command(label="Solver...", command=self._show_solver_dialog)
        edit_menu.add_command(label="Settings...", command=self._open_settings)

        view_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="View", menu=view_menu)
        view_menu.add_command(label="3D View", command=lambda: self.nb.select(0))
        view_menu.add_command(label="Sections", command=lambda: self.nb.select(1))
        view_menu.add_command(label="Cut List", command=lambda: self.nb.select(2))
        view_menu.add_command(label="Sheet Layout", command=lambda: self.nb.select(3))

        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="About / Readme", command=self._open_settings)  # opens settings at about tab
        help_menu.add_command(label="Check for Updates...", command=lambda: messagebox.showinfo("Updates", "No update mechanism implemented."))

        # Toolbar
        toolbar = ttk.Frame(self.root)
        toolbar.pack(fill="x", padx=4, pady=4)

        ttk.Button(toolbar, text="New", command=self._new_project_wizard, width=8).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Open", command=self._on_open_project, width=8).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Save", command=self._save_project, width=8).pack(side="left", padx=2)
        ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(toolbar, text="Export PDF", command=self._export_pdf, width=10).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Export All", command=self.export_all, width=10).pack(side="left", padx=2)
        ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(toolbar, text="Solver", command=self._show_solver_dialog, width=8).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Settings", command=self._open_settings, width=8).pack(side="left", padx=2)

        # Project name label
        self.title_label = ttk.Label(toolbar, text=f"  {self.project_name}", font=("Arial", 11, "bold"))
        self.title_label.pack(side="left", padx=20)

        # Dirty indicator
        self.dirty_label = ttk.Label(toolbar, text="", foreground="#cc3300", font=("Arial", 9, "bold"))
        self.dirty_label.pack(side="left")

        # Main paned window
        pw = ttk.PanedWindow(self.root, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=4, pady=(0, 4))

        self._pw = pw
        left = ttk.Frame(pw, width=440)
        right = ttk.Frame(pw)
        pw.add(left, weight=0)
        pw.add(right, weight=1)

        # Left panel - parameters with ClickEdit
        cv = tk.Canvas(left, width=420, highlightthickness=0, bg="#fafafa")
        sb = ttk.Scrollbar(left, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        win_id = cv.create_window((0, 0), window=inner, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win_id, width=e.width))   # inner panel always as wide as the bar
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._param_canvas = cv

        def wheel(e):
            cv.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")
        cv.bind("<Enter>", lambda e: (cv.bind_all("<MouseWheel>", wheel), cv.bind_all("<Button-4>", wheel), cv.bind_all("<Button-5>", wheel)))
        cv.bind("<Leave>", lambda e: (cv.unbind_all("<MouseWheel>"), cv.unbind_all("<Button-4>"), cv.unbind_all("<Button-5>")))

        # Build parameter sections with ClickEdit
        self._build_param_sections(inner)

        # Solver frame
        sol = ttk.LabelFrame(inner, text="Solver: hit a target NET volume")
        sol.pack(fill="x", padx=6, pady=8)
        sol.columnconfigure(1, weight=1)
        ttk.Label(sol, text="Target net (L)").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        ClickEdit(sol, self.target_var, step=1.0, decimals=1, min_val=1, tooltip="Target net internal volume in litres").grid(row=0, column=1, sticky="ew", padx=4, pady=2)
        ttk.Label(sol, text="Change dimension").grid(row=1, column=0, sticky="w", padx=4, pady=2)
        axis_combo = ttk.Combobox(sol, textvariable=self.axis_var, values=["width", "height", "depth"], state="readonly", width=10)
        axis_combo.grid(row=1, column=1, sticky="ew", padx=4, pady=2)
        ttk.Button(sol, text="Solve", command=self.solve).grid(row=2, column=0, columnspan=2, pady=6)
        ttk.Label(sol, text="Tip: with Auto length on, the port adjusts to keep tuning on target.", foreground="#666", justify="left").grid(row=3, column=0, columnspan=2, padx=8, pady=4)

        # Right panel
        self._build_right_panel(right)

    def _build_param_sections(self, parent):
        # Tooltip definitions
        tooltips = {
            "width": "Outside box width in mm",
            "height": "Outside box height in mm",
            "depth": "Outside box depth in mm",
            "style": "Construction style: inset = baffle/back between sides; capped = full-size panels",
            "t_side": "Thickness of top, bottom, and side panels (mm)",
            "t_baffle_layer": "Thickness of one baffle layer (mm)",
            "baffle_layers": "Number of baffle layers (2 = double baffle for extra strength)",
            "t_back": "Back panel thickness (mm)",
            "n_drivers": "Number of drivers in this enclosure",
            "cutout_d": "Cut-out hole diameter for driver (mm)",
            "basket_d": "Driver flange/basket outer diameter (mm) - for clearance check",
            "mount_depth": "How far the driver motor extends into the box (mm)",
            "driver_disp_l": "Driver displacement in litres (motor + basket volume)",
            "driver_x_off": "Horizontal offset of driver(s) from center (mm)",
            "driver_y_off": "Vertical offset of driver(s) from center (mm)",
            "port_on": "Enable slot port",
            "port_shape": "Port shape: straight = one run; L = runs back along the wall, then turns through a 45 degree corner into the box. Seg 1 longer than the box depth means it goes to the back panel.",
            "port_wall": "Which wall the slot runs along",
            "port_corner": "Corner of the L port. square = plain 90 degree bend. 45 outer = triangular wedge in the outside corner. 45 both = wedge outside and the inside corner of the divider cut at 45 too, so the channel keeps the same width all the way round the bend.",
            "port_h": "Slot opening height (air gap) in mm",
            "port_full": "Slot spans full internal width/height of chosen wall",
            "port_w": "Slot width (span) if not full",
            "port_off": "Slot offset from wall start if not full",
            "port_t": "Divider and cheek panel thickness (mm)",
            "port_len": "First segment length from baffle (mm)",
            "port_len2": "Leg 2 length: how far the port runs from the wall into the box after the 45 degree corner (L-port only)",
            "port_auto": "Auto-calculate port length from tuning frequency",
            "tune_hz": "Target tuning frequency in Hz",
            "port_through_baffle": "Count baffle thickness as part of port length",
            "end_k": "End correction multiplier (1.46 = 0.85 flanged + 0.61 free)",
            "brace_n": "Number of internal braces",
            "brace_a": "Brace cross-section size A (mm)",
            "brace_b": "Brace cross-section size B (mm)",
            "brace_axis": "Brace orientation axis (x = width, y = height, z = depth)",
            "brace_pos": "Brace position along free axis (0..1)",
            "sheet_w": "Sheet goods length (mm, typically 2440)",
            "sheet_h": "Sheet goods width (mm, typically 1220)",
            "kerf": "Saw blade kerf width (mm)",
            "margin": "Edge margin around sheet (mm)",
        }

        # Required fields for basic calculation
        required_fields = {
            "width", "height", "depth", "style",
            "t_side", "t_baffle_layer", "baffle_layers", "t_back",
            "n_drivers", "cutout_d", "basket_d", "mount_depth", "driver_disp_l",
        }
        # Port-required fields (when port_on is True)
        port_required_fields = {
            "port_on", "port_h", "port_t", "port_w", "port_full", "tune_hz", "port_auto", "port_len",
        }

        base = Params()
        for title, rows in SECTIONS:
            lf = ttk.LabelFrame(parent, text=title)
            lf.pack(fill="x", padx=6, pady=5)
            lf.columnconfigure(1, weight=1)

            for r, (kind, key, label, choices) in enumerate(rows):
                # Label with tooltip icon and required indicator
                label_frame = ttk.Frame(lf)
                label_frame.grid(row=r, column=0, sticky="w", padx=4, pady=2)

                is_required = key in required_fields or (key in port_required_fields and getattr(base, "port_on", True))
                display_label = label + (" *" if is_required else "")
                lbl = ttk.Label(label_frame, text=display_label, foreground="#cc3300" if is_required else "black")
                lbl.pack(side="left")
                tip = tooltips.get(key, "")
                if tip:
                    q = ttk.Label(label_frame, text=" ⓘ", foreground="#4a9eff", cursor="question_arrow", font=("Arial", 9))
                    q.pack(side="left")
                    Tooltip(q, tip)

                if kind == "b":
                    var = tk.BooleanVar(value=getattr(base, key))
                    w = ttk.Checkbutton(lf, variable=var, command=self.schedule)
                    w.grid(row=r, column=1, sticky="e", padx=4, pady=2)
                elif kind == "c":
                    var = tk.StringVar(value=getattr(base, key))
                    w = ttk.Combobox(lf, textvariable=var, values=choices, state="readonly", width=12)
                    w.bind("<<ComboboxSelected>>", lambda e: self.schedule())
                    w.grid(row=r, column=1, sticky="e", padx=4, pady=2)
                else:
                    var = tk.StringVar(value=str(getattr(base, key)))
                    # Use ClickEdit for numeric fields
                    step = 1.0 if kind == "f" else 1
                    decimals = 1 if kind == "f" else 0
                    min_val = 0.1 if kind == "f" else 0
                    ce = ClickEdit(lf, var, step=step, decimals=decimals, min_val=min_val, tooltip=tip)
                    ce.grid(row=r, column=1, sticky="e", padx=4, pady=2)
                    w = ce
                    self.click_edits[key] = ce

                var.trace_add("write", lambda *a: self.schedule())
                self.vars[key] = var
                self.entries[key] = (w, kind)

    def _build_right_panel(self, parent):
        # Header with NET volume and info
        top = ttk.Frame(parent)
        top.pack(fill="x", padx=6, pady=4)

        self.big = ttk.Label(top, text="NET -- L", font=("Arial", 22, "bold"), foreground="#2d6da3")
        self.big.pack(side="left")

        self.info = ttk.Label(top, text="", justify="left", font=("Arial", 9))
        self.info.pack(side="left", padx=15)

        # Volume bar
        self.bar = tk.Canvas(parent, height=44, highlightthickness=0, bg="#f0f0f0")
        self.bar.pack(fill="x", padx=6, pady=2)

        # Warnings
        self.warn = ttk.Label(parent, text="", foreground="#b03020", justify="left", wraplength=1000, font=("Arial", 9))
        self.warn.pack(fill="x", padx=8, pady=4)

        # Notebook tabs
        self.nb = ttk.Notebook(parent)
        self.nb.pack(fill="both", expand=True, padx=6, pady=4)

        # 3D View tab
        t3 = ttk.Frame(self.nb)
        self.nb.add(t3, text="3D View")
        self._build_3d_tab(t3)

        # Sections tab
        ts = ttk.Frame(self.nb)
        self.nb.add(ts, text="Sections")
        self._build_sections_tab(ts)

        # Cut List tab
        tc = ttk.Frame(self.nb)
        self.nb.add(tc, text="Cut List")
        self.txt = tk.Text(tc, font=("Consolas", 10), wrap="none", bg="#fafafa")
        self.txt.pack(fill="both", expand=True, padx=4, pady=4)

        # Sheet Layout tab
        th = ttk.Frame(self.nb)
        self.nb.add(th, text="Sheet Layout")
        self.csheet = tk.Canvas(th, bg="#eef1f4", highlightthickness=0)
        self.csheet.pack(fill="both", expand=True, padx=4, pady=4)
        self.csheet.bind("<Configure>", lambda e: self.redraw_sheets())

        # Free Build tab
        tf = ttk.Frame(self.nb)
        self.nb.add(tf, text="Free Build")
        self._build_free_build_tab(tf)

    def _build_free_build_tab(self, parent):
        # Toolbar
        ctl = ttk.Frame(parent)
        ctl.pack(fill="x", padx=4, pady=4)
        ttk.Label(ctl, text="Free Build Mode - Drag pieces to design custom enclosures", font=("Arial", 10, "bold")).pack(side="left", padx=4)
        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(ctl, text="Add Box", command=lambda: self._fb_add_piece("box"), width=10).pack(side="left", padx=2)
        ttk.Button(ctl, text="Add Divider", command=lambda: self._fb_add_piece("divider"), width=10).pack(side="left", padx=2)
        ttk.Button(ctl, text="Add Port", command=lambda: self._fb_add_piece("port"), width=10).pack(side="left", padx=2)
        ttk.Button(ctl, text="Clear", command=self._fb_clear, width=8).pack(side="left", padx=2)
        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(ctl, text="Compute Volume", command=self._fb_compute, width=12).pack(side="left", padx=2)
        ttk.Button(ctl, text="Export Cut List", command=self._fb_export, width=12).pack(side="left", padx=2)

        # Canvas
        self.fb_canvas = tk.Canvas(parent, bg="#eef1f4", highlightthickness=0)
        self.fb_canvas.pack(fill="both", expand=True, padx=4, pady=4)
        self.fb_canvas.bind("<Configure>", lambda e: self._fb_redraw())
        self.fb_canvas.bind("<ButtonPress-1>", self._fb_on_press)
        self.fb_canvas.bind("<B1-Motion>", self._fb_on_drag)
        self.fb_canvas.bind("<ButtonRelease-1>", self._fb_on_release)
        self.fb_canvas.bind("<Double-Button-1>", self._fb_on_double_click)
        self.fb_canvas.bind("<MouseWheel>", self._fb_on_wheel)
        self.fb_canvas.bind("<Button-4>", self._fb_on_wheel)
        self.fb_canvas.bind("<Button-5>", self._fb_on_wheel)

        # Free build state
        self.fb_pieces = []  # list of dicts: type, x, y, w, h, etc.
        self.fb_selected = None
        self.fb_drag_offset = None
        self.fb_view = {"x": 0, "y": 0, "zoom": 1.0}

        ttk.Label(parent, text="Double-click piece to edit | Right-click for context menu | Scroll to zoom",
                  foreground="#666", font=("Arial", 8)).pack(side="bottom", pady=4)

    def _fb_add_piece(self, ptype):
        cx = -self.fb_view["x"] + self.fb_canvas.winfo_width() // 2
        cy = -self.fb_view["y"] + self.fb_canvas.winfo_height() // 2
        piece = {"type": ptype, "x": cx, "y": cy, "w": 200, "h": 150, "t": 18}
        if ptype == "divider":
            piece["w"] = 20
        elif ptype == "port":
            piece["w"] = 60
            piece["h"] = 300
        self.fb_pieces.append(piece)
        self._fb_redraw()

    def _fb_clear(self):
        self.fb_pieces.clear()
        self.fb_selected = None
        self._fb_redraw()

    def _fb_compute(self):
        messagebox.showinfo("Free Build", "Volume computation for free-build mode not yet implemented.\nUse the main parametric designer for accurate volume calculations.")

    def _fb_export(self):
        messagebox.showinfo("Free Build", "Cut list export for free-build mode not yet implemented.")

    def _fb_redraw(self):
        c = self.fb_canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        vx, vy, vz = self.fb_view["x"], self.fb_view["y"], self.fb_view["zoom"]

        # Draw grid
        grid_size = 50 * vz
        for i in range(int(-vx / grid_size) - 1, int((w - vx) / grid_size) + 2):
            x = vx + i * grid_size
            c.create_line(x, 0, x, h, fill="#ddd")
        for i in range(int(-vy / grid_size) - 1, int((h - vy) / grid_size) + 2):
            y = vy + i * grid_size
            c.create_line(0, y, w, y, fill="#ddd")

        # Draw pieces
        for i, pc in enumerate(self.fb_pieces):
            x = vx + pc["x"] * vz
            y = vy + pc["y"] * vz
            pw = pc["w"] * vz
            ph = pc["h"] * vz
            color = {"box": "#e8a87c", "divider": "#7ca8e8", "port": "#a8e87c"}.get(pc["type"], "#ccc")
            if pc is self.fb_selected:
                color = "#ff6666"
            c.create_rectangle(x, y, x + pw, y + ph, fill=color, outline="#333", width=2, tags=("piece", f"p{i}"))
            c.create_text(x + pw/2, y + ph/2, text=f"{pc['type']}\n{pc['w']:.0f}x{pc['h']:.0f}", font=("Arial", 8), tags=("piece", f"p{i}"))

    def _fb_on_press(self, e):
        vx, vy, vz = self.fb_view["x"], self.fb_view["y"], self.fb_view["zoom"]
        cx, cy = (e.x - vx) / vz, (e.y - vy) / vz
        for i, pc in enumerate(self.fb_pieces):
            if pc["x"] <= cx <= pc["x"] + pc["w"] and pc["y"] <= cy <= pc["y"] + pc["h"]:
                self.fb_selected = pc
                self.fb_drag_offset = (cx - pc["x"], cy - pc["y"])
                self._fb_redraw()
                return
        self.fb_selected = None
        self._fb_redraw()

    def _fb_on_drag(self, e):
        if self.fb_selected is None or self.fb_drag_offset is None:
            return
        vx, vy, vz = self.fb_view["x"], self.fb_view["y"], self.fb_view["zoom"]
        cx, cy = (e.x - vx) / vz, (e.y - vy) / vz
        self.fb_selected["x"] = cx - self.fb_drag_offset[0]
        self.fb_selected["y"] = cy - self.fb_drag_offset[1]
        self._fb_redraw()

    def _fb_on_release(self, e):
        self.fb_drag_offset = None

    def _fb_on_double_click(self, e):
        if self.fb_selected is None:
            return
        # Simple edit dialog
        dlg = tk.Toplevel(self.root)
        dlg.title("Edit Piece")
        dlg.transient(self.root)
        dlg.grab_set()
        ttk.Label(dlg, text="Width:").grid(row=0, column=0, padx=5, pady=5)
        w_var = tk.StringVar(value=str(self.fb_selected["w"]))
        ttk.Entry(dlg, textvariable=w_var, width=10).grid(row=0, column=1, padx=5, pady=5)
        ttk.Label(dlg, text="Height:").grid(row=1, column=0, padx=5, pady=5)
        h_var = tk.StringVar(value=str(self.fb_selected["h"]))
        ttk.Entry(dlg, textvariable=h_var, width=10).grid(row=1, column=1, padx=5, pady=5)
        ttk.Label(dlg, text="Thickness:").grid(row=2, column=0, padx=5, pady=5)
        t_var = tk.StringVar(value=str(self.fb_selected["t"]))
        ttk.Entry(dlg, textvariable=t_var, width=10).grid(row=2, column=1, padx=5, pady=5)
        def apply():
            try:
                self.fb_selected["w"] = float(w_var.get())
                self.fb_selected["h"] = float(h_var.get())
                self.fb_selected["t"] = float(t_var.get())
                self._fb_redraw()
                dlg.destroy()
            except ValueError:
                messagebox.showerror("Error", "Invalid number", parent=dlg)
        ttk.Button(dlg, text="OK", command=apply).grid(row=3, column=0, columnspan=2, pady=10)

    def _fb_on_wheel(self, e):
        up = getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4
        factor = 1.1 if up else 1/1.1
        self.fb_view["zoom"] = max(0.1, min(5.0, self.fb_view["zoom"] * factor))
        self._fb_redraw()

    def _build_3d_tab(self, parent):
        ctl = ttk.Frame(parent)
        ctl.pack(fill="x", padx=4, pady=4)

        for n in ("iso", "front3d", "front", "side", "top", "back"):
            btn_text = {"front3d": "Front 3D"}.get(n, n.title())
            ttk.Button(ctl, text=btn_text, width=9, command=lambda n=n: self.set_view(n)).pack(side="left", padx=2)

        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=6)

        ttk.Radiobutton(ctl, text="Solid", variable=self.mode, value="solid", command=self.redraw).pack(side="left", padx=4)
        ttk.Radiobutton(ctl, text="X-ray", variable=self.mode, value="xray", command=self.redraw).pack(side="left", padx=4)

        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=6)

        ttk.Checkbutton(ctl, text="Show port air", variable=self.show_air, command=self.redraw).pack(side="left", padx=4)

        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=6)

        ttk.Label(ctl, text="Explode:").pack(side="left", padx=(4, 2))
        ttk.Scale(ctl, from_=0, to=200, variable=self.explode, command=lambda v: self.redraw(), length=140).pack(side="left", padx=2)

        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=6)

        ttk.Label(ctl, text="Hide:").pack(side="left", padx=2)
        for g in PANEL_GROUPS + ["port", "brace"]:
            ttk.Checkbutton(ctl, text=g.title(), variable=self.hide[g], command=self.redraw).pack(side="left", padx=2)

        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=6)

        ttk.Checkbutton(ctl, text="Free Build", variable=self.free_build_mode, command=self.on_free_build_toggle).pack(side="left", padx=4)

        self.c3 = tk.Canvas(parent, bg="#eef1f4", highlightthickness=0)
        self.c3.pack(fill="both", expand=True, padx=4, pady=4)
        self.c3.bind("<Configure>", lambda e: self.redraw())

        # Mouse bindings
        self.c3.bind("<ButtonPress-1>", self.on_press)
        self.c3.bind("<B1-Motion>", self.on_rotate)
        self.c3.bind("<ButtonPress-2>", self.on_press)
        self.c3.bind("<B2-Motion>", self.on_pan)
        self.c3.bind("<ButtonPress-3>", self.on_press)
        self.c3.bind("<B3-Motion>", self.on_pan)
        self.c3.bind("<MouseWheel>", self.on_wheel)
        self.c3.bind("<Button-4>", self.on_wheel)
        self.c3.bind("<Button-5>", self.on_wheel)
        self.c3.bind("<Double-Button-1>", self.on_3d_double_click)
        self.c3.bind("<Shift-ButtonPress-1>", self.on_3d_shift_click)

        ttk.Label(parent, text="LMB drag = rotate  |  MMB/RMB drag = pan  |  Wheel = zoom  |  Double-click = reset  |  Shift+Click = add panel (Free Build)",
                  foreground="#666", font=("Arial", 8)).pack(side="bottom", pady=4)

    def _build_sections_tab(self, parent):
        sc = ttk.Frame(parent)
        sc.pack(fill="x", padx=4, pady=4)

        for n, t in (("side", "Side (cut at X)"), ("top", "Top (cut at Y)"), ("front", "Front (cut at Z)")):
            ttk.Radiobutton(sc, text=t, variable=self.sec_view, value=n, command=self.on_sec_view).pack(side="left", padx=6)

        ttk.Separator(sc, orient="vertical").pack(side="left", fill="y", padx=8)

        self.sec_scale = ttk.Scale(sc, from_=0, to=600, variable=self.sec_pos, command=lambda v: self.redraw_section(), length=400)
        self.sec_scale.pack(side="left", padx=8)

        self.sec_lbl = ttk.Label(sc, text="", font=("Arial", 10, "bold"))
        self.sec_lbl.pack(side="left", padx=8)

        self.csec = tk.Canvas(parent, bg="white", highlightthickness=0)
        self.csec.pack(fill="both", expand=True, padx=4, pady=4)
        self.csec.bind("<Configure>", lambda e: self.redraw_section())

    def _setup_bindings(self):
        self.root.bind_all("<Control-n>", lambda e: self._new_project_wizard())
        self.root.bind_all("<Control-o>", lambda e: self._on_open_project())
        self.root.bind_all("<Control-s>", lambda e: self._save_project())
        self.root.bind_all("<Control-Shift-S>", lambda e: self._save_project_as())
        self.root.bind_all("<Control-p>", lambda e: self._export_pdf())

    def _new_project_wizard(self):
        wizard = ProjectWizard(self.root, self._on_new_project, self.logo_path, parent=self.root)
        self.root.wait_window(wizard.window)
        if not wizard.cancelled:
            self._on_new_project(wizard.result_params)

    def _show_home_from_main(self):
        self.root.withdraw()
        HomeScreen(
            self.root,
            on_new=self._on_new_project,
            on_open=self._on_open_project,
            on_settings=self._open_settings,
            on_quit=self._on_quit,
            logo_path=self.logo_path,
        )

    def _open_settings(self):
        SettingsDialog(self.root)

    def _show_solver_dialog(self):
        # Simple solver dialog
        dlg = tk.Toplevel(self.root)
        dlg.title("Volume Solver")
        dlg.geometry("360x220")
        dlg.transient(self.root)
        dlg.grab_set()

        ttk.Label(dlg, text="Target NET Volume (L):", font=("Arial", 11)).pack(pady=10)
        target_var = tk.StringVar(value=self.target_var.get())
        ClickEdit(dlg, target_var, step=1.0, decimals=1, min_val=1).pack(pady=5)

        ttk.Label(dlg, text="Adjust Dimension:", font=("Arial", 11)).pack(pady=10)
        axis_var = tk.StringVar(value=self.axis_var.get())
        ttk.Combobox(dlg, textvariable=axis_var, values=["width", "height", "depth"], state="readonly", width=15).pack(pady=5)

        def do_solve():
            try:
                target = float(target_var.get().replace(",", "."))
                val, d = solve_dimension(self.p, axis_var.get(), target)
            except (ValueError, DesignError) as e:
                messagebox.showwarning("Solver", str(e), parent=dlg)
                return
            self.set_var(axis_var.get(), float(round(val, 1)))
            self.update_all()
            dlg.destroy()

        ttk.Button(dlg, text="Solve & Apply", command=do_solve).pack(pady=15)
        ttk.Button(dlg, text="Cancel", command=dlg.destroy).pack()

    def _save_project(self):
        if self.project_path:
            self._write_project(self.project_path)
        else:
            self._save_project_as()

    def _save_project_as(self):
        path = filedialog.asksaveasfilename(
            title="Save Project",
            initialdir=str(get_documents_dir() / "projects"),
            initialfile=f"{self.project_name}.json",
            defaultextension=".json",
            filetypes=[("SubBox Project", "*.json")]
        )
        if path:
            self._write_project(Path(path))

    def _write_project(self, path):
        data = params_to_dict(self.p)
        data["name"] = self.project_name
        try:
            with open(path, "w") as fh:
                json.dump(data, fh, indent=2)
            self.project_path = Path(path)
            self.project_name = self.project_path.stem
            self.title_label.config(text=f"  {self.project_name}")
            self.dirty = False
            self._update_dirty_indicator()
            self._generate_preview()
        except Exception as e:
            messagebox.showerror("Error", f"Could not save: {e}")

    def _generate_preview(self):
        if self.d is None:
            return
        try:
            from PIL import Image, ImageDraw
            # Render a small preview image
            img = Image.new("RGB", (400, 300), "#eef1f4")
            draw = ImageDraw.Draw(img)
            # We can't easily use the 3D renderer here without a canvas,
            # so create a simple 2D representation
            w, h = img.size
            # Draw box outline
            scale = min(w, h) / max(self.p.width, self.p.height, self.p.depth) * 0.6
            cx, cy = w // 2, h // 2
            # Simple isometric projection
            def proj(x, y, z):
                return (cx + (x - y) * 0.5 * scale, cy - (x + y) * 0.25 * scale - z * scale)
            # Just save a placeholder for now
            draw.rectangle([50, 50, 350, 250], outline="#4a9eff", width=2)
            draw.text((60, 60), f"{self.project_name}", fill="#333")
            draw.text((60, 90), f"{self.p.width:.0f}×{self.p.height:.0f}×{self.p.depth:.0f} mm", fill="#666")
            if self.p.port_on:
                draw.text((60, 110), f"Port: {self.p.port_shape} on {self.p.port_wall}", fill="#666")
            draw.text((60, 130), f"NET: {self.d.vol['net']/LITRE:.1f} L", fill="#2d6da3")
            preview_dir = get_app_data_dir() / "previews"
            preview_dir.mkdir(exist_ok=True)
            img.save(preview_dir / f"{self.project_path.stem}_preview.png")
        except Exception:
            pass

    def _export_pdf(self):
        if self.d is None:
            messagebox.showwarning("Export PDF", "Fix design errors first.")
            return
        if FPDF is None:
            messagebox.showerror("Export PDF", "fpdf2 not installed.\nRun: pip install fpdf2")
            return
        path = filedialog.asksaveasfilename(
            title="Export PDF",
            initialdir=str(get_documents_dir()),
            initialfile=f"{self.project_name}_docs.pdf",
            defaultextension=".pdf",
            filetypes=[("PDF Document", "*.pdf")]
        )
        if not path:
            return
        try:
            pdf = PDFExport(self.d)
            pdf.export(path)
            messagebox.showinfo("Export PDF", f"Documentation saved to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export PDF", f"Failed: {e}")

    def _on_close(self):
        if self.dirty:
            res = messagebox.askyesnocancel(
                "Unsaved Changes",
                f"Project '{self.project_name}' has unsaved changes.\n\nSave before closing?",
                default=messagebox.YES
            )
            if res is None:  # Cancel
                return
            if res:  # Yes
                self._save_project()
                if self.dirty:  # Save failed
                    return
        self._on_quit()

    def _on_quit(self):
        self.root.quit()
        self.root.destroy()

    def _update_dirty_indicator(self):
        if self.dirty:
            self.dirty_label.config(text="● UNSAVED")
        else:
            self.dirty_label.config(text="")

    # ----------------------------------------------------- parameters I/O
    def sync_vars_from_params(self):
        self._busy = True
        try:
            for key, var in self.vars.items():
                v = getattr(self.p, key)
                var.set(bool(v) if isinstance(v, bool) else (("%g" % v) if isinstance(v, float) else str(v)))
            for key, ce in self.click_edits.items():
                ce._update_display()
        finally:
            self._busy = False

    def read_params(self):
        p = replace(self.p)
        bad = False
        for key, var in self.vars.items():
            w, kind = self.entries[key]
            try:
                raw = var.get()
                if kind == "b":
                    val = bool(raw)
                elif kind == "c":
                    val = str(raw)
                elif kind == "i":
                    val = int(float(str(raw).replace(",", ".")))
                else:
                    val = float(str(raw).replace(",", "."))
                setattr(p, key, val)
                if kind in ("f", "i"):
                    # Handle ClickEdit widgets specially
                    if hasattr(w, 'label'):  # ClickEdit
                        w.label.config(foreground="black")
                    else:
                        w.config(bg="white")
            except Exception:
                bad = True
                if kind in ("f", "i"):
                    if hasattr(w, 'label'):  # ClickEdit
                        w.label.config(foreground="#cc3300")
                    else:
                        w.config(bg="#ffd0d0")
        return p, bad

    def set_var(self, key, value):
        self._busy = True
        try:
            v = self.vars[key]
            v.set(("%.2f" % value).rstrip("0").rstrip(".") if isinstance(value, float) else value)
            if key in self.click_edits:
                self.click_edits[key]._update_display()
        finally:
            self._busy = False

    def schedule(self, *a):
        if self._busy:
            return
        if self._after is not None:
            try:
                self.root.after_cancel(self._after)
            except Exception:
                pass
        self._after = self.root.after(100, self.update_all)
        self.dirty = True
        self._update_dirty_indicator()

    def update_all(self):
        self._after = None
        self.p, bad = self.read_params()
        p = self.p

        def state(key, on):
            w, kind = self.entries[key]
            try:
                if hasattr(w, 'set_state'):
                    w.set_state(on)
                elif kind == "c":
                    w.config(state="readonly" if on else "disabled")
                else:
                    w.config(state="normal" if on else "disabled")
            except Exception:
                pass

        state("port_len", not (p.port_on and p.port_auto))
        state("port_w", p.port_on and not p.port_full)
        state("port_off", p.port_on and not p.port_full)
        is_l_port = p.port_on and getattr(p, "port_shape", "straight") == "L"
        state("port_corner", is_l_port)
        state("port_len2", is_l_port and not p.port_auto)

        try:
            d = resolve(p)
        except DesignError as e:
            self.d = None
            self.big.config(text="NET -- L")
            self.info.config(text="")
            self.warn.config(text=str(e))
            self.c3.delete("all")
            self.csec.delete("all")
            return

        self.d = d
        if p.port_on and p.port_auto:
            self.set_var("port_len", float(d.p.port_len))
            self.p.port_len = d.p.port_len
            if getattr(p, "port_shape", "straight") == "L":
                self.set_var("port_len2", float(d.p.port_len2))
                self.p.port_len2 = d.p.port_len2

        self.parts = make_parts(d)
        self.sheets = nest(self.parts, p.sheet_w, p.sheet_h, p.kerf, p.margin)

        v = d.vol
        self.big.config(text="NET %.2f L" % (v["net"] / LITRE))

        naive = (v["cavity"][0] * v["cavity"][1] * v["cavity"][2]) / LITRE
        lines = ["Inside %.0f x %.0f x %.0f mm  |  gross %.2f L  |  lost: port %.2f L, drivers %.2f L, braces %.2f L"
                 % (v["cavity"][0], v["cavity"][1], v["cavity"][2], naive,
                    (v["port_air"] + v["port_walls"]) / LITRE, v["drivers"] / LITRE, max(0.0, v["braces"] - v["overlap"]) / LITRE)]
        if p.port_on:
            t = d.tune
            shape = getattr(p, "port_shape", "straight")
            if shape == "L":
                lines.append("Port %s, %s wall, turn %s | %sx%s mm | seg1: %.0f mm, seg2: %.0f mm | tuned %.1f Hz (target %.1f Hz)"
                             % (shape, p.port_wall, getattr(p, "port_turn", "left"), t["pw"], p.port_h, p.port_len, p.port_len2, t["fb"], p.tune_hz))
            else:
                lines.append("Port %s, %s wall | %sx%s mm | %.0f mm | tuned %.1f Hz (target %.1f Hz)"
                             % (shape, p.port_wall, t["pw"], p.port_h, p.port_len, t["fb"], p.tune_hz))
        self.info.config(text="\n".join(lines))

        warn_text = "\n".join("! " + w for w in d.warnings)
        if bad:
            warn_text += ("\n" if warn_text else "") + "Some fields have invalid numbers."
        self.warn.config(text=warn_text)

        draw_volume_bar(self.bar, d, max(300, self.bar.winfo_width()), 44)

        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", cutlist_text(d, self.parts))

        self.on_sec_view(keep=True)
        self.redraw()
        self.redraw_sheets()

    # ----------------------------------------------------------- drawing
    def redraw(self, *a):
        if self.d is None:
            return
        w = max(200, self.c3.winfo_width())
        h = max(200, self.c3.winfo_height())
        hidden = {g for g, v in self.hide.items() if v.get()}
        draw_scene(self.c3, self.d, self.view, w, h, mode=self.mode.get(), hidden=hidden,
                   explode=float(self.explode.get()), show_air=self.show_air.get())

    def set_view(self, name):
        self.view.preset(name)
        self.redraw()

    def on_press(self, e):
        self._drag = (e.x, e.y)

    def on_rotate(self, e):
        if self._drag is None:
            return
        dx, dy = e.x - self._drag[0], e.y - self._drag[1]
        self._drag = (e.x, e.y)
        self.view.yaw += dx * 0.5
        self.view.pitch = max(-89.0, min(89.0, self.view.pitch + dy * 0.5))
        self.redraw()

    def on_pan(self, e):
        if self._drag is None:
            return
        self.view.px += e.x - self._drag[0]
        self.view.py += e.y - self._drag[1]
        self._drag = (e.x, e.y)
        self.redraw()

    def on_wheel(self, e):
        up = getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4
        self.view.zoom = max(0.2, min(6.0, self.view.zoom * (1.1 if up else 1 / 1.1)))
        self.redraw()

    def on_3d_double_click(self, e):
        """Handle double-click on 3D view - check for dimension label clicks"""
        if self.d is None:
            return
        # Check if click is on a dimension hit area
        items = self.c3.find_overlapping(e.x - 2, e.y - 2, e.x + 2, e.y + 2)
        for item in items:
            tags = self.c3.gettags(item)
            if "dim_hit" in tags:
                # Find the param_key tag
                for tag in tags:
                    if tag in ("width", "height", "depth"):
                        self._edit_dimension_from_3d(tag)
                        return
        # Not on a dimension - reset to iso view
        self.set_view("iso")

    def _edit_dimension_from_3d(self, param_key):
        """Open edit dialog for a dimension clicked in 3D view"""
        if self.d is None:
            return
        current_val = getattr(self.p, param_key)
        dlg = tk.Toplevel(self.root)
        dlg.title(f"Edit {param_key.capitalize()}")
        dlg.geometry("300x150")
        dlg.transient(self.root)
        dlg.grab_set()
        ttk.Label(dlg, text=f"{param_key.capitalize()} (mm):", font=("Arial", 11)).pack(pady=15)
        var = tk.StringVar(value=str(current_val))
        ClickEdit(dlg, var, step=1.0, decimals=1, min_val=10).pack(pady=10)
        def apply():
            try:
                val = float(var.get().replace(",", "."))
                self.set_var(param_key, val)
                self.update_all()
                dlg.destroy()
            except ValueError:
                messagebox.showerror("Error", "Invalid number", parent=dlg)
        ttk.Button(dlg, text="OK", command=apply).pack(pady=10)
        ttk.Button(dlg, text="Cancel", command=dlg.destroy).pack()

    def on_free_build_toggle(self):
        """Handle Free Build mode toggle in 3D view"""
        if self.free_build_mode.get():
            # Show a message about how to use free build
            messagebox.showinfo("Free Build Mode",
                "Free Build Mode enabled.\n\n"
                "Click on the ground plane (bottom face) in the 3D view to add a panel.\n"
                "The panel will be added as a custom piece and the design will be recalculated.\n\n"
                "Use the Explode slider to separate pieces for easier clicking.",
                parent=self.root)

    def on_3d_canvas_click(self, e):
        """Handle click on 3D canvas for Free Build mode"""
        if not self.free_build_mode.get() or self.d is None:
            return
        # For now, we'll add a simple panel at the clicked position
        # This is a placeholder - full implementation would project the click to 3D world coords
        # and add a panel item to the design
        pass

    def on_3d_shift_click(self, e):
        """Handle Shift+Click on 3D view for Free Build mode - add a panel at click position"""
        if not self.free_build_mode.get() or self.d is None:
            return
        # Project the 2D canvas click to 3D ground plane (Z=0)
        # This is a simplified projection - in reality we'd need to ray-cast
        # For now, add a panel at the center of the box
        try:
            self._fb_add_box_at_center()
            self.update_all()
        except Exception as ex:
            messagebox.showwarning("Free Build", f"Could not add panel: {ex}", parent=self.root)

    def _fb_add_box_at_center(self):
        """Add a simple box panel at the center of the design for free build"""
        if self.d is None:
            return
        # Add a custom box piece to the design
        # This is a simplified implementation - in reality we'd project the click to 3D
        cx = self.p.width / 2
        cy = self.p.height / 2
        cz = 0
        # Create a small box item
        new_item = {
            "kind": "box",
            "x": cx - 100,
            "y": cy - 100,
            "z": 0,
            "w": 200,
            "h": 200,
            "d": 200,
            "t": self.p.t_side,
            "label": f"Custom {len(self.parts)+1}",
        }
        self.parts.append(new_item)

    def on_sec_view(self, keep=False):
        if self.d is None:
            return
        lo, hi = section_range(self.d, self.sec_view.get())
        self.sec_scale.config(from_=lo, to=hi)
        cur = float(self.sec_pos.get())
        if not keep or not (lo <= cur <= hi):
            cur = (lo + hi) / 2.0
            if self.sec_view.get() == "side":
                if self.d.slot_rect:
                    cur = (self.d.slot_rect[0] + self.d.slot_rect[2]) / 2.0
                elif self.d.drivers:
                    cur = self.d.drivers[0][0]
            self.sec_pos.set(cur)
        self.redraw_section()

    def redraw_section(self, *a):
        if self.d is None:
            return
        pos = float(self.sec_pos.get())
        self.sec_lbl.config(text="%.0f mm" % pos)
        draw_section(self.csec, self.d, self.sec_view.get(), pos, max(200, self.csec.winfo_width()),
                     max(200, self.csec.winfo_height()))

    def redraw_sheets(self, *a):
        if self.d is None:
            return
        self.sheets = nest(self.parts, self.p.sheet_w, self.p.sheet_h, self.p.kerf, self.p.margin)
        draw_sheets(self.csheet, self.sheets, max(300, self.csheet.winfo_width()))

    # ------------------------------------------------------------ actions
    def solve(self):
        try:
            target = float(self.target_var.get().replace(",", "."))
            val, d = solve_dimension(self.p, self.axis_var.get(), target)
        except (ValueError, DesignError) as e:
            messagebox.showwarning("Solver", str(e))
            return
        self.set_var(self.axis_var.get(), float(round(val, 1)))
        self.update_all()

    def reset_defaults(self):
        self.p = Params()
        self.sync_vars_from_params()
        self.update_all()

    def open_project(self):
        self._on_open_project()

    def _need_design(self):
        if self.d is None:
            messagebox.showwarning("Export", "Fix the design errors first.")
            return False
        return True

    def export_txt(self, path=None):
        if not self._need_design():
            return
        path = path or filedialog.asksaveasfilename(defaultextension=".txt", initialfile="subbox_cutlist.txt")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(cutlist_text(self.d, self.parts))

    def export_csv(self, path=None):
        if not self._need_design():
            return
        path = path or filedialog.asksaveasfilename(defaultextension=".csv", initialfile="subbox_cutlist.csv")
        if path:
            write_csv(path, self.parts)

    def export_svg(self, path=None):
        if not self._need_design():
            return
        path = path or filedialog.asksaveasfilename(defaultextension=".svg", initialfile="subbox_sheets.svg")
        if path:
            write_svg(path, self.sheets)

    def export_dxf(self, path=None):
        if not self._need_design():
            return
        path = path or filedialog.asksaveasfilename(defaultextension=".dxf", initialfile="subbox_sheets.dxf")
        if path:
            write_dxf(path, self.sheets)

    def export_all(self):
        if not self._need_design():
            return
        folder = filedialog.askdirectory(title="Export everything to folder")
        if not folder:
            return
        j = lambda n: os.path.join(folder, n)
        self.export_txt(j("subbox_cutlist.txt"))
        self.export_csv(j("subbox_cutlist.csv"))
        self.export_svg(j("subbox_sheets.svg"))
        self.export_dxf(j("subbox_sheets.dxf"))
        self._export_pdf_to(j("subbox_docs.pdf"))
        with open(j("subbox_project.json"), "w") as fh:
            json.dump(params_to_dict(self.p), fh, indent=2)
        messagebox.showinfo("Export", "Saved 6 files to\n" + folder)

    def _export_pdf_to(self, path):
        if FPDF is None:
            return
        try:
            pdf = PDFExport(self.d)
            pdf.export(path)
        except Exception:
            pass


def main():
    if tk is None:
        print("tkinter is not installed.  On Debian/Ubuntu:  sudo apt install python3-tk")
        sys.exit(1)

    # Hide console on Windows
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass

    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
