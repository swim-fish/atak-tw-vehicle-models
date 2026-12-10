#!/usr/bin/env python3
"""Stage the public release assets from a TPP result bundle.

The TAK Third Party Pipeline (tak.gov/user_builds) returns a bundle zip with
the signed APK plus build and scan diagnostics. Only a few files are useful to
people who install the plugin; the rest (full Gradle log, raw Fortify output,
the .fpr, the .aab) stay out of the release.

This script extracts the essential files, renames them to the public naming
convention, verifies the APK signer and the source-archive provenance, and
writes a provenance file. The procedure is docs/release/tpp-runbook.md.

    python tools/stage_tpp_release.py <TPP_BUNDLE.zip> \
        --source-zip tpp/atak-tw-vehicle-models-source-tpp-v<VERSION>.zip

    # Override anything auto-detection gets wrong:
    python tools/stage_tpp_release.py <bundle.zip> --version 0.2.0 \
        --atak-display 5.6+ --public-name TWVehicles

What it produces in dist/release-v<VERSION>/ (6 assets, 7 for an older
bundle that still has a dependency-check report):

    ATAK-Plugin-<PUBLIC_NAME>-v<VERSION>-ATAK-<ATAK_DISPLAY>.apk   (from *-civ-release-unsigned.apk)
    mapping-v<VERSION>.txt                                          (from civRelease-app-mapping.txt)
    security-scan-v<VERSION>.pdf                                    (from fortify_scan_results.pdf)
    sbom-v<VERSION>.cdx.json                                        (from bom.json, CycloneDX SBOM)
    source-archive-v<VERSION>.zip                                   (the uploaded source archive)
    provenance-v<VERSION>.json                                      (source/APK/signer SHA-256)

dist/ is outside Gradle's build/ tree, so `gradlew clean` cannot delete staged
assets. It is gitignored.

Exit codes: 0 = staged, 1 = a required file was missing or a check failed,
2 = script error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

DEFAULT_PUBLIC_NAME = "TWVehicles"  # rootProject.name is atak-tw-vehicle-models

# SHA-256 of the certificate TPP signs third-party plugins with, as observed on
# another plugin's TPP builds. CONFIRM ON FIRST BUNDLE: check the signer that
# the first TPP bundle of this plugin reports and, if TPP uses a different
# certificate for it, pass --expected-signer and update this constant. Once a
# release is public, a changed signer forces every user to uninstall first.
EXPECTED_SIGNER_SHA256 = "f24a38057275fcecf67be975ab803d12f75dc23581bef69cba9eb03a15bb8c17"

# (label, match predicate on the entry basename, rename template)
ESSENTIAL = [
    ("apk",
     lambda b: b.endswith("-civ-release-unsigned.apk") or b.endswith("-civ-release.apk"),
     "ATAK-Plugin-{name}-v{ver}-ATAK-{atak}.apk"),
    ("mapping",
     lambda b: b == "civRelease-app-mapping.txt",
     "mapping-v{ver}.txt"),
    ("fortify-pdf",
     lambda b: b == "fortify_scan_results.pdf",
     "security-scan-v{ver}.pdf"),
    ("sbom",
     lambda b: b == "bom.json",
     "sbom-v{ver}.cdx.json"),
]

# Kept when present. TPP bundles up to 0.2.0 shipped an OWASP dependency-check
# report; from 0.3.0 (2026-12) they ship a CycloneDX SBOM (bom.json/bom.xml)
# instead.
OPTIONAL = [
    ("dep-check",
     lambda b: b == "dependency-check-report.html",
     "dependency-check-v{ver}.html"),
]


class ScriptError(Exception):
    """An environment or usage problem; exits with code 2."""


def repo_root() -> Path:
    p = Path(__file__).resolve().parent
    while p != p.parent:
        if (p / ".git").exists():
            return p
        p = p.parent
    raise ScriptError("could not find the repository root (no .git found)")


def read_gradle_ext(root: Path, key: str) -> Optional[str]:
    bg = root / "app" / "build.gradle"
    if not bg.is_file():
        return None
    m = re.search(rf"""\b{key}\s*=\s*["']([^"']+)["']""", bg.read_text(encoding="utf-8"))
    return m.group(1) if m else None


def repo_name(root: Path) -> str:
    sg = root / "settings.gradle"
    if sg.is_file():
        m = re.search(r"""rootProject\.name\s*=\s*["']([^"']+)["']""",
                      sg.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return root.name


def detect_from_apk_name(basenames: list[str], name: str) -> tuple[Optional[str], Optional[str]]:
    """TPP names the APK
    ATAK-Plugin-<rootProject.name>-<VERSION>-<versionName>-<ATAK_VERSION>-civ-release-unsigned.apk
    where <versionName> may be empty. Returns (plugin version, ATAK version)."""
    pattern = re.compile(
        rf"^ATAK-Plugin-{re.escape(name)}-(\d+\.\d+\.\d+)-.*?-?(\d+\.\d+(?:\.\d+)?)"
        r"-civ-release(?:-unsigned)?\.apk$")
    for b in basenames:
        m = pattern.match(b)
        if m:
            return m.group(1), m.group(2)
    return None, None


def atak_display_from_version(atak_version: str) -> str:
    """5.6.0 -> 5.6+ (works on ATAK X.Y and later)."""
    return ".".join(atak_version.split(".")[:2]) + "+"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def portable_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return f"<EXTERNAL_PATH>/{path.name}"


def read_source_provenance(source_zip: Path) -> dict:
    with zipfile.ZipFile(source_zip, "r") as archive:
        matches = [n for n in archive.namelist() if n.endswith("/TPP_SOURCE_PROVENANCE.json")]
        if len(matches) != 1:
            raise ValueError("source archive must contain exactly one TPP_SOURCE_PROVENANCE.json")
        return json.loads(archive.read(matches[0]).decode("utf-8"))


def verify_signer(apk: Path) -> Optional[str]:
    """Signer certificate SHA-256 (lowercase hex). Tries apksigner (also
    validates the signature), then keytool from the JDK."""
    exe = shutil.which("apksigner") or shutil.which("apksigner.bat")
    if exe:
        try:
            res = subprocess.run([exe, "verify", "--print-certs", str(apk)],
                                 capture_output=True, text=True, check=False)
            if res.returncode == 0:
                m = re.search(r"SHA-256 digest:\s*([0-9a-fA-F]{64})", res.stdout)
                if m:
                    return m.group(1).lower()
        except OSError:
            pass
    kt = shutil.which("keytool") or shutil.which("keytool.exe")
    if kt:
        try:
            res = subprocess.run([kt, "-printcert", "-jarfile", str(apk)],
                                 capture_output=True, text=True, check=False)
            if res.returncode == 0:
                m = re.search(r"SHA256:\s*([0-9A-Fa-f:]+)", res.stdout)
                if m:
                    h = m.group(1).replace(":", "").lower()
                    if len(h) == 64:
                        return h
        except OSError:
            pass
    return None


def main() -> int:
    root = repo_root()
    name = repo_name(root)
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", type=Path, help="The TPP result bundle zip.")
    ap.add_argument("--version", default=None,
                    help="Plugin version X.Y.Z (default: from the bundle APK name).")
    ap.add_argument("--atak-display", default=None,
                    help="User-facing ATAK target, e.g. '5.6+' (default: from the APK name).")
    ap.add_argument("--public-name", default=DEFAULT_PUBLIC_NAME,
                    help=f"Public short name in the APK filename (default: {DEFAULT_PUBLIC_NAME}).")
    ap.add_argument("--source-zip", type=Path, default=None,
                    help="The uploaded source archive (default: "
                         "tpp/<repo>-source-tpp-v<VERSION>.zip).")
    ap.add_argument("--expected-signer", default=EXPECTED_SIGNER_SHA256,
                    help="Expected APK signer certificate SHA-256 (64 hex). Use on the "
                         "first bundle after confirming the signer.")
    ap.add_argument("--out", type=Path, default=None,
                    help="Staging directory (default: dist/release-v<VERSION>/).")
    args = ap.parse_args()

    if not args.bundle.is_file():
        raise ScriptError("bundle not found: <TPP_BUNDLE>")
    expected_signer = args.expected_signer.replace(":", "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_signer):
        raise ScriptError("--expected-signer must be a 64-digit hex SHA-256")

    with zipfile.ZipFile(args.bundle, "r") as z:
        entries = [n for n in z.namelist() if not n.endswith("/")]
    basenames = [Path(n).name for n in entries]

    det_ver, det_atak = detect_from_apk_name(basenames, name)
    configured_version = read_gradle_ext(root, "PLUGIN_VERSION")
    version = args.version or det_ver or configured_version
    if not version:
        raise ScriptError("could not determine the version; pass --version X.Y.Z")
    if det_ver and version != det_ver:
        print(f"ERROR: requested version {version} does not match the TPP APK {det_ver}")
        return 1
    if configured_version and version != configured_version:
        print(f"ERROR: version {version} does not match app/build.gradle {configured_version}")
        return 1
    if args.atak_display:
        atak_display = args.atak_display
    elif det_atak:
        atak_display = atak_display_from_version(det_atak)
    else:
        configured_atak = read_gradle_ext(root, "ATAK_VERSION")
        if not configured_atak:
            raise ScriptError("could not determine the ATAK target; pass --atak-display 5.6+")
        atak_display = atak_display_from_version(configured_atak)

    out_dir = args.out or (root / "dist" / f"release-v{version}")
    src_zip = args.source_zip or (root / "tpp" / f"{name}-source-tpp-v{version}.zip")
    if not src_zip.is_file():
        print("ERROR: source archive not found; pass --source-zip with the uploaded archive")
        return 1
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        print(f"ERROR: staging destination must be empty: {portable_path(out_dir, root)}")
        return 1

    try:
        provenance = read_source_provenance(src_zip)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"ERROR: invalid source archive provenance: {error}")
        return 1
    source_commit = str(provenance.get("source_commit", ""))
    if provenance.get("dirty") or provenance.get("source_mode") == "worktree":
        print("ERROR: the source archive is a dirty/worktree dry run and was never uploadable")
        return 1
    if provenance.get("plugin_version") != version:
        print("ERROR: source archive provenance version does not match the bundle")
        return 1
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                          capture_output=True, text=True, check=False)
    if head.returncode != 0 or source_commit != head.stdout.strip():
        print("ERROR: source archive provenance commit does not match the current HEAD")
        return 1

    print("=== Stage TPP release bundle ===")
    print(f"Bundle:       <TPP_BUNDLE> ({args.bundle.stat().st_size:,} bytes)")
    print(f"Repo:         {name}")
    print(f"Version:      {version}")
    print(f"ATAK display: {atak_display}")
    print(f"Public name:  {args.public_name}")
    print(f"Staging dir:  {portable_path(out_dir, root)}")
    print()

    fmt = {"ver": version, "name": args.public_name, "atak": atak_display}
    plan: list[tuple[str, str, str]] = []
    missing: list[str] = []
    for label, pred, template in ESSENTIAL:
        hit = next((n for n in entries if pred(Path(n).name)), None)
        if hit is None:
            missing.append(label)
        else:
            plan.append((label, hit, template.format(**fmt)))
    if missing:
        print(f"ERROR: bundle is missing required file(s): {', '.join(missing)}")
        print("Bundle contained:")
        for b in sorted(basenames):
            print(f"  - {b}")
        return 1
    for label, pred, template in OPTIONAL:
        hit = next((n for n in entries if pred(Path(n).name)), None)
        if hit is not None:
            plan.append((label, hit, template.format(**fmt)))

    # Verify the APK before creating the staging directory, so a failure
    # leaves nothing that looks release-ready.
    apk_src = next(src for label, src, _ in plan if label == "apk")
    apk_name = next(dst for label, _, dst in plan if label == "apk")
    with tempfile.TemporaryDirectory() as temp:
        apk_tmp = Path(temp) / apk_name
        with zipfile.ZipFile(args.bundle, "r") as archive:
            apk_tmp.write_bytes(archive.read(apk_src))
        apk_sha = sha256_file(apk_tmp)
        signer = verify_signer(apk_tmp)

    print("--- APK integrity preflight ---")
    print(f"  file:    {apk_name}")
    print(f"  SHA-256: {apk_sha}")
    if signer is None:
        print("  signer:  FAIL could not read the signer with apksigner or keytool")
        return 1
    if signer != expected_signer:
        print(f"  signer:  FAIL unexpected certificate {signer}")
        print(f"           expected {expected_signer}")
        print("           On the first bundle, confirm this is the TPP third-party certificate")
        print("           and rerun with --expected-signer. After a public release, a changed")
        print("           signer forces every user to uninstall before updating.")
        return 1
    print(f"  signer:  OK {signer[:16]}...")
    print()

    out_dir.mkdir(parents=True, exist_ok=True)
    print("--- Essential files (extracted + renamed) ---")
    with zipfile.ZipFile(args.bundle, "r") as z:
        for _, src, dst in plan:
            data = z.read(src)
            (out_dir / dst).write_bytes(data)
            print(f"  [keep] {Path(src).name:<48} -> {dst}  ({len(data):,} B)")

    kept_srcs = {src for _, src, _ in plan}
    print()
    print("--- Non-essential files (dropped, diagnostics only) ---")
    for b in sorted(Path(n).name for n in entries if n not in kept_srcs):
        print(f"  [drop] {b}")

    src_dst = out_dir / f"source-archive-v{version}.zip"
    shutil.copy2(src_zip, src_dst)
    print()
    print(f"  [keep] <SOURCE_ARCHIVE> -> {src_dst.name}")

    provenance_name = f"provenance-v{version}.json"
    (out_dir / provenance_name).write_text(json.dumps({
        "schema_version": 1,
        "plugin_version": version,
        "atak_display": atak_display,
        "atak_api_version": provenance.get("atak_version"),
        "source_commit": source_commit,
        "source_archive_sha256": sha256_file(src_dst),
        "apk_sha256": apk_sha,
        "apk_signer_sha256": signer,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"  provenance: {provenance_name}")

    assets = [dst for _, _, dst in plan] + [src_dst.name, provenance_name]
    print()
    print("--- Next ---")
    print(f"  Staged {len(assets)} assets in {portable_path(out_dir, root)}")
    print("  1. Clear the release gate (runbook section 5) with the staged APK.")
    print("  2. Optional, only when the maintainer decides to publish:")
    print(f"     git tag -s v{version} -m \"Release v{version}\"")
    print(f"     gh release create v{version} --verify-tag --notes-file <RELEASE_NOTES> \\")
    for a in assets:
        print(f"       {portable_path(out_dir / a, root)} \\")
    print(f"     # APK SHA-256 {apk_sha}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ScriptError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(130)
