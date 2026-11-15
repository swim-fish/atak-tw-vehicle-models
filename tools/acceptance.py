"""Acceptance run against a device or emulator with ATAK-CIV installed.

Run this after every plugin build, catalog change or ATAK upgrade:

    python tools/acceptance.py --serial emulator-5554

The device serial is required on purpose: the script installs an APK, pushes files to
/data/local/tmp/cot, places test vehicles on the map and restarts ATAK.

Automated checks
  1. ATAK is installed; the plugin APK installs
  2. the plugin registers every catalog model and alias
  3. every model is placed by CoT (UDP 4242) and loads without error
  4. no "Failed to find model info" for a current or alias name
  5. after an ATAK restart the plugin reloads and the items import again
  6. (--icons) the palette icon cache holds one 200x200 icon per model with the
     model's top-down proportions

Checks 2 and 5 need a person to accept ATAK's "Load plugin" dialog the first time, and
check 6 needs the Vehicle Models palette to have been opened on every category.  What
cannot be automated is printed at the end as a manual checklist.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import struct
import subprocess
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"
APK_DIR = ROOT / "app" / "build" / "outputs" / "apk" / "civ" / "debug"
ATAK_PKG = "com.atakmap.app.civ"
PLUGIN_PKG = "com.atakmap.android.twvehicles.plugin"
TAG = "TwVehicleModelsPlugin"
DEVICE_COT_DIR = "/data/local/tmp/cot"
ICON_CACHE = "/sdcard/atak/tools/vehicle_models/.iconcache"
# An icon must cover at least this share of its 200x200 canvas, and its outline must have
# the model's top-down proportions (width / length).  A model loaded with the wrong axes
# shows another face, whose proportions differ.
MIN_ICON_COVERAGE = 0.02
ICON_ASPECT_TOLERANCE = 0.15
ICON_ASPECT_SLACK_PX = 8        # outline stroke and padding; matters for thin models

results: list[tuple[str, str, str]] = []


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"[{status}] {name}" + (f" - {detail}" if detail else ""), flush=True)


class Adb:
    def __init__(self, serial: str):
        self.base = ["adb", "-s", serial]

    def run(self, *args: str, timeout: int = 120, binary: bool = False):
        p = subprocess.run(self.base + list(args), capture_output=True, timeout=timeout)
        out = p.stdout if binary else p.stdout.decode("utf-8", "replace")
        return p.returncode, out, p.stderr.decode("utf-8", "replace")

    def shell(self, cmd: str, timeout: int = 120) -> str:
        return self.run("shell", cmd, timeout=timeout)[1]

    def logcat(self) -> str:
        return self.run("logcat", "-d", "-v", "brief", timeout=180)[1]


def wait_for(fn, timeout: int, interval: int = 10):
    end = time.time() + timeout
    while True:
        value = fn()
        if value:
            return value
        if time.time() >= end:
            return None
        time.sleep(interval)


def registration(adb: Adb):
    """Latest 'Registered N vehicle models and M aliases (catalog vK)' line, as ints."""
    found = re.findall(
        rf"{TAG}\s*(?:\(\s*\d+\))?:\s*Registered (\d+) vehicle models and (\d+) aliases "
        r"\(catalog v(\d+)\)", adb.logcat())
    return tuple(int(x) for x in found[-1]) if found else None


def png_size(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", data[16:24])


def icon_stats(data: bytes):
    """(share of non-transparent pixels, bounding-box width, bounding-box height)."""
    from PIL import Image
    alpha = Image.open(io.BytesIO(data)).convert("RGBA").getchannel("A")
    mask = alpha.point(lambda a: 255 if a > 40 else 0)
    box = mask.getbbox()
    if not box:
        return 0.0, 0, 0
    cover = mask.histogram()[255] / (mask.width * mask.height)
    return cover, box[2] - box[0], box[3] - box[1]


def check_log(adb: Adb, catalog, label: str) -> None:
    log = adb.logcat()
    names = set()
    files = set()
    for cat in catalog["categories"]:
        for v in cat["vehicles"]:
            names.add(f"{cat['name']}/{v['name']}")
            files.add(v["file"])
            for a in v.get("aliases", []):
                names.add(f"{a['category']}/{a['name']}")
    missing = sorted({m for m in re.findall(r"Failed to find model info for (.+)", log)
                      if m.strip() in names})
    record("FAIL" if missing else "PASS", f"{label}: catalog names resolve",
           "; ".join(missing))
    others = sorted({m.strip() for m in re.findall(r"Failed to find model info for (.+)", log)
                     if m.strip() not in names})
    if others:
        record("INFO", f"{label}: unknown names on the map (not from this catalog)",
               "; ".join(others))
    load_fail = sorted(set(re.findall(r"Failed to (?:load vehicle model|find model file): (\S+)", log)))
    ours = [f for f in load_fail if "tw_vehicle_models" in f]
    record("FAIL" if ours else "PASS", f"{label}: model files load", "; ".join(ours))
    loaded = {Path(m).name for m in re.findall(r"Loading vehicle model: (\S+)", log)
              if "tw_vehicle_models" in m}
    not_loaded = sorted(files - loaded)
    record("PASS" if not not_loaded else "FAIL", f"{label}: all {len(files)} models loaded",
           "not loaded: " + ", ".join(not_loaded) if not_loaded else "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--serial", required=True, help="adb serial of the test device")
    ap.add_argument("--apk", type=Path, help="plugin APK (default: newest debug build)")
    ap.add_argument("--skip-install", action="store_true")
    ap.add_argument("--skip-restart", action="store_true")
    ap.add_argument("--icons", action="store_true",
                    help="also check the palette icon cache (open every category first)")
    ap.add_argument("--lat", type=float, default=24.1630)
    ap.add_argument("--lon", type=float, default=120.6480)
    ap.add_argument("--timeout", type=int, default=420,
                    help="seconds to wait for plugin registration and model loading")
    args = ap.parse_args()

    adb = Adb(args.serial)
    catalog = json.loads((ASSETS / "catalog.json").read_text(encoding="utf-8"))
    n_models = sum(len(c["vehicles"]) for c in catalog["categories"])
    n_alias = sum(len(v.get("aliases", [])) for c in catalog["categories"] for v in c["vehicles"])
    want = (n_models, n_alias, catalog["version"])

    # 1. device and ATAK
    state = adb.run("get-state")[1].strip()
    if state != "device":
        record("FAIL", "device reachable", f"adb state: {state or 'not found'}")
        return report()
    ver = re.search(r"versionName=(\S.*)", adb.shell(f"dumpsys package {ATAK_PKG}"))
    if not ver:
        record("FAIL", "ATAK-CIV installed")
        return report()
    record("PASS", "ATAK-CIV installed", ver.group(1).strip())

    # 2. install and registration
    if not args.skip_install:
        apk = args.apk or max(APK_DIR.glob("*.apk"), key=lambda p: p.stat().st_mtime, default=None)
        if not apk or not apk.exists():
            record("FAIL", "plugin APK found", f"build it first: {APK_DIR}")
            return report()
        adb.run("logcat", "-c")
        code, out, err = adb.run("install", "-r", str(apk), timeout=300)
        ok = code == 0 and "Success" in out
        record("PASS" if ok else "FAIL", "plugin APK installs", apk.name if ok else (out + err).strip())
        if not ok:
            return report()
        print(f"    If ATAK shows a 'Load plugin' dialog, tap OK (waiting up to {args.timeout} s)")
    reg = wait_for(lambda: registration(adb), args.timeout)
    if reg != want:
        record("FAIL", "plugin registers the catalog",
               f"expected models/aliases/version {want}, log says {reg}")
        if reg is None:
            return report()
    else:
        record("PASS", "plugin registers the catalog",
               f"{reg[0]} models, {reg[1]} aliases, catalog v{reg[2]}")

    # 3. remove the items of earlier runs, then place every model by CoT
    del_dir = ROOT / "build" / "cot-delete"
    if del_dir.exists():
        for f in del_dir.glob("*.xml"):
            f.unlink()
    subprocess.run([sys.executable, str(ROOT / "tools" / "send_test_cot.py"), "--delete",
                    "--out-dir", str(del_dir)], capture_output=True)
    adb.shell(f"rm -rf {DEVICE_COT_DIR}-delete")
    adb.run("push", str(del_dir), f"{DEVICE_COT_DIR}-delete", timeout=300)
    adb.shell(f'for f in {DEVICE_COT_DIR}-delete/*.xml; do timeout 2 nc -u -w1 127.0.0.1 4242 '
              f'< "$f"; done', timeout=900)
    record("INFO", "delete events sent for earlier test items",
           f"{len(list(del_dir.glob('*.xml')))} events; check on the map that no duplicates remain")

    cot_dir = ROOT / "build" / "cot"
    if cot_dir.exists():
        for f in cot_dir.glob("*.xml"):
            f.unlink()
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "send_test_cot.py"), "--out-dir",
                        str(cot_dir), "--lat", str(args.lat), "--lon", str(args.lon)],
                       capture_output=True, text=True, encoding="utf-8")
    n_events = len(list(cot_dir.glob("*.xml")))
    adb.shell(f"rm -rf {DEVICE_COT_DIR}")
    adb.run("push", str(cot_dir), DEVICE_COT_DIR, timeout=300)
    adb.shell(f'for f in {DEVICE_COT_DIR}/*.xml; do timeout 2 nc -u -w1 127.0.0.1 4242 < "$f"; done',
              timeout=600)
    record("PASS" if p.returncode == 0 and n_events else "FAIL", "CoT events sent",
           f"{n_events} events near {args.lat}, {args.lon}")

    files = {v["file"] for c in catalog["categories"] for v in c["vehicles"]}

    def all_loaded():
        loaded = {Path(m).name for m in re.findall(r"Loading vehicle model: (\S+)", adb.logcat())
                  if "tw_vehicle_models" in m}
        return files <= loaded

    wait_for(all_loaded, args.timeout)
    check_log(adb, catalog, "after CoT")

    # 5. restart
    if not args.skip_restart:
        adb.run("logcat", "-c")
        adb.shell(f"am force-stop {ATAK_PKG}")
        adb.shell(f"monkey -p {ATAK_PKG} -c android.intent.category.LAUNCHER 1")
        reg = wait_for(lambda: registration(adb), args.timeout)
        record("PASS" if reg == want else "FAIL", "plugin reloads after an ATAK restart",
               f"log says {reg}")
        if reg:
            wait_for(all_loaded, args.timeout)
            check_log(adb, catalog, "after restart")

    # 6. icon cache
    if args.icons:
        code, data, _ = adb.run("exec-out", f"cd {ICON_CACHE} && tar cf - .", binary=True, timeout=300)
        icons = {}
        try:
            with tarfile.open(fileobj=io.BytesIO(data)) as tar:
                for m in tar.getmembers():
                    if m.isfile() and m.name.endswith(".png"):
                        icons[m.name.lstrip("./")] = tar.extractfile(m).read()
        except tarfile.TarError as e:
            record("FAIL", "icon cache readable", str(e))
        bad = []
        for cat in catalog["categories"]:
            for v in cat["vehicles"]:
                key = f"{cat['name']}/{v['file'][:-4]}.png"
                png = icons.get(key)
                if png is None:
                    bad.append(f"{key}: missing")
                elif png_size(png) != (200, 200):
                    bad.append(f"{key}: size {png_size(png)}")
                else:
                    cover, w_px, h_px = icon_stats(png)
                    want = v["size_m"][0] / v["size_m"][1]      # width / length
                    # compare the shorter side in pixels so a thin model is not failed
                    # for the few pixels its outline stroke adds
                    if want <= 1:
                        got_px, want_px = w_px, h_px * want
                    else:
                        got_px, want_px = h_px, w_px / want
                    if cover < MIN_ICON_COVERAGE:
                        bad.append(f"{key}: covers only {cover:.1%} of the canvas")
                    elif abs(got_px - want_px) > max(ICON_ASPECT_SLACK_PX,
                                                     ICON_ASPECT_TOLERANCE * want_px):
                        bad.append(f"{key}: outline is {w_px}x{h_px} px, model is "
                                   f"{want:.2f} wide/long (wrong view?)")
        record("FAIL" if bad else "PASS", f"palette icons ({n_models})", "; ".join(bad))

    return report()


MANUAL = """
Manual checks (not automated)
  [ ] Point Dropper > Vehicle Models > Select Group lists every catalog category,
      with Chinese and English text rendered correctly
  [ ] every palette cell shows a top-down icon with the nose up (then rerun with --icons)
  [ ] on the map the test grid (6 per row, catalog order) shows textured 3D models,
      nose north; zoom to a ~10 m scale bar for motorcycles and other small models
  [ ] the row south of the grid ('0 deg' .. '270 deg') points north, east, south, west
  [ ] tilt the map: sides, front and rear are textured, wheels sit on the ground
  [ ] tick 'Outline Only' and place one model: a single closed outline of the right size
  [ ] item details: name, Dimensions (LWH) and azimuth are plausible
Test on land with normal terrain elevation; far below ground level a model is not drawn.
"""


def report() -> int:
    fails = [r for r in results if r[0] == "FAIL"]
    print(f"\n{sum(r[0] == 'PASS' for r in results)} passed, {len(fails)} failed")
    print(MANUAL)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
