# 003: Clay input imagery: recipe, choice rule, model inputs

**Status:** Proposed
**Date:** 2026-11-18 · **Issue:** #24

## Context

Clay v1.5 embeds one multispectral image. AlphaEarth and TESSERA arrive as annual embeddings, so for Clay we must define what "year Y" means as an image. That choice changes every Clay number, and a change after #25 means re-running inference.

**How Clay was trained** (checked in Clay's code on 2026-11-18; evidence comment "Evidence behind the Clay input recipe" on #24):

| Item | Value | Source |
|---|---|---|
| Training imagery | **Single Sentinel-2 L2A scenes**, not composites: per MGRS tile, 2 random years 2018–2023, the least-cloudy scene per quarter, kept only if scene cloud cover ≤ 0.75% | `stacchip/processors/sentinel_2_processor.py` (`ABSOLUTE_CLOUD_COVER_FILTER = 0.75`, sorted by `eo:cloud_cover`) |
| Bands (order) | blue, green, red, rededge1, rededge2, rededge3, nir, nir08, swir16, swir22 (B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12) | `configs/metadata.yaml` `sentinel-2-l2a.band_order`; `stacchip/processors/prechip.py` `S2_BANDS` |
| 20 m bands to 10 m | **Nearest neighbour**, an integer 2× upsample on the scene's own grid (each 20 m pixel becomes 2 × 2 identical 10 m pixels) | `stacchip/chipper.py` `get_pixels_for_asset`: `src.read(out_shape=(…, 256, 256), resampling=Resampling.nearest)` |
| Scale | Raw L2A digital numbers (0–10000 reflectance scale); the 2022 +1000 offset was never removed, so training mixed data with and without it | Clay issue #94 |
| Normalisation | `(x − mean) / std` per band (`torchvision v2.Normalize`), on raw DN | `claymodel/datamodule.py`; values below |
| Chip / patch | 256 × 256 px chips, 8 × 8 px patches → 32 × 32 = 1,024 patch tokens of 80 m at 10 m GSD; embedding dimension 1,024 (model size large) | `configs/config.yaml` (`size: 256`, `patch_size: 8`, `model_size: large`) |
| GSD | 10 m for `sentinel-2-l2a`; GSD scales the positional encoding | `metadata.yaml`; `claymodel/utils.posemb_sincos_2d_with_gsd` |
| Time, lat/lon | 4 + 4 values (sin/cos of week and hour; normalised lat/lon) appended to every patch encoding. No year term. **Training zeroed both together for 20% of chips** | `claymodel/model.py` `add_encodings`; `claymodel/datamodule.py` L81–84 |

`metadata.yaml` `sentinel-2-l2a` constants (used exactly as published):

| Band | blue | green | red | rededge1 | rededge2 | rededge3 | nir | nir08 | swir16 | swir22 |
|---|---|---|---|---|---|---|---|---|---|---|
| Mean | 1105 | 1355 | 1552 | 1887 | 2422 | 2630 | 2743 | 2785 | 2388 | 1835 |
| Std | 1809 | 1757 | 1888 | 1870 | 1732 | 1697 | 1742 | 1648 | 1470 | 1379 |
| Wavelength (µm) | 0.493 | 0.560 | 0.665 | 0.704 | 0.740 | 0.783 | 0.842 | 0.865 | 1.610 | 2.190 |

**Precomputed Clay embeddings do not fit.** Stewart et al., *Earth Embeddings* (arXiv 2608.03410, Table 2): the published Clay Sentinel products are 2.56–5.12 km per embedding, and the global v1.5 product starts in 2024. The TerraBit corpus (`geospatialml/terrabit/clay-v1_5-binary-sentinel-2`) was checked on 2026-11-18: 2024 and 2025 only, ~2.56 km chips, 1024-d binarised, no licence stated (spike comment on #24). Our primary years are 2018–2023 and our tiles are 480 m.

**Composites are untested for Clay.** Every Clay product is per scene, and no one has published a composite-vs-scene comparison. A median composite matches decision 006 and NDVI, but is out of Clay's training distribution. A single scene matches training but inherits that day's cloud and smoke, and Clay's own fire demo found clouds move embeddings about as much as the fire. We therefore pre-register a rule that picks between the two from data availability alone.

## Decision

### Imagery

`COPERNICUS/S2_SR_HARMONIZED`, the 10 bands above, raw 0–10000 scale (harmonized: the 2022 offset is removed, which stays inside the range Clay saw). Two candidate recipes per fire-year:

| | Recipe | Definition |
|---|---|---|
| **A** | Date-matched single scene | One acquisition date (all granules from that date mosaicked; one datatake) within **±30 days of the target day-of-year**, with **≥ 95% of ring pixels clear** under the mask |
| **B** | Jun–Sep median | 1 June – 30 September (`filterDate(Jun 1, Oct 1)`), per-pixel, per-band median of clear observations (decision 006) |

Target day-of-year, from the MTBS scene dates in decision 006 (the same target in the pre and post year):

| Fire | MTBS pre / post scene | Target | Note |
|---|---|---|---|
| Camp | 2018-07-19 / 2019-07-22 | 20 Jul | |
| Creek | 2020-08-27 / 2021-08-30 | 28 Aug | |
| Dixie | 2020-07-08 / 2022-07-14 | 10 Jul | |
| Marshall | 2019-03-10 / 2022-03-14 | **15 Jul** | MTBS scenes are March; summer chosen to match the other fires and decision 006 |
| Hermits Peak | 2020-09-13 / 2023-09-06 | 10 Sep | |

**Clear pixel:** defined in the section "Cloud and smoke mask" below. A ring pixel with no Sentinel-2 data on a date counts as not clear.

**Ring pixels:** 10 m pixels inside the fire's grid tiles (`load_grid(fire)`, the 2 km ring of decision 001), transformed to the fire's UTM zone.

**Recipe A qualifies for a fire** if there is a pre-year date and a post-year date that both qualify (≥ 95% clear, within ±30 days of the target) and lie **within 30 days of each other by day-of-year**. If several pairs qualify, take the pair with the highest lower clear fraction (`min(clear_pre, clear_post)`); break ties by the smaller day-of-year gap, then by closeness to the target.

### Choice rule (pre-registered; uses no labels and no Clay output)

- If recipe A qualifies for **all 5 fires** (all 10 primary fire-years), use **A for every fire**; otherwise use **B for every fire**. Recipes are never mixed across fires.
- **Camp runs with both A and B** regardless, as a sensitivity result. If A does not qualify at Camp, Camp's A pair is its best pair by the same ordering, reported with its clear fractions.
- The rule is not chosen by control-tile stability: a median averages ~20 dates, so it would win that test whatever Clay does.
- The inventory that applies the rule is posted on #24 and summarised under "Outcome" below before any imagery is used.

### Cloud and smoke mask

_To be defined and measured before the inventory runs (next commit on this PR)._

### Extent, grid and export

| Item | Value |
|---|---|
| CRS | The fire's UTM zone (`utils.get_utm_epsg`): Camp, Dixie EPSG:32610; Creek EPSG:32611; Marshall, Hermits Peak EPSG:32613. Granules from a neighbouring zone (Dixie's eastern edge) are reprojected with nearest neighbour |
| Pixel grid | 10 m, origin on a **multiple of 20 m** in UTM, i.e. on the Sentinel-2 granule lattice, so each 20 m band pixel becomes exactly 2 × 2 export pixels (Earth Engine's default nearest neighbour; matches stacchip) |
| Extent | Bounds of the ring tiles in UTM, plus **2,560 m (one chip)** on each side; upper-left corner snapped outward to 20 m, and width and height rounded **up to a multiple of 256 px**. Never a box drawn in Albers (gotchas) |
| Chip lattice | Origin = the image's upper-left pixel; chips of 256 px on that lattice. The same lattice is reused for every year and both recipes of a fire, so a ground point sits at the same chip position pre and post. Chip step (overlap) is set in #25 and must be a divisor of 256 |
| Data type | `uint16`, band names as in `band_order`, plus one QA band: `n_obs` (recipe B: clear observations per pixel) or `clear` (recipe A: 1 clear, 0 not) |
| Nodata | 0 in all spectral bands (no clear observation, or outside the swath) |
| Files | Cloud-optimised GeoTIFF to `gs://geo-embeddings-clay-usw1/s2_composites/{fire}_{year}_{recipe}/`, split by Earth Engine into parts of 5,120 px (20 chips) so part edges fall on the chip lattice |
| Manifest | One row per image: fire, year, recipe, date(s), path(s), CRS, transform, bounds, width, height, clear fraction over the ring, mean `n_obs`, size. In the bucket (`s2_composites/manifest.csv`) and in `data/processed/clay_inputs/manifest.csv` |

### Model inputs (for #25)

- Normalise with the `metadata.yaml` means and stds above, on raw DN, with no other rescaling.
- `time` and `latlon` **all zeros**. This is what Clay saw for 20% of training chips, and it avoids injecting a week-of-year difference that is a property of the date rather than the land (recipe B has no single date at all).
- `gsd = 10`; wavelengths from `metadata.yaml`.
- Use **patch tokens** (80 m), not the class token, and drop the outermost ring of patch tokens of each chip before blending overlapping chips (corner patches see less context, Clay discussion #308). They go to #26 for pooling onto the grid.

### Check (reported in #25)

Report the spread of cosine similarity between patch tokens within a chip. Clay v0 had a minimum of 0.999 (Clay discussion #67). If v1.5 is close to that, the 80 m tokens mostly carry 2.56 km chip context, which is a caveat for 480 m tiles.

## Outcome

_Filled in from the clear-date inventory before any imagery is used._

## Alternatives considered

- **Recipe B for every fire, unconditionally.** Same window as NDVI and the most robust to clouds and smoke, but untested for Clay and outside its training distribution. Kept as the fallback in the rule, and run at Camp regardless.
- **Recipe A for every fire, unconditionally.** Matches training, but a single date with residual cloud or smoke could move embeddings as much as the fire. The 95% threshold guards against that.
- **Mix recipes per fire** (A where it qualifies). Makes cross-fire comparisons depend on the recipe; rejected.
- **Choose by control-tile stability** (lowest pre/post embedding change on unburned tiles). Biased towards the median by construction (see above).
- **Medoid composite** (the whole observation closest to the median spectrum, so all bands come from one date). Closer to a real scene than a per-band median; not used by decision 006 or by the two 2026 Clay composite studies, and costlier to explain. Not pursued.
- **Real time and lat/lon.** In distribution for 80% of training chips, but recipe B has no date, and a week-of-year term would differ between pre and post images for reasons unrelated to the fire.
- **Bilinear resampling of 20 m bands.** Smoother, but not what Clay saw in training.
- **Precomputed Clay embeddings** (Clay v0/v1.5 products, TerraBit). Wrong years or resolution (Context).

## Consequences

- #25 runs only the chosen recipe for the 8 non-Camp fire-years, and both recipes at Camp, with the model inputs above.
- #25 must cut chips from the image origin, so the lattice is shared across years.
- The recipe is a property of the Clay results; the poster states which one was used and why. If B is chosen, the caveat is that Clay has never been tested on composites; Camp's A vs B result shows how much that matters.
- Recipe A images carry one date's illumination and phenology; recipe B mixes dates per band.
- Marshall's Clay input (July) and its MTBS labels (March) describe different seasons (as in 006).
