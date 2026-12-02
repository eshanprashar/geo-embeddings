# Concepts: questions and answers

Plain-language answers to the "why did we do X?" and "what does Y measure?" questions behind the poster and talk. Terms are defined in [`glossary.md`](glossary.md); the binding rules are in the [decision records](decisions/). This file explains them and links back. It grows with each round of the pre-poster walkthrough (#108).

**Contents**

1. [The frame: where, when, what, how](#1-the-frame-where-when-what-how)
2. [The tile grid](#2-the-tile-grid)
3. [Ring, box and controls](#3-ring-box-and-controls)
4. [How each product reaches a tile](#4-how-each-product-reaches-a-tile)
5. [The three models](#5-the-three-models)
6. [Metrics](#6-metrics)
7. [Decision 018: the expectation and its weaknesses](#7-decision-018-the-expectation-and-its-weaknesses)
8. [Timing: what "pre" and "post" mean](#8-timing-what-pre-and-post-mean)
9. [Experiments at a glance](#9-experiments-at-a-glance)
10. [Open questions](#10-open-questions)
11. [Still to come](#11-still-to-come)

---

## 1. The frame: where, when, what, how

**Why do the three products give different answers about the same fire?**
Each one reads the surface differently along four dimensions, and is scored against a label (dNBR) that makes its own choices on the same four:

| Dimension | Question | Example of a difference |
|---|---|---|
| Where | Which ground does one value describe? | A 10 m pixel with ~1 km of learned context (AlphaEarth) vs a 10 m pixel with none (TESSERA) vs an 80 m patch inside a 2.56 km chip (Clay) |
| When | Which dates does "pre" and "post" mean? | A calendar-year embedding vs one chosen image |
| What | Which sensors? | Optical + radar + Landsat (AlphaEarth) vs Sentinel-2 + Sentinel-1 (TESSERA) vs one Sentinel-2 scene (Clay) |
| How | Which model and training objective? | Reconstruction vs Barlow Twins vs masked autoencoding (section 5) |

MTBS dNBR is a 30 m Landsat-based index from one chosen pre-fire and one post-fire scene. Sections 2–4 cover *where*, section 8 *when*.

---

## 2. The tile grid

![Albers tilt, centre-in assignment, box vs ring](../assets/concepts/grid_and_tilt.png)

**What is the unit of comparison?**
A 480 m × 480 m tile (decision [001](decisions/001-canonical-grid.md)). Every product and every label is reduced to one value per tile, so all comparisons are tile against tile. Tile IDs (`a480_{ix}_{iy}`) come from one lattice that covers the whole US, so the same ID means the same ground in every file.

**Why 480 m?**
It is exactly 16 × 16 MTBS pixels (30 m). 500 m would split MTBS pixels (16.67 per side). 480 m also nests: it divides into 240, 120, 60 and 30 m tiles exactly, which the 240 m comparison (018) relies on.

**Why build the grid in Albers (EPSG:5070) rather than UTM?**
MTBS, our reference label, is stored in Albers. Putting the tile corners on MTBS's own pixel edges (corners at 15 + 480·k m) makes every label exact: each tile holds exactly 256 MTBS pixels, nothing resampled. The embeddings are averaged into the tiles instead. Albers is also one map for the whole lower 48, so tile IDs are stable across fires. A UTM grid would change zone between fires.

**What is UTM, and why are the products stored in it?**
UTM splits the globe into 60 north–south zones, each 6° of longitude wide; the lower 48 span zones 10–19. Each zone is its own flat map, with its own x/y coordinates, distorted very little inside the zone. That is why satellite archives are stored per zone: Sentinel-2 and Landsat scenes, AlphaEarth and TESSERA all store their pixels as square 10 m (or 30 m) grids in the local UTM zone. Our fires: Camp, Dixie and Schneider Springs are in zone 10, Creek 11, Marshall, Hermits Peak and Cameron Peak 13; Moose straddles 11 and 12 at 114°W.

**What is "the tilt"?**
On the Albers map, "up" points to true north only along its central meridian, 96°W (eastern Kansas). Elsewhere the meridians fan out, so true north leans by roughly 0.6° for every degree of longitude away from 96°W: about 14–15° in California and Washington, 11° at Moose, 5.5–6° in Colorado and New Mexico. A UTM grid's "up" is close to true north in its own zone. So a UTM pixel grid sits at an angle to the Albers tiles: 16.3° at Camp and Dixie, 5.4° at Marshall.

**How do 10 m UTM pixels get into a 480 m Albers tile?**
By the pixel's centre (*centre-in*): a pixel belongs to the tile its centre falls in. We move pixel *centres* to Albers, never the pixel values (no resampling). Earth Engine does the same test the other way round: it moves each tile outline into UTM and counts the pixel centres inside it. The result is identical.

| Product | Native unit | Expected per full 480 m tile | Observed |
|---|---|---|---|
| MTBS | 30 m pixel (Albers) | 256 | exactly 256 |
| AlphaEarth | 10 m pixel (UTM) | 2,304 | 2,297–2,309 |
| Clay | 80 m patch (UTM) | 36 | 33–38 |

**What is the "wobble"?**
The tile-to-tile variation in how many pixels a tile holds. Because the pixels are tilted, pixels on the tile's edge are sometimes in, sometimes out. The share of pixels on the edge grows with pixel size: about 8% at 10 m (188 of 2,304), about a quarter at 30 m (60 of 256). That is why the exact fit goes to the 30 m labels and the averaging to the 10 m embeddings.

**Why does a 240 m tile hold 7–10 Clay patches, not exactly 9?**
Clay's 80 m patches are 9 per 240 m tile on paper (3 × 3), but they sit on a tilted UTM lattice. With only ~9 units per tile, gaining or losing one edge patch is a large share. At 10 m (AlphaEarth, TESSERA) the same effect is under 1% (573–576 of 576). See 018.

---

## 3. Ring, box and controls

![The ring, and the rectangle each product's fetch uses (Camp)](../assets/concepts/ring_and_fetch.png)

**What is the ring?**
Every lattice tile within 2 km of the MTBS perimeter, inside tiles included (001). The grid code measures each nearby tile's distance to the perimeter and keeps it if that distance is ≤ 2 km. No rectangle is ever drawn. Every result file has one row per ring tile.

**What is a buffer? A band?**
A *buffer* is all ground within a set distance of a shape; the ring is the perimeter buffered by 2 km. A *band* is the ground between two distances from the perimeter, like a running track around the fire: "the 480 m–2 km band".

**Why a ring and not a bounding box?**
The original plan (the issue for 001) tiled the rectangle around the buffered fire. It was rejected on 14 Nov. Both designs include the same 2 km; the difference is shape. A rectangle around an irregular or diagonal fire adds corners far from the fire (*shape cost*). Our old box was also drawn in UTM, so covering it with upright Albers tiles needs a still larger rectangle (*tilt cost*):

| Tiles | Camp | Dixie | Marshall |
|---|---|---|---|
| Ring | 4,398 | 24,700 | 471 |
| Upright Albers box around the buffered fire (shape cost) | 6,512 | 59,768 | 621 |
| Upright box around the old UTM box (shape + tilt cost) | 10,098 | 85,785 | 725 |

Reasons it was rejected:

1. The extra tiles are nearly all controls from a different landscape, far from the fire.
2. Shape and tilt inflate tile counts without adding anything useful.
3. More Earth Engine work; at the time ~6,450 box tiles lay outside the TESSERA data already downloaded.
4. A ring is defined by distance, so it is the same shape in any projection. A box depends on which projection's axes it is drawn along.

For scale: even a perfectly circular fire's box has 4/π ≈ 1.27× the ring's tiles. Marshall (compact) is 1.32×, Camp 1.48×, Dixie (long and diagonal) 2.42×.

**Why are boxes so common elsewhere?**
Files and searches want rectangles: a raster is a rectangle, and a search area is fastest as one. That is also why rectangles survive in our pipeline (next answer). The set of tiles you *analyse* is a study-design choice, and the ring answers the right question: compared with similar ground next door.

**Where do rectangles still appear, and do they affect results?**
Only where a tool needs one, and never in which tiles get a value:

- **Earth Engine (AlphaEarth, NDVI):** the ring's *envelope* (the smallest upright Albers rectangle around it) is the search area: "which images touch here?". Pixels are then averaged only inside the tile outlines, so land in the envelope but outside the ring affects nothing.
- **Clay:** the exported image is a UTM rectangle around the ring plus a 2.56 km margin (48.64 × 43.52 km at Camp). Its empty corners cost export and GPU time, not accuracy.
- **TESSERA:** no rectangle; see section 4.
- `{fire}_bbox.geojson` (perimeter's UTM bounds + 2 km) is now used only by the README tile-grid figure.

**Which tiles are burned, and which are controls?**
Burned (extent): `burned_frac ≥ 0.5`. Clean control: entirely outside the perimeter (`frac_in_perimeter == 0`) and at least 480 m from it (`dist_to_perimeter_m >= 480`). Tiles in between are reported separately (001, [013](decisions/013-extent-metric-rules.md)).

**Why do clean controls start 480 m from the perimeter?**
The band just outside the perimeter can carry spot fires, scorch, suppression lines (bulldozer cuts, retardant) and error in where the perimeter was drawn. 480 m is one tile's width of ground between a control and the fire. About 20% of the ring tiles that are not burned tiles still lie partly inside the perimeter, which is why tiles between "burned" and "clean control" are reported separately.

**Why 2 km and not 1 km (or 5 km)?**
2 km was not tested: it is the buffer the original box used (`BBOX_BUFFER_KM = 2.0` in `constants.py`), kept when we switched to the ring. With controls starting at 480 m, a 1 km ring would leave a control band about one tile wide and keep only about a third of the controls (counted from the grid files):

| Clean controls | Camp | Creek | Dixie | Marshall | Hermits Peak |
|---|---|---|---|---|---|
| 1 km ring | 351 | 713 | 1,651 | 72 | 662 |
| 2 km ring (current) | 969 | 1,969 | 4,513 | 225 | 1,836 |

Fewer controls mean wider confidence intervals, and the remaining ones would sit where fire effects are most likely. A much wider ring brings back the box's problem: controls from a different landscape. Sensitivity to ring width is untested (section 10).

---

## 4. How each product reaches a tile

**What do we actually download?**

| Product | What we download | Where pixels are averaged into tiles |
|---|---|---|
| AlphaEarth, NDVI | Per-tile numbers (CSV via Drive): mean, std, min, max, `n_pixels` | Google's servers (Earth Engine) |
| TESSERA | Pixels: 32 × 32 chunks of the stored embedding arrays | Our laptop |
| Clay | Images (Sentinel-2 GeoTIFFs); our GPU VM turns them into patch embeddings | Our laptop, after the VM runs Clay |

**Earth Engine (AlphaEarth, NDVI).** Two steps: search (which images touch the envelope?), then compute (average the pixels inside each tile outline). The search takes a simple rectangle because testing a rectangle against thousands of image footprints is fast; testing the ring's jagged outline would be slow. Code: `src/data/export_a480.py`.

**TESSERA.** The embeddings are one large stored array per UTM zone, online, split into 32 × 32-pixel chunks; reading means downloading chunks. We read in *strips*: horizontal rows 2.56 km tall (256 pixels), each running only from the westernmost to the easternmost ring tile in that strip, rounded out to whole chunks (16 strips at Camp). That skips the empty corners, keeps memory small and lets downloads run in parallel. The strips look tilted on the Albers map because the array is in UTM. Inside a strip, only pixels whose centres fall in a ring tile are kept. Code: `src/data/extract_tessera_embeddings.py`. Moose spans two UTM zones, so it is read from both, each pixel from its own zone (#83).

**Clay.** We run the model ourselves, so we have to supply its input image and its context. AlphaEarth and TESSERA come precomputed: their teams ran their models with whatever context those need, and we only pick out pixels. Code: `src/data/export_s2_clay.py` (`frame()`), `src/data/clay_inference.py`, `src/data/ingest_clay.py`.

**Why does the Clay image extend 2.56 km beyond the ring?**
2.56 km is Clay's chip size (256 × 256 pixels at 10 m), the input size it was trained on. We slide chips every 640 m (64 pixels), so a tile at the ring's edge is seen by overlapping chips that reach about 2 km beyond the ring (inset in panel D above). With a smaller margin, those chips would hang off the image, and edge tiles would get fewer views and less context. (1.28 km is AlphaEarth's training frame, a different model.)

**Is Clay's overlapping-chip blending part of Clay?**
No, it is our choice (decision [010](decisions/010-clay-inference.md)). Clay was trained on single chips. To avoid seams where chips meet, we run chips every 64 pixels (up to 16 views per patch), drop each chip's outer ring of patches, and blend the views with Hann weights (heavier at the chip centre).

---

## 5. The three models

**What does each model see and learn?**

| | AlphaEarth | TESSERA v1.1 | Clay v1.5 |
|---|---|---|---|
| Product type | Precomputed annual embeddings (Google) | Precomputed annual embeddings | A model we run on images we choose |
| Inputs at inference | Sentinel-2 L1C, Landsat 8/9, Sentinel-1 GRD | Sentinel-2 + Sentinel-1, cloud-masked | One Sentinel-2 L2A scene, 10 bands |
| Used only as training targets | PALSAR, GLO-30, GEDI, ERA5-Land, GRACE, NLCD, Wikipedia, GBIF | — | — |
| One training example | A 1.28 km frame, ~103 dates (65 S2 / 17 S1 / 21 Landsat) | One pixel's year of dates | One 256-pixel chip (2.56 km); ~70M chips from S2, Landsat, S1, NAIP, LINZ, MODIS |
| What attends to what | 15 space–time blocks: attention across space, attention across time, 3 × 3 convolution | Tokens are dates; a 4-layer transformer per sensor branch, then GRU and MLP | Tokens are 8 × 8-pixel patches (80 m); ViT-L (dim 1024, depth 24, 16 heads) |
| Training objective | Reconstruct the inputs and targets (weight 1.0), plus uniformity (0.05), consistency (0.02), text alignment (0.001) | Barlow Twins: two random samples of 40 clear dates from the same pixel-year should embed the same; plus mix-up | Masked autoencoder (75% of patches hidden, L1 reconstruction) plus matching a DINOv2 teacher on the class token |
| Output | 64-dim on the unit sphere, per 10 m pixel | 128-dim (int8), per 10 m pixel | 1,024-dim per 80 m patch |
| Spatial context per value | ~1 km (learned across the frame); produced on 960 m tiles + 160 m buffers | None: each pixel on its own | The 2.56 km chip |

Notes: AlphaEarth applies no masking at its input. Clay's loss weights are 0.9 / 0.1 in the code; the docs say 95 / 5. We pass zeros for Clay's time and latitude/longitude inputs.

**What does TESSERA's training imply for a fire?**
Barlow Twins rewards embeddings that do not depend on *which* 40 dates were sampled from the year. A fire in the middle of the year makes the before and after dates differ, so the training pushes toward a value that blends both. Primary pairs avoid the fire year (E0) for the general reason that a calendar-year embedding mixes before and after; for TESSERA its objective likely adds to that (our reading, not tested) (decision [002](decisions/002-fire-year-condition.md)).

---

## 6. Metrics

**What is extent AUC?**
*Extent* asks where it burned (burned vs unburned); *severity* asks how badly (compared with dNBR). Extent AUC is the chance that a randomly picked burned tile scores higher than a randomly picked clean control. The score is the tile's pre-to-post cosine distance (training-free) or a model's prediction (trained). It is a win rate over burned–control pairs: with burned tiles at 0.4 and 0.2 and controls at 0.1, 0.3 and 0.5, the burned tile wins 3 of 6 pairs, so AUC = 0.50. 1.0 means every burned tile changed more than every control; 0.5 is a coin flip. Decision [013](decisions/013-extent-metric-rules.md).

**What are "change", "severity r" and the labels in the result tables?**

- **Change** (embedding products): the cosine distance between a tile's pre and post embedding, where each tile's embedding is the mean of its pixel (or patch) embeddings (decision [005](decisions/005-tile-pooling-stats.md)). 0 means no change in direction; larger means more change. Median at Camp: burned tiles 0.15–0.25, controls 0.02–0.03, depending on the product (009, 016).
- **Severity r**: Pearson correlation, across burned tiles (`inside_perimeter`), between that change and the tile's mean MTBS dNBR (decision [009](decisions/009-severity-metric-rules.md)). It asks: do tiles that burned more severely change more?
- **dNBR**: a continuous index, the drop in the Normalized Burn Ratio between MTBS's pre and post scene (NBR = (NIR − SWIR) / (NIR + SWIR)), usually scaled × 1000. Higher means more severe. Per tile we use the mean of its valid 30 m pixels (`dnbr_mean`).
- **MTBS classes** (`dnbr6`): dNBR binned into 1 unburned to low, 2 low, 3 moderate, 4 high, 5 increased greenness, 6 non-processing (cloud, shadow, missing data); 0 is outside the perimeter. The classes give `burned_frac` (share of pixels in 2–4) for extent; severity r uses continuous dNBR (decision [007](decisions/007-mtbs-label-rules.md)).
- **NDVI** is not in these tables. It is a separate baseline: ΔNDVI, the drop in summer Landsat NDVI ((NIR − red) / (NIR + red), −1 to 1, green vegetation roughly 0.3–0.9), scored the same way, and the comparison in the beyond-NDVI test (decision [011](decisions/011-beyond-ndvi-test.md)).

**Why AUC and not accuracy or F1?**
AUC needs no threshold for "burned", and it does not depend on the burned share, which is 23–70% across fires in the ring. Accuracy or F1 would partly measure how much ground surrounds the fire (001).

**Does adding more controls change AUC?**
Only if the new controls score differently from the existing ones. AUC is a win rate, so adding controls that change less than the burned tiles raises it, and adding controls that change more (farmland, logging, new housing) lowers it. Either way, a number driven by which controls we picked partly measures the control choice, not the embedding. Next-door controls are the fair test.

**Why are far-away controls less of a problem for a change score than for a single-year map?**
A single-year map asks "does this tile *look* burned?", so what the land is leaks into the score: a bare rock slope can look burned, a lush field obviously doesn't. Our change score compares each tile with its own past, so what the land is mostly cancels out (rock in 2018 is rock in 2019). A control distorts AUC only if it *changes* at a different rate from year to year. Smaller, not zero.

---

## 7. Decision 018: the expectation and its weaknesses

**What did 018 expect?**
Knezevic et al. (arXiv 2609.25731) note that each AlphaEarth pixel carries about 1 km of spatial context, while TESSERA is per pixel. So at a smaller tile (240 m instead of 480 m), AlphaEarth's change should blur across severity edges more than the others', and AlphaEarth should fall behind (decision [018](decisions/018-scale-240-comparison.md)).

**What are its weaknesses?**

1. **It grouped Clay with TESSERA.** Clay also has spatial context: each 80 m patch is computed inside a 2.56 km chip, more context than AlphaEarth's ~1 km. If context hurts at small tiles, Clay should be hurt too.
2. **480 m and 240 m are both inside ~1 km.** Going from 480 to 240 m does not cross AlphaEarth's context scale, so the blur may already be present at both sizes. The test may be too small a step to show the effect.

**What happened?**
The ranking holds at 240 m. No row agrees with the expected direction; the changes lean slightly toward AlphaEarth (|C| ≤ 0.028). One sign flips: AlphaEarth's beyond-NDVI Δr at Creek goes from −0.025 at 480 m to +0.004 at 240 m (both CIs exclude 0), so the poster's "no gain over ΔNDVI in California" for AlphaEarth needs "at 480 m". Results: `results/scale_240/headline.md`.

---

## 8. Timing: what "pre" and "post" mean

**Which dates does each source see?**
Camp as the example (primary pair 2018 → 2019; ignition 8 Nov 2018):

| Source | Unit of time | Pre | Post | Who chose the dates |
|---|---|---|---|---|
| MTBS dNBR (label) | Two Landsat scenes | 19 Jul 2018 | 22 Jul 2019 | MTBS analyst |
| Clay, recipe A (headline; "the summer pair") | One Sentinel-2 scene | 24 Jul 2018 | 24 Jul 2019 | Us: within ±30 days of the MTBS scene day, ≥ 95% of the ring clear (decision [003](decisions/003-clay-input.md)) |
| Same-scene S2 NBR/NDVI (`s2a`) | Clay's recipe A scenes | 24 Jul 2018 | 24 Jul 2019 | Us (decision [015](decisions/015-same-scene-s2-index-control.md)) |
| Landsat NDVI | Median of 1 Jun – 30 Sep | Summer 2018 | Summer 2019 | Us (decision [006](decisions/006-seasonal-window.md)) |
| AlphaEarth | Calendar-year embedding | All of 2018 | All of 2019 | Google: 1 Jan – 31 Dec |
| TESSERA | Calendar-year embedding | All of 2018 | All of 2019 | TESSERA team: the year's clear Sentinel-1/2 observations |
| Clay, recipe B (Camp only) | Median of 1 Jun – 30 Sep | Summer 2018 | Summer 2019 | Us (003) |
| Clay, event pair (Camp only) | One scene each side of the fire | 6 Nov 2018 | 31 Dec 2018 | Us (decision [016](decisions/016-event-timed-clay-pair.md)) |

```
              2018                                          2019
   Jan ...... Jun  Jul  Aug  Sep  Oct  Nov 8  Dec  |  Jan ...... Jun  Jul  Aug  Sep ...... Dec
AE, TESSERA [============= mostly pre-fire ===|burn]  [========== burned, recovering ==========]
MTBS                  ^19 Jul                     |                   ^22 Jul
Clay A, s2a            ^24 Jul                    |                    ^24 Jul
NDVI, Clay B     [Jun ----- Sep]                  |              [Jun ----- Sep]
Clay event                              ^6 Nov ^31 Dec
```

**Why is MTBS's post scene a year after the fire?**
At Camp, Creek, Dixie and Hermits Peak MTBS made an *extended assessment*: same-season scenes about a year apart, so the label includes trees that died in the months after the fire (delayed mortality). Same season before and after also means seasonal change cancels out. Marshall is the exception: an *initial assessment* from dormant-season March scenes (2019-03-10 → 2022-03-14). All our products see summer or the whole year there, a known mismatch and a poster caveat (006).

**What is the fire year (E0), and why do the primary pairs skip it?**
AlphaEarth and TESSERA summarise a calendar year, so the year of the fire mixes before and after. The share of the fire year after ignition (decision [002](decisions/002-fire-year-condition.md)):

| Fire | Ignition | Share of E0 after ignition | Primary pair |
|---|---|---|---|
| Camp | 8 Nov 2018 | 15% | 2018 → 2019 (uses E0 as pre) |
| Creek | 5 Sep 2020 | 32% | 2019 → 2021 |
| Dixie | 14 Jul 2021 | 47% | 2020 → 2022 |
| Marshall | 30 Dec 2021 | 0.5% | 2020 → 2022 |
| Hermits Peak | 6 Apr 2022 | 74% | 2021 → 2023 |

The primary pairs use the year before and the year after. Camp is the exception: its fire year is 85% pre-fire, so 2018 serves as "pre". Fire-year pairs are a sensitivity result (002). Knezevic et al. found TESSERA's E0 embedding separates burned from unburned best, so skipping E0 might have understated TESSERA. We tested two pairs that include it, E−1 → E0 and E0 → E+1, against the primary E−1 → E+1. Both *lower* TESSERA's severity r at Creek, Dixie and Hermits Peak, by 0.03–0.31 (all CIs below 0); at Dixie E−1 → E0 drops it from 0.878 to 0.567. Either way, one side of the pair is a blended year, so the pre and post look more alike, the same dilution as Camp's 2018 "pre". The primary pairs are, if anything, TESSERA's best case. This does not contradict Knezevic et al., who score a single E0 embedding on burned vs unburned, a different readout.

**Why keep the same season before and after?**
For the same reason the controls are next door: so that only the fire differs. A change score picks up *every* change between the two dates. If the dates are in different seasons, leaf-off, low sun, snow and shadows look like change too. Every primary pair compares the same season a year or two apart; the calendar-year embeddings are symmetric by construction (a whole year against a whole year).

**What happened when the dates matched the fire instead of the label? (016, Camp)**
The event-timed Clay pair (6 Nov → 31 Dec 2018) against the summer pair (24 Jul 2018 → 24 Jul 2019), same tiles:

| Metric | Summer pair | Event pair |
|---|---|---|
| Severity r vs dNBR | 0.926 | −0.145 |
| Extent AUC | 0.949 | 0.773 |
| Median change, controls | 0.016 | 0.056 |
| Median change, burned tiles | 0.246 | 0.232 |

Two different things went wrong:

- **Extent (AUC 0.949 → 0.773): the controls.** Burned tiles changed about as much in both pairs; the unburned controls changed 3.5× more, because 6 Nov to 31 Dec is a change of season (lower sun and longer shadows, leaf-off, wet ground, possibly snow on high ground). The gap between burned and controls, measured in units of how much the controls vary among themselves (robust spread, 1.4826 × MAD), shrank from 14.2 to 3.6, so more controls outscore burned tiles. A wider ring would not help: every tile goes through the same change of season.
- **Severity (r 0.926 → −0.145): the burned tiles' change stopped tracking dNBR.** Severity r is computed on burned tiles only, so the controls play no part. Likely causes (not tested separately): seasonal change that varies with slope and aspect adds noise unrelated to severity, and within weeks of a fire low and high severity may look more alike than a year later, when delayed mortality has separated them. The label (an extended assessment) measures the year-later landscape.

The event pair answers a rapid-assessment question that MTBS's extended assessment does not score. Only Clay can be dated this way (AlphaEarth and TESSERA exist only as calendar years), and it was run for Camp only.

**Do pre and post have the same amount of data?**
Not always. Landsat 9 data start in 2022, so Landsat NDVI composites from 2022 on rest on about twice the observations (006): the post-fire composites at Dixie, Marshall and Hermits Peak are better sampled than their pre-fire ones. 2020 was an extreme smoke year in California and Colorado, the pre-fire year for Dixie and Marshall; NDVI drops high-aerosol pixels and Clay's scene choice uses a cloud and smoke mask (006, 003).

---

## 9. Experiments at a glance

All numbers are medians over the four large fires (Camp, Creek, Dixie, Hermits Peak) unless stated, from `results/poster_table/results_wide.md`. "Pre-registered" means the expectation and reading rule were written before the numbers existed.

| # | Experiment (decision) | Question or expectation | Result |
|---|---|---|---|
| 1 | **Severity, training-free** ([009](decisions/009-severity-metric-rules.md)) | Does embedding change (cosine distance) track dNBR across burned tiles, and which product best? | Yes. r: TESSERA 0.887, Clay 0.852, AlphaEarth 0.828. TESSERA leads AlphaEarth at Camp, Creek, Dixie. Landsat ΔNDVI alone: 0.972 (but it is a near-copy of the Landsat label). Marshall ≈ 0 for all |
| 2 | **Extent, training-free** ([013](decisions/013-extent-metric-rules.md)) | Does change separate burned tiles from clean controls? | Yes. AUC: AlphaEarth 0.973, TESSERA 0.959, Clay 0.943; ΔNDVI 0.989. AlphaEarth leads both others; the gap widens on low-severity burned tiles |
| 3 | **Trained, leave-one-fire-out** ([004](decisions/004-change-readouts.md)) | Train on four fires, test on the fifth: does it work on a fire it never saw (the "universal features" claim)? | Ranking transfers: severity r AlphaEarth 0.955, TESSERA 0.966, Clay 0.988 vs ΔNDVI 0.972. Extent AUC ≥ 0.995 for all. R² is lower (numbers shift between fires); Marshall fails (R² < 0) |
| 4 | **Beyond NDVI** ([011](decisions/011-beyond-ndvi-test.md)) | Does embedding change add information that ΔNDVI misses? | Within a fire: yes, all three (Δr +0.019 to +0.027). On a new fire: AlphaEarth and TESSERA no (Δr ≈ 0 in California; TESSERA +0.065 at Hermits Peak); Clay yes (+0.009 to +0.032 at every large fire) |
| 5 | **Same-scene Sentinel-2 control** ([015](decisions/015-same-scene-s2-index-control.md)), pre-registered | Is Clay's transfer gain from the model, or from its input (a date-matched Sentinel-2 scene with SWIR)? Test: Clay vs ΔNBR from the same scenes | From the input. Clay's Δr over S2 ΔNBR is −0.003 to −0.036; above 0 at 0 of 4 fires. S2 ΔNBR alone has r 0.993–0.996 in California, close to the ceiling |
| 6 | **Fire-year pairs** ([002](decisions/002-fire-year-condition.md)), pre-registered | Expected: including the fire year (E0) helps TESSERA (from Knezevic et al.) | Not supported. Severity r falls at Creek, Dixie, Hermits Peak in both pairs (by 0.03–0.31). The primary pairs are TESSERA's best case for severity; on extent E0 can add 0.01–0.03 AUC |
| 7 | **Event-timed Clay pair, Camp** ([016](decisions/016-event-timed-clay-pair.md)) | Does a pair just before and after the fire (rapid assessment) work against a year-later label? | No. Severity r 0.926 → −0.145; extent AUC 0.949 → 0.773. Controls change 3.5× more across the change of season |
| 8 | **Held-out fires** ([014](decisions/014-held-out-fires.md), [017](decisions/017-held-out-run-and-reading.md)), pre-registered | Expected: the five-fire patterns replicate on Cameron Peak, Moose, Schneider Springs (trained on the five, tested once) | Beyond-NDVI pattern replicates: 17 of 18 rows agree (AlphaEarth gains at Moose). Product ranking does not: TESSERA's severity lead shown at none (Moose: AlphaEarth 0.935 vs TESSERA 0.847); Clay's at Cameron Peak only; AlphaEarth's extent lead at 1 of 3 per product |
| 9 | **240 m tiles** ([018](decisions/018-scale-240-comparison.md)), pre-registered | Expected: AlphaEarth (~1 km context) falls behind at smaller tiles | Not seen. Ranking holds; changes lean slightly toward AlphaEarth (\|C\| ≤ 0.028). AlphaEarth's Creek beyond-NDVI Δr flips sign, so that claim needs "at 480 m" |
| — | **Camp recovery** (#102) | Teaser for Experiment 3: does embedding distance to the pre-fire baseline recover like NDVI? | In progress |

**The picture in four lines**

1. **All three embeddings see fire** without training: change tracks severity (r ≈ 0.83–0.89) and separates burned ground (AUC ≈ 0.94–0.97).
2. **They split the two tasks:** TESSERA ranks severity best, AlphaEarth separates extent best. Clay sits between, and leads when trained.
3. **A simple index is as good or better:** ΔNDVI or same-scene ΔNBR match or beat every embedding, and on a new fire embeddings add little beyond them. Clay's apparent gain came from its input scene, not the model.
4. **Robust to tile size, sensitive to time:** the ranking survives 240 m, but the fire year and event-timed dates hurt, and the product ranking does not fully replicate on held-out fires; the beyond-NDVI null does.

### Experiments 1–5 in detail

**What is "ΔNDVI alone", and why does it correlate with dNBR better than any embedding (0.972 vs 0.83–0.89)?**
ΔNDVI is each tile's drop in summer Landsat NDVI from the pre to the post year, one number per tile, scored exactly like the embeddings' cosine distance. It wins because it is almost the label. dNBR is also a Landsat pre/post difference of a normalised band ratio, (NIR − SWIR) / (NIR + SWIR), and NDVI shares the NIR band; both fall when vegetation burns, from summer scenes on nearly the same dates. Cosine distance instead measures *any* change across 64–1,024 dimensions, in direction only, and much of that change (moisture, phenology, cloud residue) has nothing to do with severity. Hence 011's caveat: the California comparison is against a near-copy of the target.

**Is TESSERA's severity lead true for the fire-year pairs too?**
Only in the primary pair. With E−1 → E0, AlphaEarth is ahead at Creek (0.732 vs 0.699) and Dixie (0.845 vs 0.567); TESSERA stays ahead at Camp and Hermits Peak. With E0 → E+1, TESSERA leads at Creek and Dixie and ties at Hermits Peak (0.646 vs 0.647). Derived from 002's table (primary + Δr).

**Does this agree with Knezevic et al. (arXiv 2609.25731)?**
It does not conflict, because they measure something else. The paper is by Cambridge authors who overlap with the TESSERA paper's (Feng, Keshav, Coomes, Knezevic, Atzberger), but it is not the TESSERA paper. They map *burned vs unburned* pixels (labels: MTBS classes 2–4 = burned) on the HLS Burn Scars benchmark (793 chips, CONUS 2018–21), California 2021 and 88 European fires, with TESSERA v1 (not v1.1) and AlphaEarth, using k-means, logistic regression, random forests and U-Nets. Metrics are F1, IoU, recall and k-means agreement; there is **no correlation with dNBR or any continuous severity**. Their findings relevant to ours: the fire year (E0) carries the signal for TESSERA (random-forest F1 0.840 on E0 vs 0.676 on [E−1, E+1]); TESSERA beats AlphaEarth at burned-area mapping, and misses fewer low-severity pixels; recall drops for fires late in the calendar year. Our test is change between two years, scored on continuous severity, at 480 m. Our extent result even goes the other way (AlphaEarth leads, training-free), a different setup again: tile averages and cosine distance instead of per-pixel classifiers.

**Why does ΔNDVI lead on extent too?**
Burned vs unburned is mostly "did the green go away?", which is exactly what ΔNDVI measures, with the noise reduced by a summer median. The exceptions show where embeddings earn their place: at Marshall (grass and suburbs, a winter fire) ΔNDVI's AUC is 0.584, a near coin flip, while the embeddings reach 0.77–0.87; at Hermits Peak AlphaEarth (0.964) edges ΔNDVI (0.954).

**Experiment 3: what is predicted from what?**
Predictors: the difference vector d = post − pre embedding (64, 128 or 1,024 numbers per tile) → standardise → PCA → Ridge regression for severity (target: `dnbr_mean` per tile) and logistic regression for extent (target: burned vs clean control). The penalty is chosen by inner cross-validation that also leaves a fire out (004). The metrics are the training-free ones, so the two experiments compare directly: for the continuous target, R² (are the predicted numbers right?) and r (is the order right?); for the yes/no target, AUC.

**Why is Marshall's R² below zero?**
R² = 1 − (prediction error ÷ the test fire's own spread). Marshall's dNBR barely varies (SD 47; grass and suburbs, March MTBS scenes), while the model learned its scale from four forest fires. Any offset in level or slope then exceeds Marshall's small spread, so R² goes negative even though r (0.46–0.71) shows the order is partly right. ΔNDVI is worst there (R² −6.4) because its summer NDVI and Marshall's March label see different landscapes.

**Experiment 4: how was it done, and what are "within a fire" and "on a new fire"?**
Two models on the same tiles and folds: A, dNBR ~ ΔNDVI; B, dNBR ~ ΔNDVI + every embedding PC. The gain is Δr = r(B) − r(A), with a paired block-bootstrap CI (011). *Within a fire*: spatial block CV, training on 5.76 km blocks of one fire and predicting its other blocks ("labels for part of a fire, map the rest"). *On a new fire*: leave-one-fire-out ("no labels for this fire at all"). Within a fire all three embeddings add a little (Δr ≈ +0.02–0.03); much of that is local detail that does not carry to another fire, where only Clay adds.

**Why does Clay add on a new fire when the other two don't?**
Its input, as experiment 5 shows. Clay sees one Sentinel-2 scene per year, timed to MTBS's scene dates, with the SWIR bands that NBR (and so dNBR) is built from. AlphaEarth and TESSERA summarise a whole calendar year, and the ΔNDVI baseline has no SWIR.

**Experiment 5: what exactly was "Clay's gain", and what does "S2 ΔNBR reaches r 0.993–0.996" mean?**
Clay's gain is its Δr over Landsat ΔNDVI from experiment 4: +0.009 to +0.032 at the four large fires. Experiment 5 swaps the baseline for ΔNBR computed from *the same two Sentinel-2 scenes Clay sees* (`s2a`): if Clay still adds, the model contributes; if not, the input did. Clay's Δr becomes −0.003 to −0.036, above 0 at none of the four fires (015). "S2 ΔNBR reaches r 0.993–0.996" means a leave-one-fire-out model using only that one number per tile ranks the tiles' dNBR almost perfectly at Camp, Creek and Dixie, because it is the label's own formula measured by another satellite on nearly the same dates. With r capped at 1, nothing could add more than 0.004–0.007 there. At Hermits Peak, where S2 ΔNBR's r is 0.936 and there is room, Clay still loses (−0.036). Against S2 ΔNDVI (same scenes, no SWIR) Clay gains at 3 of 4 fires, so SWIR is what carried the gain.


---

## 10. Open questions

Asked during the walkthrough, not tested. Not for the poster as claims.

- **Ring width.** Results at 1 km or 5 km rings are unknown; 2 km was inherited, not chosen (section 3).
- **Marshall's pre year.** Marshall's fire year (2021) is 99.5% pre-fire, more than Camp's 2018 (85%), yet Marshall's primary pair skips it (2020 → 2022) while Camp's uses it. The reason is not recorded in 002; Marshall cannot decide any verdict (107 tiles), so this changes no result.
- **Marshall's controls.** Marshall was a grass fire that burned into suburbs, so its ring is mostly housing, roads and grassland, which may change more from year to year than wildland. Marshall is also the outlier fire (107 tiles; leave-one-fire-out R² below zero). Whether its controls play a part is untested.

---

## 11. Still to come

- **Experiments**, one detailed section each (overview in section 9): extent (013), trained leave-one-fire-out (004), beyond NDVI (011, 015), fire year (002), event-timed Clay pair (016), held-out fires (017), 240 m (018, results above).
