"""Sheet of the palette icons that ATAK itself rendered, grouped by category.

Usage: python tools/icon_sheet.py --serial <adb-serial> [--out OUT.png]
       python tools/icon_sheet.py ICON_CACHE_DIR [--out OUT.png]

--serial reads the icons straight from the device folder
atak/tools/vehicle_models/.iconcache as one tar stream (`adb pull` fails on the Chinese
folder names on Windows).  ICON_CACHE_DIR is a local copy of that folder instead: one
sub-folder per category name, one <file id>.png per model.  Exits with 1 when an icon of
the catalog is missing; ATAK renders an icon the first time its palette category is
opened.
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models" / "catalog.json"
BG, PANEL, INK, MUTED = (236, 240, 244), (44, 47, 54), (24, 28, 34), (96, 104, 114)
CELL, COLS, GAP = 220, 8, 12
DEVICE_CACHE = "/sdcard/atak/tools/vehicle_models/.iconcache"


def font(size, bold=False):
    for name in (("msjhbd.ttc" if bold else "msjh.ttc"), "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def device_icons(serial):
    """{"<category>/<file id>.png": bytes} read from the device's icon cache."""
    p = subprocess.run(["adb", "-s", serial, "exec-out", f"cd {DEVICE_CACHE} && tar cf - ."],
                       capture_output=True, timeout=300)
    try:
        with tarfile.open(fileobj=io.BytesIO(p.stdout)) as tar:
            return {m.name.lstrip("./"): tar.extractfile(m).read()
                    for m in tar.getmembers() if m.isfile() and m.name.endswith(".png")}
    except tarfile.TarError as e:
        raise SystemExit(f"cannot read {DEVICE_CACHE} from {serial}: {e} "
                         f"{p.stderr.decode('utf-8', 'replace').strip()}")


def local_icons(cache):
    if not cache.is_dir():
        raise SystemExit(f"not a folder: {cache}")
    return {f.relative_to(cache).as_posix(): f.read_bytes() for f in cache.rglob("*.png")}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cache", nargs="?", type=Path, help="local copy of the icon cache folder")
    ap.add_argument("--serial", help="adb serial: read the icon cache from this device")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "preview" / "atak_icons.png")
    args = ap.parse_args()
    if bool(args.cache) == bool(args.serial):
        ap.error("give either --serial or ICON_CACHE_DIR")
    icons = device_icons(args.serial) if args.serial else local_icons(args.cache)
    out = args.out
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
            p = f"{r[1]}/{v['file'][:-4]}.png"
            if p in icons:
                ic = Image.open(io.BytesIO(icons[p])).convert("RGBA")
                img.paste(ic, (x + (CELL - ic.width) // 2, y + (CELL - ic.height) // 2), ic)
            else:
                missing.append(p)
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
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
