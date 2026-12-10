[← README](../../README.md)

# Settings

The plugin has no toolbar button. Its screen is **ATAK Settings > Tool Preferences > Specific Tool Preferences >
TW Vehicle Models** (臺灣車輛模型 in Chinese; `TwVehicleModelsPreferenceFragment`, registered
from the `IPlugin` with `ToolsPreferenceFragment.register()`; there is no `gov.tak.api`
equivalent). Row names below are the English UI, with the zh-TW UI in brackets.

- **Plugin language** (套件語言): System default (依系統設定), English, or 中文（臺灣）.
  Stored in ATAK's preferences (`twvm_ui_language`: `system`, `en`, `zh-TW`). System
  default shows Chinese for any Chinese system language (zh, zh-TW, zh-HK, zh-CN,
  zh-Hant, zh-Hans...) and English otherwise; the only Chinese is Taiwan Traditional
  Chinese (`res/values-zh-rTW`), English is the default (`res/values`). The plugin applies
  it with `Context.createConfigurationContext()` on its own context (`PluginLocale`) and
  never changes ATAK's locale. A change relabels the settings screen at once and
  re-registers the Tool Preferences entry, whose new title shows when you go back to
  Specific Tool Preferences; the action bar subtitle follows when the screen is opened
  again. Dialogs, toasts and notifications use the new language from their next use, with
  no ATAK restart. Model data (category and model names in `catalog.json`, carried in CoT)
  and log messages are not localised. Pack rejection reasons stay in English, the same
  messages as `tools/verify_pack.py` and `<file>.reason.txt`; the zh-TW UI labels them
  原因（英文）.
- **Versions** (版本): plugin version (`PLUGIN_VERSION` and the full version name),
  built-in catalog (`catalog v13`, number of models and aliases), the ATAK plugin API the
  build declares (`ATAK_VERSION`) and the running ATAK.
- **Import** / **Update** (匯入／更新): pick a `.twvm` with ATAK's file browser (starts in
  `Download/`). The file is copied into `import/` and handled exactly like a dropped file
  ([Installing a pack](model-packs.md#installing-a-pack)): same rules, version check, summary dialog, `rejected/` and
  `cancelled/`. The picked file itself is not changed. Update is the same action; a higher
  version of an installed id is an upgrade. While the settings screen is open the dialog
  shows there; if the screen closes with the dialog open, it is asked again on the map.
  The installed packs list is read again after an install, rejection or cancel.
- **Rescan import folder** (重新掃描匯入資料夾): handle `*.twvm` in `import/` without
  restarting ATAK.
- **Check** (檢查): offline, read-only. Compares every extracted built-in archive with the
  APK catalog's SHA-256, and for each installed pack checks `pack.json` (id and version as
  in `state.json`), `catalog.json` against `catalog_sha256` and every archive against the
  catalog. Lists missing and damaged archives and pack folders `state.json` does not
  know. Nothing is repaired: built-in archives are restored at the next start, a pack has
  to be installed again.
- **Installed model packs** (已安裝的模型包): the packs of `state.json` in install order
  with id, version, order, model count and overrides; install and update times are shown
  in local time. Tap one for details and **Remove** (移除): `packs/<id>/` is moved aside,
  the pack is dropped from `state.json`, the folder is deleted and all sources are
  registered again, so the models it overrode come back. Items already on the map keep
  the removed model until ATAK restarts or a new CoT arrives.
- **Model pack download URL** (模型包下載網址): an http(s) URL with a host (for example a
  GitHub Release) stored in ATAK's preferences (`twvm_download_url`); empty clears it.
  This version only stores it; nothing is downloaded.

The language and URL rows are plain preferences that open their own dialogs on the
settings Activity (a `DialogPreference` inflated with the plugin context has no window
token). File work runs on the import worker thread, the same one that installs packs, so
a check or removal never overlaps an install.
