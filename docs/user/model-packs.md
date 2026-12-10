[← README](../../README.md)

# Model packs

A model pack (`.twvm`) carries models outside the APK, so that models can be added or
updated without a new plugin build. The plugin (0.2.0 and later) installs packs dropped
into a folder on the device (see [Installing a pack](#installing-a-pack)) or
picked in the [settings screen](settings.md). `tools/verify_pack.py` is the
reference implementation of the [pack rules](../developer/pack-format.md#pack-rules); the plugin applies the same rules in
`PackVerifier.java`.


## Installing a pack

Copy the `.twvm` into `atak/tools/tw_vehicle_models/import/` on the device (for example
`adb push pack.twvm /sdcard/atak/tools/tw_vehicle_models/import/`) and start ATAK or
reload the plugin. On start the plugin registers the built-in models and the installed
packs, then handles every `*.twvm` in `import/`, one at a time in name order:

1. Copy it to `packs/.staging/<uuid>.twvm` and apply the pack rules. Then compare the
   version: for a pack id that is already installed only a higher `version` is accepted.
2. A rejected pack is moved to `import/rejected/`, with the reasons in
   `<file>.reason.txt` next to it, and a notification shows the first reason. Nothing
   else changes.
3. A valid pack is shown in a summary dialog: pack title, id and version (and the
   installed version), then the models that will be **overridden**, highlighted and with
   their current owner (`內建 builtin@13`, `test-a@1`), followed by new, updated and
   removed models, and models that a pack installed later keeps (they will not take
   effect). When the map is not ready yet, the dialog waits until it can be shown.
4. **Install** (安裝): the pack is extracted to a temporary folder under `packs/`, which then
   replaces `packs/<id>/` by renaming; `packs/state.json` is updated, the staging copy and
   the file in `import/` are deleted, all models are registered again and a notification
   lists the counts and the overridden models. The new registration is applied to ATAK
   as a difference: names whose archive did not change stay registered, a changed name
   is replaced while holding ATAK's cache lock, so items on the map never find their
   model missing (log: `Registration diff: N added, N changed, N removed, N unchanged,
   N alias changes`).
5. **Cancel** (取消): the staging copy is deleted and the file is moved to `import/cancelled/`, so
   it is not offered again at every start. Move it back to `import/` to be asked again.
   A dialog that was never answered (ATAK closed) leaves the file in `import/`; it is
   offered again at the next start.

Installed packs live in `atak/tools/tw_vehicle_models/packs/<id>/` (`pack.json`,
`catalog.json` and the model archives); the `.twvm` is not kept. An installed archive
that is missing or damaged cannot be restored, so that model is skipped (and an earlier
source's model of the same name stays) until the pack is installed again. Leftovers of an
interrupted install (`packs/.staging/`, `packs/.tmp-*`, `packs/.old-*`) are cleaned up,
or the previous pack folder put back, on the next start.

Models that a new pack registers appear in the palette at once. Items already on the map
keep the model they were created with until ATAK restarts or a new CoT for them arrives;
updating them in place is a later step.

## Overrides

A pack may contain a model with the same category/name as a built-in model or a model of
another pack. It then **overrides** that model; no flag is needed.

- Sources register in install order: `builtin` first, then the packs by their `order` in
  `state.json`. For the same category/name the later source wins.
- A pack id gets its order when it is first installed and keeps it when upgraded, so an
  upgrade does not override packs installed after it.
- Overrides are per model; the other models of the overridden source stay registered.
  The overridden model is removed from ATAK's cache and the new one added, so there is
  only ever one registration per category/name. Aliases that resolved to the overridden
  model resolve to the new one.
- Each override is logged on every registration:

  ```
  Override 臺灣警察 TW Police/巡邏車 Police Car: builtin@13 -> test-b@1
  ```

  The version is the pack version, or the catalog version for `builtin`.
- To undo an override, remove the pack that made it: tap the pack under Installed model packs
  in the settings screen and choose Remove (see [Settings](settings.md)), or delete `packs/<id>/` and
  restart ATAK. The pack is dropped from `state.json` and the overridden model is
  registered again.

Palette icons: ATAK caches one icon per category and archive file name
(`atak/tools/vehicle_models/.iconcache/<category>/<archive stem>.png`) and renders it
again only when the file is gone. `state.json` `registered` records the model in effect
for every category/name after a registration (source, archive file, SHA-256). The next
registration compares it with the new one by icon file and deletes:

- the icon of a model that no source provides any more (its pack was removed or no
  longer lists it, or it was renamed or moved);
- the icon whose effective archive changed (another SHA-256): a new or changed override,
  an override that disappeared, or a pack update with a new archive. A pack update that
  keeps the archive keeps the icon, also when it is the owner of an override;
- the icon folder of a category that the previous registration used and no source uses
  now, once it holds no icons. Folders of categories the plugin never registered are not
  touched.

When nothing changed, no icon is deleted. Within the categories in use, icons that no
catalog lists are deleted as before. A `state.json` without `registered` (written by an
earlier build) deletes nothing at the first start and records the current models.

`packs/state.json`:

```json
{
  "schema": 1,
  "next_order": 3,
  "packs": [
    {"id": "test-a", "version": 2, "title": "...", "order": 1,
     "installed_at": "2026-11-19T08:00:00Z", "updated_at": "2026-11-19T09:00:00Z"},
    {"id": "test-b", "version": 1, "title": "...", "order": 2,
     "installed_at": "2026-11-19T08:30:00Z", "updated_at": "2026-11-19T08:30:00Z"}
  ],
  "overrides": [
    {"category": "臺灣警察 TW Police", "name": "巡邏車 Police Car",
     "previous": {"id": "builtin", "version": "13"},
     "by": {"id": "test-b", "version": "1"}}
  ],
  "registered": [
    {"category": "臺灣警察 TW Police", "name": "巡邏車 Police Car",
     "source": "test-b", "file": "tw-police-car.zip", "sha256": "..."}
  ]
}
```

`order` is assigned once per pack id; `next_order` never goes down, so a removed and
reinstalled pack goes last. `overrides` and `registered` are rewritten after a
registration that changed them and list the overrides and models in effect. Folders under `packs/` that `state.json` does not list are
ignored (with a warning in the log); do not copy pack folders by hand.


Building packs and the full pack rules are in [Pack format](../developer/pack-format.md).
