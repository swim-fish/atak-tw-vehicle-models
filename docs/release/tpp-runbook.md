# TAK Third Party Pipeline release runbook

The procedure for building a release of this plugin through the TAK Third Party
Pipeline (TPP) and staging the signed result. The decision behind it is in
`docs/external-packs-plan.zh-TW.md` (section 5.1 and S11).

TPP builds the plugin from a source archive and signs the APK with the TAK
third-party certificate. A release ATAK-CIV loads only such an APK; a debug APK
loads only in a developer (SDK) build of ATAK, which does not check plugin
signatures. A TPP build is therefore not evidence that the plugin works on a
release ATAK: section 5 is a separate gate.

Current targets:

| Item | Value |
|---|---|
| Plugin version | `PLUGIN_VERSION` in `app/build.gradle` (first TPP release: `0.2.0`) |
| Declared plugin API | `ATAK_VERSION` = `5.6.0` (`com.atakmap.app@5.6.0.CIV`), compiled against the 5.7 SDK |
| Verified on | 0.2.0 TPP build: ATAK-CIV 5.7.0.17 release build on a phone (2026-11-20). Debug builds: ATAK-CIV 5.7.0.15 (emulator, developer build). ATAK 5.6 has not been run |
| Flavor | `civ` only; TPP runs `assembleCivRelease` |
| Source archive | `tpp/atak-tw-vehicle-models-source-tpp-v<VERSION>.zip`, one root folder `atak-tw-vehicle-models/` (= `rootProject.name`; TPP names the APK after it) |
| Public APK name | `ATAK-Plugin-TWVehicles-v<VERSION>-ATAK-<display>.apk`, e.g. `-ATAK-5.6+` |

## 1. Freeze the candidate

1. Set `PLUGIN_VERSION` in `app/build.gradle`. Bump it for every submission
   that changes code; Android refuses an update with a lower version code.
2. Bump `CATALOG_VERSION` and rebuild the models if any model changed
   (`tools/build_models.py`); the build only packages the archives already in
   `app/src/main/assets/tw_vehicle_models/`.
3. Review and commit everything. The archive is built from a commit; do not
   build it from an uncommitted version bump.

## 2. Gates

Run from the repository root with JDK 17 (`JAVA_HOME` pointing to it):

```powershell
python tools/check_tpp_exclusions.py
python tools/build_tpp_source.py --check-only
./gradlew :app:clean :app:assembleCivRelease
python tools/build_tpp_source.py --verify-build
```

- `--check-only` runs the static checks: clean tree, versions, Git LFS objects
  present, manifest plugin activity, `plugin.xml` entry class, a literal
  plugin-specific `-repackageclasses` in `app/proguard-gradle.txt`, takdev
  plugin applied, `civ` as the only flavor, no hard-coded signing config, and
  that the exclusions neither drop a build input nor cut off a path that an
  active `*.gradle` file references.
- The default mode (and `--verify-build`) builds the archive with `git archive
  HEAD` minus the excluded paths (`docs/`, `tools/`, `blender/`, `dev/`, agent
  folders, test sources, `.mcp.json`, `Start-Blender-MCP.cmd`, `build.log`) and
  adds `TPP_SOURCE_PROVENANCE.json`. It then checks the archive: single root
  folder, no excluded path, build inputs present, `gradlew` with LF endings,
  no Git LFS pointer files, all catalog models present as valid ZIPs whose
  SHA-256 matches `catalog.json`, no keystore or `local.properties`, and no
  home paths, file URIs, signing passwords or takrepo values in text files.
- `--verify-build` extracts the archive to a temporary folder outside the
  repository and runs `assembleCivRelease` there with `-Ptakrepo.force=true`
  and the `takrepo.*` credentials from `local.properties` (see
  `local.properties.example`). This is the TPP-equivalent build: if it fails,
  TPP fails too.
- If model objects are missing locally, add `--lfs-pull` (runs
  `git lfs pull --include app/src/main/assets/tw_vehicle_models/**`).
- Exit codes: 0 = ready, 1 = a check failed, 2 = script error.

Dry run before committing: `python tools/build_tpp_source.py --worktree`
packages the working tree (tracked and untracked files that are not ignored)
with the same exclusions and checks, marks the provenance `"dirty": true` and
writes `tpp/atak-tw-vehicle-models-source-tpp-v<VERSION>-worktree-NOT-FOR-UPLOAD.zip`.
Never upload it; `tools/stage_tpp_release.py` refuses it.

## 3. Submit to TPP (maintainer only)

Upload `tpp/atak-tw-vehicle-models-source-tpp-v<VERSION>.zip` at
tak.gov/user_builds with a tak.gov account and select the ATAK version. Only the
maintainer uploads and downloads; no script or agent does. Keep the returned
bundle outside the repository and do not record its email-derived filename in
committed files or logs.

## 4. Stage the returned bundle

```powershell
python tools/stage_tpp_release.py <TPP_BUNDLE> `
  --source-zip tpp/atak-tw-vehicle-models-source-tpp-v<VERSION>.zip
```

The script writes `dist/release-v<VERSION>/` (gitignored, outside Gradle's
`build/`): the renamed APK, the R8 mapping, the Fortify PDF, the CycloneDX SBOM
(`bom.json` as `sbom-v<VERSION>.cdx.json`), the source archive and
`provenance-v<VERSION>.json`. Bundles up to 0.2.0 had an OWASP dependency-check
report instead of the SBOM; the script still keeps it when present. The `.aab`
(with a code transparency signature), `bom.xml` and the raw logs stay out. It refuses a
non-empty destination, a dirty or worktree source archive, a source commit
other than `HEAD`, a version mismatch, and an unexpected APK signer.

The expected signer is pinned in `tools/stage_tpp_release.py`. The first bundle
for this plugin (0.2.0) confirmed it: the APK is signed by "TAK Product Center
ATAK Untrusted Plugin Release" with the pinned SHA-256. If TPP ever signs with a
different certificate, verify it independently, pass `--expected-signer
<SHA-256>` and update the constant; users then have to uninstall before
updating.

## 5. Release gate

Install the staged APK on a device (or emulator) running a **release** ATAK-CIV,
not a developer build, because only a release build checks the signature. A
debug build of this plugin is signed with a different key: uninstall it first
(`atak/tools/tw_vehicle_models/` and installed packs are kept).

Then run the acceptance against that device with the staged APK:

```powershell
python tools/acceptance.py --serial <SERIAL> --apk dist/release-v<VERSION>/ATAK-Plugin-TWVehicles-v<VERSION>-ATAK-<display>.apk
```

Confirm the plugin loads, all catalog models register, and a model pack
imports. Record the ATAK version used. Until a 5.6 device has been run, state
in the release notes which 5.7 versions were verified.

On a phone in everyday use, prefer a manual check over the full acceptance
run, which force-stops ATAK and places many test items. For 0.2.0 the manual
check on ATAK-CIV 5.7.0.17 covered: `signature verified` and
`Registered 56 vehicle models and 3 aliases` in the log, all 14 palettes
(`tools/icon_sheet.py` missing=0), three models placed and deleted locally,
and a test pack installed and removed. Nothing was sent from the device.
Screenshots, cropped and blurred so they show no position or callsign, are in
`docs/screenshots/`.

## 6. Tag and publish (optional, maintainer decides)

Publishing is a separate decision. If the maintainer publishes, use a signed
annotated tag on the staged commit and attach the staged assets:

```powershell
git tag -s v<VERSION> -m "Release v<VERSION>"
git verify-tag v<VERSION>
gh release create v<VERSION> --verify-tag --notes-file <RELEASE_NOTES> dist/release-v<VERSION>/*
```

Do not move or recreate a published tag; a correction gets a new version.
Pushing tags and creating releases require the maintainer's explicit go-ahead.
