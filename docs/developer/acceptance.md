[← README](../../README.md)

# Acceptance

```bash
python tools/acceptance.py --serial <adb-serial>
```

Installs the newest debug APK, checks that every model and alias registers, places all
models by CoT, restarts ATAK and checks the log for load or lookup failures. The script
prints the remaining manual checks (palette text, orientation, tilted view, outline).
Run it after every plugin build, catalog change and ATAK upgrade.

The checks read only this run's log lines. Installing the APK or a pack and restarting
ATAK clear the log first. With `--skip-install` the script writes a start marker to the
log (tag `TwvmAcceptance`) and ignores the lines before it; the registration check uses
the newest registration line still in the log buffer, and when there is none the script
restarts ATAK to get one.

`--icons` also checks the cached palette icons. ATAK renders an icon only when the
Vehicle Models palette shows it, so before the check the script opens every category
whose icons are missing with uiautomator: in the Point Dropper it switches to the
Vehicle Models palette, picks each category under Select Group and waits for its icons.
uiautomator cannot tell the toolbar buttons apart, so when the Point Dropper is not open
the script prints the categories and waits up to `--timeout` for someone to open it
(any palette); with `--no-wait` it does not wait and missing icons fail.

`--incremental` checks only what changed. `tools/acceptance_baseline.json` records the
category, name and archive hash of every model that passed, for one ATAK version. An
incremental run places and checks the models that differ from it, in a row north of the
test grid, and with `--icons` checks only their icons, so only their palette categories
need to be opened. Registration, the restart and the stale-icon check still cover the
whole catalog. A run without `--incremental` checks everything and rewrites the baseline;
do that after an ATAK upgrade or a change to the plugin's loading code.

The checks cover the built-in models and the models of every pack installed on the
device: the script reads `packs/state.json` and the installed catalogs, expects the
registration line to name every source (`(catalog v13, test-a@2, test-c@1)`) with the
right counts, and checks each category/name for the source that wins it. Models that a
later source overrides are listed and not checked.

```bash
python tools/acceptance.py --serial <adb-serial> --pack build/test-a.twvm [--pack ...]
```

`--pack FILE` (repeatable) installs a pack first. The file is checked with
`verify_pack.py`, pushed to `atak/tools/tw_vehicle_models/import/` and ATAK is restarted;
the script then finds the 安裝 button of the summary dialog with `uiautomator dump`, taps
it and waits for `Installed pack <id>@<version>` and a registration line that names the
pack. It fails when no 安裝 button appears within `--timeout`, or when the plugin rejects
the pack. A pack already installed with the same version and catalog is not installed
again; an installed higher version, or the same version with another catalog, is a
failure (delete `packs/<id>/` and restart ATAK first).

Pack models are placed by CoT in rows north of the grid, with uids
`twtest-<pack id>-<archive stem>`; `tools/send_test_cot.py --catalog FILE` (a `.twvm`
or a `catalog.json`, with `--pack-id`, `--row`, `--only` and `--delete`) does the same by
hand. With `--icons` their icons are checked like the built-in ones.

The baseline keeps the built-in models under `models` as before and adds `packs`, keyed
by pack id (`version`, and `models` keyed by `<directory>/<archive stem>`), so
`--incremental` checks only the pack models that changed. An overridden model keeps its
earlier entry. A baseline without `packs` is read as one with no packs. When a pack of
the baseline is no longer installed, `--icons` also checks that the icons and icon folders
of the categories only it used were deleted; the next passing run drops it.
