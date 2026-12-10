# atak-tw-vehicle-models

<img src="tools/icon/ic_launcher.svg" alt="TW Vehicle Models icon" width="96">

ATAK-CIV plugin that adds 56 Taiwan public-service and common road vehicle models to
ATAK's built-in **Vehicle Models** palette: fire, police, sanitation, utilities, public
works, freeway, construction, freight and more. Place them from the Point Dropper like any
other vehicle model; other devices with the plugin see the same model.

## Features

- **56 vehicle models in 14 categories**, shown next to ATAK's own categories in the
  Vehicle Models palette, with Taiwan liveries (119 fire, 110 police, Taipower, water
  service, freeway patrol and others).
- **Works over CoT**: a placed model is sent as its category and name, so every device
  with the plugin draws the same vehicle.
- **Model packs** (`.twvm`): add or update models without a new plugin build. Each pack
  is checked (structure, size limits, SHA-256 chain) and shown in a confirmation dialog
  before it is installed. A pack can override a built-in model and can be removed again.
- **Settings screen**: versions, pack import / update / rescan, an offline SHA-256 check
  of all models, installed packs with Remove.
- **English and Taiwan Traditional Chinese** UI, switchable in the plugin without
  changing ATAK's language.
- **Offline**: the plugin makes no network access.

## Screenshots

TPP-signed builds on phones running release builds of ATAK-CIV. The images are cropped,
and the map is blurred, so they show no position or callsign.

| Vehicle Models palette (Fire) | Taiwan categories | Models on the map |
|---|---|---|
| ![TW Fire palette](docs/screenshots/02-palette-fire.png) | ![Category list](docs/screenshots/05-select-group.png) | ![Fire ladder, police car and city bus](docs/screenshots/03-map-placed.png) |

| Settings (English) | Settings (中文) | Model pack dialog |
|---|---|---|
| ![Settings screen in English](docs/screenshots/06-settings-en.png) | ![Settings screen in Taiwan Traditional Chinese](docs/screenshots/06-settings-zh-tw.png) | ![Install pack dialog](docs/screenshots/04-pack-dialog.png) |

The fire category, rendered from the shipped models (top, side and three-quarter views):

![Fire category overview](docs/preview/overview_fire.png)

More: the palette of every category in [`docs/screenshots/`](docs/screenshots/), and the
overview sheet of all 56 models in
[`docs/preview/overview_all.png`](docs/preview/overview_all.png).

## Install

1. Download `ATAK-Plugin-TWVehicles-v<VERSION>-ATAK-5.6+.apk` from
   [Releases](https://github.com/swim-fish/atak-tw-vehicle-models/releases).
2. Install it on a device with **ATAK-CIV 5.6 or later** (release build), then load it in
   ATAK under Settings > Tool Preferences > Plugins (Package Mgmt).
3. Open the Point Dropper, switch to the Vehicle Models palette and pick a Taiwan
   category under Select Group.

The APK is built and signed by the TAK Third Party Pipeline (TPP). ATAK loads it and
marks it "not officially signed" (blue shield). Install the plugin on every device that
should see the models.

## Documentation

**Using the plugin**

- [Settings](docs/user/settings.md): every row of the settings screen.
- [Model packs](docs/user/model-packs.md): installing packs and how overrides work.

**Developing**

- [How it works](docs/developer/how-it-works.md): model registration, versions and
  compatibility.
- [Model pipeline](docs/developer/model-pipeline.md): generating, refining in Blender and
  packaging the models.
- [Pack format](docs/developer/pack-format.md): `.twvm` layout, building packs, pack rules.
- [Acceptance](docs/developer/acceptance.md): the device acceptance run.
- [Build and release](docs/developer/build-and-release.md), with the
  [TPP release runbook](docs/release/tpp-runbook.md).

## License

MIT. See [LICENSE](LICENSE). Release history is in [CHANGELOG.md](CHANGELOG.md).
