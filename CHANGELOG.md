# Changelog

All notable changes to `atak-tw-vehicle-models` are documented here. The format is
loosely based on [Keep a Changelog](https://keepachangelog.com/); the project
follows Semantic Versioning. The model catalog has its own version
(`catalog vN`), which is listed with each plugin release.

## [Unreleased]

## [0.3.0] — 2026-12-10 — Settings screen, language switch and icon

Second TPP submission, built and signed by TPP on 2026-12-10. Minimum ATAK-CIV
runtime: 5.6.0. The TPP-signed build was verified on a phone with the release
build of ATAK-CIV 5.8.0.12 (installed over 0.2.0, signature accepted, 56 models
registered, settings screen, SHA-256 check and language switch); debug builds on
ATAK-CIV 5.7.0.15 (emulator). Pack import was not exercised on the phone.
Model catalog: v13 (56 models, 3 aliases), unchanged.

### Added

- **Settings screen** under Settings > Tool Preferences > Specific Tool
  Preferences > TW Vehicle Models. No toolbar action is registered.
  - Versions of the plugin, the built-in catalog, the targeted ATAK API and
    the running ATAK.
  - Import or update a `.twvm` pack with ATAK's file browser, and rescan the
    import folder without restarting ATAK.
  - Offline SHA-256 check of the built-in models and every installed pack.
  - Installed packs with detail and Remove.
  - Download URL (http/https). It is only stored; this version makes no
    network access.
- **Language setting**: system default, English or Taiwan Traditional Chinese.
  Any Chinese system language maps to Taiwan Traditional Chinese. It affects
  only the plugin, never ATAK's own language.
- **Plugin icon**: a Taiwan fire truck in a 3/4 view, replacing the template
  icon. A white line-art variant ships for a future toolbar action but is not
  used yet.

### Changed

- Default UI strings are English; Taiwan Traditional Chinese is in
  `values-zh-rTW`. Pack rejection reasons stay in English to match
  `tools/verify_pack.py`.

## [0.2.0] — 2026-11-20 — External model packs and TPP release

First release candidate for the TAK Third Party Pipeline (TPP), built and signed
by TPP on 2026-11-20.
Minimum ATAK-CIV runtime: 5.6.0. The TPP-signed build was verified on a phone with the
release build of ATAK-CIV 5.7.0.17 (signature accepted, 56 models registered, a model pack
installed and removed); debug builds on ATAK-CIV 5.7.0.15 (emulator). ATAK 5.6 has not
been run.
Model catalog: v13 (56 models, 3 aliases).

### Added

- **External model packs (`.twvm`).** Models can now be updated without a new
  plugin build. A pack is imported from `atak/tools/tw_vehicle_models/import/`
  (or a `tak://com.atakmap.app/import?url=` link), checked against its
  `pack.json` and `catalog.json` hashes, and shown in a summary dialog before it
  is installed. Packs are not signed.
- **Overrides.** A pack may replace a built-in model or a model from another
  pack; the most recently installed pack wins. The confirmation dialog lists
  every override and how to restore it.
- **Pack tooling.** `tools/make_pack.py` builds a deterministic pack and
  `tools/verify_pack.py` checks one with the same rules as the plugin.
- **TPP release tooling.** `tools/build_tpp_source.py` builds the TPP source
  archive (single root folder, real model ZIPs instead of LFS pointers, secret
  and local-path scans), `tools/check_tpp_exclusions.py` guards the exclusion
  list, and `tools/stage_tpp_release.py` stages the TPP-signed bundle. See
  `docs/release/tpp-runbook.md`.
- **Taichung fire livery** on all fire vehicles, rebuilt tanker, foam and ladder
  trucks, and a new fire support unit (catalog v12).
- All 56 models rebuilt with Blender 5.3 with added detail and colour
  (catalog v13).

### Changed

- **Registration only touches changed models.** Installing or removing a pack
  while ATAK runs updates only the affected entries, so map items no longer
  briefly lose their model.
- **Release builds are keyless.** `assembleCivRelease` always produces an
  unsigned APK for TPP to sign. Debug builds use Android's default debug
  keystore unless optional `debug*` keys are set in `local.properties`.
  Because the debug key changed, uninstall an earlier debug build before
  installing this one.
- **Only the `civ` flavor is built.** The `mil`, `gov` and `xyz` flavors and the
  `src/gov` source set were removed.
- ProGuard repackages classes into the fixed package `atakplugin.twvehicles`.

### Removed

- The keystore path and passwords that were written in `app/build.gradle`.

## [0.1.0] — 2026-11-15 — Taiwan vehicle models

### Added

- Taiwan vehicle models in ATAK's Vehicle Models palette, grouped into Taiwan
  categories (police, fire, ambulance, freeway, military, public transport,
  construction and others), with name aliases for renamed models.
- Distinct palette icons for look-alike vehicles, roof numbers and lettering.
- `tools/acceptance.py` emulator acceptance run with incremental mode, and
  `tools/send_test_cot.py` to place test items on the map.
- ATAK 5.6 API target.
- Model catalog v9 to v11.

[Unreleased]: #unreleased
[0.3.0]: #030--2026-12-10--settings-screen-language-switch-and-icon
[0.2.0]: #020--2026-11-20--external-model-packs-and-tpp-release
[0.1.0]: #010--2026-11-15--taiwan-vehicle-models
