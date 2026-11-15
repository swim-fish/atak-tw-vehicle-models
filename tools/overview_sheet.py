"""Overview sheets: every model from directly above, from the side and at 45 degrees.

Usage: python tools/overview_sheet.py [OUT_DIR]   (default: docs/preview)

Writes overview_all.png plus one overview_<category-dir>.png per category.  These are
offline renders of the generated archives, not ATAK screenshots.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from preview import load, side_view, three_quarter_view, top_view  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"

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


def make_card(name, file_id, size_m, zip_path):
    model = load(zip_path)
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
    top, _ = top_view(model, TOP_BOX)
    paste_centered(card, top, (x, y0), TOP_BOX)
    d.text((x, y0 + TOP_BOX[1] + 4), "正上方（車頭朝上）", font=F_CAP, fill=MUTED)
    x += TOP_BOX[0] + 40
    side, _ = side_view(model, SIDE_BOX)
    paste_centered(card, side, (x, y0), SIDE_BOX)
    d.text((x, y0 + SIDE_BOX[1] + 4), "左側面（車頭朝左）", font=F_CAP, fill=MUTED)
    x += SIDE_BOX[0] + 40
    tq = three_quarter_view(model, TQ_BOX, yaw=45.0, pitch=30.0)
    paste_centered(card, tq, (x, y0), TQ_BOX)
    d.text((x, y0 + TQ_BOX[1] + 4), "前左 45 度", font=F_CAP, fill=MUTED)
    return card


def sheet(title, cards, out_path):
    rows = (len(cards) + COLS - 1) // COLS
    gap = 14
    head = 70
    w = COLS * CARD_W + (COLS + 1) * gap
    h = head + rows * (CARD_H + gap) + gap
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    d.text((gap + 4, 16), title, font=F_HEAD, fill=INK)
    note = "離線算圖，非 ATAK 實機畫面"
    d.text((w - gap - d.textlength(note, font=F_SUB), 30), note, font=F_SUB, fill=MUTED)
    for i, card in enumerate(cards):
        r, c = divmod(i, COLS)
        img.paste(card, (gap + c * (CARD_W + gap), head + r * (CARD_H + gap)))
    img.save(out_path, optimize=True)
    print(f"{out_path}  {img.width}x{img.height}")


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    catalog = json.loads((ASSETS / "catalog.json").read_text(encoding="utf-8"))
    all_cards = []
    for cat in catalog["categories"]:
        cards = [make_card(v["name"], v["file"][:-4], v["size_m"],
                           ASSETS / cat["directory"] / v["file"]) for v in cat["vehicles"]]
        sheet(f"{cat['name']}（{len(cards)}）", cards, out / f"overview_{cat['directory']}.png")
        all_cards += cards
    sheet(f"臺灣公務車輛模型總覽（{len(all_cards)}）", all_cards, out / "overview_all.png")


if __name__ == "__main__":
    main()
