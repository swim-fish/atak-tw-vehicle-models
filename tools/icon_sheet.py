"""Sheet of the palette icons that ATAK itself rendered, grouped by category.

Usage: python tools/icon_sheet.py ICON_CACHE_DIR [OUT.png]

ICON_CACHE_DIR is a copy of the device folder atak/tools/vehicle_models/.iconcache
(one sub-folder per category name, one <file id>.png per model).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models" / "catalog.json"
BG, PANEL, INK, MUTED = (236, 240, 244), (44, 47, 54), (24, 28, 34), (96, 104, 114)
CELL, COLS, GAP = 220, 8, 12


def font(size, bold=False):
    for name in (("msjhbd.ttc" if bold else "msjh.ttc"), "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main():
    cache = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "preview" / "atak_icons.png"
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    f_head, f_zh, f_en, f_title = font(22, True), font(17, True), font(13), font(30, True)
    rows = []
    for cat in catalog["categories"]:
        rows.append(("head", f"{cat['name']}（{len(cat['vehicles'])}）"))
        vs = cat["vehicles"]
        for i in range(0, len(vs), COLS):
            rows.append(("icons", cat["name"], vs[i:i + COLS]))
    row_h = CELL + 56
    h = 80 + sum(44 if r[0] == "head" else row_h for r in rows) + GAP
    w = COLS * (CELL + GAP) + GAP
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    total = sum(len(c["vehicles"]) for c in catalog["categories"])
    d.text((GAP, 18), f"ATAK 面板縮圖（{total}）", font=f_title, fill=INK)
    note = f"ATAK 實機產生的圖示，目錄 v{catalog['version']}"
    d.text((w - GAP - d.textlength(note, font=f_en), 34), note, font=f_en, fill=MUTED)
    y = 80
    missing = []
    for r in rows:
        if r[0] == "head":
            d.text((GAP, y + 8), r[1], font=f_head, fill=INK)
            y += 44
            continue
        for k, v in enumerate(r[2]):
            x = GAP + k * (CELL + GAP)
            d.rectangle((x, y, x + CELL, y + CELL), fill=PANEL)
            p = cache / r[1] / (v["file"][:-4] + ".png")
            if p.is_file():
                ic = Image.open(p).convert("RGBA")
                img.paste(ic, (x + (CELL - ic.width) // 2, y + (CELL - ic.height) // 2), ic)
            else:
                missing.append(str(p))
                d.text((x + 70, y + 100), "(缺)", font=f_zh, fill=(220, 220, 220))
            zh, _, en = v["name"].partition(" ")
            d.text((x + 2, y + CELL + 4), zh, font=f_zh, fill=INK)
            d.text((x + 2, y + CELL + 28), en, font=f_en, fill=MUTED)
        y += row_h
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)
    print(f"{out}  {img.width}x{img.height}  missing={len(missing)}")
    for m in missing:
        print("  missing", m)


if __name__ == "__main__":
    main()
