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
everything else on the map alone (incremental acceptance runs).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import socket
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


def send(host, port, payload):
    if OUT_DIR is not None:
        _SEQ[0] += 1
        (OUT_DIR / f"{_SEQ[0]:02d}.xml").write_bytes(payload)
        return
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(payload, (host, port))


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
    args = ap.parse_args()
    global OUT_DIR
    if args.out_dir:
        OUT_DIR = args.out_dir
        OUT_DIR.mkdir(parents=True, exist_ok=True)

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    m_lat = 111320.0
    m_lon = 111320.0 * math.cos(math.radians(args.lat))
    items = [(c["name"], v["name"], v["file"][:-4])
             for c in catalog["categories"] for v in c["vehicles"]]

    if args.delete:
        uids = [f"{p}{fid}" for p in TEST_UID_PREFIXES for _, _, fid in items]
        uids += [f"{p}heading-{c}" for p in TEST_UID_PREFIXES for c in (0, 90, 180, 270)]
        for uid in uids:
            send(args.host, args.port, delete_event(uid))
        print(f"{len(uids)} delete events " + (f"written to {OUT_DIR}" if OUT_DIR else "sent"))
        return

    if args.only:
        only = args.only.split(",")
        unknown = sorted(set(only) - {fid for _, _, fid in items})
        if unknown:
            raise SystemExit(f"unknown ids in --only: {unknown}")
        for col, (category, name, fid) in enumerate(i for i in items if i[2] in only):
            lat = args.lat + (2 + col // 12) * DY_M / m_lat
            lon = args.lon + (col % 12) * DX_M / m_lon
            send(args.host, args.port, event(f"twtest-{fid}", name, category, name, lat, lon, 0))
            print(f"sent incremental c{col} {category} / {name}")
        print(f"{len(only)} events " + (f"written to {OUT_DIR}" if OUT_DIR else "sent"))
        return

    n = 0
    for i, (category, name, fid) in enumerate(items):
        row, col = divmod(i, COLS)
        lat = args.lat - row * DY_M / m_lat
        lon = args.lon + col * DX_M / m_lon
        send(args.host, args.port, event(f"twtest-{fid}", name, category, name, lat, lon, 0))
        print(f"sent r{row} c{col} {category} / {name}")
        n += 1

    rows = (len(items) + COLS - 1) // COLS
    category, name, fid = items[0]
    for k, course in enumerate((0, 90, 180, 270)):
        lat = args.lat - (rows + 1) * DY_M / m_lat
        lon = args.lon + k * DX_M / m_lon
        send(args.host, args.port,
             event(f"twtest-heading-{course}", f"{course} deg", category, name, lat, lon, course))
        print(f"sent heading {course} {name}")
        n += 1
    print(f"{n} events " + (f"written to {OUT_DIR}" if OUT_DIR else f"sent to {args.host}:{args.port}"))


if __name__ == "__main__":
    main()
