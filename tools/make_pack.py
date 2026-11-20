"""Write a model pack (.twvm) from the built model archives.

Usage:
  python tools/make_pack.py OUT.twvm [--id ID] [--version N] [--title TEXT]
                            [--min-plugin X.Y.Z] [--only ID,ID] [--assets DIR]
                            [--model "SRC=CATEGORY|DIRECTORY|NAME[|FILE]" ...]

The pack is made from what tools/build_models.py already wrote to
app/src/main/assets/tw_vehicle_models/ (catalog.json and the model ZIPs); Blender is
not run.  --only keeps a subset of the models (model id = archive name without .zip),
for example to make a one-model test pack.  --model (repeatable, replaces --only) puts
the archive of model SRC into the pack under another category, directory, name and,
optionally, archive file name: to add a new model from an existing archive, or to
override an existing category/name with a visibly different archive (test packs).
Remapped models carry no aliases, and the pack has no retired_categories.

The output is deterministic: the same input gives a byte-identical file (fixed entry
order and timestamps, fixed attributes).  The pack is checked with tools/verify_pack.py
before it is written.  Packs are not signed.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import verify_pack  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"

DEFAULT_ID = "tw-vehicles"
DEFAULT_TITLE = "臺灣車輛模型"
# First plugin version that is meant to install packs.  Raise it when a pack needs a
# newer plugin (new pack.json or catalog.json fields, new rules).
DEFAULT_MIN_PLUGIN = "0.2.0"
ZIP_DATE = (2026, 1, 1, 0, 0, 0)


def catalog_bytes(catalog: dict) -> bytes:
    """Same serialisation as tools/build_models.py."""
    return (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def select(catalog: dict, only: set[str] | None) -> dict:
    """The catalog limited to the model ids in `only` (all when None)."""
    if only is None:
        return catalog
    out = dict(catalog)
    out["categories"] = []
    found = set()
    for cat in catalog["categories"]:
        vehicles = [v for v in cat["vehicles"] if v["file"][:-len(".zip")] in only]
        found |= {v["file"][:-len(".zip")] for v in vehicles}
        if vehicles:
            out["categories"].append({**cat, "vehicles": vehicles})
    unknown = only - found
    if unknown:
        raise SystemExit(f"unknown model ids in --only: {sorted(unknown)}")
    return out


def remap(catalog: dict, specs: list[str]) -> tuple[dict, dict[str, str]]:
    """Catalog built from --model specs; also returns {pack path: asset path}."""
    by_id = {}
    for cat in catalog["categories"]:
        for v in cat["vehicles"]:
            by_id[v["file"][:-len(".zip")]] = (cat, v)
    out = {k: v for k, v in catalog.items() if k not in ("categories", "retired_categories")}
    out["categories"] = []
    cats: dict[tuple[str, str], dict] = {}
    sources: dict[str, str] = {}
    for spec in specs:
        src, sep, rest = spec.partition("=")
        fields = rest.split("|")
        if not sep or len(fields) not in (3, 4) or src not in by_id:
            raise SystemExit(f"bad --model {spec!r}: expected an existing model id and "
                             "=CATEGORY|DIRECTORY|NAME[|FILE]")
        scat, sv = by_id[src]
        category, directory, name = fields[:3]
        file = fields[3] if len(fields) == 4 else sv["file"]
        key = (category, directory)
        if key not in cats:
            cats[key] = {"name": category, "directory": directory, "vehicles": []}
            out["categories"].append(cats[key])
        v = {k: x for k, x in sv.items() if k != "aliases"}
        v["name"], v["file"] = name, file
        cats[key]["vehicles"].append(v)
        sources[f"{directory}/{file}"] = f"{scat['directory']}/{sv['file']}"
    return out, sources


def entry(name: str, data: bytes, compress: int) -> tuple[zipfile.ZipInfo, bytes]:
    zi = zipfile.ZipInfo(name, ZIP_DATE)
    zi.compress_type = compress
    zi.create_system = 3            # zipfile's default depends on the host OS
    zi.external_attr = 0o644 << 16
    return zi, data


def build(assets: Path, pack_id: str, version: int, title: str, min_plugin: str,
          only: set[str] | None, models: list[str] | None = None) -> bytes:
    full = json.loads((assets / "catalog.json").read_text(encoding="utf-8"))
    sources: dict[str, str] = {}
    if models:
        catalog, sources = remap(full, models)
    else:
        catalog = select(full, only)
    cat_data = catalog_bytes(catalog)
    pack = {
        "schema": verify_pack.SCHEMA,
        "id": pack_id,
        "version": version,
        "min_plugin": min_plugin,
        "title": title,
        "catalog_sha256": hashlib.sha256(cat_data).hexdigest(),
    }
    pack_data = (json.dumps(pack, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    # pack.json first so that a reader can recognise the pack from the first entry
    entries = [entry(verify_pack.PACK_JSON, pack_data, zipfile.ZIP_DEFLATED),
               entry(verify_pack.CATALOG_JSON, cat_data, zipfile.ZIP_DEFLATED)]
    models = []
    for cat in catalog["categories"]:
        for v in cat["vehicles"]:
            path = f"{cat['directory']}/{v['file']}"
            data = (assets / sources.get(path, path)).read_bytes()
            if hashlib.sha256(data).hexdigest() != v["sha256"]:
                raise SystemExit(f"{path}: SHA-256 differs from catalog.json; rebuild the "
                                 "models first")
            models.append((path, data))
    # Model archives are already deflated; storing them keeps the pack fast to read
    entries += [entry(p, d, zipfile.ZIP_STORED) for p, d in sorted(models)]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for zi, data in entries:
            zf.writestr(zi, data, compresslevel=9)
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path, help="output file, normally *.twvm")
    ap.add_argument("--id", default=DEFAULT_ID, help=f"pack id (default {DEFAULT_ID})")
    ap.add_argument("--version", type=int,
                    help="pack version, a positive integer (default: the catalog version)")
    ap.add_argument("--title", default=DEFAULT_TITLE, help="title shown to the user")
    ap.add_argument("--min-plugin", default=DEFAULT_MIN_PLUGIN,
                    help=f"oldest plugin version that may install the pack "
                         f"(default {DEFAULT_MIN_PLUGIN})")
    ap.add_argument("--only", help="comma-separated model ids to include (default: all)")
    ap.add_argument("--model", action="append", metavar="SRC=CATEGORY|DIRECTORY|NAME[|FILE]",
                    help="include model SRC under another category/directory/name "
                         "(repeatable; replaces --only)")
    ap.add_argument("--assets", type=Path, default=ASSETS,
                    help="built catalog.json and model archives (default: the APK assets)")
    args = ap.parse_args()

    if args.out.suffix != ".twvm":
        print(f"WARNING: {args.out.name} does not end in .twvm; ATAK picks import "
              "handlers by extension first")
    version = args.version
    if version is None:
        version = json.loads((args.assets / "catalog.json").read_text(
            encoding="utf-8"))["version"]
    only = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
    data = build(args.assets, args.id, version, args.title, args.min_plugin, only,
                 args.model)

    problems = verify_pack.verify_bytes(data)
    if problems:
        print("ERROR: the pack breaks the pack rules:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(data)
    print(f"wrote {args.out} ({len(data)} bytes, sha256 "
          f"{hashlib.sha256(data).hexdigest()}): {verify_pack.summary(args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
