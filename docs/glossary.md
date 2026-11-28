# Glossary

Project jargon, grouped by domain. Each entry says what the term means, and where it matters, how this project uses it. Add terms as they come up; keep entries short and link related terms in **bold**.

For "why did we do X?" questions (grid, ring, controls, metrics, the 018 expectation), see [`concepts.md`](concepts.md).

- [1. Fire hazard science](#1-fire-hazard-science)
- [2. Remote sensing and data products](#2-remote-sensing-and-data-products)
- [3. Engineering: our pipeline](#3-engineering-our-pipeline)
- [4. Modeling and evaluation](#4-modeling-and-evaluation)
- [5. Business and applications](#5-business-and-applications)

---

## 1. Fire hazard science

**Burned area** — *Did this place burn, and when?* A yes/no answer per pixel, often with a date. Says nothing about how badly. Produced by **burned-area products**.

**Burn severity** — *How badly did it burn?* The degree of change to vegetation and soil, measured after the fire (graded, e.g. low / moderate / high). Our labels (**MTBS**) measure severity. Not the same as **fire intensity**.

**Fire intensity** — Energy released *during* the fire (flame length, heat). Intense fires usually cause high severity, but the two are measured differently and at different times.

**Composite Burn Index (CBI)** — Field rating of severity (0–3) made by crews on plots after a fire. The ground truth that satellite severity indices are calibrated against.

**Ignition date** — The day a fire started. MTBS records one per fire; large fires keep burning for weeks to months after it (e.g. Dixie, Jul–Oct 2021), so different pixels burn on different days.

**Late-season fire** — A fire that ignites in November or December. Annual embeddings see only a few weeks after it, so they encode it weakly (Camp, 8 Nov 2018; Marshall, 30 Dec 2021).

**Unburned refugia (islands)** — Patches inside a fire perimeter that did not burn. Ecologically important as seed sources; usually smaller than 500 m, so lost at coarse resolution.

**Recovery** — Vegetation regrowth after a fire, tracked over years. Can return to the pre-fire state, plateau, or end in **type conversion** (e.g. forest → shrubland).

**Fire regime** — The typical pattern of fire in a place: how often, how large, how severe, which season.

**Wildland–urban interface (WUI)** — Where buildings meet or mix with flammable vegetation. Marshall (Colorado) was a WUI fire: grassland fire that spread house to house.

**Post-fire debris flow** — Fast mudslides off burned slopes during heavy rain. Hazard depends on burn severity, slope and rainfall.

---

## 2. Remote sensing and data products

### Sensors

| Sensor | Resolution | Revisit | Notes |
|---|---|---|---|
| **Landsat 8/9** | 30 m | 16 days each, 8 days combined | Optical. Source for MTBS and our NDVI |
| **Sentinel-2** | 10 m (key bands) | ~5 days | Optical. Input to AlphaEarth, TESSERA, Clay |
| **Sentinel-1** | ~10 m | ~6–12 days | Radar: sees through cloud and smoke |
| **HLS** (Harmonized Landsat Sentinel-2) | 30 m | ~2–3 days | NASA product that makes Landsat and Sentinel-2 interchangeable |
| **MODIS** (Terra, Aqua) | 250–500 m | Daily | Source for MCD64A1. Being succeeded by **VIIRS** |

**Spectral bands** — **Red** is absorbed by healthy leaves; **near-infrared (NIR)** is reflected strongly by healthy leaves; **shortwave infrared (SWIR)** responds to moisture, char and bare soil. Indices combine them.

### Indices

**NDVI (Normalized Difference Vegetation Index)**
- *Formula:* (NIR − Red) / (NIR + Red). Ranges −1 to 1. Bare soil ≈ 0.1–0.2, grass ≈ 0.3–0.5, dense forest ≈ 0.7–0.9.
- *What it measures:* how much green, photosynthesising vegetation is in the pixel. "Greenness."
- *How ours is made* (`src/data/export_ndvi.py`):
  1. Take every Landsat 8 and 9 surface-reflectance image from 1 June to 30 September of the year.
  2. Mask cloud, cloud shadow and snow using the QA band.
  3. Compute NDVI per image.
  4. Take the **median** per pixel → one growing-season NDVI value per 30 m pixel per year (a **median composite**).
  5. Take the median of those pixels within each 500 m **tile**.
- *How we use it:* the "is it just greenness?" baseline. Recovery curves from embeddings are compared with NDVI recovery (`recovery_comparison.py`).
- *Caveats:*
  - **Saturates** in dense canopy: a forest losing its understory can keep the same NDVI.
  - Blind to structure (tree vs shrub vs grass at the same greenness), moisture and char.
  - A Jun–Sep median discards timing; for fires inside the window (Dixie, Jul 2021) the value depends on what fraction of clear images came before vs after the burn.
  - Phenology and drought shift it year to year without any fire.

**NBR (Normalized Burn Ratio)** — (NIR − SWIR2) / (NIR + SWIR2). Like NDVI but uses SWIR, which rises sharply over char and dry soil, so it is more sensitive to fire.

**dNBR (differenced NBR)** — pre-fire NBR − post-fire NBR (usually ×1000). Large positive = severe burn; near 0 = no change; negative = greener than before.

**RdNBR (relative dNBR)** — dNBR scaled by pre-fire NBR, so sparse vegetation that burns completely scores as high as forest that burns completely.

### Reference data and products

**MTBS (Monitoring Trends in Burn Severity)**
- *Who:* joint USGS / US Forest Service program, US fires since 1984.
- *Which fires:* large ones only, above ~400 ha (1,000 acres) in the West and ~200 ha (500 acres) in the East.
- *How it's made, per fire:*
  1. An analyst picks one cloud-free Landsat image before the fire and one after (soon after for an *initial* assessment; the next growing season for an *extended* one).
  2. Computes **NBR** for each and then **dNBR** and **RdNBR**.
  3. Draws the perimeter on the dNBR image.
  4. Chooses per-fire thresholds that sort pixels into severity classes (expert judgement, informed by **CBI** plots where they exist).
- *Severity classes (`dnbr6`):*

  | Value | Class | Paper treats as |
  |---|---|---|
  | 0 | Background / outside mapped area | unburned |
  | 1 | Unburned to Low | unburned (ambiguous) |
  | 2 | Low | burned |
  | 3 | Moderate | burned |
  | 4 | High | burned |
  | 5 | Increased Greenness | unburned |
  | 6 | Non-processing mask (cloud, missing data) | excluded |

- *How we use it:* perimeters define the study area. On the canonical grid, `zonal_severity_a480.py` gives each 480 m tile its dNBR/RdNBR mean and median, class fractions `frac_c0`…`frac_c6`, `dnbr6_mode` and `burned_frac` (classes 2–4), the targets for Experiment 1 (decision 007). The legacy 500 m labels come from `zonal_severity.py`.
- *Fill and class 6:* −32768 in dNBR/RdNBR means no value (often water). Class 6 marks cloud or missing data; its pixels are left out of every label (decision 007).
- *Caveats:*
  - It is a spectral index plus human judgement, not field-measured damage. A spectral-index baseline has a built-in advantage against it.
  - Thresholds vary by fire, so classes are not perfectly comparable across fires.
  - Released with a lag (typically a year or more), US only.

**Burned-area product** — A map (usually global) of which pixels burned, often with burn date. Answers *where/when*, not *how badly*. Made by **dense time series** analysis.

**MCD64A1** — NASA MODIS burned-area product: monthly, global, 500 m, burn day per pixel. Free (in Earth Engine). Misses most fires under ~40 ha.

**GABAM (Global Annual Burned Area Map)** — 30 m annual burned area from Landsat (Long et al., 2019). Free; irregular years. In Knezevic et al.'s statewide California 2021 test (arXiv 2609.25731, Table 4) its omission error was 45.8%: it missed almost half of the reference burned area.

**FireCCI** — ESA burned-area product at 250 m, searches only near MODIS active-fire hotspots.

**Active-fire product (hotspots)** — Daily thermal detections of fires burning at overpass time (MODIS, VIIRS). Gives dates, not burned extent.

**CAL FIRE perimeters (FRAP)** — California's fire perimeter database, including fires too small for MTBS.

**EMSR** — Copernicus Emergency Management Service rapid-mapping products: burn perimeters for European emergencies.

### Products at a glance

| | What it answers | Resolution | Time step | Cost | Available | Effort to use |
|---|---|---|---|---|---|---|
| **MTBS** | How badly (severity classes, dNBR) | 30 m | Per fire | Free | 1+ yr lag, US, large fires | Download |
| **NDVI (ours)** | How green | 30 m → 500 m tiles | Annual (Jun–Sep) | Free (Earth Engine) | Any year | Export from Earth Engine |
| **MCD64A1** | Where + when burned | 500 m | Monthly | Free | Months | Download, filter |
| **GABAM** | Where burned | 30 m | Annual | Free | Selected years | Download, filter |
| **AlphaEarth** | General-purpose 64-d vector | 10 m | Annual, 2017–2024 | Free (Earth Engine) | After year ends | Need a downstream model |
| **TESSERA** | General-purpose 128-d vector | 10 m | Annual | Free (geotessera) | After year ends | Need a downstream model; ~13 GB per 10,000 km² per year |
| **Clay** | General-purpose vector per image patch | Depends on patch size (to confirm) | Per image you choose | Open weights; you pay compute | You run it | Run the model yourself |

### Ways of turning imagery into a fire signal

**Composite** — One image per period built by a fixed per-pixel rule, e.g. the **median** of all clear observations. Removes clouds but throws away *when* things happened.

**Bi-temporal** — Compare exactly two images: one before, one after (how MTBS and dNBR work). Requires knowing where and roughly when the fire was.

**Dense time series** — Use *every* available observation of each pixel and scan for a sudden break. How MCD64A1 finds fires without knowing where they are. Expensive at fine resolution.

**Event-based vs region-based** — *Event-based*: map a known fire from curated images. *Region-based*: find all burned area in a region and period without prior knowledge of fires.

**Temporal embedding** — An embedding that summarises a whole year of a pixel's observations in time order (TESSERA, AlphaEarth). Unlike a median composite, it can encode the *shape* of the year, including an abrupt break.

---

## 3. Engineering: our pipeline

**Perimeter** — MTBS fire boundary polygon (`{fire}_perimeter.geojson`). Defines which tiles exist.

**Bounding box (bbox)** — Rectangle around the perimeter plus a 2 km buffer (`{fire}_bbox.geojson`). Used only to choose which TESSERA tiles to download.

**Tile** — A 500 m × 500 m analysis cell. Each tile's value is the median (or mode, for `dnbr6`) of the pixels inside it: ~2,500 embedding pixels at 10 m, ~278 MTBS/Landsat pixels at 30 m.

**`tile_id`** — `{fire}_500_{col}_{row}`: a column/row *count* from the grid's own starting corner, not a location. Two grids built differently give the same `tile_id` to different ground.

**Grid origin** — The lower-left corner of the perimeter's bounds, where column 0 / row 0 starts.

**Degree grid** — AlphaEarth, NDVI and (via AlphaEarth) MTBS severity tiles. Steps of 500 m converted to degrees of longitude/latitude.

**UTM grid** — TESSERA tiles. Exact 500 m steps on the UTM map projection.

**UTM (Universal Transverse Mercator)** — Divides Earth into 60 zones, each a flat map in metres. Each of our fires sits in one zone (`get_utm_epsg()`).

**CRS / EPSG code** — Coordinate reference system: how coordinates map to places. EPSG:4326 is longitude/latitude; EPSG:326xx are UTM North zones.

**Grid convergence** — The angle between UTM "up" and true north. Grows with distance from the zone's central meridian (~0.2°–1.4° for our fires). One cause of the TESSERA grid rotation.

**Misregistration** — Two datasets that should describe the same ground don't. Our TESSERA tiles are misregistered against their MTBS labels (median offset 9 m Marshall to 658 m Dixie).

**Zonal statistics** — Summarising raster pixels inside each polygon (here: median dNBR per tile).

**Pooling** — Reducing a tile's many pixel vectors to one fixed-length vector, per dimension. The mean keeps the centre of the pixel distribution; std, min and max add its spread and extremes, so a patchy tile and a uniform tile with the same mean can be told apart. "Stats pooling" (min/max/mean/std) is what we store (decision 005).

**Mergeable statistic** — One whose partial results from separate pieces of data combine exactly into the result for the whole (mean, std, min, max via count, Σx, Σx², min, max). Lets extraction stream one source tile at a time, run in parallel, and build coarser tiles from finer ones. The median is not mergeable.

**E−1, E0, E+1** — Embedding years relative to the fire year: the year before, the fire year, the year after.

**Primary pair / sensitivity pair** — The main pre→post year pair per fire, and alternatives tested to check robustness (see CLAUDE.md).

**Fire-year condition** — Proposed: add year pairs that include E0 (e.g. Dixie 2020→2021) alongside the current pairs that skip it.

**Earth Engine (GEE) export** — AlphaEarth and NDVI values are computed in Google Earth Engine and exported to Google Drive as CSV, then ingested to parquet.

**geotessera** — Python library that downloads TESSERA embedding tiles to local disk.

**Interim cache** — `data/interim/{model}/`: per-step outputs (cosine, severity, merged). A step skips work if its output exists; `--force` reruns.

---

## 4. Modeling and evaluation

### Models

**Geospatial foundation model (GFM)** — A large model pre-trained on huge volumes of satellite data without labels (**self-supervised**), whose outputs (**embeddings**) are reused for many tasks.

**Embedding** — A vector of numbers summarising a pixel or patch. AlphaEarth: 64 numbers, unit length. TESSERA: 128 numbers. Similar places have similar vectors.

**AlphaEarth Foundations** — Google DeepMind. Sentinel-1/2 and Landsat inputs, plus other data as training targets. Patch-based, so each 10 m pixel carries ~1 km of surrounding context.

**TESSERA** — University of Cambridge. Encodes each pixel's own Sentinel-1/2 time series (v1 samples 40 observations per pixel per year).

**Clay** — Open-weights foundation model that encodes image chips into per-patch embeddings. No global precomputed annual product; we run it ourselves.

**Upstream / downstream** — *Upstream*: work done once by the embedding producer (reading every observation, cloud handling, temporal reasoning). *Downstream*: the small model a user trains on top of the embeddings.

**Linear probe** — A linear model (e.g. logistic regression) on frozen embeddings. Tests whether information is directly readable.

**Logistic regression** — Linear model outputting a probability. Trained by minimising **binary cross-entropy**. Fast, CPU-only.

**Random forest (RF)** — Many decision trees voting. Captures non-linear patterns; trained by greedy splits (no gradient loss).

**U-Net** — Convolutional network for **segmentation**: an encoder shrinks the image to capture context, a decoder expands it back to a per-pixel map, with skip connections carrying detail. Needs a GPU.

**Siamese / bi-temporal (dual-temporal) network** — Takes a before and an after image through a shared encoder and compares their features.

**Two-stage (cascade) pipeline** — A cheap model flags candidates everywhere; an expensive model examines only the candidates.

**Cosine distance** — 1 − cosine similarity between two vectors: 0 = same direction (no change), larger = more change. Our training-free change score between pre- and post-fire embeddings.

**PCA (principal component analysis)** — Rotates data onto the few directions that carry the most variation; used to visualise and compress embeddings.

### Labels and training

**Refined mask** — Knezevic et al.'s (arXiv 2609.25731, Section 2.2) burned/unburned label per pixel: MTBS severity classes 2–4 = burned (1); 0, 1 and 5 = unburned (0). It rebuilds the HLS Burn Scars benchmark labels from the MTBS severity mosaics, because MTBS perimeters can contain unburned or ambiguous ground. It does not mention class 6; excluding class 6 is our own rule (decision 007).

**Single-fire vs annual-fire labels** — Label only the target fire, or the union of every fire that year in the image chip. Annual embeddings see every fire in the year, so the annual version is fairer.

**Binary cross-entropy (BCE)** — Penalises confident wrong probabilities per pixel. Shared by logistic regression and U-Net.

**Dice loss** — Penalises poor overlap between predicted and true burned regions as a whole; helps when burned pixels are rare.

**Class imbalance / balanced sampling** — When one class dominates (most pixels are unburned), sample equal numbers of each class for training, or weight the rare class.

**Label noise** — Errors in labels themselves (e.g. one ignition date assigned to every pixel of a fire that burned for weeks).

### Metrics

**Precision** — Of pixels predicted burned, the share that really burned. 1 − precision = **commission error** (false alarms).

**Recall** — Of pixels that really burned, the share predicted burned. 1 − recall = **omission error** (misses).

**F1** — Harmonic mean of precision and recall (0–1). High only if both are high.

**IoU (intersection over union)** — Overlap area ÷ combined area of prediction and truth. Stricter than F1.

**Fire-level detection** — A fire counts as detected if any predicted burned patch overlaps it. Lenient; favours products that flag more area.

**MAE (mean absolute error)** — Average size of errors, in the target's units (e.g. days).

**Pearson r / Spearman ρ** — Correlation on raw values / on ranks. ρ is robust to non-linear but monotonic relationships.

**Spatially blocked cross-validation** — Split train and test by geographic block, not randomly, so nearby (and therefore similar) pixels don't leak between them.

**Zero-shot transfer** — Applying a model to a new region or period with no retraining on it.

**MAUP (modifiable areal unit problem)** — Results change with the size and placement of the spatial units. Coarser aggregation usually inflates correlations, so r at 500 m is not comparable to r at 30 m.

**Variance retained** — Share of pixel-level variation (e.g. in dNBR) that survives averaging into tiles; ~53–62% at 500 m for our fires.

---

## 5. Business and applications

**Hazard, exposure, vulnerability** — Risk = how likely and intense a fire is (*hazard*) × what is in its path (*exposure*) × how much damage it would do (*vulnerability*). Pre-fire severity prediction informs vulnerability of the landscape, not ignition likelihood.

**Catastrophe (cat) model** — Simulation used by insurers to estimate losses from many possible events. Calibrated on historical fire footprints.

**Underwriting** — Deciding whether, and at what price, to insure a property. The largest commercial use of pre-fire risk.

**Carbon accounting** — Counting emissions and removals: national greenhouse-gas inventories, corporate reporting. Fire emissions depend on area burned *and* severity.

**Carbon offset reversal / buffer pool** — When a forest carbon project burns, its credited carbon is lost (a reversal) and is covered from a pooled reserve of credits. Requires mapping burned extent and severity inside project areas.

**EUDR (EU Deforestation Regulation)** — Requires proof that commodities do not come from land deforested after 31 Dec 2020, including clearing by fire. Needs burned area *and* timing.

**BAER (Burned Area Emergency Response)** — US federal teams that assess post-fire hazards (erosion, debris flows) within weeks of containment, using rapid severity maps. Annual embeddings are too late for this.

**Restoration monitoring** — Tracking whether replanting or natural regrowth is succeeding over years; fits annual embeddings well since latency does not matter.

**Latency** — Delay between an event and the data describing it. Annual embeddings exist only after the year ends: suited to retrospective analysis, not emergency response.

**Calendar-year window** — Annual embeddings summarise 1 Jan–31 Dec. This suits fire seasons in the middle of the year (California, Jul–Oct) but not seasons that cross New Year (southern Australia, Dec–Feb), where many fires land in the weakly encoded last weeks of a window. Users cannot re-window a precomputed product.

### Use cases and how we are positioned

Four questions a user can ask of a fire, what they are worth, and where this project stands. Burned area (*where*) is covered by Knezevic et al. (arXiv 2609.25731: burned-area mapping from TESSERA and AlphaEarth annual embeddings), the TESSERA paper's own burned-area test (Feng et al., arXiv 2506.20380) and existing products, so it is not listed.

| Question | What we have | What a paying user needs | Gap / fit |
|---|---|---|---|
| **Severity**: how badly did it burn? | Experiment 1: pre/post embedding cosine distance vs MTBS dNBR at 500 m, 5 fires. AlphaEarth r = 0.72–0.88. TESSERA comparison invalid until the grid is fixed | Carbon loss (severity × pre-fire biomass); post-fire debris-flow risk (severity at ~30 m on steep slopes); BAER rehabilitation maps within weeks | Embeddings arrive after the year ends, so emergency response is out. 500 m loses steep-slope detail. No biomass layer. **Role: foundation, not product.** Strongest claim is "a severity proxy where MTBS doesn't exist" (outside the US, small fires), which needs the grid fix, fire-year pairs and cross-ecosystem transfer |
| **Recovery**: what happens next? | `recovery_trajectory.py`, `recovery_comparison.py`. Camp has 6 post-fire years. NDVI baseline | Restoration monitoring; carbon-project regrowth; detecting type conversion (forest → shrub) | Latency doesn't matter: **best fit for embeddings, and neither Knezevic et al. nor the TESSERA paper studies it.** Missing: unburned controls (drought confounds recovery) and an independent recovery target (e.g. fractional vegetation cover, land-cover change) so embedding-vs-NDVI disagreements can be judged |
| **Pre-fire prediction**: how bad would it be? | Nothing coded (Experiment 2) | Underwriting and cat models: expected loss = likelihood × damage × value, usually per building | Experiment 2 predicts *severity given a fire happens*, at landscape scale: only the middle term. Burn-day wind drives severity and is invisible to pre-fire embeddings (Camp and Marshall were wind-driven). One training fire is thin. Closest prior work: Berg & Leyk 2026 (`docs/papers/`), Clay embeddings + property data → per-building exposure in Colorado. **Scope honestly or reframe** |
| **Timing**: when did it burn? | Nothing coded; ignition dates for our fires are known from MTBS | Burn-ban enforcement; EUDR before/after-cutoff proof; seasonal emissions modelling; matching a scar to a claim or reported event | Active-fire products already date large fires daily, and a mean absolute error of 13 days (Knezevic et al., Section 4.6: TESSERA, fires with burned-area recall > 0.8; 22 days across all fires) is coarse; the value is for small fires that hotspot products miss, which we don't study. **Not an aim for us.** Useful as an input: per-pixel burn date (from MCD64A1 or VIIRS) tells us how much post-fire time each pixel's E0 embedding contains, a covariate if we add the fire-year condition |
