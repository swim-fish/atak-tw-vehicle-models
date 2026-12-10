[← README](../../README.md)

# How it works

- Models ship in the APK under `app/src/main/assets/tw_vehicle_models/`:
  `catalog.json` plus one ZIP per model (one COLLADA `.DAE` and one PNG texture).
- On start the plugin extracts the archives to `atak/tools/tw_vehicle_models/` and
  registers each model with `VehicleModelCache.addVehicle()`. On stop it removes them.
  `PackRegistry` does this for each model source: the APK assets are the source
  `builtin`, followed by the installed model packs in install order (see [Model packs](../user/model-packs.md)).
- CoT only carries the model's `category` and `name`. Every device that should see a
  model needs this plugin with the same catalog.
- `catalog.json` lists a SHA-256 for every archive. On start the plugin replaces only the
  extracted archives that differ and deletes only their cached palette icons. It also
  removes archives and icons the catalog no longer lists, and the icon folders of the
  category names in `retired_categories`.
- Bump `CATALOG_VERSION` in `tools/build_models.py` whenever an archive or a name
  changes. The number identifies the catalog in logs and in the acceptance run.


## Versions and compatibility

Three versions move independently.

**ATAK.** The manifest declares plugin API `5.6.0` (`ATAK_VERSION` in
`app/build.gradle`) while the code is compiled against the 5.7 SDK. ATAK loads a plugin
whose declared API is older than its own and refuses one that is newer, so this build
targets ATAK-CIV 5.6 and later. TPP-signed releases were verified on phones running release builds
of ATAK-CIV: 0.3.0 on 5.8.0.12 and 0.2.0 on 5.7.0.17. Debug builds were verified on
5.7.0.15 (emulator).
ATAK 5.6 has not been run. The plugin
relies on two behaviours that are not public API and must be rechecked on every ATAK
release: the model file needs an uppercase `.DAE` extension, and the loader's axis
conversion (`Y_UP`, nose -Z).

**Plugin.** `PLUGIN_VERSION` in `app/build.gradle`. A new APK replaces the old one; it
must be signed with the same key or Android refuses the update.

**Catalog.** `CATALOG_VERSION` in `tools/build_models.py`. Bump it for every change to an
archive or a name.

| Change | Existing map items | What to do |
|---|---|---|
| Model shape, size or texture | keep working, show the new model | bump `CATALOG_VERSION` |
| New model | unaffected | bump `CATALOG_VERSION` |
| Renamed category or model | break unless aliased | add the old pair to `ALIASES` in `tools/vehicles.py`; list a category name that is gone in `RETIRED_CATEGORIES` in `tools/build_models.py` |
| Removed model | break | do not remove; keep the model |

CoT and ATAK's item storage identify a model only by category and name. `ALIASES` maps
former pairs to the current model: such items resolve again and are saved under the
current name. Aliases are not shown in the palette. Never delete an alias once a catalog
containing it has been distributed. Roll out a new catalog to every device before anyone
starts placing its new models; a device without the model shows only a marker.
