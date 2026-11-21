# 003: Clay input imagery: recipe, choice rule, model inputs

**Status:** Accepted (2026-11-18) · **Amended by:** [010](010-clay-inference.md) (chip step, blend, precision, output format; nodata = any spectral band 0); [014](014-event-timed-clay-pair.md) (event-timed pair at Camp, recipes `Epre`/`Epost`)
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

### Rules at a glance

| Rule | Value | Used by |
|---|---|---|
| Recipe | **A (date-matched single scene) for every fire**, chosen by the pre-registered rule; Camp also runs **B** (Jun–Sep median) as a sensitivity result. Never mix recipes across fires | #25, #26 |
| Dates (A) | Camp 2018-07-24 / 2019-07-24; Creek 2019-09-24 / 2021-09-13; Dixie 2020-07-18 / 2022-07-13; Marshall 2020-07-02 / 2022-07-02; Hermits Peak 2021-09-20 / 2023-09-20 (Outcome) | #25 |
| Inputs | `gs://geo-embeddings-clay-usw1/s2_composites/{fire}_{year}_{recipe}/`, listed in `s2_composites/manifest.csv`; 10 spectral bands in Clay `band_order` + QA band (`clear` for A, `n_obs` for B), uint16, nodata 0 | #25 |
| Chip lattice | 256 px chips from the image's upper-left pixel, the same lattice for every year and recipe of a fire; overlap step a divisor of 256 | #25 |
| Model inputs | Raw DN normalised with `metadata.yaml` `sentinel-2-l2a` means/stds; `time` and `latlon` all zeros; `gsd = 10`; `metadata.yaml` wavelengths | #25 |
| Tokens | Patch tokens (80 m), not the class token; drop the outermost token ring of each chip before blending overlaps | #25, #26 |
| Nodata | Fill nodata pixels with the band mean before normalising; **drop every patch token with any nodata pixel**; skip chips with no valid pixels; keep each patch's `clear` fraction (A) or mean `n_obs` (B) | #25, #26 |
| Check | Spread of within-chip patch-token cosine similarity, reported on #23 | #25 |

### Imagery

`COPERNICUS/S2_SR_HARMONIZED`, the 10 bands above, raw 0–10000 scale (harmonized: the 2022 offset is removed, which stays inside the range Clay saw). Two candidate recipes per fire-year:

| | Recipe | Definition |
|---|---|---|
| **A** | Date-matched single scene | One acquisition date (all granules from that date mosaicked; one datatake) within **±30 days of the target day-of-year**, with **≥ 95% of ring pixels clear** under the mask (evaluated at 20 m, SCL's native resolution). Cloudy pixels keep their values, as in Clay's training scenes; the `clear` band records them |
| **B** | Jun–Sep median | 1 June – 30 September (`filterDate(Jun 1, Oct 1)`), per-pixel, per-band median of clear observations, one per acquisition date (decision 006) |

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

> **Amended by [014](014-event-timed-clay-pair.md):** an event-timed Camp pair (just before ignition, just after containment) as a sensitivity product, with its own date rule.

### Choice rule (pre-registered; uses no labels and no Clay output)

- If recipe A qualifies for **all 5 fires** (all 10 primary fire-years), use **A for every fire**; otherwise use **B for every fire**. Recipes are never mixed across fires.
- **Camp runs with both A and B** regardless, as a sensitivity result. If A does not qualify at Camp, Camp's A pair is its best pair by the same ordering, reported with its clear fractions.
- The rule is not chosen by control-tile stability: a median averages ~20 dates, so it would win that test whatever Clay does.
- The inventory that applies the rule is posted on #24 and summarised under "Outcome" below before any imagery is used.

### Cloud and smoke mask

A pixel is **clear** on a date when all four hold (`export_s2_clay.clear`):

| Rule | Value | Why |
|---|---|---|
| Data | All 10 bands present | Swath edges and nodata |
| SCL | Not 0 (no data), 1 (saturated/defective), 3 (cloud shadow), 8, 9 (cloud medium/high), 10 (cirrus), 11 (snow) | Sen2Cor scene classification; water (6) is kept, as in 006 |
| Cloud Score+ | `cs_cdf ≥ 0.60` (`GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`) | Google's recommended range is 0.5–0.65. It catches thin cloud, cloud edges and some haze that SCL misses |
| Smoke | Sen2Cor aerosol optical thickness `AOT × 0.001 ≤ 0.30` | Sentinel-2 equivalent of 006's Landsat high-aerosol mask (see below) |

**Smoke threshold.** On clean summer dates, the 90th percentile of AOT over SCL-clear ring pixels is 0.11–0.25 at Dixie 2020 and Camp 2018. On known smoke dates it reaches 0.4–0.8: Dixie 17 Aug – 16 Sep 2020, Marshall 21–24 Aug 2020 (Colorado fires), and Camp 29 Jul – 18 Aug 2018 (Carr and Mendocino Complex smoke). In semi-arid scenes without dark vegetation, Sen2Cor falls back to a nearly uniform AOT per scene, so at Marshall the rule removes whole dates rather than pixels. A cutoff of 0.5 would leave visibly hazy pixels on 6 and 16 Sep 2020 at Dixie. 0.3 sits just above the clean-air range. The numeric AOT cutoff behind Landsat's "high" level could not be confirmed from the product guide, so this threshold is set from the Sentinel-2 data, not copied from Landsat.

Measured with `python src/data/export_s2_clay.py --mask-report` (60 m sample over the ring, Jun 1 – Sep 30, one mosaic per acquisition date):

| Fire-year | Dates | Cloud Score+ removes, beyond SCL | Smoke rule removes, of cloud-clear observations |
|---|---|---|---|
| Dixie 2020 (pre-fire, smoke) | 48 | 2.2% | 6.1% (Landsat high-aerosol, 006: 14.1%) |
| Marshall 2020 (pre-fire, smoke) | 49 | 5.1% | 18.3% |

**Burned ground is not systematically masked.** Share of clear observations removed by AOT > 0.3, clean burned tiles (`frac_in_perimeter == 1`) vs clean controls (`frac_in_perimeter == 0`, ≥ 480 m out), summed per granule at 60 m:

| Fire-year | Burned | Control |
|---|---|---|
| Dixie 2020 | 5.8% | 7.8% |
| Dixie 2022 | 0.4% | 1.3% |
| Camp 2019 | 1.0% | 1.3% |
| Creek 2021 | 3.2% | 4.7% |
| Marshall 2022 | 3.5% | 3.4% |
| Hermits Peak 2023 | 0.2% | 0.2% |

**One observation per date.** Neighbouring MGRS granules overlap by about 10 km. Recipe B and every count use one mosaic per acquisition date, so a date in an overlap is not counted twice in the median or in `n_obs`.

### Extent, grid and export

| Item | Value |
|---|---|
| CRS | The fire's UTM zone (`utils.get_utm_epsg`): Camp, Dixie EPSG:32610; Creek EPSG:32611; Marshall, Hermits Peak EPSG:32613. Granules from a neighbouring zone (Dixie's eastern edge) are reprojected with nearest neighbour |
| Pixel grid | 10 m, origin on a **multiple of 20 m** in UTM, i.e. on the Sentinel-2 granule lattice, so each 20 m band pixel becomes exactly 2 × 2 export pixels (Earth Engine's default nearest neighbour; matches stacchip) |
| Extent | Bounds of the ring tiles in UTM, plus **2,560 m (one chip)** on each side; upper-left corner snapped outward to 20 m, and width and height rounded **up to a multiple of 256 px**. Never a box drawn in Albers (gotchas) |
| Chip lattice | Origin = the image's upper-left pixel; chips of 256 px on that lattice. The same lattice is reused for every year and both recipes of a fire, so a ground point sits at the same chip position pre and post. Chip step (overlap) is set in #25 and must be a divisor of 256 |
| Data type | `uint16`, band names as in `band_order`, plus one QA band: `n_obs` (recipe B: clear observations per pixel) or `clear` (recipe A: 1 clear, 0 not) |
| Nodata | 0 in all spectral bands (recipe B: no clear observation; both: outside the swath). Valid reflectances are clamped to ≥ 1 so a real 0 cannot read as nodata |
| Files | Cloud-optimised GeoTIFF to `gs://geo-embeddings-clay-usw1/s2_composites/{fire}_{year}_{recipe}/`, split by Earth Engine into parts of 5,120 px (20 chips) so part edges fall on the chip lattice |
| Manifest | One row per image: fire, year, recipe, date(s), path(s), CRS, transform, bounds, width, height, clear fraction over the ring, mean `n_obs`, size. In the bucket (`s2_composites/manifest.csv`) and in `data/processed/clay_inputs/manifest.csv` |

> **Amended by [010](010-clay-inference.md):** the export masks bands individually, so a pixel is nodata when **any** spectral band is 0, not all.

### Model inputs (for #25)

- Normalise with the `metadata.yaml` means and stds above, on raw DN, with no other rescaling.
- `time` and `latlon` **all zeros**. This is what Clay saw for 20% of training chips, and it avoids injecting a week-of-year difference that is a property of the date rather than the land (recipe B has no single date at all).
- `gsd = 10`; wavelengths from `metadata.yaml`.
- Use **patch tokens** (80 m), not the class token, and drop the outermost ring of patch tokens of each chip before blending overlapping chips (corner patches see less context, Clay discussion #308). They go to #26 for pooling onto the grid.
- **Nodata in chips** (a pixel is nodata when its spectral bands are 0: outside the swath, or no clear observation in recipe B). Chips are cut on the fixed lattice regardless; dates are never changed to avoid nodata.
  - Before normalising, fill nodata pixels with the band's `metadata.yaml` mean, so they enter the encoder as 0 after normalisation rather than as an extreme value that attention spreads to the rest of the chip.
  - **Drop every patch token whose 8 × 8 pixels include any nodata.** Skip chips with no valid pixels.
  - Write each kept patch's `clear` fraction (recipe A) or mean `n_obs` (recipe B) next to its token, so #26 can count and report patches per grid tile. A grid tile with fewer patches than usual is visible there, not silently filled.
  - This matters at Marshall (see Outcome) and anywhere recipe B has pixels with no clear observation.

> **Amended by [010](010-clay-inference.md):** chip step 64 px (75% overlap), Hann-weighted blend of the inner 30 × 30 tokens, bf16, Zarr output.

### Check (reported in #25)

Report the spread of cosine similarity between patch tokens within a chip. Clay v0 had a minimum of 0.999 (Clay discussion #67). If v1.5 is close to that, the 80 m tokens mostly carry 2.56 km chip context, which is a caveat for 480 m tiles.

## Outcome

**Recipe A qualifies at all 5 fires, so recipe A is used for every fire** (clear-date inventory, 2026-11-18, `python src/data/export_s2_clay.py --inventory`, posted on #24). The rule and mask were committed before the inventory ran (ee908e3, 92465e4).

| Fire | Pre date (offset, clear) | Post date (offset, clear) | Gap | Qualifying dates pre / post |
|---|---|---|---|---|
| Camp | 2018-07-24 (+4 d, 100.00%) | 2019-07-24 (+4 d, 100.00%) | 0 d | 7 / 10 of 12 |
| Creek | 2019-09-24 (+27 d, 99.98%) | 2021-09-13 (+16 d, 100.00%) | 11 d | 9 / 8 of 12 |
| Dixie | 2020-07-18 (+8 d, 99.99%) | 2022-07-13 (+3 d, 99.97%) | 5 d | 8 / 7 of 25 |
| Marshall | 2020-07-02 (−13 d, 100.00%) | 2022-07-02 (−13 d, 100.00%) | 0 d | 13 / 13 of 25 |
| Hermits Peak | 2021-09-20 (+10 d, 99.72%) | 2023-09-20 (+10 d, 100.00%) | 0 d | **1** / 4 of 25 |

- Hermits Peak 2021 has only one qualifying date, so recipe A had the least margin there.
- Because clear fraction ranks above closeness, Creek's pre date is +27 d from the target: it is 0.01% clearer than dates nearer 28 Aug.
- Quick-looks of the exported recipe A images (`results/clay_inputs/quicklooks/`):
  - Camp, Creek and Dixie are clean, and the burn scars are visible in the post images.
  - **Marshall** (both dates, the same orbit): the swath edge leaves a nodata wedge in the western margin, about 1.6 km from the ring. The ring is 100% covered, but chips at its NW edge contain nodata. The dates stay as the rule chose them (changing them after looking at the images would break the pre-registration); the nodata patch rule in Model inputs handles it.
  - **Hermits Peak 2021**: small cumulus clouds and their shadows at the ring's NE corner and on its eastern edge (0.28% of the ring), flagged by the `clear` band.
  - **Hermits Peak 2023**: a smoke plume in the western margin, outside the ring.
- Recipe B images (all 10 fire-years) show no visible cloud or smoke. Other orbits fill Marshall's wedge. Pixels with no clear observation (nodata) are rare:

  | Recipe B | Ring nodata | Frame nodata | Lowest `n_obs` in the ring |
  |---|---|---|---|
  | Creek 2019 | 0.017% | 0.25% (specks over bright granite, north edge) | 0 |
  | Dixie 2020 | 0.0001% | 0.0001% | 0 |
  | Other 8 fire-years | 0 | ≤ 0.002% | 2 (Dixie 2022, Hermits Peak 2021) to 22 |
- Sizes: 20 images, 28.1 GB in the bucket. Recipe A is 13.9 GB, recipe B 14.2 GB; Dixie is 3.9 GB per image in 9 files. LZW barely compresses reflectance, and the overviews add about a third. The bucket is in the same region as the GPU VM, so #25 reads it at no transfer cost.
- Camp is exported with both A and B, as pre-registered. B is also exported for the other fire-years as a spare; #25 runs only A outside Camp.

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
- #25 fills and drops nodata patches as in Model inputs. At Marshall a few grid tiles at the ring's NW edge get fewer patches. #26 reports patches per tile, so analysis can filter on it.
- The recipe is a property of the Clay results; the poster states which one was used and why. If B is chosen, the caveat is that Clay has never been tested on composites; Camp's A vs B result shows how much that matters.
- Recipe A images carry one date's illumination and phenology; recipe B mixes dates per band.
- Marshall's Clay input (July) and its MTBS labels (March) describe different seasons (as in 006).
