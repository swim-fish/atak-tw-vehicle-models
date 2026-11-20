#!/usr/bin/env python3
"""Build the source archive for the TAK Third Party Pipeline (TPP) and run the
preflight checks a TPP submission needs.

The procedure around this script is docs/release/tpp-runbook.md.

Modes:

    # Static checks + build the zip from HEAD (what you upload)
    python tools/build_tpp_source.py

    # Static checks only, no zip
    python tools/build_tpp_source.py --check-only

    # Static checks + zip + the TPP-equivalent rebuild of the extracted zip.
    # Requires takrepo.url / takrepo.user / takrepo.password in
    # local.properties (artifacts.tak.gov credentials) and JDK 17.
    python tools/build_tpp_source.py --verify-build

    # Dry run: package the working tree (tracked + untracked, not ignored)
    # instead of HEAD. The result is marked dirty and is NOT FOR UPLOAD.
    python tools/build_tpp_source.py --worktree

Options: --allow-dirty (diagnostic only), --lfs-pull (fetch the model archives
with `git lfs pull --include` before packaging), --ref, --out.

Output: tpp/<rootProject.name>-source-tpp-v<PLUGIN_VERSION>.zip with one root
folder named after rootProject.name, because TPP names the APK after it.

Exit codes: 0 = ready (or dry run passed), 1 = at least one FAIL,
2 = script error.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

# ---------- Archive shape ----------

# Paths that `assembleCivRelease` never reads. They stay in the Git history;
# they are left out of the TPP build input so the upload stays small and the
# TPP security scan covers only the shipped code.
EXCLUDE_PREFIXES: tuple[str, ...] = (
    # Agent and tooling state
    ".agents/",
    ".claude/",
    ".codex/",
    ".specify/",
    # Documentation, including untracked drafts such as docs/new/
    "docs/",
    # Model pipeline, acceptance and pack tools (Python, Blender scripts).
    # The build packages the generated archives under app/src/main/assets/
    # and never runs these.
    "tools/",
    # Blender sources of the models (Git LFS, large)
    "blender/",
    # Local scratch directory
    "dev/",
    # Earlier TPP source archives and staged releases (gitignored)
    "tpp/",
    "dist/",
    # Test sources (none yet; kept so future tests are not shipped)
    "app/src/test/",
    "app/src/androidTest/",
)
EXCLUDE_EXACT: frozenset[str] = frozenset({
    ".mcp.json",
    "AGENTS.md",
    "CLAUDE.md",
    "Start-Blender-MCP.cmd",
    "build.log",
})

ASSETS_DIR = "app/src/main/assets/tw_vehicle_models/"
CATALOG = ASSETS_DIR + "catalog.json"
LFS_POINTER_PREFIX = b"version https://git-lfs.github.com/spec/"

# Paths `assembleCivRelease` needs; the exclusion rules must never drop them.
# ("file", p) = that exact file must survive. ("glob", p) = at least one file
# under prefix p must survive.
REQUIRED_BUILD_INPUTS: tuple[tuple[str, str], ...] = (
    ("file", "settings.gradle"),
    ("file", "build.gradle"),
    ("file", "gradle.properties"),
    ("file", "gradlew"),
    ("file", "gradlew.bat"),
    ("file", "gradle/versions.gradle"),
    ("file", "gradle/wrapper/gradle-wrapper.jar"),
    ("file", "gradle/wrapper/gradle-wrapper.properties"),
    ("file", "app/build.gradle"),
    ("file", "app/proguard-gradle.txt"),
    ("file", "app/src/main/AndroidManifest.xml"),
    ("file", "app/src/main/assets/plugin.xml"),
    ("file", CATALOG),
    ("glob", "app/src/main/java/"),
    ("glob", "app/src/main/res/"),
    ("glob", ASSETS_DIR),
)

# Known-safe references to an excluded path from an active gradle file:
# (gradle file relpath, matched token). Empty: nothing may reference one.
GRADLE_REF_ALLOWLIST: frozenset[tuple[str, str]] = frozenset()

# Files that would indicate a leaked secret. Refuse to ship.
SECRET_BASENAMES: tuple[str, ...] = (
    "local.properties",
    "android_keystore",
    "debug.keystore",
    "release.keystore",
)
SECRET_SUFFIXES: tuple[str, ...] = (".jks", ".keystore", ".p12", ".pfx", ".pem", ".key")

SENSITIVE_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Windows home path", re.compile(r"[A-Za-z]\\?:[\\/]+Users[\\/]+[^\\/\s]+", re.I)),
    ("macOS home path", re.compile(r"/Users/[^/\s]+")),
    ("Linux home path", re.compile(r"/home/[^/\s]+")),
    ("local file URI", re.compile(r"file:///", re.I)),
    ("hard-coded signing password",
     re.compile(r"""\b(?:store|key)Password\s*[=(]?\s*["'][^"'$<]""")),
    ("takrepo credential value",
     re.compile(r"^\s*takrepo\.(?:user|password)\s*=\s*[^<\s]", re.M)),
)
TEXT_ENTRY_SUFFIXES = frozenset({
    ".gradle", ".java", ".json", ".kts", ".md", ".properties", ".ps1",
    ".py", ".sh", ".txt", ".xml", ".yml", ".yaml", ".pro", ".cfg",
})
TEXT_ENTRY_NAMES = frozenset({"gradlew", ".gitignore", ".gitattributes"})

# ---------- TPP requirement constants ----------

REQUIRED_MANIFEST_ACTIVITY = "com.atakmap.app.component"
REQUIRED_MANIFEST_ACTION = "com.atakmap.app.component"
DEFAULT_REPACKAGE_MARKER = "PluginTemplate"  # must be replaced with a plugin-specific package
TAKDEV_PLUGIN_ID = "atak-takdev-plugin"
TPP_RECOMMENDED_GRADLE = "6.9.1"            # per the TPP FAQ (may be stale)
TPP_ALLOWED_NDK: tuple[str, ...] = (
    "12.1.2977051",
    "21.0.6113669",
    "21.4.7075529",
    "23.0.7599858",
    "25.1.8937393",
)
SUPPORTED_FLAVORS = ("civ",)

ALLOW_DIRTY = False
WORKTREE = False


class ScriptError(Exception):
    """An environment or usage problem; exits with code 2."""


# ---------- Helpers ----------

class Check:
    """Result of one preflight check."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"

    def __init__(self, name: str, status: str, detail: str):
        self.name = name
        self.status = status
        self.detail = detail

    def render(self) -> str:
        return f"  [{self.status:<4}] {self.name:<42} {self.detail}"


def repo_root() -> Path:
    p = Path(__file__).resolve().parent
    while p != p.parent:
        if (p / ".git").exists():
            return p
        p = p.parent
    raise ScriptError("could not find the repository root (no .git found)")


def run(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=check)


def read_text(root: Path, rel: str) -> str:
    path = root / rel
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def read_gradle_ext(root: Path, key: str) -> Optional[str]:
    m = re.search(rf"""\b{key}\s*=\s*["']([^"']+)["']""", read_text(root, "app/build.gradle"))
    return m.group(1) if m else None


def read_local_property(root: Path, key: str) -> Optional[str]:
    """Read one key from local.properties. The value is never printed."""
    path = root / "local.properties"
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "!")) or "=" not in line:
            continue
        k, _, v = line.partition("=")
        if k.strip() == key:
            return v.strip().replace("\\:", ":").replace("\\\\", "\\")
    return None


def is_excluded(path: str) -> bool:
    return path in EXCLUDE_EXACT or any(path.startswith(p) for p in EXCLUDE_PREFIXES)


def tracked_files(root: Path, ref: str = "HEAD") -> list[str]:
    out = run(["git", "ls-tree", "-r", "-z", "--name-only", ref], root).stdout
    return [p for p in out.split("\0") if p]


def worktree_files(root: Path) -> list[str]:
    """Tracked and untracked files that are not ignored and exist on disk."""
    out = run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
              root).stdout
    seen: dict[str, None] = {}
    for p in out.split("\0"):
        if p and p not in seen and (root / p).is_file() and not (root / p).is_symlink():
            seen[p] = None
    return sorted(seen)


def index_modes(root: Path) -> dict[str, str]:
    out = run(["git", "ls-files", "-s", "-z"], root).stdout
    modes: dict[str, str] = {}
    for rec in out.split("\0"):
        if not rec:
            continue
        meta, _, path = rec.partition("\t")
        modes[path] = meta.split()[0]
    return modes


def candidate_files(root: Path, ref: str) -> list[str]:
    return worktree_files(root) if WORKTREE else tracked_files(root, ref)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def portable_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return f"<EXTERNAL_PATH>/{path.name}"


def repo_name(root: Path) -> str:
    """rootProject.name from settings.gradle: the zip root folder and the
    prefix TPP uses for the APK name."""
    m = re.search(r"""rootProject\.name\s*=\s*["']([^"']+)["']""",
                  read_text(root, "settings.gradle"))
    return m.group(1) if m else root.name


def gradle_code(text: str) -> str:
    """Gradle text without // line comments (enough for these checks)."""
    return "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith("//"))


# ---------- Static checks ----------

def check_git_clean(root: Path, ref: str) -> Check:
    out = run(["git", "status", "--porcelain"], root).stdout.strip()
    if not out:
        return Check("git working tree clean", Check.PASS, "")
    n = len(out.splitlines())
    if WORKTREE:
        return Check("git working tree clean", Check.WARN,
                     f"{n} uncommitted change(s) packaged by --worktree (NOT FOR UPLOAD)")
    status = Check.WARN if ALLOW_DIRTY else Check.FAIL
    suffix = " (diagnostic override active)" if ALLOW_DIRTY else ""
    return Check("git working tree clean", status,
                 f"{n} uncommitted change(s); git archive packages {ref} only{suffix}")


def check_versions(root: Path, ref: str) -> Check:
    plugin = read_gradle_ext(root, "PLUGIN_VERSION")
    atak = read_gradle_ext(root, "ATAK_VERSION")
    if not plugin or not re.fullmatch(r"\d+\.\d+\.\d+", plugin):
        return Check("PLUGIN_VERSION / ATAK_VERSION", Check.FAIL,
                     f"PLUGIN_VERSION must be X.Y.Z, found {plugin!r}")
    if not atak or not re.fullmatch(r"\d+\.\d+\.\d+", atak):
        return Check("PLUGIN_VERSION / ATAK_VERSION", Check.FAIL,
                     f"ATAK_VERSION must be X.Y.Z, found {atak!r}")
    return Check("PLUGIN_VERSION / ATAK_VERSION", Check.PASS,
                 f"plugin {plugin}, plugin API com.atakmap.app@{atak}.CIV")


def check_git_lfs(root: Path, ref: str) -> Check:
    """The model archives are Git LFS objects. TPP has no access to the LFS
    store, so the archive must carry the real bytes."""
    res = run(["git", "lfs", "version"], root, check=False)
    if res.returncode != 0:
        return Check("git lfs available, model objects local", Check.FAIL,
                     "git-lfs is not installed; the model archives would ship as pointers")
    if WORKTREE:
        return Check("git lfs available, model objects local", Check.PASS,
                     "git-lfs present; working-tree files are checked for pointers below")
    res = run(["git", "lfs", "ls-files", "--long", ref], root, check=False)
    if res.returncode != 0:
        return Check("git lfs available, model objects local", Check.FAIL,
                     "git lfs ls-files failed: " + res.stderr.strip()[:120])
    total = missing = 0
    for line in res.stdout.splitlines():
        m = re.match(r"^([0-9a-f]{64})\s+([*-])\s+(.+)$", line.strip())
        if not m or not m.group(3).startswith(ASSETS_DIR):
            continue
        total += 1
        obj = root / ".git" / "lfs" / "objects" / m.group(1)[:2] / m.group(1)[2:4] / m.group(1)
        if not obj.is_file():
            missing += 1
    if total == 0:
        return Check("git lfs available, model objects local", Check.WARN,
                     f"no LFS-tracked files under {ASSETS_DIR} in {ref}")
    if missing:
        return Check("git lfs available, model objects local", Check.FAIL,
                     f"{missing}/{total} model objects not in the local LFS store; "
                     "rerun with --lfs-pull")
    return Check("git lfs available, model objects local", Check.PASS,
                 f"{total} model archives under LFS, all objects present locally")


def check_manifest_activity(root: Path, ref: str) -> Check:
    text = read_text(root, "app/src/main/AndroidManifest.xml")
    if not text:
        return Check("AndroidManifest plugin activity", Check.FAIL,
                     "app/src/main/AndroidManifest.xml not found")
    has_activity = re.search(
        rf'<activity\b[^>]*android:name=["\']{re.escape(REQUIRED_MANIFEST_ACTIVITY)}["\']', text)
    has_action = re.search(
        rf'<action\b[^>]*android:name=["\']{re.escape(REQUIRED_MANIFEST_ACTION)}["\']', text)
    if has_activity and has_action:
        return Check("AndroidManifest plugin activity", Check.PASS,
                     f"<activity {REQUIRED_MANIFEST_ACTIVITY}> + matching intent-filter")
    missing = [n for n, ok in (("activity", has_activity), ("intent-filter action", has_action))
               if not ok]
    return Check("AndroidManifest plugin activity", Check.FAIL, f"missing: {', '.join(missing)}")


def check_plugin_xml(root: Path, ref: str) -> Check:
    text = read_text(root, "app/src/main/assets/plugin.xml")
    m = re.search(r'impl="([\w.]+)"', text)
    if not m:
        return Check("plugin.xml entry class", Check.FAIL, "no impl= class in assets/plugin.xml")
    cls = m.group(1)
    src = root / "app" / "src" / "main" / "java" / (cls.replace(".", "/") + ".java")
    if not src.is_file():
        return Check("plugin.xml entry class", Check.FAIL, f"{cls} has no source file")
    return Check("plugin.xml entry class", Check.PASS, cls)


def check_proguard_repackage(root: Path, ref: str) -> Check:
    """TPP requires a plugin-specific -repackageclasses so crash logs identify
    the plugin. It must be a literal in the tracked proguard file: a generated
    file is not part of the source archive."""
    text = read_text(root, "app/proguard-gradle.txt")
    if not text:
        return Check("proguard -repackageclasses", Check.FAIL, "app/proguard-gradle.txt not found")
    args = re.findall(r"^\s*-repackageclasses\s+(\S+)", text, flags=re.M)
    if len(args) != 1:
        return Check("proguard -repackageclasses", Check.FAIL,
                     f"expected one -repackageclasses line in app/proguard-gradle.txt, found {len(args)}")
    arg = args[0]
    if DEFAULT_REPACKAGE_MARKER.lower() in arg.lower():
        return Check("proguard -repackageclasses", Check.FAIL,
                     f"still uses the default '{DEFAULT_REPACKAGE_MARKER}' marker: {arg}")
    if not re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*", arg):
        return Check("proguard -repackageclasses", Check.FAIL,
                     f"'{arg}' is not a valid Java package name")
    gradle = gradle_code(read_text(root, "app/build.gradle"))
    if "proguard-gradle-repackage.txt" in gradle:
        return Check("proguard -repackageclasses", Check.FAIL,
                     "app/build.gradle still uses the generated proguard-gradle-repackage.txt")
    return Check("proguard -repackageclasses", Check.PASS, f"customised: {arg}")


def check_takdev_plugin(root: Path, ref: str) -> Check:
    if TAKDEV_PLUGIN_ID in read_text(root, "app/build.gradle"):
        return Check("atak-gradle-takdev applied", Check.PASS,
                     f"'{TAKDEV_PLUGIN_ID}' applied in app/build.gradle")
    return Check("atak-gradle-takdev applied", Check.FAIL,
                 f"'{TAKDEV_PLUGIN_ID}' not referenced in app/build.gradle")


def check_civ_release_target(root: Path, ref: str) -> Check:
    text = read_text(root, "app/build.gradle")
    flavors = re.findall(r"""name\s*:\s*['"](\w+)['"]""", text)
    has_release = re.search(r"\brelease\s*\{[^}]*minifyEnabled", text, flags=re.DOTALL)
    problems = []
    if "civ" not in flavors:
        problems.append("no 'civ' flavor")
    extra = [f for f in flavors if f not in SUPPORTED_FLAVORS]
    if extra:
        problems.append(f"unsupported flavors {extra}")
    if re.search(r"\bsrc/gov\b|\bgov\.\w+\.srcDirs?\b", text):
        problems.append("gov sourceSet still configured")
    if not has_release:
        problems.append("no minified 'release' buildType")
    if problems:
        return Check("assembleCivRelease target", Check.FAIL, "; ".join(problems))
    return Check("assembleCivRelease target", Check.PASS,
                 "'civ' is the only flavor; minified 'release' buildType")


def check_no_hardcoded_signing(root: Path, ref: str) -> Check:
    hits = []
    for rel in active_gradle_files(root):
        for lineno, line in enumerate(read_text(root, rel).splitlines(), 1):
            if line.strip().startswith("//"):
                continue
            if re.search(r"""\b(?:store|key)Password\s+["']""", line) or \
                    re.search(r"""\bstoreFile\s+file\(\s*["']\$\{?buildDir""", line):
                hits.append(f"{rel}:{lineno}")
    if hits:
        return Check("no hard-coded signing config", Check.FAIL,
                     "literal keystore/password at " + ", ".join(hits[:4]))
    return Check("no hard-coded signing config", Check.PASS,
                 "signing comes only from optional local.properties keys")


def check_gradle_version(root: Path, ref: str) -> Check:
    text = read_text(root, "gradle/wrapper/gradle-wrapper.properties")
    if not text:
        return Check("gradle version vs TPP FAQ", Check.WARN, "gradle-wrapper.properties not found")
    m = re.search(r"gradle-(\d+\.\d+(?:\.\d+)?)-", text)
    ver = m.group(1) if m else "unknown"
    if ver == TPP_RECOMMENDED_GRADLE:
        return Check("gradle version vs TPP FAQ", Check.PASS, f"Gradle {ver} matches the TPP FAQ")
    return Check("gradle version vs TPP FAQ", Check.WARN,
                 f"Gradle {ver} (TPP FAQ says {TPP_RECOMMENDED_GRADLE}; may be stale, "
                 "confirm with --verify-build)")


def check_ndk_version(root: Path, ref: str) -> Check:
    m = re.search(r"\bndkVersion\s+['\"]([^'\"]+)['\"]", read_text(root, "app/build.gradle"))
    if not m:
        return Check("NDK version (if pinned)", Check.PASS, "ndkVersion not pinned (pure Java)")
    if m.group(1) in TPP_ALLOWED_NDK:
        return Check("NDK version (if pinned)", Check.PASS, f"{m.group(1)} is in the TPP list")
    return Check("NDK version (if pinned)", Check.FAIL,
                 f"{m.group(1)} not in the TPP list {TPP_ALLOWED_NDK}")


def active_gradle_files(root: Path) -> list[str]:
    """Gradle files the build evaluates: the always-active trio plus anything
    they `apply from`."""
    seen = [rel for rel in ("settings.gradle", "build.gradle", "app/build.gradle")
            if (root / rel).is_file()]
    i = 0
    while i < len(seen):
        for m in re.finditer(r"""apply\s+from\s*:\s*["']([^"']+)["']""", read_text(root, seen[i])):
            target = (m.group(1).replace("${rootDir}/", "").replace("$rootDir/", "")
                      .lstrip("./"))
            if target.endswith(".gradle") and target not in seen and (root / target).is_file():
                seen.append(target)
        i += 1
    return seen


def _exclusion_ref_tokens(entry: str) -> set[str]:
    """Tokens a gradle file might use for an excluded path. app/-rooted paths
    are also written module-relative ('src/test/' in app/build.gradle)."""
    tokens = {entry}
    if entry.startswith("app/"):
        tokens.add(entry[len("app/"):])
    return tokens


def check_exclusions_keep_required_inputs(root: Path, ref: str) -> Check:
    files = candidate_files(root, ref)
    present = set(files)
    surviving = [p for p in files if not is_excluded(p)]
    surviving_set = set(surviving)
    missing: list[str] = []
    for kind, val in REQUIRED_BUILD_INPUTS:
        if kind == "file":
            if val not in surviving_set:
                missing.append(val + ("" if val in present else " (absent)"))
        elif not any(p.startswith(val) for p in surviving):
            missing.append(val + "*")
    if missing:
        return Check("required build inputs survive exclusion", Check.FAIL,
                     "missing build-critical: " + ", ".join(missing))
    return Check("required build inputs survive exclusion", Check.PASS,
                 f"all {len(REQUIRED_BUILD_INPUTS)} build-critical inputs retained")


def check_no_build_wiring_into_excluded(root: Path, ref: str) -> Check:
    actives = active_gradle_files(root)
    offenders: list[str] = []
    entries = list(EXCLUDE_PREFIXES) + sorted(EXCLUDE_EXACT)
    for rel in actives:
        lines = read_text(root, rel).splitlines()
        for entry in entries:
            for token in _exclusion_ref_tokens(entry):
                if (rel, token) in GRADLE_REF_ALLOWLIST:
                    continue
                pattern = re.compile(r"(?<![\w.-])" + re.escape(token))
                for lineno, line in enumerate(lines, 1):
                    if pattern.search(line):
                        offenders.append(f"{rel}:{lineno} -> '{token}'")
    if offenders:
        return Check("excluded paths are not build inputs", Check.FAIL,
                     "; ".join(offenders[:3]) + (" ..." if len(offenders) > 3 else ""))
    return Check("excluded paths are not build inputs", Check.PASS,
                 f"no active gradle file ({', '.join(actives)}) references an excluded path")


STATIC_CHECKS = [
    check_git_clean,
    check_versions,
    check_git_lfs,
    check_manifest_activity,
    check_plugin_xml,
    check_proguard_repackage,
    check_takdev_plugin,
    check_civ_release_target,
    check_no_hardcoded_signing,
    check_gradle_version,
    check_ndk_version,
    check_exclusions_keep_required_inputs,
    check_no_build_wiring_into_excluded,
]


# ---------- Archive build ----------

def git_archive_args(ref: str, prefix: str) -> list[str]:
    """git archive with pathspec excludes, so excluded LFS blobs (blender/,
    docs/preview/) never pass through the smudge filter."""
    args = ["git", "archive", ref, "--format=zip", f"--prefix={prefix}/", "--", "."]
    args.extend(f":(exclude,top){path}**" for path in EXCLUDE_PREFIXES)
    args.extend(f":(exclude,top){path}" for path in sorted(EXCLUDE_EXACT))
    return args


def git_archive_to_file(root: Path, ref: str, prefix: str, out: Path) -> None:
    with out.open("wb") as fh:
        res = subprocess.run(git_archive_args(ref, prefix), cwd=root, stdout=fh,
                             stderr=subprocess.PIPE, check=False)
    if res.returncode != 0:
        sys.stderr.write(res.stderr.decode("utf-8", errors="replace"))
        raise ScriptError(f"git archive failed for ref '{ref}'")


def strip_excluded(src: Path, dst: Path, prefix: str) -> tuple[int, int]:
    """Second pass over the git archive output: drop anything excluded and
    the directory entries."""
    kept = dropped = 0
    with zipfile.ZipFile(src, "r") as zin, \
            zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for info in zin.infolist():
            if info.is_dir():
                continue
            inside = info.filename
            if inside.startswith(prefix + "/"):
                inside = inside[len(prefix) + 1:]
            if is_excluded(inside):
                dropped += 1
                continue
            zout.writestr(info, zin.read(info))
            kept += 1
    return kept, dropped


def build_worktree_zip(root: Path, prefix: str, out: Path) -> tuple[int, int]:
    """Package the working tree (tracked + untracked, not ignored) with the
    same exclusions. File modes come from the index when tracked."""
    modes = index_modes(root)
    kept = dropped = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for rel in worktree_files(root):
            if is_excluded(rel):
                dropped += 1
                continue
            path = root / rel
            info = zipfile.ZipInfo.from_file(path, arcname=f"{prefix}/{rel}")
            mode = 0o755 if modes.get(rel) == "100755" else 0o644
            info.external_attr = (0o100000 | mode) << 16
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(info, path.read_bytes(), compresslevel=9)
            kept += 1
    return kept, dropped


def add_source_provenance(zip_path: Path, archive_root: str, payload: dict) -> None:
    with zipfile.ZipFile(zip_path, "a", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{archive_root}/TPP_SOURCE_PROVENANCE.json",
                         json.dumps(payload, indent=2, sort_keys=True) + "\n")


# ---------- Archive checks ----------

def _inner(name: str, root_name: str) -> str:
    return name[len(root_name) + 1:] if name.startswith(root_name + "/") else name


def verify_single_root(zip_path: Path, root_name: str) -> Check:
    with zipfile.ZipFile(zip_path, "r") as z:
        names = z.namelist()
    if not names:
        return Check("archive single root folder", Check.FAIL, "archive is empty")
    bad = [n for n in names if not n.startswith(root_name + "/")]
    if bad:
        return Check("archive single root folder", Check.FAIL,
                     f"entries outside {root_name}/: {bad[:3]}")
    return Check("archive single root folder", Check.PASS,
                 f"all {len(names)} entries under {root_name}/")


def verify_no_excluded(zip_path: Path, root_name: str) -> Check:
    with zipfile.ZipFile(zip_path, "r") as z:
        bad = [n for n in z.namelist() if is_excluded(_inner(n, root_name))]
    if bad:
        return Check("archive has no excluded paths", Check.FAIL, f"found: {bad[:3]}")
    return Check("archive has no excluded paths", Check.PASS,
                 "no docs/, tools/, blender/, dev/, agent or test paths")


def verify_required_inputs(zip_path: Path, root_name: str) -> Check:
    with zipfile.ZipFile(zip_path, "r") as z:
        inner = [_inner(n, root_name) for n in z.namelist()]
    names = set(inner)
    missing = [val for kind, val in REQUIRED_BUILD_INPUTS
               if (kind == "file" and val not in names)
               or (kind == "glob" and not any(n.startswith(val) for n in inner))]
    if missing:
        return Check("archive has build inputs", Check.FAIL, "missing: " + ", ".join(missing))
    return Check("archive has build inputs", Check.PASS,
                 "gradle wrapper, versions.gradle, sources, assets present")


def verify_gradlew(zip_path: Path, root_name: str) -> Check:
    with zipfile.ZipFile(zip_path, "r") as z:
        try:
            info = z.getinfo(f"{root_name}/gradlew")
        except KeyError:
            return Check("gradlew shell script", Check.FAIL, "gradlew missing")
        data = z.read(info)
    if b"\r\n" in data:
        return Check("gradlew shell script", Check.FAIL,
                     "gradlew has CRLF line endings; a Linux build cannot run it")
    mode = (info.external_attr >> 16) & 0o777
    if not mode & 0o100:
        return Check("gradlew shell script", Check.WARN,
                     f"LF endings, but not executable (mode {mode:o}); consider "
                     "`git update-index --chmod=+x gradlew`")
    return Check("gradlew shell script", Check.PASS, f"LF endings, mode {mode:o}")


def verify_proguard_in_archive(zip_path: Path, root_name: str) -> Check:
    with zipfile.ZipFile(zip_path, "r") as z:
        try:
            text = z.read(f"{root_name}/app/proguard-gradle.txt").decode("utf-8", "replace")
        except KeyError:
            return Check("shipped -repackageclasses", Check.FAIL, "proguard-gradle.txt missing")
        gradle = gradle_code(z.read(f"{root_name}/app/build.gradle").decode("utf-8", "replace"))
    args = re.findall(r"^\s*-repackageclasses\s+(\S+)", text, flags=re.M)
    if len(args) != 1 or DEFAULT_REPACKAGE_MARKER.lower() in args[0].lower():
        return Check("shipped -repackageclasses", Check.FAIL, f"found {args}")
    if "proguard-gradle-repackage.txt" in gradle:
        return Check("shipped -repackageclasses", Check.FAIL,
                     "shipped app/build.gradle uses the generated repackage file")
    return Check("shipped -repackageclasses", Check.PASS, args[0])


def verify_no_lfs_pointers(zip_path: Path, root_name: str) -> Check:
    hits = []
    with zipfile.ZipFile(zip_path, "r") as z:
        for info in z.infolist():
            if info.file_size > 1024:
                continue
            with z.open(info) as fh:
                if fh.read(len(LFS_POINTER_PREFIX)) == LFS_POINTER_PREFIX:
                    hits.append(info.filename)
    if hits:
        return Check("archive has no Git LFS pointers", Check.FAIL,
                     f"{len(hits)} pointer file(s), e.g. {hits[:2]}; run with --lfs-pull")
    return Check("archive has no Git LFS pointers", Check.PASS, "all entries carry real bytes")


def verify_model_archives(zip_path: Path, root_name: str) -> Check:
    """Every catalog model is in the archive, is a valid ZIP and matches the
    catalog SHA-256; there are no stray archives."""
    prefix = f"{root_name}/{ASSETS_DIR}"
    with zipfile.ZipFile(zip_path, "r") as z:
        try:
            catalog = json.loads(z.read(f"{root_name}/{CATALOG}").decode("utf-8"))
        except (KeyError, ValueError) as error:
            return Check("model archives match catalog", Check.FAIL, f"catalog.json: {error}")
        shipped = {n for n in z.namelist() if n.startswith(prefix) and n.endswith(".zip")}
        expected: set[str] = set()
        problems: list[str] = []
        for category in catalog.get("categories", []):
            for vehicle in category.get("vehicles", []):
                name = f"{prefix}{category['directory']}/{vehicle['file']}"
                expected.add(name)
                if name not in shipped:
                    problems.append(f"missing {vehicle['file']}")
                    continue
                data = z.read(name)
                if sha256_bytes(data) != vehicle.get("sha256"):
                    problems.append(f"sha256 mismatch {vehicle['file']}")
                    continue
                try:
                    with zipfile.ZipFile(io.BytesIO(data)) as inner:
                        if inner.testzip() is not None:
                            problems.append(f"corrupt {vehicle['file']}")
                except zipfile.BadZipFile:
                    problems.append(f"not a ZIP {vehicle['file']}")
        stray = sorted(shipped - expected)
        if stray:
            problems.append(f"{len(stray)} archive(s) not in catalog")
    if problems:
        return Check("model archives match catalog", Check.FAIL,
                     "; ".join(problems[:4]) + (" ..." if len(problems) > 4 else ""))
    return Check("model archives match catalog", Check.PASS,
                 f"{len(expected)}/{len(expected)} valid ZIPs, SHA-256 equal to "
                 f"catalog v{catalog.get('version')}")


def verify_no_secret_files(zip_path: Path, root_name: str) -> Check:
    with zipfile.ZipFile(zip_path, "r") as z:
        bad = [n for n in z.namelist()
               if os.path.basename(n) in SECRET_BASENAMES
               or os.path.basename(n).lower().endswith(SECRET_SUFFIXES)]
    if bad:
        return Check("archive contains no secret files", Check.FAIL, f"matches: {bad[:3]}")
    return Check("archive contains no secret files", Check.PASS,
                 "no local.properties / keystore / key entries")


def verify_sensitive_content(zip_path: Path, root_name: str) -> Check:
    hits: list[str] = []
    with zipfile.ZipFile(zip_path, "r") as z:
        for info in z.infolist():
            base = os.path.basename(info.filename)
            if Path(base).suffix.lower() not in TEXT_ENTRY_SUFFIXES and \
                    base not in TEXT_ENTRY_NAMES:
                continue
            if info.file_size > 4 * 1024 * 1024:
                continue
            text = z.read(info).decode("utf-8", errors="replace")
            for label, pattern in SENSITIVE_TEXT_PATTERNS:
                if pattern.search(text):
                    hits.append(f"{_inner(info.filename, root_name)} ({label})")
                    break
    if hits:
        return Check("archive text has no local identity/secret", Check.FAIL,
                     f"matches: {hits[:3]}" + (" ..." if len(hits) > 3 else ""))
    return Check("archive text has no local identity/secret", Check.PASS,
                 "no home paths, file URIs, signing passwords or takrepo values")


ARCHIVE_CHECKS = [
    verify_single_root,
    verify_no_excluded,
    verify_required_inputs,
    verify_gradlew,
    verify_proguard_in_archive,
    verify_no_lfs_pointers,
    verify_model_archives,
    verify_no_secret_files,
    verify_sensitive_content,
]


# ---------- Verify-build (TPP-equivalent rebuild of the archive) ----------

def verify_build(root: Path, zip_path: Path, root_name: str) -> Check:
    """Extract the archive outside the repository and run the command TPP
    runs, with artifacts.tak.gov credentials from local.properties:

        ./gradlew -Ptakrepo.force=true -Ptakrepo.url=... -Ptakrepo.user=...
                  -Ptakrepo.password=... assembleCivRelease
    """
    name = "TPP-equivalent rebuild"
    creds = {k: read_local_property(root, k)
             for k in ("takrepo.url", "takrepo.user", "takrepo.password")}
    missing = [k for k, v in creds.items() if not v]
    if missing:
        return Check(name, Check.FAIL, f"local.properties missing: {', '.join(missing)}")
    sdk_dir = read_local_property(root, "sdk.dir") or os.environ.get("ANDROID_HOME") \
        or os.environ.get("ANDROID_SDK_ROOT")
    if not sdk_dir:
        return Check(name, Check.FAIL, "no sdk.dir in local.properties and no ANDROID_HOME")
    if not os.environ.get("JAVA_HOME"):
        print("  note: JAVA_HOME is not set; Gradle uses the java on PATH (needs JDK 17)")

    with tempfile.TemporaryDirectory(prefix="tpp-verify-") as tmp:
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(tmp)
        project = Path(tmp) / root_name
        escaped = sdk_dir.replace("\\", "\\\\").replace(":", "\\:")
        (project / "local.properties").write_text(f"sdk.dir={escaped}\n", encoding="utf-8")
        gradlew = project / ("gradlew.bat" if os.name == "nt" else "gradlew")
        if os.name != "nt":
            gradlew.chmod(0o755)
        cmd = [str(gradlew), "--no-daemon", ":app:assembleCivRelease",
               "-Ptakrepo.force=true",
               f"-Ptakrepo.url={creds['takrepo.url']}",
               f"-Ptakrepo.user={creds['takrepo.user']}",
               f"-Ptakrepo.password={creds['takrepo.password']}"]
        print()
        print("Running the TPP-equivalent rebuild in a temporary extraction of the archive:")
        print("  $ gradlew --no-daemon :app:assembleCivRelease -Ptakrepo.force=true "
              "-Ptakrepo.url=<redacted> -Ptakrepo.user=<redacted> -Ptakrepo.password=<redacted>")
        print()
        res = subprocess.run(cmd, cwd=project)
        apks = sorted(p.name for p in (project / "app" / "build" / "outputs" / "apk")
                      .rglob("*.apk")) if res.returncode == 0 else []
    if res.returncode == 0:
        return Check(name, Check.PASS, "assembleCivRelease succeeded; " + ", ".join(apks))
    return Check(name, Check.FAIL, f"gradle exited {res.returncode}; fix before submitting")


# ---------- Main ----------

def main() -> int:
    global ALLOW_DIRTY, WORKTREE
    root = repo_root()
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=None,
                    help="Output zip (default: tpp/<repo>-source-tpp-v<PLUGIN_VERSION>.zip).")
    ap.add_argument("--ref", default="HEAD", help="Git ref to archive (default: HEAD).")
    ap.add_argument("--check-only", action="store_true",
                    help="Run static checks only; don't build the zip.")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="Diagnostic override: a dirty tree is a WARN. Never upload the result.")
    ap.add_argument("--worktree", action="store_true",
                    help="Dry run: package the working tree instead of a commit. NOT FOR UPLOAD.")
    ap.add_argument("--lfs-pull", action="store_true",
                    help=f"Run `git lfs pull --include` for {ASSETS_DIR} first.")
    ap.add_argument("--verify-build", action="store_true",
                    help="Rebuild the extracted archive with takrepo credentials "
                         "(runs Gradle; needs JDK 17).")
    args = ap.parse_args()
    ALLOW_DIRTY = args.allow_dirty
    WORKTREE = args.worktree
    if args.check_only and args.verify_build:
        raise ScriptError("--verify-build needs the archive; drop --check-only")
    if args.worktree and args.ref != "HEAD":
        raise ScriptError("--worktree packages the working tree; --ref does not apply")

    name = repo_name(root)
    version = read_gradle_ext(root, "PLUGIN_VERSION")
    atak_version = read_gradle_ext(root, "ATAK_VERSION")
    base = f"{name}-source-tpp-v{version}" if version else f"{name}-source-tpp"
    if WORKTREE:
        base += "-worktree-NOT-FOR-UPLOAD"
    out_path = args.out or (root / "tpp" / f"{base}.zip")

    sha = run(["git", "rev-parse", "--verify", f"{args.ref}^{{commit}}"], root, check=False)
    if sha.returncode != 0:
        raise ScriptError(f"git rev-parse failed for '{args.ref}'")
    source_commit = sha.stdout.strip()
    tree_dirty = bool(run(["git", "status", "--porcelain"], root).stdout.strip())

    print("=== TPP submission preflight ===")
    print("Repo:        <REPO_ROOT>")
    print(f"Repo name:   {name}  (zip root + TPP APK name prefix)")
    print(f"Source:      {'working tree (dry run)' if WORKTREE else args.ref}")
    print(f"SHA:         {source_commit}{' + uncommitted changes' if WORKTREE and tree_dirty else ''}")
    print(f"Output:      {'(skipped: --check-only)' if args.check_only else portable_path(out_path, root)}")
    print()

    if args.lfs_pull:
        print(f"--- git lfs pull --include {ASSETS_DIR}** ---")
        res = run(["git", "lfs", "pull", "--include", ASSETS_DIR + "**"], root, check=False)
        if res.returncode != 0:
            raise ScriptError("git lfs pull failed: " + res.stderr.strip()[:200])
        print("  done")
        print()

    print("--- Static checks ---")
    results: list[Check] = []
    for fn in STATIC_CHECKS:
        c = fn(root, args.ref)
        print(c.render())
        results.append(c)

    if not args.check_only:
        print()
        print("--- Building source archive ---")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.exists():
            out_path.unlink()
        if WORKTREE:
            kept, dropped = build_worktree_zip(root, name, out_path)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                raw = Path(tmp) / "raw.zip"
                git_archive_to_file(root, args.ref, name, raw)
                kept, dropped = strip_excluded(raw, out_path, name)
        add_source_provenance(out_path, name, {
            "schema_version": 1,
            "plugin_version": version,
            "atak_version": atak_version,
            "source_commit": source_commit,
            "source_mode": "worktree" if WORKTREE else "ref",
            "dirty": bool(WORKTREE and tree_dirty) or (ALLOW_DIRTY and tree_dirty),
        })
        size = out_path.stat().st_size
        with zipfile.ZipFile(out_path) as z:
            entries = len(z.namelist())
        print(f"  wrote {portable_path(out_path, root)} ({kept} files kept, "
              f"{dropped} excluded entries dropped, {entries} entries incl. provenance)")
        print(f"  size: {size:,} bytes ({size / 1024 / 1024:.1f} MiB)")
        print(f"  SHA-256: {sha256_file(out_path)}")
        print()
        print("--- Archive checks ---")
        for fn in ARCHIVE_CHECKS:
            c = fn(out_path, name)
            print(c.render())
            results.append(c)

    if args.verify_build:
        print()
        print("--- TPP-equivalent rebuild (--verify-build) ---")
        c = verify_build(root, out_path, name)
        print(c.render())
        results.append(c)

    print()
    print("--- Summary ---")
    fails = [c for c in results if c.status == Check.FAIL]
    warns = [c for c in results if c.status == Check.WARN]
    passes = [c for c in results if c.status == Check.PASS]
    print(f"  {len(passes)} PASS, {len(warns)} WARN, {len(fails)} FAIL")
    if fails:
        print("  -> NOT ready to submit. Fix the FAIL items above.")
        return 1
    not_uploadable = WORKTREE or (ALLOW_DIRTY and tree_dirty)
    if not_uploadable:
        print("  -> DRY RUN PASSED. NOT FOR UPLOAD: the archive is not a committed candidate.")
    elif warns:
        print("  -> Ready to upload, but review the WARN items above first.")
    else:
        print("  -> Ready to upload.")
    if not args.check_only and not not_uploadable:
        print(f"  -> Upload manually: {portable_path(out_path, root)}")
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
    except Exception as error:  # noqa: BLE001 - any unexpected failure is a script error
        print(f"ERROR: unexpected {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(2)
