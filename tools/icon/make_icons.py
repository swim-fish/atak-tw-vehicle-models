"""Generate the plugin icons from one geometry source.

Outputs (all regenerated on every run):

  tools/icon/ic_launcher.svg                       colour icon, design source
  tools/icon/ic_twvm_action.svg                    outline icon, design source
  app/src/main/res/drawable/ic_launcher.xml        colour VectorDrawable (48dp)
  app/src/main/res/drawable/ic_twvm_action.xml     outline VectorDrawable (24dp)

Both icons show the same simplified Taiwan fire pumper in a 3/4 front view
(Taichung livery: red body, yellow reflective stripe, white "119", roof
light bar). The truck is modelled as a few boxes in a simple oblique
projection; every visible face is emitted as a flat polygon path, so the
SVG and the VectorDrawable use exactly the same path data.

Generating the XML needs only the standard library:

    python tools/icon/make_icons.py

Optional preview (renders the shipped VectorDrawables back to PNG through
an SVG translation, on dark and light backgrounds, at 192/96/48/24 px):

    uv run --no-project --with pillow --with resvg-py python -I \
        tools/icon/make_icons.py --preview <out.png>
"""

from __future__ import annotations

import argparse
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
RES_DRAWABLE = REPO / "app" / "src" / "main" / "res" / "drawable"

# ---------------------------------------------------------------------------
# Projection: t = along the truck (0 front .. 1 rear), u = across (0 near
# side .. 1 far side), h = height. Screen y grows downwards.
# ---------------------------------------------------------------------------
SX, SY = 122.0, -34.0  # front-to-rear axis on screen
FX, FY = -40.0, -12.0  # near-side-to-far-side axis on screen
S_LEN = math.hypot(SX, SY)


def proj(t: float, u: float, h: float) -> tuple[float, float]:
    return (t * SX + u * FX, t * SY + u * FY - h)


def side_pt(t: float, h: float) -> tuple[float, float]:
    """Point on the near side plane (u = 0)."""
    return proj(t, 0.0, h)


def front_pt(t: float, u: float, h: float) -> tuple[float, float]:
    return proj(t, u, h)


# ---------------------------------------------------------------------------
# Shape model
# ---------------------------------------------------------------------------
class Shape:
    def __init__(self, polys=None, *, d=None, fill=None, stroke=None, sw=0.0,
                 name=""):
        self.polys = polys or []  # list of point lists (closed)
        self.d = d  # raw path data (already in final coordinates)
        self.fill = fill
        self.stroke = stroke
        self.sw = sw
        self.name = name


def fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def path_d(shape: Shape, tx, ty, k) -> str:
    if shape.d is not None:
        return shape.d
    parts = []
    for poly in shape.polys:
        pts = [(x * k + tx, y * k + ty) for x, y in poly]
        parts.append("M" + " L".join(f"{fmt(x)},{fmt(y)}" for x, y in pts) + " Z")
    return " ".join(parts)


def quad_side(t0, t1, h0, h1):
    return [side_pt(t0, h0), side_pt(t1, h0), side_pt(t1, h1), side_pt(t0, h1)]


def quad_front(t, u0, u1, h0, h1):
    return [proj(t, u0, h0), proj(t, u1, h0), proj(t, u1, h1), proj(t, u0, h1)]


def quad_top(t0, t1, u0, u1, h):
    return [proj(t0, u0, h), proj(t1, u0, h), proj(t1, u1, h), proj(t0, u1, h)]


def ellipse_side(tc, hc, r, a0=0.0, a1=360.0, n=28):
    """Circle of radius r (screen px) lying in the near side plane."""
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append(side_pt(tc + r * math.cos(a) / S_LEN, hc + r * math.sin(a)))
    return pts


# --- "119" glyphs as rectangles in (length px, height px) side-plane space --
def glyph_rects(text: str, x0: float, y0: float, height: float, stroke: float):
    """Return rectangles (x0, y0, x1, y1) in side-plane px; y is height."""
    rects = []
    x = x0
    w9 = height * 0.56
    w1 = stroke * 1.9
    gap = stroke * 0.8
    top, bot = y0 + height, y0
    for ch in text:
        if ch == "1":
            sx0 = x + w1 - stroke
            rects.append((sx0, bot, sx0 + stroke, top))  # stem
            rects.append((x, top - stroke * 1.1, sx0, top))  # flag
            x += w1 + gap
        elif ch == "9":
            mid = bot + height * 0.42
            rects.append((x, top - stroke, x + w9, top))  # top bar
            rects.append((x, mid, x + stroke, top))  # upper left
            rects.append((x + w9 - stroke, bot, x + w9, top))  # right
            rects.append((x, mid, x + w9, mid + stroke))  # middle bar
            rects.append((x, bot, x + w9, bot + stroke))  # bottom bar
            x += w9 + gap
        else:
            raise ValueError(ch)
    return rects, x - gap - x0


def rects_to_side_polys(rects):
    polys = []
    for rx0, ry0, rx1, ry1 in rects:
        polys.append(quad_side(rx0 / S_LEN, rx1 / S_LEN, ry0, ry1))
    return polys


# ---------------------------------------------------------------------------
# Colour icon
# ---------------------------------------------------------------------------
CAB_T = 0.34  # cab length as fraction of the truck
CAB_H = 62.0
BODY_H = 80.0
WHEELS = (0.17, 0.79)
WHEEL_R = 15.0

C = {
    "outline": "#2A0608",
    "side": "#D9161F",
    "front": "#AE0F18",
    "cab_roof": "#EC4950",
    "deck": "#B6BBC1",
    "deck_side": "#7D838A",
    "glass": "#1C2733",
    "glass_hi": "#4B6479",
    "stripe": "#FFD400",
    "digit": "#FFFFFF",
    "bumper": "#2E2E2E",
    "lamp": "#FFF4C2",
    "tyre": "#1A1A1A",
    "hub": "#A7ADB3",
    "arch": "#3A0A0D",
    "bar_base": "#2B2B2B",
    "bar_red": "#FF2A35",
    "bar_top": "#FF8A90",
    "bar_white": "#FFFFFF",
}


def build_colour() -> list[Shape]:
    o, sw = C["outline"], 4.0
    sh: list[Shape] = []

    # Body (rear box): roof deck, step face above the cab, side.
    sh.append(Shape([quad_top(CAB_T, 1, 0, 1, BODY_H)], fill=C["deck"],
                    stroke=o, sw=sw, name="deck"))
    sh.append(Shape([quad_front(CAB_T, 0, 1, CAB_H, BODY_H)], fill=C["front"],
                    stroke=o, sw=sw, name="step"))
    sh.append(Shape([quad_side(CAB_T, 1, 0, BODY_H)], fill=C["side"],
                    stroke=o, sw=sw, name="body_side"))
    # Cab: roof, front, side.
    sh.append(Shape([quad_top(0, CAB_T, 0, 1, CAB_H)], fill=C["cab_roof"],
                    stroke=o, sw=sw, name="cab_roof"))
    sh.append(Shape([quad_front(0, 0, 1, 0, CAB_H)], fill=C["front"],
                    stroke=o, sw=sw, name="cab_front"))
    sh.append(Shape([quad_side(0, CAB_T, 0, CAB_H)], fill=C["side"],
                    stroke=o, sw=sw, name="cab_side"))

    # Glass.
    sh.append(Shape([quad_front(0, 0.1, 0.9, 32, 55)], fill=C["glass"],
                    name="windshield"))
    sh.append(Shape([quad_side(0.035, 0.25, 32, 55)], fill=C["glass"],
                    name="side_window"))
    sh.append(Shape([quad_side(0.035, 0.09, 32, 55)], fill=C["glass_hi"],
                    name="side_window_hi"))

    # Yellow reflective stripe, front and full length of the near side.
    sh.append(Shape([quad_side(0, 1, 20, 30)], fill=C["stripe"],
                    name="stripe_side"))
    sh.append(Shape([quad_front(0, 0, 1, 20, 30)], fill=C["stripe"],
                    name="stripe_front"))

    # Bumper and headlights.
    sh.append(Shape([quad_front(0, 0, 1, 0, 8)], fill=C["bumper"],
                    name="bumper"))
    sh.append(Shape([quad_front(0, 0.06, 0.24, 11, 18),
                     quad_front(0, 0.76, 0.94, 11, 18)], fill=C["lamp"],
                    name="headlights"))

    # "119" on the body side.
    body_x0 = CAB_T * S_LEN
    body_len = (1 - CAB_T) * S_LEN
    dig_h, dig_s = 34.0, 8.0
    _, width = glyph_rects("119", 0, 0, dig_h, dig_s)
    gx0 = body_x0 + (body_len - width) / 2
    rects, _ = glyph_rects("119", gx0, 38.0, dig_h, dig_s)
    sh.append(Shape(rects_to_side_polys(rects), fill=C["digit"],
                    name="digits_119"))

    # Wheels: dark arch (upper half), tyre, hub.
    for tc in WHEELS:
        sh.append(Shape([ellipse_side(tc, 0, WHEEL_R + 3.5, 0, 180)],
                        fill=C["arch"], name="arch"))
        sh.append(Shape([ellipse_side(tc, 0, WHEEL_R)], fill=C["tyre"],
                        stroke=o, sw=2.0, name="tyre"))
        sh.append(Shape([ellipse_side(tc, 0, 6.0)], fill=C["hub"],
                        name="hub"))

    # Light bar on the cab roof: red lenses with a white centre.
    t0, t1, u0, u1, h0, h1 = 0.05, 0.15, 0.06, 0.94, CAB_H, CAB_H + 9
    sh.append(Shape([quad_top(t0, t1, u0, u1, h1)], fill=C["bar_top"],
                    stroke=o, sw=2.5, name="bar_top"))
    sh.append(Shape([quad_front(t0, u0, u1, h0, h1)], fill=C["bar_red"],
                    stroke=o, sw=2.5, name="bar_front"))
    sh.append(Shape([quad_side(t0, t1, h0, h1)], fill=C["bar_red"],
                    stroke=o, sw=2.5, name="bar_side"))
    sh.append(Shape([quad_front(t0, 0.36, 0.64, h0 + 1.5, h1 - 1.5)],
                    fill=C["bar_white"], name="bar_white"))
    return sh


# ---------------------------------------------------------------------------
# Outline icon (24dp toolbar style, white strokes)
# ---------------------------------------------------------------------------
def _line(points, sw, name):
    s = Shape(stroke="#FFFFFF", sw=sw, name=name)
    s.open_poly = points
    return s


def build_outline() -> list[Shape]:
    w = "#FFFFFF"
    sw = OUTLINE_STROKE / OUTLINE_SCALE  # final width in 24-unit viewport
    wr = OUTLINE_WHEEL_R
    gap = (math.sqrt(wr * wr - OUTLINE_WHEEL_H ** 2)  # body line stops here
           + OUTLINE_STROKE / OUTLINE_SCALE)
    sh: list[Shape] = []
    # Outer silhouette, open at the near-side bottom (drawn in pieces so the
    # body line breaks around the wheels instead of crossing them).
    sh.append(_line([
        proj(WHEELS[0] - gap / S_LEN, 0, 0), proj(0, 0, 0), proj(0, 1, 0),
        proj(0, 1, CAB_H), proj(CAB_T, 1, CAB_H), proj(CAB_T, 1, BODY_H),
        proj(1, 1, BODY_H), proj(1, 0, BODY_H), proj(1, 0, 0),
        proj(WHEELS[1] + gap / S_LEN, 0, 0),
    ], sw, "silhouette"))
    sh.append(_line([proj(WHEELS[0] + gap / S_LEN, 0, 0),
                     proj(WHEELS[1] - gap / S_LEN, 0, 0)], sw, "sill"))
    # Near front corner, cab roof edge, step and body roof edge.
    sh.append(_line([proj(0, 0, 0), proj(0, 0, CAB_H), proj(0, 1, CAB_H)],
                    sw, "front_edge"))
    sh.append(_line([proj(0, 0, CAB_H), proj(CAB_T, 0, CAB_H),
                     proj(CAB_T, 0, BODY_H), proj(1, 0, BODY_H)],
                    sw, "roof_edge"))
    sh.append(_line([proj(CAB_T, 0, BODY_H), proj(CAB_T, 1, BODY_H)],
                    sw, "step_top"))
    # Windshield as a small filled detail.
    sh.append(Shape([quad_front(0, 0.2, 0.8, 36, 54)], fill=w,
                    name="windshield"))
    # Light bar (filled block on the cab roof).
    lb = (0.04, 0.16, 0.08, 0.92, CAB_H, CAB_H + 14)
    sh.append(Shape([quad_front(lb[0], lb[2], lb[3], lb[4], lb[5]),
                     quad_top(lb[0], lb[1], lb[2], lb[3], lb[5]),
                     quad_side(lb[0], lb[1], lb[4], lb[5])], fill=w,
                    name="light_bar"))
    # Wheels: open circles.
    for tc in WHEELS:
        sh.append(Shape([ellipse_side(tc, OUTLINE_WHEEL_H, wr)], stroke=w, sw=sw,
                        name="wheel"))
    return sh


OUTLINE_SCALE = 1.0  # set in generate()
OUTLINE_STROKE = 1.5  # dp at 24dp
OUTLINE_WHEEL_R = 17.0  # model units
OUTLINE_WHEEL_H = 5.0  # wheel centre height, model units


# ---------------------------------------------------------------------------
# Fitting and emitters
# ---------------------------------------------------------------------------
def all_points(shapes):
    for s in shapes:
        for p in s.polys or []:
            yield from p
        yield from getattr(s, "open_poly", []) or []


def fit(shapes, viewport, margin):
    xs, ys = zip(*all_points(shapes))
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    k = (viewport - 2 * margin) / max(w, h)
    tx = (viewport - w * k) / 2 - min(xs) * k
    ty = (viewport - h * k) / 2 - min(ys) * k
    return tx, ty, k


def shape_d(s, tx, ty, k):
    if getattr(s, "open_poly", None):
        pts = [(x * k + tx, y * k + ty) for x, y in s.open_poly]
        return "M" + " L".join(f"{fmt(x)},{fmt(y)}" for x, y in pts)
    return path_d(s, tx, ty, k)


def stroke_scale(s, k, scale_strokes):
    return s.sw * k if scale_strokes else s.sw


def emit_svg(shapes, viewport, size, tx, ty, k, scale_strokes, title):
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<!-- {title}. Generated by tools/icon/make_icons.py; do not edit. -->',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" '
        f'height="{size}" viewBox="0 0 {viewport} {viewport}">',
    ]
    for s in shapes:
        attrs = [f'd="{shape_d(s, tx, ty, k)}"']
        attrs.append(f'fill="{s.fill}"' if s.fill else 'fill="none"')
        if s.stroke:
            attrs += [f'stroke="{s.stroke}"',
                      f'stroke-width="{fmt(stroke_scale(s, k, scale_strokes))}"',
                      'stroke-linejoin="round"', 'stroke-linecap="round"']
        out.append(f'  <!-- {s.name} -->')
        out.append(f'  <path {" ".join(attrs)}/>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def emit_vd(shapes, viewport, dp, tx, ty, k, scale_strokes, comment,
            unused=False):
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<!--"]
    out += ["    " + line if line else "" for line in comment.splitlines()]
    out += [
        "-->",
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
    ]
    if unused:
        out += ['    xmlns:tools="http://schemas.android.com/tools"',
                '    tools:ignore="UnusedResources"']
    out += [
        f'    android:width="{dp}dp"',
        f'    android:height="{dp}dp"',
        f'    android:viewportWidth="{viewport}"',
        f'    android:viewportHeight="{viewport}">',
    ]
    for s in shapes:
        out.append("")
        out.append(f"    <!-- {s.name} -->")
        out.append("    <path")
        if s.fill:
            out.append(f'        android:fillColor="{s.fill}"')
        if s.stroke:
            out.append(f'        android:strokeColor="{s.stroke}"')
            out.append(f'        android:strokeWidth="{fmt(stroke_scale(s, k, scale_strokes))}"')
            out.append('        android:strokeLineJoin="round"')
            out.append('        android:strokeLineCap="round"')
        out.append(f'        android:pathData="{shape_d(s, tx, ty, k)}"/>')
    out.append("</vector>")
    return "\n".join(out) + "\n"


COLOUR_COMMENT = """\
Plugin icon (plugin list and settings entry). Referenced by
AndroidManifest.xml as @drawable/ic_launcher.

Simplified Taiwan fire pumper, 3/4 front view, Taichung fire livery:
red body, yellow reflective stripe, white "119", red roof light bar.
Flat-colour polygons only, so it stays a VectorDrawable (crisp at every
density, no per-density PNGs).

GENERATED by tools/icon/make_icons.py (design source:
tools/icon/ic_launcher.svg). Edit the script, not this file."""

OUTLINE_COMMENT = """\
RESERVED for a future toolbar action. NOT referenced by any code,
layout or manifest entry yet; it ships in the APK unused on purpose.

Same fire pumper as ic_launcher, drawn as white line art on a
transparent canvas in the ATAK toolbar style (1.5dp strokes at
24dp, fills only for the light bar and windshield).

GENERATED by tools/icon/make_icons.py (design source:
tools/icon/ic_twvm_action.svg). Edit the script, not this file."""


def generate():
    global OUTLINE_SCALE
    colour = build_colour()
    ctx, cty, ck = fit(colour, 192, 6)

    # Outline: fit first with unit strokes to learn the scale, then rebuild
    # so stroke widths are expressed in final viewport units.
    OUTLINE_SCALE = 1.0
    tmp = build_outline()
    _, _, ok = fit(tmp, 24, 2.0)
    OUTLINE_SCALE = ok
    outline = build_outline()
    otx, oty, ok = fit(outline, 24, 2.0)

    files = {
        HERE / "ic_launcher.svg": emit_svg(
            colour, 192, 192, ctx, cty, ck, True,
            "ic_launcher colour plugin icon"),
        HERE / "ic_twvm_action.svg": emit_svg(
            outline, 24, 24, otx, oty, ok, True,
            "ic_twvm_action outline toolbar icon (reserved, unused)"),
        RES_DRAWABLE / "ic_launcher.xml": emit_vd(
            colour, 192, 48, ctx, cty, ck, True, COLOUR_COMMENT),
        RES_DRAWABLE / "ic_twvm_action.xml": emit_vd(
            outline, 24, 24, otx, oty, ok, True, OUTLINE_COMMENT,
            unused=True),
    }
    for path, text in files.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        ET.parse(path)  # well-formedness check
        print(f"wrote {path.relative_to(REPO)}")
    return files


# ---------------------------------------------------------------------------
# Preview: VectorDrawable -> SVG -> PNG
# ---------------------------------------------------------------------------
ANDROID = "{http://schemas.android.com/apk/res/android}"


def vd_to_svg(vd_path: Path) -> str:
    root = ET.parse(vd_path).getroot()
    assert root.tag == "vector", root.tag
    vw = root.get(ANDROID + "viewportWidth")
    vh = root.get(ANDROID + "viewportHeight")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">']
    for p in root.iter("path"):
        a = {k.replace(ANDROID, ""): v for k, v in p.attrib.items()}
        attrs = [f'd="{a["pathData"]}"', f'fill="{a.get("fillColor", "none")}"']
        if "strokeColor" in a:
            attrs += [f'stroke="{a["strokeColor"]}"',
                      f'stroke-width="{a.get("strokeWidth", "0")}"',
                      f'stroke-linejoin="{a.get("strokeLineJoin", "miter")}"',
                      f'stroke-linecap="{a.get("strokeLineCap", "butt")}"']
        parts.append(f'<path {" ".join(attrs)}/>')
    parts.append("</svg>")
    return "".join(parts)


def preview(out: Path):
    import io

    import resvg_py
    from PIL import Image, ImageDraw

    sizes = [192, 96, 48, 24]
    bgs = ["#1f1f1f", "#f2f2f2"]
    icons = [RES_DRAWABLE / "ic_launcher.xml", RES_DRAWABLE / "ic_twvm_action.xml"]
    pad = 16
    cell_w = sum(sizes) + pad * (len(sizes) + 1)
    row_h = sizes[0] + 2 * pad
    sheet = Image.new("RGB", (cell_w * len(bgs), row_h * len(icons) + 2 * row_h),
                      "#808080")
    for bi, bg in enumerate(bgs):
        for ii, icon in enumerate(icons):
            svg = vd_to_svg(icon)
            x = bi * cell_w + pad
            y = ii * row_h
            ImageDraw.Draw(sheet).rectangle(
                [bi * cell_w, y, (bi + 1) * cell_w - 1, y + row_h - 1], fill=bg)
            for s in sizes:
                png = resvg_py.svg_to_bytes(svg_string=svg, width=s, height=s)
                im = Image.open(io.BytesIO(bytes(png))).convert("RGBA")
                sheet.paste(im, (x, y + pad + (sizes[0] - s) // 2), im)
                x += s + pad
    # Extra rows: 48 and 24 px renders magnified 4x (nearest) to judge pixels.
    y0 = row_h * len(icons)
    for bi, bg in enumerate(bgs):
        x = bi * cell_w + pad
        ImageDraw.Draw(sheet).rectangle(
            [bi * cell_w, y0, (bi + 1) * cell_w - 1, y0 + 2 * row_h - 1], fill=bg)
        for ii, icon in enumerate(icons):
            svg = vd_to_svg(icon)
            for s, z in ((48, 4), (24, 8)):
                png = resvg_py.svg_to_bytes(svg_string=svg, width=s, height=s)
                im = Image.open(io.BytesIO(bytes(png))).convert("RGBA")
                im = im.resize((s * z, s * z), Image.NEAREST)
                sheet.paste(im, (x, y0 + pad + ii * row_h), im)
                x += s * z + pad
            x = bi * cell_w + pad
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)

    # Cross-check: the SVG design sources and the VectorDrawables must match.
    for svg_src, vd in ((HERE / "ic_launcher.svg", icons[0]),
                        (HERE / "ic_twvm_action.svg", icons[1])):
        a = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(
            svg_path=str(svg_src), width=96, height=96)))).convert("RGBA")
        b = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(
            svg_string=vd_to_svg(vd), width=96, height=96)))).convert("RGBA")
        diff = max(abs(p - q) for p, q in zip(a.tobytes(), b.tobytes()))
        print(f"{svg_src.name} vs {vd.name}: max channel diff {diff}")
    print(f"preview: {out}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--preview", type=Path, help="write a preview PNG sheet")
    args = ap.parse_args(argv)
    generate()
    if args.preview:
        preview(args.preview)


if __name__ == "__main__":
    sys.exit(main())
