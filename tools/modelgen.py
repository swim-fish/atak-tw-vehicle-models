"""Low-poly vehicle model builder for the ATAK Vehicle Models palette.

Conventions (see atak_docs/docs/atak-3d-models/vehicle-model-requirements.zh-TW.md):
  * COLLADA 1.4.1, Y_UP, 1 unit = 1 metre
  * nose towards -Z, right side +X, lowest point at Y = 0
  * one mesh, one material, one power-of-two PNG diffuse texture (512 x 512)
  * no translucency: every texel is opaque

Model code works in "vehicle coordinates": s = distance from the nose towards the
tail (metres), x = right, y = up.  The builder converts s to Z so the footprint is
centred on the origin.

Texturing
---------
Every polygon uses one of two kinds of material:

* a flat colour swatch ("#rrggbb"), stored as a 16 x 16 px cell in the top band of
  the atlas (the original API, used for tyres, chassis, hidden faces);
* a projected painting ("@", or "@top" / "@side" / "@front" / "@rear" to force one).
  Each model owns four elevation drawings that are painted with Pillow in metric
  coordinates and packed into the rest of the atlas:

      top    plan view seen from above, u = x (right), v = s (nose -> tail)
      side   side elevation, u = s, v = y (up); shared by the left and right sides
      front  front elevation, u = x, v = y
      rear   rear elevation, u = x, v = y

  A projected polygon takes its UVs by orthographic projection onto the drawing that
  matches its dominant normal ("@") or the forced one.  The drawings therefore show
  what is seen from that direction, and the geometry only has to give the shape.
"""
from __future__ import annotations

import io
import math
import zlib

from PIL import Image, ImageDraw

from meshdata import CANVASES, atlas_uv, dae_bytes, zip_bytes

ATLAS = 512
CELL = 16
SW_COLS = ATLAS // CELL
SW_ROWS = 2                       # swatch band: 64 colours in the top 32 px
SW_BAND = SW_ROWS * CELL
PAD = 4                           # bleed around painted regions (mipmap safety)
SS = 4                            # supersampling factor for painted regions
MAX_DENSITY = 64.0                # px per metre ceiling for painted regions
P = "@"                           # projected material, dominant-normal canvas
UNDER = "#202224"                 # colour for downward faces drawn with "@"


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    """Blend colour a towards b by t (0..1)."""
    ca, cb = _hex(a), _hex(b)
    return "#%02x%02x%02x" % tuple(round(ca[k] + (cb[k] - ca[k]) * t) for k in range(3))


def shade(c: str, f: float) -> str:
    """Darken (f < 0) or lighten (f > 0) a colour by |f| (0..1)."""
    return mix(c, "#000000", -f) if f < 0 else mix(c, "#ffffff", f)


class Canvas:
    """Recorder of drawing operations in metric coordinates (see module docstring).

    Operations are replayed at the final pixel density when the atlas is built, so
    the painting code does not need to know the texture resolution.
    """

    def __init__(self, name: str, bg: str = "#808080"):
        self.name = name
        self.bg = bg
        self.ops: list[tuple] = []

    def fill(self, color: str):
        self.bg = color

    def rect(self, u0, v0, u1, v1, fill=None, outline=None, width=0.0):
        self.ops.append(("rect", (u0, v0, u1, v1), fill, outline, width))

    def poly(self, pts, fill=None, outline=None, width=0.0):
        self.ops.append(("poly", tuple(pts), fill, outline, width))

    def ellipse(self, cu, cv, ru, rv, fill=None, outline=None, width=0.0):
        self.ops.append(("ellipse", (cu - ru, cv - rv, cu + ru, cv + rv), fill, outline, width))

    def circle(self, cu, cv, r, fill=None, outline=None, width=0.0):
        self.ellipse(cu, cv, r, r, fill, outline, width)

    def line(self, pts, fill, width=0.03):
        self.ops.append(("line", tuple(pts), fill, None, width))

    # ---- replay ----------------------------------------------------------
    def render(self, ext, density) -> Image.Image:
        """Paint into an RGB image covering ext = (u0, u1, v0, v1, flip_v)."""
        u0, u1, v0, v1, flip = ext
        w = max(4, math.ceil((u1 - u0) * density))
        h = max(4, math.ceil((v1 - v0) * density))
        sx, sy = w * SS / (u1 - u0), h * SS / (v1 - v0)

        def px(u, v):
            return ((u - u0) * sx, ((v1 - v) if flip else (v - v0)) * sy)

        img = Image.new("RGB", (w * SS, h * SS), _hex(self.bg))
        d = ImageDraw.Draw(img)
        for kind, geo, fill, outline, width in self.ops:
            f = _hex(fill) if fill else None
            o = _hex(outline) if outline else None
            lw = max(1, round(width * sx)) if width else 0
            if kind in ("rect", "ellipse"):
                a, b = px(geo[0], geo[1]), px(geo[2], geo[3])
                box = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                fn = d.rectangle if kind == "rect" else d.ellipse
                fn(box, fill=f, outline=o, width=lw if o else 0)
            elif kind == "poly":
                pts = [px(u, v) for u, v in geo]
                d.polygon(pts, fill=f, outline=o, width=lw if o else 1)
            elif kind == "line":
                pts = [px(u, v) for u, v in geo]
                d.line(pts, fill=f, width=max(1, lw), joint="curve")
        return img.resize((w, h), Image.Resampling.BOX)


class _Part:
    """Context manager grouping the polygons of one primitive call (see Model.parts)."""

    def __init__(self, model: "Model", kind: str, params: dict):
        self.m, self.kind, self.params = model, kind, params

    def __enter__(self):
        m = self.m
        if m._depth == 0:
            m.parts.append({"kind": self.kind, **self.params})
            m._cur = len(m.parts) - 1
        m._depth += 1

    def __exit__(self, *exc):
        self.m._depth -= 1
        if self.m._depth == 0:
            self.m._cur = None


class Model:
    def __init__(self, model_id: str, length: float):
        self.id = model_id
        self.length = length
        self.colors: dict[str, int] = {}
        self.verts: dict[tuple, int] = {}
        self.vlist: list[tuple] = []
        self.tris: list[tuple[int, int, int]] = []
        self.canvas = {n: Canvas(n, "#3a3d40") for n in CANVASES}
        self._final: dict[int, tuple] = {}
        # Construction record for the Blender refinement stage: every outermost
        # primitive call (box, loft, wheel, cylinder, panel, bare poly) is one part, and
        # every polygon remembers its part and material.
        self.parts: list[dict] = []
        self.polys: list[tuple[list[int], int]] = []
        self._depth = 0
        self._cur = None

    def _part(self, kind: str, **params) -> _Part:
        return _Part(self, kind, params)

    @property
    def top(self) -> Canvas:
        return self.canvas["top"]

    @property
    def side(self) -> Canvas:
        return self.canvas["side"]

    @property
    def front(self) -> Canvas:
        return self.canvas["front"]

    @property
    def rear(self) -> Canvas:
        return self.canvas["rear"]

    # ---- geometry --------------------------------------------------------
    def _z(self, s: float) -> float:
        return s - self.length / 2.0

    def _vert(self, p, n, mat, a, b) -> int:
        key = (round(p[0], 4), round(p[1], 4), round(p[2], 4),
               round(n[0], 3), round(n[1], 3), round(n[2], 3), mat,
               round(a, 4), round(b, 4))
        i = self.verts.get(key)
        if i is None:
            i = len(self.vlist)
            self.verts[key] = i
            self.vlist.append(key)
        return i

    def poly(self, pts, color: str, outward):
        """Add a convex polygon given in (x, y, s); wound to face `outward` (x, y, z).

        `color` is a swatch colour or a projected material ("@", "@top", ...).
        """
        with self._part("poly"):
            self._poly(pts, color, outward)

    def _poly(self, pts, color: str, outward):
        self._final = {}
        p = [(q[0], q[1], self._z(q[2])) for q in pts]
        a, b, c = p[0], p[1], p[2]
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        ln = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
        if ln < 1e-9:
            return
        n = (n[0] / ln, n[1] / ln, n[2] / ln)
        if n[0] * outward[0] + n[1] * outward[1] + n[2] * outward[2] < 0:
            p.reverse()
            n = (-n[0], -n[1], -n[2])
        color = color.lower()
        if color.startswith("@"):
            cv = color[1:]
            if not cv:
                ax, ay, az = abs(n[0]), abs(n[1]), abs(n[2])
                if ay >= ax and ay >= az:
                    cv = "top" if n[1] > 0 else ""
                elif ax >= az:
                    cv = "side"
                else:
                    cv = "front" if n[2] < 0 else "rear"
            if not cv:
                mat, proj = UNDER, None
            else:
                mat, proj = cv, cv
        else:
            if color not in self.colors:
                if len(self.colors) >= SW_COLS * SW_ROWS:
                    raise ValueError("too many colours for the atlas")
                self.colors[color] = len(self.colors)
            mat, proj = color, None
        if mat == UNDER and UNDER not in self.colors:
            self.colors[UNDER] = len(self.colors)
        idx = []
        for q in p:
            s = q[2] + self.length / 2.0
            if proj == "top":
                ua, ub = q[0], s
            elif proj == "side":
                ua, ub = s, q[1]
            elif proj in ("front", "rear"):
                ua, ub = q[0], q[1]
            else:
                ua, ub = 0.0, 0.0
            idx.append(self._vert(q, n, mat, ua, ub))
        self.polys.append((idx, self._cur))
        for k in range(1, len(idx) - 1):
            self.tris.append((idx[0], idx[k], idx[k + 1]))

    def box(self, s0, s1, x0, x1, y0, y1, color, **kw):
        """Axis-aligned box; see _box."""
        with self._part("box", s0=s0, s1=s1, x0=x0, x1=x1, y0=y0, y1=y1):
            self._box(s0, s1, x0, x1, y0, y1, color, **kw)

    def _box(self, s0, s1, x0, x1, y0, y1, color, *, top=None, front=None, rear=None,
            sides=None, bottom=None, front_inset=0.0, rear_inset=0.0, side_inset=0.0,
            skip=()):
        """Axis-aligned box; the top face may be inset to form a frustum.

        front_inset / rear_inset shorten the top along s; side_inset narrows it.
        Per-face colours default to `color`.  `skip` lists faces to omit.
        """
        ts0, ts1 = s0 + front_inset, s1 - rear_inset
        tx0, tx1 = x0 + side_inset, x1 - side_inset
        b = [(x0, y0, s0), (x1, y0, s0), (x1, y0, s1), (x0, y0, s1)]
        t = [(tx0, y1, ts0), (tx1, y1, ts0), (tx1, y1, ts1), (tx0, y1, ts1)]
        faces = {
            "top": (t, top or color, (0, 1, 0)),
            "bottom": (b, bottom or (UNDER if color.startswith("@") else color), (0, -1, 0)),
            "front": ([b[0], b[1], t[1], t[0]], front or color, (0, 0, -1)),
            "rear": ([b[3], b[2], t[2], t[3]], rear or color, (0, 0, 1)),
            "left": ([b[0], b[3], t[3], t[0]], sides or color, (-1, 0, 0)),
            "right": ([b[1], b[2], t[2], t[1]], sides or color, (1, 0, 0)),
        }
        for name, (pts, col, out) in faces.items():
            if name not in skip:
                self.poly(pts, col, out)

    def loft(self, lower, y0, upper, y1, color=P, **kw):
        """Extrusion between two outlines; see _loft."""
        with self._part("loft", y0=y0, y1=y1):
            self._loft(lower, y0, upper, y1, color, **kw)

    def _loft(self, lower, y0, upper, y1, color=P, *, top=None, bottom=None, rear=None,
             front=None, skip=()):
        """Extrude between two convex (x, s) outlines with the same vertex count.

        Side quads take `color`, except those facing mostly forward / backward, which
        take `front` / `rear` when given.  `skip` may contain 'top' and 'bottom'.
        """
        n = len(lower)
        cx = sum(p[0] for p in lower) / n
        cs = sum(p[1] for p in lower) / n
        lo = [(x, y0, s) for x, s in lower]
        hi = [(x, y1, s) for x, s in upper]
        if "top" not in skip:
            self.poly(hi, top or color, (0, 1, 0))
        if "bottom" not in skip:
            self.poly(lo, bottom or (UNDER if color.startswith("@") else color), (0, -1, 0))
        for k in range(n):
            k2 = (k + 1) % n
            mx = (lower[k][0] + lower[k2][0] + upper[k][0] + upper[k2][0]) / 4 - cx
            ms = (lower[k][1] + lower[k2][1] + upper[k][1] + upper[k2][1]) / 4 - cs
            ex, es = lower[k2][0] - lower[k][0], lower[k2][1] - lower[k][1]
            col = color
            if abs(ex) > 2.0 * abs(es):           # edge runs across the vehicle
                if ms < 0 and front:
                    col = front
                elif ms > 0 and rear:
                    col = rear
            quad = [lo[k], lo[k2], hi[k2], hi[k]]
            if (abs(quad[2][0] - quad[3][0]) < 1e-6 and abs(quad[2][2] - quad[3][2]) < 1e-6):
                quad = quad[:3]
            self.poly(quad, col, (mx, 0, ms))

    def panel(self, face, a0, a1, b0, b1, at, color, eps=0.012):
        """Flat decal; see _panel."""
        with self._part("panel", face=face):
            self._panel(face, a0, a1, b0, b1, at, color, eps)

    def _panel(self, face, a0, a1, b0, b1, at, color, eps=0.012):
        """Flat decal on an axis-aligned face, offset `eps` outwards.

        face: 'top' (a = s, b = x, at = y), 'left'/'right' (a = s, b = y, at = x),
              'front'/'rear' (a = x, b = y, at = s).
        """
        if face == "top":
            y = at + eps
            self.poly([(b0, y, a0), (b1, y, a0), (b1, y, a1), (b0, y, a1)], color, (0, 1, 0))
        elif face in ("left", "right"):
            sg = -1 if face == "left" else 1
            x = at + sg * eps
            self.poly([(x, b0, a0), (x, b0, a1), (x, b1, a1), (x, b1, a0)], color, (sg, 0, 0))
        else:
            sg = -1 if face == "front" else 1
            s = at + sg * eps
            self.poly([(a0, b0, s), (a1, b0, s), (a1, b1, s), (a0, b1, s)], color, (0, 0, sg))

    def swatch(self, color: str) -> str:
        """Register a flat colour in the atlas swatch band without drawing anything
        (colours used only by parts the Blender stage rebuilds, e.g. wheel centres)."""
        color = color.lower()
        if color not in self.colors:
            if len(self.colors) >= SW_COLS * SW_ROWS:
                raise ValueError("too many colours for the atlas")
            self.colors[color] = len(self.colors)
        return color

    def wheel(self, s, x, radius, width, color="#1a1a1a", hub="#9a9da0", seg=10,
              rim="#55585c", wall=None, centre=None):
        """Wheel; see _wheel.  Recorded with its parameters so it can be rebuilt.

        `wall` is the sidewall tone (default: the tyre colour lightened a little),
        `centre` the hub centre cap (default: the hub colour darkened).
        """
        wall = self.swatch(wall or shade(color, 0.1))
        centre = self.swatch(centre or shade(hub, -0.2))
        with self._part("wheel", z=self._z(s), x=x, radius=radius, width=width,
                        color=color.lower(), hub=hub.lower(), rim=rim.lower(), seg=seg,
                        wall=wall, centre=centre):
            self._wheel(s, x, radius, width, color, hub, seg, rim, wall)

    def _wheel(self, s, x, radius, width, color="#1a1a1a", hub="#9a9da0", seg=10,
              rim="#55585c", wall=None):
        """Wheel centred at (x, radius, s); `x` is the outer face position (signed)."""
        sg = 1 if x >= 0 else -1
        xo, xi = x, x - sg * width
        ring_o, ring_i = [], []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            dy, ds = radius * math.cos(a), radius * math.sin(a)
            ring_o.append((xo, radius + dy, s + ds))
            ring_i.append((xi, radius + dy, s + ds))
        for k in range(seg):
            k2 = (k + 1) % seg
            mid_a = 2 * math.pi * (k + 0.5) / seg
            out = (0, math.cos(mid_a), math.sin(mid_a))
            self.poly([ring_o[k], ring_o[k2], ring_i[k2], ring_i[k]], color, out)
        self.poly(ring_o, color, (sg, 0, 0))
        if xi * xo <= 0:          # single centred wheel (two-wheelers): cap both faces
            self.poly(ring_i, color, (-sg, 0, 0))
            for f in (0.66, 0.5):
                ring = [(xi - sg * 0.006 * (2 if f == 0.5 else 1), radius + (q[1] - radius) * f,
                         s + (q[2] - s) * f) for q in ring_o]
                self.poly(ring, rim if f > 0.6 else hub, (-sg, 0, 0))
        if wall:                  # sidewall tone between the tread and the rim
            wall_ring = [(xo + sg * 0.003, radius + (q[1] - radius) * 0.92,
                          s + (q[2] - s) * 0.92) for q in ring_o]
            self.poly(wall_ring, wall, (sg, 0, 0))
        rim_ring = [(xo + sg * 0.006, radius + (q[1] - radius) * 0.66, s + (q[2] - s) * 0.66)
                    for q in ring_o]
        self.poly(rim_ring, rim, (sg, 0, 0))
        hub_ring = [(xo + sg * 0.012, radius + (q[1] - radius) * 0.5, s + (q[2] - s) * 0.5)
                    for q in ring_o]
        self.poly(hub_ring, hub, (sg, 0, 0))

    def axle(self, s, half_width, radius, width=0.28, dual=False, **kw):
        w = width * (1.9 if dual else 1.0)
        self.wheel(s, half_width, radius, w, **kw)
        self.wheel(s, -half_width, radius, w, **kw)

    def cyl_y(self, s, x, y0, y1, radius, color, seg=8, top=None):
        """Vertical cylinder; see _cyl_y."""
        with self._part("cyl_y", z=self._z(s), x=x, y0=y0, y1=y1, radius=radius,
                        color=color.lower(), top=(top or color).lower(), seg=seg):
            self._cyl_y(s, x, y0, y1, radius, color, seg, top)

    def _cyl_y(self, s, x, y0, y1, radius, color, seg=8, top=None):
        """Vertical cylinder (masts, beacons)."""
        topr, bot = [], []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            dx, ds = radius * math.cos(a), radius * math.sin(a)
            bot.append((x + dx, y0, s + ds))
            topr.append((x + dx, y1, s + ds))
        for k in range(seg):
            k2 = (k + 1) % seg
            mid_a = 2 * math.pi * (k + 0.5) / seg
            self.poly([bot[k], bot[k2], topr[k2], topr[k]], color,
                      (math.cos(mid_a), 0, math.sin(mid_a)))
        self.poly(topr, top or color, (0, 1, 0))

    def cyl_s(self, s0, s1, x, y, radius, color, seg=10, caps=True, cap=None):
        """Cylinder along the length axis; see _cyl_s."""
        with self._part("cyl_s", z0=self._z(s0), z1=self._z(s1), x=x, y=y,
                        radius=radius, color=color.lower(),
                        cap=(cap or color).lower(), caps=caps, seg=seg):
            self._cyl_s(s0, s1, x, y, radius, color, seg, caps, cap)

    def _cyl_s(self, s0, s1, x, y, radius, color, seg=10, caps=True, cap=None):
        """Cylinder along the length axis (tanks, hoses, booms)."""
        r0, r1 = [], []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            dx, dy = radius * math.cos(a), radius * math.sin(a)
            r0.append((x + dx, y + dy, s0))
            r1.append((x + dx, y + dy, s1))
        for k in range(seg):
            k2 = (k + 1) % seg
            mid_a = 2 * math.pi * (k + 0.5) / seg
            self.poly([r0[k], r0[k2], r1[k2], r1[k]], color,
                      (math.cos(mid_a), math.sin(mid_a), 0))
        if caps:
            self.poly(r0, cap or color, (0, 0, -1))
            self.poly(r1, cap or color, (0, 0, 1))

    # ---- texture atlas ---------------------------------------------------
    def bounds(self):
        xs = [v[0] for v in self.vlist]
        ys = [v[1] for v in self.vlist]
        zs = [v[2] for v in self.vlist]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def _extents(self):
        lo, hi = self.bounds()
        x0, x1 = lo[0], hi[0]
        y0, y1 = lo[1], hi[1]
        s0, s1 = lo[2] + self.length / 2.0, hi[2] + self.length / 2.0
        return {
            "top": (x0, x1, s0, s1, False),
            "side": (s0, s1, y0, y1, True),
            "front": (x0, x1, y0, y1, True),
            "rear": (x0, x1, y0, y1, True),
        }

    @staticmethod
    def _pack(sizes, k=1):
        """Shelf-pack (w, h) items below the swatch band; returns placements or None."""
        atlas, pad = ATLAS * k, PAD * k
        items = []
        for name, (w, h) in sizes.items():
            rot = w > h
            iw, ih = (h, w) if rot else (w, h)
            items.append((ih + 2 * pad, iw + 2 * pad, name, rot))
        items.sort(key=lambda t: (-t[0], t[2]))
        place = {}
        x = 0
        shelf_h = 0
        y = SW_BAND * k
        for ih, iw, name, rot in items:
            if x + iw > atlas:
                y += shelf_h
                x, shelf_h = 0, 0
            if x + iw > atlas or y + ih > atlas:
                return None
            place[name] = (x + pad, y + pad, rot)
            x += iw
            shelf_h = max(shelf_h, ih)
        return place

    def _finalize(self, k: int = 1):
        """Build the atlas at k times the shipped resolution (k > 1: bake source only).

        Returns (png bytes, per-vertex UVs, px per metre, mapping); the mapping holds
        everything needed to recompute a UV from a position (see atlas_uv).
        """
        if k in self._final:
            return self._final[k]
        atlas, cell, pad = ATLAS * k, CELL * k, PAD * k
        used = {v[6] for v in self.vlist if v[6] in CANVASES}
        ext = self._extents()
        density = MAX_DENSITY * k
        while True:
            sizes = {}
            for n in sorted(used):
                u0, u1, v0, v1, _ = ext[n]
                sizes[n] = (max(4 * k, math.ceil((u1 - u0) * density)),
                            max(4 * k, math.ceil((v1 - v0) * density)))
            place = self._pack(sizes, k)
            if place is not None:
                break
            density *= 0.94
        img = Image.new("RGBA", (atlas, atlas), (128, 128, 128, 255))
        for color, i in self.colors.items():
            col, row = i % SW_COLS, i // SW_COLS
            img.paste(_hex(color) + (255,),
                      (col * cell, row * cell, (col + 1) * cell, (row + 1) * cell))
        for n in sorted(used):
            tile = self.canvas[n].render(ext[n], density).convert("RGBA")
            rx, ry, rot = place[n]
            if rot:
                tile = tile.transpose(Image.Transpose.TRANSPOSE)
            w, h = tile.size
            img.paste(tile, (rx, ry))
            # bleed the border outwards so mipmaps do not pick up neighbours
            img.paste(tile.crop((0, 0, 1, h)).resize((pad, h)), (rx - pad, ry))
            img.paste(tile.crop((w - 1, 0, w, h)).resize((pad, h)), (rx + w, ry))
            strip = img.crop((rx - pad, ry, rx + w + pad, ry + 1))
            img.paste(strip.resize((w + 2 * pad, pad)), (rx - pad, ry - pad))
            strip = img.crop((rx - pad, ry + h - 1, rx + w + pad, ry + h))
            img.paste(strip.resize((w + 2 * pad, pad)), (rx - pad, ry + h))
        mapping = {
            "atlas": atlas, "cell": cell, "cols": SW_COLS, "length": self.length,
            "canvas": {n: list(ext[n]) + list(sizes[n]) + list(place[n]) for n in sorted(used)},
            "swatch": dict(self.colors),
        }
        uvs = [atlas_uv(mapping, v[6], v[7], v[8]) for v in self.vlist]
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        self._final[k] = (buf.getvalue(), uvs, round(density, 1), mapping)
        return self._final[k]

    def atlas_png(self, k: int = 1) -> bytes:
        return self._finalize(k)[0]

    def raw_export(self, k: int = 4) -> dict:
        """Construction data for tools/blender_refine.py (JSON-serialisable).

        Positions are in the shipped frame (x right, y up, z towards the tail).  Each
        polygon lists its corner positions, its part and its material ("top", "side",
        "front", "rear" for the painted canvases, otherwise a swatch colour).
        `mapping` locates every material in the k-times atlas (the bake source),
        `mapping_1x` in the shipped 512 px atlas.
        """
        polys = []
        for idx, part in self.polys:
            polys.append({"part": part, "mat": self.vlist[idx[0]][6],
                          "pts": [[self.vlist[i][0], self.vlist[i][1], self.vlist[i][2]]
                                  for i in idx]})
        lo, hi = self.bounds()
        return {"id": self.id, "length": self.length, "parts": self.parts, "polys": polys,
                "triangles": len(self.tris), "bounds": [list(lo), list(hi)],
                "under": UNDER, "mapping": self._finalize(k)[3],
                "mapping_1x": self._finalize(1)[3]}

    # ---- output ----------------------------------------------------------
    def dae(self) -> bytes:
        uvs = self._finalize()[1]
        return dae_bytes(self.id, [v[0:3] for v in self.vlist], [v[3:6] for v in self.vlist],
                         uvs, self.tris)

    def zip_bytes(self) -> bytes:
        return zip_bytes(self.id, self.dae(), self.atlas_png())

    def summary(self) -> dict:
        lo, hi = self.bounds()
        uvs = self._finalize()[1]
        return {
            "id": self.id,
            "width": round(hi[0] - lo[0], 2),
            "length": round(hi[2] - lo[2], 2),
            "height": round(hi[1] - lo[1], 2),
            "ground": round(lo[1], 3),
            "center_x": round((lo[0] + hi[0]) / 2, 3),
            "triangles": len(self.tris),
            "colors": len(self.colors),
            "texture": ATLAS,
            "density": self._finalize()[2],
            "uv_ok": all(0.0 <= u <= 1.0 and 0.0 <= t <= 1.0 for u, t in uvs),
        }


assert zlib  # zipfile (meshdata) needs zlib for deflate
