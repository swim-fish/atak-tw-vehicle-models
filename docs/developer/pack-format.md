[← README](../../README.md)

# Model pack format

How `.twvm` packs are built and checked. Installing and overriding models is in
[Model packs](../user/model-packs.md).

## Format

A ZIP file with the extension `.twvm` (so that ATAK's built-in `.zip` handlers do not
claim it):

```
pack.json              pack id, version and the SHA-256 of catalog.json
catalog.json           same format as app/src/main/assets/tw_vehicle_models/catalog.json
<directory>/<file>     one model archive per catalog entry, e.g. fire/tw-fire-pumper.zip
```

```json
{
  "schema": 1,
  "id": "tw-vehicles",
  "version": 13,
  "min_plugin": "0.2.0",
  "title": "臺灣車輛模型",
  "catalog_sha256": "<SHA-256 of catalog.json>"
}
```

`catalog.json` lists the SHA-256 of every model archive and `pack.json` the SHA-256 of
`catalog.json`. This hash chain detects a damaged or incomplete pack only. Whoever builds
a pack can change the content and the hashes together, and packs are not signed, so the
checks say nothing about who made a pack. Only import packs from known sources.

## Building a pack

```bash
python tools/make_pack.py build/tw-vehicles-13.twvm
python tools/make_pack.py build/test-one.twvm --id tw-test-one --version 1 \
    --title "Test pack" --only tw-fire-pumper
python tools/verify_pack.py build/tw-vehicles-13.twvm [--plugin-version 0.2.0]
```

`make_pack.py` packs what `build_models.py` already wrote to the APK assets; it does not
run Blender. Options: `--id` (default `tw-vehicles`), `--version` (default: the catalog
version), `--title`, `--min-plugin` (default `0.2.0`, the first plugin version meant to
install packs), `--only ID,...` (model ids, i.e. archive names without `.zip`) and
`--assets DIR`. It checks every archive against the catalog's SHA-256, runs the pack
rules on the result and refuses to write a pack that breaks them.

`--model "SRC=CATEGORY|DIRECTORY|NAME[|FILE]"` (repeatable, replaces `--only`) puts the
archive of model `SRC` into the pack under another category, directory, name and,
optionally, archive file name. It is meant for test packs: a new model made from an
existing archive, or an existing category/name overridden by a visibly different
archive. Remapped models carry no aliases and the pack has no `retired_categories`.

```bash
python tools/make_pack.py build/test-override.twvm --id test-b --version 1 \
    --title "Override test" --model "tw-taxi=臺灣警察 TW Police|police|巡邏車 Police Car"
```

The output is deterministic: entries in a fixed order (`pack.json`, `catalog.json`, then
the archives sorted by path), a fixed timestamp and fixed attributes, so the same input
gives a byte-identical file. Model archives are stored, the two JSON files deflated.
`catalog.json` is written with the same serialisation as `build_models.py`, so a pack of
all models carries a `catalog.json` identical to the APK's.

## Pack rules

Any failure rejects the whole pack; nothing is applied partly.

| Check | Rule |
|---|---|
| Sizes | pack file at most 50 MB; at most 500 entries; at most 200 MB uncompressed in total (declared sizes and the bytes actually read); one model archive at most 700 KB, and its two entries at most 16 MB uncompressed; `pack.json` and `catalog.json` at most 1 MB each |
| Entry paths | no empty, `.` or `..` segment, no leading `/` or drive letter, no backslash, NUL or control character, no symbolic link, no encrypted entry, only stored or deflated; no two names that differ only in case |
| Structure | exactly `pack.json`, `catalog.json` and the archives the catalog lists (plus, optionally, directory entries of the catalog's directories); every listed archive present |
| Hash chain | SHA-256 of `catalog.json` equals `pack.json` `catalog_sha256`; SHA-256 of every archive equals its `sha256` in the catalog (required in a pack, lower-case hex) |
| Model archive | exactly two entries, both plain names at the root: one ending in upper-case `.DAE` and one ending in `.png` (any case) |
| `pack.json` | `schema` 1; `id` matches `[a-z0-9][a-z0-9._-]{0,63}` and is not `builtin`, `.staging` or `state.json` (names used under `packs/`); `version` a positive integer; `min_plugin` is `X.Y.Z` and not newer than the installed plugin; `title` 1 to 100 characters, no control characters |
| `catalog.json` | integer `version`; at least one category, each with at least one vehicle; `directory` matches `[a-z0-9][a-z0-9_-]{0,31}` and is unique; `file` matches `[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.zip`; `offset`, when present, three numbers |
| Names | category, model, alias and retired category names: 1 to 80 characters, no leading or trailing white space, not `.` or `..`, none of `/ \ : * ? " < > \|` or control characters; category/name pairs unique; an alias collides with no name or other alias in the pack |

The upper-case `.DAE` rule exists because ATAK applies an extra axis conversion to model
files whose name contains lower-case `.dae`, and ATAK deletes a model file it fails to
load, so a bad archive must be stopped before it is registered.

**Keep the two implementations in sync.** The limits, patterns, reserved ids and the
order of the checks are defined in `tools/verify_pack.py` and, as constants at the top
of `app/src/main/java/com/atakmap/android/twvehicles/plugin/PackVerifier.java`, in the
plugin. Change both together; for the same pack they report the same problems with the
same messages. The plugin additionally rejects ZIP64 and multi-disk archives, which no
pack needs. A rule change that makes older plugins reject new packs needs a new
`min_plugin`.
