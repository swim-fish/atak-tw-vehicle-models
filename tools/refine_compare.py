"""Before/after sheets for the Blender refinement stage.

Usage: python tools/refine_compare.py [OUT_DIR] [--raw DIR] [--assets DIR]
       (defaults: docs/preview, build/blender_stage/raw, the shipped assets)

Both sides are drawn by tools/preview.py's software renderer, which approximates ATAK
(60 % ambient + 40 % directional light, no shadows, alpha test), so the comparison
shows what changes on the device rather than in a nicer offline render:

  refine_before_after.png         200 px top-down palette icons, raw | refined
  refine_before_after_tilted.png  front-left view at map-like size, raw | refined

Each pair is labelled with the mean absolute RGB difference of the icons (0..255,
over pixels covered in either icon), a blunt measure of how much the icon changed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from preview import icon, load, three_quarter_view  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"
RAW = ROOT / "build" / "blender_stage" / "raw"
BG = (58, 60, 64)
INK = (230, 232, 236)
MUTED = (160, 166, 174)


def font(size):
    for name in ("msjh.ttc", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def on_bg(img, bg=BG):
    base = Image.new("RGBA", img.size, bg + (255,))
    base.alpha_composite(img)
    return base.convert("RGB")


def icon_diff(a, b):
    """Mean |RGB difference| over pixels covered by either icon."""
    ca, cb = on_bg(a), on_bg(b)
    mask = ImageChops.lighter(a.getchannel("A"), b.getchannel("A")).point(
        lambda v: 255 if v > 40 else 0)
    diff = ImageChops.difference(ca, cb).convert("L")
    hist = diff.histogram(mask)
    n = sum(hist)
    return sum(i * c for i, c in enumerate(hist)) / max(n, 1)


def pair_sheet(items, cell, cols, title, out_path, f_title, f_cap):
    pad, head, lab = 12, 56, 22
    pw = 2 * cell[0] + 6
    w = cols * (pw + pad) + pad
    rows = (len(items) + cols - 1) // cols
    h = head + rows * (cell[1] + lab + pad) + pad
    sheet = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(sheet)
    d.text((pad, 14), title, font=f_title, fill=INK)
    for k, (label, a, b) in enumerate(items):
        x = pad + (k % cols) * (pw + pad)
        y = head + (k // cols) * (cell[1] + lab + pad)
        sheet.paste(on_bg(a), (x, y))
        sheet.paste(on_bg(b), (x + cell[0] + 6, y))
        d.text((x, y + cell[1] + 3), label, font=f_cap, fill=MUTED)
    sheet.save(out_path, optimize=True)
    print(f"{out_path}  {sheet.width}x{sheet.height}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", type=Path, default=ROOT / "docs" / "preview")
    ap.add_argument("--raw", type=Path, default=RAW)
    ap.add_argument("--assets", type=Path, default=ASSETS)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    catalog = json.loads((args.assets / "catalog.json").read_text(encoding="utf-8"))
    icons, tilted, diffs = [], [], []
    for cat in catalog["categories"]:
        for v in cat["vehicles"]:
            mid = v["file"][:-4]
            before = load(args.raw / cat["directory"] / v["file"])
            after = load(args.assets / cat["directory"] / v["file"])
            ia, ib = icon(before), icon(after)
            dv = icon_diff(ia, ib)
            diffs.append((dv, mid))
            label = f"{mid.replace('tw-', '')}  Δ{dv:.1f}"
            icons.append((label, ia, ib))
            ta = three_quarter_view(before, (300, 200), yaw=45.0, pitch=30.0)
            tb = three_quarter_view(after, (300, 200), yaw=45.0, pitch=30.0)
            tilted.append((mid.replace("tw-", ""), ta, tb))
    f_title, f_cap = font(24), font(14)
    pair_sheet(icons, (200, 200), 4,
               "Palette icon (ATAK-style top view, 200 px): raw | Blender-refined",
               args.out / "refine_before_after.png", f_title, f_cap)
    pair_sheet(tilted, (300, 200), 3,
               "Front-left 45° at map-like size (ATAK-style shading): raw | Blender-refined",
               args.out / "refine_before_after_tilted.png", f_title, f_cap)
    diffs.sort(reverse=True)
    mean = sum(d for d, _ in diffs) / len(diffs)
    print(f"icon difference: mean {mean:.1f}, largest "
          + ", ".join(f"{m} {d:.1f}" for d, m in diffs[:5])
          + "; smallest " + ", ".join(f"{m} {d:.1f}" for d, m in diffs[-3:]))


if __name__ == "__main__":
    main()
