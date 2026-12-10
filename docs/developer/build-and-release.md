[← README](../../README.md)

# Build and release

## Build

Requires JDK 17+, the Android SDK and the ATAK-CIV SDK (5.7.0.x). The model tools need
Python 3 with Pillow and Blender 4.2+ (see [Model pipeline](model-pipeline.md)). Copy
`local.properties.example` to `local.properties`, set the paths, then:

```bash
./gradlew assembleCivDebug
```

The debug APK loads in developer builds of ATAK-CIV. Only the `civ` flavor exists. Debug
builds use Android's default debug keystore unless the optional `debug*` signing keys in
`local.properties` point to another one (see `local.properties.example`). Release builds
are always unsigned: the TPP submission is keyless and TPP signs the APK. No keystore or
password is kept in the build files.

## Release

Release distribution needs an APK built and signed through the TAK Third Party Pipeline
(TPP). The procedure, from freezing the version to the release-ATAK gate, is
[docs/release/tpp-runbook.md](../release/tpp-runbook.md):

```bash
python tools/build_tpp_source.py --check-only   # static gates
python tools/build_tpp_source.py                # tpp/atak-tw-vehicle-models-source-tpp-v<VERSION>.zip
python tools/build_tpp_source.py --worktree     # dry run of uncommitted work, NOT FOR UPLOAD
python tools/stage_tpp_release.py <TPP_BUNDLE> --source-zip tpp/...zip
```

The source archive carries the real model archives (not Git LFS pointers) and leaves out
`docs/`, `tools/`, `blender/` and other files the build does not read. Uploading to
tak.gov is done by hand.
