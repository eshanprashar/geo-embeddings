# 015: Same-scene Sentinel-2 index control for Clay's beyond-NDVI gain

**Status:** Accepted (2026-11-21)
**Date:** 2026-11-21 · **Issue:** #78 · **Builds on:** 001 (grid, output contract), 003 (recipe A scenes, clear mask, frame), 005 (tile statistics), 009 (tile set, block bootstrap), 011 (beyond-NDVI test)

These rules are fixed before any labelled result exists. The `s2a` exports (no labels) were launched before acceptance; the training-free check and the Q2 runs come after it.

## Context

Decision 011 ("Update with Clay", #69) found that Clay is the only product whose leave-one-fire-out (LOFO) transfer gain over ΔNDVI has a CI above 0 at all four large fires. Δr, k = all:

| Fire | Clay Δr over Landsat ΔNDVI | Shared inside tiles |
|---|---|---|
| Camp | +0.018 [+0.013, +0.026] | 2,641 |
| Creek | +0.009 [+0.007, +0.012] | 6,657 |
| Dixie | +0.019 [+0.015, +0.023] | 16,873 |
| Hermits Peak | +0.032 [+0.005, +0.058] | 6,133 |

AlphaEarth and TESSERA show no such gain in California. But the inputs differ in a way that could explain Clay's gain without the foundation model:

| Input | Scene | Bands |
|---|---|---|
| MTBS dNBR (target) | One Landsat scene per year, on MTBS's date | NIR, SWIR |
| Clay recipe A (003) | One Sentinel-2 scene per year, ±30 days of the MTBS scene's day of year | 10 bands, including SWIR (B11, B12) |
| ΔNDVI baseline (011) | Landsat Jun–Sep median | Red, NIR |

A linear model on Clay's 1,024 dimensions sees SWIR on nearly the dNBR dates. The baseline sees neither. So "Clay adds beyond NDVI" may only mean "a date-matched scene with SWIR adds beyond a summer NDVI median". Marshall is consistent with this reading: Clay's target there is July, MTBS's scenes are March, and Clay's LOFO R² at Marshall is 0.03.

This control gives the baseline the same scenes Clay embedded. It also matches the baseline of Kamran et al. (NeurIPS 2026 REO-2): a Sentinel-2 dNBR / dNDVI (`docs/research/2026-11-held-out-fires/survey.md`).

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Scene | The exact recipe A image, `export_s2_clay.recipe_a_image(fire, date)`, with the date from `data/processed/clay_inputs/manifest.csv` (table below) |
| NBR | (B8A − B12) / (B8A + B12): `nir08` and `swir22`, both 20 m. These are the closest Sentinel-2 bands to Landsat OLI B5 (865 nm) and B7 (2.2 µm), the bands of MTBS dNBR |
| NDVI | (B8 − B4) / (B8 + B4): `nir` and `red`, both 10 m |
| Index input | The uint16 digital numbers of the recipe A image (`S2_SR_HARMONIZED`, so the 2022 offset is already removed), as floats. The index is computed per pixel |
| Pixels | Clear pixels only: `clear` = 1 (003's mask: all 10 bands present, SCL not bad, Cloud Score+ `cs_cdf` ≥ 0.60, AOT ≤ 0.30) |
| Lattice | 10 m in the fire's recipe A frame (`export_s2_clay.frame(fire)`: UTM, origin on the 20 m granule lattice). So 20 m bands are exact 2 × 2 blocks: the pixels Clay saw |
| Tile statistic | Unweighted centre-in mean (001), plus population std, min and max of the same pixels (005). `n_pixels` = clear pixels used. `clear_frac` = tile mean of the `clear` band over every frame pixel whose centre is in the tile |
| Coverage | `n_pixels ≥ 0.9 × 2304` (2,074) in **both** years (001, 009). Unlike Clay, which keeps cloudy pixels and records them as QA (003), the index uses clear pixels only, so cloudy tiles leave the set |
| Change | Δindex = tile mean pre − tile mean post: the same sign as dNBR, and a difference of tile means, as for Landsat ΔNDVI and the embeddings |
| Product | `s2a`: `data/processed/s2a/{fire}_{year}_a480.parquet`, one row per grid tile (001). Columns `fire_key, year, tile_id, n_pixels, nbr, nbr_std, nbr_min, nbr_max, ndvi, ndvi_std, ndvi_min, ndvi_max, clear_frac`. The 10 primary fire-years only |
| Check | `export_a480.py --verify --product s2a` on one fully burned tile: Earth Engine's mean, std, min and max against numpy on the same pixels (relative 1e-6), as in 005 |

Recipe A dates (003, "Outcome"):

| Fire | Pre | Post |
|---|---|---|
| Camp | 2018-07-24 | 2019-07-24 |
| Creek | 2019-09-24 | 2021-09-13 |
| Dixie | 2020-07-18 | 2022-07-13 |
| Marshall | 2020-07-02 | 2022-07-02 |
| Hermits Peak | 2021-09-20 | 2023-09-20 |

### Tile set

011's shared set plus the `s2a` coverage rule. 011's shared set is: primary pair, `inside_perimeter`, labels pass (007), and Landsat NDVI, AlphaEarth, TESSERA and Clay each at `n_pixels ≥ 0.9 ×` expected in both years. Every run below uses this one reduced set, so every comparison is on the same tiles.

### Models

These are 011's models with baseline A swapped. Everything else stays as 011 defines it:

| Model | Formula |
|---|---|
| A | `dnbr_mean ~ Δindex` |
| E | `dnbr_mean ~ PC1…PCk(d)`, the embedding alone |
| B | `dnbr_mean ~ Δindex + PC1…PCk(d)`. Δindex bypasses the PCA (`keep=1`) |

- **Fitting:** StandardScaler → PCA → Ridge, with the penalty chosen by inner CV (004).
- **Features:** the embedding **mean** only. The mean + std/min/max check is not run.
- **k:** k = all is the headline; k = 10 is reported beside it.
- **Schemes:** LOFO (the headline) and within-fire block CV (5.76 km blocks, 5 folds, 3 repeats). Every model gets the same splits.
- **Gains:** ΔR² and Δr = B − A on the pooled out-of-fold predictions. Each gets a 95% paired spatial block bootstrap: 2,000 resamples, seed 29, no CI below 10 blocks.
- **Products:** AlphaEarth, TESSERA v1.1 and Clay.

Three runs, each one command:

| Run | Baseline A | Output |
|---|---|---|
| Same-scene NBR (the test) | S2 ΔNBR | `results/beyond_ndvi_s2a_nbr/` |
| Same-scene NDVI | S2 ΔNDVI | `results/beyond_ndvi_s2a_ndvi/` |
| Reference | Landsat ΔNDVI (011's baseline) on the reduced set | `results/beyond_ndvi_s2a_landsat/` |

`results/beyond_ndvi/` (011) is never written.

### Training-free check

On the same tiles, Pearson r (headline) and Spearman r with `dnbr_mean`, inside the perimeter, with a 95% block-bootstrap CI (009) for each of:
- S2 ΔNBR;
- S2 ΔNDVI;
- Landsat NDVI loss;
- each product's cosine distance.

This is context, not part of the verdict.

### How the result is read (pre-registered)

**Verdict statistic:** Clay's LOFO Δr over S2 ΔNBR, at k = all with mean features, at the four large fires: Camp, Creek, Dixie and Hermits Peak. Marshall is reported but not counted (4 blocks, no CI; its MTBS scenes are from March).

| Outcome | Poster wording for Q2 |
|---|---|
| The CI is above 0 at **3 or 4** of the 4 large fires | **The Clay claim stands:** on a new fire, Clay adds to severity ranking beyond a burn index from the same Sentinel-2 scenes. The gain is not explained by its input scene (date, sensor, single image) or its bands |
| The CI is above 0 at **0, 1 or 2** | Clay's transfer edge over ΔNDVI comes from its input (a date-matched scene with SWIR). It is not shown to come from the model |

**Size of the gain.** The poster wording for either outcome quotes Clay's Δr over S2 ΔNBR at each large fire, beside its Δr over Landsat ΔNDVI on the same tiles (the reference run). S2 ΔNBR on near-MTBS dates is a strong baseline, so with thousands of tiles a CI can clear 0 on a very small gain: the pair shows how much of the gain survives, not only whether it does.

**Which part of the input.** This reading explains the verdict and does not change it. If the verdict fails, the S2 ΔNDVI run is read the same way, as a count of large fires where Clay's Δr has a CI above 0:

| Clay's Δr over S2 ΔNDVI | Reading |
|---|---|
| CI above 0 at ≥ 3 large fires | SWIR carries the edge: the same scene without SWIR does not match Clay, but with SWIR it does |
| CI above 0 at ≤ 2 large fires | The scene carries it (date, sensor, single image), not SWIR: a red/NIR index from the same scenes already matches Clay |

**Other rules:**
- **Δr is the number for the verdict.** ΔR² is reported but not used, because a joint model's LOFO R² can jump with a penalty flip (gotchas; 011).
- **The reference run puts the 011 result on the reduced tiles.** Clay's Δr over Landsat ΔNDVI there is reported beside the verdict. If the reduced set has lost so many tiles that this reference no longer has a CI above 0 at ≥ 3 large fires, that is said next to the verdict. The verdict itself is still read as defined.
- **AlphaEarth and TESSERA are reported** in the same tables, with no verdict.
- **Deadline:** if the runs are not done by the 30 Nov freeze, the poster keeps PR #77's provisional wording.

## Alternatives considered

- **Landsat ΔNBR on the MTBS scenes.** That is the target itself, so it would be circular.
- **Landsat ΔNBR from the Jun–Sep median.** It adds SWIR but not the scene (date, sensor, single image), so it would separate only one of the two differences. The same-scene S2 index matches both, and the S2 ΔNDVI run then separates them.
- **Ratio of tile means instead of the tile mean of per-pixel indices.** MTBS computes dNBR per pixel, and `dnbr_mean` is a mean of per-pixel values, so the per-pixel index matches the target.
- **Keep cloudy pixels, as Clay does.** An index value on a cloud is meaningless, and Clay's model may down-weight such pixels in a way a ratio cannot. The tiles that drop are counted, and the reference run is on the same reduced set.
- **20 m reduction on the native granule lattice.** B4 and B8 are 10 m. One 10 m lattice serves both indices and is exactly what Clay saw. At 20 m the tile mean differs only in boundary pixels.
- **A two-index baseline (ΔNBR + ΔNDVI together as A).** Closer to Kamran et al.'s "burn-ratio / vegetation-index" pair, but not in the issue. Left out on 2026-11-21.
- **Mean + stats features.** About 5 h of Clay runtime for a check that did not change 011's reading. Out of scope.
- **Mean of per-pixel differences on pixels clear in both years.** This would need a per-pixel join across two exports. Both years are ≥ 90% clear by rule, and 011 uses the difference of tile means for every other feature.

## Consequences

- The verdict sets the poster's Q2 claim for Clay (011, "Consequences of the update").
- `export_a480.py` gets a product `s2a`, built from `recipe_a_image()`, whose projection is taken from the recipe A frame. `ingest_a480.py` writes several scalar bands per product.
- `beyond_ndvi.py` gets three options, whose defaults leave 011's run unchanged:
  - `--baseline {ndvi, s2a_nbr, s2a_ndvi}`;
  - `--features mean`;
  - `--also-cover s2a`.
- `block_cv.load_product` takes an optional column for a product file with two value columns.
- Decision 011 gets a dated pointer to this record. The results go here.
