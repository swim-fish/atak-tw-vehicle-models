# Model sources and assumptions

This file records what each generated model in `tools/vehicles.py` is based on. All
models are procedural low-poly geometry with textures painted by code (flat shapes
only). No photos, logos, emblems, agency names or text are used, with one exception
since catalog v9: the roof numbers "110" / "119" on police and fire models (see
"Roof numbers" below). Since catalog v12 four fire models are proportioned after
user-supplied reference photos (see "Taichung handover photos"); the photos are not
used as textures.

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
- Not found anywhere: roof ID numbers or white cab roofs on Taichung fire appliances.
  The "119" drawn since catalog v9 is an identification aid, not a documented marking
  (see "Roof numbers").

## Fire (臺灣消防)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-fire-pumper | 2.44 x 7.6 x 3.0 | Pumper class 7.0-7.8 m [G]; about 3 t of water (https://news.pts.org.tw/article/498002) [C]; red body [C]; Taichung hatched band and rear diagonals since v12 (see "Fire livery since catalog v12") [G]; 3 roller shutters per side, roof ladder + suction hoses + tread deck, rear chevrons [G, typical Taiwan practice] | Exact Taichung chassis and length; band height; roof layout |
| tw-fire-tanker | 2.55 x 9.525 x 3.38 (catalog v12; was 2.48 x 10.0 x 3.3) | Tanker = tank over 10,000 L (regulation) [C]; Taichung accepted 6 tankers in Oct 2025 [C]; rebuilt in v12 from the handover photos (see "Taichung handover photos" below) [C for the points listed there] | Roof layout seen from above (walkway, manholes), interior tank, exact shutter widths, rear face |
| tw-fire-mini-pumper | 1.98 x 5.8 x 2.6 | Narrow-lane mini pumpers donated to Taichung, 2025 (https://www.taichung.gov.tw/8868/8872/9962/3202826) [C]; light-truck chassis 5.5-6.2 m [G]; Taichung hatched livery since v12 [G] | Chassis, roof layout, band height |
| tw-fire-ladder | 2.5 x 12.5 x 4.0 (catalog v12; was 2.48 x 10.5 x 3.3, a 32 m ladder) | Taichung fleet has 32 m and 50 m ladders (https://news.pts.org.tw/article/697819) [C]; rebuilt in v12 as the 70 m telescopic aerial from the handover photos (see "Taichung handover photos" below) [C for the points listed there] | Boom section lengths and the cage size and position; outrigger positions; deck equipment; the model name stays 雲梯消防車 although Taichung also runs 32 m / 50 m ladders |
| tw-fire-aerial-platform | 2.52 x 11.8 x 3.85 | Regulation includes 屈折升降臺 [C]; Bronto F-RLX class (~11.5-12 m, 3.8-4.0 m high), booms folded forward with basket at the cab end [G]; Taichung hatched livery since v12, band lowered to fit the low deck body [G] | Boom colour (white), basket size |
| tw-fire-foam | 2.49 x 8.54 x 3.41 (catalog v12; was 2.48 x 8.6 x 3.35) | 6 chemical trucks delivered to Taichung Oct 2025 (https://n.yam.com/Article/20251028574674) [C]; pump + water tank + foam tank + foam generator required [C]; rebuilt in v12 from the handover photos (see "Taichung handover photos" below) [C for the points listed there] | Yellow foam-tank hatch ring is an invented roof cue; hatch positions and the roof ladder side [G] |
| tw-fire-rescue | 2.48 x 8.5 x 3.45 | Generator, floodlights and rescue tools required [C]; box body with full-height shutters, roof deck, light mast, small crane [G]; Taichung hatched livery since v12 [G] | Everything on the roof |
| tw-fire-ambulance | 1.90 x 5.3 x 2.3 | Taichung used VW T5 ambulances (2014) [C]; Battenburg red / fluorescent-yellow checks since April 2023 (Taichung RDEC 721th slides https://www.rdec.taichung.gov.tw/media/1428458/ ; https://cars.tvbs.com.tw/car-news/34187) [C]; red roof light bar [C, red legally required] | Medium-van proportions (T6.1 class), high roof, AC unit position; no cross / star-of-life emblem drawn on purpose |
| tw-fire-command | 1.86 x 5.3 x 1.95 | Command vehicles must be red with fixed flashing lights [C]; double-cab pickup (Hilux class) [G]; Taichung hatched band along the doors and bed since v12, no rear diagonal (bed side too low) [G] | Model choice (could be an SUV); open bed contents; whether command cars carry the band |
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
| tw-highway-police-car | 1.90 x 5.06 x 1.52 | National Highway Police Bureau patrol saloons are BMW 520i: a 2021 batch (https://cars.tvbs.com.tw/car-news/16265) and 34 G60 520i in 2024 for the 9 brigades (https://cars.tvbs.com.tw/life/214497) [C]; white body with red diagonal warning stripes, nicknamed 紅斑馬, red/blue roof lights plus a lift-up LED sign (same 16265 article; https://cars.tvbs.com.tw/car-news/13239) [C]; G60 520i 5.06 x 1.90 x 1.515, wheelbase 2.995 [S] | Where the stripes sit: drawn on bonnet, boot and lower sides with red roof edges and shoulders so the top-down icon shows the livery [G]; red "110" (blue on city cars); lift-up LED sign not modelled |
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

## Second batch (catalog v5)

Research date: 2026-11-15. Fewer Taichung-specific sources were found for these
vehicles than for the first batch, so most details are **[G]**. Unless stated, truck
cabs, chassis, stripes and rear markings follow the first-batch conventions above.

### Fire (臺灣消防), additions

The fire-vehicle regulation (直轄市縣市消防車輛裝備及其人力配置標準 annex 2, 2025
amendment, https://www.rootlaw.com.tw/Attach/L-Doc/A040040130000300-1150728-3000-002.pdf ;
2024 text https://www.laws.taipei.gov.tw/lawatt/Law/A040040130000300-20240328-3000-002.pdf)
defines a lighting unit as a vehicle for scene lighting with a generator (independent or
engine-driven) and high-power floodlights on a roof-mounted extending mast [C]. A
Taiwanese equipment truck with a pneumatic telescopic light tower of 5 m+ and a 13 kVA
generator is described at https://www.kingautos.net/308594 [C].

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-fire-hazmat | 2.48 x 8.8 x 3.75 | Red body and fixed flashing lights required for all fire vehicles [C]; Taichung hazmat training on chemical tank incidents (https://rdnet.taichung.gov.tw/media/519503/001.pdf) [C, no vehicle described]; box body with full-height shutters on a medium crew-cab chassis [G]; Taichung hatched livery since v12 (replaces the white / yellow waist stripes) [G] | No Taichung hazmat truck found. Roof layout (yellow/black hazard band behind the cab, yellow decon tent pack, spare air cylinders, roll-out awnings on both edges, detector mast) is invented to separate it from `tw-fire-rescue` from above |
| tw-fire-support | 2.35 x 7.64 x 2.98 (catalog v12) | 後勤照護車, logistics / crew rehab unit, from the handover photos (see "Taichung handover photos" below) [C for the points listed there] | Wheelbase and the rear view; the awning is modelled retracted (photo shows it deployed) |
| tw-fire-lighting | 2.44 x 7.8 x 3.28 | Regulation: generator + floodlights on a roof extending mast [C]; telescopic light tower example [C] | Lamp array of 2 x 4 floodlights resting over the cab, mast stowed forward, generator grille at the rear: typical practice, layout not confirmed; Taichung hatched livery since v12, rear diagonals over the generator louvres [G] |

### Police (臺灣警察), additions

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-police-bus | 2.5 x 11.0 x 3.43 | Police blue/white livery (see Police notes) [C]; Changhua police bought a medium bus in 2025 (https://cars.tvbs.com.tw/tech/336151) [C, no details]; Wikimedia category "Police buses in Taiwan" exists (https://download.osmand.net/wiki/Category:Police_buses_in_Taiwan) [C, images not checked] | 11 m coach size, blue front/rear caps on the roof, blue skirt, window grilles, roof light bar: all [G] |
| tw-tow-truck | 1.86 x 5.3 x 2.26 (catalog v9; was 1.94 x 6.9 x 2.35) | Taichung tows about 21,800 illegally parked vehicles a year; towing is contracted by the Transportation Bureau with police on board (Taichung council report https://www.rdec.taichung.gov.tw/media/1311464/ ; Taichung traffic yearbook https://www.traffic.taichung.gov.tw/df_ufiles/f/113年臺中市政府交通局統計年報.pdf) [C]. Rebuilt smaller in v9 at the owner's request: Taipei City Police bought car tow trucks for the traffic police brigade on an ISUZU chassis (5,193 cc, i.e. the Elf / N-series light truck) with a US-made integrated hydraulic wheel-lift that folds up hydraulically to shorten the vehicle (Taipei City Government 106 subsidy document, https://www-ws.gov.taipei/001/Upload/467/relfile/18985/24544/e2d3750c-2242-467b-b554-04f5acf6f1a1.pdf, read as a search summary) [C for chassis class and lift type] | Overall length 5.3 m and Elf standard-cab width 1.86 m [G from the chassis class]; short deck with side lockers, wheel-lift shown folded up; police white / blue livery and red/blue roof bar like the other police models [G]; "110" on the cab roof (see Roof numbers) |

### Sanitation (臺灣環保), additions

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-street-sweeper | 2.4 x 7.4 x 3.0 (3.36 over brooms) | Truck-mounted sweeper: cab-over chassis, water tank, hopper with suction fan, two gutter brooms between the axles [G] | No Taichung source found; brooms are drawn about 0.45 m outside the body so they read from above (real brooms reach roughly 0.3-0.5 m out); white with orange stripe, rear arrow board [G] |
| tw-grab-truck | 2.4 x 7.6 x 2.95 | Bulky waste (sofas, beds, furniture, branches) is collected by appointment (news snippets in a search for Taichung bulky-waste collection; Taichung waste overview https://www.dbas.taichung.gov.tw/media/592882/) [C for the service, not the vehicle] | Knuckle crane behind the cab with orange boom and closed five-tine grab resting in a tall green tub bed, yellow cab copied from the garbage truck [G] |

### Transport (臺灣交通醫療), addition

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-rehab-bus | 1.9 x 5.51 x 2.54 | Taichung Social Affairs Bureau spec for donated small 復康巴士: air-conditioned van, wheelchair lift, overall height at least 1,900 mm, room for two or more wheelchairs, wheelchair door at least 750 mm wide and 1,300 mm high, flat-roof or high-roof versions (https://www.society.taichung.gov.tw/media/1433846/ , https://www.society.taichung.gov.tw/media/1240869/) [C] | High-roof van of the Hiace / Crafter class (5.35 m body + 0.16 m folded lift) [G]; green/orange side band stands in for the city decals (not drawn) [G]; lift platform shown folded outside the rear doors [G] |

## Coast Guard (臺灣海巡)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-coast-guard-boat | 5.0 x 21.0, 6.72 high (1.1 m draft + 5.62 m above the waterline) | 35-ton class patrol craft: about 21 m long, 5 m beam, 1.5 m maximum draft, FRP or steel, 45 kn (figures from a CGA vessel-programme industry briefing PDF on www.cga.gov.tw, read as a search snippet, so the exact file is not pinned down; 35-ton boat deliveries: https://www.storm.mg/article/2031241) [C, pre-tender figures]; hull side lettering ("TAIWAN", "R.O.C. COAST GUARD") exists but is not drawn (https://news.pts.org.tw/article/513475) [C] | White hull with **blue and orange diagonal bands** drawn as plain colour bands is from the task brief and general appearance, not confirmed by a fetched source; dark-red antifouling, grey deck, wheelhouse/mast/radar layout, water cannon and stowed RIB [G]. Y = 0 is the waterline (listed in `WATERLINE`) |

## Unmanned (臺灣無人載具)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-drone-multirotor | 1.18 x 1.18 x 0.40 | Fire bureaus deploy drones from command vehicles (https://udn.com/news/story/7240/9274628) [C]; size of an enterprise quadcopter of the ~0.9 m wheelbase class with ~21-inch props (span 1.18 m, 0.4 m high) [S, from general knowledge of the class, no single make modelled] | Colours: dark body, opaque light-grey rotor discs, orange rim on the front pair to show the heading [G] |

## Command (臺灣通訊指揮)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-mobile-cell-site | 2.44 x 8.6 x 3.51 | Operators send cell-on-wheels trucks to disaster areas (16 trucks after typhoon Danas, July 2025, 6 with LEO satellite links; NCC noted that limited mast height reduces coverage: news results for that event, e.g. https://ec.ltn.com.tw/article/breakingnews/5109162 , https://money.udn.com/money/story/5612/8887212) [C, via search snippets] | Medium truck with box body, telescopic mast stowed forward, three sector panels over the cab, stowed satellite dish, microwave dish, levelling jacks; white with a generic blue stripe (no operator livery) [G] |
| tw-mobile-command | 2.5 x 10.5 x 3.62 | Taiwanese fire units convert vehicles into forward command posts (https://news.pts.org.tw/article/453784) and use information command vehicles with drones (https://udn.com/news/story/7240/9274628) [C] | Coach body, roof satellite dish, camera mast, awning, red/blue light bar, navy skirt with lime reflective stripe: agency-neutral [G] |

## Site (臺灣現場設施)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-command-tent | 3.2 x 6.8 x 2.85 | 3 x 6 m frame tent with ridge roof [G]; the 0.6 m entrance canopy at the front (-Z) marks the heading from above | Colours (blue roof, white walls), window and door positions [G] |
| tw-stationary-pump | 1.7 x 4.93 x 1.75 | Large flood pumps are part of Taichung flood response (https://eoc.taichung.gov.tw/) [C]; skid-mounted diesel pump set with front suction elbow and strainer, red pump volute, discharge pipe running back over a green engine canopy [G] | Size and colours; drawn without wheels or drawbar so it differs from `tw-mobile-pump` |
| tw-road-barrier | 0.6 x 6.0 x 0.81 | Concrete Jersey barrier profile about 0.81 m high and 0.61 m base (general US practice, not a Taiwanese standard drawing) [G]; three 2 m segments laid along the heading so rotating the item orients the line | Yellow/black diagonal marking and white reflectors on the crest [G]; Taiwanese segment length not confirmed |

## Palette-icon recognisability (catalog v8)

ATAK draws each palette thumbnail as a 200 px top-down view on a dark grey panel. Eleven
models looked alike or disappeared on that panel, so their roofs (and, where noted, the
matching side paint) were changed. **None of these roof markings is a documented
livery: all are design choices [G]** made for the icon, kept in each model's own side
livery colours and service colour family. No source was found for roof markings on
any of these vehicles. Overall dimensions are unchanged.

| Model | Change for recognisability |
|---|---|
| tw-ambulance | Red roof-edge stripes continuing the upper side stripe, a red band across the roof between the vent hatch and the air conditioner, red rear roof edge (no cross symbol) |
| tw-fire-ambulance | Red / fluorescent-yellow chequer over the whole patient-compartment roof, repeating the side Battenburg checks |
| tw-rehab-bus | Broad green band down the roof centre with orange edge lines (the green / orange side band), yellow-black hazard stripes on the rear roof edge and on the folded lift platform |
| tw-city-bus | Green roof edges widened (0.07 to 0.3 m), green front roof cap and a green diagonal wedge at the rear, continuing the side graphics |
| tw-police-bus | Roof painted police blue with a white centre stripe the full length (was white with blue end caps) |
| tw-mobile-command | Navy / fluorescent-yellow chequer bands across the roof front, middle and rear (side livery colours); satellite dish enlarged from 0.85 to 1.0 m radius on a navy plinth |
| tw-mobile-crane | Boom painted the livery blue on top and sides with lighter telescopic sections and red / white hazard chevrons at the boom head and heel; counterweight darker grey |
| tw-water-tanker | Water-blue bands round the tank at the baffle rings (top and sides), darker walkway, larger manholes with dark rims, amber handrails |
| tw-mobile-cell-site | Dark anti-slip deck inside a white rim, stowed mast thicker (0.17 to 0.22 m radius, same top height) and painted in red / white obstruction bands, yellow-black mast pivot, larger satellite dish (0.48 to 0.56 m) |
| tw-police-swat | Still dark navy, but with a slate-blue roof panel with a pale edge, pale roof rails, a pale armour ledge along both sides, a pale rim on the bonnet and turret ring, so it separates from the dark panel |
| tw-command-tent | Blue / white canopy-fabric panels from ridge to eave (matching blue / white side valance), the two slopes in different tones so the ridge reads, darker ridge cap, striped entrance canopy |

## Roof numbers 110 / 119 (catalog v9)

At the owner's request the police models carry "110" and the fire models "119" (the
national police and fire / ambulance emergency numbers) on the top surface, as an
identification aid in the top-down palette icon and the 2D map. The digits are the
project's own block glyphs built from rectangles and one slanted flag in
`tools/vehicles.py` (`roof_number`); no font file is used. They are painted on the plan
drawing only (no geometry). **They are not claimed to match any agency's actual roof
markings [G]**; no source for roof numbers on Taiwanese police or fire vehicles was
found. Placement is chosen per model for the largest free top surface: cab or car roof
in most cases; the rear deck on the aerial platform (booms cover the cab), red digits on
the white boom of the ladder (since v12 the boom covers almost the whole deck), the box
roof of the support unit, a
dark panel over the generator grille on the lighting unit, the bonnet of the fire
command pickup, a white panel on the fire-ambulance roof, the boat floor, the scooter
top-box lid, the motorcycle seat, and a blue panel across the police-bus centre stripe.
No other text is drawn, and models outside the police and fire categories carry none.

## Third batch (catalog v9)

Research date: 2026-11-15 (web search). Unless stated otherwise every detail is [G].
No text, company names or logos are drawn; hazard symbols are blank shapes.

### Civilian (臺灣民用車輛)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-civilian-tow-truck | 1.94 x 6.9 x 2.35 | The former `tw-tow-truck` geometry unchanged (light-truck wrecker with boom and wheel-lift); private tow trucks in Taiwan are usually yellow (owner); Freeway Bureau contract recovery trucks have yellow bodies (TVBS report, https://cars.tvbs.com.tw/life/16487 , search summary) [C for yellow being used] | Yellow cab, body and lockers, dark deck, dark boom tower, black / yellow hazard-striped boom, red / white striped wheel-lift bar, amber light bar [G] |
| tw-taxi | 1.78 x 4.63 x 1.47 (1.62 with the roof box) | Taiwan taxis are yellow saloons (general knowledge); Toyota Corolla Altis class, about 4.63 x 1.78 x 1.46 [S, class figure, no make modelled] | Plain white roof light box with a dark rim; "TAXI" on the roof behind it is an identification aid, not a documented marking; exact yellow shade [G] |

### Freeway (臺灣高公局)

The Freeway Bureau's patrol and work-zone protection vehicles were not documented by a
fetched source. Reports confirm that crash-cushion (緩撞) trucks guard freeway work zones
and incidents, are often contracted, and are also hired by the police since 2019 (TVBS
https://cars.tvbs.com.tw/life/193223 , https://cars.tvbs.com.tw/hot-topic/16487) [C for
use, not for vehicle type or colour].

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-freeway-patrol | 1.86 x 5.33 x 1.92 | Double-cab pickup (Hilux / Ranger class) [G]; amber light bar, arrow board folded flat on a rack over the bed so the arrow reads from above [G] | Vehicle type and yellow body (owner's description: yellow or orange/yellow) [G]; arrow drawn as a plain shape |
| tw-freeway-tma | 1.98 x 8.3 x 2.33 | Light cab-over truck (Canter / Elf class, 6.15 m) with an arrow board on posts and a truck-mounted attenuator deployed behind (+2.15 m) [G] | Board shown lowered flat so the arrow reads from above; black / yellow chevrons on the cushion top and rear; yellow cab [G] |

### Construction (臺灣營建)

Regulation for gravel / earth tippers (rigid N3 and semi-trailers): the cargo box outer
frame must be painted the regulated yellow (paint-industry colour card No. 1-19), a load
meter is required, and the tail gate may not exceed the side height by more than 20 cm
(Taipei law attachment, https://www.laws.taipei.gov.tw/lawatt/Law/A040110050009300-20240105-14000-017.pdf ,
search summary) [C].

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-concrete-mixer | 2.49 x 8.4 x 3.55 | 3-axle (6x4) ready-mix truck with an inclined ~6 m3 drum, rear hopper and chute [G, general practice] | Generic livery: white cab, light-grey drum with orange spiral bands (no company colours) [G] |
| tw-gravel-truck | 2.49 x 14.4 x 3.45 | Built as the **semi-trailer type**: 6x4 tractor with a two-axle high-sided tipping semi-trailer; the regulation above covers both rigid tippers and semi-trailers [C], the rigid tipper already exists as `tw-dump-truck` | Which type is more common was not established [G]; green tractor, gravel load, tarp bows, rolled tarp [G]; yellow box frame approximates the regulated colour |

### Freight (臺灣貨運)

| Model | Body W x L x H (m) | Based on | Still a guess |
|---|---|---|---|
| tw-tractor-trailer | 2.49 x 16.3 x 3.99 | 6x4 tractor with a skeletal chassis carrying a 40 ft ISO container (12.19 x 2.44 x 2.59) [S, ISO 668 dimensions] | Teal container, white tractor, corrugation lines and corner castings drawn plain; no shipping-line marks [G] |
| tw-box-truck | 2.3 x 6.9 x 3.2 | 3.5-7 t cab-over (Elf / Canter / Hino 300 class) with an aluminium dry box, roof ribs and roll-up rear door [G] | Box width 2.3 m and height 3.2 m [G] |
| tw-forklift | 1.2 x 3.7 x 2.15 | 2.5-3 t counterbalance forklift (about 2.6 m to the fork face, 1.07 m forks, 1.15-1.2 m wide, guard height about 2.1 m) [G, typical class figures] | Yellow body, black mast and guard; forks grey for contrast on the dark panel [G] |
| tw-fuel-tanker | 2.49 x 13.6 x 3.3 | Built as the **semi-trailer type**: 6x4 tractor and a three-axle tank semi-trailer with an elliptical-section tank (rigid 3-axle tankers are also common for city deliveries; not established which dominates) [G] | White tank with green band, green tractor, top walkway and four manholes; orange plate and red diamond placards drawn blank [G] |

## Taichung handover photos (catalog v12)

Basis: user-supplied photos of Taichung City Fire Bureau vehicles shown at a 2025
handover event (signboard dimensions). Each vehicle stood next to a signboard giving its
length, height and width; those figures are used as overall dimensions and take
precedence over the earlier estimates. The photos are not copied into the repository and
nothing is traced from them; the models are still procedural approximations. Widths are
body widths (the build reports about 0.2 m more where mirrors stick out). Heights are to
the top of the roof gear (monitor, boom cage, roof lamps).

Seen in the photos and used **[C]**:

- **Livery shared by the new deliveries:** red body and cab; a band of yellow-green
  reflective diagonal hatching on red along the lower-middle body that continues onto the
  cab door; a long recessed panel with the white name 臺中市政府消防局 along the upper body
  (drawn as a dark-red panel with eight plain white block marks, no font); no white
  waist stripe (removed from the three rebuilt models).
- **tw-fire-tanker** (水庫消防車, 952.5 x 255 x 338 cm): MAN TGS-type high tilt cab with a
  black grille and bumper block, three axles (front + rear tandem), box body with a front
  and a rear roller-shutter column, two yellow-green diagonals on the rear upper corner,
  red roof monitor on a frame of floodlights, light bar on the cab.
- **tw-fire-foam** (化學消防車, 854 x 249 x 341 cm): Isuzu FVR-type single cab with a
  grey bar grille, two axles, four full-height red roller shutters per side, hatched band
  across the shutters and the cab door, double diagonal on the rear upper corner, roof
  ladder and rails, red roof monitor at the front of the body.
- **tw-fire-ladder** (70公尺雲梯消防車, 1250 x 250 x 400 cm): Scania day cab (two seats),
  four axles (two steered front axles, rear tandem), white telescopic boom lying forward
  over the cab with the platform cage at the tip, red turntable over the rear axles, red
  outrigger beams with red / white diagonal warning stripes, white lower cab, white
  wheel-arch trims and a white panel between the front axles, thin yellow line along the
  body top edge.
- **tw-fire-support** (後勤照護車, 764 x 235 x 298 cm): Isuzu Elf-type cab narrower and
  lower than the box, red box body with two broad yellow-green diagonals at the rear,
  hatched band along the lower box and the cab door, gold emblem on the front of the box
  side (drawn as a plain gold disc), serving hatch and side door, awning case on the top
  edge, small floodlights on the box roof, light bar on the cab.

Still guesses **[G]**: everything seen only from above (roof walkways, hatches, ladder
side, roof seams), rear faces (chevrons and tail lights follow the older models), the
lettering (block marks only), exact shutter, locker and door positions, axle positions
read off oblique photos, the cage size and boom section steps of the aerial, the
position of the 119 roof number (on the white boom of the aerial, on the box roof of the
support unit), and which side carries the awning (both side drawings are shared, so the
livery is mirrored on the right side).

### Fire livery since catalog v12

The hatched band and rear double diagonal seen on the photographed vehicles (same
user-supplied photos as above) are applied to every fire appliance in the `fire`
category for a consistent look: `tw-fire-pumper`, `tw-fire-mini-pumper`,
`tw-fire-aerial-platform`, `tw-fire-rescue`, `tw-fire-command`, `tw-fire-hazmat` and
`tw-fire-lighting` replace their white (and, on the hazmat unit, yellow) waist stripes
with the yellow-green (`#e2ef12`) hatched band on red at the equivalent lower-middle
height, carried onto the cab door, and two diagonals at the rear upper corner of the
body (over the rearmost shutter bay or, on the lighting unit, the generator louvres).
This is a generalisation **[G]**: none of these vehicle types appears in the photos. The
command pickup has a proportionately thinner band along the doors and bed and no rear
diagonal (the bed side is too low); the aerial platform's band sits lower on its low
deck body. `tw-fire-ambulance` (Battenburg checks) and `tw-rescue-boat` keep their own
liveries: ambulances and boats use different markings.

## Detail pass (catalog v13)

Catalog v13 rebuilds all 56 models with Blender 5.3.0 and adds painted detail and a few
wheel rings. No dimension, livery colour scheme, name or file changed; every addition
stays inside the earlier bounds (checked against catalog v12 for every model). All of
it is general vehicle practice drawn at map scale **[G]** unless noted:

- Wheels: lighter sidewall band, dished hub with a darker centre cap (the tractor
  units keep a plain hub to stay under 5000 triangles).
- Glass: darker tint band along the top edge, two reflection bands, dark rubber seal.
- Lamps: reflector highlight; rear red lamps become combination lamps with a white
  reversing section; amber indicators beside headlamps and side repeaters on cars,
  vans and pickups; fog lamps on cars and cab-over trucks.
- Number plates: plain white plates with a dark border, front and rear, with **no
  characters** (no registration is shown). Size and position are typical, not
  measured; Taiwanese plates differ by vehicle class and use coloured characters that
  are deliberately not drawn.
- Cab-over trucks: front bumper with plate, fog lamps and tow-hook recesses, chrome
  grille trim, recessed boarding step, door handles, mirror glass on the rear of the
  mirror heads.
- Cars, vans and pickups: grille trim and louvres, door handles, sill shading, fuel
  flap (cars), boot trim, wipers seen from above, side steps and bed rail caps
  (pickups).
- Roof light bars: lens highlights, dark centre divider, chrome end caps; the side face
  shows a framed lens instead of a flat colour.
- Roller shutters: highlight line on each slat, chrome lift bar and lock.
- Large body panels (`box_body`): subtle vertical two-tone (lighter top, darker
  bottom) on the side and rear faces.
- Heavy freight and construction (`tw-gravel-truck`, `tw-tractor-trailer`,
  `tw-box-truck`, `tw-fuel-tanker`, `tw-excavator` rear, `tw-mobile-cell-site`):
  segmented red / white retro-reflective conspicuity tape along the lower body and
  rear, amber side-marker lamps. Taiwan requires reflective markings on large
  vehicles; the red / white pattern and the positions are drawn after common practice
  **[G]**. Same for amber side markers on the box truck, cell site, buses and the TMA
  bed.
- Buses and the command post: grey bumpers with plates, wipers, rear reflectors, side
  markers, door glass; the city bus destination display shows a row of amber LED
  blocks (no text).
- Other: tractor fifth wheel and tank straps; container corner posts and door lock
  handles; excavator track idler, sprocket and roller hubs, side door, hand rail,
  hydraulic hoses and counterweight band; skid-loader tail lamps and tow point;
  two-wheeler exhausts and plates; armoured-vehicle hinges, grab bars and plate;
  coast guard boat navigation lights (red left / green right, plan only), life-raft
  canisters, deck rails, portholes, life ring, rubbing strake and stern light; rescue
  boat paddles, tank cap and grab-line loops; drone arm LEDs; stationary-pump
  control panel with gauges and a stop button, lifting eyes.

Liveries are unchanged in scheme and colour: police blue / white, Taichung fire red with
the hatched band, Taipower yellow and blue, Taiwan Water white and blue, the green city
bus graphics and so on. No logos, fonts or lettering were added.

## What is not modelled

- Logos, emblems (fire bureau, police, Taipower, Taiwan Water, red cross), agency names,
  telephone numbers other than the roof numbers 110 / 119, and any other lettering.
  Since catalog v12 the four Taichung models carry plain stand-ins: white block marks in
  the lettering panels and a gold disc for the emblem on `tw-fire-support`.
- Exact manufacturer body shapes; every chassis is generic.
