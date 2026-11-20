"""Acceptance run against a device or emulator with ATAK-CIV installed.

Run this after every plugin build, catalog change or ATAK upgrade:

    python tools/acceptance.py --serial emulator-5554
    python tools/acceptance.py --serial emulator-5554 --pack build/test-a.twvm

The device serial is required on purpose: the script installs an APK, pushes files to
/data/local/tmp/cot, places test vehicles on the map and restarts ATAK.

Automated checks
  1. ATAK is installed; the plugin APK installs
  2. the plugin registers every model and alias of the built-in catalog and of the
     installed model packs (the log names every source: "catalog v13, test-a@2")
  3. every model is placed by CoT (UDP 4242) and loads without error
  4. no "Failed to find model info" for a current or alias name
  5. after an ATAK restart the plugin reloads and the items import again
  6. (--icons) the palette icon cache holds one 200x200 icon per model with the
     model's top-down proportions, and no icon of a model or category that is gone

Model packs
  --pack FILE (repeatable) installs a pack first: the file is pushed to
  atak/tools/tw_vehicle_models/import/, ATAK is restarted, 安裝 is tapped on the summary
  dialog (found with uiautomator) and the script waits for "Installed pack <id>@<ver>".
  A pack already installed with the same version and catalog is not installed again.
  The checks then cover the built-in models and the models of every installed pack: a
  model counts for the source that wins its category/name (later packs override earlier
  ones and the built-in models).  Pack models are placed in rows north of the grid, with
  uids twtest-<pack id>-<archive stem>.

Incremental runs
  --incremental checks only what changed since the last passing run on the same ATAK
  version.  tools/acceptance_baseline.json records, per model, the category/name and
  archive hash that passed the load check and the icon check: the built-in models under
  "models", the models of each pack under "packs" -> pack id -> "models".  A model that
  differs from it (or is new) is placed in a row north of the test grid and checked; the
  others are left on the map as they are.  Registration, the restart check and the
  stale-icon check always cover all sources.  A run without --incremental checks
  everything and rewrites the baseline.

Log window
  Every check reads only the log lines of this run.  A run that installs the APK or a
  pack, or restarts ATAK, clears the log first.  With --skip-install the script writes a
  start marker to the log and ignores everything before it; the registration check then
  uses the newest registration line still in the log buffer, and when there is none ATAK
  is restarted to produce one.

Palette icons (--icons)
  ATAK renders a palette icon only when the Vehicle Models palette shows it.  Before the
  icon check the script opens, with uiautomator, every palette category whose icons are
  missing: in the Point Dropper it switches to the Vehicle Models palette, taps the group
  button and picks each category from "Select Group", then waits for the icons.  The
  toolbar buttons cannot be told apart by uiautomator, so when the Point Dropper is not
  open the script prints the categories and waits (up to --timeout) for someone to open
  the Point Dropper; --no-wait fails at once instead.

Checks 2 and 5 need a person to accept ATAK's "Load plugin" dialog the first time.  What
cannot be automated is printed at the end as a manual checklist.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import struct
import subprocess
import sys
import tarfile
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app" / "src" / "main" / "assets" / "tw_vehicle_models"
APK_DIR = ROOT / "app" / "build" / "outputs" / "apk" / "civ" / "debug"
ATAK_PKG = "com.atakmap.app.civ"
PLUGIN_PKG = "com.atakmap.android.twvehicles.plugin"
TAG = "TwVehicleModelsPlugin"
BASELINE = ROOT / "tools" / "acceptance_baseline.json"
DEVICE_COT_DIR = "/data/local/tmp/cot"
DEVICE_ROOT = "/sdcard/atak/tools/tw_vehicle_models"
ICON_CACHE = "/sdcard/atak/tools/vehicle_models/.iconcache"
UI_DUMP = "/sdcard/twvm_ui.xml"
INSTALL_BUTTON = "安裝"
# Point Dropper (EnterLocationDropDown) and the Vehicle Models palette of ATAK
ATAK_ID = f"{ATAK_PKG}:id/"
PALLET_TITLE_ID = ATAK_ID + "enterLocationTitle"
VEHICLE_GROUP_ID = ATAK_ID + "vehicleGroupBtn"
VEHICLE_GRID_ID = ATAK_ID + "pallet_grid"
VEHICLE_PALLET = "Vehicle Models"
SELECT_GROUP = "Select Group"
ICON_WAIT = 60                  # seconds to wait for the icons of one opened category
MARKER_TAG = "TwvmAcceptance"
BUILTIN = "builtin"
# Rows north of the grid: the incremental built-in row starts at 2 (send_test_cot.py),
# 12 models per row; pack rows follow after a gap
ROW_WIDTH = 12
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
        self.marker: str | None = None

    def run(self, *args: str, timeout: int = 120, binary: bool = False):
        p = subprocess.run(self.base + list(args), capture_output=True, timeout=timeout)
        out = p.stdout if binary else p.stdout.decode("utf-8", "replace")
        return p.returncode, out, p.stderr.decode("utf-8", "replace")

    def shell(self, cmd: str, timeout: int = 120) -> str:
        return self.run("shell", cmd, timeout=timeout)[1]

    def mark(self) -> None:
        """Write a start marker to the log; logcat() then returns only what follows it."""
        self.marker = f"run {uuid.uuid4().hex}"
        self.shell(f"log -t {MARKER_TAG} '{self.marker}'")

    def logcat(self, full: bool = False) -> str:
        """The log since the start marker (all of it when the log was cleared since, or
        when `full`)."""
        log = self.run("logcat", "-d", "-v", "brief", timeout=180)[1]
        if self.marker and not full:
            i = log.rfind(self.marker)
            if i >= 0:
                log = log[log.find("\n", i) + 1:]
        return log

    def read(self, path: str) -> bytes | None:
        code, data, _ = self.run("exec-out", f"cat '{path}' 2>/dev/null", binary=True)
        return data if code == 0 and data else None


def wait_for(fn, timeout: int, interval: int = 10):
    end = time.time() + timeout
    while True:
        value = fn()
        if value:
            return value
        if time.time() >= end:
            return None
        time.sleep(interval)


# ======================================================================================
# Registration line
# ======================================================================================

@dataclass(frozen=True)
class Registration:
    models: int
    aliases: int
    catalog: int | None                     # built-in catalog version, None if absent
    packs: tuple[tuple[str, int], ...]      # (pack id, version) in registration order

    def __str__(self):
        sources = ([f"catalog v{self.catalog}"] if self.catalog is not None else []) \
            + [f"{i}@{v}" for i, v in self.packs]
        return f"{self.models} models, {self.aliases} aliases ({', '.join(sources)})"


REGISTRATION_RE = re.compile(
    rf"{TAG}\s*(?:\(\s*\d+\))?:\s*Registered (\d+) vehicle models and (\d+) aliases "
    r"\(([^)]*)\)")


def parse_registrations(log: str) -> list[Registration]:
    """Every 'Registered N vehicle models and M aliases (catalog vK, id@ver, ...)' line.

    Before model packs the sources were only '(catalog vK)'; both forms are accepted.
    """
    out = []
    for models, aliases, sources in REGISTRATION_RE.findall(log):
        catalog, packs, ok = None, [], True
        for s in (x.strip() for x in sources.split(",") if x.strip()):
            m = re.fullmatch(r"catalog v(\d+)", s) or re.fullmatch(r"([^@\s]+)@(\d+)", s)
            if not m:
                ok = False
            elif m.re.pattern.startswith("catalog"):
                catalog = int(m.group(1))
            else:
                packs.append((m.group(1), int(m.group(2))))
        if ok:
            out.append(Registration(int(models), int(aliases), catalog, tuple(packs)))
    return out


def registration(adb: Adb, full: bool = False) -> Registration | None:
    found = parse_registrations(adb.logcat(full))
    return found[-1] if found else None


# ======================================================================================
# Sources and the models in effect
# ======================================================================================

@dataclass
class Source:
    id: str                 # "builtin" or the pack id
    version: int            # catalog version for builtin, pack version for a pack
    catalog: dict
    order: int = 0


@dataclass
class Model:
    source: str
    category: str
    name: str
    directory: str
    file: str
    sha256: str
    vehicle: dict = field(repr=False)

    @property
    def full_name(self) -> str:
        return f"{self.category}/{self.name}"

    @property
    def key(self) -> str:
        """Baseline key: the archive stem for builtin, directory/stem for a pack."""
        stem = self.file[:-4]
        return stem if self.source == BUILTIN else f"{self.directory}/{stem}"

    @property
    def path(self) -> str:
        """Archive path below atak/tools/tw_vehicle_models/."""
        rel = f"{self.directory}/{self.file}"
        return rel if self.source == BUILTIN else f"packs/{self.source}/{rel}"

    @property
    def icon(self) -> str:
        return f"{self.category}/{self.file[:-4]}.png"


def models_of(source: Source) -> list[Model]:
    return [Model(source.id, c["name"], v["name"], c["directory"], v["file"],
                  v.get("sha256", ""), v)
            for c in source.catalog["categories"] for v in c["vehicles"]]


def effective(sources: list[Source]) -> dict[str, Model]:
    """category/name -> model of the source that wins it (the last one)."""
    out: dict[str, Model] = {}
    for s in sources:
        for m in models_of(s):
            out.pop(m.full_name, None)
            out[m.full_name] = m
    return out


def expected_registration(sources: list[Source]) -> Registration:
    """What the plugin's registration line should say for these sources (PackRegistry)."""
    models: set[str] = set()
    aliases: set[str] = set()
    for s in sources:
        for c in s.catalog["categories"]:
            for v in c["vehicles"]:
                key = f"{c['name']}/{v['name']}"
                aliases.discard(key)            # a model name wins over an alias
                models.add(key)
                for a in v.get("aliases", []):
                    ak = f"{a['category']}/{a['name']}"
                    if ak not in models:
                        aliases.add(ak)
    builtin = next((s for s in sources if s.id == BUILTIN), None)
    return Registration(len(models), len(aliases), builtin.version if builtin else None,
                        tuple((s.id, s.version) for s in sources if s.id != BUILTIN))


def device_sources(adb: Adb, builtin_catalog: dict) -> list[Source]:
    """builtin, then the packs installed on the device in install order."""
    sources = [Source(BUILTIN, builtin_catalog["version"], builtin_catalog)]
    raw = adb.read(f"{DEVICE_ROOT}/packs/state.json")
    state = json.loads(raw.decode("utf-8")) if raw else {}
    for p in sorted(state.get("packs", []), key=lambda p: p["order"]):
        raw = adb.read(f"{DEVICE_ROOT}/packs/{p['id']}/catalog.json")
        if raw is None:
            record("INFO", f"pack {p['id']} listed in state.json but has no catalog",
                   "skipped")
            continue
        sources.append(Source(p["id"], int(p["version"]), json.loads(raw.decode("utf-8")),
                              p["order"]))
    return sources


# ======================================================================================
# Pack files given with --pack
# ======================================================================================

@dataclass
class PackFile:
    path: Path
    id: str
    version: int
    catalog_sha256: str
    catalog: dict


def read_pack_file(path: Path) -> PackFile:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import verify_pack
    finally:
        sys.path.pop(0)
    problems = verify_pack.verify(path)
    if problems:
        raise ValueError("; ".join(problems[:3]))
    with zipfile.ZipFile(path) as zf:
        pack = json.loads(zf.read("pack.json").decode("utf-8"))
        catalog = json.loads(zf.read("catalog.json").decode("utf-8"))
    return PackFile(path, pack["id"], int(pack["version"]), pack["catalog_sha256"], catalog)


@dataclass
class UiNode:
    text: str
    rid: str
    bounds: tuple[int, int, int, int]

    @property
    def centre(self) -> tuple[int, int]:
        x1, y1, x2, y2 = self.bounds
        return (x1 + x2) // 2, (y1 + y2) // 2


def parse_ui(xml_bytes: bytes) -> list[UiNode]:
    """Enabled nodes of a uiautomator dump (ATAK's own UI, a trusted local dump)."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    out = []
    for node in root.iter("node"):
        m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
        if m and node.get("enabled") != "false":
            out.append(UiNode(node.get("text", "").strip(), node.get("resource-id", ""),
                              tuple(map(int, m.groups()))))
    return out


def find_node(nodes: list[UiNode], text: str | None = None,
              rid: str | None = None) -> UiNode | None:
    for n in nodes:
        if (text is None or n.text == text) and (rid is None or n.rid == rid):
            return n
    return None


def find_button(xml_bytes: bytes, text: str):
    """Centre (x, y) of the first enabled node whose text is exactly `text`, or None."""
    node = find_node(parse_ui(xml_bytes), text=text)
    return node.centre if node else None


def ui_dump(adb: Adb) -> list[UiNode]:
    adb.shell(f"rm -f {UI_DUMP}")
    adb.shell(f"uiautomator dump {UI_DUMP}", timeout=60)
    data = adb.read(UI_DUMP)
    return parse_ui(data) if data else []


def tap(adb: Adb, node: UiNode) -> None:
    x, y = node.centre
    adb.shell(f"input tap {x} {y}")


def tap_button(adb: Adb, text: str) -> bool:
    node = find_node(ui_dump(adb), text=text)
    if not node:
        return False
    tap(adb, node)
    return True


def restart_atak(adb: Adb) -> None:
    adb.shell(f"am force-stop {ATAK_PKG}")
    adb.shell(f"monkey -p {ATAK_PKG} -c android.intent.category.LAUNCHER 1")


def install_packs(adb: Adb, packs: list[PackFile], builtin_catalog: dict,
                  timeout: int) -> bool:
    """Push, restart, tap 安裝 and wait for every pack. False on a failure."""
    installed = {s.id: s for s in device_sources(adb, builtin_catalog)[1:]}
    todo = []
    for pk in packs:
        have = installed.get(pk.id)
        if have is None or have.version < pk.version:
            todo.append(pk)
            continue
        raw = adb.read(f"{DEVICE_ROOT}/packs/{pk.id}/catalog.json") or b""
        if have.version == pk.version and hashlib.sha256(raw).hexdigest() == pk.catalog_sha256:
            record("INFO", f"pack {pk.id}@{pk.version} already installed", "not installed again")
            continue
        record("FAIL", f"pack {pk.id}@{pk.version} can be installed",
               f"the device has {pk.id}@{have.version}"
               + (" with another catalog" if have.version == pk.version else "")
               + f"; delete {DEVICE_ROOT}/packs/{pk.id}/ and restart ATAK first")
        return False
    if not todo:
        return True

    adb.shell(f"mkdir -p {DEVICE_ROOT}/import")
    for pk in todo:
        code, out, err = adb.run("push", str(pk.path), f"{DEVICE_ROOT}/import/{pk.path.name}",
                                 timeout=300)
        if code != 0:
            record("FAIL", f"pack {pk.path.name} pushed", (out + err).strip())
            return False
    adb.run("logcat", "-c")
    restart_atak(adb)
    print(f"    waiting for the summary dialog of {len(todo)} pack(s); "
          f"the script taps {INSTALL_BUTTON} (up to {timeout} s)", flush=True)

    pending = {f"{pk.id}@{pk.version}": pk for pk in todo}
    names = {pk.path.name: pk for pk in todo}
    taps = 0
    end = time.time() + timeout
    while pending and time.time() < end:
        log = adb.logcat()
        for label in list(pending):
            if re.search(rf"Installed pack {re.escape(label)} ", log):
                record("PASS", f"pack {label} installed", pending.pop(label).path.name)
        for path, reason in re.findall(r"Rejected model pack (\S+): (.*)", log):
            pk = names.get(Path(path).name)
            if pk is not None and f"{pk.id}@{pk.version}" in pending:
                record("FAIL", f"pack {pk.id}@{pk.version} installed",
                       f"rejected: {reason.strip()}")
                return False
        for label in re.findall(r"Cancelled model pack (\S+);", log):
            if label in pending:
                record("FAIL", f"pack {label} installed", "the dialog was cancelled")
                return False
        if not pending:
            break
        if tap_button(adb, INSTALL_BUTTON):
            taps += 1
            print(f"    tapped {INSTALL_BUTTON}", flush=True)
            time.sleep(5)
        else:
            time.sleep(5)
    if pending:
        record("FAIL", "packs installed",
               f"not installed: {', '.join(sorted(pending))}; "
               + (f"tapped {INSTALL_BUTTON} {taps} time(s)" if taps else
                  f"no '{INSTALL_BUTTON}' button found on screen (uiautomator dump of "
                  f"{UI_DUMP}); is the map showing and the dialog open?"))
        return False

    want = {(pk.id, pk.version) for pk in todo}

    def registered_all():
        r = registration(adb)
        return r if r and want <= set(r.packs) else None

    if wait_for(registered_all, timeout) is None:
        record("FAIL", "plugin registers the installed packs", "no registration line with "
               + ", ".join(f"{i}@{v}" for i, v in sorted(want)))
        return False
    return True


# ======================================================================================
# Log and icon checks
# ======================================================================================

def loaded_paths(log: str) -> set[str]:
    """Archives ATAK loaded, as paths below atak/tools/tw_vehicle_models/."""
    return {m.split("/tw_vehicle_models/")[-1]
            for m in re.findall(r"Loading vehicle model: (\S+)", log)
            if "/tw_vehicle_models/" in m}


def preloaded_paths(adb: Adb) -> set[str]:
    """Archives the running ATAK process loaded before this run's start marker.

    ATAK loads a model once per map item and does not load it again when a CoT event
    for the same uid arrives, so an item already on screen before the marker (common
    with --skip-install) logs no new 'Loading vehicle model' line. Only lines after the
    newest plugin registration before the marker count, i.e. the current process.
    """
    if not adb.marker:
        return set()
    full = adb.logcat(full=True)
    end = full.rfind(adb.marker)
    if end < 0:
        return set()
    before = full[:end]
    regs = list(REGISTRATION_RE.finditer(before))
    if not regs:
        return set()
    return loaded_paths(before[regs[-1].end():])


def check_log(adb: Adb, names: set[str], label: str, files: set[str],
              preloaded: set[str] | None = None) -> None:
    """Log checks; `files` are the archive paths that must have been loaded.

    `preloaded` are archives the current ATAK process loaded before this run; they count
    as loaded and are reported as INFO.
    """
    log = adb.logcat()
    missing = sorted({m for m in re.findall(r"Failed to find model info for (.+)", log)
                      if m.strip() in names})
    record("FAIL" if missing else "PASS", f"{label}: catalog names resolve",
           "; ".join(missing))
    others = sorted({m.strip() for m in re.findall(r"Failed to find model info for (.+)", log)
                     if m.strip() not in names})
    if others:
        record("INFO", f"{label}: unknown names on the map (not from these catalogs)",
               "; ".join(others))
    load_fail = sorted(set(re.findall(r"Failed to (?:load vehicle model|find model file): (\S+)", log)))
    ours = [f for f in load_fail if "tw_vehicle_models" in f]
    record("FAIL" if ours else "PASS", f"{label}: model files load", "; ".join(ours))
    loaded = loaded_paths(log)
    earlier = sorted((files & (preloaded or set())) - loaded)
    not_loaded = sorted(files - loaded - set(earlier))
    record("PASS" if not not_loaded else "FAIL", f"{label}: {len(files)} models loaded",
           "not loaded: " + ", ".join(not_loaded) if not_loaded else "")
    if earlier:
        record("INFO", f"{label}: already loaded before this run",
               f"{len(earlier)} models loaded earlier by the same ATAK process "
               "(a CoT for the same uid does not reload them): " + ", ".join(earlier))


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


def stale_icons(icons, sources: list[Source], gone_categories: set[str]) -> list[str]:
    """Cached icons that no source accounts for: of a model that left its category, of a
    retired category name, or of a category that only a removed pack used."""
    expected = {m.icon for s in sources for m in models_of(s)}
    cats = {c["name"] for s in sources for c in s.catalog["categories"]}
    retired = {r for s in sources for r in s.catalog.get("retired_categories", [])}
    owned = cats | retired | gone_categories
    return sorted(k for k in icons if k not in expected and k.split("/")[0] in owned)


def icon_problem(m: Model, png: bytes | None) -> str | None:
    if png is None:
        return "missing"
    if png_size(png) != (200, 200):
        return f"size {png_size(png)}"
    cover, w_px, h_px = icon_stats(png)
    if cover < MIN_ICON_COVERAGE:
        return f"covers only {cover:.1%} of the canvas"
    size = m.vehicle.get("size_m")
    if not size:
        return None
    want = size[0] / size[1]        # width / length
    # compare the shorter side in pixels so a thin model is not failed for the few
    # pixels its outline stroke adds
    if want <= 1:
        got_px, want_px = w_px, h_px * want
    else:
        got_px, want_px = h_px, w_px / want
    if abs(got_px - want_px) > max(ICON_ASPECT_SLACK_PX, ICON_ASPECT_TOLERANCE * want_px):
        return f"outline is {w_px}x{h_px} px, model is {want:.2f} wide/long (wrong view?)"
    return None


def missing_icons(adb: Adb, models: list["Model"]) -> list["Model"]:
    """Models whose palette icon is not in the cache yet."""
    have: dict[str, set[str]] = {}
    for cat in {m.category for m in models}:
        out = adb.shell(f"ls -1 '{ICON_CACHE}/{cat}' 2>/dev/null")
        have[cat] = {line.strip() for line in out.splitlines()}
    return [m for m in models if f"{m.file[:-4]}.png" not in have[m.category]]


def vehicle_palette(adb: Adb, wait: int, categories: list[str]) -> list[UiNode] | None:
    """UI dump with the Point Dropper showing the Vehicle Models palette, or None.

    Switches the Point Dropper to the Vehicle Models palette when it shows another one.
    When the Point Dropper is not open, waits up to `wait` s for someone to open it."""
    end = time.time() + wait
    prompted = False
    while True:
        nodes = ui_dump(adb)
        if find_node(nodes, rid=VEHICLE_GROUP_ID):
            return nodes
        title = find_node(nodes, rid=PALLET_TITLE_ID)
        if title:
            tap(adb, title)                     # "Select Icon Pallet"
            time.sleep(2)
            item = find_node(ui_dump(adb), text=VEHICLE_PALLET)
            if item:
                tap(adb, item)
                time.sleep(2)
                continue
            adb.shell("input keyevent 4")
        if time.time() >= end:
            return None
        if not prompted:
            print(f"    Open the Point Dropper on the map (toolbar); the script then opens "
                  f"these Vehicle Models categories itself: {'; '.join(categories)} "
                  f"(waiting up to {wait} s)", flush=True)
            prompted = True
        time.sleep(5)


def select_category(adb: Adb, nodes: list[UiNode], category: str) -> bool:
    """Pick `category` in the Vehicle Models palette's "Select Group" dialog."""
    group = find_node(nodes, rid=VEHICLE_GROUP_ID)
    if group is None:
        return False
    # picking the category shown already rebuilds its grid as well
    tap(adb, group)
    time.sleep(2)
    for _ in range(12):
        dialog = ui_dump(adb)
        if not find_node(dialog, text=SELECT_GROUP):
            return False
        item = find_node(dialog, text=category)
        if item:
            tap(adb, item)
            time.sleep(2)
            return True
        lst = find_node(dialog, rid="android:id/select_dialog_listview")
        if lst is None:
            break
        x1, y1, x2, y2 = lst.bounds
        x = (x1 + x2) // 2
        adb.shell(f"input swipe {x} {y2 - 40} {x} {y1 + (y2 - y1) // 3} 400")
        time.sleep(1)
    adb.shell("input keyevent 4")
    return False


def open_palette_categories(adb: Adb, models: list["Model"], wait: int) -> None:
    """Make ATAK render the missing palette icons of `models` by opening their categories
    in the Point Dropper's Vehicle Models palette (uiautomator)."""
    missing = missing_icons(adb, models)
    categories = list(dict.fromkeys(m.category for m in missing))
    if not categories:
        return
    nodes = vehicle_palette(adb, wait, categories)
    if nodes is None:
        record("INFO", "palette categories not opened",
               f"the Point Dropper was not open; open these Vehicle Models categories and "
               f"rerun with --icons: {'; '.join(categories)}")
        return
    opened = []
    for cat in categories:
        if not select_category(adb, ui_dump(adb), cat):
            record("INFO", f"palette category {cat} not found in {SELECT_GROUP}")
            continue
        todo = [m for m in missing if m.category == cat]
        left = wait_for(lambda: not missing_icons(adb, todo), ICON_WAIT, interval=3)
        if left is None:
            # cells below the visible part of the grid: scroll it once
            grid = find_node(ui_dump(adb), rid=VEHICLE_GRID_ID)
            if grid is not None:
                x1, y1, x2, y2 = grid.bounds
                x = (x1 + x2) // 2
                adb.shell(f"input swipe {x} {y2 - 20} {x} {y1 + 20} 400")
                wait_for(lambda: not missing_icons(adb, todo), ICON_WAIT // 2, interval=3)
        opened.append(cat)
    record("INFO", f"palette categories opened ({len(opened)})", "; ".join(opened))


# ======================================================================================
# Baseline
# ======================================================================================

def load_baseline(atak: str) -> tuple[dict, dict, dict]:
    """(saved file, builtin models, packs) for this ATAK version; empty when another one.

    Files written before model packs have no "packs" section; it reads as empty.
    """
    if not BASELINE.is_file():
        return {}, {}, {}
    saved = json.loads(BASELINE.read_text(encoding="utf-8"))
    if saved.get("atak") != atak:
        return saved, {}, {}
    return saved, saved.get("models", {}), saved.get("packs", {})


def differs(m: Model, base: dict, key: str) -> bool:
    b = base.get(m.key, {})
    return (b.get("name"), b.get(key)) != (m.full_name, m.sha256)


def base_for(m: Model, base_models: dict, base_packs: dict) -> dict:
    if m.source == BUILTIN:
        return base_models
    return base_packs.get(m.source, {}).get("models", {})


def build_baseline(atak: str, sources: list[Source], eff: dict[str, Model],
                   base_models: dict, base_packs: dict, icons: bool) -> dict:
    """Baseline after a passing run.  Models in effect are recorded as checked; a model
    that another source overrides keeps its earlier entry (it was not checked this time).
    Packs no longer installed are dropped."""
    def entries(source: Source, base: dict) -> dict:
        out = {}
        for m in models_of(source):
            old = base.get(m.key, {})
            old = old if old.get("name") == m.full_name else {}
            winner = eff.get(m.full_name)
            if winner is None or (winner.source, winner.path) != (m.source, m.path):
                if old:
                    out[m.key] = old
                continue
            entry = {"name": m.full_name, "sha256": m.sha256}
            icon = m.sha256 if icons else old.get("icon_sha256")
            if icon:
                entry["icon_sha256"] = icon
            out[m.key] = entry
        return out

    builtin = next(s for s in sources if s.id == BUILTIN)
    packs = {s.id: {"version": s.version,
                    "models": entries(s, base_packs.get(s.id, {}).get("models", {}))}
             for s in sources if s.id != BUILTIN}
    return {"atak": atak, "catalog": builtin.version,
            "models": entries(builtin, base_models), "packs": packs}


def gone_categories(base_models: dict, base_packs: dict, sources: list[Source]) -> set[str]:
    """Categories the baseline knows and no source uses now (a removed pack's)."""
    known = {e["name"].split("/")[0] for e in base_models.values() if "name" in e}
    for p in base_packs.values():
        known |= {e["name"].split("/")[0] for e in p.get("models", {}).values() if "name" in e}
    return known - {c["name"] for s in sources for c in s.catalog["categories"]}


# ======================================================================================
# Main
# ======================================================================================

def send_cot(adb: Adb, cot_dir: Path, cmds: list[list[str]], device_dir: str,
             timeout: int = 600) -> tuple[bool, int]:
    """Run send_test_cot.py once per argument list into one folder, push and send it."""
    if cot_dir.exists():
        for f in cot_dir.glob("*.xml"):
            f.unlink()
    ok = True
    for extra in cmds:
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "send_test_cot.py"),
                            "--out-dir", str(cot_dir)] + extra,
                           capture_output=True, text=True, encoding="utf-8")
        if p.returncode != 0:
            ok = False
            print(p.stdout + p.stderr)
    n = len(list(cot_dir.glob("*.xml")))
    adb.shell(f"rm -rf {device_dir}")
    adb.run("push", str(cot_dir), device_dir, timeout=300)
    adb.shell(f'for f in {device_dir}/*.xml; do timeout 2 nc -u -w1 127.0.0.1 4242 '
              f'< "$f"; done', timeout=max(timeout, n * 3))
    return ok, n


def pack_catalog_file(source: Source) -> Path:
    """Local copy of an installed pack's catalog, for send_test_cot.py --catalog."""
    path = ROOT / "build" / "acceptance-packs" / source.id / "catalog.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(source.catalog, ensure_ascii=False), encoding="utf-8")
    return path


def main() -> int:
    doc = __doc__
    ap = argparse.ArgumentParser(
        description=doc.split("\n\n")[0],
        epilog=doc[doc.index("Log window"):doc.index("Checks 2 and 5")].rstrip(),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serial", required=True, help="adb serial of the test device")
    ap.add_argument("--apk", type=Path, help="plugin APK (default: newest debug build)")
    ap.add_argument("--skip-install", action="store_true",
                    help="do not install the APK; the checks still read only the log lines "
                    "of this run (start marker); registration is taken from the newest "
                    "line in the log buffer, or ATAK is restarted when there is none")
    ap.add_argument("--skip-restart", action="store_true")
    ap.add_argument("--icons", action="store_true",
                    help="also check the palette icon cache; the categories with missing "
                    "icons are opened in the Point Dropper's Vehicle Models palette with "
                    "uiautomator (the Point Dropper must be open: the script waits for it)")
    ap.add_argument("--no-wait", action="store_true",
                    help="with --icons: do not wait for the Point Dropper to be opened; "
                    "missing icons fail at once")
    ap.add_argument("--incremental", action="store_true",
                    help="check only the models that changed since the last passing run")
    ap.add_argument("--pack", type=Path, action="append", default=[], metavar="FILE",
                    help="install this model pack (.twvm) first and check its models "
                    "(repeatable)")
    ap.add_argument("--lat", type=float, default=24.1630)
    ap.add_argument("--lon", type=float, default=120.6480)
    ap.add_argument("--timeout", type=int, default=420,
                    help="seconds to wait for plugin registration, model loading and the "
                    "pack dialog")
    args = ap.parse_args()

    adb = Adb(args.serial)
    catalog = json.loads((ASSETS / "catalog.json").read_text(encoding="utf-8"))

    packs = []
    for f in args.pack:
        try:
            packs.append(read_pack_file(f))
        except Exception as e:      # noqa: BLE001 - reported as a failed check
            record("FAIL", f"pack {f} is valid", str(e))
            return report()

    # 1. device and ATAK
    state = adb.run("get-state")[1].strip()
    if state != "device":
        record("FAIL", "device reachable", f"adb state: {state or 'not found'}")
        return report()
    ver = re.search(r"versionName=(\S.*)", adb.shell(f"dumpsys package {ATAK_PKG}"))
    if not ver:
        record("FAIL", "ATAK-CIV installed")
        return report()
    atak = ver.group(1).strip()
    record("PASS", "ATAK-CIV installed", atak)

    # what the last passing run already covered (a full run uses it only to find the
    # categories of removed packs, and to keep entries of overridden models)
    saved, base_models, base_packs = load_baseline(atak)
    if args.incremental and saved and saved.get("atak") != atak:
        record("INFO", "baseline is for another ATAK version; checking everything",
               f"{saved.get('atak')} != {atak}")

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
    else:
        # only this run's log lines count from here on (until the next clear)
        adb.mark()
        reg = registration(adb, full=True)
        if reg is None:
            print("    no registration line in the log buffer; restarting ATAK", flush=True)
            adb.run("logcat", "-c")
            restart_atak(adb)
    if not args.skip_install or reg is None:
        reg = wait_for(lambda: registration(adb), args.timeout)
    if reg is None:
        record("FAIL", "plugin registers the catalog", "no registration line in the log")
        return report()
    sources = device_sources(adb, catalog)
    want = expected_registration(sources)
    record("PASS" if reg == want else "FAIL", "plugin registers the catalog",
           str(reg) if reg == want else f"expected {want}, log says {reg}")

    # 2b. model packs
    if packs:
        if not install_packs(adb, packs, catalog, args.timeout):
            return report()
        sources = device_sources(adb, catalog)
        want = expected_registration(sources)
        reg = registration(adb)
        record("PASS" if reg == want else "FAIL", "plugin registers the installed packs",
               str(reg) if reg == want else f"expected {want}, log says {reg}")

    eff = effective(sources)
    names = {m.full_name for s in sources for m in models_of(s)}
    names |= {f"{a['category']}/{a['name']}" for s in sources for m in models_of(s)
              for a in m.vehicle.get("aliases", [])}
    overridden = [m for s in sources for m in models_of(s)
                  if eff[m.full_name].source != s.id]
    if overridden:
        record("INFO", f"{len(overridden)} models overridden by a later source (not checked)",
               "; ".join(f"{m.full_name} of {m.source} -> {eff[m.full_name].source}"
                         for m in overridden[:10]) + (" ..." if len(overridden) > 10 else ""))

    in_effect = list(eff.values())
    if args.incremental:
        todo_load = [m for m in in_effect
                     if differs(m, base_for(m, base_models, base_packs), "sha256")]
        todo_icon = [m for m in in_effect
                     if differs(m, base_for(m, base_models, base_packs), "icon_sha256")]
        record("INFO", "incremental run", f"{len(todo_load)} models to load-check "
               f"({', '.join(m.key if m.source == BUILTIN else f'{m.source}:{m.key}' for m in todo_load) or 'none'}); "
               f"{len(todo_icon)} icons to check")
    else:
        todo_load = todo_icon = in_effect

    # rows north of the grid: built-in incremental row from 2, then one block per pack
    n_builtin = len(models_of(sources[0]))
    rows = {}
    row = 2 + math.ceil(n_builtin / ROW_WIDTH) + 1
    for s in sources[1:]:
        rows[s.id] = row
        row += math.ceil(len(models_of(s)) / ROW_WIDTH) + 1

    # 3. remove the items of earlier runs, then place every model by CoT (a full run);
    #    an incremental run only places the changed models, north of the grid
    if not args.incremental:
        cmds = [["--delete"]]
        for s in sources[1:]:
            cmds.append(["--delete", "--catalog", str(pack_catalog_file(s)),
                         "--pack-id", s.id])
        _, n = send_cot(adb, ROOT / "build" / "cot-delete", cmds,
                        f"{DEVICE_COT_DIR}-delete", timeout=900)
        record("INFO", "delete events sent for earlier test items",
               f"{n} events; check on the map that no duplicates remain")

    files = {m.path for m in todo_load}
    if todo_load:
        base = ["--lat", str(args.lat), "--lon", str(args.lon)]
        cmds = []
        builtin_todo = [m.key for m in todo_load if m.source == BUILTIN]
        if not args.incremental:
            cmds.append(base)
        elif builtin_todo:
            cmds.append(base + ["--only", ",".join(builtin_todo)])
        for s in sources[1:]:
            stems = [m.file[:-4] for m in todo_load if m.source == s.id]
            if stems:
                cmds.append(base + ["--catalog", str(pack_catalog_file(s)), "--pack-id", s.id,
                                    "--row", str(rows[s.id]), "--only", ",".join(stems)])
        ok, n_events = send_cot(adb, ROOT / "build" / "cot", cmds, DEVICE_COT_DIR)
        record("PASS" if ok and n_events else "FAIL", "CoT events sent",
               f"{n_events} events near {args.lat}, {args.lon}")

    preloaded = preloaded_paths(adb)

    def all_loaded(extra: set[str] = frozenset()):
        return files <= loaded_paths(adb.logcat()) | extra

    wait_for(lambda: all_loaded(preloaded), args.timeout)
    check_log(adb, names, "after CoT", files, preloaded)

    # 5. restart
    if not args.skip_restart:
        adb.run("logcat", "-c")
        restart_atak(adb)
        reg = wait_for(lambda: registration(adb), args.timeout)
        record("PASS" if reg == want else "FAIL", "plugin reloads after an ATAK restart",
               f"log says {reg}" if reg == want else f"expected {want}, log says {reg}")
        if reg:
            wait_for(all_loaded, args.timeout)
            check_log(adb, names, "after restart", files)

    # 6. icon cache
    if args.icons:
        open_palette_categories(adb, todo_icon, 0 if args.no_wait else args.timeout)
        code, data, _ = adb.run("exec-out", f"cd {ICON_CACHE} && tar cf - .", binary=True, timeout=300)
        icons = {}
        try:
            with tarfile.open(fileobj=io.BytesIO(data)) as tar:
                for m in tar.getmembers():
                    if m.isfile() and m.name.endswith(".png"):
                        icons[m.name.lstrip("./")] = tar.extractfile(m).read()
        except tarfile.TarError as e:
            record("FAIL", "icon cache readable", str(e))
        gone = gone_categories(base_models, base_packs, sources)
        stale = stale_icons(icons, sources, gone)
        record("FAIL" if stale else "PASS", "no stale palette icons", "; ".join(stale))
        if gone:
            dirs = adb.shell(f"cd {ICON_CACHE} && ls -1").splitlines()
            left = sorted(set(d.strip() for d in dirs) & gone)
            record("FAIL" if left else "PASS", "icon folders of removed categories deleted",
                   "; ".join(left))
        bad = []
        for m in todo_icon:
            problem = icon_problem(m, icons.get(m.icon))
            if problem:
                bad.append(f"{m.icon} ({m.source}): {problem}")
        record("FAIL" if bad else "PASS", f"palette icons ({len(todo_icon)})", "; ".join(bad))

    # remember what passed, so that the next --incremental run can skip it
    if not any(r[0] == "FAIL" for r in results):
        out = build_baseline(atak, sources, eff, base_models, base_packs, args.icons)
        BASELINE.write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True)
                            + "\n", encoding="utf-8", newline="\n")
        print(f"baseline written: {BASELINE.relative_to(ROOT)}")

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
