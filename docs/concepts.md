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
On severity there is nothing to compare: they report no correlation with dNBR or any continuous severity. On extent they ask our question (burned vs unburned, with nearly our label: MTBS classes 2–4 burned, outside the perimeter unburned) but with a different input and method, so the rankings can differ without contradicting each other. See "Three related papers, side by side" below.

**What does "training-free" mean?**
No model is fitted to labels. The score comes straight from the embeddings (the cosine distance between a tile's pre and post embedding), and the labels are used only at the end, to grade it (r against dNBR, AUC against burned vs control). "Trained" means a model learns weights from labelled tiles first (experiment 3).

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

### Experiments 1–5: second pass

**What is a "summer median" NDVI, and how does it differ from the dNBR label's inputs?**
For each 30 m pixel, take NDVI in every clear Landsat 8/9 scene from 1 June to 30 September (clouds, shadow, snow and heavy smoke masked) and keep the middle value. Then average the pixels in each 480 m tile. Camp has 22–24 scenes per summer before 2022 and about twice that from 2022, when Landsat 9 data start (006). The median discards one-off bad scenes. dNBR instead uses **one** pre scene and **one** post scene that the MTBS analyst picked. The two share the satellite, the NIR band and (except at Marshall) the season, but not the exact images.

**When did each fire burn, and which dates does each input see?**

| Fire | Ignition | Contained (approx., public reports) | MTBS pre / post scene | ΔNDVI (Jun–Sep medians) | AlphaEarth / TESSERA (calendar years) | Clay A scenes |
|---|---|---|---|---|---|---|
| Camp | 8 Nov 2018 | 25 Nov 2018 | 19 Jul 2018 / 22 Jul 2019 | 2018 → 2019 | 2018 → 2019 | 24 Jul 2018 / 24 Jul 2019 |
| Creek | 5 Sep 2020 | late Dec 2020 | 27 Aug 2020 / 30 Aug 2021 | 2019 → 2021 | 2019 → 2021 | 24 Sep 2019 / 13 Sep 2021 |
| Dixie | 14 Jul 2021 | 25 Oct 2021 | 8 Jul 2020 / 14 Jul 2022 | 2020 → 2022 | 2020 → 2022 | 18 Jul 2020 / 13 Jul 2022 |
| Marshall | 30 Dec 2021 | spread within a day | **10 Mar 2019 / 14 Mar 2022** | 2020 → 2022 | 2020 → 2022 | 2 Jul 2020 / 2 Jul 2022 |
| Hermits Peak | 6 Apr 2022 | Aug 2022 | 13 Sep 2020 / 6 Sep 2023 | 2021 → 2023 | 2021 → 2023 | 20 Sep 2021 / 20 Sep 2023 |

At four fires every input looks at summer, before and a year after, as MTBS's extended assessment does. Marshall's label compares two March scenes (an initial assessment, 2.5 months after the fire, grass dormant). All of our inputs compare summers, and the post summer is six months after the fire.

**Why does ΔNDVI fail at Marshall, and why is that a point for embeddings?**
Median summer NDVI of tiles mostly inside the perimeter vs clean controls, pre → post year:

| Fire | Burned | Controls |
|---|---|---|
| Camp | 0.65 → 0.41 | 0.66 → 0.68 |
| Creek | 0.58 → 0.31 | 0.53 → 0.50 |
| Dixie | 0.62 → 0.35 | 0.55 → 0.56 |
| Hermits Peak | 0.63 → 0.48 | 0.58 → 0.57 |
| **Marshall** | **0.37 → 0.37** | 0.37 → 0.40 |

By the summer after the fire, Marshall's burned grassland had greened up again, and the burned houses were never green. Summer greenness saw no fire, so ΔNDVI's extent AUC is 0.584. The embeddings use the **same summers** and still reach 0.77–0.87. So the failure is not only about dates: the embeddings register a change that greenness does not. That change is likely structure loss (about a thousand homes), which radar (Sentinel-1, inside AlphaEarth and TESSERA) and 10 m texture (Clay) can see. That cause is **untested**, and it is one fire with 78 burned tiles.

**Did the held-out fires test the Marshall result?** No, and they could not. 017 scored training-free extent there, ΔNDVI included, and ΔNDVI led at all three (AUC 0.996 Cameron Peak, 0.985 Moose, 0.9999 Schneider Springs; embeddings 0.93–0.999). But 014 picked forest fires with summer-to-autumn ignitions and extended assessments, and it rejected grass fires and initial assessments (Shovel Creek, Woolsey, Black), the conditions that broke ΔNDVI at Marshall. So the held-out fires replicate "ΔNDVI works at a typical forest fire". The Marshall result stays one fire, with 75 burned tiles in 8 blocks, too few for a block-bootstrap CI (none is reported). A test needs new fires of Marshall's kind (grass or chaparral, winter, structure loss): a post-conference follow-up.

**How much does dNBR vary at each fire?** On inside-perimeter tiles (the severity set):

| Fire | Tiles | Mean dNBR | SD | 10th–90th percentile | Share of pixels in the high class |
|---|---|---|---|---|---|
| Camp | 2,664 | 229 | 181 | 5–481 | 10% |
| Creek | 6,676 | 338 | 184 | 119–612 | 16% |
| Dixie | 16,941 | 369 | 206 | 105–648 | 25% |
| Hermits Peak | 6,166 | 194 | 155 | 14–408 | 16% |
| **Marshall** | **107** | **72** | **47** | **16–129** | **0%** |

Marshall's whole range is narrower than one standard deviation at the forest fires. Suppose a model trained on forest fires predicts Marshall 50 units too high everywhere. Its squared error (2,500) then already exceeds Marshall's variance (47² ≈ 2,200), so R² < 0, even if the order of the tiles were perfect.

**Experiment 3: exactly what are the predictors?**
For each tile, d = post − pre of the tile-mean embedding: 64 numbers (AlphaEarth), 128 (TESSERA) or 1,024 (Clay).
- *Standardised* means each of those numbers is rescaled to mean 0 and SD 1 over the training tiles. Without that, the dimensions with the largest raw spread would dominate PCA and the penalty.
- The headline keeps **every** PCA component (k = all), so PCA only rotates the axes. The predictors are all 64 / 128 / 1,024 rotated, standardised differences, weighted by ridge or logistic regression.
- k = 3, 5, 10, 20 are reported as a sensitivity check (004).
- In experiment 4, ΔNDVI is added as one more predictor that bypasses the PCA.

**What are "burned" and "clean control"? Is every tile one or the other?**
No. Every ring tile falls in one of three bins:
- **Burned:** at least half the tile's MTBS pixels are in classes 2–4.
- **Clean control:** outside the perimeter, at least 480 m from it, and not on another fire.
- **Left out:** everything else (partly burned tiles, mostly unburned tiles inside the perimeter, the first 480 m outside the perimeter).

Before the coverage filter, Camp has 2,017 burned, 969 control and 1,412 left out; Marshall has 78, 225 and 168. Extent uses only the first two bins. Severity uses every inside-perimeter tile, burned or not.

**Why does training not change ΔNDVI's r (0.972 both ways)?**
With one input, a linear model can only stretch and shift it: predicted dNBR = a + b × ΔNDVI. Stretching and shifting keeps the order of the tiles, and Pearson r ignores both, so r cannot move. Training can only fix ΔNDVI's *scale*, which is R². An embedding is different. Training-free, its 64–1,024 numbers are collapsed into one cosine distance, in which every dimension counts equally. A trained model weights the dimensions that track severity and ignores the rest. That is why Clay rises from 0.852 to 0.988.

**Experiment 4: what is r?**
r is the Pearson correlation between the model's predicted dNBR and MTBS's dNBR on the tiles the model did not train on: the held-out blocks within a fire, or the whole held-out fire under leave-one-fire-out. Δr = r(model B) − r(model A).

**Experiment 5 as equations.** Per tile, with z₁ … z₁₀₂₄ the standardised Clay difference components:
- Model A: predicted dNBR = a + b · ΔNBR(S2, Clay's two scenes)
- Model B: predicted dNBR = a + b · ΔNBR(S2, Clay's two scenes) + c₁z₁ + … + c₁₀₂₄z₁₀₂₄
- Gain = r(B) − r(A), leave-one-fire-out.

Experiment 4 is the same with Landsat ΔNDVI in place of ΔNBR(S2). Gain > 0 there and ≈ 0 here means the gain was the SWIR information in the scenes, which ΔNBR already captures, not something only the model extracts.

### Three related papers, side by side

| | **Us** | **Kamran et al.** (NeurIPS 2026 REO-2 workshop) | **Stark et al.** (arXiv 2609.34602) | **Knezevic et al.** (arXiv 2609.25731) |
|---|---|---|---|---|
| Question | Does embedding *change* track MTBS extent and severity, and add anything beyond an index? | Does AlphaEarth *displacement* track mapped impacts, beyond a Sentinel-2 index? | Do *pre-fire* embeddings tell later-burned from unburned ground, and does that transfer across regions and years? | Is fire encoded in *single-year* embeddings; can they map burn scars, transfer, and date fires? |
| Fires | 5 + 3 held out (US West) | 10 MTBS fires (US) | 4 fires in Greece and Spain (2023) + a Greek pair (2023/2024) | 793 US chips (1,162 fires), California 2021, 88 European fires |
| Input | Pre → post change, primary years skip E0 | Pre → post displacement: squared Euclidean distance over AlphaEarth's 64 dimensions, years ignition − 1 → ignition + 1 (annual) | Pre-fire year only | E0 (fire year) alone, mostly |
| Label | MTBS continuous dNBR, tile mean (severity); burned vs clean control (extent) | Share of a cell's MTBS class pixels that are moderate or high (classes 3–4 of 1–5), from the thematic class map; inside-perimeter cells only | CEMS burned polygons vs controls ≥ 500 m away | MTBS classes 2–4 burned vs unburned |
| Unit | 480 m tiles | H3 cells, resolution 8 (~0.74 km², about 3× our tile) | 10 m pixels | 10–30 m pixels |
| Method | Cosine distance (training-free); PCA + ridge/logistic (trained) | Spearman ρ of displacement with the class share, no training | Logistic regression | k-means with k = 2 on single-year embeddings (label-free); RF, logistic, U-Nets |
| Reference | Landsat ΔNDVI; same-scene S2 ΔNBR / ΔNDVI | Sentinel-2 dNBR and dNDVI from **annual** (full-year) median composites; the stronger of the two per fire | S2 NDVI, NDMI, NBR summaries; WorldCover | Paired pre/post HLS imagery in a U-Net; MCD64A1 and GABAM burned-area products |
| Within vs new fire | Within: +0.02–0.03 r beyond ΔNDVI. New fire: ≈ 0 | Within fire only | Within: +0.05–0.13 AUC over indices. New fire: embeddings lose 0.15 (AlphaEarth) and 0.18 (TESSERA) on average, indices 0.06; all ≈ 0.70 held out | US → Europe F1 0.88, with no index reference |
| Headline | Embeddings see fire; an index matches or beats them | Median ρ 0.712; no consistent advantage over the index (mean contrast −0.116, CI includes 0) | Within-fire gain vanishes on a new fire; authors blame the fitted linear rule, not the representation | TESSERA E0 matches paired HLS imagery; TESSERA beats AlphaEarth |

How they relate to ours:
- **Kamran et al.** is our experiment 1 plus our beyond-index question, at different fires. Same answer: no consistent advantage over an index.
- **Stark et al.** has our experiment 4's pattern: a gain within a fire that disappears on a new fire. It uses *pre-fire* embeddings, though, which is our post-conference experiment 2 (prediction), not detection.
- **Knezevic et al.** asks our extent question with a different input: the fire-year embedding on its own, which shows the scar, rather than change between two years that skip it. Its methods are pixel classifiers and k-means rather than tile cosine distance. Their transfer works (US → Europe) with a U-Net trained on about a thousand fires. Stark et al.'s and our linear models train on three or four fires. That difference in training data and model is a plausible reason transfer looks better there (our reading, not tested). Their only reference is raw imagery, never an index, so they do not test "beyond an index".

Sources: Kamran et al.'s design is from their frozen protocol (`studies/mtbs_heldout_20260817/protocol.json` in their repo), checked 2 Dec; the paper PDF itself was not machine-readable. Knezevic et al.'s k-means and Table S4/S5 numbers were read verbatim on 2 Dec; the US → Europe F1 (0.88) comes from a summary of the paper's tail. Check that one before quoting it.


**What is "MTBS severity" in each paper? Is it our dNBR?**
Not quite. MTBS publishes two things per fire: the continuous **dNBR** raster, and a **thematic class map** (1 unburned–low … 4 high), cut from dNBR at thresholds the analyst picks for each fire.
- **Us:** the continuous dNBR, averaged per 480 m tile.
- **Kamran et al.:** the class map. Per H3 cell, the share of pixels in classes 3–4 (moderate or high) out of classes 1–5.
- **Knezevic et al.:** the class map, collapsed to burned (classes 2–4) vs unburned (class 0, outside the perimeter). Severity appears only as false-negative rates per class: low 10.8% (TESSERA) vs 29.0% (AlphaEarth), moderate 1.3% vs 6.3%, high 0.1% vs 0.8% (Table S5, U-Net).
- **Stark et al.:** no MTBS; Copernicus EMS burned polygons.

**What exactly does Knezevic et al.'s k-means do?**
For each fire, sample up to 1,000 burned pixels (MTBS classes 2–4) and an equal number of unburned pixels outside every same-year perimeter. Run k-means with two clusters on one year's embedding of those pixels, without labels. Match the clusters to burned/unburned in whichever way agrees best, and report the share of pixels that agree (0.5 = chance). TESSERA: 0.65 (E−1), **0.90 (E0)**, 0.72 (E+1). AlphaEarth: 0.65, 0.68, 0.68. It is label-free like our training-free scores, but on a **single year** (the scar itself), not on change between two years. On year differences (Table S4, random forest, F1): TESSERA E0 0.840 vs E0 − E−1 0.835; AlphaEarth E0 0.583 vs E0 − E−1 0.676. Differencing helps AlphaEarth, not TESSERA.

**Our experiments mapped to each paper**

| Our experiment | Kamran et al. | Stark et al. | Knezevic et al. |
|---|---|---|---|
| 1 Severity, training-free | **Direct analogue**: displacement vs MTBS class share, Spearman, within fire. AlphaEarth median ρ 0.712 (ours r 0.828; different target, distance and unit) | — | — (only miss rates by class) |
| 2 Extent, training-free | — | — | **Closest: k-means** on single-year embeddings. TESSERA E0 0.90 vs AlphaEarth 0.68; ours (change, cosine distance) AlphaEarth 0.973 vs TESSERA 0.959 |
| 3 Trained, new fire (LOFO) | — | **Analogue for extent**: leave one fire out, logistic; held-out AUC ≈ 0.70 for all inputs | **Zero-shot transfer**: U-Net on E0, US → California F1 0.91, US → Europe 0.88 (no index reference) |
| 4 Beyond NDVI | **Analogue, training-free**: displacement minus the better S2 index, mean −0.116 (CI includes 0) | **Analogue, trained**: within fire embeddings beat indices by 0.05–0.13 AUC; on a new fire they lose that and more | Nearest: TESSERA E0 U-Net matches a U-Net on paired pre/post imagery that includes dNBR (F1 0.916 vs 0.905), within one benchmark |
| 5 Same-scene S2 control | Their baseline is S2 dNBR/dNDVI, so they compare on this footing throughout | — | — |
| 6 Fire-year pairs | Year rule ignition ± 1 (ours differs for late fires such as Camp) | Pre-fire year only | **The motivation**: E0 is TESSERA's best single year |
| 7 Event-timed Clay pair | — | — | — |
| 8 Held-out fires | Fires frozen before extraction ("outcome-blind"), like 014 | Its LOFO is held-out by design | California and Europe as unseen regions |
| 9 240 m tiles | — | — | — (pixel-level throughout) |
| Post-conference: prediction (Exp 2) | — | **Direct analogue**: pre-fire embeddings | — |
| Talk: stress-test fires (019) | Woolsey and Shovel Creek are in its cohort | — | — |

**Why does Knezevic et al.'s transfer look better than Stark et al.'s and ours?**
It doesn't measure the same thing, and it is set up for transfer:
- **What "transfer" means.** Theirs is absolute accuracy on new regions, with no index to beat. Ours is good in absolute terms too: leave-one-fire-out extent AUC ≥ 0.995, severity r 0.955–0.988. What vanishes on a new fire is only the gain *over an index*.
- **Training data.** About 1,160 fires across the US, against our four and Stark et al.'s three. A rule learned from many fires is more likely to hold on the next one.
- **Model.** A U-Net sees each pixel's neighbourhood; our and Stark et al.'s linear models see one tile or pixel at a time.
- **Input and task.** A single fire-year embedding shows the scar itself. Stark et al. predict from *pre-fire* embeddings where a fire *will* burn, which depends on how that particular fire spread, so the rule cannot carry far.

These are our readings, not tested.

**Highlight for the poster and talk.** Embeddings transfer: a model trained on four fires predicts the fifth almost as well as on its own (severity r 0.955–0.988, extent AUC ≥ 0.995). But on that new fire they add nothing beyond a simple index. Kamran et al. (training-free) and Stark et al. (within-fire gain lost on new fires) point the same way.


### Experiments 6–9 in detail

**Experiment 6 (002): what exactly was compared?**
Annual embeddings give one vector per calendar year, so the fire year (E0) mixes pre- and post-fire months. The primary pairs skip E0 (Camp uses 2018 as "pre", since it is 85% pre-fire). 002 adds two pairs per fire: E−1 → E0 (ends in the fire year) and E0 → E+1 (starts in it). Camp's E0 → E+1 is its primary pair. AlphaEarth and TESSERA only; Clay has no fire-year images. All pairs are scored on one tile set (tiles covered in every year of all three pairs), so differences come from the years, not the tiles.

**What was expected, and what happened?**
Expected, from Knezevic et al.: TESSERA's severity r rises with E0 at Creek, Dixie and Hermits Peak, not at Camp. It fell at every fire, in both pairs (verdict "partly met": only Camp's "no gain" held).

| Fire | TESSERA r: primary | E−1 → E0 | E0 → E+1 | AlphaEarth r: primary | E−1 → E0 | E0 → E+1 |
|---|---|---|---|---|---|---|
| Camp | 0.916 | 0.467 | = primary | 0.871 | 0.380 | = primary |
| Creek | 0.897 | 0.699 | 0.872 | 0.687 | 0.731 | 0.779 |
| Dixie | 0.878 | 0.566 | 0.840 | 0.840 | 0.845 | 0.814 |
| Hermits Peak | 0.817 | 0.756 | 0.646 | 0.816 | 0.713 | 0.647 |

**How are ΔNDVI values reported? (convention, agreed 2026-12-02)**
Every ΔNDVI is a Jun–Sep median; what changes between pairs is *which two summers*. The **reference ΔNDVI is always the primary pair's**: the summer before the fire vs the summer after, the standard extended-assessment timing (006). State it first. ΔNDVI on any other pair (E−1 → E0, E0 → E+1) comes after it, labelled with its years and with what moved, e.g. "Creek, 2019 → 2020 summers (both before the 5 Sep fire): 0.348; primary 2019 → 2021: 0.994". Never quote a shifted-pair ΔNDVI on its own or as a comparison with embeddings.

**Does that contradict Knezevic et al.?**
No: they score a single E0 embedding on burned vs unburned. We score a change pair on severity. A pair that ends at E0 has a post vector that is partly pre-fire; a pair that starts at E0 has a pre vector that is partly burned. Either way the contrast is diluted, and severity (delayed tree death) needs the year after. On extent, their task, E0 → E+1 does add a little for TESSERA (+0.023 Creek, +0.013 Dixie AUC).

**What does the extent table show that the severity table does not?**
Two things about timing:
1. **These ΔNDVI rows are not a fair test of the index.** They score ΔNDVI on the embeddings' sensitivity pairs. Creek 2019 → 2020 and Camp 2017 → 2018 end in a summer before the fire (Creek ignited 5 Sep 2020, Camp 8 Nov 2018), so the summer composites contain no fire, and ΔNDVI's AUC (0.348, 0.438) is at or below chance. No analyst would map a fire with those dates. The embeddings still score (Creek: AlphaEarth 0.939, TESSERA 0.844) only because an annual embedding includes the months after ignition. That shows how much fire leaks into the fire-year embedding; it is not evidence that embeddings beat an index. In the primary pairs, where both sides have proper post-fire data, ΔNDVI leads at Camp, Creek and Dixie (experiment 2). The Jun–Sep window was not arbitrary: 006 chose it to bracket MTBS's own scene season at the four extended-assessment fires, the same seasonal-composite approach as Parks et al. (2018).
2. **Cosine distance has no direction.** Hermits Peak burned in April 2022, so summer 2022 is already burned and 2022 → 2023 is regrowth. ΔNDVI's AUC is 0.121: burned tiles got greener, so the score is inverted. The embeddings stay at 0.90–0.91, because distance counts any change, loss or regrowth. That is robust, but it cannot tell burning from recovery.

**Experiment 7 (016): what is the event-timed pair?**
Two Clay images of Camp taken just around the fire: pre 6 Nov 2018 (two days before ignition), post 31 Dec 2018 (five weeks after containment), against the summer pair 24 Jul 2018 → 24 Jul 2019. Same model, same tiles (2,016 inside the perimeter). It asks the rapid-assessment question (a map within weeks, like BAER), which only Clay can try, because it embeds any single image.

| Metric | Summer pair | Event pair |
|---|---|---|
| Severity r vs dNBR | 0.926 | −0.145 [−0.385, 0.245] |
| Extent AUC | 0.949 | 0.773 |
| Control median distance | 0.016 | 0.056 (3.5×) |
| Burned − control, in control spreads | 14.2 | 3.6 |

**Why does it fail?**
- **The label is from a different time.** MTBS's Camp label is an extended assessment (summer to summer), so it includes trees that died during the following year. A December image cannot see that.
- **The season changes between the two dates.** November to December is the start of the wet season: grass greens up, and the sun is low. Controls move 3.5× more, which shrinks the burned-vs-control gap from 14 to 4 control spreads.
- **By cover:** forest tiles still track severity (r 0.672, vs 0.948 summer); grass and open tiles go strongly negative (r −0.676). Their label is near zero (median dNBR 5, the grass had regrown by the label's post scene), while the unburned grass greened up most in December.
- 24% of inside tiles (625 of 2,641) are not scored for the event pair, and they have higher dNBR (median 302 vs 179). Scoring them without the filter gives r −0.09, so they do not explain the sign.

The lesson is about matching timing, not about Clay: an input timed for rapid assessment cannot be graded against a one-year label.

**Experiment 8 (014, 017): what was held out, and what was read?**
Three forest fires (Cameron Peak CO 2020, Moose ID 2022, Schneider Springs WA 2021) were chosen and frozen before any data were extracted. Models were trained on the five and applied once. Every reading rule was fixed in 017 before the run. 30 rows of three kinds, each read as agrees / not shown / disagrees:

| Row kind | Question | Result |
|---|---|---|
| (c) Beyond the index | Does embedding change add to ΔNDVI or S2 ΔNBR on a new fire? | **Replicates: 17 of 18 rows agree.** The exception: AlphaEarth at Moose, +0.007 over ΔNDVI. Clay gains over ΔNDVI (its SWIR input) and not over S2 ΔNBR, exactly as on the five |
| (a) Severity ranking | Do TESSERA and Clay beat AlphaEarth on severity r? | **Does not replicate.** TESSERA: not shown, disagrees (Moose: AlphaEarth 0.935 vs TESSERA 0.847), not shown. Clay: agrees at Cameron Peak only, disagrees at Moose |
| (b) Extent ranking | Does AlphaEarth beat the others on extent AUC? | **Partly.** 1 of 3 fires per product |

Absolute transfer is strong: training-free severity r 0.79–0.93 and extent AUC 0.93–0.999; trained (fitted on the five) r 0.926–0.995 and AUC ≥ 0.997.

**What does it mean for the poster?**
The finding "embeddings transfer but add nothing beyond an index on a new fire" now holds on eight fires, three of them never seen. "Which embedding is best" does not: the ranking depends on the fire. State the ranking as a five-fire observation, not a general one. Caveat: Cameron Peak's ΔNDVI rests on 2–3 clear Landsat observations per pixel, so its baseline is weak.

**Experiment 9 (018): what is new beyond section 7?**
Section 7 gives the expectation and the readout. Three details:
- Every product loses a little at 240 m (e.g. Camp severity r: AlphaEarth 0.869 → 0.863, TESSERA 0.916 → 0.910, Clay 0.931 → 0.926). Smaller tiles have fewer pixels and noisier labels.
- Many rows read "disagrees" with tiny changes (C between −0.003 and −0.028). With 10,000–78,000 paired tiles, the CIs are tight enough to exclude 0 for a change that does not matter in practice. "Disagrees" means the direction is clear, not that the effect is large.
- Tier 2 (trained, descriptive, not read) ran at all five fires. ΔNDVI + embedding vs ΔNDVI alone in leave-one-fire-out R² rises at 240 m at Camp (+0.19 to +0.24) but falls at Dixie (+0.13 to +0.19 at 480 m, about 0 at 240 m), and Creek is mixed. r barely moves anywhere. So there is no scale effect: R² on a new fire measures calibration, and ΔNDVI-alone's calibration swings between fires and levels (Camp R² 0.893 → 0.728; Dixie 0.744 → 0.904). See "Experiments 8–9: second pass".

**What do experiments 6–9 add to the story?**
- **Time matters more than space.** Moving the years (6) or the dates (7) changes r by up to 1.0; halving the tile (9) changes it by under 0.03.
- **The null is robust, the ranking is not** (8).
- **Year choice matters as much as model choice.** Moving TESSERA's pair moves its severity r by up to 0.45; the gap between products at one fire is at most 0.21. Across the four large fires, the fire year works as "pre" when the fire is late in the year (E0 → E+1 costs TESSERA 0.025 at Creek, 32% of the year after ignition) and badly when it is early (0.171 at Hermits Peak, 74%). Four fires: a pattern, not a rule.
- **Marshall needs the same caution as the fire-year rows.** MTBS maps grass fires with an *initial* assessment (imagery right after the fire) because grass recovers fast. Our summer window follows the forest practice, so Marshall's ΔNDVI failure is partly a window choice. The claim that holds: on the same annual timing, embeddings still separate Marshall's burned tiles. Whether an index on the label's dates would too is what Woolsey's label-date row (019) checks.

### Experiments 8–9: second pass (2026-12-03)

**Highlight for the poster and talk: the embedding year matters as much as the model.** TESSERA's change in severity r when the fire year (E0) is used, against the primary pair that skips it:

| Fire | Share of fire year after ignition | E0 as "post" (E−1 → E0) | E0 as "pre" (E0 → E+1) |
|---|---|---|---|
| Camp | 15% | −0.450 | (= primary) |
| Creek | 32% | −0.198 | −0.025 |
| Dixie | 47% | −0.311 | −0.038 |
| Hermits Peak | 74% | −0.061 | −0.171 |

Moving the pair moves r by up to 0.45; the gap between products at one fire is at most 0.21. Skipping the fire year is the safe default. A late fire's year works as "pre", an early fire's does not. Four fires: a pattern, not a rule.

**Experiment 8: which models, trained on what, applied how?** Two kinds of score were read on the held-out fires.
- *Training-free:* no model. The score is the cosine distance between a tile's pre and post embeddings, compared with MTBS directly (as in experiments 1–2).
- *Trained:* the models from experiment 3 (004) and experiment 4 (011), fitted once on all tiles of the five fires pooled, then frozen. "Applied once" means the frozen coefficients predict every tile of each held-out fire, and the predictions are scored. Nothing is refitted on held-out data. The penalty is chosen by an inner CV that leaves one training fire out.

| Model | Target (per tile) | Predictors (per tile) | Method |
|---|---|---|---|
| Severity (004) | MTBS dNBR mean, inside the perimeter | Embedding difference vector (post − pre tile means: 64 AlphaEarth, 128 TESSERA, 1,024 Clay dims), standardised → PCA (k = all; k = 10 also reported) | Ridge regression |
| Extent (004) | Burned (1) vs clean control (0) | Same | Logistic regression |
| ΔNDVI reference | Same as the row above | Landsat Jun–Sep ΔNDVI (one number) | Same |
| Beyond the index (011) | MTBS dNBR mean | A: ΔNDVI (or S2 ΔNBR) alone; B: the same + embedding PCs | Ridge; gain = r(B) − r(A) |

"Trained r 0.926–0.995" is the Pearson r between predicted and MTBS dNBR on a held-out fire's tiles; "AUC ≥ 0.997" scores the predicted burned probability.

**S2 ΔNBR vs dNBR.** Same formula, NBR = (NIR − SWIR2) / (NIR + SWIR2), pre minus post. What differs is the role, sensor and dates:

| | MTBS dNBR | S2 ΔNBR (`s2a`, 015) |
|---|---|---|
| Role | The label (target) | A predictor: the control baseline for Clay |
| Sensor, bands | Landsat 8 B5 / B7, 30 m | Sentinel-2 B8 / B12 |
| Dates (Camp) | MTBS's scenes: 19 Jul 2018, 22 Jul 2019 | Clay's recipe A scenes: 24 Jul 2018, 24 Jul 2019 |
| Extras | ×1000, offset subtracted | Tile mean, no offset |

That is why S2 ΔNBR reaches r 0.99: it nearly copies the label. Experiment 5 asks whether Clay adds anything once the model gets the same SWIR information Clay saw. Its weakness is the ceiling: with r ≈ 0.99 there is almost no room to add.

**Are the held-out and stress-fire readouts the same analysis as on the five?** Training-free: yes. Severity is the Pearson r of cosine distance with dNBR inside the perimeter; extent is the AUC of burned vs clean control. The stress run (019) adds a water rule for extent.

**Can severity and extent be merged across all 10 fires?**

| Way to merge | Verdict | Why |
|---|---|---|
| One table or figure with all fires, grouped (5 / 3 held out / 2 stress), per-fire values, medians within each group | **Yes**, for the talk. The poster shows 5 + 3; stress fires are talk only (019) | Same metric, so side by side is fair |
| One median over 8 or 10 fires | **No** | 014 rule 4 and 019 forbid it. Stress fires were chosen *because* ΔNDVI fails there, so pooling them biases toward embeddings |
| Pool all tiles into one r or AUC | **No** | Between-fire offsets dominate (Simpson's paradox), and Dixie's 17k tiles would outweigh Marshall's 300 |

**Experiment 9 Tier 2: does combining matter more at finer scales?** No; an earlier line here said so from Camp alone. Tier 2 ran at all five fires. Severity (target: MTBS dNBR). Gain in leave-one-fire-out R² from adding each embedding to ΔNDVI (480 m / 240 m):

| Fire | + AlphaEarth | + TESSERA | + Clay | ΔNDVI alone R² |
|---|---|---|---|---|
| Camp | −0.02 / +0.20 | +0.00 / +0.19 | +0.08 / +0.24 | 0.893 / 0.728 |
| Creek | −0.08 / +0.00 | +0.05 / −0.04 | +0.12 / +0.04 | 0.854 / 0.928 |
| Dixie | +0.13 / −0.02 | +0.18 / +0.00 | +0.19 / +0.03 | 0.744 / 0.904 |
| Hermits Peak | +0.06 / +0.08 | +0.23 / +0.11 | +0.12 / +0.05 | 0.562 / 0.720 |

- r hardly moves (Camp ΔNDVI 0.976 / 0.972). R² on a new fire also asks whether a line fitted on four fires sits at the right level and slope for the fifth. That is calibration, and ΔNDVI's calibration varies by fire and level.
- The "gains" mostly mirror ΔNDVI-alone's swings. Only Clay adds at every fire and level, which is experiment 4's SWIR gain again.
- Not #102 (Camp recovery). A possible post-conference question: do embeddings stabilise an index's cross-fire calibration? This matters for experiment 2 (prediction).

**Check-for-understanding answers (2026-12-03)**
- *Hermits Peak ΔNDVI 0.121 (2022 → 2023):* the fire burned April–August 2022, so the Jun–Sep 2022 median is already mostly burned. 2022 → 2023 then measures regrowth, not the burn. The 2022 embedding still holds about three pre-fire months, and cosine distance counts regrowth as change too. That is why TESSERA keeps a moderate r.
- *Event-pair controls moving 3.5×:* AUC is the chance that a burned tile scores above a control. November → December brings leaf-off, low sun, shadow and snow, so unburned tiles change too and burned tiles no longer stand out.

### Round 3 (2026-12-03): how good are the trained predictions?

**Why report r and not F1 or accuracy?** F1 and accuracy score classes; the target here is continuous dNBR, so the right measures are regression ones. r only says whether predictions *rank* tiles like MTBS. It does not say whether the predicted values are right. For "can a model trained on five fires predict a new fire's dNBR?", read R² (out of sample) and RMSE (in dNBR units). MTBS severity classes are roughly 170 dNBR units wide.

Held-out fires, severity (target: MTBS dNBR; predictors as in the experiment 8 table; trained on the five, k = all):

| Fire | AlphaEarth R² (RMSE) | TESSERA | Clay | Landsat ΔNDVI |
|---|---|---|---|---|
| Cameron Peak | 0.81 (103) | 0.81 (101) | 0.92 (66) | 0.85 (90) |
| Moose | 0.84 (90) | 0.78 (106) | 0.97 (38) | 0.82 (95) |
| Schneider Springs | 0.91 (72) | 0.82 (102) | 0.99 (25) | 0.94 (59) |

- Transfer works for ΔNDVI too: R² 0.82–0.94. Clay is best everywhere (its SWIR input, experiment 5).
- On the five fires (leave-one-fire-out), ΔNDVI's predictions are compressed: the slope of predicted on observed is 0.53–0.78 at 480 m (embeddings 0.89–1.0). High-severity tiles are under-predicted and low ones over-predicted. So ΔNDVI's R² (0.56–0.89 at the four large fires) is below AlphaEarth's (0.76–0.91) even where its r is higher. On the held-out fires, ΔNDVI and AlphaEarth are level.

**Experiments 4 and 5 as one story.**
- Experiment 4: target MTBS dNBR. A: Landsat ΔNDVI alone. B: ΔNDVI + PCs of the embedding difference vector. Metric: Δr, leave-one-fire-out. Only Clay adds (+0.009 to +0.032).
- Experiment 5 swaps the baseline for S2 ΔNBR on Clay's own two scenes (A: S2 ΔNBR alone; B: S2 ΔNBR + Clay PCs). Clay's gain disappears. Against S2 ΔNDVI on the same scenes (no SWIR), Clay still adds at 3 of 4 fires.
- Reading: the same dates without SWIR are not enough, and SWIR on those dates is. Clay's gain came from its input (shortwave-infrared bands on scenes timed like the label's), not from something only the model extracts. Not tested: why AlphaEarth and TESSERA, which also see SWIR in training, do not carry it (their output is an annual summary).
- Weakness: the ceiling. S2 ΔNBR already reaches r ≈ 0.99 at three fires.

**Check-for-understanding answers (round 3)**
- *r 0.972 but R² 0.728 (ΔNDVI, Camp, 240 m):* the predictions are compressed and shifted (slope 0.56, bias +48 dNBR). The scatter is a narrow band (high r) lying flatter than the 1:1 line, not a flat cloud; a cloud would mean low r.
- *A 10-fire median with the stress fires:* the problem is not their share but how they were chosen. They were picked because ΔNDVI fails there, so including them biases the summary, however few they are.
- *"Trained on the held-out fire":* any of its tiles used in fitting the scaler, the PCA, the penalty or the coefficients. In experiment 8 all four come from the five only. Leave-one-fire-out over all eight is a valid but different design; the three would then no longer be untouched.

### Round 4 (2026-12-03)

**Highlights kept for the poster and slides (user, 2026-12-03)**
1. *The embedding year matters as much as the model* (fire-year table, "Experiments 8–9: second pass"). Extended to nine fires by #123 / decision 021 for the talk.
2. *ΔNDVI's predictions are compressed on a new fire.* Leave-one-fire-out slope of predicted on observed dNBR: ΔNDVI 0.53–0.78 at 480 m, embeddings 0.89–1.0. ΔNDVI ranks tiles as well as embeddings, but under-predicts high severity and over-predicts low severity.
3. *Clay's gain is its input, not its model.* It adds over Landsat ΔNDVI and over S2 ΔNDVI (same scenes, no SWIR), but not over S2 ΔNBR (same scenes, with SWIR). Open question: AlphaEarth and TESSERA also see SWIR in training, so why don't they carry it? One plausible reason is that their output is an annual summary.

**Where was logistic regression used?** In experiment 3 (004), the extent model. Target: burned (1) vs clean control (0). Predictors: PCs of the embedding difference vector. Model: P(burned) = 1 / (1 + e^−(β₀ + sᵀβ)). Metric: AUC. Experiment 4 (011) is severity only (Ridge, target dNBR, metric Δr).

**Correction to the draft poster wording: Clay does add beyond ΔNDVI on the held-out fires** (Δr +0.033 Cameron Peak, +0.023 Moose, +0.004 Schneider Springs). Landsat ΔNDVI has no SWIR and is a summer median; Clay sees SWIR on scenes timed like the label's. Clay does not add beyond S2 ΔNBR on the same scenes. Revised wording:
> *Trained on five fires, models predicted burn severity on three new fires well (R² 0.78–0.99), and so did a simple vegetation index (0.82–0.94). AlphaEarth and TESSERA added nothing beyond the index. Clay added a little, but no more than a shortwave-infrared index from the same satellite images. Which embedding came out on top changed from fire to fire.*

**What "trained on the held-out fire" would mean, in symbols.** We did not do this. Experiment 8 is exactly a trained model run in a prediction pipeline, and the table shows what we avoided. Training tiles i come from the five fires. Each has x_i (the difference vector, d dimensions) and y_i (MTBS dNBR).

| Step | Computed from the training tiles | Uses labels y? |
|---|---|---|
| 1. Scaler | μ = mean of x_i, σ = sd of x_i; z_i = (x_i − μ) / σ | No |
| 2. PCA | V_k = top-k eigenvectors of (1/n) Σ z_i z_iᵀ; s_i = V_kᵀ z_i | No |
| 3. Penalty | λ: for each candidate, fit on four training fires, score on the fifth; keep the best average | Yes |
| 4. Coefficients | (β₀, β) = argmin Σ (y_i − β₀ − s_iᵀβ)² + λ‖β‖² | Yes |

A held-out tile enters only at the end: ŷ = β₀ + βᵀ V_kᵀ (x_new − μ) / σ. "Trained on the held-out fire" means any of the sums in steps 1–4 included its tiles. Steps 3–4 would leak its labels directly. Steps 1–2 leak no labels, but would bend the feature space toward the new fire's spread, which makes the test easier.

**Where can results be shown across the nine fires?** The nine are the four large five-fire fires, the three held-out and the two stress fires. Marshall is the tenth and is shown alone.

| # | Experiment | Held out | Stress | Across groups |
|---|---|---|---|---|
| 1 | Severity, training-free r | yes (017) | yes, after #113 (secondary) | Per-fire points side by side. A pooled median: never with the stress fires; five + held out only with an amendment to 014 rule 4 |
| 2 | Extent, training-free AUC | yes | yes (019's main test) | Same as 1 |
| 3 | Trained (004) | yes, trained on the five | no (019 is training-free) | Five-fire LOFO and held-out are both "a fire the model never saw": side by side for 7 fires |
| 4 | Beyond ΔNDVI (011) | yes | no | Side by side for 7 |
| 5 | Same-scene S2 (015) | yes | no (no `s2a`) | Side by side for 7 |
| 6 | Fire-year pairs (002) | via #123 / 021 | via #123 / 021 | **The nine-fire dot plot**: x = share of E0 after ignition, y = Δr |
| 7 | Event pair (016) | no | no | Camp only (and #120) |
| 8 | Held-out readout | is the held-out group | – | – |
| 9 | 240 m (018) | no | no | Five only |

Update: the user asked for the amendment, so seven-fire medians (4 large + 3 held out) go in through #124 / decision 022, with the four-fire medians kept beside them.

The rule: show every fire as its own point and never pool the stress fires, because they were chosen for ΔNDVI's failure. Fire timing earns a combined view in experiment 6 only; the primary pairs skip the fire year.

### Experiment 7 follow-up: the event pair against responders' maps (020, #120, scored 2026-12-03)

**Question.** Does the event-timed Clay pair (6 Nov → 31 Dec 2018) match maps made soon after the fire? Labels: BAER soil burn severity (Sentinel-2, mid-November; dates unverified) and RAVG (Landsat, 7 Dec 2017 → 10 Dec 2018), against MTBS (19 Jul 2018 → 22 Jul 2019). Measure: Spearman ρ of cosine distance with each label, on 1,818 inside-perimeter tiles.

| Cover | n | Event pair vs BAER SBS | vs RAVG CBI | vs RAVG dNBR | vs MTBS | Summer pair vs MTBS |
|---|---|---|---|---|---|---|
| All | 1,818 | −0.03 | 0.51 | 0.37 | −0.14 | 0.94 |
| Grass/open | 432 | −0.46 | −0.20 | −0.33 | −0.70 | −0.08 |
| Mixed | 451 | 0.23 | 0.57 | 0.55 | −0.06 | 0.94 |
| Forest | 935 | 0.67 | 0.87 | 0.87 | 0.68 | 0.96 |

- **Pre-registered readings:**
  - (a) the event pair tracks SBS better than MTBS: agrees, barely (+0.109, lower bound +0.001);
  - (b) the summer pair loses nothing by keeping MTBS: agrees;
  - (c) the event pair tracks SBS on grass: disagrees (−0.46).
- **The cleanest timing result** (reported, not read): same index (dNBR), only the label's dates changed from Jul→Jul to Dec→Dec. The event pair's ρ rises by 0.51.
- **What it means:** much of experiment 7's failure was label timing, in forest and mixed cover. It was not label timing on grass, where the event pair runs against every label, even the maps made within weeks. The leading explanation remains season shift (winter green-up, low sun).
- **Extent** does not improve with any label (event pair AUC 0.77–0.82 vs summer pair 0.91–0.95). The weaker separation is seasonal, not a label effect.
- **Caveat:** descriptive. 016's results and its cover classes had been seen before 020.

### All ten fires: timing, labels and inputs (2026-12-03)

| Fire | Group | Vegetation (pre-fire NDVI cover inside the perimeter: grass-open / mixed / forest) | Ignition | Contained | Share of fire year after ignition | MTBS assessment: pre / post scene (sensor) | Ignition → MTBS post scene | ΔNDVI and AlphaEarth / TESSERA years | Clay A scenes | Containment → our post window: Clay A post scene (start of the Jun–Sep ΔNDVI window) |
|---|---|---|---|---|---|---|---|---|---|---|
| Camp | five | Mixed conifer and oak, town of Paradise (19 / 20 / 61%) | 8 Nov 2018 | 25 Nov 2018 | 14.8% | Extended: 19 Jul 2018 / 22 Jul 2019 (L8) | 8.5 months | 2018 → 2019 | 24 Jul 2018 / 24 Jul 2019 | 7.9 mo (6.2) |
| Creek | five | Sierra mixed conifer (6 / 56 / 38%) | 5 Sep 2020 | late Dec 2020 | 32.2% | Extended: 27 Aug 2020 / 30 Aug 2021 (L8) | 12 months | 2019 → 2021 | 24 Sep 2019 / 13 Sep 2021 | 8.6 mo (5.2) |
| Dixie | five | Sierra–Cascade mixed conifer (6 / 38 / 57%) | 14 Jul 2021 | 25 Oct 2021 | 46.8% | Extended: 8 Jul 2020 / 14 Jul 2022 (L8) | 12 months | 2020 → 2022 | 18 Jul 2020 / 13 Jul 2022 | 8.6 mo (7.2) |
| Marshall | five | Grassland and suburbs (61 / 35 / 4%) | 30 Dec 2021 | within days | 0.5% | **Initial**: 10 Mar 2019 / 14 Mar 2022 (**S2**) | 2.5 months | 2020 → 2022 | 2 Jul 2020 / 2 Jul 2022 | 6.0 mo (5.0) |
| Hermits Peak | five | Ponderosa and mixed conifer (0 / 33 / 67%) | 6 Apr 2022 | 21 Aug 2022 | 74.0% | Extended: 13 Sep 2020 / 6 Sep 2023 (L8) | 17 months | 2021 → 2023 | 20 Sep 2021 / 20 Sep 2023 | **13.0 mo (9.3)** |
| Cameron Peak | held out | Lodgepole and spruce-fir (3 / 39 / 58%) | 13 Aug 2020 | 2 Dec 2020 | 38.5% | Extended: 15 Sep 2018 / 7 Sep 2021 (L8) | 13 months | 2019 → 2021 | 14 Sep 2019 / 18 Sep 2021 | 9.5 mo (5.9) |
| Moose | held out | Douglas-fir and lodgepole (13 / 39 / 48%) | 17 Jul 2022 | 10 Nov 2022 | 46.0% | Extended: 17 Jul 2021 / 1 Aug 2023 (**S2**) | 12.5 months | 2021 → 2023 | 11 Aug 2021 / 11 Aug 2023 | 9.0 mo (6.7) |
| Schneider Springs | held out | Dry mixed conifer (2 / 18 / 80%) | 4 Aug 2021 | after early Oct 2021 (55% on 1 Oct; date not found) | 41.1% | Extended: 25 Jul 2021 / 28 Jul 2022 (L8) | 12 months | 2020 → 2022 | 25 Aug 2020 / 15 Aug 2022 | ~10 mo (~7.5), containment assumed mid-Oct |
| Woolsey | stress | Chaparral and coastal sage, urban edge (51 / 47 / 2%) | 8 Nov 2018 | 21 Nov 2018 | 14.8% | **Initial**: 15 Dec 2017 / 15 Dec 2018 (**S2**) | 5 weeks | 2018 → 2019 | 2 Aug 2018 / 2 Aug 2019 | 8.3 mo (6.3) |
| Shovel Creek | stress | Grass and shrub, 78% grass per 019 (60 / 25 / 15%) | 7 Jul 2021 | not found (burned mostly in July) | 48.8% | **Initial**: 27 Aug 2020 / 30 Aug 2021 (L8) | 7.5 weeks | 2020 → 2022 | 3 Sep 2020 / 29 Aug 2022 | **~12.9 mo (~10.0)**, end of burning assumed end of July |

- **Sources.**
  - Assessment type, scene IDs and ignition: the MTBS perimeter attributes (`Asmnt_Type`, `Pre_ID`, `Post_ID`, `Ig_Date`). Scene IDs starting `A`/`B` are Sentinel-2A/2B.
  - Containment: public reports, approximate.
  - Vegetation shares: summer NDVI of the pre year on inside-perimeter tiles, with 016's bins (< 0.4, 0.4–0.6, > 0.6). NDVI cannot separate shrub from grass, so chaparral reads as grass-open or mixed.
- **Who shares a label type.** The seven extended-assessment forest fires label the same thing: change a year after, summer to summer. Marshall, Woolsey and Shovel Creek are initial assessments, mapped 5–11 weeks after the fire, so their r and AUC score a different label. This, and not vegetation, is why they are not pooled with the seven (#124).
- **Correction:** Marshall's MTBS scenes are Sentinel-2, not Landsat (#118 updated).
- **Regrowth before our post window.** Most fires get 8–10 months between containment and our post scene: one winter and spring. Hermits Peak and Shovel Creek get about 13 months, a full growing season. At Hermits Peak, the parts burned in April–May also had the 2022 monsoon, and Shovel Creek is grass. These are the two fires where regrowth most blurs a year-later comparison. Woolsey's chaparral regrows in the winter rains (Dec–May), so its 8 months are also a full growing season. Months from containment are approximate where containment is (see that column).

**Can we evaluate without leaning on someone else's metric? (design discussion, 2026-12-02)**
Not with zero reference: something has to say which ground burned. But the reference can be much weaker than a continuous index. From most to least assumption:

| Reference | Assumes | Problem |
|---|---|---|
| dNBR (continuous), our severity label | Landsat index, MTBS's scene dates | Timing-sensitive (experiment 7, Marshall); near-copy of ΔNDVI (011) |
| MTBS classes 2–4, our extent label and Knezevic's | The same dNBR, thresholded | Same source |
| Perimeter only (inside vs outside) | Only where the fire was | MTBS perimeters are drawn on dNBR imagery; NIFC / CAL FIRE operational perimeters (infrared flights, GPS) are independent. Perimeters include unburned islands |
| Building damage inspections (CAL FIRE DINS, Boulder County for Marshall) | Ground survey of destroyed structures | Urban edge only; points, not area |

Knezevic's k-means is training-free, not reference-free: the clusters are graded against MTBS classes 2–4 vs 0. Its baseline is not 0.5: their pre-fire year (E−1) already scores 0.65, because the ground that later burns differs from its surroundings (fuel, terrain). The lift over E−1, not over 0.5, is the fire signal. Our change pairs remove that by differencing.

A cleaner experiment (post-conference): label = inside vs outside an independent perimeter, with 480 m buffers on both sides, no dNBR anywhere. Inputs = every image set: single years and pairs for AlphaEarth and TESSERA; summer and event-timed single images and pairs for Clay; the indices on the same dates. Scores, all training-free: k-means (k = 2) agreement and AUC of cosine distance, each reported as lift over the pre-fire input. It answers "which images separate burned from unburned ground" directly. It covers extent only: severity has no label-free route short of field plots (CBI) or BAER soil burn severity maps.

---

## 10. Open questions

Asked during the walkthrough, not tested. Not for the poster as claims.

- **Ring width.** Results at 1 km or 5 km rings are unknown; 2 km was inherited, not chosen (section 3).
- **Marshall's pre year.** Marshall's fire year (2021) is 99.5% pre-fire, more than Camp's 2018 (85%), yet Marshall's primary pair skips it (2020 → 2022) while Camp's uses it. The reason is not recorded in 002; Marshall cannot decide any verdict (107 tiles), so this changes no result.
- **AlphaEarth at Creek.** Creek is AlphaEarth's weakest large fire (severity r 0.687 primary), it improves with either fire-year pair (0.731, 0.779), and its beyond-NDVI Δr flips sign at 240 m. Not investigated.
- **Marshall's controls.** Marshall was a grass fire that burned into suburbs, so its ring is mostly housing, roads and grassland, which may change more from year to year than wildland. Marshall is also the outlier fire (107 tiles; leave-one-fire-out R² below zero). Whether its controls play a part is untested.

---

## 11. Still to come

- **Camp recovery** (#102), when it lands.
