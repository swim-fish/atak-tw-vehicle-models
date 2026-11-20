"""Generate the model archives and catalog.json under app/src/main/assets/tw_vehicle_models/.

Usage:
  python tools/build_models.py [--preview DIR] [--blender PATH] [--jobs N] [--no-renders]
  python tools/build_models.py --no-blender          (ship the raw, unrefined models)
  python tools/build_models.py --out DIR --blend-dir DIR [--only ID,ID]   (scratch build)

Pipeline:
  1. tools/vehicles.py + tools/modelgen.py generate each raw low-poly model and record
     how it was constructed (parts, materials, painted atlas).
  2. tools/blender_refine.py, run by Blender in background mode, refines the model
     (bevels, rebuilt wheels and cylinders, smooth shading, unique UVs, baked paint +
     ambient occlusion), saves blender/<category>/<id>.blend and dumps the final mesh.
  3. This script writes the .DAE with the project's own COLLADA writer
     (tools/meshdata.py), packs the ZIP, checks the model rules and writes catalog.json
     and blender/validation.json.

Intermediate files go to build/blender_stage/ (raw archives, Blender inputs and
outputs, logs, renders).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from meshdata import dae_bytes, zip_bytes  # noqa: E402
from vehicles import ALIASES, CATEGORY_NAMES, VEHICLES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"
BLEND_DIR = ROOT / "blender"
WORK = ROOT / "build" / "blender_stage"
REFINE_SCRIPT = Path(__file__).resolve().parent / "blender_refine.py"
# Viewer settings for the saved .blend (colour, Export shown); not part of the stamp,
# because it never changes the shipped data
PRESENT_SCRIPT = Path(__file__).resolve().parent / "blender_present.py"

# Bump whenever an archive or a name changes: the plugin re-extracts the archives and
# clears the cached palette icons when this differs from the installed version.
CATALOG_VERSION = 13

# Category names of earlier catalogs that no model uses any more.  The plugin deletes
# their cached palette icons; alias categories are added automatically.
RETIRED_CATEGORIES = ["臺灣國道 TW Freeway"]

# "zh_en": "水箱消防車 Fire Pumper"; "en": "TW Fire Pumper"
NAME_STYLE = "zh_en"

MAX_TRIANGLES = 10000
PREFERRED_TRIANGLES = 5000
MAX_ZIP_BYTES = 700 * 1024
PREFERRED_ZIP_BYTES = 400 * 1024
PREFERRED_TEXTURE = 512
# The refined models keep 512 x 512 textures (blender_refine.RULES["texture_max"]).  The
# unique UV layout needed for the ambient-occlusion bake therefore has a lower texel
# density on large vehicles than the raw shared atlas; 1024 px textures were tried and
# dropped because they made the APK about 12 MB.
MAX_TEXTURE = 512
TEXTURE_COLOURS = 256           # palette size of the shipped texture
BOUNDS_TOLERANCE = 0.02         # refined bounds within 2 % (or 1 cm) of the raw model
MIN_BLENDER = (4, 2)

# Models whose footprint is intentionally not symmetric about the centreline
ASYMMETRIC = {"tw-excavator", "tw-mobile-crane"}
# Boats sit with Y = 0 at the waterline, so their lowest point is below zero
WATERLINE = {"tw-rescue-boat", "tw-coast-guard-boat"}


def display_name(zh: str, en: str, *, category: bool = False) -> str:
    if NAME_STYLE == "zh_en":
        return f"{zh} {en}"
    return en if category else f"TW {en}"


# ---- Blender ------------------------------------------------------------------------
def find_blender(explicit: str | None) -> Path | None:
    cands = []
    if explicit:
        cands.append(explicit)
    if os.environ.get("BLENDER"):
        cands.append(os.environ["BLENDER"])
    w = shutil.which("blender")
    if w:
        cands.append(w)

    def ver(p):
        m = re.search(r"Blender (\d+)\.(\d+)", p)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

    cands += sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe"),
                    key=ver, reverse=True)
    cands += ["/Applications/Blender.app/Contents/MacOS/Blender"]
    for c in cands:
        if c and Path(c).is_file():
            return Path(c)
    return None


def blender_version(exe: Path) -> tuple[int, int, int]:
    out = subprocess.run([str(exe), "--version"], capture_output=True, text=True,
                         timeout=120).stdout
    m = re.search(r"Blender (\d+)\.(\d+)\.(\d+)", out)
    if not m:
        raise SystemExit(f"cannot read the Blender version from {exe}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def refine_stamp(model_id, version, renders) -> str:
    """Hash of everything the Blender stage of one model depends on."""
    h = hashlib.sha256()
    h.update(REFINE_SCRIPT.read_bytes())
    h.update(repr((tuple(version), bool(renders))).encode())
    for suffix in (".json", "_source.png", "_atlas.png"):
        h.update((WORK / "in" / f"{model_id}{suffix}").read_bytes())
    return h.hexdigest()


def refine_cached(model_id, blend_path, renders, stamp) -> bool:
    """True when the outputs of an earlier Blender run with the same inputs are all there."""
    out = WORK / "refined"
    stamp_file = out / f"{model_id}.stamp"
    wanted = [out / f"{model_id}.json", out / f"{model_id}.png", Path(blend_path)]
    if renders:
        wanted += [WORK / "renders" / f"{model_id}_{v}.png" for v in ("top", "side", "tq")]
    return (stamp_file.is_file() and stamp_file.read_text(encoding="ascii").strip() == stamp
            and all(f.is_file() for f in wanted))


def run_refine(exe, model_id, blend_path, renders, threads):
    inp = WORK / "in"
    cmd = [str(exe), "--background", "--factory-startup", "--python-exit-code", "1",
           "--python", str(REFINE_SCRIPT), "--",
           "--raw", str(inp / f"{model_id}.json"),
           "--source", str(inp / f"{model_id}_source.png"),
           "--atlas", str(inp / f"{model_id}_atlas.png"),
           "--out", str(WORK / "refined"), "--blend", str(blend_path),
           "--threads", str(threads)]
    if renders:
        cmd += ["--renders", str(WORK / "renders")]
    log = WORK / "logs" / f"{model_id}.log"
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=3600)
    out = r.stdout + "\n--- stderr ---\n" + r.stderr
    ok = r.returncode == 0 and (WORK / "refined" / f"{model_id}.json").is_file()
    if ok:
        # Viewer settings for the saved .blend only; the shipped data is already written
        p = subprocess.run([str(exe), "--background", "--factory-startup",
                            "--python-exit-code", "1", "--python", str(PRESENT_SCRIPT),
                            "--", str(Path(blend_path).resolve())],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600)
        out += "\n--- present ---\n" + p.stdout + "\n--- stderr ---\n" + p.stderr
        ok = p.returncode == 0
    log.write_text(out, encoding="utf-8")
    return ok, log


# ---- checks -------------------------------------------------------------------------
def silhouette_components(positions, tris, cells=400):
    """Connected pieces (8-neighbour) of the top-down silhouette, rasterised so the
    longer side spans `cells` pixels (twice the 200 px palette icon)."""
    xs = [p[0] for p in positions]
    zs = [p[2] for p in positions]
    x0, z0 = min(xs), min(zs)
    span = max(max(xs) - x0, max(zs) - z0, 1e-6)
    sc = (cells - 1) / span
    W = int((max(xs) - x0) * sc) + 2
    H = int((max(zs) - z0) * sc) + 2
    grid = bytearray(W * H)
    pts = [((p[0] - x0) * sc, (p[2] - z0) * sc) for p in positions]
    for a, b, c in tris:
        (ax, ay), (bx, by), (cx, cy) = pts[a], pts[b], pts[c]
        for px, py in ((ax, ay), (bx, by), (cx, cy), ((ax + bx + cx) / 3, (ay + by + cy) / 3)):
            grid[int(py) * W + int(px)] = 1
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(area) < 1e-12:
            continue
        for py in range(max(0, int(min(ay, by, cy))), min(H - 1, int(max(ay, by, cy))) + 1):
            yc = py + 0.5
            for px in range(max(0, int(min(ax, bx, cx))), min(W - 1, int(max(ax, bx, cx))) + 1):
                xc = px + 0.5
                w0 = (bx - xc) * (cy - yc) - (cx - xc) * (by - yc)
                w1 = (cx - xc) * (ay - yc) - (ax - xc) * (cy - yc)
                w2 = (ax - xc) * (by - yc) - (bx - xc) * (ay - yc)
                if (w0 >= 0 and w1 >= 0 and w2 >= 0) or (w0 <= 0 and w1 <= 0 and w2 <= 0):
                    grid[py * W + px] = 1
    seen = bytearray(W * H)
    comps = 0
    for start in range(W * H):
        if not grid[start] or seen[start]:
            continue
        comps += 1
        stack = [start]
        seen[start] = 1
        while stack:
            k = stack.pop()
            y, x = divmod(k, W)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < H and 0 <= xx < W:
                        kk = yy * W + xx
                        if grid[kk] and not seen[kk]:
                            seen[kk] = 1
                            stack.append(kk)
    return comps


def dims(lo, hi):
    return [round(hi[0] - lo[0], 3), round(hi[2] - lo[2], 3), round(hi[1] - lo[1], 3)]


def check_mesh(model_id, positions, normals, uvs, tris, data, tex_size, raw_dims, raw_lo,
               raw_comps):
    """Model rules on the final mesh and archive; returns (problems, notes, info)."""
    problems, notes = [], []
    lo = [min(p[i] for p in positions) for i in range(3)]
    hi = [max(p[i] for p in positions) for i in range(3)]
    d = dims(lo, hi)
    ground = round(lo[1], 4)
    centre = round((lo[0] + hi[0]) / 2, 4)
    if model_id in WATERLINE:
        if abs(lo[1] - raw_lo[1]) > max(BOUNDS_TOLERANCE * raw_dims[2], 0.01):
            problems.append(f"draught changed {raw_lo[1]:.3f} -> {lo[1]:.3f}")
    elif abs(ground) > 0.001:
        problems.append(f"lowest point {ground}")
    if abs(centre) > 0.001 and model_id not in ASYMMETRIC:
        problems.append(f"off-centre x {centre}")
    for name, a, b in zip(("width", "length", "height"), raw_dims, d):
        if abs(a - b) > max(BOUNDS_TOLERANCE * a, 0.01):
            problems.append(f"{name} {a} -> {b}")
    if len(tris) > MAX_TRIANGLES:
        problems.append("too many triangles")
    elif len(tris) > PREFERRED_TRIANGLES:
        notes.append(f"over preferred {PREFERRED_TRIANGLES} triangles")
    if len(data) > MAX_ZIP_BYTES:
        problems.append("zip too large")
    elif len(data) > PREFERRED_ZIP_BYTES:
        notes.append("over preferred 400 KB")
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        members = zf.namelist()
        png = Image.open(io.BytesIO(zf.read(f"{model_id}.png"))) if f"{model_id}.png" in members else None
    # exactly one model file, upper-case .DAE (ATAK applies an extra axis conversion
    # to URIs containing lower-case ".dae"), plus PNG textures, all at the root
    if (sorted(members) != sorted([f"{model_id}.DAE", f"{model_id}.png"])
            or any("/" in n for n in members)):
        problems.append(f"zip members {members}")
    if png is None or png.size != (tex_size, tex_size):
        problems.append("texture size mismatch")
    elif "A" in png.getbands() and png.getchannel("A").getextrema()[0] < 77:
        problems.append("texels with alpha < 0.3")
    if tex_size > MAX_TEXTURE or tex_size & (tex_size - 1):
        problems.append(f"texture {tex_size} px")
    elif tex_size > PREFERRED_TEXTURE:
        notes.append(f"texture {tex_size} px (exception)")
    if not all(0.0 <= u <= 1.0 and 0.0 <= t <= 1.0 for u, t in uvs):
        problems.append("UV outside 0..1")
    bad_n = sum(1 for n in normals if abs(math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) - 1) > 0.01)
    if bad_n:
        problems.append(f"{bad_n} non-unit normals")
    comps = silhouette_components(positions, tris)
    if comps > raw_comps:
        problems.append(f"top-down silhouette in {comps} pieces (raw {raw_comps})")
    elif comps > 1:
        notes.append(f"top-down silhouette in {comps} pieces, as raw")
    info = {"bounds": [[round(v, 4) for v in lo], [round(v, 4) for v in hi]], "size_m": d,
            "ground": ground, "center_x": centre, "silhouette_pieces": comps,
            "zip_bytes": len(data), "texture": tex_size}
    return problems, notes, info


def png_rgb(path: Path) -> bytes:
    """The baked texture as an opaque 256-colour PNG.

    A palette roughly halves the archive (the bake is mostly flat paint plus soft
    occlusion gradients) with no visible difference at the sizes ATAK draws.
    """
    img = Image.open(path).convert("RGB")
    img = img.quantize(TEXTURE_COLOURS, method=Image.Quantize.MEDIANCUT,
                       dither=Image.Dither.NONE)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ---- main ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--preview", type=Path, help="also write offline preview sheets here")
    ap.add_argument("--out", type=Path, default=OUT, help="output directory (default: assets)")
    ap.add_argument("--blend-dir", type=Path, default=BLEND_DIR,
                    help="where the .blend sources and validation.json go")
    ap.add_argument("--blender", help="Blender executable (default: $BLENDER, PATH, "
                    "standard install locations)")
    ap.add_argument("--no-blender", action="store_true",
                    help="skip the refinement stage and ship the raw models")
    ap.add_argument("--no-renders", action="store_true", help="skip the Blender renders")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    ap.add_argument("--only", help="comma-separated model ids (development; no catalog)")
    ap.add_argument("--force", action="store_true",
                    help="run the Blender stage for every model, ignoring earlier results")
    args = ap.parse_args()

    exe = None
    if args.no_blender:
        print("WARNING: --no-blender: shipping the RAW generated models without the "
              "Blender refinement stage")
    else:
        exe = find_blender(args.blender)
        if exe is None:
            print(f"ERROR: Blender {MIN_BLENDER[0]}.{MIN_BLENDER[1]}+ not found. Install it, "
                  "set BLENDER or pass --blender PATH (or --no-blender to ship the "
                  "unrefined models).", file=sys.stderr)
            return 2
        ver = blender_version(exe)
        if ver[:2] < MIN_BLENDER:
            print(f"ERROR: {exe} is Blender {'.'.join(map(str, ver))}; "
                  f"{MIN_BLENDER[0]}.{MIN_BLENDER[1]}+ is required.", file=sys.stderr)
            return 2
        print(f"Blender {'.'.join(map(str, ver))}: {exe}")

    only = set(args.only.split(",")) if args.only else None
    vehicles = [v for v in VEHICLES if not only or v[4] in only]
    if only and len(vehicles) != len(only):
        print(f"unknown ids in --only: {sorted(only - {v[4] for v in VEHICLES})}")
        return 2
    preview_dir = args.preview
    if preview_dir:
        preview_dir.mkdir(parents=True, exist_ok=True)
        from preview import contact_sheets, render

    for sub in ("in", "refined", "logs", "raw"):
        (WORK / sub).mkdir(parents=True, exist_ok=True)

    # 1. raw models
    raw = {}
    for cat, priority, zh, en, model_id, builder in vehicles:
        directory = CATEGORY_NAMES[cat][2]
        model = builder(model_id)
        s = model.summary()
        lo, hi = model.bounds()
        data = model.zip_bytes()
        rp = WORK / "raw" / directory / f"{model_id}.zip"
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_bytes(data)
        raw_tris = [tuple(t) for t in model.tris]
        raw[model_id] = {"summary": s, "zip": data, "lo": lo, "hi": hi,
                         "dims": dims(lo, hi),
                         "components": silhouette_components([v[0:3] for v in model.vlist],
                                                             raw_tris)}
        if exe:
            (WORK / "in" / f"{model_id}.json").write_text(
                json.dumps(model.raw_export(4), separators=(",", ":")), encoding="utf-8")
            (WORK / "in" / f"{model_id}_source.png").write_bytes(model.atlas_png(4))
            (WORK / "in" / f"{model_id}_atlas.png").write_bytes(model.atlas_png(1))

    # 2. Blender refinement, several models in parallel
    refined_ok = {}
    if exe:
        jobs = max(1, args.jobs)
        threads = max(1, (os.cpu_count() or 4) // jobs)
        print(f"refining {len(vehicles)} models in Blender ({jobs} jobs x {threads} threads)")

        renders = not args.no_renders
        reused = []

        def task(v):
            directory = CATEGORY_NAMES[v[0]][2]
            blend = args.blend_dir / directory / f"{v[4]}.blend"
            stamp = refine_stamp(v[4], ver, renders)
            # A model whose inputs did not change keeps its earlier Blender result
            if not args.force and refine_cached(v[4], blend, renders, stamp):
                reused.append(v[4])
                return v[4], True, None
            ok, log = run_refine(exe, v[4], blend, renders, threads)
            if ok:
                (WORK / "refined" / f"{v[4]}.stamp").write_text(stamp, encoding="ascii")
            return v[4], ok, log

        with ThreadPoolExecutor(jobs) as pool:
            for model_id, ok, log in pool.map(task, vehicles):
                refined_ok[model_id] = ok
                if not ok:
                    print(f"FAIL Blender stage for {model_id}, see {log}")
        print(f"Blender stage: {len(vehicles) - len(reused)} run, {len(reused)} reused "
              "(inputs unchanged; --force reruns them)")

    # 3. archives, checks, catalog
    if args.out.exists() and not only:
        shutil.rmtree(args.out)
    by_cat: dict[str, list] = {}
    failures = 0
    names = set()
    previews = []
    validation = {}
    for cat, priority, zh, en, model_id, builder in vehicles:
        cat_zh, cat_en, directory = CATEGORY_NAMES[cat]
        d = args.out / directory
        d.mkdir(parents=True, exist_ok=True)
        r = raw[model_id]
        name = display_name(zh, en)
        problems, notes = [], []
        if exe:
            if not refined_ok.get(model_id):
                failures += 1
                print(f"FAIL {directory}/{model_id}.zip not refined")
                continue
            ref = json.loads((WORK / "refined" / f"{model_id}.json").read_text(encoding="utf-8"))
            st = ref["stats"]
            png = png_rgb(WORK / "refined" / f"{model_id}.png")
            dae = dae_bytes(model_id, ref["positions"], ref["normals"], ref["uvs"], ref["tris"],
                            tool="atak-tw-vehicle-models modelgen + blender_refine")
            data = zip_bytes(model_id, dae, png)
            problems, notes, info = check_mesh(
                model_id, ref["positions"], ref["normals"], ref["uvs"], ref["tris"], data,
                st["texture"], r["dims"], r["lo"], r["components"])
            tris, tex, density = len(ref["tris"]), st["texture"], st["texel_density_px_m"]
            size_m = [round(v, 2) for v in info["size_m"]]
            validation[model_id] = {
                "category": directory,
                "blend": f"blender/{directory}/{model_id}.blend",
                "blender": st["blender"],
                "triangles": {"raw": r["summary"]["triangles"], "blender_base": st["base_triangles"],
                              "evaluated_export": tris},
                "objects": st["objects"],
                "bevelled": st["bevel"],
                "rebuilt_parts": st["rebuilt_parts"],
                "raw_size_m": r["dims"],
                "refined_size_m": info["size_m"],
                "raw_bounds": [[round(v, 4) for v in r["lo"]], [round(v, 4) for v in r["hi"]]],
                "refined_bounds": info["bounds"],
                "ground": info["ground"],
                "center_x": info["center_x"],
                "texture_px": tex,
                "texel_density_px_m": density,
                "ambient_occlusion": st["ao"],
                "zip_bytes": len(data),
                "zip_sha256": hashlib.sha256(data).hexdigest(),
                "silhouette_pieces": {"raw": r["components"], "refined": info["silhouette_pieces"]},
                "checks_failed": problems,
                "notes": notes,
                "status": "met" if not problems else "needs work",
            }
        else:
            s = r["summary"]
            data = r["zip"]
            tris, tex, density = s["triangles"], s["texture"], s["density"]
            size_m = [s["width"], s["length"], s["height"]]
            if model_id not in WATERLINE and abs(s["ground"]) > 0.001:
                problems.append(f"lowest point {s['ground']}")
            if abs(s["center_x"]) > 0.001 and model_id not in ASYMMETRIC:
                problems.append(f"off-centre x {s['center_x']}")
            if not s["uv_ok"]:
                problems.append("UV outside 0..1")
            if len(data) > MAX_ZIP_BYTES:
                problems.append("zip too large")
        path = d / f"{model_id}.zip"
        path.write_bytes(data)
        if (cat, name) in names:
            problems.append("duplicate name")
        names.add((cat, name))
        failures += 1 if problems else 0
        note = f" ({'; '.join(notes)})" if notes else ""
        print(f"{'FAIL' if problems else 'ok  '} {directory}/{model_id}.zip "
              f"W{size_m[0]} L{size_m[1]} H{size_m[2]} tris={r['summary']['triangles']}->{tris} "
              f"zip={len(data)}B tex={tex}px@{density}px/m{note} {'; '.join(problems)}")
        by_cat.setdefault(cat, []).append(
            {"name": name, "file": f"{model_id}.zip", "priority": priority,
             "size_m": size_m,
             "sha256": hashlib.sha256(data).hexdigest(),
             **({"aliases": [{"category": c, "name": n} for c, n in ALIASES[model_id]]}
                if model_id in ALIASES else {})})
        if preview_dir:
            previews.append((model_id, render(path, preview_dir / f"{model_id}.png")))

    if only:
        print(f"{len(vehicles)} models (--only: catalog.json and validation.json not written), "
              f"{failures} failing")
        return 1 if failures else 0

    catalog = {"version": CATALOG_VERSION, "categories": []}
    for cat, (cat_zh, cat_en, directory) in CATEGORY_NAMES.items():
        if cat in by_cat:
            catalog["categories"].append({
                "name": display_name(cat_zh, cat_en, category=True),
                "directory": directory,
                "vehicles": by_cat[cat],
            })
    current_cats = {c["name"] for c in catalog["categories"]}
    retired = [c for c in dict.fromkeys(
        RETIRED_CATEGORIES + [c for pairs in ALIASES.values() for c, _ in pairs])
        if c not in current_cats]
    if retired:
        catalog["retired_categories"] = retired
    (args.out / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        newline="\n")
    if exe:
        args.blend_dir.mkdir(parents=True, exist_ok=True)
        (args.blend_dir / "validation.json").write_text(
            json.dumps({"catalog_version": CATALOG_VERSION, "models": validation},
                       ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8", newline="\n")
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
    if not exe:
        print("WARNING: models are UNREFINED (--no-blender)")
    print(f"{len(VEHICLES)} models, {failures} failing")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
