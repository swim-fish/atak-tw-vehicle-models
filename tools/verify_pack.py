"""Check a model pack (.twvm) against the pack rules.

Usage:
  python tools/verify_pack.py PACK.twvm [PACK.twvm ...] [--plugin-version X.Y.Z]

A model pack is a ZIP file:

  pack.json            {"schema": 1, "id", "version", "min_plugin", "title", "catalog_sha256"}
  catalog.json         same format as app/src/main/assets/tw_vehicle_models/catalog.json
  <directory>/<file>   one model archive per catalog entry

This module is the reference for the rules.  tools/make_pack.py runs it on every pack it
writes, and the plugin's Java verifier must apply the same rules with the same limits
(README, "Model packs").  verify() returns a list of problems; an empty list means the
pack is accepted.  Any problem rejects the whole pack.

The checks only establish that the pack is well formed and was not damaged or truncated:
whoever builds a pack can change the content and the hashes together.  Packs are not
signed.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import stat
import sys
import zipfile
from pathlib import Path

SCHEMA = 1

# ---- limits -------------------------------------------------------------------------
MAX_PACK_BYTES = 50 * 1024 * 1024           # the .twvm file
MAX_MODEL_ZIP_BYTES = 700 * 1024            # one model archive (build limit)
MAX_ENTRIES = 500                           # entries in the pack ZIP
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # all pack entries, uncompressed
MAX_JSON_BYTES = 1024 * 1024                # pack.json, catalog.json
MAX_MODEL_UNCOMPRESSED_BYTES = 16 * 1024 * 1024  # .DAE + .png of one model, uncompressed
MAX_NAME_CHARS = 80                         # category, model and alias names
MAX_TITLE_CHARS = 100

# ---- name rules ---------------------------------------------------------------------
PACK_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
RESERVED_PACK_IDS = {"builtin", ".staging", "state.json"}  # same as PackVerifier.java
DIRECTORY_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
ARCHIVE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.zip")
MEMBER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
# Characters a category or model name must not contain: path separators, characters
# that are not valid in file names on common file systems, and control characters.
# ATAK uses the category name as a folder name for the palette icons.
FORBIDDEN_NAME_CHARS = set('/\\:*?"<>|') | {chr(c) for c in range(0x20)} | {"\x7f"}

PACK_JSON = "pack.json"
CATALOG_JSON = "catalog.json"


def parse_version(text: str) -> tuple[int, int, int] | None:
    m = VERSION_RE.fullmatch(text) if isinstance(text, str) else None
    return tuple(int(g) for g in m.groups()) if m else None


def name_problem(value, what: str) -> str | None:
    if not isinstance(value, str) or not value:
        return f"{what}: missing or not a string"
    if len(value) > MAX_NAME_CHARS:
        return f"{what} {value!r}: longer than {MAX_NAME_CHARS} characters"
    if value != value.strip():
        return f"{what} {value!r}: leading or trailing white space"
    if value in (".", ".."):
        return f"{what} {value!r}: not a name"
    bad = sorted({c for c in value if c in FORBIDDEN_NAME_CHARS})
    if bad:
        return f"{what} {value!r}: contains {''.join(bad)!r}"
    return None


def path_problem(info: zipfile.ZipInfo) -> str | None:
    """Unsafe ZIP entry: '..', absolute path, backslash, symbolic link, encryption."""
    n = info.filename
    if not n:
        return "empty entry name"
    # orig_filename: on Windows zipfile turns a backslash into "/" in filename
    if "\\" in info.orig_filename or "\x00" in info.orig_filename:
        return f"{info.orig_filename!r}: backslash or NUL in entry name"
    if "\\" in n:
        return f"{n!r}: backslash in entry name"
    if n.startswith("/") or re.match(r"[A-Za-z]:", n):
        return f"{n!r}: absolute path"
    parts = n.rstrip("/").split("/")
    if any(p in ("", ".", "..") for p in parts):
        return f"{n!r}: empty, '.' or '..' path segment"
    if any(ord(c) < 0x20 or c == "\x7f" for c in n):
        return f"{n!r}: control character in entry name"
    if stat.S_ISLNK(info.external_attr >> 16):
        return f"{n!r}: symbolic link"
    if info.flag_bits & 0x1:
        return f"{n!r}: encrypted"
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        return f"{n!r}: compression method {info.compress_type}"
    return None


def read_limited(zf: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    """Read an entry, never more than `limit` bytes (the declared size may lie)."""
    with zf.open(info) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{info.filename!r}: larger than {limit} bytes")
    return data


def check_model_zip(path: str, data: bytes) -> list[str]:
    """One model archive: exactly one upper-case .DAE and one PNG, both at the root."""
    problems = []
    if len(data) > MAX_MODEL_ZIP_BYTES:
        problems.append(f"{path}: {len(data)} bytes, over {MAX_MODEL_ZIP_BYTES}")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
            if len(infos) != 2:
                return problems + [f"{path}: {len(infos)} entries {names}, expected a .DAE and a .png"]
            total = 0
            for info in infos:
                p = path_problem(info)
                if p:
                    problems.append(f"{path}: {p}")
                    continue
                if not MEMBER_RE.fullmatch(info.filename):
                    problems.append(f"{path}: entry {info.filename!r} not a plain root file name")
                    continue
                try:
                    total += len(read_limited(zf, info, MAX_MODEL_UNCOMPRESSED_BYTES))
                except (ValueError, zipfile.BadZipFile, OSError, RuntimeError) as e:
                    problems.append(f"{path}: {e}")
            if total > MAX_MODEL_UNCOMPRESSED_BYTES:
                problems.append(f"{path}: {total} bytes uncompressed, over "
                                f"{MAX_MODEL_UNCOMPRESSED_BYTES}")
            dae = [n for n in names if n.endswith(".DAE")]
            png = [n for n in names if n.lower().endswith(".png")]
            if len(dae) != 1 or len(png) != 1:
                problems.append(f"{path}: entries {names}, expected one upper-case .DAE "
                                "and one .png")
    except zipfile.BadZipFile as e:
        problems.append(f"{path}: not a ZIP file ({e})")
    return problems


def check_pack_json(pack, catalog_bytes: bytes, plugin_version: str | None) -> list[str]:
    problems = []
    if not isinstance(pack, dict):
        return ["pack.json: not a JSON object"]
    if pack.get("schema") != SCHEMA or isinstance(pack.get("schema"), bool):
        problems.append(f"pack.json: schema {pack.get('schema')!r}, expected {SCHEMA}")
    pid = pack.get("id")
    if not isinstance(pid, str) or not PACK_ID_RE.fullmatch(pid):
        problems.append(f"pack.json: id {pid!r} does not match {PACK_ID_RE.pattern}")
    elif pid in RESERVED_PACK_IDS:
        problems.append(f"pack.json: id {pid!r} is reserved")
    ver = pack.get("version")
    if not isinstance(ver, int) or isinstance(ver, bool) or not 1 <= ver <= 2**31 - 1:
        problems.append(f"pack.json: version {ver!r} is not a positive integer")
    min_plugin = parse_version(pack.get("min_plugin"))
    if min_plugin is None:
        problems.append(f"pack.json: min_plugin {pack.get('min_plugin')!r} is not X.Y.Z")
    elif plugin_version is not None:
        current = parse_version(plugin_version)
        if current is None:
            raise ValueError(f"plugin version {plugin_version!r} is not X.Y.Z")
        if min_plugin > current:
            problems.append(f"pack.json: needs plugin {pack['min_plugin']}, this is "
                            f"{plugin_version}")
    title = pack.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > MAX_TITLE_CHARS:
        problems.append(f"pack.json: title missing or longer than {MAX_TITLE_CHARS}")
    elif any(ord(c) < 0x20 for c in title):
        problems.append("pack.json: control character in title")
    sha = pack.get("catalog_sha256")
    if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
        problems.append("pack.json: catalog_sha256 is not 64 lower-case hex digits")
    elif hashlib.sha256(catalog_bytes).hexdigest() != sha:
        problems.append("hash chain: SHA-256 of catalog.json differs from "
                        "pack.json catalog_sha256")
    return problems


def check_catalog(catalog) -> tuple[list[str], dict[str, str]]:
    """Catalog structure and names; returns (problems, {entry path: sha256})."""
    problems: list[str] = []
    expected: dict[str, str] = {}
    if not isinstance(catalog, dict):
        return ["catalog.json: not a JSON object"], expected
    v = catalog.get("version")
    if not isinstance(v, int) or isinstance(v, bool) or v < 0:
        problems.append(f"catalog.json: version {v!r} is not an integer")
    cats = catalog.get("categories")
    if not isinstance(cats, list) or not cats:
        return problems + ["catalog.json: no categories"], expected
    directories, keys = set(), set()
    aliases = []
    for ci, cat in enumerate(cats):
        where = f"catalog.json: category {ci}"
        if not isinstance(cat, dict):
            problems.append(f"{where}: not an object")
            continue
        p = name_problem(cat.get("name"), f"{where} name")
        if p:
            problems.append(p)
        cname = cat.get("name")
        d = cat.get("directory")
        if not isinstance(d, str) or not DIRECTORY_RE.fullmatch(d):
            problems.append(f"{where}: directory {d!r} does not match {DIRECTORY_RE.pattern}")
            d = None
        elif d in directories:
            problems.append(f"{where}: directory {d!r} used by two categories")
        directories.add(d)
        vehicles = cat.get("vehicles")
        if not isinstance(vehicles, list) or not vehicles:
            problems.append(f"{where}: no vehicles")
            continue
        for vi, veh in enumerate(vehicles):
            vwhere = f"{where} vehicle {vi}"
            if not isinstance(veh, dict):
                problems.append(f"{vwhere}: not an object")
                continue
            p = name_problem(veh.get("name"), f"{vwhere} name")
            if p:
                problems.append(p)
            elif (cname, veh["name"]) in keys:
                problems.append(f"{vwhere}: duplicate {cname}/{veh['name']}")
            keys.add((cname, veh.get("name")))
            f = veh.get("file")
            if not isinstance(f, str) or not ARCHIVE_RE.fullmatch(f):
                problems.append(f"{vwhere}: file {f!r} does not match {ARCHIVE_RE.pattern}")
                f = None
            sha = veh.get("sha256")
            if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
                problems.append(f"{vwhere}: sha256 is not 64 lower-case hex digits")
                sha = None
            if d and f:
                path = f"{d}/{f}"
                if path in expected:
                    problems.append(f"{vwhere}: {path} listed twice")
                elif sha:
                    expected[path] = sha
            off = veh.get("offset")
            if off is not None and not (isinstance(off, list) and len(off) == 3 and all(
                    isinstance(x, (int, float)) and not isinstance(x, bool) for x in off)):
                problems.append(f"{vwhere}: offset is not three numbers")
            al = veh.get("aliases", [])
            if not isinstance(al, list):
                problems.append(f"{vwhere}: aliases is not a list")
                continue
            for ai, a in enumerate(al):
                awhere = f"{vwhere} alias {ai}"
                if not isinstance(a, dict):
                    problems.append(f"{awhere}: not an object")
                    continue
                for field in ("category", "name"):
                    p = name_problem(a.get(field), f"{awhere} {field}")
                    if p:
                        problems.append(p)
                aliases.append((awhere, (a.get("category"), a.get("name"))))
    seen = set()
    for awhere, key in aliases:
        if key in keys or key in seen:
            problems.append(f"{awhere}: {key[0]}/{key[1]} collides with another name")
        seen.add(key)
    retired = catalog.get("retired_categories", [])
    if not isinstance(retired, list):
        problems.append("catalog.json: retired_categories is not a list")
    else:
        for ri, r in enumerate(retired):
            p = name_problem(r, f"catalog.json: retired_categories {ri}")
            if p:
                problems.append(p)
    return problems, expected


def verify_bytes(data: bytes, plugin_version: str | None = None) -> list[str]:
    """All pack rules; [] means accepted."""
    if len(data) > MAX_PACK_BYTES:
        return [f"pack: {len(data)} bytes, over {MAX_PACK_BYTES}"]
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        return [f"pack: not a ZIP file ({e})"]
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            return [f"pack: {len(infos)} entries, over {MAX_ENTRIES}"]
        problems = [p for p in map(path_problem, infos) if p]
        if problems:
            return problems
        names = [i.filename for i in infos]
        lower = [n.lower() for n in names]
        if len(set(lower)) != len(lower):
            return ["pack: duplicate entry names (ignoring case)"]
        declared = sum(i.file_size for i in infos)
        if declared > MAX_UNCOMPRESSED_BYTES:
            return [f"pack: {declared} bytes uncompressed, over {MAX_UNCOMPRESSED_BYTES}"]
        by_name = {i.filename: i for i in infos}
        for required in (PACK_JSON, CATALOG_JSON):
            if required not in by_name:
                return [f"pack: {required} missing"]
        try:
            pack_bytes = read_limited(zf, by_name[PACK_JSON], MAX_JSON_BYTES)
            catalog_bytes = read_limited(zf, by_name[CATALOG_JSON], MAX_JSON_BYTES)
            pack = json.loads(pack_bytes.decode("utf-8"))
            catalog = json.loads(catalog_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, zipfile.BadZipFile, OSError) as e:
            return [f"pack: unreadable pack.json or catalog.json ({e})"]
        problems += check_pack_json(pack, catalog_bytes, plugin_version)
        cat_problems, expected = check_catalog(catalog)
        problems += cat_problems
        if problems:
            return problems

        # Structure: pack.json, catalog.json, the listed archives and, optionally,
        # directory entries of the catalog's directories.  Nothing else.
        directories = {p.split("/")[0] + "/" for p in expected}
        total = len(pack_bytes) + len(catalog_bytes)
        for info in infos:
            n = info.filename
            if n in (PACK_JSON, CATALOG_JSON):
                continue
            if n.endswith("/"):
                if n not in directories:
                    problems.append(f"pack: unexpected directory {n!r}")
                continue
            if n not in expected:
                problems.append(f"pack: unexpected entry {n!r}")
                continue
            try:
                body = read_limited(zf, info, MAX_MODEL_ZIP_BYTES)
            except ValueError:
                problems.append(f"{n}: over {MAX_MODEL_ZIP_BYTES} bytes")
                continue
            except (zipfile.BadZipFile, OSError, RuntimeError) as e:
                problems.append(f"{n}: unreadable ({e})")
                continue
            total += len(body)
            if hashlib.sha256(body).hexdigest() != expected[n]:
                problems.append(f"hash chain: SHA-256 of {n} differs from catalog.json")
                continue
            problems += check_model_zip(n, body)
        if total > MAX_UNCOMPRESSED_BYTES:
            problems.append(f"pack: {total} bytes uncompressed, over {MAX_UNCOMPRESSED_BYTES}")
        missing = sorted(set(expected) - set(names))
        problems += [f"pack: {m} listed in catalog.json but missing" for m in missing]
    return problems


def verify(path: Path, plugin_version: str | None = None) -> list[str]:
    size = path.stat().st_size
    if size > MAX_PACK_BYTES:
        return [f"pack: {size} bytes, over {MAX_PACK_BYTES}"]
    return verify_bytes(path.read_bytes(), plugin_version)


def summary(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        pack = json.loads(zf.read(PACK_JSON))
        catalog = json.loads(zf.read(CATALOG_JSON))
    n = sum(len(c["vehicles"]) for c in catalog["categories"])
    return (f"{pack['id']}@{pack['version']} ({pack['title']}), min_plugin "
            f"{pack['min_plugin']}, catalog v{catalog['version']}, {n} models")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("packs", nargs="+", type=Path)
    ap.add_argument("--plugin-version",
                    help="also reject packs whose min_plugin is newer than this X.Y.Z")
    args = ap.parse_args()
    failed = 0
    for p in args.packs:
        problems = verify(p, args.plugin_version)
        if problems:
            failed += 1
            print(f"REJECT {p}")
            for q in problems:
                print(f"  {q}")
        else:
            print(f"ok     {p}: {summary(p)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
