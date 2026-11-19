"""Vehicle definitions: one builder function per model.

Each builder makes coarse geometry (boxes, lofts, wheels) and paints four elevation
drawings (plan, side, front, rear; see modelgen) that carry the detail.  The plan
drawing matters most because ATAK's palette icon is an orthographic top view.

Dimensions are metres.  tools/SOURCES.md records what each model is based on and
what is still a guess.  No logos, emblems or text are drawn, with one exception: the
police and fire models carry the emergency number "110" / "119" on the roof (see
roof_number), drawn with the project's own block digits rather than a font.
"""
from __future__ import annotations

import math

from modelgen import P, Model, mix, shade

# ---- palette ---------------------------------------------------------------
RED = "#c8102e"
FIRE_LIGHT = "#ff2a2a"
WHITE = "#f2f2f2"
GLASS = "#22303c"
GLASS_HI = "#3e566b"
CHROME = "#b8bcc0"
ALU = "#b4b9be"
DARK = "#2a2a2a"
BLACK = "#151515"
GREY = "#7d8287"
BLUE = "#1f4fa0"
NAVY = "#1b2433"
LIGHT_BLUE = "#2a6cff"
YELLOW = "#f2c200"
AMBER = "#ffb000"
ORANGE = "#f28c00"
GREEN = "#1f8a4c"
SILVER = "#d5d8db"
TAN = "#c9b48a"
WATER_BLUE = "#0067b1"
RUBBER = "#3a3d40"
ORANGE_BOAT = "#ff6a13"
LAMP = "#e9eef2"
TAIL = "#b0101a"
CHEV_RED = "#d0021b"
CHEV_YEL = "#ffd100"
LIME = "#d6f000"
BUMPER = "#3b3e42"


def frange(a, b, step):
    v = a
    while v < b - 1e-9:
        yield v
        v += step


# ---- painting helpers (canvas coordinates, see modelgen docstring) ---------
def _clip(pts, u0, v0, u1, v1):
    """Sutherland-Hodgman clip of a polygon to an axis-aligned rectangle."""
    def cut(poly, inside, inter):
        out = []
        for k in range(len(poly)):
            a, b = poly[k - 1], poly[k]
            ia, ib = inside(a), inside(b)
            if ib:
                if not ia:
                    out.append(inter(a, b))
                out.append(b)
            elif ia:
                out.append(inter(a, b))
        return out

    def lerp_u(a, b, u):
        t = (u - a[0]) / (b[0] - a[0])
        return (u, a[1] + (b[1] - a[1]) * t)

    def lerp_v(a, b, v):
        t = (v - a[1]) / (b[1] - a[1])
        return (a[0] + (b[0] - a[0]) * t, v)

    for inside, inter in (
            (lambda p: p[0] >= u0, lambda a, b: lerp_u(a, b, u0)),
            (lambda p: p[0] <= u1, lambda a, b: lerp_u(a, b, u1)),
            (lambda p: p[1] >= v0, lambda a, b: lerp_v(a, b, v0)),
            (lambda p: p[1] <= v1, lambda a, b: lerp_v(a, b, v1))):
        if not pts:
            return []
        pts = cut(pts, inside, inter)
    return pts


def chevrons(c, u0, v0, u1, v1, c1=CHEV_RED, c2=CHEV_YEL, pitch=0.16):
    """Inverted-V hazard stripes (pointing up) filling the rectangle."""
    c.rect(u0, v0, u1, v1, c2)
    mid = (u0 + u1) / 2
    span = (u1 - u0) + (v1 - v0)
    for k in range(-int(span / pitch) - 2, int(span / pitch) + 2, 2):
        o1, o2 = k * pitch, (k + 1) * pitch
        left = [(u0, v0 - o1), (mid, v0 + (mid - u0) - o1),
                (mid, v0 + (mid - u0) - o2), (u0, v0 - o2)]
        right = [(u1, v0 - o1), (mid, v0 + (u1 - mid) - o1),
                 (mid, v0 + (u1 - mid) - o2), (u1, v0 - o2)]
        for poly, a, b in ((left, u0, mid), (right, mid, u1)):
            cp = _clip(poly, a, v0, b, v1)
            if len(cp) >= 3:
                c.poly(cp, c1)


def battenburg(c, u0, v0, u1, v1, rows, c1, c2, aspect=1.5):
    h = (v1 - v0) / rows
    w = h * aspect
    n = max(1, round((u1 - u0) / w))
    w = (u1 - u0) / n
    for i in range(n):
        for j in range(rows):
            c.rect(u0 + i * w, v0 + j * h, u0 + (i + 1) * w, v0 + (j + 1) * h,
                   c1 if (i + j) % 2 == 0 else c2)


def shutter(c, u0, v0, u1, v1, base=ALU):
    """Roller shutter seen face-on (v up): slats and a bottom bar."""
    c.rect(u0, v0, u1, v1, base, outline=shade(base, -0.4), width=0.025)
    for v in frange(v0 + 0.12, v1 - 0.03, 0.075):
        c.line([(u0 + 0.03, v), (u1 - 0.03, v)], shade(base, -0.16), 0.012)
        c.line([(u0 + 0.03, v + 0.016), (u1 - 0.03, v + 0.016)], shade(base, 0.12), 0.008)
    c.rect(u0 + 0.03, v0 + 0.02, u1 - 0.03, v0 + 0.09, shade(base, -0.32))
    # lift bar and lock at the bottom
    um = (u0 + u1) / 2
    c.rect(um - min(0.25, (u1 - u0) * 0.3), v0 + 0.04, um + min(0.25, (u1 - u0) * 0.3),
           v0 + 0.07, CHROME)
    c.rect(um - 0.025, v0 + 0.1, um + 0.025, v0 + 0.15, "#1d1f21")


def louvres(c, u0, v0, u1, v1, base, pitch=0.06, vertical=False):
    c.rect(u0, v0, u1, v1, base, outline=shade(base, -0.35), width=0.02)
    if vertical:
        for u in frange(u0 + pitch, u1 - 0.01, pitch):
            c.line([(u, v0 + 0.03), (u, v1 - 0.03)], shade(base, -0.3), 0.015)
    else:
        for v in frange(v0 + pitch, v1 - 0.01, pitch):
            c.line([(u0 + 0.03, v), (u1 - 0.03, v)], shade(base, -0.3), 0.015)


def tread(c, u0, v0, u1, v1, base=ALU, step=0.13):
    """Aluminium tread plate (walkways, decks)."""
    c.rect(u0, v0, u1, v1, base, outline=shade(base, -0.35), width=0.02)
    for i, v in enumerate(frange(v0 + 0.07, v1 - 0.03, step / 2)):
        off = (i % 2) * step / 2
        for u in frange(u0 + 0.06 + off, u1 - 0.03, step):
            d = 0.022 if i % 2 else -0.022
            c.line([(u - 0.022, v - d), (u + 0.022, v + d)], shade(base, -0.22), 0.012)


def hatch(c, u, v, r, base, ring=None):
    c.circle(u, v, r, ring or shade(base, -0.35))
    c.circle(u, v, r * 0.82, base)
    c.circle(u, v, r * 0.5, shade(base, -0.08))
    c.line([(u - r * 0.55, v), (u + r * 0.55, v)], shade(base, -0.4), 0.025)


def ladder_plan(c, x0, x1, s0, s1, color=ALU, gap="#5a1018", pitch=0.28, rail=0.07):
    """Ladder seen from above (also usable face-on): rails, rungs, dark gaps."""
    c.rect(x0, s0, x1, s1, gap)
    c.rect(x0, s0, x0 + rail, s1, color)
    c.rect(x1 - rail, s0, x1, s1, color)
    for s in frange(s0 + pitch / 2, s1, pitch):
        c.rect(x0 + rail, s - 0.022, x1 - rail, s + 0.022, shade(color, -0.12))


REVERSE = "#f4f1e6"               # reversing-lamp lens
TINT = "#0b1117"                  # dark band of tinted glass


def lamp(c, u0, v0, u1, v1, color):
    """Lamp: darker housing, lens and a small bright reflector spot.

    A red tail lamp on the rear drawing becomes a combination lamp with a white
    reversing-lamp section at the bottom (rear drawings have v up).
    """
    a, b = sorted((u0, u1))
    lo, hi = sorted((v0, v1))
    c.rect(a, lo, b, hi, shade(color, -0.3))
    du, dv = (b - a) * 0.18, (hi - lo) * 0.2
    la, lb, llo, lhi = a + du, b - du, lo + dv, hi - dv
    if color == TAIL and c.name == "rear" and lhi - llo > 0.05:
        split = llo + (lhi - llo) * 0.32
        c.rect(la, llo, lb, split, REVERSE)
        c.rect(la, split, lb, lhi, color)
        c.line([(la, split), (lb, split)], shade(color, -0.45), 0.008)
        llo = split
    else:
        c.rect(la, llo, lb, lhi, color)
    cu, cv = (la + lb) / 2, (llo + lhi) / 2
    hu, hv = (lb - la) * 0.2, (lhi - llo) * 0.22
    c.rect(cu - hu, cv - hv, cu + hu, cv + hv, shade(color, 0.42))


def glass_panel(c, pts, base=GLASS):
    """Opaque tinted glass: a darker tint band along the upper (high v) edge, two
    diagonal reflection bands and a dark rubber seal."""
    c.poly(pts, base)
    us = [p[0] for p in pts]
    vs = [p[1] for p in pts]
    u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
    w = (u1 - u0)
    tint = _clip(list(pts), u0, v1 - (v1 - v0) * 0.2, u1, v1)
    if len(tint) >= 3:
        c.poly(tint, mix(base, TINT, 0.45))
    for k0, k1, k2, k3, t in ((0.15, 0.32, 0.2, 0.03, 0.55), (0.4, 0.46, 0.43, 0.37, 0.32)):
        band = [(u0 + w * k0, v1), (u0 + w * k1, v1), (u0 + w * k2, v0), (u0 + w * k3, v0)]
        cp = _clip(band, u0, v0, u1, v1)
        if len(cp) >= 3:
            c.poly(cp, mix(base, GLASS_HI, t))
    c.poly(pts, None, outline=mix(base, "#06080a", 0.6), width=0.018)


PLATE = "#eceee8"                 # plain number plate: white, no characters
PLATE_EDGE = "#2a2e33"


def plate(c, cu, cv, w=0.33, h=0.15):
    """Plain number plate centred at (cu, cv): white with a dark border, no
    characters (no real registration is shown)."""
    e = 0.014
    c.rect(cu - w / 2 - e, cv - h / 2 - e, cu + w / 2 + e, cv + h / 2 + e, PLATE_EDGE)
    c.rect(cu - w / 2, cv - h / 2, cu + w / 2, cv + h / 2, PLATE)
    c.rect(cu - w / 2 + 0.02, cv + h / 2 - 0.03, cu + w / 2 - 0.02, cv + h / 2 - 0.018,
           mix(PLATE, PLATE_EDGE, 0.18))


def handle(c, u, v, w=0.13, color="#26292c"):
    """Door handle on a side drawing: recess and grip."""
    c.rect(u - w / 2, v - 0.03, u + w / 2, v + 0.03, shade(color, 0.25))
    c.rect(u - w / 2 + 0.015, v - 0.012, u + w / 2 - 0.015, v + 0.012, color)


def panel_shade(c, u0, v0, u1, v1, color, top=0.06, bottom=-0.07, steps=5):
    """Subtle vertical two-tone on a large flat panel (v up): lighter towards the top,
    darker towards the bottom, painted as a few flat bands."""
    h = (v1 - v0) / steps
    for k in range(steps):
        t = k / (steps - 1)
        c.rect(u0, v0 + k * h, u1, v0 + (k + 1) * h + 1e-3,
               shade(color, bottom + (top - bottom) * t))


REFLECT_RED, REFLECT_WHITE = "#d01c24", "#f4f4f0"


def reflective_tape(c, u0, u1, v, h=0.05, seg=0.3):
    """Segmented red / white retro-reflective conspicuity tape along u at height v."""
    k = 0
    u = u0
    while u < u1 - 1e-6:
        c.rect(u, v, min(u + seg, u1), v + h, REFLECT_RED if k % 2 == 0 else REFLECT_WHITE)
        u += seg
        k += 1


def side_markers(m, s0, s1, y, pitch=1.5, color=AMBER):
    """Amber side-marker lamps along the lower body edge (side drawing)."""
    n = max(1, round((s1 - s0) / pitch))
    for k in range(n + 1):
        s = s0 + (s1 - s0) * k / n
        lamp(m.side, s - 0.05, y, s + 0.05, y + 0.06, color)


# ---- roof numbers ------------------------------------------------------------
# Block digits for the roof numbers "110" (police) and "119" (fire), built from
# rectangles and one slanted flag in glyph units: height 1.0 (towards the tail), stroke
# DIGIT_STROKE.  No font file is used.  Only the digits 0, 1 and 9 and the letters of
# "TAXI" are needed.
DIGIT_STROKE = 0.19
DIGIT_GAP = 0.14
DIGIT_WIDTH = {"0": 0.6, "1": 0.5, "9": 0.6, "T": 0.6, "A": 0.6, "X": 0.6, "I": 0.19}


def _digit_shapes(ch, w, t):
    """(kind, geometry) list for one digit in a w x 1 box; v grows towards the tail."""
    if ch == "0":
        return [("rect", (0, 0, w, t)), ("rect", (0, 1 - t, w, 1)),
                ("rect", (0, 0, t, 1)), ("rect", (w - t, 0, w, 1))]
    if ch == "1":
        a, b = (w - t) / 2, (w + t) / 2
        return [("rect", (a, 0, b, 1)), ("rect", (0, 1 - t, w, 1)),
                ("poly", ((a, 0), (a + 0.01, t * 1.25), (0, t * 2.05), (0, t * 0.8)))]
    if ch == "9":
        mid = 0.46
        return [("rect", (0, 0, w, t)), ("rect", (0, mid, w, mid + t)),
                ("rect", (0, 1 - t, w, 1)), ("rect", (0, 0, t, mid + t)),
                ("rect", (w - t, 0, w, 1))]
    if ch == "T":
        return [("rect", (0, 0, w, t)), ("rect", ((w - t) / 2, 0, (w + t) / 2, 1))]
    if ch == "A":
        mid = 0.5
        return [("rect", (0, 0, w, t)), ("rect", (0, mid, w, mid + t)),
                ("rect", (0, 0, t, 1)), ("rect", (w - t, 0, w, 1))]
    if ch == "X":
        d = t * 1.15
        return [("poly", ((0, 0), (d, 0), (w, 1), (w - d, 1))),
                ("poly", ((w - d, 0), (w, 0), (d, 1), (0, 1)))]
    if ch == "I":
        return [("rect", (0, 0, w, 1))]
    raise ValueError(f"no block glyph for {ch!r}")


def number_width(text, aspect=1.0):
    """Width of `text` in digit heights (aspect < 1 narrows the glyphs)."""
    return sum(DIGIT_WIDTH[ch] * aspect for ch in text) + DIGIT_GAP * aspect * (len(text) - 1)


def roof_number(m: Model, text, cu, cv, h, color, *, panel=None, pad=0.1, aspect=1.0):
    """Paint `text` on the plan drawing, centred at (cu, cv), digits h metres tall.

    The digits read upright in the palette icon (nose up): u (right) runs along the
    text, the tops of the digits face the nose.  `panel` paints a plain backing
    rectangle `pad` metres larger than the digits.
    """
    t = m.top
    tw = number_width(text, aspect) * h
    u, v0 = cu - tw / 2, cv - h / 2
    if panel:
        t.rect(u - pad, v0 - pad, u + tw + pad, v0 + h + pad, panel)
    for ch in text:
        w = DIGIT_WIDTH[ch] * aspect
        for kind, g in _digit_shapes(ch, w, DIGIT_STROKE):
            if kind == "rect":
                t.rect(u + g[0] * h, v0 + g[1] * h, u + g[2] * h, v0 + g[3] * h, color)
            else:
                t.poly([(u + a * h, v0 + b * h) for a, b in g], color)
        u += (w + DIGIT_GAP * aspect) * h
    return tw


POLICE_NO, FIRE_NO = "110", "119"


def cab_number(m: Model, cab, text, color, *, s_end=None, max_h=1.0):
    """Roof number on a truck_cab roof, behind its light bar; returns the digit height."""
    v0, v1 = cab["f"] + 0.38, (s_end or cab["s1"]) - 0.08
    h = min(max_h, v1 - v0, (2 * cab["hw3"] - 0.24) / number_width(text))
    roof_number(m, text, 0.0, (v0 + v1) / 2, h, color)
    return h


# ---- geometry helpers --------------------------------------------------------
def chassis(m: Model, s0, s1, hw, y0=0.45, y1=0.8):
    m.box(s0, s1, -hw + 0.15, hw - 0.15, y0, y1, DARK)


def wheels(m: Model, hw, r, axles, width=0.3, arch=True, arch_color="#1d1e20"):
    """axles: list of (s, dual).  Paints wheel-arch shadows on the side drawing."""
    for s, dual in axles:
        if arch:
            m.side.circle(s, r, r + 0.07, arch_color, outline=shade(arch_color, 0.16),
                          width=0.025)
        m.axle(s, hw - 0.02, r, width=width, dual=dual)


def light_bar(m: Model, s, y, half, cols, depth=0.28, h=0.11, base="#2b2b2b"):
    """Roof light bar with individual lamp segments."""
    m.box(s, s + depth, -half, half, y, y + h, P, rear=base)
    t, fr = m.top, m.front
    t.rect(-half, s, half, s + depth, base)
    fr.rect(-half, y, half, y + h, base)
    n = len(cols)
    seg = (2 * half - 0.04) / n
    for k, col in enumerate(cols):
        x0 = -half + 0.02 + k * seg
        t.rect(x0 + 0.012, s + 0.035, x0 + seg - 0.012, s + depth - 0.035, col)
        t.rect(x0 + seg * 0.3, s + 0.08, x0 + seg * 0.7, s + depth - 0.08, shade(col, 0.45))
        t.rect(x0 + seg * 0.42, s + 0.11, x0 + seg * 0.58, s + depth - 0.11, shade(col, 0.75))
        fr.rect(x0 + 0.012, y + 0.018, x0 + seg - 0.012, y + h - 0.018, col)
        fr.rect(x0 + seg * 0.3, y + 0.03, x0 + seg * 0.7, y + h - 0.03, shade(col, 0.4))
    # dark centre divider and end caps (plan and front)
    for c, a0, a1 in ((t, s, s + depth), (fr, y, y + h)):
        c.rect(-0.015, a0, 0.015, a1, shade(base, -0.4))
        c.rect(-half, a0, -half + 0.02, a1, CHROME)
        c.rect(half - 0.02, a0, half, a1, CHROME)
    m.side.rect(s, y, s + depth, y + h, base)
    m.side.rect(s + 0.03, y + 0.015, s + depth - 0.03, y + h - 0.015, cols[0])
    m.side.rect(s + depth * 0.35, y + h * 0.35, s + depth * 0.65, y + h * 0.65,
                shade(cols[0], 0.45))


MIRROR_GLASS = "#6d8190"


def mirrors(m: Model, s, hw, y, out=0.11, h=0.42, arm_y=None):
    """Truck-style mirrors: arm from the body, head just outside it."""
    arm_y = y + h * 0.7 if arm_y is None else arm_y
    for sg in (-1, 1):
        a, b = sorted((sg * hw, sg * (hw + out)))
        m.box(s + 0.04, s + 0.1, a, b, arm_y, arm_y + 0.05, BLACK)
        a, b = sorted((sg * (hw + out - 0.07), sg * (hw + out)))
        m.box(s, s + 0.14, a, b, y, y + h, BLACK, rear=MIRROR_GLASS)


def truck_cab(m: Model, *, length, hw, floor, belt, roof, color, s0=0.1, roof_color=None,
              crew=False, slope=0.22, chamfer=0.16, bumper=BUMPER, lights=None,
              light_half=None, mirror=True, grille=None):
    """Flat-nosed (cab-over) truck cab with sloped, wrap-around windscreen."""
    s1 = s0 + length
    c = chamfer
    lower = [(-hw + c, s0), (hw - c, s0), (hw, s0 + c), (hw, s1), (-hw, s1), (-hw, s0 + c)]
    m.loft(lower, floor, lower, belt, P, rear=DARK)
    hw2, hw3, c3, f = hw - 0.03, hw - 0.1, c + 0.06, s0 + slope
    ub = [(-hw2 + c, s0 + 0.02), (hw2 - c, s0 + 0.02), (hw2, s0 + 0.02 + c), (hw2, s1),
          (-hw2, s1), (-hw2, s0 + 0.02 + c)]
    ut = [(-hw3 + c3, f), (hw3 - c3, f), (hw3, f + c3), (hw3, s1), (-hw3, s1), (-hw3, f + c3)]
    m.loft(ub, belt, ut, roof, P, rear=DARK, skip=("bottom",))
    m.box(s0 - 0.1, s0 + 0.1, -hw + 0.03, hw - 0.03, floor - 0.3, floor + 0.02, bumper,
          front=P)
    rc = roof_color or color
    # plan
    t = m.top
    t.rect(-hw, s0, hw, s1, color)
    t.rect(-hw3, f, hw3, s1, rc)
    t.rect(-hw3 + 0.07, f + 0.1, hw3 - 0.07, s1 - 0.08, None, outline=shade(rc, -0.14),
           width=0.025)
    for x in (-hw3 * 0.42, hw3 * 0.42):
        t.line([(x, f + 0.2), (x, s1 - 0.2)], shade(rc, -0.07), 0.05)
    # front: lower cab, windscreen, grille, lamps
    fr = m.front
    fr.rect(-hw, floor, hw, roof, color)
    bh, th = hw2 - c - 0.03, hw3 - c3 - 0.01
    glass_panel(fr, [(-bh, belt + 0.06), (bh, belt + 0.06), (th, roof - 0.09), (-th, roof - 0.09)])
    for x in (-bh * 0.5, bh * 0.45):
        fr.line([(x - 0.3, belt + 0.09), (x, belt + 0.12)], "#111111", 0.025)
    g = grille or shade(color, -0.45)
    gy0, gy1 = floor + (belt - floor) * 0.42, belt - 0.1
    louvres(fr, -hw * 0.52, gy0, hw * 0.52, gy1, g, pitch=0.07)
    fr.rect(-hw * 0.54, gy1, hw * 0.54, gy1 + 0.035, CHROME)        # grille trim
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.07), sg * (hw - 0.38)))
        lamp(fr, a, floor + 0.08, b, floor + 0.28, LAMP)
        a, b = sorted((sg * (hw - 0.07), sg * (hw - 0.17)))
        lamp(fr, a, floor + 0.3, b, floor + 0.38, AMBER)
    truck_bumper_front(m, hw, floor, bumper)
    # side: doors and windows
    sd = m.side
    sd.rect(s0, floor, s1, roof, color)
    d1 = min(s0 + 1.12, s1 - 0.08)
    glass_panel(sd, [(s0 + 0.04, belt + 0.06), (d1 - 0.07, belt + 0.06),
                     (d1 - 0.07, roof - 0.1), (s0 + slope + 0.06, roof - 0.1)])
    sd.rect(s0 + 0.16, floor + 0.04, d1, roof - 0.05, None, outline=shade(color, -0.35),
            width=0.018)
    handle(sd, d1 - 0.14, belt - 0.12)
    # boarding step recessed in the lower door, with tread
    sd.rect(s0 + 0.3, floor + 0.03, d1 - 0.12, floor + 0.15, "#2a2d30")
    sd.rect(s0 + 0.32, floor + 0.11, d1 - 0.14, floor + 0.14, ALU)
    if crew and s1 - d1 > 0.6:
        glass_panel(sd, [(d1 + 0.06, belt + 0.06), (s1 - 0.12, belt + 0.06),
                         (s1 - 0.12, roof - 0.1), (d1 + 0.06, roof - 0.1)])
        sd.rect(d1 + 0.02, floor + 0.04, s1 - 0.06, roof - 0.05, None,
                outline=shade(color, -0.35), width=0.018)
        handle(sd, s1 - 0.2, belt - 0.12)
    lamp(sd, s0 + 0.04, floor + 0.08, s0 + 0.14, floor + 0.18, AMBER)
    if mirror:
        mirrors(m, s0 + 0.18, hw, belt - 0.05)
    if lights:
        light_bar(m, f + 0.05, roof, light_half or (hw3 - 0.12), lights)
    return {"s1": s1, "f": f, "hw3": hw3, "roof": roof}


def truck_bumper_front(m: Model, hw, floor, color=BUMPER):
    """Front face of a truck_cab bumper (floor - 0.3 .. floor): plain plate in the
    centre, fog lamps and tow-hook recess."""
    fr = m.front
    fr.rect(-hw + 0.03, floor - 0.3, hw - 0.03, floor + 0.02, color)
    fr.rect(-hw + 0.03, floor - 0.02, hw - 0.03, floor + 0.02, shade(color, 0.12))
    plate(fr, 0.0, floor - 0.15, 0.4, 0.17)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.14), sg * (hw - 0.34)))
        lamp(fr, a, floor - 0.22, b, floor - 0.1, "#fff4cf")
        a, b = sorted((sg * 0.34, sg * 0.42))
        fr.rect(a, floor - 0.2, b, floor - 0.12, shade(color, -0.4))


def box_body(m: Model, s0, s1, hw, y0, y1, color, *, front=DARK):
    """Plain body box with its paint on the plan, side and rear drawings (subtle
    vertical two-tone on the large side and rear panels)."""
    m.box(s0, s1, -hw, hw, y0, y1, P, front=front)
    m.top.rect(-hw, s0, hw, s1, color)
    m.top.rect(-hw, s0, hw, s1, None, outline=shade(color, -0.12), width=0.03)
    panel_shade(m.side, s0, y0, s1, y1, color)
    panel_shade(m.rear, -hw, y0, hw, y1, color)


def stripe(m: Model, s0, s1, y0, y1, color):
    m.side.rect(s0, y0, s1, y1, color)


def tail_lights(m: Model, hw, y, h=0.22, w=0.16):
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.06), sg * (hw - 0.06 - w)))
        lamp(m.rear, a, y, b, y + h, TAIL)
        a2, b2 = sorted((sg * (hw - 0.08 - w), sg * (hw - 0.08 - w - 0.1)))
        m.rear.rect(a2, y + 0.02, b2, y + h - 0.02, AMBER)


def rear_bumper(m: Model, s, hw, y0, y1, color=BUMPER, plate_on=True):
    """Rear bumper / underrun bar; its rear face carries a plain plate and red
    reflectors (rear drawing)."""
    m.box(s - 0.12, s, -hw + 0.04, hw - 0.04, y0, y1, color, rear=P)
    r = m.rear
    r.rect(-hw + 0.04, y0, hw - 0.04, y1, color)
    r.rect(-hw + 0.04, y1 - 0.025, hw - 0.04, y1, shade(color, 0.14))
    h = min(0.17, (y1 - y0) - 0.05)
    if plate_on and h > 0.08:
        plate(r, 0.0, (y0 + y1) / 2 - 0.005, h * 2.2, h)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.1), sg * (hw - 0.26)))
        lamp(r, a, y0 + 0.04, b, min(y1 - 0.04, y0 + 0.14), shade(TAIL, 0.08))


def strobes(m: Model, positions, y, color=FIRE_LIGHT):
    """Small side warning lamps (painted)."""
    for s in positions:
        lamp(m.side, s - 0.07, y, s + 0.07, y + 0.07, color)


# ---- fire ------------------------------------------------------------------
FIRE_BAR = [FIRE_LIGHT, "#ff6060", FIRE_LIGHT, FIRE_LIGHT, "#ff6060", FIRE_LIGHT]


def _fire_rear(m, hw, y0, y1, shutter_top=None):
    r = m.rear
    if shutter_top:
        shutter(r, -hw + 0.12, y0 + 0.62, hw - 0.12, shutter_top)
    chevrons(r, -hw + 0.02, y0 + 0.02, hw - 0.02, y0 + 0.55)
    tail_lights(m, hw, y0 + 0.62, h=0.25)


def _fire_ladder_access(m, s, hw, y0, y1):
    """Rear access ladder on the right rear corner (painted on rear and plan)."""
    ladder_plan(m.rear, hw - 0.5, hw - 0.12, y0 + 0.1, y1 - 0.05, ALU, gap=shade(RED, -0.4))
    m.top.rect(hw - 0.5, s - 0.08, hw - 0.12, s, ALU)


# Taichung 2025-2026 deliveries (catalog v12): yellow-green reflective hatching on red
# along the body and cab doors, recessed lettering panels, broad rear diagonals.
FLUO = "#e2ef12"


def fluo_band(m: Model, s0, s1, y0, y1, pitch=0.13):
    """Reflective hatched band (yellow-green diagonals on red) on the side drawing."""
    diag_stripes(m.side, s0, y0, s1, y1, FLUO, RED, pitch=pitch)


def slash_bands(c, s_lo, y_lo, s_hi, y_hi, width, gap, n, color, clip):
    """n parallel diagonal bands from (s_lo, y_lo) up to (s_hi, y_hi), offset towards
    +s by width + gap and clipped to clip = (u0, v0, u1, v1)."""
    for k in range(n):
        o = k * (width + gap)
        band = [(s_lo + o, y_lo), (s_lo + o + width, y_lo), (s_hi + o + width, y_hi),
                (s_hi + o, y_hi)]
        cp = _clip(band, *clip)
        if len(cp) >= 3:
            c.poly(cp, color)


def taichung_livery(m: Model, band, rear=None, *, pitch=0.13, width=0.09, gap=0.07):
    """Taichung fire livery on the side drawing: the hatched band = (s0, s1, y0, y1) along
    the body and cab door, and optionally a double diagonal rising from the band's top
    edge at the rear upper corner, rear = (c0, c1, top, s_lo, s_hi): clipped to the bay
    c0..c1 below top, the first band's lower end at s_lo and upper end at s_hi."""
    s0, s1, y0, y1 = band
    fluo_band(m, s0, s1, y0, y1, pitch=pitch)
    if rear:
        c0, c1, top, s_lo, s_hi = rear
        slash_bands(m.side, s_lo, y1, s_hi, top, width, gap, 2, FLUO, (c0, y1, c1, top))


def lettering_panel(c, s0, s1, y0, y1, n=8, base=None, ink=WHITE):
    """Recessed panel with n white block glyphs standing in for the agency name
    (no font: the blocks only suggest a line of characters)."""
    base = base or shade(RED, -0.18)
    c.rect(s0, y0, s1, y1, base, outline=shade(RED, -0.45), width=0.02)
    g = min((y1 - y0) * 0.62, (s1 - s0) / (n * 1.45))
    pitch = (s1 - s0) / n
    vm = (y0 + y1) / 2
    for k in range(n):
        u = s0 + pitch * (k + 0.5)
        a, b, lo, hi = u - g / 2, u + g / 2, vm - g / 2, vm + g / 2
        t = g * 0.17
        c.rect(a, hi - t, b, hi, ink)                      # top stroke
        c.rect(u - t / 2, lo, u + t / 2, hi, ink)          # stem
        c.rect(a + g * 0.08, vm - t / 2, b - g * 0.08, vm + t / 2, ink)
        c.rect(a, lo, a + t, vm, ink)
        c.rect(b - t, lo, b, vm, ink)


def _black_lower_front(m: Model, hw, floor, h, color="#1e2023"):
    """European tilt cab: black grille / bumper block across the lower front."""
    fr = m.front
    fr.rect(-hw, floor - 0.3, hw, floor + h, color)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.42)))
        lamp(fr, a, floor + 0.06, b, floor + 0.24, LAMP)
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.18)))
        fr.rect(a, floor + 0.27, b, floor + 0.34, AMBER)


def fire_pumper(i):
    """Japanese-style medium pumper (e.g. Isuzu FTR class), crew cab, ~7.6 x 2.45 x 3.1."""
    L, hw = 7.6, 1.22
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    cab = truck_cab(m, length=2.35, hw=hw, floor=0.95, belt=1.85, roof=2.85, color=RED,
                    crew=True, lights=FIRE_BAR)
    b0, by0, by1 = 2.55, 0.75, 2.75
    box_body(m, b0, L, hw, by0, by1, RED)
    m.front.rect(-hw, cab["roof"] + 0.11, hw, by1, RED)
    t = m.top
    # roof deck: tread plate, 2-section ladder (left), suction hoses (right), fill hatch
    tread(t, -hw + 0.08, b0 + 0.1, hw - 0.08, L - 0.1)
    m.box(b0 + 0.2, L - 0.15, -hw + 0.12, -0.18, by1, by1 + 0.12, P, rear=ALU, front=ALU)
    ladder_plan(t, -hw + 0.12, -0.18, b0 + 0.2, L - 0.15, ALU, gap=shade(ALU, -0.45))
    for x in (0.55, 0.9):
        m.cyl_s(b0 + 0.35, L - 0.35, x, by1 + 0.1, 0.1, BLACK, seg=6, cap=GREY)
    hatch(t, 0.2, b0 + 0.5, 0.22, ALU)
    m.box(b0 + 0.25, b0 + 0.75, 0.0, 0.42, by1, by1 + 0.12, P, rear=ALU)  # hose reel box
    t.rect(0.0, b0 + 0.25, 0.42, b0 + 0.75, shade(RED, -0.1), outline=shade(RED, -0.4),
           width=0.03)
    t.rect(hw - 0.12, b0, hw, L, RED)
    t.rect(-hw, b0, -hw + 0.08, L, RED)
    _fire_ladder_access(m, L, hw, by0, by1)
    # sides: lockers, stripe, strobes
    sd = m.side
    for a, b in ((2.75, 4.25), (4.4, 4.95), (5.95, 7.4)):
        shutter(sd, a, 1.25, b, 2.6)
    louvres(sd, 4.4, 1.25, 4.95, 2.6, shade(RED, -0.1), pitch=0.08)
    taichung_livery(m, (0.2, L - 0.05, 1.52, 1.84), (5.95, 7.4, 2.6, 6.07, 6.95))
    strobes(m, (2.8, 5.0, 7.3), 2.63)
    _fire_rear(m, hw, by0, by1, shutter_top=2.6)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.5, [(1.3, False), (5.3, True)])
    cab_number(m, cab, FIRE_NO, WHITE)
    return m


def fire_tanker(i):
    """Three-axle (6x4) water tanker on a MAN TGS-class tilt cab, Taichung 2025 batch,
    9.525 x 2.55 x 3.38 (handover signboard)."""
    L, hw = 9.525, 1.275
    m = Model(i, L)
    chassis(m, 0.45, L - 0.3, hw)
    floor = 1.25
    cab = truck_cab(m, length=2.3, hw=hw, floor=floor, belt=2.1, roof=3.12, color=RED,
                    lights=FIRE_BAR, bumper=BLACK, grille="#1e2023", slope=0.25)
    _black_lower_front(m, hw, floor, 0.36)
    # box body over the water tank: front locker column, lettering bay, rear column
    b0, by0, by1 = 2.5, 0.85, 3.0
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd = m.top, m.side
    # roof: edge rails, centre walkway, two manholes, monitor on a frame of floodlights
    t.rect(-hw + 0.05, b0 + 0.05, hw - 0.05, L - 0.05, None, outline=shade(RED, -0.3),
           width=0.03)
    tread(t, -0.4, b0 + 0.15, 0.4, L - 0.15)
    for x in (-hw + 0.1, hw - 0.1):
        t.line([(x, b0 + 0.15), (x, L - 0.15)], ALU, 0.04)
    for s in (6.6, 8.4):
        hatch(t, 0, s, 0.3, ALU)
    ms = 4.9
    m.box(ms - 0.35, ms + 0.35, -0.35, 0.35, by1, by1 + 0.1, DARK)
    m.cyl_y(ms, 0.0, by1 + 0.1, by1 + 0.27, 0.15, FIRE_LIGHT, seg=8)
    m.cyl_s(ms - 0.75, ms, 0.0, by1 + 0.305, 0.075, FIRE_LIGHT, seg=6, cap=DARK)
    t.rect(-0.35, ms - 0.35, 0.35, ms + 0.35, DARK)
    t.circle(0, ms, 0.15, FIRE_LIGHT)
    t.rect(-0.075, ms - 0.75, 0.075, ms, FIRE_LIGHT)
    for x in (-0.75, 0.75):                              # floodlight posts either side
        m.box(ms - 0.1, ms + 0.1, x - 0.1, x + 0.1, by1, by1 + 0.32, P, front=DARK,
              rear=DARK)
        lamp(t, x - 0.1, ms - 0.1, x + 0.1, ms + 0.1, LAMP)
    # sides
    shutter(sd, b0 + 0.12, 1.05, b0 + 1.15, 2.92)                  # front column
    rs0 = L - 1.25
    shutter(sd, rs0, 1.05, L - 0.12, 2.92)                         # rear column
    sd.rect(b0 + 1.3, 1.05, rs0 - 0.15, 2.92, None, outline=shade(RED, -0.4), width=0.02)
    lettering_panel(sd, b0 + 1.45, rs0 - 0.3, 2.25, 2.78)
    for a, b in ((b0 + 1.3, 5.8), (5.95, rs0 - 0.15)):            # lower lockers
        sd.rect(a, 1.05, b, 1.45, None, outline=shade(RED, -0.4), width=0.02)
    taichung_livery(m, (0.2, L - 0.05, 1.55, 1.92), (rs0, L - 0.12, 2.92, rs0 + 0.05, L - 0.55))
    sd.rect(b0, 0.85, L, 0.98, shade(RED, -0.3))                   # skirt edge
    strobes(m, (2.65, 6.2, 9.3), 2.94)
    _fire_rear(m, hw, by0, by1, shutter_top=2.88)
    _fire_ladder_access(m, L, hw, by0, by1)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.54, [(1.45, False), (6.0, True), (7.37, True)])
    cab_number(m, cab, FIRE_NO, WHITE)
    return m


def fire_mini_pumper(i):
    """Narrow-lane mini pumper on a light-truck chassis, ~5.8 x 2.0 x 2.75."""
    L, hw = 5.8, 0.99
    m = Model(i, L)
    chassis(m, 0.3, L - 0.2, hw, 0.35, 0.6)
    cab = truck_cab(m, length=1.75, hw=hw, floor=0.62, belt=1.42, roof=2.2, color=RED,
                    lights=FIRE_BAR[:4], slope=0.2, chamfer=0.12)
    b0, by0, by1 = 1.95, 0.55, 2.45
    box_body(m, b0, L, hw, by0, by1, RED)
    m.front.rect(-hw, 2.31, hw, by1, RED)
    t = m.top
    # red roof with a centred ladder rack, suction hoses either side, rear tread plate
    t.rect(-hw + 0.06, b0 + 0.06, hw - 0.06, L - 0.06, None, outline=shade(RED, -0.3),
           width=0.025)
    tread(t, -hw + 0.1, L - 0.9, hw - 0.1, L - 0.1)
    m.box(b0 + 0.15, L - 1.0, -0.3, 0.3, by1, by1 + 0.1, P, rear=ALU, front=ALU)
    ladder_plan(t, -0.3, 0.3, b0 + 0.15, L - 1.0, ALU, gap=shade(RED, -0.45), rail=0.06)
    for x in (-0.62, 0.62):
        m.cyl_s(b0 + 0.25, L - 1.1, x, by1 + 0.09, 0.09, BLACK, seg=6, cap=GREY)
    hatch(t, 0.0, L - 0.5, 0.18, ALU)
    sd = m.side
    for a, b in ((2.1, 3.7), (3.85, 5.65)):
        shutter(sd, a, 0.95, b, 2.32)
    taichung_livery(m, (0.17, L - 0.05, 1.12, 1.38), (4.8, 5.65, 2.32, 4.85, 5.35), pitch=0.12)
    strobes(m, (2.1, 5.6), 2.36)
    _fire_rear(m, hw, by0, by1, shutter_top=2.32)
    rear_bumper(m, L, hw, 0.38, 0.58)
    wheels(m, hw, 0.37, [(1.05, False), (4.25, True)], width=0.21)
    cab_number(m, cab, FIRE_NO, WHITE)
    return m


def fire_ladder(i):
    """70 m telescopic aerial (Bronto F70RPX type) on a Scania 8x4 day cab, Taichung 2026
    delivery: white boom lying forward over the cab, platform cage at the tip, turntable
    over the rear tandem, 12.5 x 2.5 x 4.0 (handover signboard)."""
    L, hw = 12.5, 1.25
    m = Model(i, L)
    chassis(m, 0.45, L - 0.3, hw)
    floor, roof = 1.2, 3.1
    cab = truck_cab(m, length=2.3, hw=hw, floor=floor, belt=2.05, roof=roof, color=RED,
                    lights=FIRE_BAR, bumper=WHITE, grille="#1e2023")
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    # white lower cab (steps, bumper) and white panel between the two steered axles
    m.box(0.2, cab["s1"] - 0.05, -hw + 0.03, hw - 0.03, 0.62, floor, P, front=P, rear=WHITE)
    sd.rect(0.1, 0.62, cab["s1"], floor, WHITE)
    sd.line([(0.2, floor - 0.05), (cab["s1"], floor - 0.05)], GREY, 0.025)
    fr.rect(-hw, 0.62, hw, floor + 0.02, WHITE)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.42)))
        lamp(fr, a, floor - 0.32, b, floor - 0.12, LAMP)
    fr.rect(-hw * 0.5, floor - 0.28, hw * 0.5, floor - 0.12, "#1e2023")
    b0, by0, by1 = 2.45, 0.8, 1.75
    box_body(m, b0, L, hw, by0, by1, RED)
    sd.rect(2.6, 0.72, 3.75, 1.55, WHITE, outline=GREY, width=0.02)
    stripe(m, b0, L, by1 - 0.07, by1 - 0.02, YELLOW)              # thin yellow top edge
    for a, b in ((5.05, 6.15), (6.3, 7.0), (7.9, 8.95)):
        shutter(sd, a, 0.95, b, 1.62)
    tread(t, -hw + 0.05, b0 + 0.05, hw - 0.05, L - 0.05)
    t.rect(-hw, b0, -hw + 0.06, L, YELLOW)
    t.rect(hw - 0.06, b0, hw, L, YELLOW)
    # outriggers: box beams across the body with red / white warning stripes
    for s in (7.45, 12.05):
        m.box(s - 0.27, s + 0.27, -hw - 0.04, hw + 0.04, 0.7, 1.55, P,
              front=shade(RED, -0.15), rear=shade(RED, -0.15))
        diag_stripes(sd, s - 0.27, 0.72, s + 0.27, 1.53, WHITE, RED, pitch=0.12)
        t.rect(-hw - 0.04, s - 0.27, hw + 0.04, s + 0.27, RED, outline=DARK, width=0.02)
        for x in (-hw + 0.1, hw - 0.4):
            diag_stripes(t, x, s - 0.25, x + 0.3, s + 0.25, WHITE, RED, pitch=0.1)
    # turntable and turret over the rear tandem
    tt = 10.55
    m.cyl_y(tt, 0.0, by1, 2.1, 1.05, shade(RED, -0.2), seg=12, top=P)
    t.circle(0, tt, 1.05, "#4a4d51")
    t.circle(0, tt, 0.97, RED)
    m.box(tt - 0.95, tt + 0.95, -0.85, 0.85, 2.1, 2.95, P, front=RED, rear=RED)
    t.rect(-0.85, tt - 0.95, 0.85, tt + 0.95, RED, outline=DARK, width=0.02)
    sd.rect(tt - 1.05, by1, tt + 1.05, 2.1, shade(RED, -0.2))
    sd.rect(tt - 0.95, 2.1, tt + 0.95, 2.95, RED)
    r.rect(-0.85, 2.1, 0.85, 2.95, RED)
    m.box(tt - 1.6, tt - 1.0, 0.75, 1.15, by1, 2.75, P, front=DARK, rear=DARK)  # console
    t.rect(0.75, tt - 1.6, 1.15, tt - 1.0, "#3a3d40", outline=ALU, width=0.03)
    # boom rest (red A-frame) mid-body, walkway railings and spare wheel
    m.box(6.55, 6.85, -0.6, 0.6, by1, 3.0, P, front=RED, rear=RED)
    sd.rect(6.55, by1, 6.85, 3.0, RED)
    t.rect(-0.95, 4.0, -0.68, 6.4, "#9aa0a6", outline=GREY, width=0.02)
    m.cyl_y(8.4, 0.75, by1, by1 + 0.3, 0.5, BLACK, seg=10)
    # telescopic boom, nested sections stepping up towards the tip over the cab
    W2, W3 = mix(WHITE, GREY, 0.12), mix(WHITE, GREY, 0.22)
    secs = [(5.4, L - 0.02, 0.62, 2.95, 3.68, WHITE),
            (3.4, 5.4, 0.55, 3.08, 3.78, W2),
            (1.75, 3.4, 0.48, 3.2, 3.86, WHITE),
            (0.85, 1.75, 0.42, 3.28, 3.9, W3)]
    for s0, s1, w, y0, y1, col in secs:
        m.box(s0, s1, -w, w, y0, y1, P, front=col, rear=col)
        t.rect(-w, s0, w, s1, col, outline=GREY, width=0.025)
        sd.rect(s0, y0, s1, y1, col)
        sd.line([(s0 + 0.05, y1 - 0.08), (s1 - 0.05, y1 - 0.08)], shade(col, -0.18), 0.02)
        sd.rect(s0, y0, s0 + 0.1, y1, shade(col, -0.2))
        t.rect(-w, s0, w, s0 + 0.1, shade(col, -0.25))
    for x in (-0.38, 0.38):                                        # hoses along the top
        t.line([(x, 1.0), (x, L - 0.3)], "#26282b", 0.07)
    sd.line([(1.0, 3.62), (L - 0.3, 3.5)], "#26282b", 0.06)
    m.cyl_s(7.0, 9.5, 0.0, 2.8, 0.13, CHROME, seg=8, cap=GREY)     # lift cylinder
    # platform cage stowed at the boom tip over the cab
    m.box(0.08, 0.85, -0.85, 0.85, 3.25, 4.0, P, rear=W3)
    t.rect(-0.85, 0.08, 0.85, 0.85, "#c9cdd1")
    t.rect(-0.78, 0.15, 0.78, 0.78, "#6b7075")
    tread(t, -0.76, 0.17, 0.76, 0.76, base="#8c9196", step=0.1)
    t.rect(-0.2, 0.55, 0.2, 0.78, RED)                             # control box
    for c in (fr, sd):
        a, b = (-0.85, 0.85) if c is fr else (0.08, 0.85)
        c.rect(a, 3.25, b, 4.0, "#d5d8db")
        c.rect(a, 3.25, b, 3.45, "#9aa0a6")
        for u in frange(a + 0.12, b, 0.25):
            c.line([(u, 3.48), (u, 3.95)], GREY, 0.03)
        c.line([(a, 3.96), (b, 3.96)], ALU, 0.05)
    _fire_rear(m, hw, by0, by1)
    rear_bumper(m, L, hw, 0.55, 0.78)
    for s in (1.6, 4.45):                                          # white arch trims
        sd.circle(s, 0.54, 0.54 + 0.2, WHITE)
    wheels(m, hw, 0.54, [(1.6, False), (4.45, False), (9.8, True), (11.15, True)])
    # Boom and cage cover the cab and deck: red digits on the widest boom section, over
    # the turret so that no visible surface below repeats them.
    roof_number(m, FIRE_NO, 0.0, tt, 0.56, RED)
    return m


def fire_aerial_platform(i):
    """Articulated aerial platform (Bronto-type), booms folded forward, ~11.8 x 2.55 x 3.9."""
    L, hw = 11.8, 1.26
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.35, hw=hw, floor=1.0, belt=1.88, roof=2.85, color=RED, crew=True,
              lights=FIRE_BAR)
    b0, by0, by1 = 2.55, 0.75, 2.05
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd, fr = m.top, m.side, m.front
    tread(t, -hw + 0.06, b0 + 0.05, hw - 0.06, L - 0.05)
    for s in (3.1, 6.4, 10.9):
        t.rect(-hw, s - 0.18, hw, s + 0.18, shade(RED, -0.15), outline=DARK, width=0.02)
        m.box(s - 0.17, s + 0.17, -hw - 0.05, hw + 0.05, 0.5, 0.85, P)
        sd.rect(s - 0.17, 0.5, s + 0.17, 0.85, shade(RED, -0.15))
    fr.rect(-hw - 0.05, 0.5, hw + 0.05, 0.85, shade(RED, -0.15))
    tt = 9.6
    m.cyl_y(tt, 0.0, by1, 2.35, 1.0, P, seg=12)
    t.circle(0, tt, 1.0, "#4a4d51")
    t.circle(0, tt, 0.92, shade(RED, -0.05))
    m.box(tt - 0.7, tt + 0.7, -0.7, 0.7, 2.35, 2.95, P, front=WHITE, rear=WHITE)
    t.rect(-0.7, tt - 0.7, 0.7, tt + 0.7, WHITE, outline=DARK, width=0.02)
    sd.rect(tt - 0.7, 2.35, tt + 0.7, 2.95, WHITE)
    # lower boom (wide box section) and upper boom with ladder on top
    m.box(2.6, tt + 0.4, -0.4, 0.4, 2.9, 3.25, P, front=WHITE, rear=WHITE)
    m.box(1.3, tt - 0.4, -0.32, 0.32, 3.25, 3.55, P, front=WHITE, rear=WHITE)
    t.rect(-0.4, 2.6, 0.4, tt + 0.4, mix(WHITE, GREY, 0.2), outline=GREY, width=0.02)
    t.rect(-0.32, 1.3, 0.32, tt - 0.4, WHITE, outline=GREY, width=0.02)
    ladder_plan(t, -0.2, 0.2, 1.5, tt - 0.6, ALU, gap="#9aa0a6", pitch=0.3, rail=0.05)
    sd.rect(2.6, 2.9, tt + 0.4, 3.25, mix(WHITE, GREY, 0.2))
    sd.rect(1.3, 3.25, tt - 0.4, 3.55, WHITE)
    sd.line([(1.4, 3.4), (tt - 0.5, 3.4)], RED, 0.06)
    for s in (5.0, 7.5):                        # hydraulic cylinders
        sd.rect(s - 0.8, 2.98, s + 0.8, 3.12, CHROME)
    # basket over the cab front
    m.box(0.15, 1.35, -0.95, 0.95, 2.95, 3.85, P, rear=WHITE)
    t.rect(-0.95, 0.15, 0.95, 1.35, WHITE)
    t.rect(-0.87, 0.23, 0.87, 1.27, "#6b7075")
    tread(t, -0.85, 0.25, 0.85, 1.25, base="#8c9196", step=0.1)
    t.rect(-0.3, 1.0, 0.3, 1.25, RED)                 # control box
    fr.rect(-0.95, 2.95, 0.95, 3.85, WHITE)
    fr.rect(-0.95, 2.95, 0.95, 3.15, RED)
    for x in frange(-0.85, 0.9, 0.3):
        fr.line([(x, 3.2), (x, 3.8)], GREY, 0.03)
    sd.rect(0.15, 2.95, 1.35, 3.85, WHITE)
    sd.rect(0.15, 2.95, 1.35, 3.15, RED)
    for a, b in ((2.7, 3.9), (4.05, 5.3), (5.45, 6.2), (6.6, 8.0), (8.15, 9.0)):
        shutter(sd, a, 1.0, b, 1.95)
    # low deck body: band just above the wheel arches, short rear diagonals over it
    taichung_livery(m, (0.2, L - 0.05, 1.32, 1.6), (L - 0.95, L - 0.1, 1.95, L - 0.85, L - 0.6))
    _fire_rear(m, hw, by0, by1)
    rear_bumper(m, L, hw, 0.55, 0.78)
    wheels(m, hw, 0.52, [(1.4, False), (6.5, True), (7.85, True)])
    # Booms and basket cover the cab: number on a red panel on the rear deck.
    roof_number(m, FIRE_NO, 0.0, 11.2, 0.9, WHITE, panel=RED, pad=0.08)
    return m


def fire_foam(i):
    """Chemical (foam) tender on an Isuzu FVR-class cab, Taichung 2025 batch: red
    roller-shutter body, roof monitor and ladder, 8.54 x 2.49 x 3.41 (handover signboard)."""
    L, hw = 8.54, 1.245
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    cab = truck_cab(m, length=2.15, hw=hw, floor=1.05, belt=1.95, roof=2.95, color=RED,
                    lights=FIRE_BAR, grille="#8e9297", bumper=RED)
    b0, by0, by1 = 2.35, 0.85, 3.05
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd = m.top, m.side
    # roof: tread deck, ladder along the left edge, hand rails, hatches, monitor
    tread(t, -hw + 0.08, b0 + 0.08, hw - 0.08, L - 0.08)
    for x in (-hw + 0.06, hw - 0.06):
        t.line([(x, b0 + 0.1), (x, L - 0.1)], ALU, 0.05)
    m.box(b0 + 1.9, L - 0.2, -hw + 0.12, -0.35, by1, by1 + 0.12, P, rear=ALU, front=ALU)
    ladder_plan(t, -hw + 0.12, -0.35, b0 + 1.9, L - 0.2, ALU, gap=shade(ALU, -0.45))
    sd.rect(b0 + 1.9, by1, L - 0.2, by1 + 0.12, ALU)
    hatch(t, 0.55, 6.2, 0.3, ALU, ring=YELLOW)                     # foam tank
    hatch(t, 0.55, 7.6, 0.3, ALU)                                  # water tank
    ms = b0 + 0.95
    t.rect(-0.75, ms - 0.55, 0.75, ms + 0.55, "#4a4d51", outline=ALU, width=0.04)
    m.cyl_y(ms, 0.0, by1, by1 + 0.22, 0.28, FIRE_LIGHT, seg=10)
    t.circle(0, ms, 0.28, FIRE_LIGHT)
    t.circle(0, ms, 0.16, shade(FIRE_LIGHT, -0.3))
    m.cyl_s(1.95, ms, 0.0, by1 + 0.275, 0.085, FIRE_LIGHT, seg=6, cap=DARK)
    m.box(1.8, 1.97, -0.13, 0.13, by1 + 0.15, by1 + 0.36, DARK)     # nozzle
    t.rect(-0.085, 1.95, 0.085, ms, FIRE_LIGHT)
    t.rect(-0.13, 1.8, 0.13, 1.97, DARK)
    # sides: four full-height shutters, hatched band across shutters and cab door,
    # double diagonal at the rear upper corner
    w = (L - 0.1 - (b0 + 0.1) - 3 * 0.08) / 4
    for k in range(4):
        a = b0 + 0.1 + k * (w + 0.08)
        shutter(sd, a, 1.15, a + w, 2.95, base=RED)
    sd.rect(b0, 0.85, L, 1.12, shade(RED, -0.12))
    sd.line([(b0 + 0.05, 1.05), (L - 0.05, 1.05)], ALU, 0.04)       # step rail
    s_r = L - 0.1 - w
    taichung_livery(m, (0.2, L - 0.1, 1.76, 2.04), (s_r, L - 0.1, 2.95, s_r + 0.15, L - 0.5),
                    gap=0.12)
    strobes(m, (2.45, 5.4, 8.4), 2.97)
    _fire_rear(m, hw, by0, by1, shutter_top=2.95)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.5, [(1.3, False), (6.0, True)])
    cab_number(m, cab, FIRE_NO, WHITE, s_end=1.79)     # monitor nozzle from s = 1.8
    return m


def fire_rescue(i):
    """Rescue equipment truck: tall box body, full-height shutters, light mast, ~8.5 x 2.49 x 3.45."""
    L, hw = 8.5, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    cab = truck_cab(m, length=2.35, hw=hw, floor=1.0, belt=1.9, roof=2.9, color=RED,
                    crew=True, lights=FIRE_BAR)
    b0, by0, by1 = 2.5, 0.75, 3.2
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd, fr = m.top, m.side, m.front
    fr.rect(-hw, 3.01, hw, by1, RED)
    # roof: tread deck with guard rails, storage boxes, folded light mast, crane
    tread(t, -hw + 0.05, b0 + 0.05, hw - 0.05, L - 0.05)
    t.rect(-hw + 0.05, b0 + 0.05, hw - 0.05, L - 0.05, None, outline=YELLOW, width=0.05)
    m.box(4.2, 6.6, -hw + 0.15, -0.25, by1, by1 + 0.3, P, front=ALU, rear=ALU)
    t.rect(-hw + 0.15, 4.2, -0.25, 6.6, ALU, outline=shade(ALU, -0.4), width=0.03)
    t.line([(-hw + 0.15, 5.4), (-0.25, 5.4)], shade(ALU, -0.4), 0.025)
    m.box(4.2, 6.6, 0.25, hw - 0.15, by1, by1 + 0.3, P, front=ALU, rear=ALU)
    t.rect(0.25, 4.2, hw - 0.15, 6.6, ALU, outline=shade(ALU, -0.4), width=0.03)
    t.line([(0.25, 5.4), (hw - 0.15, 5.4)], shade(ALU, -0.4), 0.025)
    sd.rect(4.2, by1, 6.6, by1 + 0.3, ALU)
    # light mast head (four lamps) lying forward
    m.box(2.65, 3.55, -0.55, 0.55, by1, by1 + 0.22, P, rear=DARK)
    t.rect(-0.55, 2.65, 0.55, 3.55, DARK)
    for x in (-0.4, -0.13, 0.14, 0.41):
        lamp(t, x - 0.12, 2.75, x + 0.12, 3.05, LAMP)
    t.rect(-0.08, 3.05, 0.08, 4.1, GREY)
    sd.rect(2.65, by1, 3.55, by1 + 0.22, DARK)
    fr.rect(-0.55, by1, 0.55, by1 + 0.22, DARK)
    # small rear crane
    m.cyl_y(7.6, 0.0, by1, by1 + 0.2, 0.25, YELLOW, seg=8)
    m.box(6.8, 7.75, -0.12, 0.12, by1 + 0.2, by1 + 0.36, YELLOW)
    # three full-height roller shutters per side
    for a, b in ((2.65, 4.5), (4.65, 6.45), (6.6, 8.35)):
        shutter(sd, a, 1.15, b, 3.05)
    taichung_livery(m, (0.2, L - 0.05, 1.62, 1.92), (6.6, 8.35, 3.05, 6.75, 7.95), gap=0.12)
    strobes(m, (2.7, 5.5, 8.3), 3.1)
    _fire_rear(m, hw, by0, by1, shutter_top=3.05)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.52, [(1.35, False), (5.55, True)])
    cab_number(m, cab, FIRE_NO, WHITE)
    return m


def _van(m, L, hw, *, floor, belt, roof, color, nose, ws, roof_s1=None):
    """Bonneted panel van / ambulance box: short bonnet, steep windscreen, flat roof."""
    rs1 = roof_s1 or L - 0.06
    lower = [(-hw + 0.28, 0.0), (hw - 0.28, 0.0), (hw - 0.04, 0.18), (hw, 0.5), (hw, L - 0.12),
             (hw - 0.05, L), (-hw + 0.05, L), (-hw, L - 0.12), (-hw, 0.5), (-hw + 0.04, 0.18)]
    upper = [(-hw + 0.34, 0.1), (hw - 0.34, 0.1), (hw - 0.07, 0.25), (hw - 0.03, 0.52),
             (hw - 0.03, L - 0.12), (hw - 0.07, L - 0.01), (-hw + 0.07, L - 0.01),
             (-hw + 0.03, L - 0.12), (-hw + 0.03, 0.52), (-hw + 0.07, 0.25)]
    m.loft(lower, floor, upper, belt, P, skip=("top",))
    m.box(0.08, nose, -hw + 0.03, hw - 0.03, belt - 0.02, belt, P, skip=("bottom",))
    hb = hw - 0.03
    gl = [(-hb + 0.04, nose), (hb - 0.04, nose), (hb, nose + 0.25), (hb, rs1), (-hb, rs1),
          (-hb, nose + 0.25)]
    hr = hw - 0.07
    gu = [(-hr + 0.12, ws), (hr - 0.12, ws), (hr, ws + 0.2), (hr, rs1), (-hr, rs1),
          (-hr, ws + 0.2)]
    m.loft(gl, belt, gu, roof, P, skip=("bottom",))
    if rs1 < L - 0.05:
        m.box(rs1, L - 0.01, -hb, hb, belt, belt + 0.02, P, skip=("bottom",))
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(color)
    # plan: bonnet, windscreen, roof
    t.rect(-hw + 0.1, 0.05, hw - 0.1, nose - 0.05, None, outline=shade(color, -0.12),
           width=0.02)
    glass_panel(t, [(-hb + 0.08, nose + 0.02), (hb - 0.08, nose + 0.02), (hr - 0.08, ws - 0.02),
                    (-hr + 0.08, ws - 0.02)])
    fr.rect(-hw, 0, hw, floor + 0.1, BUMPER)
    glass_panel(fr, [(-hb + 0.1, belt + 0.05), (hb - 0.1, belt + 0.05), (hr - 0.14, roof - 0.12),
                     (-hr + 0.14, roof - 0.12)])
    louvres(fr, -hw * 0.45, belt - 0.33, hw * 0.45, belt - 0.12, "#2e3236", pitch=0.05)
    fr.rect(-hw * 0.47, belt - 0.12, hw * 0.47, belt - 0.095, CHROME)    # grille trim
    plate(fr, 0.0, floor + 0.24, 0.32, 0.12)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.1), sg * (hw - 0.42)))
        lamp(fr, a, belt - 0.3, b, belt - 0.12, LAMP)
        a, b = sorted((sg * (hw - 0.1), sg * (hw - 0.2)))
        lamp(fr, a, belt - 0.37, b, belt - 0.31, AMBER)                  # indicator
    r.rect(-hw, 0, hw, floor + 0.12, BUMPER)
    plate(r, 0.0, floor + 0.28, 0.32, 0.13)
    r.line([(0, floor + 0.15), (0, roof - 0.1)], shade(color, -0.25), 0.015)
    glass_panel(r, [(-hw + 0.15, belt + 0.25), (-0.06, belt + 0.25), (-0.06, roof - 0.25),
                    (-hw + 0.15, roof - 0.25)])
    glass_panel(r, [(0.06, belt + 0.25), (hw - 0.15, belt + 0.25), (hw - 0.15, roof - 0.25),
                    (0.06, roof - 0.25)])
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.03), sg * (hw - 0.13)))
        lamp(r, a, belt - 0.1, b, belt + 0.45, TAIL)
    sd.rect(0, 0, L, floor + 0.08, BUMPER)
    glass_panel(sd, [(nose + 0.05, belt + 0.05), (nose + 1.05, belt + 0.05),
                     (nose + 1.05, roof - 0.15), (ws + 0.1, roof - 0.15)])
    sd.rect(nose - 0.05, floor + 0.1, nose + 1.1, roof - 0.08, None,
            outline=shade(color, -0.3), width=0.015)
    handle(sd, nose + 0.95, belt - 0.07, w=0.12)
    lamp(sd, 0.3, belt - 0.12, 0.4, belt - 0.07, AMBER)                  # side repeater
    sd.rect(nose - 0.05, floor + 0.04, L - 0.2, floor + 0.09, shade(color, -0.2))  # sill
    mirrors(m, nose + 0.02, hw, belt + 0.02, out=0.16, h=0.26)
    return gl, gu


def _ambulance(i, L, hw, roof, livery, roof_livery=None):
    """roof_livery(m) paints the roof markings under the roof equipment (palette icon)."""
    m = Model(i, L)
    floor, belt = 0.32, 1.05
    _van(m, L, hw, floor=floor, belt=belt, roof=roof, color=WHITE, nose=0.85, ws=1.55)
    t, sd, r = m.top, m.side, m.rear
    # roof: rear strobes, ventilation hatch, air-conditioning unit
    t.rect(-hw + 0.12, 1.75, hw - 0.12, L - 0.12, None, outline=shade(WHITE, -0.12),
           width=0.02)
    if roof_livery:
        roof_livery(m)
    hatch(t, 0, 2.7, 0.24, mix(WHITE, GREY, 0.25))
    m.box(3.45, 4.3, -0.5, 0.5, roof, roof + 0.14, P, rear=WHITE)
    louvres(t, -0.5, 3.45, 0.5, 4.3, mix(WHITE, GREY, 0.3), pitch=0.07)
    t.circle(0, 3.87, 0.25, mix(WHITE, GREY, 0.45))
    sd.rect(3.45, roof, 4.3, roof + 0.14, mix(WHITE, GREY, 0.3))
    light_bar(m, 1.62, roof, hw - 0.2, [FIRE_LIGHT, "#ff7070", FIRE_LIGHT, FIRE_LIGHT,
                                        "#ff7070", FIRE_LIGHT], depth=0.26, h=0.12)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.1), sg * (hw - 0.35)))
        m.box(L - 0.32, L - 0.1, a, b, roof, roof + 0.08, P)
        lamp(t, a, L - 0.32, b, L - 0.1, FIRE_LIGHT)
        r.rect(a, roof, b, roof + 0.08, FIRE_LIGHT)
    # side windows on the patient compartment
    glass_panel(sd, [(2.25, belt + 0.25), (3.0, belt + 0.25), (3.0, roof - 0.35),
                     (2.25, roof - 0.35)])
    sd.rect(2.1, floor + 0.1, 3.35, roof - 0.1, None, outline=shade(WHITE, -0.3), width=0.015)
    livery(m)
    wheels(m, hw, 0.34, [(0.95, False), (L - 1.25, False)], width=0.22)
    return m


def fire_ambulance(i):
    """Fire-bureau ambulance on a medium van; red / fluorescent-yellow Battenburg (Taichung 2023+)."""
    L, hw = 5.3, 0.95

    def livery(m):
        battenburg(m.side, 0.15, 0.48, L - 0.05, 0.98, 2, CHEV_RED, LIME)
        battenburg(m.rear, -hw + 0.02, 0.48, hw - 0.02, 0.98, 2, CHEV_RED, LIME)
        m.side.rect(0.15, 1.55, L - 0.05, 1.62, CHEV_RED)
        for s in (1.1, 4.9):
            lamp(m.side, s - 0.1, 1.0, s + 0.1, 1.08, FIRE_LIGHT)
        battenburg(m.front, -hw + 0.02, 0.5, -0.45, 0.74, 1, CHEV_RED, LIME)
        battenburg(m.front, 0.45, 0.5, hw - 0.02, 0.74, 1, LIME, CHEV_RED)

    def roof_livery(m):
        # Red / fluorescent-yellow chequer over the patient-compartment roof, repeating
        # the side Battenburg so the fire ambulance reads apart from the white
        # hospital ambulance in the top-down palette icon (design choice).
        battenburg(m.top, -0.8, 1.9, 0.8, L - 0.38, 7, CHEV_RED, LIME, aspect=1.0)

    m = _ambulance(i, L, hw, 2.2, livery, roof_livery)
    # Red number on a white panel between the light bar and the air conditioner
    # (covers the painted roof hatch).
    roof_number(m, FIRE_NO, 0.0, 2.66, 0.75, CHEV_RED, panel=WHITE)
    return m


def pickup_details(m: Model, L, hw, *, floor, belt, ws0, cab_end, body):
    """Double-cab pickup details: plain plates, grille trim, indicators, door handles,
    tailgate handle, side steps and bed rail caps."""
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    plate(fr, 0.0, floor + 0.08, 0.32, 0.12)
    fr.rect(-hw * 0.62, belt - 0.12, hw * 0.62, belt - 0.095, CHROME)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.2)))
        lamp(fr, a, belt - 0.31, b, belt - 0.25, AMBER)
    plate(r, 0.0, 0.84, 0.32, 0.13)
    r.rect(-0.13, 1.0, 0.13, 1.05, "#26292c")                               # tailgate handle
    for s in (2.0, cab_end - 0.22):
        handle(sd, s, belt - 0.08, w=0.11, color="#26292c")
    sd.rect(ws0 + 0.1, floor + 0.0, cab_end - 0.1, floor + 0.06, "#2a2d30")  # side step
    lamp(sd, 0.5, belt - 0.14, 0.6, belt - 0.09, AMBER)
    for x0, x1 in ((-hw, -hw + 0.09), (hw - 0.09, hw)):                     # bed rail caps
        t.rect(x0, cab_end + 0.04, x1, L - 0.08, "#2a2c2e")


def fire_command(i):
    """Command vehicle: red double-cab pickup with roof light bar, ~5.3 x 1.86 x 1.95."""
    L, hw = 5.33, 0.93
    m = Model(i, L)
    floor, belt, roof = 0.42, 1.12, 1.82
    cab_end = 3.0
    lower = [(-hw + 0.3, 0.0), (hw - 0.3, 0.0), (hw - 0.05, 0.2), (hw, 0.55), (hw, L - 0.08),
             (-hw, L - 0.08), (-hw, 0.55), (-hw + 0.05, 0.2)]
    upper = [(-hw + 0.38, 0.12), (hw - 0.38, 0.12), (hw - 0.08, 0.3), (hw - 0.02, 0.6),
             (hw - 0.02, L - 0.08), (-hw + 0.02, L - 0.08), (-hw + 0.02, 0.6), (-hw + 0.08, 0.3)]
    m.loft(lower, floor, upper, belt, P)
    ws0, ws1 = 1.35, 2.05
    hb, hr = hw - 0.06, hw - 0.17
    m.loft([(-hb, ws0), (hb, ws0), (hb, cab_end), (-hb, cab_end)], belt,
           [(-hr, ws1), (hr, ws1), (hr, cab_end - 0.08), (-hr, cab_end - 0.08)], roof, P,
           skip=("bottom",))
    m.box(L - 0.12, L, -hw + 0.05, hw - 0.05, 0.4, 0.62, BUMPER)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(RED)
    t.rect(-hw + 0.2, 0.1, hw - 0.2, ws0 - 0.05, None, outline=shade(RED, -0.15), width=0.02)
    t.line([(0, 0.15), (0, ws0 - 0.1)], shade(RED, -0.08), 0.04)
    glass_panel(t, [(-hb + 0.06, ws0 + 0.02), (hb - 0.06, ws0 + 0.02), (hr - 0.05, ws1),
                    (-hr + 0.05, ws1)])
    glass_panel(t, [(-hr + 0.05, cab_end - 0.08), (hr - 0.05, cab_end - 0.08),
                    (hr - 0.05, cab_end - 0.02), (-hr + 0.05, cab_end - 0.02)])
    # open bed: rim, dark liner with ribs, equipment box
    t.rect(-hw, cab_end + 0.04, hw, L - 0.08, shade(RED, -0.1))
    t.rect(-hw + 0.09, cab_end + 0.1, hw - 0.09, L - 0.16, "#2d2f31")
    for x in frange(-hw + 0.25, hw - 0.1, 0.22):
        t.line([(x, cab_end + 0.15), (x, L - 0.2)], "#3d4043", 0.05)
    t.rect(-hw + 0.12, cab_end + 0.14, hw - 0.12, cab_end + 0.55, ALU, outline=GREY, width=0.02)
    m.box(cab_end + 0.12, cab_end + 0.57, -hw + 0.1, hw - 0.1, belt, belt + 0.22, P)
    sd.rect(cab_end + 0.12, belt, cab_end + 0.57, belt + 0.22, ALU)
    fr.rect(-hw, 0, hw, floor + 0.12, BUMPER)
    louvres(fr, -hw * 0.6, floor + 0.2, hw * 0.6, belt - 0.12, "#25282b", pitch=0.06)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.4)))
        lamp(fr, a, belt - 0.24, b, belt - 0.08, LAMP)
    glass_panel(fr, [(-hb + 0.06, belt + 0.05), (hb - 0.06, belt + 0.05), (hr - 0.06, roof - 0.06),
                     (-hr + 0.06, roof - 0.06)])
    r.rect(-hw, 0.35, hw, 0.62, BUMPER)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.04), sg * (hw - 0.16)))
        lamp(r, a, 0.75, b, 1.08, TAIL)
    sd.rect(0, 0, L, floor + 0.05, BUMPER)
    glass_panel(sd, [(ws0 + 0.12, belt + 0.05), (2.1, belt + 0.05), (2.1, roof - 0.08),
                     (ws1 + 0.02, roof - 0.08)])
    glass_panel(sd, [(2.18, belt + 0.05), (cab_end - 0.12, belt + 0.05),
                     (cab_end - 0.14, roof - 0.08), (2.18, roof - 0.08)])
    for s in (ws0 + 0.05, 2.14, cab_end - 0.05):
        sd.line([(s, floor + 0.1), (s, belt)], shade(RED, -0.35), 0.015)
    pickup_details(m, L, hw, floor=floor, belt=belt, ws0=ws0, cab_end=cab_end, body=RED)
    # Taichung hatched band along the doors and bed, scaled to the pickup; the bed side
    # is too low for the rear double diagonal
    taichung_livery(m, (0.1, L - 0.1, 0.6, 0.76), pitch=0.09)
    m.cyl_y(cab_end - 0.3, 0.55, roof, roof + 0.45, 0.02, DARK, seg=5)   # radio antenna
    light_bar(m, ws1 + 0.15, roof, hr - 0.1, FIRE_BAR, depth=0.26, h=0.1)
    mirrors(m, ws0 + 0.05, hw, belt + 0.02, out=0.13, h=0.2)
    wheels(m, hw, 0.39, [(0.95, False), (4.05, False)], width=0.26)
    # The light bar fills the short cab roof: number on the bonnet.
    roof_number(m, FIRE_NO, 0.0, 0.74, 0.72, WHITE)
    return m


def rescue_boat(i):
    """Inflatable rescue boat with outboard, ~4.3 x 1.95 m.  Y = 0 is the waterline."""
    L, hw = 4.3, 0.97
    m = Model(i, L)
    hull = [(0.0, 0.0), (0.45, 0.25), (0.8, 0.75), (hw, 1.5), (hw, 3.95), (0.85, 4.05),
            (-0.85, 4.05), (-hw, 3.95), (-hw, 1.5), (-0.8, 0.75), (-0.45, 0.25)]
    tube_top = [(x * 0.97, s + (0.02 if s < 2 else -0.0)) for x, s in hull]
    m.loft([(x * 0.8, s * 0.95 + 0.1) for x, s in hull], -0.15, hull, 0.18, P,
           bottom=RUBBER, skip=("top",))
    m.loft(hull, 0.18, tube_top, 0.46, P, skip=("bottom",))
    t, sd, r = m.top, m.side, m.rear
    for c in (t, sd, m.front, r):
        c.fill(ORANGE_BOAT)
    # tubes: rounded shading, rub strake, grab line, reflective patches
    t.poly(hull, shade(ORANGE_BOAT, -0.12))
    t.poly([(x * 0.9, s * 0.96 + 0.08) for x, s in hull], ORANGE_BOAT)
    t.poly([(x * 0.84, s * 0.92 + 0.14) for x, s in hull], shade(ORANGE_BOAT, 0.15))
    floor = [(x * 0.62, s * 0.84 + 0.42) for x, s in hull]
    t.poly([(x * 0.66, s * 0.85 + 0.38) for x, s in hull], shade(ORANGE_BOAT, -0.3))
    t.poly(floor, "#5a5f63")
    for s in frange(1.4, 3.6, 0.35):
        t.line([(-0.5, s), (0.5, s)], "#4d5256", 0.025)
    for sg in (-1, 1):
        for s in (1.6, 2.6, 3.5):
            t.rect(sg * 0.86 - 0.06, s, sg * 0.86 + 0.06, s + 0.3, WHITE)
        t.line([(sg * 0.93, 1.3), (sg * 0.93, 3.9)], "#202020", 0.02)
    # bench, fuel tank, transom with outboard
    m.box(2.1, 2.35, -0.55, 0.55, 0.3, 0.5, P)
    t.rect(-0.55, 2.1, 0.55, 2.35, TAN, outline=shade(TAN, -0.3), width=0.02)
    t.rect(-0.2, 3.3, 0.2, 3.7, "#c03020")
    t.rect(-0.14, 3.35, -0.06, 3.43, "#2a2c2e")                            # tank cap
    for x in (-0.38, 0.38):                                                # paddles
        t.rect(x - 0.04, 1.2, x + 0.04, 2.0, "#e8b04a")
        t.rect(x - 0.07, 1.95, x + 0.07, 2.08, "#2a2c2e")
    m.box(3.85, 4.05, -0.62, 0.62, 0.0, 0.45, P)
    t.rect(-0.62, 3.85, 0.62, 4.05, DARK)
    m.box(4.05, 4.45, -0.19, 0.19, 0.2, 0.95, P, front=BLACK)
    t.rect(-0.19, 4.05, 0.19, 4.45, BLACK)
    t.rect(-0.12, 4.12, 0.12, 4.38, "#3a3a3a")
    m.box(4.18, 4.32, -0.06, 0.06, -0.35, 0.2, DARK)
    m.box(3.7, 4.05, -0.03, 0.03, 0.62, 0.68, GREY)            # tiller
    sd.rect(0, -0.15, L, 0.18, shade(ORANGE_BOAT, -0.2))
    sd.rect(0, 0.2, L, 0.25, "#202020")
    for s in (1.6, 2.6, 3.5):
        sd.rect(s, 0.3, s + 0.3, 0.38, WHITE)
    sd.rect(4.05, 0.2, 4.45, 0.95, BLACK)
    sd.rect(4.05, 0.62, 4.45, 0.68, "#9aa0a6")                            # cowl band
    sd.rect(4.18, -0.15, 4.32, 0.2, "#2a2c2e")
    for s in frange(1.4, 3.8, 0.4):                                        # grab-line loops
        sd.line([(s, 0.4), (s + 0.2, 0.33), (s + 0.4, 0.4)], "#202020", 0.015)
    r.rect(-0.19, 0.2, 0.19, 0.95, BLACK)
    r.rect(-0.19, 0.62, 0.19, 0.68, "#9aa0a6")
    # White number on the floor between the bench and the fuel tank.
    roof_number(m, FIRE_NO, 0.0, 2.82, 0.58, WHITE, panel="#5a5f63", pad=0.03)
    return m


# ---- police ----------------------------------------------------------------
POLICE_BAR = [FIRE_LIGHT, FIRE_LIGHT, "#ff8080", "#80a8ff", LIGHT_BLUE, LIGHT_BLUE]


def _car(m, L, hw, *, floor, belt, roof, ws0, ws1, rw0, rw1, nose_c=0.3, tail_c=0.25):
    lower = [(-hw + nose_c, 0.0), (hw - nose_c, 0.0), (hw - 0.05, nose_c * 0.6), (hw, nose_c * 1.6),
             (hw, L - tail_c * 1.4), (hw - 0.05, L - tail_c * 0.5), (hw - tail_c, L),
             (-hw + tail_c, L), (-hw + 0.05, L - tail_c * 0.5), (-hw, L - tail_c * 1.4),
             (-hw, nose_c * 1.6), (-hw + 0.05, nose_c * 0.6)]
    k = 0.04
    upper = [(x * (1 - k), s + (0.12 if s < 0.5 else (-0.08 if s > L - 0.3 else 0.0)))
             for x, s in lower]
    m.loft(lower, floor, upper, belt, P)
    hb, hr = hw - 0.07, hw - 0.2
    m.loft([(-hb, ws0), (hb, ws0), (hb, rw1), (-hb, rw1)], belt,
           [(-hr, ws1), (hr, ws1), (hr, rw0), (-hr, rw0)], roof, P, skip=("bottom",))
    return hb, hr


def _car_art(m, L, hw, *, floor, belt, roof, ws0, ws1, rw0, rw1, body, nose_col, tail_col,
             hb, hr, b_pillar=None):
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(body)
    # plan: bonnet, windscreen, roof, rear window, boot
    t.rect(-hw, 0, hw, ws0, nose_col)
    t.rect(-hw, rw1, hw, L, tail_col)
    t.line([(-hw * 0.45, 0.15), (-hb * 0.6, ws0 - 0.05)], shade(nose_col, -0.12), 0.025)
    t.line([(hw * 0.45, 0.15), (hb * 0.6, ws0 - 0.05)], shade(nose_col, -0.12), 0.025)
    glass_panel(t, [(-hb + 0.05, ws0 + 0.01), (hb - 0.05, ws0 + 0.01), (hr - 0.04, ws1 - 0.01),
                    (-hr + 0.04, ws1 - 0.01)])
    for x0, x1 in ((-hb * 0.75, -0.06), (0.05, hb * 0.72)):                # wipers
        t.line([(x0, ws0 + 0.05), (x1, ws0 + 0.09)], "#0c0e10", 0.018)
    glass_panel(t, [(-hr + 0.04, rw0 + 0.01), (hr - 0.04, rw0 + 0.01), (hb - 0.05, rw1 - 0.01),
                    (-hb + 0.05, rw1 - 0.01)])
    t.rect(-hr + 0.03, ws1 + 0.03, hr - 0.03, rw0 - 0.03, None, outline=shade(body, -0.1),
           width=0.015)
    # front / rear faces
    fr.rect(-hw, belt, hw, roof, body)
    fr.rect(-hw, floor, hw, belt, nose_col)
    glass_panel(fr, [(-hb + 0.05, belt + 0.03), (hb - 0.05, belt + 0.03), (hr - 0.04, roof - 0.04),
                     (-hr + 0.04, roof - 0.04)])
    fr.rect(-hw * 0.55, floor + 0.08, hw * 0.55, floor + 0.28, "#202326")
    louvres(fr, -hw * 0.5, floor + 0.17, hw * 0.5, floor + 0.3, "#202326", pitch=0.035)
    fr.rect(-hw * 0.52, floor + 0.3, hw * 0.52, floor + 0.32, CHROME)     # grille trim
    plate(fr, 0.0, floor + 0.1, 0.3, 0.1)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.06), sg * (hw - 0.42)))
        lamp(fr, a, belt - 0.18, b, belt - 0.05, LAMP)
        a, b = sorted((sg * (hw - 0.07), sg * (hw - 0.16)))
        lamp(fr, a, belt - 0.24, b, belt - 0.19, AMBER)                  # indicator
        a, b = sorted((sg * (hw * 0.62), sg * (hw * 0.78)))
        lamp(fr, a, floor + 0.08, b, floor + 0.15, "#fff4cf")              # fog lamp
    fr.rect(-hw, 0, hw, floor + 0.05, BUMPER)
    r.rect(-hw, floor, hw, belt, tail_col)
    glass_panel(r, [(-hb + 0.05, belt + 0.03), (hb - 0.05, belt + 0.03), (hr - 0.04, roof - 0.04),
                    (-hr + 0.04, roof - 0.04)])
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.04), sg * (hw - 0.4)))
        lamp(r, a, belt - 0.2, b, belt - 0.06, TAIL)
    r.line([(-hw * 0.45, belt - 0.13), (hw * 0.45, belt - 0.13)], CHROME, 0.02)  # boot trim
    plate(r, 0.0, floor + 0.22, 0.3, 0.13)
    r.rect(-hw, 0, hw, floor + 0.08, BUMPER)
    # side: livery split, windows with pillars, doors
    sd.rect(0, floor, ws0 + 0.15, belt, nose_col)
    sd.rect(rw1 - 0.2, floor, L, belt, tail_col)
    glass_panel(sd, [(ws0 + 0.12, belt + 0.03), (rw1 - 0.12, belt + 0.03),
                     (rw0 + 0.02, roof - 0.04), (ws1 + 0.02, roof - 0.04)])
    mid = (ws1 + rw0) / 2
    sd.rect(mid - 0.04, belt, mid + 0.04, roof, b_pillar or BLACK)
    for s in (ws0 + 0.12, mid, rw1 - 0.1):
        sd.line([(s, floor + 0.08), (s, belt)], shade(body, -0.3), 0.012)
    for s in (mid - 0.16, rw1 - 0.26):                                   # door handles
        handle(sd, s, belt - 0.06, w=0.12, color="#2b2e31")
    lamp(sd, 0.42, belt - 0.12, 0.52, belt - 0.07, AMBER)                 # side repeater
    sd.rect(rw1 + 0.1, belt - 0.2, rw1 + 0.24, belt - 0.08, None,         # fuel flap
            outline=shade(tail_col, -0.3), width=0.01)
    sd.rect(ws0 + 0.12, floor + 0.04, rw1 - 0.1, floor + 0.09, shade(body, -0.22))  # sill
    sd.rect(0, 0, L, floor + 0.04, BUMPER)
    return mid


def police_car(i):
    """Patrol sedan (Camry-class), blue front and rear sections, white centre, ~4.9 x 1.84 x 1.45."""
    L, hw = 4.88, 0.92
    m = Model(i, L)
    floor, belt, roof = 0.3, 0.86, 1.36
    ws0, ws1, rw0, rw1 = 1.45, 2.25, 3.4, 4.05
    hb, hr = _car(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0,
                  rw1=rw1)
    _car_art(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0, rw1=rw1,
             body=WHITE, nose_col=BLUE, tail_col=BLUE, hb=hb, hr=hr)
    light_bar(m, ws1 + 0.2, roof, hr - 0.02, POLICE_BAR, depth=0.3, h=0.09)
    mirrors(m, ws0 + 0.05, hw, belt + 0.02, out=0.13, h=0.13)
    wheels(m, hw, 0.33, [(0.98, False), (3.8, False)], width=0.23)
    roof_number(m, POLICE_NO, 0.0, 3.08, 0.52, BLUE)    # roof behind the light bar
    return m


def police_suv(i):
    """Patrol SUV (Kuga / RAV4 class), blue bonnet and tailgate, ~4.61 x 1.88 x 1.75."""
    L, hw = 4.61, 0.94
    m = Model(i, L)
    floor, belt, roof = 0.38, 1.02, 1.64
    ws0, ws1, rw0, rw1 = 1.25, 1.95, 4.3, 4.5
    hb, hr = _car(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0,
                  rw1=rw1, tail_c=0.12)
    _car_art(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0, rw1=rw1,
             body=WHITE, nose_col=BLUE, tail_col=BLUE, hb=hb, hr=hr)
    t = m.top
    for x in (-hr + 0.06, hr - 0.06):                     # roof rails
        m.box(ws1 + 0.35, rw0 - 0.15, x - 0.03, x + 0.03, roof, roof + 0.05, BLACK)
    m.rear.rect(-hw, belt, hw, roof, BLUE)
    glass_panel(m.rear, [(-hr, belt + 0.12), (hr, belt + 0.12), (hr - 0.05, roof - 0.08),
                         (-hr + 0.05, roof - 0.08)])
    t.rect(-hw, rw1, hw, L, BLUE)
    light_bar(m, ws1 + 0.2, roof, hr - 0.08, POLICE_BAR, depth=0.3, h=0.1)
    mirrors(m, ws0 + 0.05, hw, belt + 0.02, out=0.13, h=0.15)
    wheels(m, hw, 0.36, [(0.95, False), (3.65, False)], width=0.24)
    roof_number(m, POLICE_NO, 0.0, 3.3, 0.58, BLUE)     # between the roof rails
    return m


def highway_police_car(i):
    """National Highway Police patrol saloon (紅斑馬, BMW 520i class): white body with
    red diagonal stripes on bonnet, boot and lower sides, red roof edges and red "110",
    ~5.06 x 1.90 x 1.52.  No blue body panels, unlike the city patrol car."""
    L, hw = 5.06, 0.95
    m = Model(i, L)
    floor, belt, roof = 0.3, 0.9, 1.42
    ws0, ws1, rw0, rw1 = 1.55, 2.38, 3.6, 4.25
    hb, hr = _car(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0,
                  rw1=rw1)
    _car_art(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0, rw1=rw1,
             body=WHITE, nose_col=WHITE, tail_col=WHITE, hb=hb, hr=hr)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    # plan: red/white diagonal bands over bonnet and boot, red roof edges
    diag_stripes(t, -hw + 0.1, 0.12, hw - 0.1, ws0 - 0.08, RED, WHITE, pitch=0.24)
    diag_stripes(t, -hw + 0.1, rw1 + 0.08, hw - 0.1, L - 0.1, RED, WHITE, pitch=0.24)
    for sg in (-1, 1):
        a, b = sorted((sg * (hr - 0.02), sg * (hr - 0.17)))
        t.rect(a, ws1, b, rw0, RED)
        a, b = sorted((sg * hw, sg * (hb - 0.02)))           # body shoulders
        t.rect(a, ws0, b, rw1, RED)
    # side: diagonal band along the doors, red sills; front / rear lower bands
    diag_stripes(sd, 0.25, floor + 0.12, L - 0.25, belt - 0.1, RED, WHITE, pitch=0.24)
    sd.rect(0.1, floor + 0.04, L - 0.1, floor + 0.12, RED)
    fr.rect(-hw, floor + 0.3, hw, floor + 0.36, RED)
    r.rect(-hw, floor + 0.1, hw, floor + 0.18, RED)
    light_bar(m, ws1 + 0.18, roof, hr - 0.04, POLICE_BAR, depth=0.3, h=0.09)
    mirrors(m, ws0 + 0.05, hw, belt + 0.02, out=0.13, h=0.13)
    wheels(m, hw, 0.35, [(1.02, False), (4.02, False)], width=0.24)
    roof_number(m, POLICE_NO, 0.0, 3.17, 0.56, RED)     # roof behind the light bar
    return m


def _two_wheeler(m, length, wheel_r, body, *, seat_y, tyre=0.12, hb_half=0.36):
    for s in (wheel_r + 0.02, length - wheel_r - 0.02):
        m.wheel(s, tyre / 2, wheel_r, tyre, seg=12)
    # frame / body, handlebar with mirrors
    m.box(wheel_r * 0.9, length - wheel_r * 0.7, -0.17, 0.17, wheel_r * 0.8, seat_y - 0.1,
          P, front_inset=0.1)
    m.box(wheel_r * 0.7, wheel_r * 1.4, -0.07, 0.07, wheel_r, seat_y + 0.28, DARK)
    m.box(wheel_r * 0.95, wheel_r * 1.2, -hb_half, hb_half, seat_y + 0.2, seat_y + 0.27, P)
    for sg in (-1, 1):
        a, b = sorted((sg * (hb_half - 0.1), sg * (hb_half + 0.02)))
        m.box(wheel_r * 0.82, wheel_r * 1.0, a, b, seat_y + 0.36, seat_y + 0.44, P)


def police_scooter(i):
    """125-150 cc patrol scooter: blue leg shield, white body, rear top box and light pole, ~1.9 x 0.7 x 1.45."""
    L = 1.9
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(WHITE)
    for s in (0.3, 1.58):
        m.wheel(s, 0.055, 0.27, 0.11, seg=12)
    m.box(0.26, 0.36, -0.04, 0.04, 0.27, 0.9, DARK)                          # fork
    # leg shield / front panel with a rounded nose
    m.loft([(-0.1, 0.1), (0.1, 0.1), (0.22, 0.22), (0.24, 0.55), (-0.24, 0.55), (-0.22, 0.22)],
           0.42, [(-0.08, 0.2), (0.08, 0.2), (0.18, 0.28), (0.2, 0.55), (-0.2, 0.55),
                  (-0.18, 0.28)], 1.0, P)
    m.box(0.24, 0.48, -0.17, 0.17, 1.0, 1.1, P)                               # handlebar cover
    m.box(0.36, 0.42, -0.36, 0.36, 1.02, 1.06, DARK)                          # bars and grips
    for sg in (-1, 1):
        a, b = sorted((sg * 0.26, sg * 0.36))
        m.box(0.3, 0.36, a, b, 1.18, 1.24, P)                                 # mirror heads
        a, b = sorted((sg * 0.28, sg * 0.3))
        m.box(0.36, 0.38, a, b, 1.06, 1.18, DARK)
    m.box(0.55, 1.05, -0.17, 0.17, 0.3, 0.4, P)                               # floorboard
    m.loft([(-0.2, 1.0), (0.2, 1.0), (0.2, 1.65), (0.12, 1.85), (-0.12, 1.85), (-0.2, 1.65)],
           0.3, [(-0.18, 1.02), (0.18, 1.02), (0.18, 1.62), (0.1, 1.8), (-0.1, 1.8),
                 (-0.18, 1.62)], 0.72, P)
    m.box(1.0, 1.55, -0.16, 0.16, 0.72, 0.82, P)                              # seat
    m.box(1.48, 1.86, -0.21, 0.21, 0.84, 1.16, P)                             # top box
    m.box(1.79, 1.83, -0.02, 0.02, 1.16, 1.38, DARK)                          # light pole
    m.box(1.76, 1.86, -0.07, 0.07, 1.38, 1.46, P)
    # plan
    t.poly([(-0.1, 0.1), (0.1, 0.1), (0.22, 0.22), (0.24, 0.55), (-0.24, 0.55), (-0.22, 0.22)],
           BLUE)
    t.rect(-0.17, 0.24, 0.17, 0.48, WHITE, outline=GREY, width=0.01)
    lamp(t, -0.08, 0.25, 0.08, 0.31, LAMP)
    t.rect(-0.36, 0.36, 0.36, 0.42, DARK)
    for sg in (-1, 1):
        a, b = sorted((sg * 0.26, sg * 0.36))
        t.rect(a, 0.3, b, 0.36, GLASS)
    t.rect(-0.17, 0.55, 0.17, 1.05, "#3a3d40")
    for s in frange(0.6, 1.0, 0.07):
        t.line([(-0.14, s), (0.14, s)], "#2a2c2e", 0.015)
    t.poly([(-0.2, 1.0), (0.2, 1.0), (0.2, 1.65), (0.12, 1.85), (-0.12, 1.85), (-0.2, 1.65)],
           WHITE)
    t.rect(-0.16, 1.0, 0.16, 1.55, BLACK)
    t.line([(0, 1.05), (0, 1.45)], "#333333", 0.02)
    t.rect(-0.21, 1.48, 0.21, 1.86, WHITE, outline=GREY, width=0.015)
    t.rect(-0.21, 1.62, 0.21, 1.71, BLUE)
    t.rect(-0.07, 1.76, 0.0, 1.86, FIRE_LIGHT)
    t.rect(0.0, 1.76, 0.07, 1.86, LIGHT_BLUE)
    # side
    sd.poly([(0.1, 0.42), (0.55, 0.42), (0.55, 1.0), (0.2, 1.0)], BLUE)
    sd.rect(0.55, 0.3, 1.05, 0.4, "#3a3d40")
    sd.rect(1.0, 0.3, 1.85, 0.72, WHITE)
    sd.poly([(1.0, 0.35), (1.6, 0.35), (1.85, 0.5), (1.85, 0.56), (1.0, 0.5)], BLUE)
    sd.rect(1.0, 0.72, 1.55, 0.82, BLACK)
    sd.rect(1.48, 0.84, 1.86, 1.16, WHITE, outline=GREY, width=0.015)
    sd.rect(1.48, 0.96, 1.86, 1.04, BLUE)
    sd.rect(1.76, 1.38, 1.81, 1.46, FIRE_LIGHT)
    sd.rect(1.81, 1.38, 1.86, 1.46, LIGHT_BLUE)
    sd.rect(0.24, 1.0, 0.48, 1.1, WHITE)
    fr.rect(-0.24, 0.42, 0.24, 1.0, BLUE)
    fr.rect(-0.17, 1.0, 0.17, 1.1, WHITE)
    lamp(fr, -0.1, 1.0, 0.1, 1.08, LAMP)
    for sg in (-1, 1):
        a, b = sorted((sg * 0.12, sg * 0.2))
        fr.rect(a, 0.85, b, 0.92, AMBER)
    r.rect(-0.21, 0.84, 0.21, 1.16, WHITE)
    r.rect(-0.21, 0.96, 0.21, 1.04, BLUE)
    r.rect(-0.07, 1.38, 0.0, 1.46, FIRE_LIGHT)
    r.rect(0.0, 1.38, 0.07, 1.46, LIGHT_BLUE)
    lamp(r, -0.1, 0.6, 0.1, 0.7, TAIL)
    plate(r, 0.0, 0.5, 0.19, 0.1)
    sd.rect(1.3, 0.42, 1.65, 0.48, CHROME)                                # exhaust
    # Number on the top-box lid ahead of the light pole (replaces the lid's stripe in
    # the plan drawing only).
    t.rect(-0.2, 1.49, 0.2, 1.75, WHITE)
    roof_number(m, POLICE_NO, 0.0, 1.618, 0.22, BLUE, aspect=0.85)
    return m


def police_motorcycle(i):
    """Heavy touring police motorcycle (FJR1300P class) with panniers, ~2.23 x 0.95 x 1.45."""
    L = 2.23
    m = Model(i, L)
    r, seat = 0.32, 0.82
    _two_wheeler(m, L, r, WHITE, seat_y=seat, tyre=0.17, hb_half=0.37)
    t, sd = m.top, m.side
    for c in (t, sd, m.front, m.rear):
        c.fill(WHITE)
    m.box(0.12, 0.72, -0.34, 0.34, 0.55, 1.2, P, front_inset=0.15, side_inset=0.08)  # fairing
    m.box(0.5, 0.68, -0.18, 0.18, 1.2, 1.45, P, front_inset=0.1)                     # screen
    m.box(0.72, 1.12, -0.2, 0.2, 0.8, 0.98, P)                                       # tank
    m.box(1.1, 1.7, -0.18, 0.18, seat - 0.1, seat + 0.02, P)                        # seat
    for sg in (-1, 1):
        a, b = sorted((sg * 0.18, sg * 0.47))
        m.box(1.55, 2.1, a, b, 0.42, 0.8, P)                                         # pannier
        a, b = sorted((sg * 0.3, sg * 0.36))
        m.box(0.35, 0.45, a, b, 0.6, 0.9, P)                                         # crash bar lamp
    m.box(1.62, 1.68, -0.03, 0.03, seat, seat + 0.62, DARK)
    m.box(1.58, 1.72, -0.06, 0.06, seat + 0.62, seat + 0.72, P)
    m.box(0.85, 1.35, -0.26, 0.26, 0.25, 0.6, DARK)                                  # engine
    t.poly([(-0.34, 0.27), (0.34, 0.27), (0.26, 0.72), (-0.26, 0.72)], WHITE)
    t.poly([(-0.2, 0.12), (0.2, 0.12), (0.34, 0.27), (-0.34, 0.27)], BLUE)
    glass_panel(t, [(-0.17, 0.5), (0.17, 0.5), (0.16, 0.68), (-0.16, 0.68)], base="#3b5164")
    t.rect(-0.37, 0.3, 0.37, 0.38, DARK)
    t.rect(-0.2, 0.72, 0.2, 1.12, WHITE, outline=GREY, width=0.015)
    t.rect(-0.05, 0.72, 0.05, 1.12, BLUE)
    t.rect(-0.18, 1.1, 0.18, 1.7, BLACK)
    for sg in (-1, 1):
        a, b = sorted((sg * 0.18, sg * 0.47))
        t.rect(a, 1.55, b, 2.1, WHITE, outline=GREY, width=0.02)
        t.rect(a, 1.75, b, 1.85, BLUE)
        a, b = sorted((sg * 0.3, sg * 0.36))
        t.rect(a, 0.35, b, 0.45, FIRE_LIGHT if sg < 0 else LIGHT_BLUE)
    t.rect(-0.06, 1.58, 0.0, 1.72, FIRE_LIGHT)
    t.rect(0.0, 1.58, 0.06, 1.72, LIGHT_BLUE)
    sd.rect(0.12, 0.55, 0.72, 1.2, WHITE)
    sd.poly([(0.12, 0.6), (0.72, 0.6), (0.72, 0.75), (0.12, 0.9)], BLUE)
    sd.rect(0.5, 1.2, 0.68, 1.45, "#3b5164")
    sd.rect(1.1, seat - 0.1, 1.7, seat + 0.02, BLACK)
    sd.rect(1.55, 0.42, 2.1, 0.8, WHITE, outline=GREY, width=0.015)
    sd.rect(1.55, 0.55, 2.1, 0.63, BLUE)
    sd.rect(0.35, 0.6, 0.45, 0.9, FIRE_LIGHT)
    sd.rect(1.58, seat + 0.62, 1.72, seat + 0.72, LIGHT_BLUE)
    m.front.rect(-0.34, 0.55, 0.34, 1.2, WHITE)
    lamp(m.front, -0.18, 0.85, 0.18, 0.98, LAMP)
    m.front.rect(-0.34, 0.6, -0.28, 0.9, FIRE_LIGHT)
    m.front.rect(0.28, 0.6, 0.34, 0.9, LIGHT_BLUE)
    lamp(m.rear, -0.12, 0.85, 0.12, 0.93, TAIL)
    plate(m.rear, 0.0, 0.62, 0.19, 0.1)
    sd.rect(1.25, 0.3, 1.95, 0.4, CHROME)                                 # exhaust
    sd.rect(0.88, 0.3, 1.32, 0.55, "#4a4d50", outline="#2a2c2e", width=0.02)  # engine fins
    for y in (0.36, 0.42, 0.48):
        sd.line([(0.9, y), (1.3, y)], "#2a2c2e", 0.012)
    # No top case: white number on the black seat, ahead of the light pole.
    roof_number(m, POLICE_NO, 0.0, 1.34, 0.225, WHITE, aspect=0.8)
    return m


def police_swat(i):
    """Armoured rescue vehicle (BearCat-type on a heavy pickup chassis), ~6.1 x 2.4 x 2.85."""
    L, hw = 6.1, 1.2
    m = Model(i, L)
    m.box(0.3, L - 0.3, -hw + 0.15, hw - 0.15, 0.5, 0.9, DARK)
    # bonnet with armoured grille, then the armoured box with sloped front
    m.loft([(-hw + 0.25, 0.05), (hw - 0.25, 0.05), (hw - 0.12, 0.3), (hw - 0.12, 1.75),
            (-hw + 0.12, 1.75), (-hw + 0.12, 0.3)], 0.75,
           [(-hw + 0.3, 0.12), (hw - 0.3, 0.12), (hw - 0.16, 0.35), (hw - 0.16, 1.75),
            (-hw + 0.16, 1.75), (-hw + 0.16, 0.35)], 1.58, P)
    m.loft([(-hw, 1.7), (hw, 1.7), (hw, L), (-hw, L)], 0.8,
           [(-hw, 1.7), (hw, 1.7), (hw, L), (-hw, L)], 1.6, P)
    m.loft([(-hw, 1.7), (hw, 1.7), (hw, L), (-hw, L)], 1.6,
           [(-hw + 0.1, 2.3), (hw - 0.1, 2.3), (hw - 0.1, L - 0.05), (-hw + 0.1, L - 0.05)],
           2.55, P, skip=("bottom",))
    m.box(-0.0, 0.18, -hw + 0.1, hw - 0.1, 0.45, 0.85, BLACK)                 # push bumper
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(NAVY)
    t.rect(-hw + 0.25, 0.15, hw - 0.25, 1.7, NAVY, outline="#9fb0cc", width=0.05)
    louvres(t, -0.6, 0.25, 0.6, 0.6, shade(NAVY, -0.25), pitch=0.06, vertical=True)
    # windscreen slots on the sloped front
    glass_panel(t, [(-hw + 0.2, 1.75), (-0.06, 1.75), (-0.06, 2.25), (-hw + 0.2, 2.25)])
    glass_panel(t, [(0.06, 1.75), (hw - 0.2, 1.75), (hw - 0.2, 2.25), (0.06, 2.25)])
    glass_panel(fr, [(-hw + 0.25, 1.75), (-0.06, 1.75), (-0.06, 2.35), (-hw + 0.25, 2.35)])
    glass_panel(fr, [(0.06, 1.75), (hw - 0.25, 1.75), (hw - 0.25, 2.35), (0.06, 2.35)])
    # roof: turret hatch ring, light bar, rails, rear hatch
    # Top-down palette icon (design choice): the body stays dark navy, but the roof
    # is a lighter slate-blue panel with a pale edge highlight and pale roof rails,
    # and the armour ledges and bonnet carry a pale rim, so the vehicle separates from
    # the dark palette background.
    EDGE, SLATE = "#9fb0cc", "#3a4e78"
    for a, b in ((-hw, -hw + 0.12), (hw - 0.12, hw)):
        t.rect(a, 1.7, b, L, "#7f8ea8")                                  # armour ledges
    t.rect(-hw + 0.1, 2.3, hw - 0.1, L - 0.05, SLATE, outline=EDGE, width=0.08)
    for x in (-hw + 0.22, hw - 0.22):
        t.line([(x, 2.5), (x, L - 0.2)], "#c3cddd", 0.05)
    m.cyl_y(4.0, 0.0, 2.55, 2.75, 0.5, P, seg=10)
    t.circle(0, 4.0, 0.5, EDGE)
    t.circle(0, 4.0, 0.44, NAVY)
    t.circle(0, 4.0, 0.36, shade(SLATE, 0.1))
    t.line([(-0.36, 4.0), (0.36, 4.0)], "#111111", 0.03)
    hatch(t, 0, 5.4, 0.3, shade(SLATE, 0.12), ring=EDGE)
    light_bar(m, 2.45, 2.55, 0.75, POLICE_BAR, depth=0.26, h=0.1)
    fr.rect(-hw, 0.45, hw, 0.9, BLACK)
    louvres(fr, -0.55, 0.92, 0.55, 1.45, "#14181f", pitch=0.05, vertical=True)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.2), sg * (hw - 0.45)))
        lamp(fr, a, 1.2, b, 1.4, LAMP)
    # sides: gun ports / small armoured windows, door outlines
    for a, b in ((2.35, 3.05), (3.25, 3.95)):
        glass_panel(sd, [(a, 1.85), (b, 1.85), (b, 2.25), (a, 2.25)])
        sd.rect(a - 0.05, 0.85, b + 0.05, 2.4, None, outline=shade(NAVY, -0.4), width=0.02)
    sd.rect(0.05, 0.75, 1.7, 0.85, BLACK)
    r.rect(-hw + 0.15, 0.85, hw - 0.15, 2.45, None, outline=shade(NAVY, -0.4), width=0.02)
    glass_panel(r, [(-0.3, 1.85), (0.3, 1.85), (0.3, 2.2), (-0.3, 2.2)])
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.04), sg * (hw - 0.16)))
        lamp(r, a, 1.0, b, 1.35, TAIL)
    plate(r, 0.0, 1.02, 0.33, 0.15)
    for x in (-0.55, 0.55):                                                # rear grab bars
        r.rect(x - 0.03, 1.4, x + 0.03, 1.75, ALU)
    for s in (2.35, 3.25, 4.2):                                            # door hinges
        sd.rect(s - 0.09, 2.0, s - 0.03, 2.12, "#10151d")
        sd.rect(s - 0.09, 1.1, s - 0.03, 1.22, "#10151d")
    handle(sd, 3.0, 1.65, w=0.12, color="#c3cddd")
    mirrors(m, 1.75, hw, 1.4, out=0.14, h=0.3)
    wheels(m, hw, 0.5, [(1.15, False), (4.75, True)], width=0.3)
    # Roof panel between the light bar and the turret ring.
    roof_number(m, POLICE_NO, 0.0, 3.12, 0.66, WHITE)
    return m


# ---- environmental protection ---------------------------------------------
def garbage_truck(i):
    """Rear-loading compactor (Taiwan municipal type), ~7.0 x 2.3 x 2.9."""
    L, hw = 7.0, 1.14
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=1.95, hw=hw, floor=0.95, belt=1.78, roof=2.55, color=YELLOW,
              lights=[AMBER] * 4, light_half=0.45)
    t, sd, r = m.top, m.side, m.rear
    b0, b1 = 2.2, 5.6
    # compactor body with rounded top edges, reinforcement ribs
    m.box(b0, b1, -hw, hw, 0.85, 2.55, P, front=DARK)
    m.box(b0, b1, -hw, hw, 2.55, 2.85, P, side_inset=0.2, front=DARK)
    t.rect(-hw, b0, hw, b1, YELLOW)
    t.rect(-hw, b0, -hw + 0.2, b1, shade(YELLOW, -0.1))
    t.rect(hw - 0.2, b0, hw, b1, shade(YELLOW, -0.1))
    for s in frange(b0 + 0.45, b1 - 0.2, 0.75):
        t.rect(-hw, s - 0.05, hw, s + 0.05, shade(YELLOW, -0.2))
        sd.rect(s - 0.05, 0.85, s + 0.05, 2.85, shade(YELLOW, -0.2))
    sd.rect(b0, 0.85, b1, 2.85, YELLOW)
    for s in frange(b0 + 0.45, b1 - 0.2, 0.75):
        sd.rect(s - 0.05, 0.85, s + 0.05, 2.85, shade(YELLOW, -0.18))
    # hopper / tailgate with sloped top and loading opening
    m.box(b1, L - 0.05, -hw, hw, 0.7, 2.85, P, rear_inset=0.75, front=DARK)
    m.box(L - 0.75, L, -hw + 0.06, hw - 0.06, 0.6, 1.25, P)
    t.rect(-hw, b1, hw, L, shade(YELLOW, -0.05))
    t.rect(-hw, b1, hw, b1 + 0.08, DARK)
    t.rect(-hw, L - 0.82, hw, L - 0.7, shade(YELLOW, -0.25))
    t.rect(-hw + 0.06, L - 0.7, hw - 0.06, L, "#55595d")
    t.rect(-hw + 0.12, L - 0.62, hw - 0.12, L - 0.1, "#24272a")
    m.cyl_y(L - 0.95, -hw + 0.25, 2.85, 2.98, 0.1, AMBER, seg=6)
    m.cyl_y(L - 0.95, hw - 0.25, 2.85, 2.98, 0.1, AMBER, seg=6)
    sd.rect(b1, 0.7, L, 2.85, shade(YELLOW, -0.05))
    sd.poly([(b1 + 0.1, 0.8), (L - 0.1, 0.8), (L - 0.1, 2.0), (b1 + 0.1, 2.7)],
            shade(YELLOW, -0.15))
    sd.rect(b1 + 0.2, 1.3, b1 + 1.0, 1.42, CHROME)          # hydraulic ram
    sd.rect(b0, 1.0, L, 1.15, GREEN)
    sd.rect(b0, 1.15, L, 1.2, WHITE)
    r.rect(-hw, 0.6, hw, 2.85, shade(YELLOW, -0.05))
    r.rect(-hw + 0.1, 0.65, hw - 0.1, 1.25, "#24272a")
    r.rect(-hw + 0.1, 0.65, hw - 0.1, 0.75, CHROME)
    chevrons(r, -hw + 0.05, 1.3, hw - 0.05, 1.6, CHEV_RED, WHITE, pitch=0.12)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.05), sg * (hw - 0.2)))
        lamp(r, a, 1.65, b, 2.0, TAIL)
    wheels(m, hw, 0.47, [(1.2, False), (4.85, True)])
    return m


def recycling_truck(i):
    """Recycling truck: light truck with high mesh cage and sorted loads, ~6.5 x 2.2 x 2.8."""
    L, hw = 6.5, 1.1
    m = Model(i, L)
    chassis(m, 0.3, L - 0.2, hw, 0.4, 0.75)
    truck_cab(m, length=1.85, hw=hw, floor=0.75, belt=1.6, roof=2.35, color=YELLOW,
              lights=[AMBER] * 4, light_half=0.45)
    t, sd, r = m.top, m.side, m.rear
    b0 = 2.1
    m.box(b0, L, -hw, hw, 0.75, 1.15, P, front=DARK)            # bed
    t.rect(-hw, b0, hw, L, "#606468")
    sd.rect(b0, 0.75, L, 1.15, YELLOW)
    r.rect(-hw, 0.75, hw, 1.15, YELLOW)
    # sorted loads seen from above: bins, bagged plastics, cardboard bales
    loads = [(-hw + 0.1, b0 + 0.15, -0.02, b0 + 1.45, "#2f6db5"),
             (0.02, b0 + 0.15, hw - 0.1, b0 + 1.45, "#2a8a4a"),
             (-hw + 0.1, b0 + 1.6, hw - 0.1, b0 + 2.6, "#b08a55"),
             (-hw + 0.1, b0 + 2.75, -0.02, L - 0.15, "#d9dcdf"),
             (0.02, b0 + 2.75, hw - 0.1, L - 0.15, "#e2c13a")]
    for x0, s0, x1, s1, col in loads:
        t.rect(x0, s0, x1, s1, col, outline=shade(col, -0.35), width=0.03)
    for s in frange(b0 + 1.75, b0 + 2.55, 0.2):
        t.line([(-hw + 0.15, s), (hw - 0.15, s)], shade("#b08a55", -0.25), 0.02)
    for x, s in ((-0.55, b0 + 0.8), (0.55, b0 + 0.8)):
        t.circle(x, s, 0.32, shade("#2f6db5" if x < 0 else "#2a8a4a", -0.2))
    m.box(b0 + 0.12, L - 0.12, -hw + 0.1, hw - 0.1, 1.15, 1.95, P, rear=DARK, front=DARK)
    sd.rect(b0 + 0.12, 1.15, L - 0.12, 1.95, "#7a6a50")
    # cage: posts, top rails, mesh
    cage_y = 2.7
    for sg in (-1, 1):
        a, b = sorted((sg * hw, sg * (hw - 0.05)))
        m.box(b0, L, a, b, 1.15, cage_y, P)
    m.box(b0, b0 + 0.06, -hw, hw, 1.15, cage_y, P, rear=GREY)
    m.box(L - 0.06, L, -hw, hw, 1.15, cage_y, P, front=GREY)
    t.rect(-hw, b0, -hw + 0.05, L, WHITE)
    t.rect(hw - 0.05, b0, hw, L, WHITE)
    t.rect(-hw, b0, hw, b0 + 0.06, WHITE)
    t.rect(-hw, L - 0.06, hw, L, WHITE)
    for s in frange(b0 + 1.1, L - 0.3, 1.1):
        m.box(s - 0.03, s + 0.03, -hw, hw, cage_y - 0.06, cage_y, P)
        t.rect(-hw, s - 0.03, hw, s + 0.03, WHITE)
    sd.rect(b0, 1.15, L, cage_y, None, outline=WHITE, width=0.05)
    for s in frange(b0 + 0.12, L, 0.12):
        sd.line([(s, 1.17), (s, cage_y - 0.02)], "#9aa0a5", 0.012)
    for y in frange(1.27, cage_y, 0.12):
        sd.line([(b0, y), (L, y)], "#9aa0a5", 0.012)
    for s in frange(b0 + 1.1, L - 0.3, 1.1):
        sd.rect(s - 0.03, 1.15, s + 0.03, cage_y, WHITE)
    # cage front shows only above the cab roof (the front drawing also paints the cab)
    for c, y0 in ((r, 1.15), (m.front, 2.47)):
        c.rect(-hw, y0, hw, cage_y, "#7a6a50")
        for x in frange(-hw + 0.12, hw, 0.12):
            c.line([(x, y0 + 0.02), (x, cage_y - 0.02)], "#9aa0a5", 0.012)
        c.rect(-hw, y0, hw, cage_y, None, outline=WHITE, width=0.05)
    sd.rect(0.12, 0.88, b0 - 0.05, 1.0, GREEN)
    chevrons(r, -hw + 0.05, 0.77, hw - 0.05, 1.12, CHEV_RED, WHITE, pitch=0.12)
    plate(r, 0.0, 0.94, 0.33, 0.15)
    tail_lights(m, hw, 0.8, h=0.14, w=0.12)
    wheels(m, hw, 0.4, [(1.15, False), (4.75, True)], width=0.22)
    return m


# ---- utilities --------------------------------------------------------------
def _service_truck(i, body, stripe_col, trim, *, ladder=False, pipes=False):
    """Light crew-cab truck with side tool lockers and open centre bed, ~5.5 x 1.9 x 2.4."""
    L, hw = 5.5, 0.94
    m = Model(i, L)
    chassis(m, 0.3, L - 0.2, hw, 0.38, 0.72)
    truck_cab(m, length=2.4, hw=hw, floor=0.6, belt=1.42, roof=2.15, color=body, crew=True,
              lights=[AMBER, "#ffd060", AMBER, AMBER, "#ffd060", AMBER], slope=0.2,
              chamfer=0.12)
    t, sd, r = m.top, m.side, m.rear
    b0 = 2.65
    m.box(b0, L, -hw, hw, 0.72, 1.1, P, front=DARK)
    t.rect(-hw, b0, hw, L, "#5c6064")
    sd.rect(b0, 0.72, L, 1.1, body)
    # side tool lockers (raised boxes on both sides)
    for sg in (-1, 1):
        a, b = sorted((sg * hw, sg * (hw - 0.42)))
        m.box(b0, L - 0.05, a, b, 1.1, 1.6, P, front=body)
        t.rect(a, b0, b, L - 0.05, body, outline=shade(body, -0.3), width=0.02)
        for s in frange(b0 + 0.05, L - 0.1, 0.9):
            t.line([(a + 0.04, s + 0.02), (b - 0.04, s + 0.02)], shade(body, -0.3), 0.02)
    for s0 in frange(b0 + 0.05, L - 0.2, 0.9):
        s1 = min(s0 + 0.85, L - 0.08)
        sd.rect(s0, 0.75, s1, 1.58, body, outline=shade(body, -0.35), width=0.02)
        sd.rect(s0 + 0.3, 1.45, s1 - 0.3, 1.5, "#333333")
    sd.rect(b0, 1.0, L, 1.08, stripe_col)
    # headache rack behind the cab
    m.box(b0 - 0.08, b0, -hw + 0.05, hw - 0.05, 1.1, 2.2, DARK)
    if ladder:
        m.box(0.45, L - 0.15, -0.3, 0.3, 2.22, 2.3, P, front=ALU, rear=ALU)
        ladder_plan(t, -0.3, 0.3, 0.45, L - 0.15, ALU, gap=shade(body, -0.35), pitch=0.3,
                    rail=0.06)
        m.front.rect(-0.3, 2.22, 0.3, 2.3, ALU)
        sd.rect(0.45, 2.22, L - 0.15, 2.3, ALU)
        m.box(L - 0.25, L - 0.15, -0.35, 0.35, 1.6, 2.22, DARK)
        t.circle(0.0, 4.15, 0.28, "#7a4a24")                                # cable drum
        t.circle(0.0, 4.15, 0.12, "#5a3a1a")
    if pipes:
        for x in (-0.28, -0.1, 0.08, 0.26):
            m.cyl_s(b0 + 0.15, L - 0.1, x, 1.2, 0.08, "#2c5aa0", seg=6, cap="#1c3a70")
    r.rect(-hw, 0.72, hw, 1.6, body)
    chevrons(r, -hw + 0.03, 0.74, hw - 0.03, 1.05, CHEV_RED, WHITE, pitch=0.1)
    tail_lights(m, hw, 1.12, h=0.18, w=0.14)
    sd.rect(0.12, 0.9, 2.5, 1.0, stripe_col)
    if trim:
        sd.rect(0.12, 1.0, 2.5, 1.04, trim)
    wheels(m, hw, 0.36, [(1.05, False), (4.3, True)], width=0.21)
    return m


def taipower_service_truck(i):
    return _service_truck(i, YELLOW, BLUE, None, ladder=True)


def water_service_truck(i):
    return _service_truck(i, WHITE, WATER_BLUE, "#7fb3e0", pipes=True)


def taipower_bucket_truck(i):
    """Insulated aerial device truck, boom folded forward, bucket over the cab, ~7.5 x 2.3 x 3.25."""
    L, hw = 7.5, 1.14
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.0, hw=hw, floor=0.95, belt=1.75, roof=2.5, color=YELLOW,
              lights=[AMBER] * 4, light_half=0.45)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    b0 = 2.25
    m.box(b0, L, -hw, hw, 0.8, 1.25, P, front=DARK)
    t.rect(-hw, b0, hw, L, "#5c6064")
    sd.rect(b0, 0.8, L, 1.25, YELLOW)
    r.rect(-hw, 0.8, hw, 1.25, YELLOW)
    for s0, s1 in ((b0, 4.0), (5.6, L)):
        for sg in (-1, 1):
            a, b = sorted((sg * hw, sg * (hw - 0.5)))
            m.box(s0, s1, a, b, 1.25, 1.9, P, front=YELLOW, rear=YELLOW)
            t.rect(a, s0, b, s1, YELLOW, outline=shade(YELLOW, -0.3), width=0.02)
        sd.rect(s0, 1.25, s1, 1.9, YELLOW, outline=shade(YELLOW, -0.3), width=0.02)
        sd.line([((s0 + s1) / 2, 1.27), ((s0 + s1) / 2, 1.88)], shade(YELLOW, -0.3), 0.02)
    # turret, insulated booms, bucket
    tt = 6.2
    m.cyl_y(tt, 0.0, 1.25, 2.3, 0.42, P, seg=10)
    t.circle(0, tt, 0.42, DARK)
    t.circle(0, tt, 0.3, YELLOW)
    sd.rect(tt - 0.42, 1.25, tt + 0.42, 2.3, YELLOW)
    m.box(1.4, tt + 0.3, -0.2, 0.2, 2.35, 2.7, P, front=WHITE, rear=WHITE)
    t.rect(-0.2, 1.4, 0.2, tt + 0.3, WHITE, outline=GREY, width=0.02)
    m.box(1.2, 4.6, -0.16, 0.16, 2.7, 2.98, P, front=WHITE, rear=WHITE)
    t.rect(-0.16, 1.2, 0.16, 4.6, mix(WHITE, YELLOW, 0.15), outline=GREY, width=0.02)
    t.rect(-0.16, 3.3, 0.16, 3.6, "#2a2a2a")
    sd.rect(1.4, 2.35, tt + 0.3, 2.7, WHITE)
    sd.rect(1.2, 2.7, 4.6, 2.98, mix(WHITE, YELLOW, 0.15))
    sd.rect(3.3, 2.7, 3.6, 2.98, "#2a2a2a")
    m.box(0.2, 1.15, -0.45, 0.45, 2.55, 3.25, P, rear=WHITE)
    t.rect(-0.45, 0.2, 0.45, 1.15, WHITE)
    t.rect(-0.37, 0.28, 0.37, 1.07, "#4a4f55")
    t.rect(-0.37, 0.28, 0.37, 0.45, "#e8e8e8")
    fr.rect(-0.45, 2.55, 0.45, 3.25, WHITE)
    fr.rect(-0.45, 3.15, 0.45, 3.25, GREY)
    sd.rect(0.2, 2.55, 1.15, 3.25, WHITE)
    sd.rect(0.2, 3.15, 1.15, 3.25, GREY)
    for s in (2.0, 5.2):
        m.box(s - 0.12, s + 0.12, -hw - 0.04, hw + 0.04, 0.45, 0.72, P)
        t.rect(-hw - 0.04, s - 0.12, hw + 0.04, s + 0.12, DARK)
    sd.rect(0.12, 0.98, 2.05, 1.12, BLUE)
    sd.rect(b0, 0.98, L, 1.12, BLUE)
    chevrons(r, -hw + 0.03, 0.82, hw - 0.03, 1.22, CHEV_RED, CHEV_YEL, pitch=0.12)
    plate(r, 0.0, 1.02, 0.36, 0.16)
    tail_lights(m, hw, 1.3, h=0.2)
    wheels(m, hw, 0.45, [(1.2, False), (5.35, True)])
    return m


def taipower_crane(i):
    """Truck-mounted loader crane behind the cab, flatbed carrying concrete poles, ~8.5 x 2.45 x 3.2."""
    L, hw = 8.5, 1.2
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.0, hw=hw, floor=0.95, belt=1.78, roof=2.55, color=YELLOW,
              lights=[AMBER] * 4, light_half=0.45)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    # crane column, stowed boom along the bed
    cs = 2.6
    m.box(cs - 0.4, cs + 0.4, -hw, hw, 0.8, 1.3, P, front=DARK)
    t.rect(-hw, cs - 0.4, hw, cs + 0.4, "#3a3d40")
    m.cyl_y(cs, 0.0, 1.3, 2.7, 0.33, P, seg=10)
    t.circle(0, cs, 0.36, DARK)
    t.circle(0, cs, 0.26, YELLOW)
    sd.rect(cs - 0.4, 0.8, cs + 0.4, 1.3, DARK)
    sd.rect(cs - 0.33, 1.3, cs + 0.33, 2.7, YELLOW)
    m.box(cs - 0.3, 8.0, -0.2, 0.2, 2.7, 3.05, P, front=YELLOW, rear=YELLOW)
    m.box(cs + 0.5, 8.2, -0.14, 0.14, 3.05, 3.2, P, front=YELLOW, rear=YELLOW)
    t.rect(-0.2, cs - 0.3, 0.2, 8.0, YELLOW, outline=shade(YELLOW, -0.4), width=0.02)
    t.rect(-0.14, cs + 0.5, 0.14, 8.2, shade(YELLOW, 0.15), outline=shade(YELLOW, -0.4),
           width=0.02)
    t.rect(-0.12, 8.0, 0.12, 8.2, DARK)
    sd.rect(cs - 0.3, 2.7, 8.0, 3.05, YELLOW)
    sd.rect(cs + 0.5, 3.05, 8.2, 3.2, shade(YELLOW, 0.15))
    sd.rect(cs + 0.3, 2.45, cs + 2.2, 2.6, CHROME)
    m.box(cs + 2.0, cs + 2.25, -0.1, 0.1, 1.3, 2.7, CHROME)
    m.box(7.6, 7.8, -0.08, 0.08, 1.3, 2.7, DARK)             # boom rest post
    # flatbed with stakes and poles
    b0 = cs + 0.4
    m.box(b0, L, -hw, hw, 0.8, 1.15, P, front=DARK)
    t.rect(-hw, b0, hw, L, "#6b5a45")
    for s in frange(b0 + 0.3, L, 0.5):
        t.line([(-hw + 0.05, s), (hw - 0.05, s)], "#54473a", 0.03)
    sd.rect(b0, 0.8, L, 1.15, YELLOW)
    for s in (b0 + 0.2, 5.5, L - 0.2):
        for sg in (-1, 1):
            a, b = sorted((sg * hw, sg * (hw - 0.08)))
            m.box(s - 0.05, s + 0.05, a, b, 1.15, 1.75, DARK)
    for x in (-0.75, 0.75):
        m.cyl_s(b0 + 0.1, L - 0.05, x, 1.42, 0.25, "#a9aaa5", seg=8, cap="#8d8e8a")
    sd.rect(0.12, 0.98, 2.05, 1.12, BLUE)
    sd.rect(b0, 0.98, L, 1.08, BLUE)
    m.box(cs - 0.15, cs + 0.15, -hw - 0.05, hw + 0.05, 0.4, 0.8, DARK)       # outriggers
    r.rect(-hw, 0.8, hw, 1.15, YELLOW)
    chevrons(r, -hw + 0.03, 0.82, hw - 0.03, 1.13, CHEV_RED, CHEV_YEL, pitch=0.12)
    plate(r, 0.0, 0.975, 0.36, 0.16)
    tail_lights(m, hw, 0.55, h=0.2)
    wheels(m, hw, 0.48, [(1.2, False), (5.5, True), (6.75, True)])
    return m


def taipower_generator(i):
    """Mobile generator truck: enclosed genset box with roof exhausts and radiator grilles, ~9.0 x 2.5 x 3.5."""
    L, hw = 9.0, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.1, hw=hw, floor=1.0, belt=1.85, roof=2.7, color=YELLOW,
              lights=[AMBER] * 4, light_half=0.5)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    b0, by1 = 2.35, 3.1
    box_body(m, b0, L, hw, 0.85, by1, WHITE)
    fr.rect(-hw, 2.81, hw, by1, WHITE)
    t.rect(-hw + 0.05, b0 + 0.05, hw - 0.05, L - 0.05, None, outline=GREY, width=0.03)
    # radiator fan grilles at the front, exhaust stacks and silencer at the rear
    for s in (2.95, 4.15):
        louvres(t, -0.95, s - 0.5, 0.95, s + 0.5, "#9aa0a6", pitch=0.07, vertical=True)
        t.circle(-0.47, s, 0.42, "#5f656b")
        t.circle(0.47, s, 0.42, "#5f656b")
        t.circle(-0.47, s, 0.1, DARK)
        t.circle(0.47, s, 0.1, DARK)
    m.box(6.2, 8.2, -0.7, 0.7, by1, by1 + 0.18, P)
    t.rect(-0.7, 6.2, 0.7, 8.2, "#8d9297", outline=DARK, width=0.03)
    for x in (-0.4, 0.4):
        m.cyl_y(7.6, x, by1 + 0.18, by1 + 0.45, 0.11, DARK, seg=8, top=BLACK)
    for s, x in ((5.0, -hw + 0.25), (5.0, hw - 0.25), (L - 0.3, -hw + 0.25), (L - 0.3, hw - 0.25)):
        t.circle(x, s, 0.07, DARK)
    sd.rect(b0, 1.05, L, 1.3, BLUE)
    for s0 in (2.6, 4.1, 5.6, 7.1):
        sd.rect(s0, 1.4, s0 + 1.25, 2.95, WHITE, outline=GREY, width=0.025)
        louvres(sd, s0 + 0.15, 2.2, s0 + 1.1, 2.85, "#c8ccd0", pitch=0.07)
        sd.rect(s0 + 0.55, 1.85, s0 + 0.7, 1.95, DARK)
    r.rect(-hw + 0.1, 1.35, -0.03, 2.95, WHITE, outline=GREY, width=0.025)
    r.rect(0.03, 1.35, hw - 0.1, 2.95, WHITE, outline=GREY, width=0.025)
    louvres(r, -0.9, 2.2, 0.9, 2.85, "#c8ccd0", pitch=0.07)
    chevrons(r, -hw + 0.03, 0.87, hw - 0.03, 1.3, CHEV_RED, CHEV_YEL, pitch=0.12)
    tail_lights(m, hw, 0.9, h=0.2)
    sd.rect(0.12, 1.05, 2.25, 1.18, BLUE)
    rear_bumper(m, L, hw, 0.55, 0.78)
    wheels(m, hw, 0.5, [(1.25, False), (6.1, True), (7.4, True)])
    return m


def water_tanker(i):
    """Water-delivery tanker: white cab, polished stainless elliptical tank, ~8.0 x 2.4 x 3.0."""
    L, hw = 8.0, 1.2
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.0, hw=hw, floor=0.95, belt=1.78, roof=2.55, color=WHITE,
              lights=[AMBER] * 4, light_half=0.45)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    t0, t1, ty0, ty1 = 2.35, L - 0.2, 0.95, 2.95
    m.box(t0, t1, -hw, hw, ty0, ty1 - 0.5, P, front=DARK)
    m.box(t0, t1, -hw, hw, ty1 - 0.5, ty1, P, side_inset=0.38, front=DARK)
    # polished tank seen from above: bright crown, darker shoulders (subtle, not baked)
    bands = [(-hw, -hw + 0.2, "#9ea4aa"), (-hw + 0.2, -hw + 0.38, "#b9bec3"),
             (-hw + 0.38, -0.3, "#d4d8dc"), (-0.3, 0.3, "#e4e7ea"), (0.3, hw - 0.38, "#d4d8dc"),
             (hw - 0.38, hw - 0.2, "#b9bec3"), (hw - 0.2, hw, "#9ea4aa")]
    for a, b, col in bands:
        t.rect(a, t0, b, t1, col)
    # Blue bands round the tank at the baffle rings, a darker walkway and large
    # manholes, so the tank reads apart from the plain white bodies in the top-down
    # palette icon (the blue repeats the side band; design choice).
    for s in frange(t0 + 1.4, t1 - 0.3, 1.4):
        t.rect(-hw, s - 0.17, hw, s + 0.17, WATER_BLUE)
    t.rect(-0.36, t0 + 0.25, 0.36, t1 - 0.25, "#4f565d")
    tread(t, -0.3, t0 + 0.3, 0.3, t1 - 0.3, base="#7d848b")
    for s in (3.05, 5.85):
        hatch(t, 0, s, 0.4, "#c9ced3", ring="#2a2e33")
    for x in (-0.5, 0.5):
        t.line([(x, t0 + 0.3), (x, t1 - 0.3)], "#e8a000", 0.05)          # handrails
    for y0, y1, col in ((ty0, ty0 + 0.3, "#a6acb2"), (ty0 + 0.3, ty1 - 0.6, "#d0d4d8"),
                        (ty1 - 0.6, ty1 - 0.35, "#e4e7ea"), (ty1 - 0.35, ty1, "#c3c8cd")):
        sd.rect(t0, y0, t1, y1, col)
        r.rect(-hw, y0, hw, y1, col)
    sd.rect(t0, ty0 + 0.5, t1, ty0 + 0.7, WATER_BLUE)
    for s in frange(t0 + 1.4, t1 - 0.3, 1.4):
        sd.rect(s - 0.17, ty0, s + 0.17, ty1, WATER_BLUE)
    fr.rect(-hw, 2.66, hw, ty1, "#d0d4d8")
    r.circle(0, 1.6, 0.35, "#9aa0a6")
    r.circle(0, 1.6, 0.25, "#c9ced3")
    m.box(t1, L, -0.6, 0.6, 0.6, 1.1, P)
    r.rect(-0.6, 0.6, 0.6, 1.1, DARK)
    t.rect(-0.6, t1, 0.6, L, DARK)
    ladder_plan(r, hw - 0.45, hw - 0.12, 1.2, ty1, ALU, gap="#8a9096")
    sd.rect(0.12, 0.98, 2.05, 1.12, WATER_BLUE)
    tail_lights(m, hw, 0.95, h=0.18)
    chevrons(r, -hw + 0.6, 0.62, -0.62, 0.9, CHEV_RED, WHITE, pitch=0.1)
    plate(r, 0.0, 0.8, 0.36, 0.16)
    wheels(m, hw, 0.48, [(1.2, False), (5.6, True)])
    return m


# ---- public works and flood response ---------------------------------------
def mobile_pump(i):
    """Trailer-mounted 12-inch class flood pump, drawbar forward, ~4.2 x 1.8 x 1.95."""
    L, hw = 4.2, 0.9
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(ORANGE)
    # A-frame drawbar and jockey wheel
    m.loft([(-0.05, 0.0), (0.05, 0.0), (0.55, 1.15), (-0.55, 1.15)], 0.5,
           [(-0.05, 0.0), (0.05, 0.0), (0.55, 1.15), (-0.55, 1.15)], 0.6, P)
    t.poly([(-0.05, 0.0), (0.05, 0.0), (0.55, 1.15), (-0.55, 1.15)], DARK)
    t.poly([(-0.02, 0.15), (0.02, 0.15), (0.42, 1.05), (-0.42, 1.05)], "#3d4145")
    t.circle(0, 0.08, 0.06, CHROME)
    m.box(0.35, 0.45, -0.05, 0.05, 0.0, 0.5, DARK)
    m.box(1.1, L, -hw + 0.12, hw - 0.12, 0.45, 0.68, DARK)
    # canopy with louvres, exhaust, lifting eye, fuel cap
    m.box(1.15, 3.1, -hw + 0.08, hw - 0.08, 0.68, 1.85, P, side_inset=0.06, front_inset=0.06,
          rear_inset=0.06)
    t.rect(-hw + 0.08, 1.15, hw - 0.08, 3.1, shade(ORANGE, -0.15))
    t.rect(-hw + 0.14, 1.21, hw - 0.14, 3.04, ORANGE)
    louvres(t, -0.6, 1.4, 0.6, 1.95, shade(ORANGE, -0.2), pitch=0.06)
    t.rect(-0.12, 2.05, 0.12, 2.25, CHROME)
    t.circle(0.45, 2.6, 0.09, DARK)
    m.cyl_y(2.6, 0.45, 1.85, 2.05, 0.06, DARK, seg=6)
    t.circle(-0.5, 2.75, 0.06, BLACK)
    for s in (1.6, 2.6):
        sd.rect(s - 0.4, 0.85, s + 0.4, 1.6, ORANGE, outline=shade(ORANGE, -0.3), width=0.02)
    louvres(sd, 1.25, 1.2, 1.95, 1.6, shade(ORANGE, -0.2), pitch=0.06)
    sd.rect(1.15, 0.68, 3.1, 0.75, DARK)
    fr.rect(-hw + 0.08, 0.68, hw - 0.08, 1.85, ORANGE)
    louvres(fr, -0.55, 1.0, 0.55, 1.6, shade(ORANGE, -0.2), pitch=0.06)
    # pump volute, suction / discharge hose coils
    m.cyl_s(3.1, 3.7, 0.0, 1.05, 0.42, WATER_BLUE, seg=10)
    m.cyl_s(3.7, L, 0.0, 1.05, 0.17, SILVER, seg=8)
    m.cyl_y(3.4, 0.0, 1.47, 1.95, 0.15, SILVER, seg=8)
    for x in (-0.55, 0.55):
        m.cyl_y(3.65, x, 0.68, 0.98, 0.3, P, seg=10)
        t.circle(x, 3.65, 0.3, BLACK)
        t.circle(x, 3.65, 0.18, "#333333")
        t.circle(x, 3.65, 0.1, BLACK)
    sd.rect(3.35, 0.68, 3.95, 0.98, BLACK)
    m.axle(2.35, hw, 0.36, width=0.22)
    m.box(2.0, 2.7, -hw, -hw + 0.24, 0.72, 0.8, DARK)
    m.box(2.0, 2.7, hw - 0.24, hw, 0.72, 0.8, DARK)
    r.rect(-hw + 0.12, 0.45, hw - 0.12, 0.68, DARK)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.14), sg * (hw - 0.3)))
        lamp(r, a, 0.5, b, 0.64, TAIL)
    return m


def excavator(i):
    """20-tonne class tracked excavator in transport pose (PC200 class), ~9.4 x 2.8 x 3.1."""
    L = 9.43
    hw = 1.4
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(YELLOW)
    off = 4.85                                     # tracks start
    ts1 = L - 0.05
    for sg in (-1, 1):
        x0, x1 = sorted((sg * hw, sg * (hw - 0.6)))
        m.box(off, ts1, x0, x1, 0.0, 0.92, P, front_inset=0.35, rear_inset=0.35)
        t.rect(x0, off, x1, ts1, "#26282a")
        for s in frange(off + 0.05, ts1, 0.19):
            t.line([(x0 + 0.03, s), (x1 - 0.03, s)], "#3e4144", 0.05)
    sd.rect(off, 0.0, ts1, 0.92, "#26282a")
    for c in (fr, r):
        for sg in (-1, 1):
            a, b = sorted((sg * hw, sg * (hw - 0.6)))
            c.rect(a, 0.0, b, 0.92, "#26282a")
            for y in frange(0.08, 0.9, 0.17):
                c.line([(a + 0.03, y), (b - 0.03, y)], "#3e4144", 0.05)
    for s in frange(off + 0.5, ts1 - 0.3, 0.55):
        sd.circle(s, 0.3, 0.17, "#4a4d50")
        sd.circle(s, 0.3, 0.07, "#6a6e72")
    for s, rad in ((off + 0.45, 0.36), (ts1 - 0.42, 0.38)):             # idler, sprocket
        sd.circle(s, 0.46, rad, "#3a3d40", outline="#55595d", width=0.03)
        sd.circle(s, 0.46, rad * 0.35, "#6a6e72")
    sd.rect(off + 0.3, 0.84, ts1 - 0.3, 0.9, "#3e4144")                 # track top run
    m.box(off + 0.8, ts1 - 0.4, -hw + 0.6, hw - 0.6, 0.45, 1.0, DARK)
    # upper structure: cab front-left, hood, counterweight; slight rear overhang
    us0, us1 = off + 0.55, L
    m.cyl_y(off + 2.0, 0.0, 1.0, 1.15, 0.85, DARK, seg=10)
    m.box(us0, us1, -1.3, 1.3, 1.15, 2.2, P, front=P)
    t.rect(-1.3, us0, 1.3, us1, YELLOW)
    m.box(us0 + 0.05, us0 + 1.75, -1.27, -0.32, 2.2, 3.04, P)            # cab
    t.rect(-1.27, us0 + 0.05, -0.32, us0 + 1.75, "#3a3d40")
    glass_panel(t, [(-1.17, us0 + 0.2), (-0.42, us0 + 0.2), (-0.42, us0 + 1.0),
                    (-1.17, us0 + 1.0)])
    t.rect(-1.27, us0 + 1.0, -0.32, us0 + 1.75, YELLOW, outline=DARK, width=0.02)
    # engine hood louvres, exhaust, handrails, counterweight
    louvres(t, -0.9, us0 + 2.35, 0.95, us0 + 3.2, shade(YELLOW, -0.25), pitch=0.08)
    t.circle(0.8, us0 + 2.1, 0.08, BLACK)
    m.cyl_y(us0 + 2.1, 0.8, 2.2, 2.6, 0.07, BLACK, seg=6)
    t.rect(-1.3, us1 - 0.7, 1.3, us1, shade(YELLOW, -0.08), outline=DARK, width=0.02)
    t.line([(1.2, us0 + 0.3), (1.2, us0 + 2.2)], "#e0e0e0", 0.04)
    sd.rect(us0, 1.15, us1, 2.2, YELLOW)
    sd.rect(us1 - 0.7, 1.15, us1, 2.2, shade(YELLOW, -0.08))
    glass_panel(sd, [(us0 + 0.15, 2.3), (us0 + 1.6, 2.3), (us0 + 1.6, 2.95), (us0 + 0.3, 2.95)])
    sd.rect(us0 + 0.05, 2.2, us0 + 1.75, 3.04, None, outline="#3a3d40", width=0.05)
    handle(sd, us0 + 1.45, 2.45, w=0.1)
    louvres(sd, us0 + 2.4, 1.4, us0 + 3.3, 2.0, shade(YELLOW, -0.25), pitch=0.08)
    sd.rect(us0 + 3.5, 1.3, us1 - 0.8, 2.05, None, outline=shade(YELLOW, -0.3),
            width=0.02)                                                    # side door
    handle(sd, us1 - 0.95, 1.7, w=0.1)
    sd.rect(us1 - 0.7, 1.15, us1, 1.25, "#2a2c2e")                        # counterweight
    sd.line([(us0 + 1.8, 2.2), (us0 + 1.8, 2.45), (us1 - 0.3, 2.45)], ALU, 0.03)  # rail
    glass_panel(fr, [(-1.25, 2.3), (-0.42, 2.3), (-0.42, 2.95), (-1.25, 2.95)])
    # boom (raised from the upper structure), arm folded, bucket on the ground ahead
    bx0, bx1 = -0.22, 0.5
    pts = [(off + 1.0, 1.55), (2.7, 2.72), (0.75, 0.95)]
    for (s0, y0), (s1, y1), w in ((pts[0], pts[1], 0.6), (pts[1], pts[2], 0.42)):
        ds, dy = s1 - s0, y1 - y0
        ln = math.hypot(ds, dy)
        ns, ny = -dy / ln * w / 2, ds / ln * w / 2
        quad = [(s0 + ns, y0 + ny), (s1 + ns, y1 + ny), (s1 - ns, y1 - ny), (s0 - ns, y0 - ny)]
        lo = [(bx0, y, s) for s, y in quad]
        hi = [(bx1, y, s) for s, y in quad]
        m.poly(lo, P, (-1, 0, 0))
        m.poly(hi, P, (1, 0, 0))
        cs = sum(q[0] for q in quad) / 4
        cy = sum(q[1] for q in quad) / 4
        for k in range(4):
            k2 = (k + 1) % 4
            ms = (quad[k][0] + quad[k2][0]) / 2 - cs
            my = (quad[k][1] + quad[k2][1]) / 2 - cy
            m.poly([lo[k], lo[k2], hi[k2], hi[k]], P, (0, my, ms))
        sd.poly(quad, YELLOW)
        sd.line([(s0 + ns * 0.5, y0 + ny * 0.5), (s1 + ns * 0.5, y1 + ny * 0.5)],
                "#1c1d1f", 0.035)                                          # hydraulic hoses
    t.rect(bx0, 0.7, bx1, off + 1.2, YELLOW, outline=shade(YELLOW, -0.4), width=0.02)
    for x in (bx0 + 0.12, bx1 - 0.12):                           # boom cylinders
        t.rect(x - 0.06, 2.6, x + 0.06, off + 0.6, shade(YELLOW, -0.3))
        t.rect(x - 0.035, 2.6, x + 0.035, 3.8, CHROME)
    t.rect(bx0 + 0.15, 1.0, bx1 - 0.15, 2.4, shade(YELLOW, -0.15))
    sd.line([(off + 0.4, 1.7), (2.9, 2.75)], CHROME, 0.1)
    # bucket
    m.box(0.0, 1.1, -0.46, 0.74, 0.0, 0.95, P, front_inset=0.3, rear_inset=0.15)
    t.rect(-0.46, 0.0, 0.74, 1.1, "#3a3d40")
    for x in frange(-0.4, 0.72, 0.22):
        t.rect(x, 0.0, x + 0.1, 0.12, "#6a6d70")
    t.rect(-0.36, 0.3, 0.64, 0.95, "#2a2c2e")
    sd.poly([(0.0, 0.0), (1.05, 0.0), (1.05, 0.95), (0.3, 0.95)], "#3a3d40")
    fr.rect(-0.46, 0.0, 0.74, 0.95, "#3a3d40")
    r.rect(-1.3, 1.15, 1.3, 2.2, shade(YELLOW, -0.08))
    r.rect(-1.3, 1.15, 1.3, 1.25, "#2a2c2e")
    for x in (-0.3, 0.3):                                                  # lifting eyes
        r.circle(x, 2.05, 0.06, "#2a2c2e")
    reflective_tape(r, -1.2, 1.2, 1.32, h=0.06, seg=0.3)
    for sg in (-1, 1):
        lamp(r, sg * 1.0 - 0.12, 1.8, sg * 1.0 + 0.12, 1.95, TAIL)
    return m


def skid_loader(i):
    """Skid-steer loader with bucket (S650 class), ~3.47 x 1.88 x 2.07."""
    L, hw = 3.47, 0.94
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(YELLOW)
    for s in (1.75, 2.85):
        m.axle(s, hw - 0.04, 0.38, width=0.3)
    bw = hw - 0.34
    m.box(1.2, L, -bw, bw, 0.28, 1.2, P)
    m.box(1.45, 2.75, -bw + 0.02, bw - 0.02, 1.2, 2.07, P, side_inset=0.02)    # cab
    t.rect(-bw, 1.2, bw, L, YELLOW)
    t.rect(-bw + 0.02, 1.45, bw - 0.02, 2.75, BLACK)
    glass_panel(t, [(-bw + 0.12, 1.55), (bw - 0.12, 1.55), (bw - 0.12, 2.0), (-bw + 0.12, 2.0)],
                base="#2e3a46")
    louvres(t, -bw + 0.08, 2.85, bw - 0.08, L - 0.12, shade(YELLOW, -0.3), pitch=0.06)
    sd.rect(1.45, 1.2, 2.75, 2.07, BLACK)
    for s in frange(1.6, 2.7, 0.25):
        sd.line([(s, 1.25), (s, 2.0)], "#3a3a3a", 0.03)
    fr.rect(-bw, 1.2, bw, 2.07, BLACK)
    for x in frange(-bw + 0.1, bw, 0.12):
        fr.line([(x, 1.25), (x, 2.0)], "#3a3a3a", 0.02)
    r.rect(-bw, 0.28, bw, 1.2, YELLOW)
    louvres(r, -bw + 0.08, 0.5, bw - 0.08, 1.05, shade(YELLOW, -0.3), pitch=0.06)
    for sg in (-1, 1):
        a, b = sorted((sg * (bw - 0.04), sg * (bw - 0.16)))
        lamp(r, a, 1.08, b, 1.17, TAIL)
    r.rect(-0.18, 0.3, 0.18, 0.42, "#2a2c2e")                             # tow point
    sd.rect(1.2, 0.28, L, 0.4, shade(YELLOW, -0.3))                       # lower frame
    handle(sd, 2.6, 1.5, w=0.08, color="#c8ccd0")                         # grab handle
    # lift arms on both sides, from the rear towers to the bucket
    for sg in (-1, 1):
        x0, x1 = sorted((sg * bw, sg * (bw + 0.14)))
        m.box(0.85, 3.2, x0, x1, 1.0, 1.32, P)
        m.box(0.7, 0.95, x0, x1, 0.25, 1.32, P)
        t.rect(x0, 0.85, x1, 3.2, YELLOW, outline=shade(YELLOW, -0.4), width=0.02)
        m.cyl_s(1.1, 2.5, sg * (bw + 0.07), 0.95, 0.05, CHROME, seg=6)
    sd.rect(0.85, 1.0, 3.2, 1.32, YELLOW)
    sd.rect(0.7, 0.25, 0.95, 1.32, YELLOW)
    # bucket
    m.box(0.0, 0.75, -hw, hw, 0.05, 0.62, P, front_inset=0.35)
    t.rect(-hw, 0.0, hw, 0.75, "#45484c")
    t.rect(-hw + 0.06, 0.06, hw - 0.06, 0.38, "#5a5e62")
    t.rect(-hw, 0.6, hw, 0.75, "#3a3d40")
    sd.poly([(0.0, 0.05), (0.75, 0.05), (0.75, 0.62), (0.35, 0.62)], "#45484c")
    fr.rect(-hw, 0.05, hw, 0.62, "#45484c")
    return m


def dump_truck(i):
    """Three-axle tipper (6x4), white cab, steel body with cab protector, ~8.5 x 2.49 x 3.1."""
    L, hw = 8.5, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.2, hw=hw, floor=1.05, belt=1.95, roof=2.85, color=WHITE,
              lights=[AMBER, AMBER], light_half=0.35)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    BODY = "#b5442a"
    b0, by0, by1 = 2.55, 1.05, 2.65
    m.box(b0, L, -hw, hw, by0, by1, P, front=DARK)
    m.box(b0 - 0.75, b0 + 0.1, -hw + 0.05, hw - 0.05, by1, by1 + 0.25, P, rear=BODY)  # protector
    # looking into the body: rim, inner walls, floor with wear marks, tarp roller
    t.rect(-hw, b0, hw, L, BODY)
    t.rect(-hw + 0.08, b0 + 0.08, hw - 0.08, L - 0.08, shade(BODY, -0.35))
    t.rect(-hw + 0.2, b0 + 0.3, hw - 0.2, L - 0.12, "#6a4a3a")
    for x in frange(-hw + 0.45, hw - 0.3, 0.42):
        t.line([(x, b0 + 0.35), (x, L - 0.15)], "#5a3e30", 0.04)
    t.rect(-hw + 0.05, b0 - 0.75, hw - 0.05, b0 + 0.1, shade(BODY, -0.1), outline=shade(BODY, -0.4),
           width=0.02)
    for s in frange(b0 - 0.6, b0 + 0.1, 0.18):
        t.line([(-hw + 0.15, s), (hw - 0.15, s)], shade(BODY, -0.3), 0.025)
    m.cyl_y(b0 + 0.2, -hw + 0.06, by1, by1 + 0.15, 0.06, DARK, seg=6)
    sd.rect(b0, by0, L, by1, BODY)
    for s in frange(b0 + 0.6, L - 0.2, 0.75):
        sd.rect(s - 0.05, by0, s + 0.05, by1, shade(BODY, -0.2))
    sd.rect(b0, by1 - 0.1, L, by1, shade(BODY, -0.15))
    sd.rect(b0 + 0.05, by0 + 0.02, L - 0.05, by1 - 0.02, None, outline=CHEV_YEL, width=0.05)
    sd.rect(b0 - 0.75, by1, b0 + 0.1, by1 + 0.25, BODY)
    fr.rect(-hw, 2.96, hw, by1 + 0.25, BODY)
    r.rect(-hw, by0, hw, by1, BODY)
    r.rect(-hw + 0.05, by0 + 0.05, hw - 0.05, by1 - 0.05, None, outline=CHEV_YEL, width=0.06)
    for x in (-0.6, 0.0, 0.6):
        r.line([(x, by0 + 0.1), (x, by1 - 0.1)], shade(BODY, -0.25), 0.05)
    tail_lights(m, hw, 0.62, h=0.18)
    sd.rect(0.12, 1.15, 2.25, 1.27, CHEV_YEL)
    rear_bumper(m, L, hw, 0.45, 0.7)
    wheels(m, hw, 0.52, [(1.35, False), (5.85, True), (7.15, True)])
    return m


def mobile_crane(i):
    """25 t rough-terrain crane (GR-250N class), boom stowed forward, cab left, ~11.5 x 2.62 x 3.48."""
    L, hw = 11.5, 1.31
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    CW, STR = "#eef0f2", "#1d5f9e"
    for c in (t, sd, fr, r):
        c.fill(CW)
    c0, c1 = 1.25, 11.35                          # carrier
    m.box(c0, c1, -hw + 0.05, hw - 0.05, 0.75, 1.55, P)
    t.rect(-hw, c0, hw, c1, "#5a5f64")
    tread(t, -hw + 0.05, c0 + 0.85, hw - 0.05, c1 - 0.9, base="#7d8287")
    sd.rect(c0, 0.75, c1, 1.55, CW)
    sd.rect(c0, 1.2, c1, 1.32, STR)
    # outrigger boxes front and rear
    for s in (c0 + 0.45, c1 - 0.5):
        m.box(s - 0.35, s + 0.35, -hw, hw, 0.6, 1.1, P)
        t.rect(-hw, s - 0.35, hw, s + 0.35, "#c8ccd0", outline=DARK, width=0.03)
        for sg in (-1, 1):
            a, b = sorted((sg * hw, sg * (hw - 0.45)))
            chevrons(t, a, s - 0.33, b, s + 0.33, CHEV_RED, WHITE, pitch=0.1)
        sd.rect(s - 0.35, 0.6, s + 0.35, 1.1, "#c8ccd0")
    # turntable, superstructure, counterweight
    tt = 6.4
    m.cyl_y(tt, 0.0, 1.55, 1.75, 1.0, DARK, seg=12)
    m.box(tt - 1.0, c1 - 0.15, -1.1, 1.1, 1.75, 2.55, P, rear=P)
    t.rect(-1.1, tt - 1.0, 1.1, c1 - 0.15, CW, outline=GREY, width=0.03)
    t.rect(-1.1, c1 - 1.3, 1.1, c1 - 0.15, "#d8dbde", outline=GREY, width=0.03)
    louvres(t, 0.35, tt + 0.6, 1.0, tt + 2.2, "#b8bcc0", pitch=0.07)
    sd.rect(tt - 1.0, 1.75, c1 - 0.15, 2.55, CW)
    sd.rect(c1 - 1.3, 1.75, c1 - 0.15, 2.55, "#d8dbde")
    sd.rect(tt - 1.0, 1.85, c1 - 0.15, 1.95, STR)
    r.rect(-1.1, 1.75, 1.1, 2.55, "#d8dbde")
    # operator cab on the left of the boom
    m.box(1.7, 3.4, -hw + 0.02, -0.38, 1.55, 3.0, P, front_inset=0.25, side_inset=0.02)
    t.rect(-hw + 0.02, 1.7, -0.38, 3.4, CW)
    glass_panel(t, [(-hw + 0.08, 1.75), (-0.44, 1.75), (-0.44, 2.15), (-hw + 0.08, 2.15)])
    t.rect(-hw + 0.1, 2.3, -0.46, 3.3, "#dfe2e5", outline=GREY, width=0.02)
    glass_panel(sd, [(1.8, 1.9), (3.25, 1.9), (3.25, 2.85), (2.05, 2.85)])
    glass_panel(fr, [(-hw + 0.08, 1.75), (-0.44, 1.75), (-0.44, 2.85), (-hw + 0.08, 2.85)])
    fr.rect(-hw, 0.75, hw, 1.55, CW)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.1), sg * (hw - 0.4)))
        lamp(fr, a, 1.1, b, 1.3, LAMP)
    # telescopic boom resting forward over the front
    m.box(0.0, c1 - 1.6, -0.05, 0.85, 2.6, 3.4, P, front=P)
    # Boom top in the livery blue with lighter telescopic sections and red / white
    # hazard stripes on the head and heel, so the boom stands out from the white
    # superstructure in the top-down palette icon (design choice).
    BOOM = "#2f6fb5"
    t.rect(-0.05, 0.0, 0.85, c1 - 1.6, shade(BOOM, -0.15), outline="#1a2a40", width=0.04)
    for k, s in enumerate((0.35, 2.6, 5.0, 7.3)):
        t.rect(-0.05 + 0.04 * k, s, 0.85 - 0.04 * k, c1 - 1.6, shade(BOOM, 0.1 * k),
               outline="#1a2a40", width=0.03)
    chevrons(t, -0.05, 0.0, 0.85, 0.7, CHEV_RED, WHITE, pitch=0.12)
    chevrons(t, -0.01, c1 - 2.3, 0.81, c1 - 1.6, CHEV_RED, WHITE, pitch=0.12)
    t.rect(-1.1, c1 - 1.3, 1.1, c1 - 0.15, "#4a4f55", outline=GREY, width=0.03)  # counterweight
    t.rect(0.25, 0.35, 0.55, 0.9, DARK)                  # hook block stowed
    t.rect(0.3, tt - 0.9, 0.5, tt + 0.6, CHROME)         # derrick cylinder
    sd.rect(0.0, 2.6, c1 - 1.6, 3.4, BOOM)
    sd.rect(0.0, 3.25, c1 - 1.6, 3.32, CW)
    for s in (2.6, 5.0, 7.3):
        sd.line([(s, 2.6), (s, 3.4)], "#1a2a40", 0.04)
    sd.rect(0.0, 2.6, 0.35, 3.4, "#3a3d40")
    fr.rect(-0.05, 2.6, 0.85, 3.4, "#3a3d40")
    m.box(tt - 0.3, tt + 0.3, 0.15, 0.55, 1.75, 2.6, CHROME)
    chevrons(r, -hw + 0.05, 0.77, hw - 0.05, 1.53, CHEV_RED, WHITE, pitch=0.14)
    wheels(m, hw, 0.66, [(c0 + 2.2, False), (c0 + 6.1, False)], width=0.5)
    return m


# ---- transport and medical --------------------------------------------------
def bus_details(m: Model, L, hw, *, floor, bumper_top, rear_bumper_top, ws_bottom,
                markers_y=None, display=None):
    """Bus front and rear details: bumpers with plain plates, wipers, rear reflectors,
    amber side markers; `display` = (u0, v0, u1, v1) paints a front destination
    display as a row of amber LED blocks (no text)."""
    fr, r = m.front, m.rear
    fr.rect(-hw + 0.04, floor, hw - 0.04, bumper_top, "#5b6066")
    plate(fr, 0.0, (floor + bumper_top) / 2 + 0.02, 0.4, 0.17)
    for x in (-hw * 0.45, hw * 0.05):                                      # wipers
        fr.line([(x, ws_bottom + 0.05), (x + hw * 0.4, ws_bottom + 0.35)], "#0c0e10", 0.025)
    r.rect(-hw + 0.04, floor, hw - 0.04, rear_bumper_top, "#5b6066")
    plate(r, 0.0, (floor + rear_bumper_top) / 2 + 0.05, 0.4, 0.17)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.12), sg * (hw - 0.3)))
        lamp(r, a, floor + 0.05, b, floor + 0.13, shade(TAIL, 0.08))
    if markers_y is not None:
        side_markers(m, 0.6, L - 0.6, markers_y, pitch=2.0)
    if display:
        u0, v0, u1, v1 = display
        k, u = 0, u0 + 0.05
        while u < u1 - 0.08:
            if k % 7 != 6:
                fr.rect(u, (v0 + v1) / 2 - 0.035, u + 0.05, (v0 + v1) / 2 + 0.035, "#ffb21a")
            u += 0.08
            k += 1


def city_bus(i):
    """12 m low-floor city bus (Taichung electric-bus type livery), ~12.0 x 2.5 x 3.3."""
    L, hw = 12.0, 1.25
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(WHITE)
    lower = [(-hw + 0.12, 0.0), (hw - 0.12, 0.0), (hw, 0.12), (hw, L - 0.1), (hw - 0.1, L),
             (-hw + 0.1, L), (-hw, L - 0.1), (-hw, 0.12)]
    m.loft(lower, 0.3, lower, 2.95, P)
    roof = [(-hw + 0.2, 0.25), (hw - 0.2, 0.25), (hw - 0.06, 0.4), (hw - 0.06, L - 0.15),
            (-hw + 0.06, L - 0.15), (-hw + 0.06, 0.4)]
    m.loft([(-hw + 0.12, 0.0), (hw - 0.12, 0.0), (hw, 0.12), (hw, L - 0.1), (-hw, L - 0.1),
            (-hw, 0.12)], 2.95, roof, 3.08, P, skip=("bottom",))
    # roof: AC unit forward, battery packs, hatches; subtle panel seams
    t.rect(-hw, 0.0, hw, L, "#e6e8ea")
    t.rect(-hw + 0.06, 0.25, hw - 0.06, L - 0.15, "#f4f5f6")
    for s in frange(1.2, L - 0.5, 1.2):
        t.line([(-hw + 0.1, s), (hw - 0.1, s)], "#d4d7da", 0.02)
    # Green roof edges, front cap and rear wedge continuing the side graphics, so the
    # bus reads as a green-trimmed city bus in the top-down palette icon (design choice).
    BG_ = "#3aaa35"
    t.rect(-hw, 0.25, -hw + 0.3, L - 0.15, BG_)
    t.rect(hw - 0.3, 0.25, hw, L - 0.15, BG_)
    t.rect(-hw, 0.0, hw, 1.0, BG_)
    t.poly([(-hw, L - 2.6), (-hw + 0.3, L - 2.6), (hw, L - 0.9), (hw, L), (-hw, L)], BG_)
    glass_panel(t, [(-hw + 0.12, 0.0), (hw - 0.12, 0.0), (hw - 0.2, 0.22), (-hw + 0.2, 0.22)])
    m.box(2.0, 4.6, -0.95, 0.95, 3.08, 3.32, P, front=WHITE, rear=WHITE)
    t.rect(-0.95, 2.0, 0.95, 4.6, "#a9aeb3", outline="#5f656b", width=0.04)
    for s in (2.7, 3.9):
        for x in (-0.48, 0.48):
            t.circle(x, s, 0.33, "#5f656b")
            t.circle(x, s, 0.27, "#3a3f45")
            t.circle(x, s, 0.07, "#a9aeb3")
    sd.rect(2.0, 3.08, 4.6, 3.32, "#c3c7cb")
    m.box(5.6, 10.6, -0.9, 0.9, 3.08, 3.24, P, front=WHITE, rear=WHITE)
    t.rect(-0.9, 5.6, 0.9, 10.6, "#8d9297", outline="#4f555b", width=0.04)
    for s in frange(6.85, 10.6, 1.25):
        t.line([(-0.9, s), (0.9, s)], "#4f555b", 0.04)
    sd.rect(5.6, 3.08, 10.6, 3.24, "#b9bec3")
    for s in (1.3, 5.1, 11.2):
        t.rect(-0.35, s - 0.3, 0.35, s + 0.3, "#c8ccd0", outline="#8d9297", width=0.02)
    # sides: window band with pillars, doors, green graphics, wheel arches
    sd.rect(0, 0.3, L, 0.45, "#5b6066")
    glass_panel(sd, [(0.15, 1.15), (L - 0.15, 1.15), (L - 0.15, 2.65), (0.25, 2.75)])
    for s in frange(2.2, L - 0.4, 1.35):
        sd.rect(s - 0.05, 1.15, s + 0.05, 2.65, "#1a1f25")
    for d0, d1 in ((0.35, 1.45), (5.3, 6.5)):
        sd.rect(d0, 0.32, d1, 2.75, "#1f2a33", outline="#9aa0a6", width=0.03)
        sd.line([((d0 + d1) / 2, 0.35), ((d0 + d1) / 2, 2.7)], "#9aa0a6", 0.03)
    sd.poly([(1.5, 0.45), (3.6, 0.45), (2.4, 1.1), (1.5, 1.1)], "#3aaa35")
    sd.poly([(L - 3.6, 0.45), (L - 0.05, 0.45), (L - 0.05, 1.1), (L - 2.6, 1.1)], "#3aaa35")
    sd.poly([(L - 2.4, 1.1), (L - 0.05, 1.1), (L - 0.05, 2.85), (L - 0.6, 2.85)], "#3aaa35")
    sd.rect(0.15, 2.8, L - 0.15, 2.92, "#3aaa35")
    # front: large windscreen, destination display, lamps
    glass_panel(fr, [(-hw + 0.1, 1.0), (hw - 0.1, 1.0), (hw - 0.1, 2.55), (-hw + 0.1, 2.55)])
    fr.rect(-hw + 0.25, 2.6, hw - 0.25, 2.9, "#151515")
    fr.rect(-hw + 0.35, 2.66, hw - 0.35, 2.84, "#3a2a10")
    fr.poly([(-hw, 0.3), (-0.2, 0.3), (-hw, 0.95)], "#3aaa35")
    fr.poly([(hw, 0.3), (0.2, 0.3), (hw, 0.95)], "#3aaa35")
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.4)))
        lamp(fr, a, 0.5, b, 0.68, LAMP)
    fr.rect(-hw, 0.3, hw, 0.42, "#5b6066")
    bus_details(m, L, hw, floor=0.3, bumper_top=0.48, rear_bumper_top=0.52, ws_bottom=1.0,
                markers_y=0.5, display=(-hw + 0.35, 2.66, hw - 0.35, 2.84))
    for d0, d1 in ((0.35, 1.45), (5.3, 6.5)):                             # door glass
        for a, b in ((d0 + 0.08, (d0 + d1) / 2 - 0.05), ((d0 + d1) / 2 + 0.05, d1 - 0.08)):
            glass_panel(sd, [(a, 1.2), (b, 1.2), (b, 2.6), (a, 2.6)])
            glass_panel(sd, [(a, 0.5), (b, 0.5), (b, 1.05), (a, 1.05)])
    glass_panel(r, [(-hw + 0.2, 2.0), (hw - 0.2, 2.0), (hw - 0.2, 2.7), (-hw + 0.2, 2.7)])
    louvres(r, -hw + 0.2, 0.55, hw - 0.2, 1.5, "#c8ccd0", pitch=0.08)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.06), sg * (hw - 0.22)))
        lamp(r, a, 0.6, b, 1.6, TAIL)
    mirrors(m, 0.0, hw, 2.0, out=0.18, h=0.35, arm_y=2.6)
    wheels(m, hw, 0.5, [(2.65, False), (8.6, True)], width=0.3)
    return m


def ambulance(i):
    """Hospital / private ambulance: white high-roof van with red belt-line stripe, ~5.9 x 2.0 x 2.6."""
    L, hw = 5.9, 1.0

    def livery(m):
        m.side.rect(0.1, 0.78, L - 0.05, 0.95, CHEV_RED)
        m.side.rect(0.1, 2.0, L - 0.05, 2.08, CHEV_RED)
        m.rear.rect(-hw, 0.78, hw, 0.95, CHEV_RED)
        m.front.rect(-hw, 0.78, hw, 0.84, CHEV_RED)

    def roof_livery(m):
        # Red roof-edge stripes continuing the upper side stripe, plus a red band
        # across the roof between the vent hatch and the air conditioner (design
        # choice for the top-down palette icon; no cross symbol).
        t, e = m.top, hw - 0.07
        for sg in (-1, 1):
            a, b = sorted((sg * e, sg * (e - 0.2)))
            t.rect(a, 1.75, b, L - 0.12, CHEV_RED)
        t.rect(-e, 3.02, e, 3.36, CHEV_RED)
        t.rect(-e, L - 0.5, e, L - 0.12, CHEV_RED)

    return _ambulance(i, L, hw, 2.48, livery, roof_livery)


# ---- second batch: helpers ---------------------------------------------------
def diag_stripes(c, u0, v0, u1, v1, c1, c2, pitch=0.2):
    """45-degree diagonal stripes of c1 on c2 filling the rectangle."""
    c.rect(u0, v0, u1, v1, c2)
    h = v1 - v0
    u = u0 - h - 2 * pitch
    k = 0
    while u < u1 + pitch:
        if k % 2 == 0:
            band = [(u, v0), (u + pitch, v0), (u + pitch + h, v1), (u + h, v1)]
            cp = _clip(band, u0, v0, u1, v1)
            if len(cp) >= 3:
                c.poly(cp, c1)
        u += pitch
        k += 1


def dish_plan(c, x, s, r):
    """Satellite dish stowed face up, seen from above: shaded bowl, feed and three struts."""
    for f, col in ((1.0, "#7d8287"), (0.92, "#c3c8cd"), (0.72, "#d6dade"), (0.45, "#e6e9ec")):
        c.circle(x, s, r * f, col)
    fs = s + r * 0.15
    for a in (-math.pi / 2, math.pi / 6, 5 * math.pi / 6):
        c.line([(x + r * 0.9 * math.cos(a), s + r * 0.9 * math.sin(a)), (x, fs)], "#3a3d40",
               max(0.025, r * 0.05))
    c.circle(x, fs, r * 0.12, "#2a2a2a")


def bar_plan(m: Model, x0, s0, x1, s1, w, y0, y1, color=P):
    """Straight bar of width w between two plan points (arms at any angle)."""
    ln = math.hypot(x1 - x0, s1 - s0)
    nx, ns = -(s1 - s0) / ln * w / 2, (x1 - x0) / ln * w / 2
    pts = [(x0 + nx, s0 + ns), (x1 + nx, s1 + ns), (x1 - nx, s1 - ns), (x0 - nx, s0 - ns)]
    m.loft(pts, y0, pts, y1, color)
    return pts


def _coach(m: Model, L, hw, *, floor, top, roof):
    """Box coach body with a slightly inset roof cap (police bus, command post)."""
    lower = [(-hw + 0.12, 0.0), (hw - 0.12, 0.0), (hw, 0.12), (hw, L - 0.1), (hw - 0.1, L),
             (-hw + 0.1, L), (-hw, L - 0.1), (-hw, 0.12)]
    m.loft(lower, floor, lower, top, P)
    cap = [(-hw + 0.2, 0.25), (hw - 0.2, 0.25), (hw - 0.06, 0.4), (hw - 0.06, L - 0.15),
           (-hw + 0.06, L - 0.15), (-hw + 0.06, 0.4)]
    m.loft([(-hw + 0.12, 0.0), (hw - 0.12, 0.0), (hw, 0.12), (hw, L - 0.1), (-hw, L - 0.1),
            (-hw, 0.12)], top, cap, roof, P, skip=("bottom",))


# ---- second batch: fire ------------------------------------------------------
def fire_hazmat(i):
    """Hazmat response unit: box body, roof decon tent pack, air cylinders, awnings, ~8.8 x 2.49 x 3.45."""
    L, hw = 8.8, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    cab = truck_cab(m, length=2.35, hw=hw, floor=1.0, belt=1.9, roof=2.9, color=RED,
                    crew=True, lights=FIRE_BAR)
    b0, by0, by1 = 2.5, 0.75, 3.15
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    fr.rect(-hw, 3.01, hw, by1, RED)
    # roof: hazard band behind the cab, awning cases on both edges, decon tent pack,
    # spare air cylinders, detector mast at the rear
    t.rect(-hw, b0, hw, L, shade(RED, -0.06))
    diag_stripes(t, -hw + 0.24, b0 + 0.08, hw - 0.24, b0 + 0.5, BLACK, YELLOW, pitch=0.16)
    for sg in (-1, 1):
        x = sg * (hw - 0.12)
        m.cyl_s(b0 + 0.1, L - 0.1, x, by1 + 0.1, 0.1, P, seg=8)
        t.rect(x - 0.1, b0 + 0.1, x + 0.1, L - 0.1, "#8d9297", outline="#5f656b", width=0.02)
        t.line([(x, b0 + 0.15), (x, L - 0.15)], "#b4b9be", 0.04)
    sd.rect(b0 + 0.1, by1, L - 0.1, by1 + 0.2, "#8d9297")
    m.box(b0 + 0.7, b0 + 2.3, -0.85, 0.85, by1, by1 + 0.38, P, front=YELLOW, rear=YELLOW)
    t.rect(-0.85, b0 + 0.7, 0.85, b0 + 2.3, YELLOW, outline=shade(YELLOW, -0.4), width=0.03)
    for s in (b0 + 1.2, b0 + 1.8):
        t.line([(-0.8, s), (0.8, s)], shade(YELLOW, -0.3), 0.03)
    sd.rect(b0 + 0.7, by1, b0 + 2.3, by1 + 0.38, YELLOW)
    for x in (-0.6, -0.2, 0.2, 0.6):
        m.cyl_s(b0 + 2.6, b0 + 4.3, x, by1 + 0.17, 0.17, P, seg=8)
        t.rect(x - 0.17, b0 + 2.6, x + 0.17, b0 + 4.3, WHITE)
        t.rect(x - 0.07, b0 + 2.65, x + 0.07, b0 + 4.25, shade(WHITE, -0.12))
        t.rect(x - 0.17, b0 + 4.15, x + 0.17, b0 + 4.3, "#2a2a2a")
    t.rect(-0.8, b0 + 3.2, 0.8, b0 + 3.32, DARK)                 # cylinder strap
    sd.rect(b0 + 2.6, by1, b0 + 4.3, by1 + 0.34, WHITE)
    m.box(L - 1.5, L - 0.5, -0.7, 0.7, by1, by1 + 0.3, P, front=ALU, rear=ALU)
    t.rect(-0.7, L - 1.5, 0.7, L - 0.5, ALU, outline=shade(ALU, -0.4), width=0.03)
    m.cyl_y(L - 1.0, 0.0, by1 + 0.3, by1 + 0.5, 0.05, DARK, seg=6)         # detector mast
    m.box(L - 1.12, L - 0.88, -0.12, 0.12, by1 + 0.5, by1 + 0.6, WHITE)
    t.rect(-0.12, L - 1.12, 0.12, L - 0.88, WHITE, outline=DARK, width=0.02)
    sd.rect(L - 1.5, by1, L - 0.5, by1 + 0.3, ALU)
    for a, b in ((2.65, 4.4), (4.55, 6.3), (6.45, 8.6)):
        shutter(sd, a, 1.2, b, 3.0)
    taichung_livery(m, (0.2, L - 0.05, 1.62, 1.92), (6.45, 8.6, 3.0, 6.95, 8.05), gap=0.12)
    strobes(m, (2.7, 5.6, 8.6), 3.05)
    _fire_rear(m, hw, by0, by1, shutter_top=3.0)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.52, [(1.35, False), (5.75, True)])
    cab_number(m, cab, FIRE_NO, WHITE)
    return m


def fire_lighting(i):
    """Lighting unit: generator body, floodlight mast stowed forward, lamp array over the cab, ~7.8 x 2.45 x 3.3."""
    L, hw = 7.8, 1.22
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.35, hw=hw, floor=1.0, belt=1.88, roof=2.85, color=RED, crew=True,
              lights=FIRE_BAR)
    b0, by0, by1 = 2.55, 0.75, 2.85
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    # roof: dark deck, generator grille and exhaust at the rear, mast pivot, mast tube
    t.rect(-hw + 0.06, b0 + 0.06, hw - 0.06, L - 0.06, "#4a4d51")
    louvres(t, -0.95, L - 1.75, 0.95, L - 0.25, "#8d9297", pitch=0.07, vertical=True)
    m.cyl_y(L - 1.0, hw - 0.3, by1, by1 + 0.4, 0.08, DARK, seg=6, top=BLACK)
    t.circle(hw - 0.3, L - 1.0, 0.09, BLACK)
    m.box(L - 2.45, L - 1.95, -0.4, 0.4, by1, by1 + 0.32, P, front=DARK, rear=DARK)
    t.rect(-0.4, L - 2.45, 0.4, L - 1.95, "#2b2d30", outline=GREY, width=0.02)
    ms0, ms1 = 1.55, L - 2.1
    m.box(ms0, ms1, -0.14, 0.14, by1 + 0.12, by1 + 0.4, P, front=GREY, rear=GREY)
    t.rect(-0.14, ms0, 0.14, ms1, SILVER, outline=GREY, width=0.02)
    for s in (b0 + 0.3, 3.9, 4.6):
        t.rect(-0.14, s, 0.14, s + 0.07, GREY)
    m.box(b0 + 0.05, b0 + 0.25, -0.3, 0.3, by1, by1 + 0.12, DARK)          # mast rest
    m.box(1.45, 1.65, -0.3, 0.3, 2.85, 3.0, DARK)                         # rest on the cab
    sd.rect(ms0, by1 + 0.12, ms1, by1 + 0.4, SILVER)
    sd.rect(L - 2.45, by1, L - 1.95, by1 + 0.32, "#2b2d30")
    # lamp head: 2 x 4 floodlights on a frame resting over the cab, light bar ahead of it
    lh0, lh1 = 0.72, 1.62
    m.box(lh0, lh1, -1.05, 1.05, 3.0, 3.28, P, rear=DARK)
    t.rect(-1.05, lh0, 1.05, lh1, DARK)
    for s in (lh0 + 0.06, lh0 + 0.47):
        for k in range(4):
            x = -1.0 + k * 0.5
            lamp(t, x + 0.03, s, x + 0.47, s + 0.37, LAMP)
            t.rect(x + 0.16, s + 0.12, x + 0.34, s + 0.25, "#fff6c8")
    sd.rect(lh0, 3.0, lh1, 3.28, DARK)
    fr.rect(-1.05, 3.0, 1.05, 3.28, DARK)
    for k in range(4):
        fr.rect(-1.0 + k * 0.5 + 0.05, 3.04, -1.0 + k * 0.5 + 0.45, 3.24, "#c8ccd0")
    # sides: generator louvres, lockers, small side floodlights
    louvres(sd, L - 2.0, 1.3, L - 0.25, 2.6, shade(RED, -0.15), pitch=0.08)
    for a, b in ((2.7, 4.1), (4.25, 5.65)):
        shutter(sd, a, 1.2, b, 2.65)
    for s in (2.9, 5.4):
        lamp(sd, s - 0.18, 2.68, s + 0.18, 2.82, LAMP)
    # rear diagonals over the generator louvres (the rearmost bay)
    taichung_livery(m, (0.2, L - 0.05, 1.55, 1.85), (L - 2.0, L - 0.25, 2.6, 6.55, 7.15))
    strobes(m, (2.7, 7.6), 2.7)
    _fire_rear(m, hw, by0, by1, shutter_top=2.65)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.52, [(1.35, False), (5.45, True)])
    # Lamp head and mast cover the cab: number on a dark panel over the generator
    # grille, left of the exhaust stack.
    roof_number(m, FIRE_NO, -0.1, 6.8, 0.9, WHITE, panel="#2b2d30", pad=0.06)
    return m


def fire_support(i):
    """Logistics / crew rehab unit (後勤照護車) on an Isuzu Elf-class wide cab, Taichung 2025
    delivery: box body with serving hatch, side door and a retracted awning on the left
    top edge, 7.64 x 2.35 x 2.98 (handover signboard)."""
    L, hw, chw = 7.64, 1.175, 1.0
    m = Model(i, L)
    chassis(m, 0.35, L - 0.3, chw, 0.4, 0.72)
    floor, belt, roof = 0.78, 1.56, 2.32
    cab = truck_cab(m, length=1.85, hw=chw, floor=floor, belt=belt, roof=roof, color=RED,
                    lights=FIRE_BAR[:4], slope=0.2, chamfer=0.12)
    b0, by0, by1 = 2.05, 0.92, 2.82
    m.box(b0, L, -hw, hw, by0, by1, P)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    t.rect(-hw, b0, hw, L, RED)
    sd.rect(b0, by0, L, by1, RED)
    r.rect(-hw, by0, hw, by1, RED)
    # box front: only the parts beside and above the (narrower, lower) cab show
    fr.rect(-hw, roof + 0.11, hw, by1, RED)
    fr.rect(-hw, by0, -chw, roof + 0.11, RED)
    fr.rect(chw, by0, hw, roof + 0.11, RED)
    # under-body lockers and step
    for a, b in ((b0 + 0.35, 4.75), (5.85, L - 0.7)):
        m.box(a, b, -hw + 0.1, hw - 0.1, 0.5, by0, P, front=DARK, rear=DARK)
        sd.rect(a, 0.5, b, by0, shade(RED, -0.1))
        sd.rect(a + 0.08, 0.55, b - 0.08, by0 - 0.04, None, outline=shade(RED, -0.45),
                width=0.02)
    # roof: panel seams, awning case on the left top edge, corner floodlights, number
    for s in frange(b0 + 1.1, L - 0.3, 1.1):
        t.line([(-hw + 0.05, s), (hw - 0.05, s)], shade(RED, -0.12), 0.03)
    m.cyl_s(b0 + 0.25, L - 0.2, -hw + 0.08, by1 + 0.075, 0.075, "#2b2d30", seg=8, cap=DARK)
    t.rect(-hw, b0 + 0.25, -hw + 0.16, L - 0.2, "#2b2d30")
    for x0 in (-hw + 0.25, hw - 0.45):
        m.box(b0 + 0.08, b0 + 0.3, x0, x0 + 0.2, by1, by1 + 0.15, P, rear=DARK)
        lamp(t, x0, b0 + 0.08, x0 + 0.2, b0 + 0.3, LAMP)
        lamp(fr, x0, by1, x0 + 0.2, by1 + 0.15, LAMP)
    t.rect(-hw + 0.1, b0, hw - 0.1, b0 + 0.06, FIRE_LIGHT)
    # sides: emblem disc, side door, serving hatch, hatched band, rear diagonals
    sd.circle(b0 + 0.6, 2.3, 0.3, "#c99a1c")
    sd.circle(b0 + 0.6, 2.3, 0.22, "#e9bf3a")
    sd.circle(b0 + 0.6, 2.42, 0.07, "#1f4fa0")
    dr0, dr1 = 3.15, 4.0
    sd.rect(dr0, by0 + 0.05, dr1, by1 - 0.12, None, outline=shade(RED, -0.45), width=0.025)
    sd.rect(dr1 - 0.15, 1.75, dr1 - 0.08, 1.95, ALU)
    hs0, hs1 = 4.15, 5.75
    sd.rect(hs0, 1.75, hs1, 2.62, None, outline=shade(RED, -0.45), width=0.025)
    sd.line([(hs0 + 0.05, 2.55), (hs1 - 0.05, 2.55)], shade(RED, -0.3), 0.02)
    fluo_band(m, 0.15, L - 0.3, 1.3, 1.56, pitch=0.15)
    clip = (5.85, by0 + 0.05, L - 0.04, by1 - 0.1)
    sd.rect(clip[0], 1.3, L - 0.04, by1 - 0.1, RED)                   # band ends at the diagonals
    slash_bands(sd, 5.9, by0 + 0.05, L - 0.85, by1 - 0.1, 0.22, 0.14, 2, FLUO, clip)
    strobes(m, (b0 + 0.25, 4.9, L - 0.25), by1 - 0.2)
    # rear: roller door outline, chevrons, lights
    r.rect(-hw + 0.15, by0 + 0.85, hw - 0.15, by1 - 0.1, None, outline=shade(RED, -0.45),
           width=0.025)
    chevrons(r, -hw + 0.02, by0 + 0.02, hw - 0.02, by0 + 0.55)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.04), sg * (hw - 0.14)))
        diag_stripes(r, a, by0 + 0.65, b, by1 - 0.1, FLUO, RED, pitch=0.12)
    tail_lights(m, hw - 0.14, by0 + 0.6, h=0.2)
    rear_bumper(m, L, hw - 0.1, 0.4, 0.6)
    wheels(m, chw, 0.39, [(1.1, False), (5.3, True)], width=0.22)
    # Box roof is the largest free top surface (the cab roof sits lower, under its bar).
    roof_number(m, FIRE_NO, 0.15, (b0 + L) / 2 + 0.3, 1.0, WHITE)
    return m


# ---- second batch: police ----------------------------------------------------
def police_bus(i):
    """Large police personnel carrier (coach body), blue front and rear, window grilles, ~11.0 x 2.5 x 3.45."""
    L, hw = 11.0, 1.25
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(WHITE)
    floor, top, roof = 0.35, 3.05, 3.18
    _coach(m, L, hw, floor=floor, top=top, roof=roof)
    # plan: blue front and rear caps, light bar, air conditioner, hatches
    t.rect(-hw, 0.0, hw, 1.35, BLUE)
    t.rect(-hw, L - 1.0, hw, L, BLUE)
    # Blue roof with a white centre stripe (design choice for the top-down palette
    # icon, in the police blue / white of the side livery).
    t.rect(-hw, 1.35, hw, L - 1.0, BLUE)
    t.rect(-0.38, 0.0, 0.38, L, "#f4f5f6")
    for s in frange(2.6, L - 1.2, 1.25):
        t.line([(-hw + 0.1, s), (hw - 0.1, s)], shade(BLUE, -0.15), 0.02)
    glass_panel(t, [(-hw + 0.12, 0.0), (hw - 0.12, 0.0), (hw - 0.2, 0.22), (-hw + 0.2, 0.22)])
    light_bar(m, 0.6, roof, 0.95, POLICE_BAR, depth=0.3, h=0.12)
    m.box(4.0, 6.4, -0.9, 0.9, roof, roof + 0.25, P, front=WHITE, rear=WHITE)
    t.rect(-0.9, 4.0, 0.9, 6.4, "#a9aeb3", outline="#5f656b", width=0.04)
    for s in (4.6, 5.8):
        for x in (-0.45, 0.45):
            t.circle(x, s, 0.3, "#5f656b")
            t.circle(x, s, 0.24, "#3a3f45")
    sd.rect(4.0, roof, 6.4, roof + 0.25, "#c3c7cb")
    for s in (2.6, 8.2, 9.4):
        t.rect(-0.35, s - 0.3, 0.35, s + 0.3, "#c8ccd0", outline="#8d9297", width=0.02)
    # sides: blue skirt and stripe, window band covered by grilles, front door
    sd.rect(0, floor, L, 1.2, BLUE)
    sd.rect(0, 2.82, L, 2.95, BLUE)
    glass_panel(sd, [(0.2, 1.35), (L - 0.2, 1.35), (L - 0.2, 2.65), (0.3, 2.72)])
    for s in frange(0.25, L - 0.2, 0.09):
        sd.line([(s, 1.35), (s, 2.7)], "#9aa0a6", 0.014)
    for y in frange(1.42, 2.7, 0.18):
        sd.line([(0.2, y), (L - 0.2, y)], "#9aa0a6", 0.014)
    for s in frange(1.6, L - 0.4, 1.4):
        sd.rect(s - 0.05, 1.35, s + 0.05, 2.7, "#1a1f25")
    sd.rect(0.35, floor, 1.25, 2.75, "#1f2a33", outline="#9aa0a6", width=0.03)
    sd.rect(0.12, 1.22, L - 0.12, 1.3, WHITE)
    # front: windscreen with grille, blue lower face, lamps
    fr.rect(-hw, floor, hw, 1.0, BLUE)
    glass_panel(fr, [(-hw + 0.1, 1.05), (hw - 0.1, 1.05), (hw - 0.1, 2.6), (-hw + 0.1, 2.6)])
    for x in frange(-hw + 0.15, hw - 0.1, 0.12):
        fr.line([(x, 1.08), (x, 2.57)], "#8a9096", 0.016)
    fr.rect(-hw + 0.25, 2.66, hw - 0.25, 2.92, "#151515")
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.4)))
        lamp(fr, a, 0.55, b, 0.72, LAMP)
    fr.rect(-hw, floor, hw, 0.47, "#5b6066")
    r.rect(-hw, floor, hw, 1.2, BLUE)
    bus_details(m, L, hw, floor=floor, bumper_top=0.52, rear_bumper_top=0.55, ws_bottom=1.05,
                markers_y=0.45)
    sd.rect(0.45, floor + 0.1, 1.15, 1.15, None, outline="#9aa0a6", width=0.02)  # door glass
    glass_panel(sd, [(0.5, 1.4), (1.1, 1.4), (1.1, 2.6), (0.5, 2.6)])
    glass_panel(r, [(-hw + 0.25, 2.0), (hw - 0.25, 2.0), (hw - 0.25, 2.7), (-hw + 0.25, 2.7)])
    for x in frange(-hw + 0.3, hw - 0.2, 0.12):
        r.line([(x, 2.02), (x, 2.68)], "#8a9096", 0.016)
    louvres(r, -hw + 0.25, 1.25, hw - 0.25, 1.85, "#c8ccd0", pitch=0.08)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.06), sg * (hw - 0.22)))
        lamp(r, a, 0.6, b, 1.6, TAIL)
    mirrors(m, 0.0, hw, 2.0, out=0.18, h=0.35, arm_y=2.6)
    wheels(m, hw, 0.5, [(2.5, False), (8.2, True)], width=0.3)
    # Blue panel interrupting the white centre stripe, ahead of the air conditioner
    # (covers the front painted roof hatch).
    roof_number(m, POLICE_NO, 0.0, 2.45, 1.15, WHITE, panel=BLUE)
    return m


def police_tow_truck(i):
    """Police tow truck: light cab-over truck (Isuzu Elf class) with an integrated
    hydraulic wheel-lift folded up at the tail, ~5.3 x 1.86 x 2.3."""
    L, hw = 5.3, 0.93
    m = Model(i, L)
    chassis(m, 0.3, L - 0.5, hw, 0.38, 0.7)
    cab = truck_cab(m, length=1.75, hw=hw, floor=0.62, belt=1.42, roof=2.15, color=WHITE,
                    lights=POLICE_BAR, slope=0.2, chamfer=0.12)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    b0, b1 = 1.95, L - 0.5
    # short deck: grey tread plate, white side lockers, dark headboard behind the cab
    m.box(b0, b1, -hw, hw, 0.7, 1.0, P, front=DARK)
    t.rect(-hw, b0, hw, b1, "#55595d")
    tread(t, -0.5, b0 + 1.25, 0.5, b1 - 0.05, base="#7d8287")
    sd.rect(b0, 0.7, b1, 1.0, WHITE)
    sd.rect(b0, 0.78, b1, 0.88, BLUE)
    for sg in (-1, 1):
        a, b = sorted((sg * hw, sg * (hw - 0.38)))
        m.box(b0 + 0.1, b0 + 1.15, a, b, 1.0, 1.45, P, front=WHITE, rear=WHITE)
        t.rect(a, b0 + 0.1, b, b0 + 1.15, WHITE, outline=GREY, width=0.025)
        t.rect(a, b0 + 0.55, b, b0 + 0.7, BLUE)
    sd.rect(b0 + 0.1, 1.0, b0 + 1.15, 1.45, WHITE, outline=GREY, width=0.02)
    sd.rect(b0 + 0.1, 1.17, b0 + 1.15, 1.27, BLUE)
    m.box(b0, b0 + 0.1, -hw + 0.05, hw - 0.05, 1.0, 1.95, DARK)
    # wheel-lift folded up behind the deck: upright frame, cross bar on top with the
    # yellow wheel forks folded in, hydraulic ram along the deck
    m.box(b1, L - 0.12, -0.42, 0.42, 0.35, 1.55, P, front=DARK, rear=DARK)
    t.rect(-0.42, b1, 0.42, L - 0.12, DARK, outline=GREY, width=0.02)
    m.box(b1 + 0.05, L, -0.88, 0.88, 1.55, 1.72, P)
    t.rect(-0.88, b1 + 0.05, 0.88, L, "#2b2d30")
    for sg in (-1, 1):
        a, b = sorted((sg * 0.45, sg * 0.88))
        t.rect(a, b1 + 0.08, b, L - 0.03, YELLOW, outline=DARK, width=0.02)
    m.cyl_s(b1 - 0.9, b1 + 0.05, 0.0, 1.12, 0.06, CHROME, seg=6)
    sd.rect(b1, 0.35, L - 0.12, 1.55, DARK)
    sd.rect(b1 + 0.05, 1.55, L, 1.72, YELLOW)
    r.rect(-0.42, 0.35, 0.42, 1.55, DARK)
    r.rect(-0.88, 1.55, 0.88, 1.72, YELLOW)
    r.rect(-hw, 0.7, hw, 1.0, WHITE)
    chevrons(r, -hw + 0.03, 0.72, -0.45, 0.98, CHEV_RED, WHITE, pitch=0.1)
    chevrons(r, 0.45, 0.72, hw - 0.03, 0.98, CHEV_RED, WHITE, pitch=0.1)
    tail_lights(m, hw, 1.0, h=0.14, w=0.13)
    plate(r, 0.0, 0.85, 0.3, 0.14)
    stripe(m, 0.12, 1.85, 0.86, 1.0, BLUE)
    wheels(m, hw, 0.35, [(1.0, False), (3.55, True)], width=0.2)
    cab_number(m, cab, POLICE_NO, BLUE)
    return m


def civilian_tow_truck(i):
    """Private light-truck wrecker (boom and rear wheel-lift), yellow, ~6.9 x 1.95 x 2.6."""
    L, hw = 6.9, 0.97
    m = Model(i, L)
    chassis(m, 0.3, 6.3, hw, 0.38, 0.72)
    truck_cab(m, length=1.85, hw=hw, floor=0.62, belt=1.45, roof=2.2, color=YELLOW,
              lights=[AMBER, "#ffd060", AMBER, AMBER, "#ffd060", AMBER], slope=0.2,
              chamfer=0.12)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    b0, b1 = 2.05, 6.0
    m.box(b0, b1, -hw, hw, 0.72, 1.05, P, front=DARK)
    t.rect(-hw, b0, hw, b1, "#3d4044")
    tread(t, -0.55, b0 + 2.0, 0.55, b1 - 0.08, base="#7d8287")
    sd.rect(b0, 0.72, b1, 1.05, YELLOW)
    # tool boxes either side and a headboard behind the cab
    for sg in (-1, 1):
        a, b = sorted((sg * hw, sg * (hw - 0.42)))
        m.box(b0 + 0.1, b0 + 1.9, a, b, 1.05, 1.6, P, front=YELLOW, rear=YELLOW)
        t.rect(a, b0 + 0.1, b, b0 + 1.9, YELLOW, outline=DARK, width=0.025)
        t.line([(a + 0.05, b0 + 1.0), (b - 0.05, b0 + 1.0)], DARK, 0.02)
    m.box(b0, b0 + 0.1, -hw + 0.05, hw - 0.05, 1.05, 2.15, DARK)
    for s0, s1 in ((b0 + 0.1, b0 + 1.0), (b0 + 1.0, b0 + 1.9)):
        sd.rect(s0, 1.05, s1, 1.6, YELLOW, outline=DARK, width=0.02)
    # boom: dark tower behind the toolboxes, black / yellow hazard-striped boom running
    # back past the dark deck, hook block
    m.box(b0 + 1.95, b0 + 2.4, -0.38, 0.38, 1.05, 2.05, P, front=DARK, rear=DARK)
    t.rect(-0.38, b0 + 1.95, 0.38, b0 + 2.4, "#3d4044", outline=BLACK, width=0.02)
    m.box(b0 + 2.0, L - 0.55, -0.15, 0.15, 2.05, 2.35, P, front=YELLOW, rear=YELLOW)
    diag_stripes(t, -0.15, b0 + 2.0, 0.15, L - 0.55, BLACK, YELLOW, pitch=0.18)
    t.rect(-0.1, L - 0.75, 0.1, L - 0.55, DARK)
    m.box(L - 0.72, L - 0.58, -0.06, 0.06, 1.35, 2.05, DARK)                # cable and hook
    sd.rect(b0 + 1.95, 1.05, b0 + 2.4, 2.05, "#3d4044")
    diag_stripes(sd, b0 + 2.0, 2.05, L - 0.55, 2.35, BLACK, YELLOW, pitch=0.18)
    sd.rect(L - 0.72, 1.35, L - 0.58, 2.05, DARK)
    m.cyl_s(b0 + 2.3, b0 + 3.5, 0.0, 1.9, 0.07, CHROME, seg=6)             # lift ram
    # wheel-lift: beam from under the deck, red / white striped cross bar and yellow
    # forks at the tail
    m.box(b1 - 0.3, L - 0.32, -0.14, 0.14, 0.3, 0.46, DARK)
    m.box(L - 0.32, L, -0.95, 0.95, 0.2, 0.4, P)
    diag_stripes(t, -0.95, L - 0.32, 0.95, L, CHEV_RED, WHITE, pitch=0.14)
    for sg in (-1, 1):
        a, b = sorted((sg * 0.5, sg * 0.95))
        m.box(L - 0.62, L - 0.32, a, b, 0.2, 0.36, P)
        t.rect(a, L - 0.62, b, L - 0.0, YELLOW, outline=DARK, width=0.02)
    t.rect(-0.14, b1, 0.14, L - 0.32, DARK)
    sd.rect(L - 0.62, 0.2, L, 0.4, YELLOW)
    r.rect(-0.95, 0.2, 0.95, 0.4, YELLOW)
    r.rect(-hw, 0.72, hw, 1.05, WHITE)
    chevrons(r, -hw + 0.03, 0.74, hw - 0.03, 1.03, CHEV_RED, WHITE, pitch=0.1)
    r.rect(-0.38, 1.05, 0.38, 2.35, YELLOW)
    tail_lights(m, hw, 1.06, h=0.16, w=0.14)
    plate(r, 0.0, 0.88, 0.3, 0.14)
    sd.rect(0.12, 0.88, 1.95, 1.02, DARK)
    sd.rect(b0, 0.8, b1, 0.92, DARK)
    wheels(m, hw, 0.37, [(1.05, False), (4.55, True)], width=0.21)
    return m


# ---- second batch: sanitation ------------------------------------------------
def street_sweeper(i):
    """Truck-mounted road sweeper: water tank, hopper, gutter brooms either side, ~7.4 x 3.3 (brooms) x 2.95."""
    L, hw = 7.4, 1.2
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    chassis(m, 0.4, L - 0.3, hw)
    # gutter brooms behind the cab; painted first so the body plan paint covers their
    # hidden inner part
    bs = 2.62
    for sg in (-1, 1):
        x = sg * 1.26
        m.cyl_y(bs, x, 0.0, 0.14, 0.42, P, seg=14)
        m.cyl_y(bs, x, 0.14, 0.38, 0.12, DARK, seg=8)
        t.circle(x, bs, 0.42, "#2a2a2a")
        for k in range(12):
            a = k * math.pi / 6
            t.line([(x + 0.16 * math.cos(a), bs + 0.16 * math.sin(a)),
                    (x + 0.4 * math.cos(a), bs + 0.4 * math.sin(a))], "#4a4d50", 0.03)
        t.circle(x, bs, 0.14, ORANGE)
        a, b = sorted((sg * (hw - 0.4), x))
        m.box(bs - 0.06, bs + 0.06, a, b, 0.3, 0.38, DARK)
    sd.rect(bs - 0.42, 0.0, bs + 0.42, 0.14, "#2a2a2a")
    sd.rect(bs - 0.12, 0.14, bs + 0.12, 0.38, DARK)
    m.box(bs - 0.5, bs + 1.6, -0.55, 0.55, 0.12, 0.42, DARK)               # main broom box
    truck_cab(m, length=1.95, hw=hw, floor=0.95, belt=1.78, roof=2.55, color=WHITE,
              lights=[AMBER] * 4, light_half=0.45)
    # water tank (blue) and hopper (white) with fan housing
    w0, w1, h0 = 2.2, 3.35, 3.4
    m.box(w0, w1, -hw, hw, 0.85, 2.45, P, front=DARK, side_inset=0.12)
    t.rect(-hw, w0, hw, w1, "#2c6db0")
    t.rect(-hw + 0.12, w0 + 0.05, hw - 0.12, w1 - 0.05, "#3a7cc0")
    hatch(t, 0.0, (w0 + w1) / 2, 0.24, "#c8ccd0")
    sd.rect(w0, 0.85, w1, 2.45, "#2c6db0")
    m.box(h0, L, -hw, hw, 0.8, 2.6, P, front=WHITE)
    m.box(h0, L - 0.05, -hw, hw, 2.6, 2.85, P, side_inset=0.18, front=WHITE, rear_inset=0.15)
    t.rect(-hw, h0, hw, L, WHITE)
    t.rect(-hw, h0, -hw + 0.18, L, shade(WHITE, -0.08))
    t.rect(hw - 0.18, h0, hw, L, shade(WHITE, -0.08))
    m.box(h0 + 0.3, h0 + 1.6, -0.75, 0.75, 2.85, 3.0, P, front=WHITE, rear=WHITE)
    louvres(t, -0.75, h0 + 0.3, 0.75, h0 + 1.6, "#9aa0a6", pitch=0.07, vertical=True)
    t.circle(0.0, h0 + 0.95, 0.45, "#6b7176")
    t.circle(0.0, h0 + 0.95, 0.12, DARK)
    for sg in (-1, 1):
        m.cyl_y(L - 0.45, sg * (hw - 0.3), 2.85, 3.0, 0.1, AMBER, seg=6)
    t.rect(-hw, L - 0.12, hw, L, ORANGE)
    sd.rect(h0, 0.8, L, 2.85, WHITE)
    sd.rect(h0 + 0.3, 2.85, h0 + 1.6, 3.0, "#c8ccd0")
    sd.rect(h0, 1.0, L, 1.15, ORANGE)
    sd.rect(0.12, 1.02, w0 - 0.05, 1.15, ORANGE)
    sd.rect(h0 + 0.15, 1.3, L - 0.15, 2.55, None, outline="#9aa0a6", width=0.025)
    sd.line([(L - 0.6, 1.3), (L - 0.6, 2.55)], "#9aa0a6", 0.025)
    sd.rect(h0 - 0.05, 0.12, L - 0.4, 0.42, DARK)
    # rear: tipping door with an amber arrow board
    r.rect(-hw, 0.8, hw, 2.85, WHITE)
    r.rect(-0.85, 1.55, 0.85, 2.6, "#1a1a1a")
    for k, x in enumerate(frange(-0.7, 0.75, 0.2)):
        r.circle(x, 2.07, 0.06, AMBER)
    r.poly([(0.45, 2.3), (0.75, 2.07), (0.45, 1.84)], AMBER)
    chevrons(r, -hw + 0.05, 0.85, hw - 0.05, 1.45, CHEV_RED, WHITE, pitch=0.12)
    tail_lights(m, hw, 0.6, h=0.18)
    wheels(m, hw, 0.47, [(1.2, False), (5.15, True)])
    return m


def grab_truck(i):
    """Bulky-waste grab truck: knuckle crane behind the cab, folded boom, grab resting in a tall open bed, ~7.6 x 2.4 x 3.0."""
    L, hw = 7.6, 1.2
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=1.95, hw=hw, floor=0.95, belt=1.78, roof=2.55, color=YELLOW,
              lights=[AMBER] * 4, light_half=0.45)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    CR, BED = "#e8641c", "#2f5d3a"
    cs = 2.45
    m.box(cs - 0.35, cs + 0.35, -hw, hw, 0.8, 1.3, P, front=DARK)
    t.rect(-hw, cs - 0.35, hw, cs + 0.35, "#3a3d40")
    sd.rect(cs - 0.35, 0.8, cs + 0.35, 1.3, DARK)
    m.box(cs - 0.15, cs + 0.15, -hw - 0.05, hw + 0.05, 0.4, 0.8, DARK)      # stabilisers
    # open tub bed: tall green sides, mixed bulky waste inside
    b0 = cs + 0.4
    m.box(b0, L, -hw, hw, 0.8, 2.0, P, front=DARK)
    t.rect(-hw, b0, hw, L, BED)
    t.rect(-hw + 0.08, b0 + 0.08, hw - 0.08, L - 0.08, "#3d4245")
    junk = [(-0.95, b0 + 0.2, -0.1, b0 + 1.35, "#8a6a48"),       # wardrobe panel
            (0.05, b0 + 0.25, 0.95, b0 + 1.0, "#6f7f9a"),         # mattress
            (-0.9, b0 + 1.55, 0.2, b0 + 2.35, "#9b5a3c"),         # sofa
            (0.35, b0 + 1.2, 1.0, b0 + 2.6, "#b39a6e")]           # boards
    for x0, s0, x1, s1, col in junk:
        t.rect(x0, s0, x1, s1, col, outline=shade(col, -0.35), width=0.03)
    t.rect(-0.85, b0 + 1.6, 0.15, b0 + 1.8, shade("#9b5a3c", -0.2))
    for k, x in enumerate(frange(-0.9, 1.0, 0.3)):
        t.line([(x, L - 1.6), (x + 0.25, L - 0.15)], "#4f7a3a", 0.06)    # branches
    sd.rect(b0, 0.8, L, 2.0, BED)
    for s in frange(b0 + 0.5, L - 0.2, 0.7):
        sd.rect(s - 0.04, 0.8, s + 0.04, 2.0, shade(BED, -0.25))
    sd.rect(b0, 1.9, L, 2.0, shade(BED, -0.2))
    r.rect(-hw, 0.8, hw, 2.0, BED)
    r.rect(-hw + 0.08, 0.85, hw - 0.08, 1.95, None, outline=shade(BED, -0.3), width=0.04)
    # crane: column, inner boom back over the bed, outer boom folded under it, grab
    m.cyl_y(cs, 0.0, 1.3, 2.75, 0.3, P, seg=10)
    t.circle(0, cs, 0.34, DARK)
    t.circle(0, cs, 0.26, CR)
    sd.rect(cs - 0.3, 1.3, cs + 0.3, 2.75, CR)
    fr.rect(-0.3, 2.56, 0.3, 2.75, CR)
    m.box(cs - 0.3, 5.9, -0.2, 0.2, 2.6, 2.95, P, front=CR, rear=CR)
    t.rect(-0.2, cs - 0.3, 0.2, 5.9, CR, outline=shade(CR, -0.45), width=0.02)
    t.rect(-0.06, cs + 0.5, 0.06, 4.3, CHROME)
    m.box(3.6, 5.95, 0.22, 0.48, 2.2, 2.55, P, front=CR, rear=CR)
    t.rect(0.22, 3.6, 0.48, 5.95, shade(CR, 0.12), outline=shade(CR, -0.45), width=0.02)
    sd.rect(cs - 0.3, 2.6, 5.9, 2.95, CR)
    sd.rect(3.6, 2.2, 5.95, 2.55, shade(CR, 0.12))
    m.box(5.95, 6.25, -0.12, 0.48, 2.2, 2.9, P)                             # knuckle
    t.rect(-0.12, 5.95, 0.48, 6.25, shade(CR, -0.25))
    sd.rect(5.95, 2.2, 6.25, 2.9, shade(CR, -0.25))
    gs = 6.75
    m.cyl_y(gs, 0.0, 1.35, 2.25, 0.55, P, seg=10)                           # closed grab
    m.box(gs - 0.12, gs + 0.12, -0.12, 0.12, 2.25, 2.7, DARK)
    t.circle(0, gs, 0.55, shade(CR, -0.3))
    for k in range(5):
        a = -math.pi / 2 + k * 2 * math.pi / 5
        t.poly([(0.0, gs), (0.52 * math.cos(a - 0.5), gs + 0.52 * math.sin(a - 0.5)),
                (0.52 * math.cos(a + 0.5), gs + 0.52 * math.sin(a + 0.5))], CR)
    t.circle(0, gs, 0.15, DARK)
    sd.rect(gs - 0.55, 1.35, gs + 0.55, 2.25, CR)
    sd.rect(gs - 0.12, 2.25, gs + 0.12, 2.7, DARK)
    r.rect(-0.55, 2.0, 0.55, 2.25, CR)
    sd.rect(0.12, 0.88, b0 - 0.1, 1.0, GREEN)
    chevrons(r, -hw + 0.05, 0.85, hw - 0.05, 1.2, CHEV_RED, WHITE, pitch=0.12)
    tail_lights(m, hw, 1.25, h=0.18)
    wheels(m, hw, 0.47, [(1.2, False), (5.3, True)])
    return m


# ---- second batch: transport -------------------------------------------------
def rehab_bus(i):
    """Wheelchair-accessible paratransit van: high-roof van, side windows, rear wheelchair lift, ~5.5 x 1.9 x 2.4."""
    L, hw = 5.35, 0.95
    m = Model(i, L + 0.16)
    floor, belt, roof = 0.32, 1.05, 2.38
    _van(m, L, hw, floor=floor, belt=belt, roof=roof, color=WHITE, nose=0.85, ws=1.55)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    # high roof: moulded ribs, roof vent, rear air conditioner
    t.rect(-hw + 0.1, 1.75, hw - 0.1, L - 0.1, None, outline=shade(WHITE, -0.12), width=0.02)
    # Roof markings for the top-down palette icon (design choice): a broad green band
    # down the roof centre and orange edge lines, repeating the green / orange side
    # band, and yellow-black hazard stripes on the rear roof edge above the lift.
    RG, RO = "#1f9a6a", "#f28c00"
    t.rect(-0.42, 1.8, 0.42, L - 0.45, RG)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.14), sg * (hw - 0.26)))
        t.rect(a, 1.8, b, L - 0.45, RO)
    for x in (-0.6, -0.2, 0.2, 0.6):
        base = RG if abs(x) < 0.42 else WHITE
        t.line([(x, 1.85), (x, L - 0.5)], shade(base, -0.1), 0.05)
    diag_stripes(t, -hw + 0.08, L - 0.42, hw - 0.08, L - 0.1, BLACK, CHEV_YEL, pitch=0.14)
    hatch(t, 0, 2.3, 0.22, mix(WHITE, GREY, 0.25))
    m.box(3.7, 4.65, -0.55, 0.55, roof, roof + 0.16, P, rear=WHITE)
    louvres(t, -0.55, 3.7, 0.55, 4.65, mix(WHITE, GREY, 0.3), pitch=0.07)
    t.circle(0, 4.17, 0.27, mix(WHITE, GREY, 0.45))
    sd.rect(3.7, roof, 4.65, roof + 0.16, mix(WHITE, GREY, 0.3))
    # sides: passenger windows, sliding door, green service band
    for a, b in ((2.0, 2.95), (3.05, 4.0), (4.1, L - 0.2)):
        glass_panel(sd, [(a, belt + 0.15), (b, belt + 0.15), (b, roof - 0.35), (a, roof - 0.35)])
    sd.rect(1.95, floor + 0.1, 3.0, roof - 0.12, None, outline=shade(WHITE, -0.3), width=0.015)
    sd.rect(0.1, 0.7, L - 0.05, 0.88, "#1f9a6a")
    sd.rect(0.1, 0.9, L - 0.05, 0.95, "#f28c00")
    # rear: wheelchair lift platform folded up against the rear doors
    m.box(L, L + 0.16, -0.65, 0.65, 0.28, 1.75, P)
    diag_stripes(t, -0.65, L, 0.65, L + 0.16, BLACK, CHEV_YEL, pitch=0.12)  # platform edge
    r.rect(-0.65, 0.28, 0.65, 1.75, "#7d8287", outline="#4a4f55", width=0.03)
    for y in frange(0.45, 1.7, 0.12):
        r.line([(-0.58, y), (0.58, y)], "#6a6f74", 0.015)
    r.rect(-0.65, 0.28, 0.65, 0.4, CHEV_YEL)
    sd.rect(L, 0.28, L + 0.16, 1.75, "#5a5f64")
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.03), sg * (hw - 0.13)))
        lamp(r, a, belt - 0.1, b, belt + 0.45, TAIL)
    wheels(m, hw, 0.34, [(0.95, False), (L - 1.25, False)], width=0.22)
    return m


# ---- second batch: coast guard -----------------------------------------------
def coast_guard_boat(i):
    """35-ton class coast guard patrol craft, ~21 x 5 m, white hull with diagonal bands.  Y = 0 is the waterline."""
    L, hw = 21.0, 2.5
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(WHITE)
    hull = [(0.0, 0.0), (1.2, 1.2), (2.0, 3.0), (2.4, 5.5), (hw, 8.0), (hw, 20.7), (2.35, L),
            (-2.35, L), (-hw, 20.7), (-hw, 8.0), (-2.4, 5.5), (-2.0, 3.0), (-1.2, 1.2)]
    wl = [(x * 0.92, s * 0.97 + 0.55) for x, s in hull]
    keel = [(x * 0.4, s * 0.9 + 1.6) for x, s in hull]
    deck_y = 1.8
    # the underwater body is steeply V-shaped: force the side drawing so its faces do not
    # fall back to the underside colour
    m.loft(keel, -1.1, wl, 0.0, "@side", rear="@rear", skip=("top",))
    m.loft(wl, 0.0, hull, deck_y, P, skip=("bottom",))
    # superstructure: wheelhouse with raked screen, mast and radar, roof gear
    c0, c1 = 6.6, 13.6
    m.box(c0, c1, -1.95, 1.95, deck_y, 4.0, P, front_inset=0.7, side_inset=0.12)
    m.cyl_y(11.6, 0.0, 4.0, 5.5, 0.1, P, seg=6)
    m.box(11.4, 11.8, -0.95, 0.95, 5.5, 5.62, P)                          # radar scanner
    m.box(10.9, 12.3, -0.5, 0.5, 4.0, 4.6, P, front_inset=0.15)           # mast base
    m.cyl_y(9.2, 0.0, 4.0, 4.35, 0.25, P, seg=8)                          # searchlight
    m.cyl_y(4.2, 0.0, deck_y, 2.55, 0.2, P, seg=8)                        # water cannon
    m.cyl_s(3.3, 4.2, 0.0, 2.6, 0.07, DARK, seg=6)
    m.box(1.6, 1.9, -0.25, 0.25, deck_y, 2.05, DARK)                      # windlass
    # stowed RIB on the aft deck
    rib = [(0.0, 15.2), (0.6, 15.6), (0.9, 16.5), (0.9, 19.2), (-0.9, 19.2), (-0.9, 16.5),
           (-0.6, 15.6)]
    m.loft(rib, deck_y, rib, deck_y + 0.55, P)
    m.box(14.0, 14.3, -1.6, 1.6, deck_y, 3.0, DARK)                       # davit frame
    # plan
    t.poly(hull, WHITE)
    t.poly([(x * 0.94, s * 0.985 + 0.2) for x, s in hull], "#a7aeb3")
    for s in frange(1.0, L - 0.3, 0.5):
        t.line([(-0.3, s), (0.3, s)], "#9aa1a6", 0.01)
    t.rect(-1.95, c0, 1.95, c1, WHITE, outline="#7d8287", width=0.03)
    glass_panel(t, [(-1.83, c0 + 0.02), (1.83, c0 + 0.02), (1.83, c0 + 0.68), (-1.83, c0 + 0.68)])
    t.rect(-1.7, c0 + 0.85, 1.7, c1 - 0.15, "#e6e9eb")
    t.rect(-0.5, 10.9, 0.5, 12.3, "#d8dbde", outline=GREY, width=0.02)
    t.rect(-0.95, 11.4, 0.95, 11.8, "#2a2d30")
    t.circle(0, 11.6, 0.12, "#5f656b")
    t.circle(0, 9.2, 0.25, "#3a3d40")
    t.circle(0, 9.2, 0.16, LAMP)
    t.circle(0, 4.2, 0.2, DARK)
    t.rect(-0.07, 3.3, 0.07, 4.2, DARK)
    t.rect(-0.25, 1.6, 0.25, 1.9, DARK)
    for sg in (-1, 1):
        for s in (2.6, 8.5, 19.8):
            t.circle(sg * 2.05, s, 0.1, DARK)                            # bollards
    t.poly(rib, "#2e3134")
    t.poly([(x * 0.7, s * 0.95 + 0.85) for x, s in rib], "#5f656b")
    t.rect(-0.25, 18.4, 0.25, 19.0, "#1a1a1a")
    t.rect(-1.6, 14.0, 1.6, 14.3, DARK)
    for sg, col in ((-1, "#d01c24"), (1, "#18a048")):                      # navigation lights
        t.rect(sg * 1.85 - 0.08, c0 + 0.9, sg * 1.85 + 0.08, c0 + 1.1, col)
    for x in (-1.2, 1.2):                                                  # life-raft canisters
        t.rect(x - 0.3, 14.6, x + 0.3, 15.0, "#f2f2f2", outline="#8d9297", width=0.02)
        t.line([(x - 0.25, 14.8), (x + 0.25, 14.8)], "#d01c24", 0.03)
    for sg in (-1, 1):                                                     # deck rails
        t.line([(sg * 2.42, 8.2), (sg * 2.42, 20.6)], "#8d9297", 0.035)
    # side: antifouling below the waterline, boot top, diagonal coast guard bands
    sd.rect(0, -1.1, L, 0.0, "#5a2a2a")
    sd.rect(0, 0.0, L, 0.15, "#1a1a1a")
    sd.poly([(4.4, 0.15), (5.6, 0.15), (4.7, deck_y), (3.5, deck_y)], "#1d4f9a")
    sd.poly([(5.9, 0.15), (6.4, 0.15), (5.5, deck_y), (5.0, deck_y)], "#f26b1d")
    sd.rect(0, deck_y - 0.12, L, deck_y, "#c8ccd0")
    sd.rect(c0, deck_y, c1, 4.0, WHITE)
    glass_panel(sd, [(c0 + 0.75, 3.0), (c1 - 0.6, 3.0), (c1 - 0.6, 3.7), (c0 + 0.6, 3.7)])
    for s in frange(c0 + 1.8, c1 - 0.6, 1.2):
        sd.rect(s - 0.05, 3.0, s + 0.05, 3.7, WHITE)
    sd.rect(c1 - 1.6, deck_y + 0.1, c1 - 0.8, 3.0, "#d8dbde", outline=GREY, width=0.02)
    sd.rect(10.9, 4.0, 12.3, 4.6, "#d8dbde")
    sd.rect(11.5, 4.6, 11.7, 5.5, WHITE)
    sd.rect(11.4, 5.5, 11.8, 5.62, "#2a2d30")
    sd.rect(9.0, 4.0, 9.4, 4.35, "#3a3d40")
    sd.rect(4.0, deck_y, 4.4, 2.55, DARK)
    sd.rect(14.0, deck_y, 14.3, 3.0, DARK)
    sd.poly([(15.2, deck_y), (19.2, deck_y), (19.2, deck_y + 0.55), (15.6, deck_y + 0.55)],
            "#2e3134")
    sd.rect(0.8, 1.45, L - 0.2, 1.56, "#2a2d30")                           # rubbing strake
    for k, s in enumerate(frange(c0 + 1.0, c1 - 0.8, 1.6)):               # portholes
        sd.circle(s, 2.45, 0.14, "#8d9297")
        sd.circle(s, 2.45, 0.1, GLASS)
    sd.circle(c1 - 2.2, 2.35, 0.32, "#f26b1d")                             # life ring
    sd.circle(c1 - 2.2, 2.35, 0.18, WHITE)
    sd.rect(1.4, 1.0, 1.8, 1.3, "#4a4d50")                                 # anchor pocket
    fr.rect(-hw, -1.1, hw, 0.0, "#5a2a2a")
    fr.rect(-hw, 0.0, hw, 0.15, "#1a1a1a")
    fr.rect(-1.95, deck_y, 1.95, 4.0, WHITE)
    glass_panel(fr, [(-1.75, 3.0), (1.75, 3.0), (1.75, 3.85), (-1.75, 3.85)])
    for x in (-0.6, 0.6):
        fr.rect(x - 0.05, 3.0, x + 0.05, 3.85, WHITE)
    fr.rect(-0.2, deck_y, 0.2, 2.55, DARK)
    r.rect(-hw, -1.1, hw, 0.0, "#5a2a2a")
    r.rect(-hw, 0.0, hw, 0.15, "#1a1a1a")
    r.rect(-1.95, deck_y, 1.95, 4.0, WHITE)
    r.rect(-0.5, deck_y + 0.1, 0.5, 3.6, "#d8dbde", outline=GREY, width=0.02)
    r.rect(-1.6, deck_y, 1.6, 3.0, None, outline=DARK, width=0.1)
    r.poly([(-0.9, deck_y), (0.9, deck_y), (0.9, deck_y + 0.55), (-0.9, deck_y + 0.55)], "#2e3134")
    r.rect(-hw, 1.45, hw, 1.56, "#2a2d30")
    lamp(r, -0.08, 3.65, 0.08, 3.8, WHITE)                                 # stern light
    return m


# ---- second batch: unmanned ----------------------------------------------------
def drone_multirotor(i):
    """Quadcopter of the 0.9 m wheelbase class used by fire / police units, 21-inch props, ~1.2 x 1.2 x 0.42."""
    rr, d = 0.27, 0.32                        # rotor radius, motor offset from centre
    L = 2 * (d + rr)
    c = L / 2                                 # plan centre (s)
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    BODY, ARM, DISC = "#2b2e33", "#1c1e21", "#c9ced3"
    for cv in (t, sd, fr, r):
        cv.fill(BODY)
    # landing gear: two legs per side and skids
    for sg in (-1, 1):
        a, b = sorted((sg * 0.17, sg * 0.2))
        m.box(c - 0.2, c + 0.2, a, b, 0.0, 0.03, ARM)
        for ds in (-0.12, 0.12):
            m.box(c + ds - 0.015, c + ds + 0.015, a, b, 0.03, 0.24, ARM)
    # body, battery on top, gimbal camera under the nose
    m.box(c - 0.18, c + 0.18, -0.13, 0.13, 0.22, 0.34, P, front_inset=0.03, rear_inset=0.03,
          side_inset=0.02)
    m.box(c - 0.08, c + 0.12, -0.08, 0.08, 0.34, 0.38, P)
    m.box(c - 0.2, c - 0.1, -0.05, 0.05, 0.12, 0.22, DARK)
    # arms, motors, rotor discs (opaque)
    motors = [(sx * d, c + ss * d) for ss in (-1, 1) for sx in (-1, 1)]
    for x, s in motors:
        bar_plan(m, x * 0.25, c + (s - c) * 0.25, x, s, 0.045, 0.3, 0.34, P)
        m.cyl_y(s, x, 0.28, 0.38, 0.045, DARK, seg=8)
        m.cyl_y(s, x, 0.38, 0.4, rr, P, seg=16)
    # plan: arms, discs with blade marks, coloured tips on the front pair, body
    for x, s in motors:
        t.line([(x * 0.25, c + (s - c) * 0.25), (x, s)], ARM, 0.05)
    for x, s in motors:
        front = s < c
        t.circle(x, s, rr, "#f26b1d" if front else "#8d9297")
        t.circle(x, s, rr - 0.035, DISC)
        t.circle(x, s, rr * 0.55, "#b4b9be")
        for a in (0.4, 0.4 + math.pi):
            t.line([(x + 0.05 * math.cos(a), s + 0.05 * math.sin(a)),
                    (x + (rr - 0.04) * math.cos(a), s + (rr - 0.04) * math.sin(a))],
                   "#5f656b", 0.03)
        t.circle(x, s, 0.05, "#1a1a1a")
    for x, s in motors:                                                    # arm LEDs
        lx, ls = x * 0.62, c + (s - c) * 0.62
        t.circle(lx, ls, 0.022, "#ff3030" if s < c else "#30d050")
    t.rect(-0.13, c - 0.18, 0.13, c + 0.18, BODY, outline="#111111", width=0.01)
    t.rect(-0.08, c - 0.08, 0.08, c + 0.12, "#5a5f66", outline="#111111", width=0.01)
    t.rect(-0.1, c - 0.17, 0.1, c - 0.12, "#f26b1d")
    t.circle(0.0, c + 0.15, 0.015, "#3aaa35")
    sd.rect(c - 0.18, 0.22, c + 0.18, 0.34, BODY)
    sd.rect(c - 0.2, 0.12, c - 0.1, 0.22, DARK)
    for x, s in motors:
        sd.rect(s - rr, 0.38, s + rr, 0.4, DISC)
        sd.rect(s - 0.03, 0.3, s + 0.03, 0.34, ARM)
    fr.rect(-0.13, 0.22, 0.13, 0.34, BODY)
    fr.rect(-0.1, 0.27, 0.1, 0.32, "#f26b1d")
    fr.circle(0.0, 0.17, 0.035, "#0d0d0d")
    for x, s in motors:
        fr.rect(x - rr, 0.38, x + rr, 0.4, DISC)
        r.rect(x - rr, 0.38, x + rr, 0.4, DISC)
    r.rect(-0.13, 0.22, 0.13, 0.34, BODY)
    r.rect(-0.04, 0.3, 0.04, 0.32, "#3aaa35")
    for cv in (sd, r):                                                     # vents, seams
        cv.line([(-0.12 if cv is r else c - 0.17, 0.28), (0.12 if cv is r else c + 0.17, 0.28)],
                "#1a1c1f", 0.008)
    fr.circle(0.0, 0.17, 0.018, "#3e566b")                                 # lens glint
    return m


# ---- second batch: command and communications ----------------------------------
def mobile_cell_site(i):
    """Cell-on-wheels truck: box body, telescopic mast stowed forward, sector antenna head, dish, ~8.6 x 2.45 x 3.65."""
    L, hw = 8.6, 1.22
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.1, hw=hw, floor=1.0, belt=1.85, roof=2.7, color=WHITE,
              lights=[AMBER] * 4, light_half=0.5)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    b0, by1 = 2.35, 3.05
    box_body(m, b0, L, hw, 0.85, by1, WHITE)
    fr.rect(-hw, 2.81, hw, by1, WHITE)
    TEL = "#2f6fb5"
    # Roof for the top-down palette icon (design choice): white rim, dark anti-slip
    # equipment deck, and the stowed mast in red / white obstruction bands running
    # the full length, so the mast reads as the vehicle's identity.
    t.rect(-hw + 0.05, b0 + 0.05, hw - 0.05, L - 0.05, "#e2e5e8", outline=GREY, width=0.03)
    t.rect(-hw + 0.17, b0 + 0.15, hw - 0.17, L - 0.15, "#4a5058")
    # mast pivot at the rear, nested mast tube forward, antenna head over the cab
    m.box(L - 1.1, L - 0.4, -0.35, 0.35, by1, by1 + 0.4, P, front=DARK, rear=DARK)
    diag_stripes(t, -0.35, L - 1.1, 0.35, L - 0.4, BLACK, CHEV_YEL, pitch=0.12)
    ms0, ms1, mr = 1.75, L - 0.9, 0.22
    m.cyl_s(ms0, ms1, 0.0, by1 + 0.25, mr, P, seg=10, caps=True)    # same top height
    t.rect(-mr, ms0, mr, ms1, WHITE, outline="#5f656b", width=0.03)
    for k, s in enumerate(frange(ms0 + 0.15, ms1 - 0.3, 0.7)):
        if k % 2 == 0:
            t.rect(-mr + 0.02, s, mr - 0.02, s + 0.7, CHEV_RED)
    sd.rect(ms0, by1 + 0.08, ms1, by1 + 0.52, "#c8ccd0")
    m.box(b0 + 0.1, b0 + 0.3, -0.25, 0.25, by1, by1 + 0.14, DARK)           # mast rest
    m.box(0.3, 1.8, -1.0, 1.0, 2.95, 3.15, P, rear=DARK, front=DARK)       # head frame
    m.box(1.6, 1.8, -0.2, 0.2, 2.7, 2.95, DARK)                           # head rest
    t.rect(-1.0, 0.3, 1.0, 1.8, "#3a3d40")
    for x in (-0.68, 0.0, 0.68):
        m.box(0.35, 1.75, x - 0.27, x + 0.27, 3.15, 3.3, P, front=WHITE, rear=WHITE)
        t.rect(x - 0.27, 0.35, x + 0.27, 1.75, WHITE, outline="#8d9297", width=0.03)
        t.line([(x, 0.45), (x, 1.65)], "#d0d4d8", 0.03)
    sd.rect(0.3, 2.95, 1.8, 3.15, "#3a3d40")
    sd.rect(0.35, 3.15, 1.75, 3.3, WHITE)
    fr.rect(-1.0, 2.95, 1.0, 3.15, "#3a3d40")
    for x in (-0.68, 0.0, 0.68):
        fr.rect(x - 0.27, 3.15, x + 0.27, 3.3, WHITE)
    # satellite dish stowed face up (rear left), microwave dish, generator grille (right)
    ds, dx, dr = 6.7, -0.62, 0.56
    m.cyl_y(ds, dx, by1, by1 + 0.22, dr, P, seg=14)
    dish_plan(t, dx, ds, dr)
    sd.rect(ds - dr, by1, ds + dr, by1 + 0.22, "#c8ccd0")
    m.cyl_y(4.0, -0.7, by1, by1 + 0.15, 0.3, P, seg=10)
    t.circle(-0.7, 4.0, 0.3, "#d0d4d8")
    t.circle(-0.7, 4.0, 0.12, "#b4b9be")
    louvres(t, 0.35, 3.0, 1.05, 5.4, "#9aa0a6", pitch=0.07)
    for s, x in ((b0 + 0.3, -hw + 0.2), (b0 + 0.3, hw - 0.2), (L - 0.25, -hw + 0.2),
                 (L - 0.25, hw - 0.2)):
        t.circle(x, s, 0.07, DARK)
    # sides and rear
    sd.rect(b0, 1.05, L, 1.25, TEL)
    sd.rect(0.12, 1.05, 2.2, 1.18, TEL)
    for s0, s1 in ((2.55, 4.0), (4.15, 5.6), (5.75, 7.2)):
        sd.rect(s0, 1.35, s1, 2.9, WHITE, outline=GREY, width=0.025)
        sd.rect(s0 + 0.6, 2.05, s0 + 0.75, 2.15, DARK)
    louvres(sd, 7.35, 1.6, L - 0.15, 2.85, "#c8ccd0", pitch=0.07)
    for s0, s1 in ((2.55, 4.0), (4.15, 5.6), (5.75, 7.2)):
        for y in (1.5, 2.75):                                              # hinges
            sd.rect(s0 + 0.03, y, s0 + 0.08, y + 0.1, "#8d9297")
    reflective_tape(sd, b0 + 0.1, L - 0.1, 0.9, h=0.05)
    side_markers(m, b0 + 0.3, L - 0.3, 1.28, pitch=1.5)
    r.rect(-hw + 0.1, 1.35, -0.03, 2.95, WHITE, outline=GREY, width=0.025)
    r.rect(0.03, 1.35, hw - 0.1, 2.95, WHITE, outline=GREY, width=0.025)
    r.rect(-0.35, by1, 0.35, by1 + 0.4, "#3a3d40")
    chevrons(r, -hw + 0.03, 0.87, hw - 0.03, 1.3, CHEV_RED, WHITE, pitch=0.12)
    tail_lights(m, hw, 0.9, h=0.2)
    for s in (b0 + 0.3, L - 0.25):
        for sg in (-1, 1):
            a, b = sorted((sg * (hw - 0.3), sg * (hw - 0.1)))
            m.box(s - 0.1, s + 0.1, a, b, 0.2, 0.85, DARK)                 # levelling jacks
    rear_bumper(m, L, hw, 0.55, 0.78)
    wheels(m, hw, 0.5, [(1.25, False), (5.9, True)])
    return m


def mobile_command(i):
    """Mobile command post on a coach body: roof satellite dish, camera mast, awning, light bar, ~10.5 x 2.5 x 3.6."""
    L, hw = 10.5, 1.25
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(WHITE)
    floor, top, roof = 0.32, 3.0, 3.12
    _coach(m, L, hw, floor=floor, top=top, roof=roof)
    NV = "#1d2a44"
    t.rect(-hw, 0.0, hw, L, "#e6e8ea")
    t.rect(-hw + 0.06, 0.25, hw - 0.06, L - 0.15, "#f4f5f6")
    glass_panel(t, [(-hw + 0.12, 0.0), (hw - 0.12, 0.0), (hw - 0.2, 0.22), (-hw + 0.2, 0.22)])
    light_bar(m, 0.5, roof, 1.0, [FIRE_LIGHT, LIGHT_BLUE, FIRE_LIGHT, LIGHT_BLUE, FIRE_LIGHT,
                                  LIGHT_BLUE], depth=0.3, h=0.12)
    # Navy / fluorescent-yellow chequer bands across the roof front and rear, taken
    # from the side livery colours (design choice for the top-down palette icon).
    for v0, v1 in ((0.85, 1.4), (6.95, 7.5), (L - 0.73, L - 0.18)):
        battenburg(t, -hw + 0.06, v0, hw - 0.06, v1, 2, NV, LIME, aspect=1.0)
    t.rect(-hw + 0.06, 4.45, hw - 0.06, 6.75, NV)                         # dish plinth
    # roof: AC units, big satellite dish stowed face up, camera mast, awning roll
    for s0 in (1.4, 8.6):
        m.box(s0, s0 + 1.1, -0.75, 0.55, roof, roof + 0.22, P, front=WHITE, rear=WHITE)
        louvres(t, -0.75, s0, 0.55, s0 + 1.1, "#a9aeb3", pitch=0.07)
        t.circle(-0.1, s0 + 0.55, 0.3, "#6b7176")
        sd.rect(s0, roof, s0 + 1.1, roof + 0.22, "#c3c7cb")
    ds = 5.6
    m.cyl_y(ds, -0.1, roof, roof + 0.18, 0.2, DARK, seg=8)
    m.cyl_y(ds, -0.1, roof + 0.18, roof + 0.42, 1.0, P, seg=16)
    dish_plan(t, -0.1, ds, 1.0)
    sd.rect(ds - 1.0, roof + 0.18, ds + 1.0, roof + 0.42, "#c8ccd0")
    sd.rect(ds - 0.2, roof, ds + 0.2, roof + 0.18, DARK)
    m.box(2.8, 4.4, -1.0, -0.8, roof, roof + 0.16, P)                      # camera mast
    m.box(2.55, 2.85, -1.06, -0.74, roof, roof + 0.24, P)
    t.rect(-1.0, 2.8, -0.8, 4.4, SILVER, outline=GREY, width=0.02)
    t.rect(-1.06, 2.55, -0.74, 2.85, "#1a1a1a")
    m.cyl_s(2.2, 9.4, hw - 0.14, roof + 0.1, 0.1, P, seg=8)                  # awning roll
    t.rect(hw - 0.24, 2.2, hw - 0.04, 9.4, "#7d8287", outline="#4f555b", width=0.02)
    t.line([(hw - 0.14, 2.25), (hw - 0.14, 9.35)], "#b4b9be", 0.04)
    sd.rect(2.2, roof, 9.4, roof + 0.2, "#7d8287")
    for s in (7.4, 7.9):
        m.cyl_y(s, 0.75, roof, roof + 0.5, 0.025, DARK, seg=5)
        t.circle(0.75, s, 0.04, DARK)
    # sides: navy skirt with a reflective stripe, tinted windows, door, equipment hatches
    sd.rect(0, floor, L, 1.15, NV)
    sd.rect(0, 1.15, L, 1.25, LIME)
    glass_panel(sd, [(0.15, 1.35), (2.3, 1.35), (2.3, 2.65), (0.25, 2.75)])
    glass_panel(sd, [(2.5, 1.9), (L - 0.3, 1.9), (L - 0.3, 2.6), (2.5, 2.6)], base="#1a2028")
    for s in frange(3.7, L - 0.4, 1.3):
        sd.rect(s - 0.04, 1.9, s + 0.04, 2.6, WHITE)
    sd.rect(0.35, floor, 1.2, 2.75, "#1f2a33", outline="#9aa0a6", width=0.03)
    for s0 in (3.0, 6.5, 8.5):
        sd.rect(s0, 0.4, s0 + 1.2, 1.1, NV, outline="#5a6578", width=0.02)
    sd.rect(0.15, 2.85, L - 0.15, 2.92, NV)
    fr.rect(-hw, floor, hw, 1.0, NV)
    fr.rect(-hw, 1.0, hw, 1.06, LIME)
    glass_panel(fr, [(-hw + 0.1, 1.12), (hw - 0.1, 1.12), (hw - 0.1, 2.6), (-hw + 0.1, 2.6)])
    fr.rect(-hw + 0.25, 2.66, hw - 0.25, 2.9, "#151515")
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.4)))
        lamp(fr, a, 0.55, b, 0.72, LAMP)
    r.rect(-hw, floor, hw, 1.15, NV)
    r.rect(-hw, 1.15, hw, 1.25, LIME)
    louvres(r, -hw + 0.25, 1.4, hw - 0.25, 2.2, "#c8ccd0", pitch=0.08)
    ladder_plan(r, hw - 0.45, hw - 0.15, 1.3, 2.95, ALU, gap="#c8ccd0")
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.06), sg * (hw - 0.22)))
        lamp(r, a, 0.5, b, 1.1, TAIL)
    bus_details(m, L, hw, floor=floor, bumper_top=0.48, rear_bumper_top=0.48, ws_bottom=1.12,
                markers_y=0.5)
    for s0 in (3.0, 6.5, 8.5):                                             # hatch handles
        handle(sd, s0 + 0.6, 0.95, w=0.14, color="#c3cddd")
    mirrors(m, 0.0, hw, 2.0, out=0.18, h=0.35, arm_y=2.6)
    wheels(m, hw, 0.5, [(2.4, False), (7.9, True)], width=0.3)
    return m


# ---- second batch: site equipment ------------------------------------------------
def command_tent(i):
    """Field command frame tent, 3 x 6 m, ridge along the length, entrance at the front (-Z), ~3.2 x 6.2 x 2.85."""
    L, hw, pd = 6.8, 1.5, 0.6                 # pd: entrance canopy depth ahead of the tent
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    ROOF, WALL = "#2f63b5", "#eef0f2"
    for c in (t, sd, fr, r):
        c.fill(WALL)
    r0 = pd                                    # roof starts behind the entrance canopy
    w0, w1, eave, ridge, ov = r0 + 0.1, L - 0.1, 2.0, 2.85, 0.1
    m.box(w0, w1, -hw, hw, 0.0, eave, P, skip=("top", "bottom"))
    ey = eave - 0.06
    for sg in (-1, 1):
        xo = sg * (hw + ov)
        m.poly([(xo, ey, r0), (0.0, ridge, r0), (0.0, ridge, L), (xo, ey, L)], P,
               (sg * 0.5, 1, 0))
    m.poly([(-hw, eave, w0), (hw, eave, w0), (0.0, ridge - 0.04, w0)], P, (0, 0, -1))
    m.poly([(-hw, eave, w1), (hw, eave, w1), (0.0, ridge - 0.04, w1)], P, (0, 0, 1))
    # entrance canopy (flat flap on two poles) over the door
    m.box(0.0, w0 + 0.05, -0.9, 0.9, 1.92, 1.97, P)
    for sg in (-1, 1):
        a, b = sorted((sg * 0.85, sg * 0.81))
        m.box(0.05, 0.09, a, b, 0.0, 1.92, "#9aa0a6")
    # plan: two roof slopes, ridge cap, frame seams, edge valance, entrance canopy
    # Top-down palette icon (design choice): blue / white canopy-fabric panels
    # running from ridge to eave, the two slopes in different tones (sunlit left,
    # shaded right) so the ridge reads, a blue ridge cap, and a striped entrance
    # canopy marking the front.
    PW = 0.55
    for k, s in enumerate(frange(r0, L, PW)):
        col = ROOF if k % 2 == 0 else WALL
        t.rect(-hw - ov, s, 0.0, min(L, s + PW), shade(col, 0.12) if col == ROOF else col)
        t.rect(0.0, s, hw + ov, min(L, s + PW), shade(col, -0.14))
    t.rect(-hw - ov, r0, hw + ov, L, None, outline=shade(ROOF, -0.3), width=0.06)
    t.rect(-0.14, r0, 0.14, L, shade(ROOF, -0.25))
    t.rect(-0.9, 0.0, 0.9, r0, WALL)
    for k, x in enumerate(frange(-0.84, 0.84, 0.28)):
        if k % 2 == 0:
            t.rect(x, 0.05, x + 0.28, r0, ROOF)
    sd.rect(0.0, 1.92, w0, 1.97, ROOF)
    fr.rect(-0.9, 1.92, 0.9, 1.97, ROOF)
    # side walls: windows, valance, ground skirt
    sd.rect(0.0, 0.0, L, 0.15, "#7d8287")
    for k, s in enumerate(frange(r0, L, PW)):                # valance matches the roof
        sd.rect(s, eave - 0.18, min(L, s + PW), eave, ROOF if k % 2 == 0 else WALL)
    for s in (1.5, 3.05, 4.6):
        sd.rect(s, 0.95, s + 1.0, 1.55, "#9fb3c8", outline="#6b7c8f", width=0.03)
    for s in frange(w0, w1 + 0.01, 1.5):
        sd.rect(s - 0.03, 0.15, s + 0.03, eave - 0.18, "#c8ccd0")
    # front gable: open door with rolled flap; rear gable: window
    for c in (fr, r):
        c.poly([(-hw, eave), (hw, eave), (0.0, ridge)], ROOF)
        c.rect(-hw, eave - 0.18, hw, eave, ROOF)
        c.rect(-hw, 0.0, hw, 0.15, "#7d8287")
    fr.rect(-0.65, 0.0, 0.65, 1.85, "#2a2f36")
    fr.rect(-0.7, 1.7, 0.7, 1.82, "#c8ccd0")
    fr.rect(-0.55, 0.0, 0.55, 0.05, "#3e444b")
    r.rect(-0.6, 0.95, 0.6, 1.55, "#9fb3c8", outline="#6b7c8f", width=0.03)
    return m


def stationary_pump(i):
    """Skid-mounted diesel flood pump set: engine canopy, pump, suction elbow and discharge pipe, ~5.0 x 1.7 x 1.65."""
    L, hw = 5.0, 0.85
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    CAN, PIPE, VOL = "#2f6a4a", "#d0d4d8", "#a0362a"
    for c in (t, sd, fr, r):
        c.fill(CAN)
    # skid: two runners and a deck plate
    sk0 = 0.95
    for sg in (-1, 1):
        a, b = sorted((sg * hw, sg * (hw - 0.14)))
        m.box(sk0, L, a, b, 0.0, 0.18, DARK)
    m.box(sk0, L, -hw, hw, 0.18, 0.26, P)
    t.rect(-hw, sk0, hw, L, "#3a3d40")
    sd.rect(sk0, 0.0, L, 0.26, "#2a2a2a")
    # suction elbow and strainer at the front, pump volute
    m.cyl_y(0.3, 0.0, 0.0, 0.85, 0.24, P, seg=10)
    m.cyl_s(0.3, 1.25, 0.0, 0.7, 0.2, P, seg=10, caps=False)
    m.cyl_s(1.25, 1.95, 0.0, 0.73, 0.47, P, seg=12)
    m.cyl_y(1.6, 0.0, 1.15, 1.45, 0.17, P, seg=8)                              # discharge riser
    m.box(1.45, 1.75, -0.2, 0.2, 1.45, 1.65, P)                                # bend
    m.cyl_s(1.75, L, 0.0, 1.55, 0.17, P, seg=8, caps=True)                     # discharge pipe
    t.circle(0.0, 0.3, 0.24, "#5f656b")
    t.circle(0.0, 0.3, 0.17, "#2a2a2a")
    for k in range(6):
        a = k * math.pi / 3
        t.line([(0.06 * math.cos(a), 0.3 + 0.06 * math.sin(a)),
                (0.16 * math.cos(a), 0.3 + 0.16 * math.sin(a))], "#5f656b", 0.02)
    t.rect(-0.2, 0.3, 0.2, 1.25, PIPE)
    t.rect(-0.47, 1.25, 0.47, 1.95, VOL, outline=shade(VOL, -0.4), width=0.03)
    t.rect(-0.2, 1.45, 0.2, L, PIPE)
    for s in (1.75, 3.0, 4.25, L - 0.06):
        t.rect(-0.22, s - 0.04, 0.22, s + 0.04, "#7d8287")
    t.rect(-0.07, 1.5, 0.07, L - 0.1, "#e6e8ea")
    # engine canopy with louvres, exhaust, lifting frame, control box
    e0, e1 = 2.05, 4.5
    m.box(e0, e1, -hw + 0.05, hw - 0.05, 0.26, 1.35, P, side_inset=0.04, front_inset=0.04,
          rear_inset=0.04)
    t.rect(-hw + 0.05, e0, hw - 0.05, e1, shade(CAN, -0.15))
    t.rect(-hw + 0.1, e0 + 0.05, hw - 0.1, e1 - 0.05, CAN)
    louvres(t, -0.7, e0 + 0.15, -0.25, e1 - 0.15, shade(CAN, -0.25), pitch=0.07)
    louvres(t, 0.25, e0 + 0.15, 0.7, e1 - 0.15, shade(CAN, -0.25), pitch=0.07)
    m.cyl_y(e1 - 0.35, 0.55, 1.35, 1.75, 0.07, BLACK, seg=6)
    t.circle(0.55, e1 - 0.35, 0.08, BLACK)
    m.box(e1, L - 0.05, -hw + 0.1, -0.25, 0.26, 1.2, P)                        # control box
    t.rect(-hw + 0.1, e1, -0.25, L - 0.05, "#c8ccd0", outline=DARK, width=0.02)
    t.rect(0.25, e1 + 0.05, hw - 0.1, L - 0.1, "#2a2a2a")                       # fuel tank
    m.box(e1 + 0.05, L - 0.1, 0.25, hw - 0.1, 0.26, 0.6, DARK)
    sd.rect(0.06, 0.0, 0.54, 0.85, "#5f656b")
    sd.rect(0.3, 0.5, 1.25, 0.9, PIPE)
    sd.rect(1.25, 0.26, 1.95, 1.2, VOL)
    sd.rect(1.43, 1.15, 1.77, 1.65, PIPE)
    sd.rect(1.75, 1.38, L, 1.72, PIPE)
    sd.rect(e0, 0.26, e1, 1.35, CAN)
    louvres(sd, e0 + 0.2, 0.55, e0 + 1.1, 1.15, shade(CAN, -0.25), pitch=0.07)
    louvres(sd, e0 + 1.3, 0.55, e1 - 0.2, 1.15, shade(CAN, -0.25), pitch=0.07)
    sd.rect(e1, 0.26, L - 0.05, 1.2, "#c8ccd0", outline=DARK, width=0.02)
    for k, s in enumerate((e1 + 0.12, e1 + 0.28)):                         # gauges, stop
        sd.circle(s, 0.95, 0.06, "#2a2c2e")
        sd.circle(s, 0.95, 0.045, "#f4f4f0")
    sd.circle(e1 + 0.2, 0.7, 0.04, CHEV_RED)
    sd.rect(e1 + 0.08, 0.45, e1 + 0.36, 0.55, "#f2c200", outline="#2a2c2e", width=0.01)
    for s in (e0 + 0.15, e1 - 0.15):                                       # lifting eyes
        sd.circle(s, 1.28, 0.04, "#2a2c2e")
    for c in (fr, r):
        c.rect(-hw, 0.0, hw, 0.26, "#2a2a2a")
        c.rect(-hw + 0.05, 0.26, hw - 0.05, 1.35, CAN)
    fr.circle(0.0, 0.73, 0.47, VOL)
    fr.circle(0.0, 0.7, 0.2, "#5f656b")
    fr.rect(-0.24, 0.0, 0.24, 0.85, "#5f656b")
    fr.circle(0.0, 1.55, 0.17, PIPE)
    r.circle(0.0, 1.55, 0.17, "#7d8287")
    r.circle(0.0, 1.55, 0.12, "#2a2a2a")
    r.rect(-hw + 0.1, 0.26, -0.25, 1.2, "#c8ccd0")
    for x in (-0.6, -0.4):
        r.rect(x - 0.05, 0.8, x + 0.05, 0.9, CHEV_RED)
    return m


def road_barrier(i):
    """Run of three precast concrete Jersey barriers (2 m each) along the heading, yellow-black marking, ~0.6 x 6.0 x 0.81."""
    L, n = 6.0, 3
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    CON = "#b9b6ae"
    for c in (t, sd, fr, r):
        c.fill(CON)
    prof = [(-0.3, 0.0), (0.3, 0.0), (0.3, 0.08), (0.18, 0.33), (0.08, 0.81), (-0.08, 0.81),
            (-0.18, 0.33), (-0.3, 0.08)]
    k = len(prof)
    for j in range(k):
        (x0, y0), (x1, y1) = prof[j], prof[(j + 1) % k]
        if y0 == 0.0 and y1 == 0.0:
            continue                                                       # base
        m.poly([(x0, y0, 0.0), (x1, y1, 0.0), (x1, y1, L), (x0, y0, L)], P,
               ((x0 + x1) / 2, (y0 + y1) / 2 - 0.3, 0))
    # end caps: the profile is concave at the slope break, so cap it in two parts
    for part in (prof[:4] + prof[6:], prof[3:7]):
        m.poly([(x, y, 0.0) for x, y in part], P, (0, 0, -1))
        m.poly([(x, y, L) for x, y in part], P, (0, 0, 1))
    seg = L / n
    # plan: yellow / black diagonal marking, white reflectors on the crest, joints
    diag_stripes(t, -0.3, 0.0, 0.3, L, BLACK, YELLOW, pitch=0.25)
    t.rect(-0.08, 0.0, 0.08, L, YELLOW)
    for j in range(n):
        s0 = j * seg
        for s in (s0 + 0.5, s0 + seg - 0.5):
            t.rect(-0.05, s - 0.08, 0.05, s + 0.08, "#f4f4f0")
    for j in range(1, n):
        t.rect(-0.3, j * seg - 0.025, 0.3, j * seg + 0.025, "#4a4844")
    # side: concrete foot, marked faces, joints, lifting slots at the base
    diag_stripes(sd, 0.0, 0.08, L, 0.81, BLACK, YELLOW, pitch=0.25)
    sd.rect(0.0, 0.0, L, 0.08, CON)
    for j in range(n):
        for s in (j * seg + 0.45, j * seg + seg - 0.45):
            sd.rect(s - 0.12, 0.0, s + 0.12, 0.08, "#4a4844")
    for j in range(1, n):
        sd.rect(j * seg - 0.025, 0.0, j * seg + 0.025, 0.81, "#4a4844")
    for c in (fr, r):
        c.poly(prof, CON)
        c.rect(-0.08, 0.6, 0.08, 0.81, YELLOW)
        c.rect(-0.05, 0.66, 0.05, 0.76, "#f4f4f0")
    return m


# ---- third batch: civilian and freeway (catalog v9) -------------------------------
TAXI_YELLOW = "#f7c600"


def taxi(i):
    """Taiwan taxi: yellow mid-size saloon (Corolla Altis class) with a roof light box and
    "TAXI" painted on the roof behind it, ~4.63 x 1.78 x 1.47 (1.62 with the light box)."""
    L, hw = 4.63, 0.89
    m = Model(i, L)
    floor, belt, roof = 0.3, 0.84, 1.45
    ws0, ws1, rw0, rw1 = 1.38, 2.12, 3.22, 3.88
    hb, hr = _car(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0,
                  rw1=rw1)
    _car_art(m, L, hw, floor=floor, belt=belt, roof=roof, ws0=ws0, ws1=ws1, rw0=rw0, rw1=rw1,
             body=TAXI_YELLOW, nose_col=TAXI_YELLOW, tail_col=TAXI_YELLOW, hb=hb, hr=hr)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    # roof light box across the front of the roof, plain white with a dark rim
    s0, s1, half = 2.24, 2.49, 0.32
    m.box(s0, s1, -half, half, roof, roof + 0.17, P, front_inset=0.03, rear_inset=0.03)
    t.rect(-half, s0, half, s1, "#3a3d40")
    t.rect(-half + 0.03, s0 + 0.03, half - 0.03, s1 - 0.03, WHITE)
    for c in (fr, r):
        c.rect(-half, roof, half, roof + 0.17, "#3a3d40")
        c.rect(-half + 0.03, roof + 0.03, half - 0.03, roof + 0.14, WHITE)
    sd.rect(s0, roof, s1, roof + 0.17, WHITE)
    roof_number(m, "TAXI", 0.0, 2.88, 0.5, "#1c1d1f", aspect=0.85)
    mirrors(m, ws0 + 0.05, hw, belt + 0.02, out=0.12, h=0.13)
    wheels(m, hw, 0.32, [(0.95, False), (3.65, False)], width=0.22)
    return m


def arrow_board(m: Model, x0, s0, x1, s1, y0, y1, base="#1c1d1f", lit=AMBER):
    """Arrow board lying face up: a flat-coloured slab with the lamp dots and a plain
    arrow pointing to -x (left in the palette icon) as decals.  Flat colours keep the
    arrow off the plan drawing, which the bed under the board also samples."""
    m.box(s0, s1, x0, x1, y0, y1, base)
    w, h = x1 - x0, s1 - s0
    cs = (s0 + s1) / 2
    d = min(w, h) * 0.035
    for k in range(7):
        u = x0 + w * (0.1 + 0.8 * k / 6)
        for v in (s0 + h * 0.1, s1 - h * 0.1):
            m.panel("top", v - d, v + d, u - d, u + d, y1, shade(lit, -0.25))
    m.panel("top", cs - h * 0.13, cs + h * 0.13, x0 + w * 0.42, x0 + w * 0.86, y1, lit)
    y = y1 + 0.012
    m.poly([(x0 + w * 0.12, y, cs), (x0 + w * 0.44, y, cs - h * 0.34),
            (x0 + w * 0.44, y, cs + h * 0.34)], lit, (0, 1, 0))


def freeway_patrol(i):
    """Freeway patrol pickup: yellow double-cab pickup (Hilux / Ranger class), amber light
    bar, arrow board folded flat on a rack over the bed, ~5.33 x 1.86 x 2.0 (guess)."""
    L, hw = 5.33, 0.93
    m = Model(i, L)
    floor, belt, roof = 0.42, 1.12, 1.82
    cab_end = 3.0
    lower = [(-hw + 0.3, 0.0), (hw - 0.3, 0.0), (hw - 0.05, 0.2), (hw, 0.55), (hw, L - 0.08),
             (-hw, L - 0.08), (-hw, 0.55), (-hw + 0.05, 0.2)]
    upper = [(-hw + 0.38, 0.12), (hw - 0.38, 0.12), (hw - 0.08, 0.3), (hw - 0.02, 0.6),
             (hw - 0.02, L - 0.08), (-hw + 0.02, L - 0.08), (-hw + 0.02, 0.6), (-hw + 0.08, 0.3)]
    m.loft(lower, floor, upper, belt, P)
    ws0, ws1 = 1.35, 2.05
    hb, hr = hw - 0.06, hw - 0.17
    m.loft([(-hb, ws0), (hb, ws0), (hb, cab_end), (-hb, cab_end)], belt,
           [(-hr, ws1), (hr, ws1), (hr, cab_end - 0.08), (-hr, cab_end - 0.08)], roof, P,
           skip=("bottom",))
    m.box(L - 0.12, L, -hw + 0.05, hw - 0.05, 0.4, 0.62, BUMPER)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(YELLOW)
    t.rect(-hw + 0.2, 0.1, hw - 0.2, ws0 - 0.05, None, outline=shade(YELLOW, -0.2), width=0.02)
    glass_panel(t, [(-hb + 0.06, ws0 + 0.02), (hb - 0.06, ws0 + 0.02), (hr - 0.05, ws1),
                    (-hr + 0.05, ws1)])
    glass_panel(t, [(-hr + 0.05, cab_end - 0.08), (hr - 0.05, cab_end - 0.08),
                    (hr - 0.05, cab_end - 0.02), (-hr + 0.05, cab_end - 0.02)])
    t.rect(-hr + 0.05, ws1 + 0.4, hr - 0.05, cab_end - 0.12, None,
           outline=shade(YELLOW, -0.18), width=0.02)
    # bed: rim and dark liner; arrow board folded flat on a rack over the bed
    t.rect(-hw, cab_end + 0.04, hw, L - 0.08, shade(YELLOW, -0.12))
    t.rect(-hw + 0.09, cab_end + 0.1, hw - 0.09, L - 0.16, "#2d2f31")
    for sg in (-1, 1):
        a, b = sorted((sg * 0.62, sg * 0.7))
        m.box(cab_end + 0.4, cab_end + 0.5, a, b, belt, belt + 0.42, DARK)   # rack posts
        m.box(L - 0.45, L - 0.35, a, b, belt, belt + 0.42, DARK)
    arrow_board(m, -0.84, cab_end + 0.15, 0.84, L - 0.2, belt + 0.42, belt + 0.5)
    # front / rear / sides
    fr.rect(-hw, 0, hw, floor + 0.12, BUMPER)
    louvres(fr, -hw * 0.6, floor + 0.2, hw * 0.6, belt - 0.12, "#25282b", pitch=0.06)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.08), sg * (hw - 0.4)))
        lamp(fr, a, belt - 0.24, b, belt - 0.08, LAMP)
    glass_panel(fr, [(-hb + 0.06, belt + 0.05), (hb - 0.06, belt + 0.05), (hr - 0.06, roof - 0.06),
                     (-hr + 0.06, roof - 0.06)])
    r.rect(-hw, 0.35, hw, 0.62, BUMPER)
    diag_stripes(r, -hw + 0.05, 0.66, hw - 0.05, 1.08, BLACK, YELLOW, pitch=0.12)
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.04), sg * (hw - 0.16)))
        lamp(r, a, 0.75, b, 1.08, TAIL)
    sd.rect(0, 0, L, floor + 0.05, BUMPER)
    glass_panel(sd, [(ws0 + 0.12, belt + 0.05), (2.1, belt + 0.05), (2.1, roof - 0.08),
                     (ws1 + 0.02, roof - 0.08)])
    glass_panel(sd, [(2.18, belt + 0.05), (cab_end - 0.12, belt + 0.05),
                     (cab_end - 0.14, roof - 0.08), (2.18, roof - 0.08)])
    for s in (ws0 + 0.05, 2.14, cab_end - 0.05):
        sd.line([(s, floor + 0.1), (s, belt)], shade(YELLOW, -0.35), 0.015)
    pickup_details(m, L, hw, floor=floor, belt=belt, ws0=ws0, cab_end=cab_end, body=YELLOW)
    sd.rect(0.1, 0.62, L - 0.1, 0.72, ORANGE)
    light_bar(m, ws1 + 0.15, roof, hr - 0.1, [AMBER, "#ffd060", AMBER, AMBER, "#ffd060", AMBER],
              depth=0.26, h=0.1)
    mirrors(m, ws0 + 0.05, hw, belt + 0.02, out=0.13, h=0.2)
    wheels(m, hw, 0.39, [(0.95, False), (4.05, False)], width=0.26)
    return m


def freeway_tma(i):
    """Truck-mounted attenuator (緩撞車): yellow light truck (Canter / Elf class), raised
    arrow board on the bed, crash cushion deployed behind, ~8.3 x 2.0 x 2.6 (guess)."""
    L, Lt, hw = 8.3, 6.15, 0.99
    m = Model(i, L)
    chassis(m, 0.3, Lt - 0.2, hw, 0.38, 0.72)
    truck_cab(m, length=1.9, hw=hw, floor=0.65, belt=1.48, roof=2.22, color=YELLOW,
              lights=[AMBER, "#ffd060", AMBER, AMBER, "#ffd060", AMBER], slope=0.2,
              chamfer=0.12)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    b0 = 2.1
    m.box(b0, Lt, -hw, hw, 0.72, 1.05, P, front=DARK)
    t.rect(-hw, b0, hw, Lt, YELLOW)
    t.rect(-hw + 0.08, b0 + 0.06, hw - 0.08, Lt - 0.06, "#3d4044")
    sd.rect(b0, 0.72, Lt, 1.05, YELLOW)
    # arrow board on two posts, shown lowered flat (its working face up)
    for x in (-0.55, 0.55):
        m.box(3.55, 3.75, x - 0.08, x + 0.08, 1.05, 2.2, DARK)
    arrow_board(m, -0.97, b0 + 0.35, 0.97, Lt - 0.35, 2.2, 2.32)
    # crash cushion deployed behind the truck on a short frame
    m.box(Lt - 0.05, Lt + 0.2, -0.5, 0.5, 0.42, 0.9, DARK)
    c0 = Lt + 0.2
    m.box(c0, L, -0.97, 0.97, 0.32, 0.98, P)
    chevrons(t, -0.97, c0, 0.97, L, c1=BLACK, c2=YELLOW, pitch=0.22)
    t.rect(-0.97, c0, 0.97, L, None, outline=BLACK, width=0.04)
    diag_stripes(sd, c0, 0.32, L, 0.98, BLACK, YELLOW, pitch=0.18)
    chevrons(r, -0.97, 0.32, 0.97, 0.98, c1=BLACK, c2=YELLOW, pitch=0.16)
    for sg in (-1, 1):
        a, b = sorted((sg * 0.97, sg * 0.75))
        lamp(r, a, 0.85, b, 0.96, TAIL)
    stripe(m, 0.12, 2.0, 0.9, 1.04, ORANGE)
    stripe(m, b0, Lt, 0.82, 0.94, ORANGE)
    side_markers(m, b0 + 0.3, Lt - 0.3, 0.74, pitch=1.3)
    wheels(m, hw, 0.38, [(1.1, False), (4.6, True)], width=0.22)
    return m


# ---- third batch: construction and freight (catalog v9) ---------------------------
FRAME_YELLOW = "#f0c400"      # gravel-truck box frame (regulated yellow, approximated)


def _tractor(m: Model, *, hw, color, cab_len=2.3, s_end=6.7, lights=None):
    """Three-axle (6x4) tractor unit: cab-over cab, fuel tanks, fifth-wheel deck."""
    chassis(m, 0.4, s_end, hw)
    cab = truck_cab(m, length=cab_len, hw=hw, floor=1.0, belt=1.9, roof=2.95, color=color,
                    lights=lights)
    m.box(cab["s1"] + 0.1, s_end, -hw + 0.3, hw - 0.3, 0.8, 1.02, DARK)    # deck
    for sg in (-1, 1):
        m.cyl_s(cab["s1"] + 0.2, cab["s1"] + 1.2, sg * (hw - 0.33), 0.68, 0.27, ALU, seg=8)
    m.top.rect(-hw + 0.3, cab["s1"] + 0.1, hw - 0.3, s_end, "#2b2d30")
    m.top.circle(0.0, s_end - 0.9, 0.42, "#3a3d40")                      # fifth wheel
    m.top.circle(0.0, s_end - 0.9, 0.12, "#1e2022")
    m.top.rect(-0.06, s_end - 0.9, 0.06, s_end - 0.35, "#1e2022")
    m.side.circle(cab["s1"] + 0.7, 0.68, 0.27, ALU)
    for d in (0.13, 0.24):                                                 # straps
        m.side.rect(cab["s1"] + 0.2 + d * 2, 0.41, cab["s1"] + 0.24 + d * 2, 0.95, "#5c6166")
    wheels(m, hw, 0.52, [(1.35, False), (s_end - 2.0, True), (s_end - 0.65, True)])
    return cab


def _drum(m: Model, rings, color=P, seg=12, cap_front=None, cap_rear=None):
    """Mixer drum: rings [(s, y_centre, radius), ...] joined by quads, capped."""
    with m._part("drum"):
        rr = []
        for s, yc, r in rings:
            rr.append([(r * math.cos(2 * math.pi * k / seg), yc + r * math.sin(2 * math.pi * k / seg),
                        s) for k in range(seg)])
        for i in range(len(rr) - 1):
            for k in range(seg):
                k2 = (k + 1) % seg
                a = 2 * math.pi * (k + 0.5) / seg
                m._poly([rr[i][k], rr[i][k2], rr[i + 1][k2], rr[i + 1][k]], color,
                        (math.cos(a), math.sin(a), 0))
        m._poly(rr[0], cap_front or color, (0, 0, -1))
        m._poly(rr[-1], cap_rear or color, (0, 0, 1))


def concrete_mixer(i):
    """Ready-mix concrete truck, 3-axle (6x4), ~6 m3 inclined drum with spiral blades,
    rear hopper and chute, generic white / orange livery, ~8.4 x 2.49 x 3.6."""
    L, hw = 8.4, 1.245
    m = Model(i, L)
    chassis(m, 0.4, L - 0.4, hw)
    truck_cab(m, length=2.15, hw=hw, floor=1.0, belt=1.88, roof=2.85, color=WHITE)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    m.box(2.45, 7.7, -0.62, 0.62, 0.8, 1.2, DARK)                             # subframe
    m.box(2.5, 2.9, -0.8, 0.8, 1.2, 2.3, DARK)                                # front pedestal
    m.box(7.25, 7.75, -0.75, 0.75, 1.2, 2.55, DARK)                           # rear pedestal
    m.cyl_y(2.75, 0.0, 2.3, 2.9, 0.28, ALU, seg=8)                            # water tank
    rings = [(3.0, 2.0, 0.72), (3.6, 2.1, 1.06), (5.0, 2.33, 1.18), (6.4, 2.55, 1.0),
             (7.55, 2.74, 0.56)]
    _drum(m, rings, cap_front=DARK)
    DRUM, BAND = "#e3e6e9", ORANGE
    outline = [(-rad, s) for s, _, rad in rings] + [(rad, s) for s, _, rad in reversed(rings)]
    t.poly(outline, shade(DRUM, -0.15))
    t.poly([(x * 0.86, s) for x, s in outline], DRUM)
    for k in range(-4, 16):
        s = 3.0 + k * 0.42
        band = [(-1.2, s), (1.2, s + 0.75), (1.2, s + 0.95), (-1.2, s + 0.2)]
        cp = _clip(band, -1.2, 3.0, 1.2, 7.42)
        if len(cp) >= 3 and k % 2 == 0:
            t.poly(cp, BAND)
    t.line([(0, 3.2), (0, 7.3)], shade(DRUM, 0.5), 0.06)
    side_out = [(s, yc + rad) for s, yc, rad in rings] + [(s, yc - rad) for s, yc, rad in reversed(rings)]
    sd.poly(side_out, DRUM)
    for k in range(-6, 16):
        s = 2.4 + k * 0.42
        if k % 2 == 0:
            cp = _clip([(s, 0.8), (s + 0.2, 0.8), (s + 1.0, 3.6), (s + 0.8, 3.6)], 3.0, 0.8, 7.5, 3.6)
            if len(cp) >= 3:
                sd.poly(cp, BAND)
    # hopper and chute at the rear
    m.box(7.45, 8.0, -0.42, 0.42, 2.85, 3.3, P, front_inset=0.08, rear_inset=0.08,
          side_inset=0.08)
    t.rect(-0.42, 7.45, 0.42, 8.0, "#55595d")
    t.rect(-0.3, 7.55, 0.3, 7.9, "#2b2d30")
    sd.rect(7.45, 2.85, 8.0, 3.3, "#55595d")
    m.box(7.85, L, -0.17, 0.17, 2.2, 2.38, P)
    t.rect(-0.17, 7.85, 0.17, L, ALU, outline=GREY, width=0.02)
    sd.rect(7.85, 2.2, L, 2.38, ALU)
    r.rect(-0.75, 1.2, 0.75, 2.55, DARK)
    r.circle(0, 2.74, 0.56, DRUM)
    r.circle(0, 2.74, 0.3, "#2b2d30")
    r.rect(-0.42, 2.85, 0.42, 3.3, "#55595d")
    r.rect(-0.17, 2.2, 0.17, 2.38, ALU)
    tail_lights(m, hw, 0.95, h=0.2)
    rear_bumper(m, L - 0.35, hw, 0.55, 0.78)
    stripe(m, 0.12, 2.25, 1.05, 1.18, ORANGE)
    wheels(m, hw, 0.52, [(1.3, False), (5.5, True), (6.85, True)])
    return m


def gravel_truck(i):
    """Gravel hauler (砂石車): 6x4 tractor with a two-axle high-sided tipping semi-trailer,
    regulated yellow box frame, tarp bows over a gravel load, ~14.4 x 2.5 x 3.6."""
    L, hw = 14.4, 1.245
    m = Model(i, L)
    cab = _tractor(m, hw=hw, color="#3b6e3f", lights=[AMBER, AMBER])
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    t0, t1, y0, y1 = 3.2, L - 0.25, 1.4, 3.45
    m.box(5.0, L - 0.1, -hw + 0.3, hw - 0.3, 1.05, y0, DARK)                  # trailer frame
    m.box(t0, t1, -hw, hw, y0, y1, P, front=FRAME_YELLOW)
    # plan: yellow frame, gravel load, tarp bows, rolled tarp on the left rim
    t.rect(-hw, t0, hw, t1, FRAME_YELLOW)
    t.rect(-hw + 0.17, t0 + 0.17, hw - 0.17, t1 - 0.17, "#8a8174")
    for k, s in enumerate(frange(t0 + 0.2, t1 - 0.15, 0.17)):
        for j, x in enumerate(frange(-hw + 0.2 + (k % 2) * 0.09, hw - 0.15, 0.18)):
            c = ("#a39a8c", "#6f675c", "#958c7e")[(j + k) % 3]
            t.circle(x, s, 0.055, c)
    for s in frange(t0 + 0.75, t1 - 0.3, 1.05):
        t.rect(-hw + 0.05, s - 0.04, hw - 0.05, s + 0.04, "#2a2a2a")
    t.rect(-hw + 0.17, t0 + 0.17, -hw + 0.32, t1 - 0.17, "#2f4f3a")      # rolled tarp
    # sides: yellow frame with ribs, rear tail gate
    sd.rect(t0, y0, t1, y1, FRAME_YELLOW)
    for s in frange(t0 + 0.6, t1 - 0.2, 0.9):
        sd.rect(s - 0.05, y0 + 0.05, s + 0.05, y1 - 0.05, shade(FRAME_YELLOW, -0.25))
    sd.rect(t0, y1 - 0.12, t1, y1, shade(FRAME_YELLOW, -0.15))
    sd.rect(t0, y0, t1, y0 + 0.15, shade(FRAME_YELLOW, -0.3))
    reflective_tape(sd, t0 + 0.1, t1 - 0.1, y0 + 0.2, h=0.06)
    side_markers(m, t0 + 0.3, t1 - 0.3, y0 + 0.04, pitch=1.6)
    m.box(6.2, 6.4, -hw + 0.35, -hw + 0.45, 0.3, 1.05, DARK)                  # landing legs
    m.box(6.2, 6.4, hw - 0.45, hw - 0.35, 0.3, 1.05, DARK)
    r.rect(-hw, y0, hw, y1, FRAME_YELLOW)
    r.rect(-hw + 0.12, y0 + 0.12, hw - 0.12, y1 - 0.12, shade(FRAME_YELLOW, -0.12))
    for x in frange(-hw + 0.35, hw - 0.2, 0.45):                         # tailgate ribs
        r.rect(x - 0.03, y0 + 0.15, x + 0.03, y1 - 0.15, shade(FRAME_YELLOW, -0.28))
    reflective_tape(r, -hw + 0.12, hw - 0.12, y0 + 0.16, h=0.06, seg=0.25)
    chevrons(r, -hw + 0.02, 0.8, hw - 0.02, 1.25, CHEV_RED, WHITE, pitch=0.12)
    tail_lights(m, hw, 1.25, h=0.14)
    rear_bumper(m, L, hw, 0.8, 1.05)
    m.box(L - 0.6, L - 0.45, -hw + 0.1, hw - 0.1, 0.8, 1.25, P)              # light frame
    wheels(m, hw, 0.52, [(L - 2.6, True), (L - 1.3, True)])
    assert cab
    return m


def tractor_trailer(i):
    """Tractor unit with a skeletal semi-trailer carrying a 40 ft container (12.19 x 2.44
    x 2.59), plain colour, ~16.3 x 2.5 x 4.0."""
    L, hw = 16.3, 1.245
    m = Model(i, L)
    _tractor(m, hw=hw, color=WHITE)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    BOX = "#2f7a8c"
    c0, c1, ch = 3.7, 3.7 + 12.19, 1.4
    m.box(4.6, L - 0.1, -hw + 0.3, hw - 0.3, 1.1, ch, DARK)                   # skeletal chassis
    m.box(c0, c1, -1.22, 1.22, ch, ch + 2.59, P, front=shade(BOX, -0.1))
    t.rect(-1.22, c0, 1.22, c1, BOX)
    t.rect(-1.16, c0 + 0.06, 1.16, c1 - 0.06, shade(BOX, 0.06))
    for s in frange(c0 + 0.3, c1 - 0.1, 0.3):
        t.line([(-1.14, s), (1.14, s)], shade(BOX, -0.12), 0.05)
    for x in (-1.22, 1.06):
        for s in (c0, c1 - 0.16):
            t.rect(x, s, x + 0.16, s + 0.16, "#2a2a2a")
    sd.rect(c0, ch, c1, ch + 2.59, BOX)
    for s in frange(c0 + 0.15, c1 - 0.05, 0.28):
        sd.line([(s, ch + 0.1), (s, ch + 2.49)], shade(BOX, -0.15), 0.04)
    sd.rect(c0, ch, c1, ch + 0.1, shade(BOX, -0.3))
    sd.rect(c0, ch + 2.49, c1, ch + 2.59, shade(BOX, -0.3))
    for s in (c0 + 0.05, c1 - 0.15):                                       # corner posts
        sd.rect(s, ch, s + 0.1, ch + 2.59, shade(BOX, -0.25))
    reflective_tape(sd, c0 + 0.3, c1 - 0.3, ch + 0.13, h=0.05, seg=0.35)
    r.rect(-1.22, ch, 1.22, ch + 2.59, BOX)
    r.line([(0, ch + 0.1), (0, ch + 2.5)], shade(BOX, -0.4), 0.025)
    for x in (-0.85, -0.35, 0.35, 0.85):
        r.line([(x, ch + 0.1), (x, ch + 2.5)], ALU, 0.04)
        r.rect(x - 0.05, ch + 1.1, x + 0.05, ch + 1.2, "#5c6166")         # lock handles
    r.rect(-1.22, ch, 1.22, ch + 0.1, shade(BOX, -0.3))
    reflective_tape(r, -1.15, 1.15, ch + 0.13, h=0.05, seg=0.23)
    for x in (-1.17, 1.12):
        reflective_tape(r, x, x + 0.05, ch + 0.2, h=2.3, seg=0.05)
    m.box(6.0, 6.2, -hw + 0.35, -hw + 0.45, 0.3, 1.1, DARK)                   # landing legs
    m.box(6.0, 6.2, hw - 0.45, hw - 0.35, 0.3, 1.1, DARK)
    tail_lights(m, hw, 0.95, h=0.14)
    rear_bumper(m, L, hw, 0.6, 0.85)
    wheels(m, hw, 0.5, [(L - 3.2, True), (L - 1.95, True), (L - 0.7, True)])
    return m


def box_truck(i):
    """Medium delivery truck (3.5-7 t class, Elf / Canter / Hino 300): cab-over cab, dry
    aluminium box body with roof ribs and a roll-up rear door, ~6.9 x 2.3 x 3.2."""
    L, hw, bhw = 6.9, 0.995, 1.15
    m = Model(i, L)
    chassis(m, 0.3, L - 0.3, hw, 0.38, 0.75)
    truck_cab(m, length=1.85, hw=hw, floor=0.7, belt=1.5, roof=2.25, color=WHITE, slope=0.2,
              chamfer=0.12)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    BOX = "#cfd4d8"
    b0, y0, y1 = 2.05, 0.85, 3.2
    m.box(b0, L - 0.1, -bhw, bhw, y0, y1, P, front=shade(BOX, -0.1))
    t.rect(-bhw, b0, bhw, L - 0.1, shade(BOX, -0.22))
    t.rect(-bhw + 0.06, b0 + 0.05, bhw - 0.06, L - 0.15, BOX)
    for s in frange(b0 + 0.35, L - 0.2, 0.35):
        t.rect(-bhw + 0.06, s - 0.025, bhw - 0.06, s + 0.025, shade(BOX, -0.14))
    t.rect(-bhw + 0.06, b0 + 0.05, bhw - 0.06, b0 + 0.3, "#a9aeb3")              # front cap
    sd.rect(b0, y0, L - 0.1, y1, BOX)
    for s in frange(b0 + 0.6, L - 0.2, 0.6):
        sd.line([(s, y0 + 0.08), (s, y1 - 0.08)], shade(BOX, -0.15), 0.035)
    sd.rect(b0, y0, L - 0.1, y0 + 0.1, shade(BOX, -0.35))
    sd.rect(b0, y1 - 0.08, L - 0.1, y1, shade(BOX, -0.25))
    reflective_tape(sd, b0 + 0.15, L - 0.25, y0 + 0.14, h=0.05)
    side_markers(m, b0 + 0.3, L - 0.4, y0 + 0.02, pitch=1.5)
    r.rect(-bhw, y0, bhw, y1, BOX)
    shutter(r, -bhw + 0.1, y0 + 0.1, bhw - 0.1, y1 - 0.12, base="#bfc4c9")
    reflective_tape(r, -bhw + 0.02, bhw - 0.02, y0 + 0.02, h=0.06, seg=0.23)
    tail_lights(m, hw, 0.62, h=0.16)
    rear_bumper(m, L, hw, 0.4, 0.62)
    wheels(m, hw, 0.4, [(1.1, False), (4.7, True)], width=0.22)
    return m


def forklift(i):
    """Counterbalance forklift (2.5-3 t class), forks forward, overhead guard,
    ~1.2 x 3.7 x 2.15."""
    L, hw = 3.7, 0.6
    m = Model(i, L)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    for c in (t, sd, fr, r):
        c.fill(YELLOW)
    FORK = "#9aa0a6"
    # forks attached to the carriage, carriage on the mast
    for x in (-0.33, 0.21):
        m.box(0.0, 1.1, x, x + 0.12, 0.04, 0.1, P)
        t.rect(x, 0.0, x + 0.12, 1.1, FORK, outline="#5f656b", width=0.015)
        m.box(1.04, 1.1, x, x + 0.12, 0.04, 0.95, FORK)
    m.box(1.06, 1.14, -0.5, 0.5, 0.15, 1.0, P)                                  # carriage
    t.rect(-0.5, 1.06, 0.5, 1.14, "#2a2a2a")
    for x in (-0.42, 0.3):
        m.box(1.14, 1.26, x, x + 0.12, 0.08, 2.15, P)                           # mast rails
        t.rect(x, 1.14, x + 0.12, 1.26, BLACK)
    m.box(1.18, 1.24, -0.3, 0.3, 1.9, 2.0, BLACK)                               # mast cross
    # body, counterweight
    m.box(1.26, 3.0, -0.55, 0.55, 0.22, 1.05, P, front=DARK)
    m.box(2.95, L, -0.58, 0.58, 0.25, 1.2, P, rear_inset=0.08, side_inset=0.04)
    m.box(1.5, 2.3, -0.3, 0.3, 1.05, 1.45, P)                                   # seat
    # overhead guard: four posts and a slatted canopy
    for s0 in (1.42, 2.62):
        for x in (-0.55, 0.47):
            m.box(s0, s0 + 0.08, x, x + 0.08, 1.05, 2.05, BLACK)
    m.box(1.4, 2.72, -0.57, 0.57, 2.05, 2.12, P)
    t.rect(-0.55, 1.26, 0.55, 3.0, YELLOW)
    t.rect(-0.58, 2.95, 0.58, L, shade(YELLOW, -0.08))
    t.rect(-0.5, L - 0.25, 0.5, L - 0.05, "#2a2a2a")
    t.rect(-0.57, 1.4, 0.57, 2.72, BLACK)
    for s in frange(1.52, 2.62, 0.16):
        t.rect(-0.47, s, 0.47, s + 0.09, shade(YELLOW, -0.18))
    sd.rect(1.26, 0.22, L, 1.2, YELLOW)
    sd.rect(2.95, 0.25, L, 1.2, shade(YELLOW, -0.1))
    sd.rect(1.5, 1.05, 2.3, 1.45, "#2a2a2a")
    sd.rect(1.4, 2.05, 2.72, 2.12, BLACK)
    sd.rect(1.14, 0.08, 1.26, 2.15, BLACK)
    sd.rect(0.0, 0.04, 1.1, 0.1, FORK)
    fr.rect(-0.55, 0.22, 0.55, 1.05, YELLOW)
    fr.rect(-0.5, 0.15, 0.5, 1.0, "#2a2a2a")
    r.rect(-0.58, 0.25, 0.58, 1.2, shade(YELLOW, -0.08))
    for sg in (-1, 1):
        a, b = sorted((sg * 0.5, sg * 0.36))
        lamp(r, a, 0.95, b, 1.08, TAIL)
    m.axle(1.6, hw, 0.32, width=0.24, color="#151515")
    m.axle(3.05, hw - 0.04, 0.25, width=0.2, color="#151515")
    return m


def fuel_tanker(i):
    """Road fuel tanker: 6x4 tractor and a three-axle semi-trailer with a white
    elliptical-section tank, green band, top walkway and manholes, blank hazard
    placards, ~13.6 x 2.5 x 3.45."""
    L, hw = 13.6, 1.245
    m = Model(i, L)
    GRN = "#1f6b45"
    _tractor(m, hw=hw, color=GRN)
    t, sd, fr, r = m.top, m.side, m.front, m.rear
    t0, t1 = 3.15, L - 0.3
    m.box(5.0, L - 0.1, -hw + 0.3, hw - 0.3, 1.05, 1.3, DARK)                 # trailer frame
    lo = [(-0.95, t0 + 0.1), (0.95, t0 + 0.1), (0.95, t1 - 0.1), (-0.95, t1 - 0.1)]
    mid = [(-hw, t0), (hw, t0), (hw, t1), (-hw, t1)]
    up = [(-0.85, t0 + 0.12), (0.85, t0 + 0.12), (0.85, t1 - 0.12), (-0.85, t1 - 0.12)]
    m.loft(lo, 1.3, mid, 1.65, P, skip=("top",), front=WHITE, rear=WHITE)
    m.loft(mid, 1.65, mid, 2.85, P, skip=("top", "bottom"), front=WHITE, rear=WHITE)
    m.loft(mid, 2.85, up, 3.3, P, skip=("bottom",), front=WHITE)
    # plan: shaded shoulders, walkway, manholes, rails
    t.rect(-hw, t0, hw, t1, shade(WHITE, -0.12))
    t.rect(-0.85, t0 + 0.12, 0.85, t1 - 0.12, WHITE)
    tread(t, -0.32, t0 + 0.3, 0.32, t1 - 0.3)
    for s in frange(t0 + 1.3, t1 - 0.5, (t1 - t0 - 1.8) / 3):
        hatch(t, 0, s, 0.26, ALU, ring=GRN)
    for x in (-0.5, 0.5):
        t.line([(x, t0 + 0.35), (x, t1 - 0.35)], GRN, 0.05)
    # sides: tank, green band, blank placards
    sd.rect(t0, 1.3, t1, 3.3, WHITE)
    sd.rect(t0, 2.05, t1, 2.4, GRN)
    sd.rect(t0, 2.95, t1, 3.12, GRN)           # on the shoulders: seen from above too
    sd.rect(t0, 1.3, t1, 1.45, shade(WHITE, -0.25))
    sd.rect(t1 - 1.0, 1.6, t1 - 0.55, 1.9, ORANGE, outline="#151515", width=0.02)
    sd.poly([(t1 - 1.6, 1.75), (t1 - 1.35, 2.0), (t1 - 1.1, 1.75), (t1 - 1.35, 1.5)], "#d0021b")
    sd.rect(t0 + 0.6, 1.5, t1 - 2.0, 1.95, None, outline=shade(WHITE, -0.25), width=0.02)
    reflective_tape(sd, t0 + 0.3, t1 - 0.3, 1.47, h=0.05, seg=0.35)
    for s in frange(t0 + 1.0, t1 - 0.5, 2.2):                             # tank bands
        sd.rect(s - 0.03, 1.45, s + 0.03, 3.3, shade(WHITE, -0.1))
    r.rect(-hw, 1.3, hw, 3.3, WHITE)
    r.rect(-hw, 2.05, hw, 2.4, GRN)
    r.rect(-0.85, 2.85, 0.85, 3.3, shade(WHITE, -0.1))
    r.rect(-0.3, 1.55, 0.3, 1.9, ORANGE, outline="#151515", width=0.02)
    r.poly([(-0.85, 1.72), (-0.65, 1.92), (-0.45, 1.72), (-0.65, 1.52)], "#d0021b")
    chevrons(r, -hw + 0.02, 0.75, hw - 0.02, 1.25, CHEV_RED, CHEV_YEL, pitch=0.12)
    m.box(6.0, 6.2, -hw + 0.35, -hw + 0.45, 0.3, 1.05, DARK)
    m.box(6.0, 6.2, hw - 0.45, hw - 0.35, 0.3, 1.05, DARK)
    tail_lights(m, hw, 1.05, h=0.14)
    rear_bumper(m, L, hw, 0.6, 0.85)
    wheels(m, hw, 0.5, [(L - 3.1, True), (L - 1.85, True), (L - 0.6, True)])
    return m


# ---- catalog ---------------------------------------------------------------
# category key -> (zh, en, directory)
CATEGORY_NAMES = {
    "fire": ("臺灣消防", "TW Fire", "fire"),
    "police": ("臺灣警察", "TW Police", "police"),
    "env": ("臺灣環保", "TW Sanitation", "sanitation"),
    "utility": ("臺灣公用事業", "TW Utility", "utility"),
    "works": ("臺灣工程防汛", "TW Public Works", "works"),
    "transport": ("臺灣交通醫療", "TW Transport", "transport"),
    "coastguard": ("臺灣海巡", "TW Coast Guard", "coastguard"),
    "unmanned": ("臺灣無人載具", "TW Unmanned", "unmanned"),
    "command": ("臺灣通訊指揮", "TW Command", "command"),
    "site": ("臺灣現場設施", "TW Site", "site"),
    "civilian": ("臺灣民用車輛", "TW Civilian", "civilian"),
    "freeway": ("臺灣高公局", "TW Freeway Bureau", "freeway"),
    "construction": ("臺灣營建", "TW Construction", "construction"),
    "freight": ("臺灣貨運", "TW Freight", "freight"),
}

# (category, priority, zh, en, file id, builder)
VEHICLES = [
    ("fire", "high", "水箱消防車", "Fire Pumper", "tw-fire-pumper", fire_pumper),
    ("fire", "high", "水庫消防車", "Fire Tanker", "tw-fire-tanker", fire_tanker),
    ("fire", "medium", "小型水箱消防車", "Fire Mini Pumper", "tw-fire-mini-pumper", fire_mini_pumper),
    ("fire", "high", "雲梯消防車", "Fire Ladder", "tw-fire-ladder", fire_ladder),
    ("fire", "medium", "屈折雲梯消防車", "Fire Aerial Platform", "tw-fire-aerial-platform", fire_aerial_platform),
    ("fire", "medium", "化學消防車", "Fire Foam Tender", "tw-fire-foam", fire_foam),
    ("fire", "high", "救助器材車", "Fire Rescue", "tw-fire-rescue", fire_rescue),
    ("fire", "high", "消防救護車", "Fire Ambulance", "tw-fire-ambulance", fire_ambulance),
    ("fire", "medium", "消防指揮車", "Fire Command", "tw-fire-command", fire_command),
    ("fire", "high", "救生艇", "Rescue Boat", "tw-rescue-boat", rescue_boat),
    ("police", "high", "巡邏車", "Police Car", "tw-police-car", police_car),
    ("police", "medium", "巡邏休旅車", "Police SUV", "tw-police-suv", police_suv),
    ("police", "medium", "國道警車", "Highway Police Car", "tw-highway-police-car",
     highway_police_car),
    ("police", "high", "警用機車", "Police Scooter", "tw-police-scooter", police_scooter),
    ("police", "medium", "警用重型機車", "Police Motorcycle", "tw-police-motorcycle", police_motorcycle),
    ("police", "medium", "特勤防護車", "Police SWAT", "tw-police-swat", police_swat),
    ("env", "high", "垃圾車", "Garbage Truck", "tw-garbage-truck", garbage_truck),
    ("env", "medium", "資源回收車", "Recycling Truck", "tw-recycling-truck", recycling_truck),
    ("utility", "high", "臺電高空作業車", "Taipower Bucket Truck", "tw-taipower-bucket-truck", taipower_bucket_truck),
    ("utility", "high", "臺電工程搶修車", "Taipower Service Truck", "tw-taipower-service-truck", taipower_service_truck),
    ("utility", "medium", "臺電吊桿車", "Taipower Crane Truck", "tw-taipower-crane", taipower_crane),
    ("utility", "medium", "臺電發電機車", "Taipower Generator", "tw-taipower-generator", taipower_generator),
    ("utility", "medium", "自來水搶修車", "Water Service Truck", "tw-water-service-truck", water_service_truck),
    ("utility", "medium", "自來水送水車", "Water Tanker", "tw-water-tanker", water_tanker),
    ("works", "high", "移動式抽水機", "Mobile Pump", "tw-mobile-pump", mobile_pump),
    ("works", "medium", "傾卸卡車", "Dump Truck", "tw-dump-truck", dump_truck),
    ("works", "medium", "吊車", "Mobile Crane", "tw-mobile-crane", mobile_crane),
    ("transport", "medium", "市區公車", "City Bus", "tw-city-bus", city_bus),
    ("transport", "medium", "救護車", "Ambulance", "tw-ambulance", ambulance),
    # second batch (catalog v5)
    ("fire", "second", "化災處理車", "Fire Hazmat Unit", "tw-fire-hazmat", fire_hazmat),
    ("fire", "second", "照明車", "Fire Lighting Unit", "tw-fire-lighting", fire_lighting),
    # catalog v12
    ("fire", "second", "後勤照護車", "Fire Support Unit", "tw-fire-support", fire_support),
    ("police", "second", "大型警備車", "Police Bus", "tw-police-bus", police_bus),
    ("police", "second", "拖吊車", "Tow Truck", "tw-tow-truck", police_tow_truck),
    ("env", "second", "掃街車", "Street Sweeper", "tw-street-sweeper", street_sweeper),
    ("env", "second", "抓斗車", "Grab Truck", "tw-grab-truck", grab_truck),
    ("transport", "second", "復康巴士", "Rehab Bus", "tw-rehab-bus", rehab_bus),
    ("coastguard", "second", "巡防艇", "Patrol Boat", "tw-coast-guard-boat", coast_guard_boat),
    ("unmanned", "second", "多旋翼無人機", "Multirotor Drone", "tw-drone-multirotor", drone_multirotor),
    ("command", "second", "行動基地台車", "Mobile Cell Site", "tw-mobile-cell-site", mobile_cell_site),
    ("command", "second", "行動指揮車", "Mobile Command Post", "tw-mobile-command", mobile_command),
    ("site", "second", "指揮帳", "Command Tent", "tw-command-tent", command_tent),
    ("site", "second", "固定式抽水機", "Stationary Pump", "tw-stationary-pump", stationary_pump),
    ("site", "second", "路障", "Road Barrier", "tw-road-barrier", road_barrier),
    # third batch (catalog v9)
    ("civilian", "second", "民用拖吊車", "Civilian Tow Truck", "tw-civilian-tow-truck",
     civilian_tow_truck),
    ("civilian", "second", "計程車", "Taxi", "tw-taxi", taxi),
    ("freeway", "second", "國道巡查車", "Freeway Patrol Truck", "tw-freeway-patrol",
     freeway_patrol),
    ("freeway", "second", "國道緩撞車", "Freeway Crash Cushion Truck", "tw-freeway-tma",
     freeway_tma),
    ("construction", "second", "水泥車", "Concrete Mixer", "tw-concrete-mixer", concrete_mixer),
    ("construction", "second", "砂石車", "Gravel Truck", "tw-gravel-truck", gravel_truck),
    # moved from "works" and the skid loader renamed in catalog v10 (before any release)
    ("construction", "high", "挖土機", "Excavator", "tw-excavator", excavator),
    ("construction", "medium", "小山貓", "Skid Loader", "tw-skid-loader", skid_loader),
    ("freight", "second", "聯結車", "Tractor Trailer", "tw-tractor-trailer", tractor_trailer),
    ("freight", "second", "貨車", "Box Truck", "tw-box-truck", box_truck),
    ("freight", "second", "堆高機", "Forklift", "tw-forklift", forklift),
    ("freight", "second", "油罐車", "Fuel Tanker", "tw-fuel-tanker", fuel_tanker),
]

# Former (category, name) pairs that must keep resolving to a model.  CoT and ATAK's
# own item storage identify a vehicle model only by its category and name, so a rename
# would orphan every existing item.  Listing the old pair here keeps those items working
# and they are saved under the current name from then on.  Never remove an entry once a
# catalog containing it has been distributed.
#
# file id -> [(old category, old name), ...]
ALIASES = {
    # Names used by pre-release test builds (catalog v1)
    "tw-fire-pumper": [("臺灣消防 TW Fire", "水箱消防車"),
                       ("臺灣消防 TW Fire", "TW Fire Pumper")],
    "tw-police-car": [("TW Police", "巡邏車 Police Car")],
}
