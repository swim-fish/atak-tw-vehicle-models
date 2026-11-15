# Model sources and assumptions

This file records what each generated model in `tools/vehicles.py` is based on. All
models are procedural low-poly geometry with textures painted by code (flat shapes
only). No photos, logos, emblems, agency names or text of any kind are used.

Research date: 2026-11-15 (web search; Taichung City is the reference city).

Legend: **[C]** confirmed by a fetched source, **[S]** manufacturer specification,
**[G]** guess / general practice, not confirmed for Taichung.

General notes

- Widths (W) reported by `build_models.py` are model bounds and include mirrors
  (about +0.2 m on trucks and cars). Body widths match the figures below.
- Truck chassis/cab proportions use a generic Japanese medium cab-over truck
  (Isuzu FTR / Hino 500 / Fuso Fighter class) because Taiwanese fire, municipal and
  utility bodies are mostly built on such chassis [G]. No chassis make is modelled.
- Rear hazard stripes: red/yellow or red/white alternating markings are the national
  pattern for rear marking plates (車輛安全檢測基準 annex, via search snippets) [C for
  the pattern, G for where each vehicle carries them].
- Fire-bureau vehicles must have a red body, fixed flashing lights and a siren
  (直轄市縣市消防車輛裝備及其人力配置標準, 行政院公報 031卷145期, 2025-08-04,
  https://www.rootlaw.com.tw/Attach/L-Doc/A040040130000300-1150728-3000-002.pdf) [C].
- Taichung has added LED strobe lamps to fire-appliance sides and rear since about 2016
  ("中市消防車加裝警示燈有效強化安全", https://n.yam.com/Article/20170609322056) [C];
  drawn as small red lamps along the upper body edge.
- Taichung fleet facts (ladder heights, 2024 pumper purchase, 2025 tankers and chemical
  trucks with reflective markings): https://news.pts.org.tw/article/697819 ,
  https://n.yam.com/Article/20251028574674 ,
  https://www.taichung.gov.tw/8868/8872/9962/2402205 [C].
- Not found anywhere: roof ID numbers or white cab roofs on Taichung fire appliances, so
  none are drawn.

## Fire (臺灣消防)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-fire-pumper | 2.44 x 7.6 x 3.0 | Pumper class 7.0-7.8 m [G]; about 3 t of water (https://news.pts.org.tw/article/498002) [C]; red body [C]; white lower reflective band, 3 roller shutters per side, roof ladder + suction hoses + tread deck, rear chevrons [G, typical Taiwan practice] | Exact Taichung chassis and length; stripe height; roof layout |
| tw-fire-tanker | 2.48 x 10.0 x 3.3 | Tanker = tank over 10,000 L (regulation) [C]; 3-axle heavy chassis, 9.5-10.5 m [G]; Taichung accepted 6 tankers in Oct 2025 [C] | Tank shape (modelled as a chamfered box), roof monitor, hatch positions |
| tw-fire-mini-pumper | 1.98 x 5.8 x 2.6 | Narrow-lane mini pumpers donated to Taichung, 2025 (https://www.taichung.gov.tw/8868/8872/9962/3202826) [C]; light-truck chassis 5.5-6.2 m [G] | Chassis, roof layout |
| tw-fire-ladder | 2.48 x 10.5 x 3.3 | Taichung fleet has 32 m and 50 m ladders (https://news.pts.org.tw/article/697819) [C]; 32 m class ~10 m long, ladder stowed forward over the cab, turntable toward the rear, H-pattern outriggers [G] | Exact manufacturer layout; ladder colour (aluminium) |
| tw-fire-aerial-platform | 2.52 x 11.8 x 3.85 | Regulation includes 屈折升降臺 [C]; Bronto F-RLX class (~11.5-12 m, 3.8-4.0 m high), booms folded forward with basket at the cab end [G] | Boom colour (white), basket size |
| tw-fire-foam | 2.48 x 8.6 x 3.35 | 6 chemical trucks delivered to Taichung Oct 2025 (https://n.yam.com/Article/20251028574674) [C]; pump + water tank + foam tank + foam generator required [C]; roof monitor [G] | Yellow foam-tank hatch ring and thin yellow stripe are invented cues to distinguish it from the pumper |
| tw-fire-rescue | 2.48 x 8.5 x 3.45 | Generator, floodlights and rescue tools required [C]; box body with full-height shutters, roof deck, light mast, small crane [G] | Everything on the roof |
| tw-fire-ambulance | 1.90 x 5.3 x 2.3 | Taichung used VW T5 ambulances (2014) [C]; Battenburg red / fluorescent-yellow checks since April 2023 (Taichung RDEC 721th slides https://www.rdec.taichung.gov.tw/media/1428458/ ; https://cars.tvbs.com.tw/car-news/34187) [C]; red roof light bar [C, red legally required] | Medium-van proportions (T6.1 class), high roof, AC unit position; no cross / star-of-life emblem drawn on purpose |
| tw-fire-command | 1.86 x 5.3 x 1.95 | Command vehicles must be red with fixed flashing lights [C]; double-cab pickup (Hilux class) [G] | Model choice (could be an SUV); open bed contents |
| tw-rescue-boat | 1.94 x 4.3 (+ outboard) | Taichung trains with inflatable boats and outboards [C]; 4.2-4.7 m class, orange tubes, grey floor [G] | Reflective patch positions; Y = 0 is the waterline (hull drafts 0.15 m, outboard leg 0.35 m) |

## Police (臺灣警察)

Livery: since 1993 Taiwanese patrol vehicles are blue and white, with blue front and
rear sections and a white cabin, and a roof light bar (TVBS "警車這樣配色更好看",
https://cars.tvbs.com.tw/car-news/13239) [C]. LED red/blue roof bars
(https://news.tvbs.com.tw/life/44409) [C]. Which side is red was not found: red is
drawn on the left half, blue on the right [G]. No checkerboard (not used in Taiwan).

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-police-car | 1.84 x 4.88 x 1.45 | Kaohsiung and Changhua use Toyota Camry (https://cars.tvbs.com.tw/car-news/27935) [C]; Camry XV70 4.885 x 1.84 x 1.445 [S] | Light-bar side order |
| tw-police-suv | 1.88 x 4.61 x 1.75 | Taichung patrol cars are Ford Kuga (handover Nov 2021, https://cars.tvbs.com.tw/car-news/27125 , https://www.kingautos.net/340849) [C]; Kuga Mk3 about 4.61 x 1.88 x 1.67 [S] | Roof rails, light-bar side order |
| tw-police-scooter | 0.72 x 1.9 x 1.45 | 125-150 cc scooter, white with blue panels, top box, light pole [G] | No procurement source found; everything is typical practice |
| tw-police-motorcycle | 0.94 x 2.23 x 1.55 | Taichung traffic police chose Yamaha FJR1300P (The News Lens / MOTO7, https://www.thenewslens.com/article/95294, snippet only) [C]; FJR1300 ~2.23 m long [S]; width includes panniers | Livery graphics |
| tw-police-swat | 2.4 x 6.1 x 2.75 | NPA special unit bought a US wheeled armoured vehicle (https://news.pts.org.tw/article/482777) [C, no model named]; BearCat-type proportions on a heavy pickup chassis [G] | Colour (dark navy), Taichung-specific vehicle unknown |

## Sanitation (臺灣環保)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-garbage-truck | 2.28 x 7.0 x 2.95 | Taichung runs 500+ GPS-tracked garbage trucks (Taichung EPA ethics award PDF, https://www.ethics.taichung.gov.tw/) [C]; rear-loading compactor on a medium cab-over [G] | Yellow body and green/white stripe are not confirmed for Taichung |
| tw-recycling-truck | 2.2 x 6.5 x 2.7 | Flatbed with a high mesh cage and sorted loads [G] | No source found; cab colour copied from the garbage truck |

## Utility (臺灣公用事業)

Taipower vehicles must show the company logo/name and district office; real Taipower
trucks are described as yellow in news reports (TVBS https://cars.tvbs.com.tw/life/338009 ;
LTN https://news.ltn.com.tw/amp/news/society/breakingnews/5414358) [C for yellow being
typical, not an official colour standard]. Logos and text are deliberately omitted.

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-taipower-bucket-truck | 2.28 x 7.5 x 3.25 | Insulated aerial device on a 7-11 t chassis, boom folded forward, bucket over the cab [G] | Blue stripe, white boom, toolbox layout |
| tw-taipower-service-truck | 1.88 x 5.5 x 2.3 | 3.5 t crew-cab light truck, amber bar, side lockers, ladder rack, cable drum [G] | All details |
| tw-taipower-crane | 2.4 x 8.5 x 3.2 | Loader crane behind the cab, flatbed carrying concrete poles [G] | No source found |
| tw-taipower-generator | 2.48 x 9.0 x 3.55 | Truck with an enclosed genset box, roof radiator fans and exhausts [G] | No source found; white box colour is a guess |
| tw-water-service-truck | 1.88 x 5.5 x 2.3 | White with Taiwan Water blue, light crew-cab truck with pipes [G] | No livery source found |
| tw-water-tanker | 2.4 x 8.0 x 2.95 | Water trucks are dispatched on request (MOEA consumer page https://www.moea.gov.tw/mns/cnc/content/ContentMenu.aspx?menu_id=10501) [C]; polished stainless elliptical tank, roof walkway and manholes [G] | Tank finish and size |

## Public works and flood response (臺灣工程防汛)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-mobile-pump | 1.8 x 4.2 x 2.05 | 12-inch class mobile pumps are the large class for flood response (Kaohsiung WRB PDFs https://wrb.kcg.gov.tw/FileDownLoad/FileUpload/20191119193246952802.pdf) [C]; Taichung expands mobile pump capacity (https://eoc.taichung.gov.tw/) [C]; single-axle trailer with canopy, drawbar, hose coils [G] | Dimensions and orange colour |
| tw-excavator | 2.8 x 9.43 x 3.04 | Komatsu PC200-8: transport length 9.425-9.495 m, width 2.80 m, cab height 3.04 m (https://komatsu.com.au/equipment/excavators/13t-to-80t/pc200-lc-8m0 , https://www.ritchiespecs.com/model/komatsu-pc200-8-hydraulic-excavator) [S] | Construction-yellow colour (generic, no brand trade dress copied); boom pose |
| tw-skid-loader | 1.88 x 3.47 x 2.07 | Bobcat S650: 3.474 m with bucket, 1.88 m over bucket, 2.065 m high (https://www.bobcat.com/loaders/skid-steer-loaders/models/s650/features) [S] | Generic yellow colour instead of the brand's scheme |
| tw-dump-truck | 2.48 x 8.5 x 2.96 | 3-axle 6x4 tipper, about 8.5 x 2.49 x 3.0 m, white cab, yellow reflective outline [G] | Body colour (rust red) |
| tw-mobile-crane | 2.62 x 11.35 x 3.4 | Tadano GR-250N: 11.53 x 2.62 x 3.475 m, wheelbase 3.88 m (https://www.tadano.co.jp/products/upload/docs/GR250N3_1308.pdf) [S]; white with a blue stripe [G] | Exact cab and boom shapes; the boom-head length is shortened slightly |

## Transport and medical (臺灣交通醫療)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-city-bus | 2.5 x 12.0 x 3.3 | Taichung electric buses: white base with green lightning graphics front and rear (CTEE https://www.ctee.com.tw/news/20250406700553-431401) [C]; 293 e-buses by Aug 2025 (https://www.rdec.taichung.gov.tw/) [C]; 12 m low floor, roof AC forward, battery packs behind [G] | Operator-specific liveries vary; the green roof-edge band is a simplification |
| tw-ambulance | 2.0 x 5.9 x 2.6 | Private/hospital ambulances must be white with red flashing lights (Taichung Health Bureau checklist, https://www.health.taichung.gov.tw/media/1404648/) [C]; high-roof van with red belt-line stripe [G] | Red cross and organisation name are required on real vehicles but deliberately not drawn (no emblems/text) |

## What is not modelled

- Logos, emblems (fire bureau, police, Taipower, Taiwan Water, red cross), agency names,
  phone numbers and any lettering.
- Exact manufacturer body shapes; every chassis is generic.
