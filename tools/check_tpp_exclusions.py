#!/usr/bin/env python3
"""Stand-alone guard: verify the TPP source-archive exclusions cannot break the
TPP build. No archive is built, so it is cheap enough for every commit.

It runs the two exclusion checks that tools/build_tpp_source.py also runs:

  1. required build inputs survive exclusion  - catches a rule that drops
     something assembleCivRelease needs (sources, assets, gradle wrapper,
     gradle/versions.gradle, ...).
  2. excluded paths are not build inputs      - catches an active gradle file
     (settings/build/app build.gradle + apply-from targets) that references
     tools/, blender/, docs/ or another excluded path.

The rules are imported from build_tpp_source.py, so the guard and the builder
cannot drift.

    python tools/check_tpp_exclusions.py [--worktree]

Exit codes: 0 = exclusions safe, 1 = a check FAILed, 2 = script error.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_tpp_source as tpp  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--worktree", action="store_true",
                    help="Check the working-tree file list instead of HEAD.")
    args = ap.parse_args()
    tpp.WORKTREE = args.worktree
    root = tpp.repo_root()

    print("=== TPP exclusion-safety check ===")
    print("Repo:              <REPO_ROOT>")
    print(f"Files:             {'working tree' if args.worktree else 'HEAD'}")
    print(f"Excluded prefixes: {', '.join(tpp.EXCLUDE_PREFIXES)}")
    print(f"Excluded files:    {', '.join(sorted(tpp.EXCLUDE_EXACT))}")
    print()

    checks = [
        tpp.check_exclusions_keep_required_inputs(root, "HEAD"),
        tpp.check_no_build_wiring_into_excluded(root, "HEAD"),
    ]
    for c in checks:
        print(c.render())

    fails = [c for c in checks if c.status == tpp.Check.FAIL]
    print()
    if fails:
        print(f"  {len(fails)} FAIL - an exclusion could break the TPP build.")
        return 1
    print("  All exclusion-safety checks passed.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except tpp.ScriptError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(130)
