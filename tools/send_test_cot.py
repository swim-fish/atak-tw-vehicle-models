"""Place every catalog model on the map of a running ATAK by sending CoT events.

ATAK accepts CoT on UDP 4242.  Sending over a forwarded TCP 4242 connection was
accepted by the socket but ignored by ATAK-CIV 5.7.0.15, so for an emulator write the
events to files and send them from the device shell:

    python tools/send_test_cot.py --out-dir build/cot
    adb -s <serial> push build/cot /data/local/tmp/cot
    adb -s <serial> shell 'for f in /data/local/tmp/cot/*.xml; do         timeout 2 nc -u -w1 127.0.0.1 4242 < "$f"; done'

Without --out-dir the events are sent as UDP datagrams to --host (same network only).

Run with --delete first to remove the items of an earlier run (the grid positions
shift whenever the catalog grows).

The models are laid out in a grid (6 per row), all heading north.  A second block
places one model four times with headings 0 / 90 / 180 / 270 degrees.

--only ID,... places just those models, in a row two rows north of the grid, and leaves
everything else on the map alone (incremental acceptance runs).  --row N moves that row.

--catalog FILE places the models of a model pack instead: FILE is a pack (.twvm) or a
catalog.json.  The models go in rows north of the grid (from --row, default 2), with
uids twtest-<pack id>-<archive stem>, so they never collide with the built-in test items.
--pack-id sets the pack id (default: from the pack's pack.json, or a pack.json next to
the catalog file).  --only and --delete apply to the pack's models.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import socket
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

CATALOG = (Path(__file__).resolve().parent.parent / "app" / "src" / "main" / "assets"
           / "tw_vehicle_models" / "catalog.json")
COLS = 6
DX_M, DY_M = 25.0, 35.0


def event(uid, callsign, category, name, lat, lon, course):
    now = dt.datetime.now(dt.timezone.utc)
    fmt = "%Y-%m-%dT%H:%M:%S.000Z"
    t, stale = now.strftime(fmt), (now + dt.timedelta(days=2)).strftime(fmt)
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<event version="2.0" uid={quoteattr(uid)} type="u-d-v-m" how="h-e" '
        f'time="{t}" start="{t}" stale="{stale}">'
        f'<point lat="{lat:.7f}" lon="{lon:.7f}" hae="9999999.0" ce="9999999.0" le="9999999.0"/>'
        f'<detail>'
        f'<contact callsign={quoteattr(callsign)}/>'
        f'<model type="vehicle" name={quoteattr(name)} category={quoteattr(category)} outline="false"/>'
        f'<track course="{course:.1f}"/>'
        f'</detail></event>'
    ).encode("utf-8")


def delete_event(uid):
    """CoT that asks ATAK to delete the item with this uid."""
    now = dt.datetime.now(dt.timezone.utc)
    fmt = "%Y-%m-%dT%H:%M:%S.000Z"
    t, stale = now.strftime(fmt), (now + dt.timedelta(minutes=5)).strftime(fmt)
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<event version="2.0" uid={quoteattr("delete-" + uid)} type="t-x-d-d" how="m-g" '
        f'time="{t}" start="{t}" stale="{stale}">'
        f'<point lat="0" lon="0" hae="9999999.0" ce="9999999.0" le="9999999.0"/>'
        f'<detail><link uid={quoteattr(uid)} relation="none" type="none"/><__forcedelete/></detail>'
        f'</event>'
    ).encode("utf-8")


# uid prefixes used by this script now and by earlier manual test runs
TEST_UID_PREFIXES = ("twtest-", "twudp-")

OUT_DIR = None
_SEQ = [0]


def send(host, port, payload, uid=""):
    if OUT_DIR is not None:
        _SEQ[0] += 1
        # named by uid, so that several runs can write into one folder
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", uid) if uid else f"{_SEQ[0]:03d}"
        (OUT_DIR / f"{safe}.xml").write_bytes(payload)
        return
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(payload, (host, port))


def read_pack_catalog(path: Path):
    """(catalog, pack id or None) of a pack (.twvm) or a catalog.json."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            catalog = json.loads(zf.read("catalog.json").decode("utf-8"))
            pack = json.loads(zf.read("pack.json").decode("utf-8"))
        return catalog, pack.get("id")
    catalog = json.loads(path.read_text(encoding="utf-8"))
    pack_json = path.parent / "pack.json"
    if pack_json.is_file():
        return catalog, json.loads(pack_json.read_text(encoding="utf-8")).get("id")
    return catalog, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float, default=24.1630)
    ap.add_argument("--lon", type=float, default=120.6480)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4242)
    ap.add_argument("--out-dir", type=Path, help="write the events to files instead of sending")
    ap.add_argument("--delete", action="store_true",
                    help="emit delete events for the test items instead of placing them")
    ap.add_argument("--only", help="comma-separated model ids: place only these, in a row "
                    "north of the grid")
    ap.add_argument("--row", type=int, default=2,
                    help="first row north of the grid for --only and --catalog (default 2)")
    ap.add_argument("--catalog", type=Path,
                    help="place the models of this pack (.twvm) or catalog.json instead")
    ap.add_argument("--pack-id", help="pack id for the uids (default: from the pack)")
    args = ap.parse_args()
    global OUT_DIR
    if args.out_dir:
        OUT_DIR = args.out_dir
        OUT_DIR.mkdir(parents=True, exist_ok=True)

    pack_id = None
    if args.catalog:
        catalog, pack_id = read_pack_catalog(args.catalog)
        pack_id = args.pack_id or pack_id
        if not pack_id:
            raise SystemExit("--pack-id is required for this --catalog file")
    else:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    prefix = f"twtest-{pack_id}-" if pack_id else "twtest-"
    m_lat = 111320.0
    m_lon = 111320.0 * math.cos(math.radians(args.lat))
    items = [(c["name"], v["name"], v["file"][:-4])
             for c in catalog["categories"] for v in c["vehicles"]]

    if args.delete:
        if pack_id:
            uids = [f"{prefix}{fid}" for _, _, fid in items]
        else:
            uids = [f"{p}{fid}" for p in TEST_UID_PREFIXES for _, _, fid in items]
            uids += [f"{p}heading-{c}" for p in TEST_UID_PREFIXES for c in (0, 90, 180, 270)]
        for uid in uids:
            send(args.host, args.port, delete_event(uid), "delete-" + uid)
        print(f"{len(uids)} delete events " + (f"written to {OUT_DIR}" if OUT_DIR else "sent"))
        return

    if args.only or pack_id:
        only = args.only.split(",") if args.only else [fid for _, _, fid in items]
        unknown = sorted(set(only) - {fid for _, _, fid in items})
        if unknown:
            raise SystemExit(f"unknown ids in --only: {unknown}")
        for col, (category, name, fid) in enumerate(i for i in items if i[2] in only):
            lat = args.lat + (args.row + col // 12) * DY_M / m_lat
            lon = args.lon + (col % 12) * DX_M / m_lon
            uid = f"{prefix}{fid}"
            send(args.host, args.port, event(uid, name, category, name, lat, lon, 0), uid)
            print(f"sent {pack_id or 'incremental'} c{col} {category} / {name}")
        print(f"{len(only)} events " + (f"written to {OUT_DIR}" if OUT_DIR else "sent"))
        return

    n = 0
    for i, (category, name, fid) in enumerate(items):
        row, col = divmod(i, COLS)
        lat = args.lat - row * DY_M / m_lat
        lon = args.lon + col * DX_M / m_lon
        send(args.host, args.port, event(f"twtest-{fid}", name, category, name, lat, lon, 0),
             f"twtest-{fid}")
        print(f"sent r{row} c{col} {category} / {name}")
        n += 1

    rows = (len(items) + COLS - 1) // COLS
    category, name, fid = items[0]
    for k, course in enumerate((0, 90, 180, 270)):
        lat = args.lat - (rows + 1) * DY_M / m_lat
        lon = args.lon + k * DX_M / m_lon
        send(args.host, args.port,
             event(f"twtest-heading-{course}", f"{course} deg", category, name, lat, lon, course),
             f"twtest-heading-{course}")
        print(f"sent heading {course} {name}")
        n += 1
    print(f"{n} events " + (f"written to {OUT_DIR}" if OUT_DIR else f"sent to {args.host}:{args.port}"))


if __name__ == "__main__":
    main()
