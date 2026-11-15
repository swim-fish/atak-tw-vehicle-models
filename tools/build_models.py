"""Generate the model archives and catalog.json under app/src/main/assets/tw_vehicle_models/.

Usage: python tools/build_models.py [--preview DIR]
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from vehicles import ALIASES, CATEGORY_NAMES, VEHICLES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"

# Bump whenever an archive or a name changes: the plugin re-extracts the archives and
# clears the cached palette icons when this differs from the installed version.
CATALOG_VERSION = 5

# "zh_en": "水箱消防車 Fire Pumper"; "en": "TW Fire Pumper"
NAME_STYLE = "zh_en"

MAX_TRIANGLES = 10000
MAX_ZIP_BYTES = 700 * 1024
PREFERRED_ZIP_BYTES = 400 * 1024
MAX_TEXTURE = 512  # power of two, at most 512 x 512


def display_name(zh: str, en: str, *, category: bool = False) -> str:
    if NAME_STYLE == "zh_en":
        return f"{zh} {en}"
    return en if category else f"TW {en}"


def main() -> int:
    preview_dir = None
    if "--preview" in sys.argv:
        preview_dir = Path(sys.argv[sys.argv.index("--preview") + 1])
        preview_dir.mkdir(parents=True, exist_ok=True)
        from preview import contact_sheets, render

    if OUT.exists():
        shutil.rmtree(OUT)
    by_cat: dict[str, list] = {}
    failures = 0
    names = set()
    previews = []
    for cat, priority, zh, en, model_id, builder in VEHICLES:
        cat_zh, cat_en, directory = CATEGORY_NAMES[cat]
        d = OUT / directory
        d.mkdir(parents=True, exist_ok=True)
        model = builder(model_id)
        s = model.summary()
        data = model.zip_bytes()
        path = d / f"{model_id}.zip"
        path.write_bytes(data)
        name = display_name(zh, en)
        problems = []
        if model_id not in WATERLINE and abs(s["ground"]) > 0.001:
            problems.append(f"lowest point {s['ground']}")
        if abs(s["center_x"]) > 0.001 and model_id not in ASYMMETRIC:
            problems.append(f"off-centre x {s['center_x']}")
        if s["triangles"] > MAX_TRIANGLES:
            problems.append("too many triangles")
        if len(data) > MAX_ZIP_BYTES:
            problems.append("zip too large")
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            members = zf.namelist()
        # exactly one model file, upper-case .DAE (ATAK applies an extra axis conversion
        # to URIs containing lower-case ".dae"), plus PNG textures, all at the root
        if (sorted(members) != sorted([f"{model_id}.DAE", f"{model_id}.png"])
                or any("/" in n for n in members)):
            problems.append(f"zip members {members}")
        tex = s["texture"]
        if tex > MAX_TEXTURE or tex & (tex - 1):
            problems.append(f"texture {tex} px")
        if not s["uv_ok"]:
            problems.append("UV outside 0..1")
        note = " (over preferred 400 KB)" if len(data) > PREFERRED_ZIP_BYTES else ""
        if (cat, name) in names:
            problems.append("duplicate name")
        names.add((cat, name))
        failures += 1 if problems else 0
        print(f"{'FAIL' if problems else 'ok  '} {directory}/{model_id}.zip "
              f"W{s['width']} L{s['length']} H{s['height']} tris={s['triangles']} "
              f"zip={len(data)}B{note} tex={tex}px@{s['density']}px/m "
              f"{'; '.join(problems)}")
        by_cat.setdefault(cat, []).append(
            {"name": name, "file": f"{model_id}.zip", "priority": priority,
             "size_m": [s["width"], s["length"], s["height"]],
             **({"aliases": [{"category": c, "name": n} for c, n in ALIASES[model_id]]}
                if model_id in ALIASES else {})})
        if preview_dir:
            previews.append((model_id, render(path, preview_dir / f"{model_id}.png")))

    catalog = {"version": CATALOG_VERSION, "categories": []}
    for cat, (cat_zh, cat_en, directory) in CATEGORY_NAMES.items():
        if cat in by_cat:
            catalog["categories"].append({
                "name": display_name(cat_zh, cat_en, category=True),
                "directory": directory,
                "vehicles": by_cat[cat],
            })
    (OUT / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        newline="\n")
    if preview_dir:
        contact_sheets(previews, preview_dir)
    # An alias must not collide with a current name or with another alias
    current = {(c["name"], v["name"]) for c in catalog["categories"] for v in c["vehicles"]}
    seen = set()
    known_ids = {v[4] for v in VEHICLES}
    for model_id, pairs in ALIASES.items():
        if model_id not in known_ids:
            print(f"FAIL alias for unknown model {model_id}")
            failures += 1
        for pair in pairs:
            if pair in current or pair in seen:
                print(f"FAIL alias {pair} collides with another name")
                failures += 1
            seen.add(pair)
    print(f"{len(VEHICLES)} models, {failures} failing")
    return 1 if failures else 0


# Models whose footprint is intentionally not symmetric about the centreline
ASYMMETRIC = {"tw-excavator", "tw-mobile-crane"}
# Boats sit with Y = 0 at the waterline, so their lowest point is below zero
WATERLINE = {"tw-rescue-boat", "tw-coast-guard-boat"}

if __name__ == "__main__":
    sys.exit(main())
