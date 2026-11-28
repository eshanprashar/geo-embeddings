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
8. [Open questions](#8-open-questions)
9. [Still to come](#9-still-to-come)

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

MTBS dNBR is a 30 m Landsat-based index from one chosen pre-fire and one post-fire scene. Sections 2–4 cover *where*; section 9 lists *when* as the next topic.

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

Fewer controls mean wider confidence intervals, and the remaining ones would sit where fire effects are most likely. A much wider ring brings back the box's problem: controls from a different landscape. Sensitivity to ring width is untested (section 8).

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

## 8. Open questions

Asked during the walkthrough, not tested. Not for the poster as claims.

- **Ring width.** Results at 1 km or 5 km rings are unknown; 2 km was inherited, not chosen (section 3).
- **Marshall's controls.** Marshall was a grass fire that burned into suburbs, so its ring is mostly housing, roads and grassland, which may change more from year to year than wildland. Marshall is also the outlier fire (107 tiles; leave-one-fire-out R² below zero). Whether its controls play a part is untested.

---

## 9. Still to come

- **Timing:** which dates each product sees as "pre" and "post" (calendar-year embeddings, Clay's chosen scenes, MTBS's scene pair), and what that does to late-season fires (Camp, Marshall).
- **Experiments**, one section each: extent (013), trained leave-one-fire-out (004), beyond NDVI (011, 015), fire year (002), event-timed Clay pair (016), held-out fires (017), 240 m (018, results above).
