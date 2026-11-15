"""Vehicle definitions: one builder function per model.

Each builder makes coarse geometry (boxes, lofts, wheels) and paints four elevation
drawings (plan, side, front, rear; see modelgen) that carry the detail.  The plan
drawing matters most because ATAK's palette icon is an orthographic top view.

Dimensions are metres.  tools/SOURCES.md records what each model is based on and
what is still a guess.  No logos, emblems or text are drawn.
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
    c.rect(u0 + 0.03, v0 + 0.02, u1 - 0.03, v0 + 0.09, shade(base, -0.32))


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


def lamp(c, u0, v0, u1, v1, color):
    c.rect(u0, v0, u1, v1, shade(color, -0.3))
    du, dv = (u1 - u0) * 0.18, (v1 - v0) * 0.2
    c.rect(u0 + du, v0 + dv, u1 - du, v1 - dv, color)


def glass_panel(c, pts, base=GLASS):
    """Opaque glass with a faint diagonal reflection band."""
    c.poly(pts, base)
    us = [p[0] for p in pts]
    vs = [p[1] for p in pts]
    u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
    w = (u1 - u0)
    band = [(u0 + w * 0.15, v1), (u0 + w * 0.32, v1), (u0 + w * 0.2, v0), (u0 + w * 0.03, v0)]
    cp = _clip(band, u0, v0, u1, v1)
    if len(cp) >= 3:
        c.poly(cp, mix(base, GLASS_HI, 0.55))


# ---- geometry helpers --------------------------------------------------------
def chassis(m: Model, s0, s1, hw, y0=0.45, y1=0.8):
    m.box(s0, s1, -hw + 0.15, hw - 0.15, y0, y1, DARK)


def wheels(m: Model, hw, r, axles, width=0.3, arch=True, arch_color="#1d1e20"):
    """axles: list of (s, dual).  Paints wheel-arch shadows on the side drawing."""
    for s, dual in axles:
        if arch:
            m.side.circle(s, r, r + 0.07, arch_color)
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
        fr.rect(x0 + 0.012, y + 0.018, x0 + seg - 0.012, y + h - 0.018, col)
    m.side.rect(s, y, s + depth, y + h, cols[0])


def mirrors(m: Model, s, hw, y, out=0.11, h=0.42, arm_y=None):
    """Truck-style mirrors: arm from the body, head just outside it."""
    arm_y = y + h * 0.7 if arm_y is None else arm_y
    for sg in (-1, 1):
        a, b = sorted((sg * hw, sg * (hw + out)))
        m.box(s + 0.04, s + 0.1, a, b, arm_y, arm_y + 0.05, BLACK)
        a, b = sorted((sg * (hw + out - 0.07), sg * (hw + out)))
        m.box(s, s + 0.14, a, b, y, y + h, BLACK)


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
    m.box(s0 - 0.1, s0 + 0.1, -hw + 0.03, hw - 0.03, floor - 0.3, floor + 0.02, bumper)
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
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.07), sg * (hw - 0.38)))
        lamp(fr, a, floor + 0.08, b, floor + 0.28, LAMP)
        a, b = sorted((sg * (hw - 0.07), sg * (hw - 0.17)))
        fr.rect(a, floor + 0.3, b, floor + 0.38, AMBER)
    # side: doors and windows
    sd = m.side
    sd.rect(s0, floor, s1, roof, color)
    d1 = min(s0 + 1.12, s1 - 0.08)
    glass_panel(sd, [(s0 + 0.04, belt + 0.06), (d1 - 0.07, belt + 0.06),
                     (d1 - 0.07, roof - 0.1), (s0 + slope + 0.06, roof - 0.1)])
    sd.rect(s0 + 0.16, floor + 0.04, d1, roof - 0.05, None, outline=shade(color, -0.35),
            width=0.018)
    sd.line([(d1 - 0.2, belt - 0.12), (d1 - 0.08, belt - 0.12)], "#222222", 0.03)
    if crew and s1 - d1 > 0.6:
        glass_panel(sd, [(d1 + 0.06, belt + 0.06), (s1 - 0.12, belt + 0.06),
                         (s1 - 0.12, roof - 0.1), (d1 + 0.06, roof - 0.1)])
        sd.rect(d1 + 0.02, floor + 0.04, s1 - 0.06, roof - 0.05, None,
                outline=shade(color, -0.35), width=0.018)
        sd.line([(s1 - 0.26, belt - 0.12), (s1 - 0.14, belt - 0.12)], "#222222", 0.03)
    sd.rect(s0 + 0.04, floor + 0.08, s0 + 0.14, floor + 0.18, AMBER)
    if mirror:
        mirrors(m, s0 + 0.18, hw, belt - 0.05)
    if lights:
        light_bar(m, f + 0.05, roof, light_half or (hw3 - 0.12), lights)
    return {"s1": s1, "f": f, "hw3": hw3, "roof": roof}


def box_body(m: Model, s0, s1, hw, y0, y1, color, *, front=DARK):
    """Plain body box with its paint on the plan, side and rear drawings."""
    m.box(s0, s1, -hw, hw, y0, y1, P, front=front)
    m.top.rect(-hw, s0, hw, s1, color)
    m.side.rect(s0, y0, s1, y1, color)
    m.rear.rect(-hw, y0, hw, y1, color)


def stripe(m: Model, s0, s1, y0, y1, color):
    m.side.rect(s0, y0, s1, y1, color)


def tail_lights(m: Model, hw, y, h=0.22, w=0.16):
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.06), sg * (hw - 0.06 - w)))
        lamp(m.rear, a, y, b, y + h, TAIL)
        a2, b2 = sorted((sg * (hw - 0.08 - w), sg * (hw - 0.08 - w - 0.1)))
        m.rear.rect(a2, y + 0.02, b2, y + h - 0.02, AMBER)


def rear_bumper(m: Model, s, hw, y0, y1, color=BUMPER):
    m.box(s - 0.12, s, -hw + 0.04, hw - 0.04, y0, y1, color)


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
    stripe(m, 0.12, L, 1.0, 1.14, WHITE)
    strobes(m, (2.8, 5.0, 7.3), 2.63)
    _fire_rear(m, hw, by0, by1, shutter_top=2.6)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.5, [(1.3, False), (5.3, True)])
    return m


def fire_tanker(i):
    """Three-axle water tanker (>10,000 L), ~10.0 x 2.49 x 3.3."""
    L, hw = 10.0, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.25, hw=hw, floor=1.0, belt=1.95, roof=3.0, color=RED,
              lights=FIRE_BAR)
    # forward locker module, then the tank
    box_body(m, 2.5, 3.6, hw, 0.75, 2.8, RED)
    t0, t1, ty0, ty1 = 3.65, L - 0.15, 0.95, 3.02
    m.box(t0, t1, -hw, hw, ty0, ty1 - 0.4, P, front=DARK)
    m.box(t0, t1, -hw, hw, ty1 - 0.4, ty1, P, side_inset=0.32, front=DARK)
    m.box(L - 0.15, L, -hw + 0.05, hw - 0.05, 0.75, 1.5, P)   # rear pump compartment
    t = m.top
    t.rect(-hw, 2.5, hw, L, RED)
    tread(t, -hw + 0.1, 2.6, hw - 0.1, 3.5)
    # tank top: shaded shoulders, walkway, hatches, rails
    t.rect(-hw, t0, -hw + 0.32, t1, shade(RED, -0.1))
    t.rect(hw - 0.32, t0, hw, t1, shade(RED, -0.1))
    tread(t, -0.36, t0 + 0.1, 0.36, t1 - 0.1)
    for s in (5.3, 8.0):
        hatch(t, 0, s, 0.3, ALU)
    for x in (-0.55, 0.55):
        t.line([(x, t0 + 0.2), (x, t1 - 0.2)], ALU, 0.035)
    # roof monitor at the front of the tank
    m.cyl_y(3.95, 0.0, ty1, ty1 + 0.2, 0.16, DARK, seg=8)
    m.cyl_s(3.35, 4.0, 0.0, ty1 + 0.22, 0.07, CHROME, seg=6)
    sd = m.side
    sd.rect(2.5, 0.75, 3.6, 2.8, RED)
    shutter(sd, 2.6, 1.2, 3.5, 2.65)
    sd.rect(t0, ty0, t1, ty1, RED)
    sd.rect(t0, ty1 - 0.4, t1, ty1, shade(RED, -0.08))
    sd.rect(t0 + 0.2, ty0 + 0.02, t1 - 0.2, ty0 + 0.25, BLACK)  # side hose trough
    stripe(m, 0.12, L, 1.05, 1.2, WHITE)
    strobes(m, (2.65, 6.5, 9.7), 2.9)
    r = m.rear
    r.rect(-hw, ty0, hw, ty1, RED)
    r.rect(-hw + 0.06, 0.75, hw - 0.06, 1.5, shade(RED, -0.2))
    chevrons(r, -hw + 0.02, 0.76, hw - 0.02, 1.35)
    tail_lights(m, hw, 1.45, h=0.22)
    _fire_ladder_access(m, L, hw, 1.5, ty1)
    rear_bumper(m, L, hw, 0.55, 0.78)
    wheels(m, hw, 0.52, [(1.4, False), (6.6, True), (7.95, True)])
    return m


def fire_mini_pumper(i):
    """Narrow-lane mini pumper on a light-truck chassis, ~5.8 x 2.0 x 2.75."""
    L, hw = 5.8, 0.99
    m = Model(i, L)
    chassis(m, 0.3, L - 0.2, hw, 0.35, 0.6)
    truck_cab(m, length=1.75, hw=hw, floor=0.62, belt=1.42, roof=2.2, color=RED,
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
    stripe(m, 0.12, L, 0.72, 0.84, WHITE)
    strobes(m, (2.1, 5.6), 2.36)
    _fire_rear(m, hw, by0, by1, shutter_top=2.32)
    rear_bumper(m, L, hw, 0.38, 0.58)
    wheels(m, hw, 0.37, [(1.05, False), (4.25, True)], width=0.21)
    return m


def fire_ladder(i):
    """32 m class turntable ladder, ladder stowed forward over the cab, ~10.5 x 2.5 x 3.4."""
    L, hw = 10.5, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.35, hw=hw, floor=1.0, belt=1.88, roof=2.85, color=RED, crew=True,
              lights=FIRE_BAR)
    b0, by0, by1 = 2.55, 0.75, 2.0
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd = m.top, m.side
    # body deck, outrigger beams (H pattern), walkways
    tread(t, -hw + 0.06, b0 + 0.05, hw - 0.06, L - 0.05)
    for s in (3.0, 9.6):
        t.rect(-hw, s - 0.18, hw, s + 0.18, shade(RED, -0.15), outline=DARK, width=0.02)
        m.box(s - 0.17, s + 0.17, -hw - 0.06, hw + 0.06, 0.5, 0.82, P)
        sd.rect(s - 0.17, 0.5, s + 0.17, 0.82, shade(RED, -0.15))
        m.front.rect(-hw - 0.06, 0.5, hw + 0.06, 0.82, shade(RED, -0.15))
    # turntable and ladder base
    tt = 7.3
    m.cyl_y(tt, 0.0, by1, 2.3, 1.0, P, seg=12)
    t.circle(0, tt, 1.0, "#4a4d51")
    t.circle(0, tt, 0.92, shade(RED, -0.05))
    m.box(tt - 0.8, tt + 0.6, -0.62, 0.62, 2.3, 2.85, P, rear=RED, front=RED)
    t.rect(-0.62, tt - 0.8, 0.62, tt + 0.6, RED, outline=DARK, width=0.02)
    m.box(tt + 0.3, tt + 0.85, 0.65, 1.1, 2.3, 3.0, P)      # operator console
    t.rect(0.65, tt + 0.3, 1.1, tt + 0.85, "#3a3d40", outline=ALU, width=0.03)
    # ladder stack (two visible sections) resting over the cab
    ls0, ls1 = 0.25, tt + 0.5
    m.box(ls0, ls1, -0.55, 0.55, 2.98, 3.32, P, rear=ALU, front=ALU)
    ladder_plan(t, -0.55, 0.55, ls0, ls1, ALU, gap="#3c3f43", pitch=0.3, rail=0.1)
    ladder_plan(t, -0.43, 0.43, ls0 + 0.1, ls1 - 0.6, SILVER, gap="#3c3f43", pitch=0.3,
                rail=0.07)
    m.box(ls1 - 0.6, ls1 - 0.3, -0.12, 0.12, 2.85, 2.98, DARK)  # ladder rest on turret
    m.box(2.0, 2.2, -0.5, 0.5, 2.85, 2.98, DARK)               # rest above cab
    sd.rect(ls0, 2.98, ls1, 3.32, ALU)
    for s in frange(ls0 + 0.15, ls1, 0.3):
        sd.line([(s, 3.0), (s + 0.15, 3.3)], shade(ALU, -0.35), 0.02)
    sd.rect(tt - 0.8, 2.3, tt + 0.6, 2.85, RED)
    m.front.rect(-0.55, 2.98, 0.55, 3.32, ALU)
    m.rear.rect(-0.62, 2.3, 0.62, 2.85, RED)
    for a, b in ((2.7, 3.8), (3.95, 5.2), (5.35, 6.4), (8.1, 9.35)):
        shutter(sd, a, 1.0, b, 1.9)
    stripe(m, 0.12, L, 1.0, 1.12, WHITE)
    m.side.rect(0.12, 1.0, 2.45, 1.12, WHITE)
    _fire_rear(m, hw, by0, by1)
    rear_bumper(m, L, hw, 0.55, 0.78)
    wheels(m, hw, 0.52, [(1.4, False), (5.9, True), (7.25, True)])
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
    stripe(m, 0.12, L, 1.0, 1.12, WHITE)
    _fire_rear(m, hw, by0, by1)
    rear_bumper(m, L, hw, 0.55, 0.78)
    wheels(m, hw, 0.52, [(1.4, False), (6.5, True), (7.85, True)])
    return m


def fire_foam(i):
    """Chemical (foam) tender: water + foam tanks, large roof monitor, ~8.6 x 2.49 x 3.35."""
    L, hw = 8.6, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.35, hw=hw, floor=1.0, belt=1.9, roof=2.9, color=RED, crew=True,
              lights=FIRE_BAR)
    b0, by0, by1 = 2.55, 0.8, 2.9
    box_body(m, b0, L, hw, by0, by1, RED)
    t, sd = m.top, m.side
    tread(t, -hw + 0.08, b0 + 0.08, hw - 0.08, L - 0.08)
    # foam tank hatch (yellow ring), water hatch, monitor platform
    hatch(t, -0.55, 6.7, 0.3, ALU, ring=YELLOW)
    hatch(t, 0.55, 6.7, 0.3, ALU)
    t.rect(-0.9, b0 + 0.15, 0.9, b0 + 1.45, "#4a4d51", outline=ALU, width=0.04)
    m.cyl_y(3.3, 0.0, by1, by1 + 0.25, 0.3, P, seg=10)
    t.circle(0, 3.3, 0.3, DARK)
    t.circle(0, 3.3, 0.18, CHROME)
    m.cyl_s(1.9, 3.35, 0.0, by1 + 0.33, 0.09, CHROME, seg=6, cap=DARK)
    m.box(1.75, 1.95, -0.14, 0.14, by1 + 0.2, by1 + 0.46, DARK)     # nozzle
    m.cyl_s(b0 + 1.8, L - 0.3, -0.85, by1 + 0.1, 0.1, BLACK, seg=6, cap=GREY)
    m.cyl_s(b0 + 1.8, L - 0.3, 0.85, by1 + 0.1, 0.1, BLACK, seg=6, cap=GREY)
    m.front.rect(-hw, 3.01, hw, by1, RED)
    m.front.rect(-0.3, by1, 0.3, by1 + 0.25, DARK)
    for a, b in ((2.75, 3.95), (4.1, 4.8), (5.85, 7.0), (7.15, 8.45)):
        shutter(sd, a, 1.3, b, 2.75)
    louvres(sd, 4.95, 1.3, 5.7, 2.75, shade(RED, -0.1), pitch=0.08)
    stripe(m, 0.12, L, 1.05, 1.18, WHITE)
    stripe(m, b0, L, 1.18, 1.24, YELLOW)
    strobes(m, (2.8, 5.3, 8.4), 2.79)
    _fire_rear(m, hw, by0, by1, shutter_top=2.75)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.52, [(1.35, False), (5.6, True)])
    return m


def fire_rescue(i):
    """Rescue equipment truck: tall box body, full-height shutters, light mast, ~8.5 x 2.49 x 3.45."""
    L, hw = 8.5, 1.24
    m = Model(i, L)
    chassis(m, 0.4, L - 0.3, hw)
    truck_cab(m, length=2.35, hw=hw, floor=1.0, belt=1.9, roof=2.9, color=RED, crew=True,
              lights=FIRE_BAR)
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
    stripe(m, 0.12, L, 1.0, 1.13, WHITE)
    strobes(m, (2.7, 5.5, 8.3), 3.1)
    _fire_rear(m, hw, by0, by1, shutter_top=3.05)
    rear_bumper(m, L, hw, 0.55, 0.8)
    wheels(m, hw, 0.52, [(1.35, False), (5.55, True)])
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
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.1), sg * (hw - 0.42)))
        lamp(fr, a, belt - 0.3, b, belt - 0.12, LAMP)
    r.rect(-hw, 0, hw, floor + 0.12, BUMPER)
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
    mirrors(m, nose + 0.02, hw, belt + 0.02, out=0.16, h=0.26)
    return gl, gu


def _ambulance(i, L, hw, roof, livery):
    m = Model(i, L)
    floor, belt = 0.32, 1.05
    _van(m, L, hw, floor=floor, belt=belt, roof=roof, color=WHITE, nose=0.85, ws=1.55)
    t, sd, r = m.top, m.side, m.rear
    # roof: rear strobes, ventilation hatch, air-conditioning unit
    t.rect(-hw + 0.12, 1.75, hw - 0.12, L - 0.12, None, outline=shade(WHITE, -0.12),
           width=0.02)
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

    return _ambulance(i, L, hw, 2.2, livery)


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
    sd.rect(0.1, 0.62, L - 0.1, 0.72, WHITE)
    m.cyl_y(cab_end - 0.3, 0.55, roof, roof + 0.45, 0.02, DARK, seg=5)   # radio antenna
    light_bar(m, ws1 + 0.15, roof, hr - 0.1, FIRE_BAR, depth=0.26, h=0.1)
    mirrors(m, ws0 + 0.05, hw, belt + 0.02, out=0.13, h=0.2)
    wheels(m, hw, 0.39, [(0.95, False), (4.05, False)], width=0.26)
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
    r.rect(-0.19, 0.2, 0.19, 0.95, BLACK)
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
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.06), sg * (hw - 0.42)))
        lamp(fr, a, belt - 0.18, b, belt - 0.05, LAMP)
    fr.rect(-hw, 0, hw, floor + 0.05, BUMPER)
    r.rect(-hw, floor, hw, belt, tail_col)
    glass_panel(r, [(-hb + 0.05, belt + 0.03), (hb - 0.05, belt + 0.03), (hr - 0.04, roof - 0.04),
                    (-hr + 0.04, roof - 0.04)])
    for sg in (-1, 1):
        a, b = sorted((sg * (hw - 0.04), sg * (hw - 0.4)))
        lamp(r, a, belt - 0.2, b, belt - 0.06, TAIL)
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
    t.rect(-hw + 0.25, 0.15, hw - 0.25, 1.7, NAVY, outline=shade(NAVY, 0.15), width=0.02)
    louvres(t, -0.6, 0.25, 0.6, 0.6, shade(NAVY, -0.25), pitch=0.06, vertical=True)
    # windscreen slots on the sloped front
    glass_panel(t, [(-hw + 0.2, 1.75), (-0.06, 1.75), (-0.06, 2.25), (-hw + 0.2, 2.25)])
    glass_panel(t, [(0.06, 1.75), (hw - 0.2, 1.75), (hw - 0.2, 2.25), (0.06, 2.25)])
    glass_panel(fr, [(-hw + 0.25, 1.75), (-0.06, 1.75), (-0.06, 2.35), (-hw + 0.25, 2.35)])
    glass_panel(fr, [(0.06, 1.75), (hw - 0.25, 1.75), (hw - 0.25, 2.35), (0.06, 2.35)])
    # roof: turret hatch ring, light bar, rails, rear hatch
    t.rect(-hw + 0.1, 2.3, hw - 0.1, L - 0.05, shade(NAVY, 0.06))
    for x in (-hw + 0.18, hw - 0.18):
        t.line([(x, 2.5), (x, L - 0.2)], shade(NAVY, -0.35), 0.04)
    m.cyl_y(4.0, 0.0, 2.55, 2.75, 0.5, P, seg=10)
    t.circle(0, 4.0, 0.5, "#2b2f36")
    t.circle(0, 4.0, 0.42, shade(NAVY, 0.1))
    t.line([(-0.4, 4.0), (0.4, 4.0)], "#111111", 0.03)
    hatch(t, 0, 5.4, 0.3, shade(NAVY, 0.08))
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
    mirrors(m, 1.75, hw, 1.4, out=0.14, h=0.3)
    wheels(m, hw, 0.5, [(1.15, False), (4.75, True)], width=0.3)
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
    for s in frange(t0 + 1.4, t1 - 0.3, 1.4):
        t.line([(-hw, s), (hw, s)], "#9aa0a6", 0.03)
    tread(t, -0.3, t0 + 0.3, 0.3, t1 - 0.3, base="#a7adb3")
    for s in (3.3, 6.4):
        hatch(t, 0, s, 0.27, "#c9ced3")
    for x in (-0.45, 0.45):
        t.line([(x, t0 + 0.3), (x, t1 - 0.3)], "#7d8388", 0.03)
    for y0, y1, col in ((ty0, ty0 + 0.3, "#a6acb2"), (ty0 + 0.3, ty1 - 0.6, "#d0d4d8"),
                        (ty1 - 0.6, ty1 - 0.35, "#e4e7ea"), (ty1 - 0.35, ty1, "#c3c8cd")):
        sd.rect(t0, y0, t1, y1, col)
        r.rect(-hw, y0, hw, y1, col)
    sd.rect(t0, ty0 + 0.5, t1, ty0 + 0.7, WATER_BLUE)
    for s in frange(t0 + 1.4, t1 - 0.3, 1.4):
        sd.line([(s, ty0), (s, ty1)], "#9aa0a6", 0.03)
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
    louvres(sd, us0 + 2.4, 1.4, us0 + 3.3, 2.0, shade(YELLOW, -0.25), pitch=0.08)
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
    t.rect(-0.05, 0.0, 0.85, c1 - 1.6, CW, outline="#5f656b", width=0.04)
    for k, s in enumerate((0.35, 2.6, 5.0, 7.3)):
        t.rect(-0.05 + 0.04 * k, s, 0.85 - 0.04 * k, c1 - 1.6, mix(CW, GREY, 0.12 * k),
               outline="#5f656b", width=0.03)
    chevrons(t, -0.05, 0.0, 0.85, 0.35, CHEV_RED, WHITE, pitch=0.1)
    t.rect(0.25, 0.35, 0.55, 0.9, DARK)                  # hook block stowed
    t.rect(0.3, tt - 0.9, 0.5, tt + 0.6, CHROME)         # derrick cylinder
    sd.rect(0.0, 2.6, c1 - 1.6, 3.4, CW)
    sd.rect(0.0, 3.25, c1 - 1.6, 3.32, STR)
    for s in (2.6, 5.0, 7.3):
        sd.line([(s, 2.6), (s, 3.4)], "#9aa0a6", 0.04)
    sd.rect(0.0, 2.6, 0.35, 3.4, "#3a3d40")
    fr.rect(-0.05, 2.6, 0.85, 3.4, "#3a3d40")
    m.box(tt - 0.3, tt + 0.3, 0.15, 0.55, 1.75, 2.6, CHROME)
    chevrons(r, -hw + 0.05, 0.77, hw - 0.05, 1.53, CHEV_RED, WHITE, pitch=0.14)
    wheels(m, hw, 0.66, [(c0 + 2.2, False), (c0 + 6.1, False)], width=0.5)
    return m


# ---- transport and medical --------------------------------------------------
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
    t.rect(-hw, 0.25, -hw + 0.07, L - 0.15, "#3aaa35")
    t.rect(hw - 0.07, 0.25, hw, L - 0.15, "#3aaa35")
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

    return _ambulance(i, L, hw, 2.48, livery)


# ---- catalog ---------------------------------------------------------------
# category key -> (zh, en, directory)
CATEGORY_NAMES = {
    "fire": ("臺灣消防", "TW Fire", "fire"),
    "police": ("臺灣警察", "TW Police", "police"),
    "env": ("臺灣環保", "TW Sanitation", "sanitation"),
    "utility": ("臺灣公用事業", "TW Utility", "utility"),
    "works": ("臺灣工程防汛", "TW Public Works", "works"),
    "transport": ("臺灣交通醫療", "TW Transport", "transport"),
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
    ("works", "high", "挖土機", "Excavator", "tw-excavator", excavator),
    ("works", "medium", "小型鏟裝機", "Skid Loader", "tw-skid-loader", skid_loader),
    ("works", "medium", "傾卸卡車", "Dump Truck", "tw-dump-truck", dump_truck),
    ("works", "medium", "吊車", "Mobile Crane", "tw-mobile-crane", mobile_crane),
    ("transport", "medium", "市區公車", "City Bus", "tw-city-bus", city_bus),
    ("transport", "medium", "救護車", "Ambulance", "tw-ambulance", ambulance),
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
