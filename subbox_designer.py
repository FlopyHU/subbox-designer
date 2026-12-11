#!/usr/bin/env python3
"""
SubBox Designer - subwoofer enclosure calculator, 3D viewer and cut-list exporter
=================================================================================

* Real NET internal volume: gross cavity minus slot-port air channel, port walls
  (divider + cheeks), braces and driver displacement.  Overlaps between parts are
  handled exactly (union of boxes), so nothing is subtracted twice.
* Slot port built the way you build it in real life: a divider panel (plus optional
  side cheeks) running back from the baffle.  Port length auto-solved from tuning
  frequency, taking the shrinking net volume into account.
* Solver: give a target net volume, pick which outside dimension to adjust.
* 3D view (drag = rotate, wheel = zoom, right-drag = pan), exploded view, hide
  panels, 2D section views, cut list (txt/csv), nested sheet layout (SVG + DXF).

Needs only Python 3.8+ with tkinter.  No other packages.
Run:  python subbox_designer.py
"""
import csv
import json
import math
import os
import sys
from dataclasses import dataclass, field, fields, replace

try:  # the maths / export code works without tkinter (used for testing)
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except Exception:  # pragma: no cover
    tk = ttk = filedialog = messagebox = None

C_AIR = 343.0          # speed of sound, m/s (about 20 C)
LITRE = 1e6            # mm^3 per litre
EPS = 1e-6


# ----------------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------------
@dataclass
class Params:
    # outside size (mm)
    width: float = 600.0
    height: float = 420.0
    depth: float = 400.0
    style: str = "inset"            # inset: baffle+back sit between sides; capped: baffle+back are full size
    # material (mm)
    t_side: float = 18.0            # top, bottom, sides
    t_baffle_layer: float = 18.0
    baffle_layers: int = 1          # 2 = double baffle
    t_back: float = 18.0
    # drivers
    n_drivers: int = 1
    cutout_d: float = 280.0         # hole diameter
    basket_d: float = 315.0         # flange outside diameter
    mount_depth: float = 150.0      # how far the driver reaches into the box
    driver_disp_l: float = 1.5      # displacement per driver, litres (motor + basket)
    driver_x_off: float = 0.0
    driver_y_off: float = 0.0
    # slot port
    port_on: bool = True
    port_wall: str = "bottom"       # bottom / top / left / right  (wall the slot runs along)
    port_h: float = 45.0            # slot opening (air gap) height
    port_full: bool = False         # slot spans the whole internal width/height
    port_w: float = 200.0           # slot span if not full
    port_off: float = 182.0          # slot offset from the start of the wall if not full
    port_t: float = 18.0            # divider / cheek thickness
    port_len: float = 250.0         # divider length inside the box (from baffle inner face)
    port_auto: bool = True          # solve port_len from tuning
    tune_hz: float = 32.0
    end_k: float = 1.46             # end correction, in equivalent radii (0.85 flanged + 0.61 free)
    port_through_baffle: bool = True  # baffle thickness counts as port length
    # bracing
    brace_n: int = 0
    brace_a: float = 20.0
    brace_b: float = 40.0
    brace_axis: str = "x"           # direction the brace runs: x / y / z
    brace_pos: float = 0.5          # 0..1 position on the free axis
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


def _port_geometry(p, cav, tb):
    """Return (air, divider, [cheeks], slot_span, pw, off) boxes for the slot port."""
    cx0, cy0, cz0, cx1, cy1, cz1 = cav
    wall = p.port_wall
    span = (cx1 - cx0) if wall in ("bottom", "top") else (cy1 - cy0)
    if p.port_full:
        pw, off = span, 0.0
    else:
        pw = max(1.0, min(p.port_w, span))
        off = max(0.0, min(p.port_off, span - pw))
    ph, pt = p.port_h, p.port_t
    z0, z1 = cz0, cz0 + max(0.0, p.port_len)

    def lb(s0, s1, g0, g1):
        if wall == "bottom":
            return (cx0 + s0, cy0 + g0, z0, cx0 + s1, cy0 + g1, z1)
        if wall == "top":
            return (cx0 + s0, cy1 - g1, z0, cx0 + s1, cy1 - g0, z1)
        if wall == "left":
            return (cx0 + g0, cy0 + s0, z0, cx0 + g1, cy0 + s1, z1)
        return (cx1 - g1, cy0 + s0, z0, cx1 - g0, cy0 + s1, z1)   # right

    left_cheek = off > EPS
    right_cheek = off + pw < span - EPS
    air = lb(off, off + pw, 0, ph)
    div = lb(off - (pt if left_cheek else 0), off + pw + (pt if right_cheek else 0), ph, ph + pt)
    cheeks = []
    if left_cheek:
        cheeks.append(lb(off - pt, off, 0, ph))
    if right_cheek:
        cheeks.append(lb(off + pw, off + pw + pt, 0, ph))
    div_span = (off - (pt if left_cheek else 0), off + pw + (pt if right_cheek else 0))
    return air, div, cheeks, span, pw, off, div_span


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
        air, div, cheeks, span, pw, off, div_span = _port_geometry(p, cav, tb)
        ext = (cy1 - cy0) if p.port_wall in ("bottom", "top") else (cx1 - cx0)
        if p.port_h + p.port_t >= ext - 20:
            warn.append("The slot (opening + divider) leaves almost no room for the driver.")
        exd = {"bottom": (0, 1, 0), "top": (0, -1, 0), "left": (1, 0, 0), "right": (-1, 0, 0)}[p.port_wall]
        items.append(Item("Port air channel", "air", "port", air, exd, True))
        items.append(Item("Port divider", "port", "port", div, exd, True))
        for i, c in enumerate(cheeks):
            items.append(Item("Port cheek %d" % (i + 1), "port", "port", c, exd, True))
        slot_rect = (air[0], air[1], air[3], air[4])
        S = pw * p.port_h
        L_geo = p.port_len + (tb if p.port_through_baffle else 0.0)
        tune["S"], tune["L_geo"], tune["pw"] = S, L_geo, pw
        pg = dict(div_span=div_span, pw=pw, off=off, span=span, ncheeks=len(cheeks))
        if p.port_len > cz1 - cz0 + 1e-6:
            warn.append("Port is %.0f mm long but only %.0f mm of depth is available - fold it or shorten it."
                        % (p.port_len, cz1 - cz0))
        # the driver zone stays clear of the slot (use the driver offsets to override)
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
    v_air = sum(box_vol(clipped[i.name]) for i in items if i.kind == "air")
    v_port = sum(box_vol(clipped[i.name]) for i in items if i.kind == "port")
    v_brace = sum(box_vol(clipped[i.name]) for i in items if i.kind == "brace")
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
    try:
        d0 = build(replace(p, port_len=1.0))
    except DesignError:
        raise
    lo, hi = 1.0, max(2.0, d0.cavity[5] - d0.cavity[2])

    def fb(L):
        return build(replace(p, port_len=L)).tune["fb"]

    if fb(hi) > p.tune_hz:            # even the longest straight slot tunes too high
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
        L = p.port_len
        add("Port divider", g["div_span"][1] - g["div_span"][0], L, p.port_t, 1,
            note="runs back from the baffle, flush with the slot edge")
        if g["ncheeks"]:
            add("Port cheek", p.port_h, L, p.port_t, g["ncheeks"], note="side wall of the slot")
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
        out.append("")
        out.append("SLOT PORT (%s wall)" % p.port_wall)
        out.append("  Opening      : %s x %s mm   area %.1f cm2" % (_f(t["pw"]), _f(p.port_h), t["S"] / 100.0))
        out.append("  Length       : %s mm inside the box%s" % (_f(p.port_len),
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
        off = tuple(c * explode for c in it.explode)
        if it.group == "front":
            baffle_off = off
        if it.kind == "driver":
            x0, y0, z0, x1, y1, z1 = it.box
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            emit(_cyl_faces(cx, cy, z0, z1, (x1 - x0) / 2 * 0.9), off, BASE_COL["driver"], "driver")
        elif it.kind == "air":
            emit(_box_faces(it.box), off, BASE_COL["air"], "air", stip="gray50")
        elif it.kind == "panel":
            if mode == "xray":
                emit(_box_faces(it.box), off, BASE_COL["panel"], "panel", tag=it.group, fill_on=True, stip="gray25")
            else:
                emit(_box_faces(it.box), off, BASE_COL["panel"], "panel", tag=it.group)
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
    if dims:
        def lab(a, b, s, dx=0, dy=0):
            va, vb = scr(vs(a, (0, 0, 0))), scr(vs(b, (0, 0, 0)))
            texts.append(((va[0] + vb[0]) / 2 + dx, (va[1] + vb[1]) / 2 + dy, s))
        lab((0, 0, 0), (W, 0, 0), "%g" % W, 0, 14)
        lab((0, 0, 0), (0, H, 0), "%g" % H, -22, 0)
        lab((0, 0, 0), (0, 0, D), "%g" % D, -18, 8)
    return polys, texts


def draw_scene(cv, d, view, w, h, **kw):
    cv.delete("all")
    polys, texts = scene(d, view, w, h, **kw)
    for key, pts, fill, outline, stip, width in polys:
        flat = [c for pt in pts for c in pt]
        opt = dict(fill=fill, outline=outline, width=width)
        if stip:
            opt["stipple"] = stip
        cv.create_polygon(*flat, **opt)
    for x, y, s in texts:
        cv.create_text(x, y, text=s + " mm", fill="#555", font=("Arial", 9))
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
    ("Slot port", [B("port_on", "Slot port on"), C("port_wall", "Slot runs along", ["bottom", "top", "left", "right"]),
                   F("port_h", "Slot opening height"), B("port_full", "Slot spans full width"),
                   F("port_w", "Slot width"), F("port_off", "Slot offset"), F("port_t", "Divider / cheek thickness"),
                   B("port_auto", "Auto length from tuning"), F("tune_hz", "Tuning (Hz)"),
                   F("port_len", "Port length inside box"), B("port_through_baffle", "Baffle counts as port length"),
                   F("end_k", "End correction (x radius)")]),
    ("Bracing", [I("brace_n", "Number of braces"), F("brace_a", "Brace size A"), F("brace_b", "Brace size B"),
                 C("brace_axis", "Brace runs along", ["x", "y", "z"]), F("brace_pos", "Position 0..1")]),
    ("Sheet / cutting", [F("sheet_w", "Sheet length"), F("sheet_h", "Sheet width"), F("kerf", "Saw kerf"),
                         F("margin", "Edge margin")]),
]


class App:
    def __init__(self, root):
        self.root = root
        root.title("SubBox Designer - real net volume, slot ports, cut lists")
        root.geometry("1400x880")
        self.p = Params()
        self.d = None
        self.parts = []
        self.view = View()
        self.vars, self.entries = {}, {}
        self._busy = False
        self._after = None
        self._drag = None
        self.mode = tk.StringVar(value="solid")
        self.explode = tk.DoubleVar(value=0.0)
        self.show_air = tk.BooleanVar(value=True)
        self.hide = {g: tk.BooleanVar(value=(g in ("right", "back"))) for g in PANEL_GROUPS + ["port", "brace"]}
        self.sec_view = tk.StringVar(value="side")
        self.sec_pos = tk.DoubleVar(value=300.0)
        self.target_var = tk.StringVar(value="75")
        self.axis_var = tk.StringVar(value="depth")
        self._build_ui()
        self.sync_vars_from_params()
        self.update_all()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        root = self.root
        bar = ttk.Frame(root)
        bar.pack(side="top", fill="x", padx=6, pady=4)
        for text, cmd in (("Open project", self.open_project), ("Save project", self.save_project),
                          ("Export cut list (txt)", self.export_txt), ("CSV", self.export_csv),
                          ("Sheets SVG", self.export_svg), ("Sheets DXF", self.export_dxf),
                          ("Export all", self.export_all)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=2)
        ttk.Button(bar, text="Reset", command=self.reset_defaults).pack(side="right", padx=2)

        pw = ttk.PanedWindow(root, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw, width=340)
        right = ttk.Frame(pw)
        pw.add(left, weight=0)
        pw.add(right, weight=1)

        # scrollable parameter column
        cv = tk.Canvas(left, width=330, highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._param_canvas = cv

        def wheel(e):
            cv.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")
        cv.bind("<Enter>", lambda e: (cv.bind_all("<MouseWheel>", wheel), cv.bind_all("<Button-4>", wheel),
                                      cv.bind_all("<Button-5>", wheel)))
        cv.bind("<Leave>", lambda e: (cv.unbind_all("<MouseWheel>"), cv.unbind_all("<Button-4>"),
                                      cv.unbind_all("<Button-5>")))

        base = Params()
        for title, rows in SECTIONS:
            lf = ttk.LabelFrame(inner, text=title)
            lf.pack(fill="x", padx=6, pady=4)
            lf.columnconfigure(1, weight=1)
            for r, (kind, key, label, choices) in enumerate(rows):
                ttk.Label(lf, text=label).grid(row=r, column=0, sticky="w", padx=4, pady=1)
                if kind == "b":
                    var = tk.BooleanVar(value=getattr(base, key))
                    w = ttk.Checkbutton(lf, variable=var, command=self.schedule)
                elif kind == "c":
                    var = tk.StringVar(value=getattr(base, key))
                    w = ttk.Combobox(lf, textvariable=var, values=choices, state="readonly", width=10)
                    w.bind("<<ComboboxSelected>>", lambda e: self.schedule())
                else:
                    var = tk.StringVar(value=str(getattr(base, key)))
                    w = tk.Entry(lf, textvariable=var, width=11, justify="right")
                    var.trace_add("write", lambda *a: self.schedule())
                w.grid(row=r, column=1, sticky="e", padx=4, pady=1)
                self.vars[key] = var
                self.entries[key] = (w, kind)

        sol = ttk.LabelFrame(inner, text="Solver: hit a target NET volume")
        sol.pack(fill="x", padx=6, pady=4)
        ttk.Label(sol, text="Target net (L)").grid(row=0, column=0, sticky="w", padx=4)
        tk.Entry(sol, textvariable=self.target_var, width=9, justify="right").grid(row=0, column=1, sticky="e", padx=4)
        ttk.Label(sol, text="Change dimension").grid(row=1, column=0, sticky="w", padx=4)
        ttk.Combobox(sol, textvariable=self.axis_var, values=["width", "height", "depth"], state="readonly",
                     width=8).grid(row=1, column=1, sticky="e", padx=4)
        ttk.Button(sol, text="Solve", command=self.solve).grid(row=2, column=0, columnspan=2, pady=4)
        ttk.Label(inner, text="Tip: with Auto length on, the port gets longer or shorter as the volume changes,\n"
                              "so the tuning stays put.", foreground="#666", justify="left").pack(padx=8, pady=2)

        # right side
        top = ttk.Frame(right)
        top.pack(fill="x", padx=6, pady=2)
        self.big = ttk.Label(top, text="", font=("Arial", 20, "bold"))
        self.big.pack(side="left")
        self.info = ttk.Label(top, text="", justify="left")
        self.info.pack(side="left", padx=14)
        self.bar = tk.Canvas(right, height=46, highlightthickness=0)
        self.bar.pack(fill="x", padx=6)
        self.warn = ttk.Label(right, text="", foreground="#b03020", justify="left", wraplength=980)
        self.warn.pack(fill="x", padx=8, pady=2)

        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True, padx=6, pady=4)
        t3 = ttk.Frame(nb)
        ts = ttk.Frame(nb)
        tc = ttk.Frame(nb)
        th = ttk.Frame(nb)
        nb.add(t3, text="3D view")
        nb.add(ts, text="Sections")
        nb.add(tc, text="Cut list")
        nb.add(th, text="Sheet layout")

        ctl = ttk.Frame(t3)
        ctl.pack(fill="x")
        for n in ("iso", "front3d", "front", "side", "top", "back"):
            ttk.Button(ctl, text={"front3d": "Front 3D"}.get(n, n.title()), width=8, command=lambda n=n: self.set_view(n)).pack(side="left", padx=1)
        ttk.Radiobutton(ctl, text="Solid", variable=self.mode, value="solid", command=self.redraw).pack(side="left", padx=6)
        ttk.Radiobutton(ctl, text="X-ray", variable=self.mode, value="xray", command=self.redraw).pack(side="left")
        ttk.Checkbutton(ctl, text="Show port air", variable=self.show_air, command=self.redraw).pack(side="left", padx=6)
        ttk.Label(ctl, text="Explode").pack(side="left", padx=(10, 2))
        ttk.Scale(ctl, from_=0, to=150, variable=self.explode, command=lambda v: self.redraw(), length=120).pack(side="left")
        hid = ttk.Frame(t3)
        hid.pack(fill="x")
        ttk.Label(hid, text="Hide:").pack(side="left")
        for g in PANEL_GROUPS + ["port", "brace"]:
            ttk.Checkbutton(hid, text=g, variable=self.hide[g], command=self.redraw).pack(side="left", padx=2)
        self.c3 = tk.Canvas(t3, bg="#eef1f4", highlightthickness=0)
        self.c3.pack(fill="both", expand=True)
        self.c3.bind("<Configure>", lambda e: self.redraw())
        self.c3.bind("<ButtonPress-1>", self.on_press)
        self.c3.bind("<B1-Motion>", self.on_rotate)
        for b in ("2", "3"):
            self.c3.bind("<ButtonPress-" + b + ">", self.on_press)
            self.c3.bind("<B" + b + "-Motion>", self.on_pan)
        self.c3.bind("<MouseWheel>", self.on_wheel)
        self.c3.bind("<Button-4>", self.on_wheel)
        self.c3.bind("<Button-5>", self.on_wheel)
        self.c3.bind("<Double-Button-1>", lambda e: self.set_view("iso"))
        ttk.Label(t3, text="Drag = rotate   right-drag = pan   wheel = zoom   double-click = reset",
                  foreground="#666").pack(side="bottom")

        sc = ttk.Frame(ts)
        sc.pack(fill="x")
        for n, t in (("side", "Side (cut at X)"), ("top", "Top (cut at Y)"), ("front", "Front (cut at Z)")):
            ttk.Radiobutton(sc, text=t, variable=self.sec_view, value=n, command=self.on_sec_view).pack(side="left", padx=4)
        self.sec_scale = ttk.Scale(sc, from_=0, to=600, variable=self.sec_pos, command=lambda v: self.redraw_section(),
                                   length=360)
        self.sec_scale.pack(side="left", padx=10)
        self.sec_lbl = ttk.Label(sc, text="")
        self.sec_lbl.pack(side="left")
        self.csec = tk.Canvas(ts, bg="white", highlightthickness=0)
        self.csec.pack(fill="both", expand=True)
        self.csec.bind("<Configure>", lambda e: self.redraw_section())

        self.txt = tk.Text(tc, font=("Courier New", 10), wrap="none")
        self.txt.pack(fill="both", expand=True)
        self.csheet = tk.Canvas(th, bg="#dfe3e8", highlightthickness=0)
        self.csheet.pack(fill="both", expand=True)
        self.csheet.bind("<Configure>", lambda e: self.redraw_sheets())

    # ----------------------------------------------------- parameters I/O
    def sync_vars_from_params(self):
        self._busy = True
        try:
            for key, var in self.vars.items():
                v = getattr(self.p, key)
                var.set(bool(v) if isinstance(v, bool) else (("%g" % v) if isinstance(v, float) else str(v)))
        finally:
            self._busy = False

    def read_params(self):
        p = replace(self.p)
        bad = False
        for key, var in self.vars.items():
            w, kind = self.entries[key]
            cur = getattr(p, key)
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
                    w.config(bg="white")
            except Exception:
                bad = True
                if kind in ("f", "i"):
                    w.config(bg="#ffd0d0")
        return p, bad

    def set_var(self, key, value):
        self._busy = True
        try:
            v = self.vars[key]
            v.set(("%.2f" % value).rstrip("0").rstrip(".") if isinstance(value, float) else value)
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
        self._after = self.root.after(120, self.update_all)

    def update_all(self):
        self._after = None
        self.p, bad = self.read_params()
        p = self.p
        # enable / disable dependent fields
        def state(key, on):
            w, kind = self.entries[key]
            try:
                w.config(state=("normal" if on else "disabled") if kind != "c" else ("readonly" if on else "disabled"))
            except Exception:
                pass
        state("port_len", not (p.port_on and p.port_auto))
        state("port_w", p.port_on and not p.port_full)
        state("port_off", p.port_on and not p.port_full)
        try:
            d = resolve(p)
        except DesignError as e:
            self.d = None
            self.big.config(text="--")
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
        v = d.vol
        self.big.config(text="NET %.2f L" % (v["net"] / LITRE))
        naive = (v["cavity"][0] * v["cavity"][1] * v["cavity"][2]) / LITRE
        lines = ["Inside %.0f x %.0f x %.0f mm  |  gross %.2f L  |  lost to port %.2f L, drivers %.2f L, braces %.2f L"
                 % (v["cavity"][0], v["cavity"][1], v["cavity"][2], naive,
                    (v["port_air"] + v["port_walls"]) / LITRE, v["drivers"] / LITRE, max(0.0, v["braces"] - v["overlap"]) / LITRE)]
        if p.port_on:
            t = d.tune
            lines.append("Port %.0f x %.0f mm, %.0f mm long  ->  tuned %.1f Hz (target %.1f Hz)"
                         % (t["pw"], p.port_h, p.port_len, t["fb"], p.tune_hz))
        self.info.config(text="\n".join(lines))
        self.warn.config(text="\n".join("! " + w for w in d.warnings) + ("\nSome fields have invalid numbers." if bad else ""))
        draw_volume_bar(self.bar, d, max(300, self.bar.winfo_width()), 46)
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

    def on_sec_view(self, keep=False):
        if self.d is None:
            return
        lo, hi = section_range(self.d, self.sec_view.get())
        self.sec_scale.config(from_=lo, to=hi)
        cur = float(self.sec_pos.get())
        if not keep or not (lo <= cur <= hi):
            # default: through the middle (this is where the driver and slot show up)
            cur = (lo + hi) / 2.0
            if self.sec_view.get() == "side":
                if self.d.slot_rect:      # through the slot: shows port air, divider and driver together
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
        sheets = nest(self.parts, self.p.sheet_w, self.p.sheet_h, self.p.kerf, self.p.margin)
        self.sheets = sheets
        draw_sheets(self.csheet, sheets, max(300, self.csheet.winfo_width()))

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

    def save_project(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("SubBox project", "*.json")])
        if path:
            with open(path, "w") as fh:
                json.dump(params_to_dict(self.p), fh, indent=2)

    def open_project(self):
        path = filedialog.askopenfilename(filetypes=[("SubBox project", "*.json")])
        if path:
            with open(path) as fh:
                self.p = params_from_dict(json.load(fh))
            self.sync_vars_from_params()
            self.update_all()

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
        with open(j("subbox_project.json"), "w") as fh:
            json.dump(params_to_dict(self.p), fh, indent=2)
        messagebox.showinfo("Export", "Saved 5 files to\n" + folder)


def main():
    if tk is None:
        print("tkinter is not installed.  On Debian/Ubuntu:  sudo apt install python3-tk")
        sys.exit(1)
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
