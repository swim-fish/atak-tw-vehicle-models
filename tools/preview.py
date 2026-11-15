"""Offline preview of generated model zips.

Renders the real texture (per-pixel UV sampling, z-buffer, alpha test at 0.3) with
lighting similar to ATAK's model shader (60 % ambient + 40 % directional):

  * icon   - orthographic top view, nose up, 200 x 200 px with a 2 px outline, which
             approximates the palette thumbnail ATAK captures;
  * top    - larger orthographic top view;
  * three  - orthographic 3/4 view from the front left, slightly above;
  * side   - orthographic left side view.

Usage:
  python tools/preview.py MODEL.zip OUT.png
  python tools/preview.py --sheets ZIP_DIR OUT_DIR     (all zips under ZIP_DIR)
"""
from __future__ import annotations

import io
import math
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

C = "{http://www.collada.org/2005/11/COLLADASchema}"
BG = (214, 222, 230)
LIGHT = (-0.35, 0.8, -0.48)   # direction towards the light (x right, y up, z back)


def load(zip_path):
    z = zipfile.ZipFile(zip_path)
    dae = [n for n in z.namelist() if n.lower().endswith(".dae")][0]
    png = [n for n in z.namelist() if n.lower().endswith(".png")][0]
    r = ET.fromstring(z.read(dae))
    tex = Image.open(io.BytesIO(z.read(png))).convert("RGBA")
    fa = {s.get("id"): [float(x) for x in s.find(C + "float_array").text.split()]
          for s in r.iter(C + "source") if s.get("id")}
    pos = [v for k, v in fa.items() if k.endswith("-pos")][0]
    uv = [v for k, v in fa.items() if k.endswith("-uv")][0]
    nor = [v for k, v in fa.items() if k.endswith("-nor")][0]
    idx = [int(x) for x in r.find(".//" + C + "p").text.split()]
    verts = [(pos[3 * i], pos[3 * i + 1], pos[3 * i + 2]) for i in range(len(pos) // 3)]
    norms = [(nor[3 * i], nor[3 * i + 1], nor[3 * i + 2]) for i in range(len(nor) // 3)]
    uvs = [(uv[2 * i], uv[2 * i + 1]) for i in range(len(uv) // 2)]
    tris = [tuple(idx[i:i + 3]) for i in range(0, len(idx), 3)]
    return verts, norms, uvs, tris, tex


def _norm(v):
    ln = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / ln for c in v)


def raster(model, project, view_dir, size, fit_margin=0.06, scale=None):
    """Render with an orthographic projection.

    project(p) -> (sx, sy, depth) in model units, larger depth = nearer.
    view_dir: unit vector from the model towards the camera (for back-face culling).
    Returns an RGBA image of `size` (w, h) and the scale used.
    """
    verts, norms, uvs, tris, tex = model
    W, H = size
    pv = [project(p) for p in verts]
    xs = [p[0] for p in pv]
    ys = [p[1] for p in pv]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    if scale is None:
        scale = min(W * (1 - 2 * fit_margin) / max(maxx - minx, 1e-6),
                    H * (1 - 2 * fit_margin) / max(maxy - miny, 1e-6))
    ox = W / 2 - (minx + maxx) / 2 * scale
    oy = H / 2 - (miny + maxy) / 2 * scale
    sp = [(p[0] * scale + ox, p[1] * scale + oy, p[2]) for p in pv]
    tw, th = tex.size
    tpx = tex.load()
    zbuf = [-1e30] * (W * H)
    cbuf = [None] * (W * H)
    light = _norm(LIGHT)
    for a, b, c in tris:
        n = norms[a]
        if n[0] * view_dir[0] + n[1] * view_dir[1] + n[2] * view_dir[2] < -0.05:
            continue
        lam = max(0.0, n[0] * light[0] + n[1] * light[1] + n[2] * light[2])
        shade = 0.6 + 0.4 * lam
        x0, y0, z0 = sp[a]
        x1, y1, z1 = sp[b]
        x2, y2, z2 = sp[c]
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            continue
        bx0 = max(0, int(math.floor(min(x0, x1, x2))))
        bx1 = min(W - 1, int(math.ceil(max(x0, x1, x2))))
        by0 = max(0, int(math.floor(min(y0, y1, y2))))
        by1 = min(H - 1, int(math.ceil(max(y0, y1, y2))))
        if bx0 > bx1 or by0 > by1:
            continue
        u0, v0 = uvs[a]
        u1, v1 = uvs[b]
        u2, v2 = uvs[c]
        inv = 1.0 / area
        for py in range(by0, by1 + 1):
            cy = py + 0.5
            for px in range(bx0, bx1 + 1):
                cx = px + 0.5
                w0 = ((x1 - cx) * (y2 - cy) - (x2 - cx) * (y1 - cy)) * inv
                if w0 < -1e-6:
                    continue
                w1 = ((x2 - cx) * (y0 - cy) - (x0 - cx) * (y2 - cy)) * inv
                if w1 < -1e-6:
                    continue
                w2 = 1.0 - w0 - w1
                if w2 < -1e-6:
                    continue
                z = w0 * z0 + w1 * z1 + w2 * z2
                k = py * W + px
                if z <= zbuf[k]:
                    continue
                u = w0 * u0 + w1 * u1 + w2 * u2
                v = w0 * v0 + w1 * v1 + w2 * v2
                tx = min(tw - 1, max(0, int(u * tw)))
                ty = min(th - 1, max(0, int((1.0 - v) * th)))
                r, g, bb, al = tpx[tx, ty]
                if al < 77:
                    continue
                zbuf[k] = z
                cbuf[k] = (int(r * shade), int(g * shade), int(bb * shade), 255)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.putdata([c if c else (0, 0, 0, 0) for c in cbuf])
    return img, scale


def top_view(model, size, ss=3, scale=None):
    img, sc = raster(model, lambda p: (p[0], p[2], p[1]), (0, 1, 0),
                     (size[0] * ss, size[1] * ss), scale=scale * ss if scale else None)
    return img.resize(size, Image.Resampling.BOX), sc / ss


def side_view(model, size, ss=2, scale=None):
    img, sc = raster(model, lambda p: (p[2], -p[1], -p[0]), (-1, 0, 0),
                     (size[0] * ss, size[1] * ss), scale=scale * ss if scale else None)
    return img.resize(size, Image.Resampling.BOX), sc / ss


def three_quarter_view(model, size, ss=2, yaw=35.0, pitch=28.0, scale=None):
    """Camera at the front left, above; returns the image."""
    ya, pa = math.radians(yaw), math.radians(pitch)
    # direction from the model towards the camera
    d = _norm((-math.sin(ya) * math.cos(pa), math.sin(pa), -math.cos(ya) * math.cos(pa)))
    right = _norm((d[2], 0.0, -d[0]))           # horizontal, camera's right
    up =(d[1] * right[2] - d[2] * right[1], d[2] * right[0] - d[0] * right[2],
          d[0] * right[1] - d[1] * right[0])
    if up[1] < 0:
        up = (-up[0], -up[1], -up[2])
        right = (-right[0], -right[1], -right[2])

    def proj(p):
        return (p[0] * right[0] + p[1] * right[1] + p[2] * right[2],
                -(p[0] * up[0] + p[1] * up[1] + p[2] * up[2]),
                p[0] * d[0] + p[1] * d[1] + p[2] * d[2])

    img, sc = raster(model, proj, d, (size[0] * ss, size[1] * ss),
                     scale=scale * ss if scale else None)
    return img.resize(size, Image.Resampling.BOX)


def icon(model, size=200):
    """Approximation of the ATAK palette icon: top view, 2 px outline."""
    img, _ = top_view(model, (size - 8, size - 8))
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(img, (4, 4))
    alpha = canvas.getchannel("A").point(lambda a: 255 if a > 40 else 0)
    grown = alpha.filter(ImageFilter.MaxFilter(5))
    rgb = [p for p in canvas.getdata() if p[3] > 40]
    lum = sum(0.3 * p[0] + 0.59 * p[1] + 0.11 * p[2] for p in rgb) / max(1, len(rgb))
    edge = (0, 0, 0, 255) if lum > 110 else (110, 110, 110, 255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", (size, size), edge), (0, 0), grown)
    out.alpha_composite(canvas)
    return out


def _on_bg(img, bg=BG):
    base = Image.new("RGBA", img.size, bg + (255,))
    base.alpha_composite(img)
    return base.convert("RGB")


def render(zip_path, out_path, *_unused):
    """Write a per-model sheet (icon, top, 3/4, side); return the views."""
    model = load(zip_path)
    ic = icon(model)
    top, _ = top_view(model, (260, 520))
    tq = three_quarter_view(model, (560, 380))
    sd, _ = side_view(model, (560, 220))
    sheet = Image.new("RGB", (1080, 620), BG)
    sheet.paste(_on_bg(ic), (20, 20))
    sheet.paste(_on_bg(top), (240, 60))
    sheet.paste(_on_bg(tq), (510, 10))
    sheet.paste(_on_bg(sd), (510, 390))
    d = ImageDraw.Draw(sheet)
    d.text((20, 230), Path(zip_path).stem, fill=(20, 20, 20))
    d.text((20, 246), "icon 200 px (approx.)", fill=(60, 60, 60))
    sheet.save(out_path)
    return {"icon": ic, "three": tq, "side": sd, "top": top}


def contact_sheets(results, out_dir, cols=6):
    """results: list of (model_id, views) in catalogue order."""
    out_dir = Path(out_dir)
    n = len(results)
    rows = (n + cols - 1) // cols
    cw, ch = 210, 230
    sheet = Image.new("RGB", (cols * cw + 10, rows * ch + 10), BG)
    d = ImageDraw.Draw(sheet)
    for k, (mid, v) in enumerate(results):
        x, y = 10 + (k % cols) * cw, 10 + (k // cols) * ch
        sheet.paste(_on_bg(v["icon"], (58, 60, 64)), (x, y))
        d.text((x, y + 204), mid.replace("tw-", ""), fill=(20, 20, 20))
    sheet.save(out_dir / "contact_icons.png")

    cw, ch = 380, 280
    sheet = Image.new("RGB", (cols * cw + 10, rows * ch + 10), BG)
    d = ImageDraw.Draw(sheet)
    for k, (mid, v) in enumerate(results):
        x, y = 10 + (k % cols) * cw, 10 + (k // cols) * ch
        sheet.paste(_on_bg(v["three"].resize((370, 251), Image.Resampling.LANCZOS)), (x, y))
        d.text((x, y + 254), mid.replace("tw-", ""), fill=(20, 20, 20))
    sheet.save(out_dir / "contact_3q.png")

    cw, ch = 280, 140
    sheet = Image.new("RGB", (cols * cw + 10, rows * ch + 10), BG)
    d = ImageDraw.Draw(sheet)
    for k, (mid, v) in enumerate(results):
        x, y = 10 + (k % cols) * cw, 10 + (k // cols) * ch
        sheet.paste(_on_bg(v["side"].resize((270, 106), Image.Resampling.LANCZOS)), (x, y))
        d.text((x, y + 110), mid.replace("tw-", ""), fill=(20, 20, 20))
    sheet.save(out_dir / "contact_side.png")


if __name__ == "__main__":
    if sys.argv[1] == "--sheets":
        src, dst = Path(sys.argv[2]), Path(sys.argv[3])
        dst.mkdir(parents=True, exist_ok=True)
        res = []
        for zp in sorted(src.rglob("*.zip")):
            res.append((zp.stem, render(zp, dst / f"{zp.stem}.png")))
        contact_sheets(res, dst)
    else:
        render(sys.argv[1], sys.argv[2])
