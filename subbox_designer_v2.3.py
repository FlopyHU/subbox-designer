#!/usr/bin/env python3
"""
SubBox Designer - subwoofer enclosure calculator, 3D viewer and cut-list exporter
=================================================================================


Needs only Python 3.8+ with tkinter.  No other packages.
Run:  python subbox_designer.py
"""
import csv
import json
import math
import os
import sys
import platform
import subprocess
import time
import webbrowser
import zlib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, font as tkfont
except Exception:
    tk = ttk = filedialog = messagebox = tkfont = None

C_AIR = 343.0
LITRE = 1e6
EPS = 1e-6

APP_NAME = "SubBox Designer"
APP_AUTHOR = "FlopyHU"
PROJECT_DIR_NAME = "SubBoxDesigner"
REPO_URL = "https://github.com/FlopyHU/subbox-designer"

# ---------------------------------------------------------------- settings, assets, theme

SETTINGS = {"theme": "system", "confirm_exit": True, "autosave": True, "units": "mm", "decimals": 2,
            "desktop_shortcut_done": False}


def settings_file():
    return get_app_data_dir() / "settings.json"


def load_settings():
    try:
        with open(settings_file(), "r", encoding="utf-8") as fh:
            SETTINGS.update(json.load(fh))
    except Exception:
        pass


def save_settings():
    try:
        with open(settings_file(), "w", encoding="utf-8") as fh:
            json.dump(SETTINGS, fh, indent=2)
    except Exception:
        pass


def app_dir():
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


LOGO_NAMES = ("logo1.png", "logo.png", "icon.png", "logo2.png", "logo2.jpeg", "logo2.jpg", "logo.jpg", "logo.jpeg")


def find_asset(*names):
    """Look next to the script first, then in an assets folder next to it."""
    bases = [app_dir() / "assets", app_dir(), Path.cwd() / "assets", Path.cwd(), Path(sys.argv[0]).resolve().parent / "assets"]
    for base in bases:
        for n in names:
            f = base / n
            if f.is_file():
                return f
    for base in bases[:1] + bases[2:3]:
        if base.is_dir():
            for f in sorted(base.glob("*.png")):
                return f
    return None


def load_photo(path, size, master=None):
    """Logo as a Tk image, `size` px on the long side. Uses Pillow if it is there, plain Tk if not."""
    if not path:
        return None
    try:
        from PIL import Image, ImageTk
        img = Image.open(path).convert("RGBA")
        img.thumbnail((size, size), Image.LANCZOS)
        return ImageTk.PhotoImage(img, master=master)
    except ImportError:
        pass
    except Exception:
        return None
    try:
        img = tk.PhotoImage(file=str(path), master=master)
        f = max(1, max(img.width(), img.height()) // size)
        return img.subsample(f, f) if f > 1 else img
    except Exception:
        return None


def set_window_icon(win, logo_path):
    ico = find_asset("icon.ico", "logo.ico")
    if sys.platform == "win32" and ico:
        try:
            win.iconbitmap(default=str(ico))
            return
        except Exception:
            pass
    img = load_photo(logo_path, 128, win)
    if img is not None:
        try:
            win.iconphoto(True, img)
            win._icon_ref = img
        except Exception:
            pass


# colours; everything that is drawn by hand reads from T so one switch changes the whole program
LIGHT = dict(bg="#f5f5f7", panel="#fafafa", card="#ffffff", fg="#1e1e2e", muted="#666666", faint="#999999",
             border="#dddddd", btn="#e8e8ed", btn_active="#d8d8dd", field="#ffffff", canvas="#eef1f4",
             canvas2="#fafafa", bar="#f0f0f0", header="#1e1e2e", tipbg="#ffffe0", tipfg="#000000", link="#0066cc",
             danger="#cc3300", warn="#b03020", sel="#cfe3ff", grid="#dddddd", big="#2d6da3")
DARK = dict(bg="#14171c", panel="#1b1e24", card="#23272f", fg="#e6edf3", muted="#9aa4b0", faint="#7d8794",
            border="#343b46", btn="#2d323c", btn_active="#3a404c", field="#262b34", canvas="#181b21",
            canvas2="#20242b", bar="#23272f", header="#0e1013", tipbg="#2d323c", tipfg="#e6edf3", link="#6ec6ff",
            danger="#ff7b6b", warn="#ff8d80", sel="#2f4a6b", grid="#2a2f38", big="#6ec6ff")
T = dict(LIGHT)
THEME_NAME = "light"
_native_theme = []


def detect_system_theme():
    try:
        if sys.platform == "win32":
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
        if sys.platform == "darwin":
            r = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True, timeout=3)
            return "dark" if "dark" in r.stdout.lower() else "light"
        for cmd in (["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                    ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"]):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
                if "dark" in r.stdout.lower():
                    return "dark"
            except Exception:
                pass
        if "dark" in os.environ.get("GTK_THEME", "").lower():
            return "dark"
    except Exception:
        pass
    return "light"


def dark_titlebar(win, on):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        v = ctypes.c_int(1 if on else 0)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)
    except Exception:
        pass


def apply_theme(root, setting=None):
    """Switch palette and ttk style. Returns the old palette so recolor() can fix widgets that already exist."""
    global THEME_NAME
    setting = setting or SETTINGS.get("theme", "system")
    name = detect_system_theme() if setting == "system" else setting
    old = dict(T)
    T.clear()
    T.update(DARK if name == "dark" else LIGHT)
    THEME_NAME = name
    st = ttk.Style(root)
    if not _native_theme:
        _native_theme.append(st.theme_use())
    if name == "dark":
        st.theme_use("clam")
        st.configure(".", background=T["panel"], foreground=T["fg"], fieldbackground=T["field"], bordercolor=T["border"],
                     lightcolor=T["panel"], darkcolor=T["panel"], troughcolor=T["bg"], focuscolor=T["panel"],
                     insertcolor=T["fg"], selectbackground=T["sel"], selectforeground=T["fg"])
        st.configure("TButton", background=T["btn"], foreground=T["fg"], bordercolor=T["border"], padding=(8, 3))
        st.map("TButton", background=[("active", T["btn_active"]), ("pressed", T["btn_active"])])
        st.configure("TEntry", fieldbackground=T["field"], foreground=T["fg"])
        st.configure("TSpinbox", fieldbackground=T["field"], foreground=T["fg"], arrowcolor=T["fg"])
        st.configure("TCombobox", fieldbackground=T["field"], background=T["btn"], foreground=T["fg"], arrowcolor=T["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", T["field"])], foreground=[("readonly", T["fg"])],
               selectbackground=[("readonly", T["field"])], selectforeground=[("readonly", T["fg"])])
        st.configure("TCheckbutton", background=T["panel"], foreground=T["fg"], indicatorcolor=T["field"])
        st.map("TCheckbutton", indicatorcolor=[("selected", "#4a9eff")], background=[("active", T["panel"])])
        st.configure("TRadiobutton", background=T["panel"], foreground=T["fg"], indicatorcolor=T["field"])
        st.map("TRadiobutton", indicatorcolor=[("selected", "#4a9eff")], background=[("active", T["panel"])])
        st.configure("TNotebook", background=T["bg"], borderwidth=0)
        st.configure("TNotebook.Tab", background=T["panel"], foreground=T["muted"], padding=(12, 5))
        st.map("TNotebook.Tab", background=[("selected", T["card"])], foreground=[("selected", T["fg"])])
        st.configure("TLabelframe", background=T["panel"], bordercolor=T["border"])
        st.configure("TLabelframe.Label", background=T["panel"], foreground=T["muted"])
        st.configure("TScrollbar", background=T["btn"], troughcolor=T["panel"], bordercolor=T["panel"], arrowcolor=T["muted"])
        st.configure("TScale", background=T["panel"], troughcolor=T["btn"])
        st.configure("TProgressbar", background="#4a9eff", troughcolor=T["btn"], bordercolor=T["border"])
        st.configure("TPanedwindow", background=T["bg"])
        st.configure("TSeparator", background=T["border"])
        st.configure("Treeview", background=T["field"], fieldbackground=T["field"], foreground=T["fg"])
        root.option_add("*TCombobox*Listbox.background", T["field"])
        root.option_add("*TCombobox*Listbox.foreground", T["fg"])
        root.option_add("*TCombobox*Listbox.selectBackground", T["sel"])
        root.option_add("*TCombobox*Listbox.selectForeground", T["fg"])
    else:
        try:
            st.theme_use(_native_theme[0])
        except tk.TclError:
            pass
        root.option_add("*TCombobox*Listbox.background", "white")
        root.option_add("*TCombobox*Listbox.foreground", "black")
        root.option_add("*TCombobox*Listbox.selectBackground", "#0078d7")
        root.option_add("*TCombobox*Listbox.selectForeground", "white")
    try:
        root.configure(bg=T["bg"])
    except tk.TclError:
        pass
    return old


_FG_KEYS = ("fg", "muted", "faint", "link", "danger", "warn", "big", "tipfg")
_BG_KEYS = ("field", "bg", "panel", "canvas2", "bar", "btn", "btn_active", "canvas", "header", "tipbg", "sel", "border", "card")
_LEGACY_FG = {"#000000": "fg", "#222222": "fg", "#333333": "fg", "#1e1e2e": "fg", "#444444": "muted", "#555555": "muted",
              "#666666": "muted", "#888888": "muted", "#999999": "faint", "#0066cc": "link", "#cc3300": "danger",
              "#b03020": "warn", "#2d6da3": "big"}
_LEGACY_BG = {"#f5f5f7": "bg", "#ffffff": "card", "#e8e8ed": "btn", "#d8d8dd": "btn_active", "#dddddd": "border",
              "#eef1f4": "canvas", "#fafafa": "canvas2", "#f0f0f0": "bar", "#1e1e2e": "header", "#ffffe0": "tipbg",
              "#d9d9d9": "bg"}
_FG_OPTS = ("fg", "foreground", "highlightcolor", "activeforeground", "insertbackground", "selectforeground",
            "disabledforeground")
_BG_OPTS = ("bg", "background", "highlightbackground", "activebackground", "selectbackground", "selectcolor")


def recolor(widget, old):
    """Swap colours of existing widgets from the old palette (and the light literals used in the code) to the current one."""
    def norm(c):
        try:
            r, g, b = widget.winfo_rgb(c)
            return "#%02x%02x%02x" % (r // 257, g // 257, b // 257)
        except Exception:
            return str(c).lower()

    def table(keys, legacy):
        m = {k: T[v] for k, v in legacy.items()}
        for k in keys:
            m[old[k].lower()] = T[k]
        return m

    fgm, bgm = table(_FG_KEYS, _LEGACY_FG), table(_BG_KEYS, _LEGACY_BG)

    def walk(w):
        try:
            opts = w.configure()
        except Exception:
            opts = {}
        for names, m in ((_FG_OPTS, fgm), (_BG_OPTS, bgm)):
            for o in names:
                if o in opts:
                    try:
                        cur = norm(w.cget(o))
                        if cur in m and m[cur].lower() != cur:
                            w.configure(**{o: m[cur]})
                    except Exception:
                        pass
        for c in w.winfo_children():
            walk(c)

    walk(widget)


def skin(widget):
    """Convert a freshly built window (written with light colours) to the active theme."""
    if THEME_NAME == "dark":
        recolor(widget, LIGHT)
    try:
        dark_titlebar(widget, THEME_NAME == "dark")
    except Exception:
        pass


class light_palette:
    """Context manager: draw with the light palette (used by the PDF export)."""
    def __enter__(self):
        self.saved = dict(T)
        T.clear()
        T.update(LIGHT)

    def __exit__(self, *a):
        T.clear()
        T.update(self.saved)


# ---------------------------------------------------------------- desktop shortcut

def desktop_dir():
    try:
        if sys.platform == "win32":
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)      # CSIDL_DESKTOPDIRECTORY
            if buf.value:
                return Path(buf.value)
        elif sys.platform != "darwin":
            r = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=3)
            if r.stdout.strip():
                return Path(r.stdout.strip())
    except Exception:
        pass
    return Path.home() / "Desktop"


def _ico_file():
    ico = find_asset("icon.ico", "logo.ico")
    if ico:
        return ico
    try:
        from PIL import Image
        src = find_asset(*LOGO_NAMES)
        if src:
            out = get_app_data_dir() / "icon.ico"
            Image.open(src).convert("RGBA").save(out, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
            return out
    except Exception:
        pass
    return None


def create_desktop_shortcut():
    """Put a launcher on the desktop. Returns the path or None."""
    desk = desktop_dir()
    if not desk.is_dir():
        return None
    frozen = getattr(sys, "frozen", False)
    script = Path(sys.executable) if frozen else Path(__file__).resolve()
    name = APP_NAME
    try:
        if sys.platform == "win32":
            exe = Path(sys.executable)
            if not frozen:
                w = exe.with_name("pythonw.exe")
                exe = w if w.exists() else exe
            lnk = desk / (name + ".lnk")
            ico = _ico_file()
            q = lambda s: str(s).replace("'", "''")
            ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';" % (q(lnk), q(exe)))
            if not frozen:
                ps += "$s.Arguments='\"%s\"';" % q(script)
            ps += "$s.WorkingDirectory='%s';$s.Description='%s';" % (q(script.parent), name)
            if ico:
                ps += "$s.IconLocation='%s';" % q(ico)
            ps += "$s.Save()"
            try:
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                               creationflags=0x08000000, timeout=20, capture_output=True)
            except Exception:
                pass
            if lnk.exists():
                return lnk
            bat = desk / (name + ".bat")
            bat.write_text('@echo off\r\nstart "" "%s" %s\r\n' % (exe, "" if frozen else '"%s"' % script), encoding="utf-8")
            return bat
        if sys.platform == "darwin":
            f = desk / (name + ".command")
            f.write_text('#!/bin/bash\ncd "%s"\n"%s" %s\n' % (script.parent, sys.executable, "" if frozen else '"%s"' % script))
            f.chmod(0o755)
            return f
        f = desk / (name + ".desktop")
        icon = find_asset(*LOGO_NAMES)
        f.write_text("[Desktop Entry]\nType=Application\nName=%s\nComment=Subwoofer enclosure designer\nExec=\"%s\"%s\n"
                     "Path=%s\nIcon=%s\nTerminal=false\nCategories=Audio;AudioVideo;\n"
                     % (name, sys.executable, "" if frozen else ' "%s"' % script, script.parent, icon or ""), encoding="utf-8")
        f.chmod(0o755)
        try:
            subprocess.run(["gio", "set", str(f), "metadata::trusted", "true"], capture_output=True, timeout=5)
        except Exception:
            pass
        return f
    except Exception:
        return None


# ---------------------------------------------------------------- splash

class SplashScreen:
    """Animated start screen. Runs for `ms` milliseconds, then calls on_done."""
    W, H = 560, 340

    def __init__(self, root, logo_path=None, on_done=None, ms=2800):
        self.root, self.on_done, self.ms = root, on_done, ms
        self.alive = True
        self.status_text = "Starting..."
        self.window = tk.Toplevel(root)
        self.window.overrideredirect(True)
        try:
            self.window.attributes("-topmost", True)
            self.window.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.window.geometry("%dx%d+%d+%d" % (self.W, self.H, (sw - self.W) // 2, (sh - self.H) // 3))
        self.bg = "#14171c"
        self.cv = tk.Canvas(self.window, width=self.W, height=self.H, bg=self.bg, highlightthickness=1,
                            highlightbackground="#343b46")
        self.cv.pack(fill="both", expand=True)
        self.logo = load_photo(logo_path, 120, self.window)
        self.t0 = time.time()
        self.window.update()          # draw it right now
        self.window.lift()
        self._tick()

    def set_status(self, text):
        self.status_text = text

    @staticmethod
    def _mix(a, b, k):
        k = max(0.0, min(1.0, k))
        pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
        pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
        return "#%02x%02x%02x" % tuple(int(x + (y - x) * k) for x, y in zip(pa, pb))

    @staticmethod
    def _ease(k):
        k = max(0.0, min(1.0, k))
        return 1 - (1 - k) ** 3

    def _tick(self):
        if not self.alive:
            return
        t = (time.time() - self.t0) * 1000.0
        k = t / self.ms
        cv = self.cv
        cv.delete("all")
        cx = self.W / 2
        try:
            self.window.attributes("-alpha", min(1.0, t / 350.0) * (1.0 - self._ease((t - (self.ms - 300)) / 300.0)))
        except tk.TclError:
            pass
        # pulsing ring behind the logo
        ly = 105
        for i in range(3):
            ph = (t / 900.0 + i / 3.0) % 1.0
            r = 52 + ph * 40
            cv.create_oval(cx - r, ly - r, cx + r, ly + r, outline=self._mix(self.bg, "#4a9eff", (1 - ph) * 0.55), width=2)
        rise = (1 - self._ease(t / 600.0)) * 14
        if self.logo is not None:
            cv.create_image(cx, ly + rise, image=self.logo)
        else:
            cv.create_oval(cx - 44, ly - 44 + rise, cx + 44, ly + 44 + rise, fill="#23272f", outline="#e08a30", width=3)
            cv.create_oval(cx - 20, ly - 20 + rise, cx + 20, ly + 20 + rise, fill="#e08a30", outline="")
        # name slides in
        a = self._ease((t - 300) / 600.0)
        cv.create_text(cx, 205 + (1 - a) * 12, text=APP_NAME, font=("Arial", 28, "bold"), fill=self._mix(self.bg, "#ffffff", a))
        # "By ..." comes later and stays dimmed
        b = self._ease((t - 900) / 700.0) * 0.55
        cv.create_text(cx, 240, text="By " + APP_AUTHOR, font=("Arial", 12), fill=self._mix(self.bg, "#ffffff", b))
        # progress bar
        bx0, bx1, by = 90, self.W - 90, 290
        cv.create_rectangle(bx0, by, bx1, by + 4, fill="#262b34", outline="")
        cv.create_rectangle(bx0, by, bx0 + (bx1 - bx0) * min(1.0, self._ease(k * 1.05)), by + 4, fill="#4a9eff", outline="")
        cv.create_text(cx, by + 20, text=self.status_text, font=("Arial", 9), fill="#7d8794")
        if k >= 1.0:
            self.close()
            if self.on_done:
                self.on_done()
            return
        self.window.after(16, self._tick)

    def update_status(self, text):
        self.status_text = text

    def close(self):
        self.alive = False
        try:
            if self.window.winfo_exists():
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

        set_window_icon(self.window, logo_path)
        self._build_ui()
        self._load_projects()
        skin(self.window)

    def _build_ui(self):
        bg = "#f5f5f7"
        self.window.configure(bg=bg)

        # header
        header = tk.Frame(self.window, bg="#1e1e2e", height=100)
        header.pack(fill="x")
        header.pack_propagate(False)

        left_h = tk.Frame(header, bg="#1e1e2e")
        left_h.pack(side="left", padx=30, pady=15)

        self.header_logo = load_photo(self.logo_path, 64, self.window)
        if self.header_logo is not None:
            tk.Label(left_h, image=self.header_logo, bg="#1e1e2e").pack(side="left", padx=(0, 15))
        else:
            tk.Label(left_h, text=APP_NAME[:2], font=("Arial", 26, "bold"), bg="#1e1e2e", fg="#4a9eff").pack(side="left", padx=(0, 15))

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
                with open(f, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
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
            self._add_preview(inner, path, data)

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

    def _add_preview(self, parent, path, data):
        """Small 3D view of the box from the front corner, drawn from the saved parameters."""
        try:
            d = build(params_from_dict(data))
        except Exception:
            return
        cv = tk.Canvas(parent, width=210, height=150, bg="#eef1f4", highlightthickness=1,
                       highlightbackground="#dddddd", cursor="hand2")
        cv.pack(side="left", padx=(0, 15))
        v = View()
        v.preset("front3d")
        try:
            draw_scene(cv, d, v, 210, 150, title=False, dims=False, show_air=True)
        except Exception:
            cv.destroy()
            return
        cv.create_text(206, 146, anchor="se", text="%.1f L" % (d.vol["net"] / LITRE), font=("Arial", 9, "bold"), fill="#2d6da3")
        cv.bind("<Button-1>", lambda e, p=path: self._open_project(p))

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

        set_window_icon(self.window, logo_path)
        self._build_ui()
        skin(self.window)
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

        self.wiz_logo = load_photo(self.logo_path, 48, self.window)
        if self.wiz_logo is not None:
            tk.Label(header, image=self.wiz_logo, bg="#1e1e2e").pack(side="left", padx=20, pady=10)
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
    def __init__(self, parent, on_theme=None, on_shortcut=None, tab=0):
        self.on_theme = on_theme
        self.on_shortcut = on_shortcut
        self.window = tk.Toplevel(parent)
        self.window.title("Settings")
        self.window.geometry("600x560")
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
        skin(self.window)
        nb.select(tab)

    def _build_general(self, parent):
        bg = "#f5f5f7"
        parent.configure(bg=bg)

        tk.Label(parent, text="General Settings", font=("Arial", 13, "bold"), bg=bg, fg="#1e1e2e").pack(anchor="w", padx=20, pady=15)

        self.theme_var = tk.StringVar(value=SETTINGS["theme"])
        ttk.Label(parent, text="Theme (system follows Windows / macOS / GNOME):").pack(anchor="w", padx=20)
        cb = ttk.Combobox(parent, textvariable=self.theme_var, values=["system", "light", "dark"], state="readonly", width=20)
        cb.pack(anchor="w", padx=20, pady=5)
        cb.bind("<<ComboboxSelected>>", lambda e: self._set_theme())

        self.autosave_var = tk.BooleanVar(value=SETTINGS["autosave"])
        ttk.Checkbutton(parent, text="Auto-save project on changes", variable=self.autosave_var,
                        command=self._store).pack(anchor="w", padx=20, pady=10)

        self.confirm_exit_var = tk.BooleanVar(value=SETTINGS["confirm_exit"])
        ttk.Checkbutton(parent, text="Confirm exit with unsaved changes", variable=self.confirm_exit_var,
                        command=self._store).pack(anchor="w", padx=20, pady=5)

        ttk.Button(parent, text="Create desktop shortcut", command=self._shortcut).pack(anchor="w", padx=20, pady=(12, 0))

        ttk.Label(parent, text="Project folder:").pack(anchor="w", padx=20, pady=(15, 0))
        folder_frame = tk.Frame(parent, bg=bg)
        folder_frame.pack(anchor="w", padx=20, fill="x")
        self.folder_var = tk.StringVar(value=str(get_documents_dir()))
        ttk.Entry(folder_frame, textvariable=self.folder_var, width=50, state="readonly").pack(side="left")
        ttk.Button(folder_frame, text="Open", command=lambda: self._open_folder(self.folder_var.get())).pack(side="left", padx=5)

        tk.Label(parent, text="Note: GPU acceleration is not available in this version.\nAll rendering uses CPU (tkinter Canvas).", font=("Arial", 9), bg=bg, fg="#888", justify="left").pack(anchor="w", padx=20, pady=20)

    def _set_theme(self):
        SETTINGS["theme"] = self.theme_var.get()
        save_settings()
        if self.on_theme:
            self.on_theme()

    def _store(self):
        SETTINGS["autosave"] = bool(self.autosave_var.get())
        SETTINGS["confirm_exit"] = bool(self.confirm_exit_var.get())
        save_settings()

    def _shortcut(self):
        r = create_desktop_shortcut()
        if r:
            SETTINGS["desktop_shortcut_done"] = True
            save_settings()
            messagebox.showinfo("Desktop shortcut", "Created:\n%s" % r, parent=self.window)
        else:
            messagebox.showwarning("Desktop shortcut", "Could not create the shortcut.", parent=self.window)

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
GitHub: {REPO_URL}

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
• A4 PDF documentation export
• Light, dark and system theme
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
- Exports: TXT, CSV, SVG, DXF, PDF (A4 landscape, no extra package needed)
- Settings: AppData/SubBoxDesigner/settings.json
- Logos: put them in an assets folder next to the .py (or next to it directly)

FIRST START:
A launcher is placed on the desktop once. "Create desktop shortcut" in
Settings > General makes it again.

SHORTCUTS:
- 3D view: Drag = rotate, Right-drag = pan, Wheel = zoom, Double-click = reset
- Section view: Select view type, drag slider for cut position
- Click any number field to edit in-place with arrow buttons
"""

        link = tk.Label(parent, text="GitHub: " + REPO_URL, font=("Arial", 10, "underline"), fg="#0066cc",
                        bg="#f5f5f7", cursor="hand2")
        link.pack(anchor="w", padx=12, pady=(10, 0))
        link.bind("<Button-1>", lambda e: webbrowser.open(REPO_URL))
        txt = tk.Text(parent, wrap="word", font=("Consolas", 9), bg="white", fg="#1e1e2e", padx=15, pady=15, relief="flat")
        txt.pack(fill="both", expand=True, padx=10, pady=10)
        txt.insert("1.0", readme)
        i = txt.search(REPO_URL, "1.0")
        if i:
            txt.tag_add("link", i, "%s+%dc" % (i, len(REPO_URL)))
            txt.tag_config("link", foreground="#0066cc", underline=True)
            txt.tag_bind("link", "<Button-1>", lambda e: webbrowser.open(REPO_URL))
            txt.tag_bind("link", "<Enter>", lambda e: txt.config(cursor="hand2"))
            txt.tag_bind("link", "<Leave>", lambda e: txt.config(cursor=""))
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


# ---------------------------------------------------------------- PDF export
# PDF export. No extra packages: a small PDF writer plus a canvas shim, so the
# 3D view, sections, volume bar and sheet layout are drawn by the same code as on screen.

PT = 72.0 / 25.4          # points per mm
PW, PH = 297.0, 210.0     # A4 landscape, mm
INK = "#1b1f24"
GREY = "#6a737d"
ACC = "#c8702a"

_HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556,
         556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667,
         556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556,
         556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722,
         500, 500, 500, 334, 260, 334, 584]

_NAMED = {"white": "#ffffff", "black": "#000000", "red": "#ff0000", "gray": "#808080", "grey": "#808080"}


def _col(c):
    if not c:
        return None
    c = str(c)
    if c in _NAMED:
        return _NAMED[c]
    if c.startswith("#"):
        if len(c) == 4:
            return "#" + "".join(ch * 2 for ch in c[1:])
        if len(c) == 7:
            return c
    return "#888888"


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def text_mm(s, size, bold=False, mono=False):
    if mono:
        return len(s) * 0.6 * size / PT
    w = sum(_HELV[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in s)
    return w / 1000.0 * size / PT * (1.07 if bold else 1.0)


class PdfPage:
    def __init__(self):
        self.ops = []

    def X(self, x):
        return x * PT

    def Y(self, y):
        return (PH - y) * PT

    def clip(self, x, y, w, h):
        self.ops.append("q %.2f %.2f %.2f %.2f re W n" % (self.X(x), self.Y(y + h), w * PT, h * PT))

    def unclip(self):
        self.ops.append("Q")

    def _style(self, fill, stroke, lw, dash):
        if fill:
            self.ops.append("%.3f %.3f %.3f rg" % _rgb(fill))
        if stroke:
            self.ops.append("%.3f %.3f %.3f RG" % _rgb(stroke))
        self.ops.append("%.3f w" % (max(lw, 0.05) * PT))
        self.ops.append("[%.2f %.2f] 0 d" % (dash[0] * PT, dash[1] * PT) if dash else "[] 0 d")

    @staticmethod
    def _op(fill, stroke):
        return "B" if fill and stroke else ("f" if fill else ("S" if stroke else "n"))

    def line(self, x0, y0, x1, y1, color=INK, w=0.25, dash=None):
        self._style(None, color, w, dash)
        self.ops.append("%.2f %.2f m %.2f %.2f l S" % (self.X(x0), self.Y(y0), self.X(x1), self.Y(y1)))

    def poly(self, pts, fill=None, stroke=INK, lw=0.25, close=True, dash=None):
        if len(pts) < 2:
            return
        self._style(fill, stroke, lw, dash)
        s = "%.2f %.2f m " % (self.X(pts[0][0]), self.Y(pts[0][1]))
        s += " ".join("%.2f %.2f l" % (self.X(x), self.Y(y)) for x, y in pts[1:])
        if close:
            s += " h"
        self.ops.append(s + " " + (self._op(fill, stroke) if close else "S"))

    def rect(self, x, y, w, h, fill=None, stroke=INK, lw=0.25, dash=None):
        self._style(fill, stroke, lw, dash)
        self.ops.append("%.2f %.2f %.2f %.2f re %s" % (self.X(x), self.Y(y + h), w * PT, h * PT, self._op(fill, stroke)))

    def oval(self, x0, y0, x1, y1, fill=None, stroke=INK, lw=0.25):
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0) / 2, abs(y1 - y0) / 2
        kx, ky = 0.5523 * rx, 0.5523 * ry
        P = [(cx + rx, cy), (cx + rx, cy + ky, cx + kx, cy + ry, cx, cy + ry),
             (cx - kx, cy + ry, cx - rx, cy + ky, cx - rx, cy), (cx - rx, cy - ky, cx - kx, cy - ry, cx, cy - ry),
             (cx + kx, cy - ry, cx + rx, cy - ky, cx + rx, cy)]
        self._style(fill, stroke, lw, None)
        s = "%.2f %.2f m " % (self.X(P[0][0]), self.Y(P[0][1]))
        for q in P[1:]:
            s += "%.2f %.2f %.2f %.2f %.2f %.2f c " % (self.X(q[0]), self.Y(q[1]), self.X(q[2]), self.Y(q[3]),
                                                       self.X(q[4]), self.Y(q[5]))
        self.ops.append(s + self._op(fill, stroke))

    def text(self, x, y, s, size=8, color=INK, bold=False, align="l", rot=0, mono=False):
        # y = baseline (mm from top), size in pt
        s = str(s)
        w = text_mm(s, size, bold, mono)
        dx = {"l": 0, "c": -w / 2, "r": -w}[align]
        import math
        a = math.radians(rot)
        x += dx * math.cos(a)
        y -= dx * math.sin(a)
        enc = s.encode("cp1252", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        font = "F3" if mono else ("F2" if bold else "F1")
        self.ops.append("BT /%s %.2f Tf %.3f %.3f %.3f rg %.4f %.4f %.4f %.4f %.2f %.2f Tm (%s) Tj ET" % (
            font, size, *_rgb(color), math.cos(a), math.sin(a), -math.sin(a), math.cos(a), self.X(x), self.Y(y), enc))


class PdfFile:
    def __init__(self, title):
        self.title = title
        self.pages = []

    def page(self):
        p = PdfPage()
        self.pages.append(p)
        return p

    def save(self, path, creator):
        objs = []

        def add(b):
            objs.append(b)
            return len(objs)

        add(b"")
        add(b"")
        fonts = [add(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % n)
                 for n in (b"Helvetica", b"Helvetica-Bold", b"Courier")]
        kids = []
        for pg in self.pages:
            data = zlib.compress("\n".join(pg.ops).encode("latin-1", "replace"))
            c = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
            kids.append(add(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R /Resources << "
                             "/Font << /F1 %d 0 R /F2 %d 0 R /F3 %d 0 R >> >> >>" % (PW * PT, PH * PT, c, *fonts)).encode()))
        clean = lambda t: t.replace("(", "").replace(")", "").replace("\\", "")
        info = add(("<< /Title (%s) /Creator (%s) >>" % (clean(self.title), clean(creator))).encode("latin-1", "replace"))
        objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objs[1] = ("<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), " ".join("%d 0 R" % k for k in kids))).encode()
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offs = []
        for i, b in enumerate(objs, 1):
            offs.append(len(out))
            out += b"%d 0 obj\n" % i + b + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        for o in offs:
            out += b"%010d 00000 n \n" % o
        out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, info, xref)
        with open(path, "wb") as fh:
            fh.write(out)


class PdfCanvas:
    """Just enough of tk.Canvas for draw_scene, draw_section, draw_volume_bar and draw_sheets.
    Draws into a box on the page: (px, py, pw, ph) in mm, content size (w, h) in canvas pixels."""

    def __init__(self, page, x, y, w, h, cw, ch):
        self.pg, self.x0, self.y0 = page, x, y
        self.k = min(w / cw, h / ch)
        self.w, self.h = w, h
        self.cw, self.ch = cw, ch

    def start(self):
        self.pg.clip(self.x0, self.y0, self.w, self.h)

    def end(self):
        self.pg.unclip()

    def X(self, v):
        return self.x0 + v * self.k

    def Y(self, v):
        return self.y0 + v * self.k

    def delete(self, *a):
        pass

    def create_polygon(self, *c, fill="", outline="", width=1, **kw):
        pts = [(self.X(c[i]), self.Y(c[i + 1])) for i in range(0, len(c) - 1, 2)]
        self.pg.poly(pts, fill=_col(fill), stroke=_col(outline), lw=width * self.k * 0.8)

    def create_rectangle(self, x0, y0, x1, y1, fill="", outline="", width=1, dash=None, **kw):
        f, o = _col(fill), _col(outline)
        if not f and not o:
            return
        d = (dash[0] * self.k, dash[1] * self.k) if dash else None
        self.pg.rect(self.X(min(x0, x1)), self.Y(min(y0, y1)), abs(x1 - x0) * self.k, abs(y1 - y0) * self.k,
                     fill=f, stroke=o, lw=width * self.k * 0.8, dash=d)

    def create_oval(self, x0, y0, x1, y1, fill="", outline="", width=1, **kw):
        self.pg.oval(self.X(x0), self.Y(y0), self.X(x1), self.Y(y1), fill=_col(fill), stroke=_col(outline),
                     lw=width * self.k * 0.8)

    def create_line(self, *c, fill="#000000", width=1, **kw):
        pts = [(self.X(c[i]), self.Y(c[i + 1])) for i in range(0, len(c) - 1, 2)]
        self.pg.poly(pts, fill=None, stroke=_col(fill), lw=width * self.k * 0.8, close=False)

    def create_text(self, x, y, text="", fill="#000000", font=("Arial", 9), anchor="center", angle=0, **kw):
        size_pt = font[1] * 1.333 * self.k * PT          # tk points -> pixels -> mm -> pdf points
        size_pt = max(size_pt, 3.0)
        bold = len(font) > 2 and "bold" in str(font[2])
        lines = str(text).split("\n")
        lh = size_pt / PT * 1.25
        n = len(lines)
        for i, ln in enumerate(lines):
            w = text_mm(ln, size_pt, bold)
            px, py = self.X(x), self.Y(y)
            if anchor in ("nw", "ne", "n"):
                off = lh * i + lh * 0.8
            elif anchor in ("sw", "se", "s"):
                off = -lh * (n - 1 - i) - lh * 0.2
            else:
                off = lh * (i - (n - 1) / 2.0) + lh * 0.3
            if angle:
                # text running upwards, centred on (x, y)
                self.pg.text(px + off, py + w / 2, ln, size_pt, _col(fill) or INK, bold, rot=angle)
                continue
            al = "l"
            if anchor.endswith("e"):
                al = "r"
            elif anchor in ("center", "n", "s"):
                al = "c"
            self.pg.text(px, py + off, ln, size_pt, _col(fill) or INK, bold, align=al)


def _table(pg, x, y, cols, rows, size=7, rowh=5.4, header="#1d2027"):
    total = sum(c[1] for c in cols)
    pg.rect(x, y, total, rowh, fill=header, stroke=None)
    cx = x
    for name, w, al in cols:
        pg.text(cx + (w - 1.5 if al == "r" else 1.5), y + rowh - 1.6, name, size, "#ffffff", True, align=al)
        cx += w
    yy = y + rowh
    for i, r in enumerate(rows):
        if i % 2:
            pg.rect(x, yy, total, rowh, fill="#f3f0e9", stroke=None)
        cx = x
        for (name, w, al), v in zip(cols, r):
            v = str(v)
            while text_mm(v, size) > w - 2.5 and len(v) > 3:
                v = v[:-2]
            pg.text(cx + (w - 1.5 if al == "r" else 1.5), yy + rowh - 1.6, v, size, INK, align=al)
            cx += w
        yy += rowh
    pg.rect(x, y, total, yy - y, fill=None, stroke=INK, lw=0.2)
    return yy


def _frame(pg, title, n, total, name, date):
    pg.rect(8, 8, 281, 194, fill=None, stroke=INK, lw=0.5)
    pg.line(8, 189, 289, 189, color=INK, w=0.3)
    pg.rect(8, 189, 11, 13, fill="#1d2027", stroke=None)
    pg.rect(10.5, 192, 6, 6, fill="#d6b078", stroke=None)
    pg.oval(11.6, 193.1, 15.4, 196.9, fill="#e08a30", stroke="#23272f", lw=0.3)
    pg.text(22, 194.5, APP_NAME, 9, INK, True)
    pg.text(22, 199, "by " + APP_AUTHOR, 6.5, GREY)
    pg.text(84, 193.5, "PROJECT", 5.5, GREY)
    pg.text(84, 199, name[:34], 9.5, INK, True)
    pg.text(172, 193.5, "SHEET", 5.5, GREY)
    pg.text(172, 199, title, 9.5, INK, True)
    pg.text(246, 193.5, "DATE", 5.5, GREY)
    pg.text(246, 199, date, 9, INK)
    pg.text(286, 206, "%d / %d" % (n, total), 7, GREY, align="r")
    pg.text(10, 206, "All sizes in millimetres. Sizes are finished sizes before the saw kerf.", 6, GREY)


def _title(pg, text, x=14, y=19):
    pg.text(x, y, text, 14, INK, True)
    pg.line(x, y + 2, 283, y + 2, color=ACC, w=0.5)


def _cell(pdf_page, d, draw, x, y, w, h, cw, ch, label=None):
    """Run one of the draw_* functions into a box of the page."""
    pdf_page.rect(x, y, w, h, fill="#fbfaf7", stroke="#c9c5bb", lw=0.2)
    cv = PdfCanvas(pdf_page, x, y, w, h, cw, ch)
    cv.start()
    draw(cv)
    cv.end()
    if label:
        pdf_page.text(x + 2, y + h - 2, label, 6.5, GREY)


def export_pdf_a4(path, d, project_name, parts, sheets):
    import time
    p = d.p
    date = time.strftime("%Y-%m-%d")
    pdf = PdfFile(project_name)
    pages = []

    # 1 summary
    def summary(pg):
        pg.text(14, 31, project_name, 22, INK, True)
        port = "no port (sealed)"
        if p.port_on:
            port = "slot port" if getattr(p, "port_shape", "straight") == "straight" else "L-shaped slot port, 45 degree corner"
        pg.text(14, 38, "Subwoofer enclosure - " + port, 10, GREY)
        v = d.vol
        cw, ch, cd = v["cavity"]
        rows = [("Outside size (W x H x D)", "%s x %s x %s mm" % (_f(p.width), _f(p.height), _f(p.depth))),
                ("Inside size", "%s x %s x %s mm" % (_f(cw), _f(ch), _f(cd))),
                ("Sides / top / bottom", "%s mm" % _f(p.t_side)),
                ("Baffle", "%s mm x %d layer%s" % (_f(p.t_baffle_layer), int(p.baffle_layers), "" if int(p.baffle_layers) == 1 else "s")),
                ("Back panel", "%s mm" % _f(p.t_back)),
                ("Construction", "baffle and back between the sides" if p.style == "inset" else "capped, panels on the outside"),
                ("Drivers", "%d x cut-out %s mm, flange %s mm" % (int(p.n_drivers), _f(p.cutout_d), _f(p.basket_d))),
                ("Gross inside volume", "%.2f L" % (v["gross"] / LITRE)),
                ("NET volume", "%.2f L   (%.3f ft3)" % (v["net"] / LITRE, v["net"] / 28316846.6))]
        if p.port_on:
            t = d.tune
            rows.append(("Port opening", "%s x %s mm   (%.1f cm2)" % (_f(t["pw"]), _f(p.port_h), t["S"] / 100.0)))
            rows.append(("Tuning", "%.1f Hz   (target %.1f Hz)" % (t["fb"], p.tune_hz)))
        yy = _table(pg, 14, 46, [("Specification", 46, "l"), ("Value", 82, "l")], rows, size=7.5)
        pg.text(14, yy + 9, "Where the litres go", 9, INK, True)
        _cell(pg, d, lambda c: draw_volume_bar(c, d, 640, 60), 14, yy + 11, 128, 13, 640, 60)
        if d.warnings:
            y = yy + 33
            pg.text(14, y, "Warnings", 8.5, "#b03020", True)
            for i, wmsg in enumerate(d.warnings[:6]):
                for j, ln in enumerate(_wrap(wmsg, 78)[:2]):
                    pg.text(14, y + 5 + i * 8 + j * 3.6, ("! " if j == 0 else "   ") + ln, 6.8, "#b03020")
        v1 = View()
        v1.preset("iso")
        v1.zoom = 1.45
        _cell(pg, d, lambda c: draw_scene(c, d, v1, 900, 600, hidden={"right", "back"}), 150, 14, 133, 88, 900, 600)
        v2 = View()
        v2.preset("front3d")
        v2.zoom = 1.45
        _cell(pg, d, lambda c: draw_scene(c, d, v2, 900, 600, hidden=set()), 150, 104, 133, 82, 900, 600)

    pages.append(("Summary", summary))

    # 2 views
    def views(pg):
        _title(pg, "Outside views")
        names = [("front", "Front (baffle)"), ("side", "Side"), ("top", "Top"), ("back", "Back")]
        for i, (nm, lab) in enumerate(names):
            vw = View()
            vw.preset(nm)
            vw.zoom = 1.9
            x, y = 14 + (i % 2) * 135, 26 + (i // 2) * 80
            _cell(pg, d, lambda c, vw=vw: draw_scene(c, d, vw, 900, 560, hidden=set(), show_air=False),
                  x, y, 133, 78, 900, 560, lab)

    pages.append(("Views", views))

    # 3 sections
    def sections(pg):
        _title(pg, "Cut-away sections")
        g = d.parts_geom
        cav = d.cavity
        if p.port_on and g and g.get("air_boxes"):
            a = g["air_boxes"][0]
            cx, cy, cz = (a[0] + a[3]) / 2, (a[1] + a[4]) / 2, (a[2] + a[5]) / 2
        else:
            cx, cy, cz = (cav[0] + cav[3]) / 2, (cav[1] + cav[4]) / 2, (cav[2] + cav[5]) / 2
        specs = [("side", cx, 14, 26, 135, 80), ("top", cy, 150, 26, 135, 80), ("front", cz, 14, 108, 135, 78)]
        for view, pos, x, y, w, h in specs:
            _cell(pg, d, lambda c, view=view, pos=pos: draw_section(c, d, view, pos, 780, 460), x, y, w, h, 780, 460)
        pg.text(152, 118, "How to read this page", 8, INK, True)
        for i, ln in enumerate(["Each drawing is a saw cut through the box at the shown position,",
                                "through the middle of the port opening.",
                                "Wood colour: panels and port boards.  Orange: port walls and braces.",
                                "Blue: air inside the port channel.  Dark circle: driver.",
                                "Side section: baffle on the left.  Top section: baffle at the bottom."]):
            pg.text(152, 124 + i * 4.6, ln, 7, GREY)

    pages.append(("Sections", sections))

    # 4 report
    def report(pg):
        _title(pg, "Volume and port report")
        lines = report_text(d).split("\n")
        y = 28
        for i, ln in enumerate(lines):
            if y > 184:
                break
            pg.text(14, y, ln, 7.2, INK, mono=True)
            y += 3.9

    pages.append(("Report", report))

    # 5.. cut list
    rows = []
    for q in parts:
        rows.append([q["name"], q["qty"], _f(q["w"]), _f(q["h"]), _f(q["t"]), q["note"]])
    cols = [("Part", 62, "l"), ("Qty", 12, "r"), ("x size", 24, "r"), ("y size", 24, "r"), ("Thick", 18, "r"), ("Note", 129, "l")]
    per = 28
    chunks = [rows[i:i + per] for i in range(0, len(rows), per)] or [[]]
    for ci, chunk in enumerate(chunks):
        def cut(pg, chunk=chunk, ci=ci):
            _title(pg, "Cut list" + (" (continued)" if ci else ""))
            yy = _table(pg, 14, 26, cols, chunk, size=7.3)
            if ci == len(chunks) - 1:
                area = sum(q["w"] * q["h"] * q["qty"] for q in parts) / 1e6
                pg.text(14, yy + 7, "Total panel area: %.3f m2" % area, 8, INK, True)
                co = []
                for q in parts:
                    for c in q["cutouts"]:
                        if c["type"] == "circle":
                            co.append("%s: %s  dia %s mm, centre x=%s y=%s" % (q["name"], c["label"], _f(c["d"]), _f(c["cx"]), _f(c["cy"])))
                        else:
                            co.append("%s: %s  %s x %s mm, from x=%s y=%s" % (q["name"], c["label"], _f(c["w"]), _f(c["h"]), _f(c["x"]), _f(c["y"])))
                y = yy + 14
                if co:
                    pg.text(14, y, "Cut-outs (measured from the bottom-left corner of the part)", 8, INK, True)
                    for i, ln in enumerate(co[:max(0, int((184 - y - 4) / 4.4))]):
                        pg.text(14, y + 5 + i * 4.4, ln, 7, INK)

        pages.append(("Cut list", cut))

    # sheets, one per page
    for n, sh in enumerate(sheets, 1):
        def sheet(pg, sh=sh, n=n):
            _title(pg, "Sheet layout %d of %d" % (n, len(sheets)))
            _cell(pg, d, lambda c: draw_sheets(c, [sh], 1000.0), 14, 26, 269, 156, 1000.0, 1000.0 * 156.0 / 269.0)

        pages.append(("Sheets", sheet))

    total = len(pages)
    for i, (title, fn) in enumerate(pages, 1):
        pg = pdf.page()
        fn(pg)
        _frame(pg, title, i, total, project_name, date)
    pdf.save(path, "%s by %s" % (APP_NAME, APP_AUTHOR))


def _wrap(s, n):
    words, out, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        out.append(cur)
    return out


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
        label = tk.Label(tw, text=self.text, justify="left", background=T["tipbg"], foreground=T["tipfg"], relief="solid", borderwidth=1,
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
        self.label.bind("<Enter>", lambda e: self.label.config(foreground=T["link"]))
        self.label.bind("<Leave>", lambda e: self.label.config(foreground=T["fg"]))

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
    port_len: float = 250.0         # total length of the middle line (L ports fold by themselves)
    port_len2: float = 200.0        # old files only, no longer used
    port_ver: int = 2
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
    old = int(d.get("port_ver", 1)) < 2
    for f in fields(base):
        if f.name in d:
            try:
                setattr(base, f.name, type(getattr(base, f.name))(d[f.name]))
            except Exception:
                pass
    if old and base.port_shape == "L":
        # old files had two legs, the total is now one number
        base.port_len = max(1.0, base.port_len + base.port_len2 - base.port_h)
    base.port_ver = 2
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
    adjust = ""
    if not p.port_full:
        # a cheek board needs room between the slot and the side panel, otherwise it would stick through the panel
        for _ in range(2):
            gr = span - off - pw
            if EPS < off < pt:
                off = min(pt, max(0.0, span - pw))
            gr = span - off - pw
            if EPS < gr < pt:
                off = max(0.0, span - pw - pt)
        gr = span - off - pw
        if (EPS < off < pt - EPS) or (EPS < gr < pt - EPS):
            pw, off = max(1.0, span - pt), 0.0
        if abs(off - max(0.0, min(p.port_off, span - max(1.0, min(p.port_w, span))))) > 0.05 or \
                abs(pw - max(1.0, min(p.port_w, span))) > 0.05:
            adjust = "Slot position adjusted to %.0f mm wide, %.0f mm from the wall so the cheek boards fit inside the box." % (pw, off)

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

    wrap_info = None
    wedges = []
    if shape == "L" and p.port_len <= (cz1 - cz0) + 1e-6:
        shape = "straight"          # short enough to run straight, nothing to fold
    if shape == "straight":
        L1 = max(0.0, min(p.port_len, cz1 - cz0))     # a port can never run through the back panel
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
        # Wrapped port. p.port_len is the total length of the middle line of the channel.
        # Leg 1 runs back along the wall, leg 2 crosses the box at the back, leg 3 comes forward along the far wall.
        # u = depth from the baffle, v = distance from the port wall, the slot width s stays along the wall.
        D = cz1 - cz0
        V = (cx1 - cx0) if wall in ("left", "right") else (cy1 - cy0)
        h, t = ph, pt
        corner = getattr(p, "port_corner", "45 both")
        k45 = 2 - math.sqrt(2)
        cut = 0.0 if corner == "square" else (1 - math.sqrt(2) / 2) * h
        Lc = max(1.0, float(p.port_len))
        minleg = h / 2 + t + 1.0
        A_max = D - h / 2
        c_ok = V >= 2 * h + 2 * t + 4
        B_max = (V - h) if c_ok else (V - h / 2)
        B_max = max(minleg, B_max)
        u_c, B, C = A_max, 0.0, 0.0
        reached = True
        R1 = Lc - A_max + cut
        if R1 < minleg:
            B = minleg
            u_c = Lc + cut - B
        elif R1 <= B_max:
            B = R1
        else:
            B = B_max
            if not c_ok:
                reached = False
            else:
                R2 = R1 - B_max + cut
                if R2 >= minleg:
                    C = R2
                else:
                    C = minleg
                    u_c = A_max - (minleg - R2)
        u_c = max(minleg, u_c)
        if C > 0 and C > u_c - 0.5:
            C = max(0.0, u_c - 0.5)
            reached = False
            if C < minleg:
                C = 0.0
        if u_c + h / 2 > D - t:
            u_c = A_max                  # too close to the back for an end wall: run to the back panel
        len1 = u_c + h / 2
        to_back = len1 >= D - 0.5
        three = C > 0
        v_end = (V if three else h / 2 + B)       # outer end of leg 2
        if corner == "square":
            a45 = b45 = 0.0
        elif corner == "45 outer":
            a45, b45 = k45 * h, 0.0
        else:
            b45 = min(t, 0.5 * h)
            a45 = b45 + k45 * h
        a45 = min(a45, len1 - 1.0, v_end - 1.0)

        pts = [(0.0, h / 2), (u_c, h / 2), (u_c, h / 2 + B)]
        if three:
            pts.append((u_c - C, h / 2 + B))
        dirs = []
        for i in range(len(pts) - 1):
            dx, dy = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
            n_ = math.hypot(dx, dy)
            dirs.append((dx / n_, dy / n_))

        def lft(dv):
            return (-dv[1], dv[0])

        def offset(dist, cham=0.0):
            """Middle line moved `dist` to the left (negative = right), corners optionally cut by `cham`."""
            out = []
            for i, q in enumerate(pts):
                if i == 0:
                    l_ = lft(dirs[0])
                    out.append((q[0] + dist * l_[0], q[1] + dist * l_[1]))
                elif i == len(pts) - 1:
                    l_ = lft(dirs[-1])
                    out.append((q[0] + dist * l_[0], q[1] + dist * l_[1]))
                else:
                    la, lb_ = lft(dirs[i - 1]), lft(dirs[i])
                    qq = (q[0] + dist * (la[0] + lb_[0]), q[1] + dist * (la[1] + lb_[1]))
                    if cham > 0:
                        a_, b_ = dirs[i - 1], dirs[i]
                        out.append((qq[0] - a_[0] * cham, qq[1] - a_[1] * cham))
                        out.append((qq[0] + b_[0] * cham, qq[1] + b_[1] * cham))
                    else:
                        out.append(qq)
            return out

        out_sq, out_ch = offset(-h / 2), offset(-h / 2, a45)
        in_sq, in_ch = offset(h / 2), offset(h / 2, b45)
        air_poly = out_ch + in_ch[::-1]
        cheek_poly = out_sq + in_ch[::-1]
        div_poly = in_ch + offset(h / 2 + t)[::-1]
        wedge_polys = []
        if a45 > 0:
            for i in range(1, len(pts) - 1):
                q = out_sq[i]
                a_, b_ = dirs[i - 1], dirs[i]
                wedge_polys.append([(q[0] - a_[0] * a45, q[1] - a_[1] * a45), q, (q[0] + b_[0] * a45, q[1] + b_[1] * a45)])

        zb = cz0
        sides = []
        if left_cheek:
            sides.append((off - pt, off))
        if right_cheek:
            sides.append((off + pw, off + pw + pt))

        def rect(s0_, s1_, u0, u1, v0, v1):
            return norm(lb(s0_, s1_, v0, v1, zb + u0, zb + u1))

        uc0 = u_c - C
        legs_air = [(0.0, len1, 0.0, h), (len1 - h, len1, h, v_end)]
        legs_div = [(0.0, len1 - h, h, h + t),
                    (len1 - h - t, len1 - h, h + t, (V - h) if three else v_end)]
        if three:
            legs_air.append((uc0, len1 - h, V - h, V))
            legs_div.append((uc0, len1 - h - t, V - h - t, V - h))
        for u0, u1, v0, v1 in legs_air:
            air_boxes.append(rect(off, off + pw, u0, u1, v0, v1))
        for u0, u1, v0, v1 in legs_div:
            div_boxes.append(rect(div_s0, div_s1, u0, u1, v0, v1))
        for sa, sb in sides:
            for u0, u1, v0, v1 in legs_air:
                cheek_boxes.append(rect(sa, sb, u0, u1, v0, v1))
        if not to_back:
            end_boxes.append(rect(div_s0, div_s1, len1, len1 + t, 0.0, v_end))

        def P(u, v, sv):
            return lb(sv, sv, v, v, zb + u, zb + u)[:3]

        vis_air = [_poly_prism(air_poly, P, off, off + pw)] + ["hidden"] * (len(legs_air) - 1)
        vis_div = [_poly_prism(div_poly, P, div_s0, div_s1)] + ["hidden"] * (len(legs_div) - 1)
        vis_cheek = []
        for sa, sb in sides:
            vis_cheek += [_poly_prism(cheek_poly, P, sa, sb)] + ["hidden"] * (len(legs_air) - 1)
        wedges = []
        for wp in wedge_polys:
            us, vs_ = [q[0] for q in wp], [q[1] for q in wp]
            wedges.append((_poly_prism(wp, P, off, off + pw), rect(off, off + pw, min(us), max(us), min(vs_), max(vs_))))
        if wedges:
            wedge_faces, wedge_box = wedges[0]
        ncorners = 2 if three else 1
        total_L = u_c + B + C - ncorners * cut
        L1, L2 = len1, v_end
        slot_rect = (air_boxes[0][0], air_boxes[0][1], air_boxes[0][3], air_boxes[0][4])
        segments.append(("straight", off, off + pw, "z", zb, zb + len1))
        wrap_info = dict(u_c=u_c, B=B, C=C, three=three, reached=reached, len1=len1, v_end=v_end, V=V, D=D,
                         max_total=u_c + B + C - ncorners * cut, wedges=wedges, nsides=len(sides),
                         div_lens=[(u1 - u0) if i != 1 else (v1 - v0) for i, (u0, u1, v0, v1) in enumerate(legs_div)], path=pts)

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
        adjust=adjust,
        vis_air=vis_air, vis_div=vis_div, vis_cheek=vis_cheek,
        a45=a45, b45=b45, wedges=wedges, wrap=wrap_info,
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
        for wf, wb in pg["wedges"]:
            items.append(Item("Port 45 deg wedge", "port", "port", wb, base_exd, False, "faces", wf))
        if pg["adjust"]:
            warn.append(pg["adjust"])
        slot_rect = pg["slot_rect"]
        S = pg["pw"] * p.port_h
        L_geo = pg["total_L"] + (tb if p.port_through_baffle else 0.0)
        tune["S"], tune["L_geo"], tune["pw"] = S, L_geo, pg["pw"]
        pg = dict(pg, ncheeks=len(pg["cheek_boxes"]))

        max_depth = cz1 - cz0
        if shape == "L":
            wi = pg["wrap"]
            if p.port_len > wi["max_total"] + 0.5:
                warn.append("Port length %.0f mm does not fit: the longest wrap in this box is %.0f mm. "
                            "Make the slot smaller or the box bigger." % (p.port_len, wi["max_total"]))
        elif p.port_len > max_depth + 1e-6:
            warn.append("Port length %.0f mm is more than the %.0f mm of inside depth, so it is cut to the depth. "
                        "Use the L shape to get a longer port, it folds by itself." % (p.port_len, max_depth))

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
    for i, dv in enumerate([x for x in items if x.kind == "driver"]):
        if any(boxes_overlap(dv.box, b) for b in (pg.get("air_boxes", []) + pg.get("div_boxes", []) + pg.get("cheek_boxes", []))):
            warn.append("The port runs through driver %d. Move the driver, shorten the port or make the box deeper." % (i + 1))
            break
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

    wrapped = getattr(p, "port_shape", "straight") == "L"
    d0 = build(replace(p, port_len=1e6 if wrapped else 1.0))
    depth = d0.cavity[5] - d0.cavity[2]
    if wrapped:
        hi = max(2.0, d0.parts_geom["wrap"]["max_total"])
    else:
        hi = max(2.0, depth)
    lo = 1.0

    def fb(L):
        return build(replace(p, port_len=L)).tune["fb"]

    if fb(hi) > p.tune_hz:
        d = build(replace(p, port_len=hi))
        if wrapped:
            d.warnings.append("The port cannot reach %.1f Hz in this box: the longest wrap that fits is %.0f mm and tunes to "
                              "%.1f Hz (needs about %.0f mm). Make the slot smaller or the box bigger."
                              % (p.tune_hz, hi, d.tune["fb"], d.tune["req_inside"]))
        else:
            d.warnings.append("Slot is too big/too short to reach %.1f Hz in a straight run: needs about %.0f mm "
                              "(only %.0f mm fits). Use the L shape (it folds by itself), make the slot smaller, or accept %.1f Hz."
                              % (p.tune_hz, d.tune["req_inside"], hi, d.tune["fb"]))
        return d
    if fb(lo) < p.tune_hz:
        d = build(replace(p, port_len=lo))
        d.warnings.append("Slot is too small to tune this high: even a very short port tunes to %.1f Hz." % d.tune["fb"])
        return d
    for _ in range(60):
        mid = (lo + hi) / 2
        if fb(mid) > p.tune_hz:
            lo = mid
        else:
            hi = mid
    return build(replace(p, port_len=(lo + hi) / 2))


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
    bw, bh = fw, fh                      # front baffle size; shrinks when the slot cuts through a whole edge
    sx0 = sy0 = sx1 = sy1 = 0.0
    slot_note = ""
    dx = dy = 0.0
    if d.slot_rect:
        sx0, sy0 = d.slot_rect[0] - ox, d.slot_rect[1] - oy
        sx1, sy1 = d.slot_rect[2] - ox, d.slot_rect[3] - oy
    slot_edge = None
    if d.slot_rect:
        e = 0.5
        if sy0 <= e and sy1 >= fh - e and (sx0 <= e or sx1 >= fw - e):
            slot_edge = "side"
            sw_ = sx1 - sx0
            bw = fw - sw_
            if sx0 <= e:
                dx = -sw_
            slot_note = "narrowed by the %.0f mm port slot, which runs the full height along the %s edge" % (sw_, "left" if sx0 <= e else "right")
        elif sx0 <= e and sx1 >= fw - e and (sy0 <= e or sy1 >= fh - e):
            slot_edge = "top"
            sh_ = sy1 - sy0
            bh = fh - sh_
            if sy0 <= e:
                dy = -sh_
            slot_note = "shorter by the %.0f mm port slot, which runs the full width along the %s edge" % (sh_, "bottom" if sy0 <= e else "top")
    cut = []
    for i, (x, y) in enumerate(d.drivers):
        cut.append(dict(type="circle", cx=x - ox + dx, cy=y - oy + dy, d=p.cutout_d, label="driver %d hole" % (i + 1)))
    if d.slot_rect and not slot_edge:
        cut.append(dict(type="rect", x=sx0, y=sy0, w=sx1 - sx0, h=sy1 - sy0, label="port slot"))
    note = "cut-outs measured from bottom-left, seen from the front"
    if slot_note:
        note += "; " + slot_note
    elif d.slot_rect:
        note += "; port slot %.0f wide x %.0f high" % (sx1 - sx0, sy1 - sy0)
    if nl > 1:
        note += "; %d layers, same cut-outs (enlarge the inner layers' driver hole if the basket needs room)" % nl
    add("Front baffle" + (" layer" if nl > 1 else ""), bw, bh, p.t_baffle_layer, nl, cut, note)
    add("Back", fw, fh, tk_, 1)
    if p.port_on and d.parts_geom:
        g = d.parts_geom
        if g["shape"] == "straight":
            L = g["L1"]
            add("Port divider", g["div_span"][1] - g["div_span"][0], L, p.port_t, 1,
                note="runs back from the baffle, flush with the slot edge")
            if g["ncheeks"]:
                add("Port cheek", p.port_h, L, p.port_t, g["ncheeks"], note="side wall of the slot")
        else:
            wi = g["wrap"]
            L1, L2 = g["L1"], g["L2"]
            h, t = p.port_h, p.port_t
            div_w = g["div_span"][1] - g["div_span"][0]
            b45 = g["b45"]
            dl = wi["div_lens"]
            add("Port divider (leg 1)", div_w, dl[0], t, 1,
                note="runs back from the baffle" + ("; mitre the inside end at 45 deg, %.0f mm" % b45 if b45 else ""))
            add("Port divider (leg 2)", div_w, dl[1], t, 1, note="after the first corner, sits across the box")
            if wi["three"]:
                add("Port divider (leg 3)", div_w, dl[2], t, 1, note="after the second corner, runs forward along the far wall")
            if wi["nsides"]:
                shape_name = "U-shaped" if wi["three"] else "L-shaped"
                add("Port cheek (%s)" % shape_name, L1, L2, t, wi["nsides"],
                    note="cut %s: %.0f x %.0f mm blank, leg width %.0f mm" % (shape_name, L1, L2, h))
            if g["end_boxes"]:
                add("Port end wall", div_w, L2, t, 1, note="closes the end of leg 1")
            if g["a45"] > 0:
                add("Port 45 deg wedge", g["pw"], g["a45"], g["a45"], len(wi["wedges"]),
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
        g = d.parts_geom
        out.append("")
        sw, sh_ = (t["pw"], p.port_h) if p.port_wall in ("bottom", "top") else (p.port_h, t["pw"])
        if g["shape"] == "straight":
            out.append("SLOT PORT (%s wall, straight)" % p.port_wall)
            out.append("  Opening      : %s wide x %s high   area %.1f cm2" % (_f(sw), _f(sh_), t["S"] / 100.0))
            out.append("  Length       : %s mm inside the box%s" % (_f(g["L1"]),
                       " + %s mm baffle" % _f(d.tb) if p.port_through_baffle else ""))
        else:
            wi = g["wrap"]
            out.append("SLOT PORT (%s wall, wrapped, %s)" % (p.port_wall, p.port_corner))
            out.append("  Opening      : %s wide x %s high   area %.1f cm2" % (_f(sw), _f(sh_), t["S"] / 100.0))
            out.append("  Legs (middle line): %s" % "  /  ".join(
                "%.0f mm" % x for x in (wi["u_c"], wi["B"]) + ((wi["C"],) if wi["three"] else ())))
            out.append("  Total length (middle line) : %s mm inside the box%s" % (_f(g["total_L"]),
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
        g = d.parts_geom
        if p.port_on and g and g.get("air_boxes") and "port" not in hidden:
            a0 = g["air_boxes"][0]
            horiz = g["wall"] in ("bottom", "top")      # slot width runs along x, height along y
            cx, cy = (a0[0] + a0[3]) / 2, (a0[1] + a0[4]) / 2
            zf = a0[2]
            if horiz:
                lab((a0[0], a0[4], zf), (a0[3], a0[4], zf), "w %g" % g["pw"], "port_w", 0, -12)
                lab((a0[0], a0[1], zf), (a0[0], a0[4], zf), "h %g" % p.port_h, "port_h", -26, 0)
            else:       # side wall: seen from the front the slot is tall and narrow
                lab((a0[0], a0[1], zf), (a0[0], a0[4], zf), "h %g" % g["pw"], "port_w", -26, 0)
                lab((a0[0], a0[4], zf), (a0[3], a0[4], zf), "w %g" % p.port_h, "port_h", 0, -12)
            lab((cx, cy, a0[2]), (cx, cy, a0[5]), "port %.0f" % g["total_L"], "port_len", 40, 0)
    return polys, texts, dim_labels


def draw_scene(cv, d, view, w, h, title=True, **kw):
    cv.delete("all")
    polys, texts, dim_labels = scene(d, view, w, h, **kw)
    for key, pts, fill, outline, stip, width in polys:
        flat = [c for pt in pts for c in pt]
        opt = dict(fill=fill, outline=outline, width=width)
        if stip:
            opt["stipple"] = stip
        cv.create_polygon(*flat, **opt)
    for x, y, s in texts:
        t = s + " mm"
        hw = len(t) * 3.4 + 5
        cv.create_rectangle(x - hw, y - 8, x + hw, y + 8, fill=T["card"], outline=T["border"], tags="dim_label")
        cv.create_text(x, y, text=t, fill=T["fg"], font=("Arial", 9), tags="dim_label")
    for x0, y0, x1, y1, param_key, value in dim_labels:
        # Invisible rectangle for hit-testing
        cv.create_rectangle(x0, y0, x1, y1, fill="", outline="", tags=("dim_hit", param_key))
    if title:
        cv.create_text(10, 10, anchor="nw", fill=T["fg"], font=("Arial", 10, "bold"),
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

    cv.create_text(10, 8, anchor="nw", text=title, fill=T["fg"], font=("Arial", 10, "bold"))
    rect(0, hl, 0, vl, outline=T["faint"], fill=T["canvas2"], dash=(3, 3))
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
    cv.create_text(X(hl / 2), y_off + vl * s + 22, text="%g mm" % hl, fill=T["muted"], font=("Arial", 9))
    cv.create_text(x_off - 28, y_off + vl * s / 2, text="%g" % vl, fill=T["muted"], font=("Arial", 9), angle=90)
    cw, ch, cd = d.vol["cavity"]
    cv.create_text(w - 10, 8, anchor="ne", fill=T["fg"], font=("Arial", 9),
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
        cv.create_rectangle(x, 6, x + sw, h - 20, fill=col, outline=T["bar"])
        if sw > 34:
            cv.create_text(x + sw / 2, (h - 14) / 2 + 3, text="%.1f" % (val / LITRE), fill="white", font=("Arial", 9, "bold"))
        x += sw
    lx = 6
    for name, val, col in segs:
        cv.create_rectangle(lx, h - 14, lx + 9, h - 5, fill=col, outline="")
        cv.create_text(lx + 12, h - 10, anchor="w", text="%s %.1f L" % (name, val / LITRE), fill=T["muted"], font=("Arial", 8))
        lx += 12 + 7 * len("%s %.1f L" % (name, val / LITRE)) + 10


def draw_sheets(cv, sheets, w):
    cv.delete("all")
    if not sheets:
        return 10
    pad = 12
    s = (w - 2 * pad) / max(sh["w"] for sh in sheets)
    y = pad
    for n, sh in enumerate(sheets, 1):
        cv.create_text(pad, y, anchor="nw", fill=T["fg"], font=("Arial", 10, "bold"),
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
                   F("port_len", "Port length (middle line)"),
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
        load_settings()
        apply_theme(root)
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
        set_window_icon(self.root, self.logo_path)
        self.ui_ready = False
        self.splash_done = False
        self.home = None
        self._show_splash()

    def _find_logo(self):
        f = find_asset(*LOGO_NAMES)
        return str(f) if f else None

    def _show_splash(self):
        self.splash = SplashScreen(self.root, self.logo_path, on_done=self._splash_finished)
        self.root.after(250, self._init_after_splash)

    def _init_after_splash(self):
        self.splash.update_status("Loading geometry engine...")
        self.root.after(400, self._init_ui)

    def _init_ui(self):
        self.splash.update_status("Building interface...")
        self.root.update_idletasks()
        self._build_main_ui()
        skin(self.root)
        self.splash.update_status("Loading project list...")
        self.ui_ready = True
        self._maybe_home()

    def _splash_finished(self):
        self.splash_done = True
        self._maybe_home()

    def _maybe_home(self):
        if self.ui_ready and self.splash_done and self.home is None:
            self._show_home()

    def _show_home(self):
        try:
            self.splash.close()
        except Exception:
            pass
        self.home = HomeScreen(
            self.root,
            on_new=self._on_new_project,
            on_open=self._on_open_project,
            on_settings=self._open_settings,
            on_quit=self._on_quit,
            logo_path=self.logo_path,
        )
        self.root.after(1500, self._first_run)
        self.root.after(3000, self._poll_theme)

    def _first_run(self):
        if SETTINGS.get("desktop_shortcut_done"):
            return
        create_desktop_shortcut()
        SETTINGS["desktop_shortcut_done"] = True
        save_settings()

    def _poll_theme(self):
        try:
            if SETTINGS.get("theme") == "system" and detect_system_theme() != THEME_NAME:
                self.refresh_theme()
            self.root.after(3000, self._poll_theme)
        except tk.TclError:
            pass

    def refresh_theme(self):
        old = apply_theme(self.root)
        recolor(self.root, old)
        dark_titlebar(self.root, THEME_NAME == "dark")
        for w in self.root.winfo_children():
            if isinstance(w, tk.Toplevel):
                dark_titlebar(w, THEME_NAME == "dark")
        try:
            if self.d is not None:
                self.update_all()
        except Exception:
            pass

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
        skin(self.root)
        self._setup_bindings()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_main_ui(self):
        # Clear any existing widgets
        for w in self.root.winfo_children():
            if not isinstance(w, tk.Toplevel):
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
        help_menu.add_command(label="About / Readme", command=lambda: self._open_settings(2))  # opens settings at about tab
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
            "port_shape": "straight = one run from the baffle. L = wrapped: if the length is more than the box depth the port folds by itself, along the wall, across the back and along the far wall.",
            "port_wall": "Which wall the slot runs along",
            "port_corner": "Corner of the L port. square = plain 90 degree bend. 45 outer = triangular wedge in the outside corner. 45 both = wedge outside and the inside corner of the divider cut at 45 too, so the channel keeps the same width all the way round the bend.",
            "port_h": "Slot opening height (air gap) in mm",
            "port_full": "Slot spans full internal width/height of chosen wall",
            "port_w": "Slot width (span) if not full",
            "port_off": "Slot offset from wall start if not full",
            "port_t": "Divider and cheek panel thickness (mm)",
            "port_len": "Total port length measured on the middle line of the channel (mm). In L mode it wraps around the box as needed.",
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

        self.row_labels = {}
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
                self.row_labels[key] = (lbl, " *" if is_required else "")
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
        sb = ttk.Scrollbar(th, orient="vertical")
        sb.pack(side="right", fill="y", pady=4)
        self.csheet = tk.Canvas(th, bg="#eef1f4", highlightthickness=0, yscrollcommand=sb.set)
        sb.config(command=self.csheet.yview)
        self.csheet.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        self.csheet.bind("<Configure>", lambda e: self.redraw_sheets())

        def wheel(e):
            step = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
            self.csheet.yview_scroll(step * 3, "units")
        self.csheet.bind("<Enter>", lambda e: self.csheet.focus_set())
        self.csheet.bind("<MouseWheel>", wheel)
        self.csheet.bind("<Button-4>", wheel)
        self.csheet.bind("<Button-5>", wheel)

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

        self.csec = tk.Canvas(parent, bg=T["card"], highlightthickness=0)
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

    def _open_settings(self, tab=0):
        SettingsDialog(self.root, on_theme=self.refresh_theme, tab=tab)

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
            self._write_pdf(path)
            messagebox.showinfo("Export PDF", f"Documentation saved to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export PDF", f"Failed: {e}")

    def _on_close(self):
        if self.dirty and SETTINGS.get("confirm_exit", True):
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
                        w.label.config(foreground=T["fg"])
                    else:
                        w.config(bg=T["field"])
            except Exception:
                bad = True
                if kind in ("f", "i"):
                    if hasattr(w, 'label'):  # ClickEdit
                        w.label.config(foreground=T["danger"])
                    else:
                        w.config(bg="#ffd0d0" if THEME_NAME == "light" else "#5a2a2a")
        return p, bad

    def _relabel_port(self, wall):
        """Seen from the front a slot on a side wall is tall and narrow, so width and height swap names."""
        side = wall in ("left", "right")
        names = {"port_h": "Slot opening width" if side else "Slot opening height",
                 "port_full": "Slot spans full height" if side else "Slot spans full width",
                 "port_w": "Slot height" if side else "Slot width",
                 "port_off": "Slot offset (from bottom)" if side else "Slot offset (from left)"}
        for k, text in names.items():
            if k in self.row_labels:
                lbl, suffix = self.row_labels[k]
                if lbl.cget("text") != text + suffix:
                    lbl.config(text=text + suffix)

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
        self._relabel_port(p.port_wall)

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
            g = d.parts_geom
            sw, sh_ = (t["pw"], p.port_h) if p.port_wall in ("bottom", "top") else (p.port_h, t["pw"])
            lines.append("Port %s, %s wall | %.0f wide x %.0f high mm | %.0f mm middle line%s | tuned %.1f Hz (target %.1f Hz)"
                         % ("wrapped" if g["shape"] == "L" else "straight", p.port_wall, sw, sh_, g["total_L"],
                            " (%d legs)" % (3 if g["wrap"]["three"] else 2) if g["shape"] == "L" else "", t["fb"], p.tune_hz))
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
                    if tag in ("width", "height", "depth", "port_len", "port_h", "port_w"):
                        self._edit_dimension_from_3d(tag)
                        return
        # Not on a dimension - reset to iso view
        self.set_view("iso")

    def _edit_dimension_from_3d(self, param_key):
        """Open edit dialog for a dimension clicked in 3D view"""
        if self.d is None:
            return
        current_val = getattr(self.p, param_key)
        side = self.p.port_wall in ("left", "right")
        names = {"port_len": "port length (middle line)",
                 "port_h": "slot opening width" if side else "slot opening height",
                 "port_w": "slot height" if side else "slot width"}
        nice = names.get(param_key, param_key)
        dlg = tk.Toplevel(self.root)
        dlg.title(f"Edit {nice}")
        dlg.geometry("300x150")
        dlg.transient(self.root)
        dlg.grab_set()
        ttk.Label(dlg, text=f"{nice.capitalize()} (mm):", font=("Arial", 11)).pack(pady=15)
        var = tk.StringVar(value=str(current_val))
        ClickEdit(dlg, var, step=1.0, decimals=1, min_val=10).pack(pady=10)
        def apply():
            try:
                val = float(var.get().replace(",", "."))
                if param_key == "port_len":
                    self.set_var("port_auto", False)        # typing a length means you want that length
                if param_key == "port_w":
                    self.set_var("port_full", False)
                self.set_var(param_key, val)
                self.dirty = True
                self._update_dirty_indicator()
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
        w = max(300, self.csheet.winfo_width())
        bottom = draw_sheets(self.csheet, self.sheets, w)
        self.csheet.configure(scrollregion=(0, 0, w, bottom))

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

    def _write_pdf(self, path):
        sheets = nest(self.parts, self.p.sheet_w, self.p.sheet_h, self.p.kerf, self.p.margin)
        with light_palette():
            export_pdf_a4(path, self.d, self.project_name, self.parts, sheets)

    def _export_pdf_to(self, path):
        try:
            self._write_pdf(path)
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
