"""Overview sheets: every model from directly above, from the side and at 45 degrees.

Usage: python tools/overview_sheet.py [OUT_DIR] [--renders DIR] [--software]
       (defaults: docs/preview, build/blender_stage/renders)

Writes overview_all.png plus one overview_<category-dir>.png per category.  The views
are the Blender (Cycles) renders that tools/blender_refine.py writes for each model
(<id>_top.png, <id>_side.png, <id>_tq.png), lit like ATAK's model shader without
shadows; --software uses tools/preview.py's renderer on the archives instead.  Either
way these are offline renders, not ATAK screenshots.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from preview import load, side_view, three_quarter_view, top_view  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"
RENDERS = ROOT / "build" / "blender_stage" / "renders"
FIT_MARGIN = 0.06               # same margin as preview.raster's fit

BG = (236, 240, 244)
CARD = (255, 255, 255)
INK = (24, 28, 34)
MUTED = (96, 104, 114)
LINE = (208, 214, 222)

CARD_W, CARD_H = 1180, 330
PAD = 16
TOP_BOX = (150, 250)
SIDE_BOX = (430, 250)
TQ_BOX = (470, 250)
COLS = 2


def font(size, bold=False):
    for name in (("msjhbd.ttc" if bold else "msjh.ttc"), "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


F_TITLE, F_SUB, F_CAP, F_HEAD = font(24, True), font(16), font(14), font(30, True)


def paste_centered(card, img, box_xy, box_wh):
    x = box_xy[0] + (box_wh[0] - img.width) // 2
    y = box_xy[1] + (box_wh[1] - img.height) // 2
    card.paste(img, (x, y), img)


def blender_view(renders, file_id, view, box):
    """A Blender render cropped to the model and fitted into `box` (RGBA)."""
    path = Path(renders) / f"{file_id}_{view}.png"
    if not path.is_file():
        raise SystemExit(f"missing render {path}; run tools/build_models.py first "
                         "(or pass --software)")
    img = Image.open(path).convert("RGBA")
    bbox = img.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    img = img.crop(bbox)
    sc = min(box[0] * (1 - 2 * FIT_MARGIN) / img.width,
             box[1] * (1 - 2 * FIT_MARGIN) / img.height)
    size = (max(1, round(img.width * sc)), max(1, round(img.height * sc)))
    return img.resize(size, Image.Resampling.LANCZOS)


def make_card(name, file_id, size_m, zip_path, renders=None):
    model = None if renders else load(zip_path)
    card = Image.new("RGB", (CARD_W, CARD_H), CARD)
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, CARD_W - 1, CARD_H - 1), outline=LINE)
    zh, _, en = name.partition(" ")
    d.text((PAD, 10), zh, font=F_TITLE, fill=INK)
    d.text((PAD + d.textlength(zh, font=F_TITLE) + 14, 17), en, font=F_SUB, fill=MUTED)
    dims = f"{size_m[0]:.2f} × {size_m[1]:.2f} × {size_m[2]:.2f} m（寬 × 長 × 高）　{file_id}.zip"
    w = d.textlength(dims, font=F_CAP)
    d.text((CARD_W - PAD - w, 19), dims, font=F_CAP, fill=MUTED)

    y0 = 52
    x = PAD
    top = blender_view(renders, file_id, "top", TOP_BOX) if renders else top_view(model, TOP_BOX)[0]
    paste_centered(card, top, (x, y0), TOP_BOX)
    d.text((x, y0 + TOP_BOX[1] + 4), "正上方（車頭朝上）", font=F_CAP, fill=MUTED)
    x += TOP_BOX[0] + 40
    side = (blender_view(renders, file_id, "side", SIDE_BOX) if renders
            else side_view(model, SIDE_BOX)[0])
    paste_centered(card, side, (x, y0), SIDE_BOX)
    d.text((x, y0 + SIDE_BOX[1] + 4), "左側面（車頭朝左）", font=F_CAP, fill=MUTED)
    x += SIDE_BOX[0] + 40
    tq = (blender_view(renders, file_id, "tq", TQ_BOX) if renders
          else three_quarter_view(model, TQ_BOX, yaw=45.0, pitch=30.0))
    paste_centered(card, tq, (x, y0), TQ_BOX)
    d.text((x, y0 + TQ_BOX[1] + 4), "前左 45 度", font=F_CAP, fill=MUTED)
    return card


def sheet(title, cards, out_path, note):
    rows = (len(cards) + COLS - 1) // COLS
    gap = 14
    head = 70
    w = COLS * CARD_W + (COLS + 1) * gap
    h = head + rows * (CARD_H + gap) + gap
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    d.text((gap + 4, 16), title, font=F_HEAD, fill=INK)
    d.text((w - gap - d.textlength(note, font=F_SUB), 30), note, font=F_SUB, fill=MUTED)
    for i, card in enumerate(cards):
        r, c = divmod(i, COLS)
        img.paste(card, (gap + c * (CARD_W + gap), head + r * (CARD_H + gap)))
    img.save(out_path, optimize=True)
    print(f"{out_path}  {img.width}x{img.height}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", type=Path, default=ROOT / "docs" / "preview")
    ap.add_argument("--assets", type=Path, default=ASSETS)
    ap.add_argument("--renders", type=Path, default=RENDERS)
    ap.add_argument("--software", action="store_true",
                    help="use tools/preview.py's renderer instead of the Blender renders")
    args = ap.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    renders = None if args.software else args.renders
    note = "離線算圖（軟體算圖），非 ATAK 實機畫面" if args.software else         "Blender 離線算圖，非 ATAK 實機畫面"
    catalog = json.loads((args.assets / "catalog.json").read_text(encoding="utf-8"))
    all_cards = []
    for cat in catalog["categories"]:
        cards = [make_card(v["name"], v["file"][:-4], v["size_m"],
                           args.assets / cat["directory"] / v["file"], renders)
                 for v in cat["vehicles"]]
        sheet(f"{cat['name']}（{len(cards)}）", cards, out / f"overview_{cat['directory']}.png",
              note)
        all_cards += cards
    sheet(f"臺灣公務車輛模型總覽（{len(all_cards)}）", all_cards, out / "overview_all.png", note)


if __name__ == "__main__":
    main()
