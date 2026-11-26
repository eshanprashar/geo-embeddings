# 018: 240 m scale comparison: level, coverage, paired tile sets and blocks, reading rule

**Status:** Accepted (2026-11-26)
**Date:** 2026-11-26 · **Issue:** #104 · **Builds on:** 001 (grid, nesting), 004 (LOFO), 005 (statistics), 007 (labels), 009 (severity r, shared set, block bootstrap), 011 (Δr), 013 (extent AUC), 017 (reading rule)

These rules are fixed before any 240 m metric exists. So far the only 240 m data read are tile, pixel, patch and label counts, plus the one-tile numpy and path checks. No feature has been compared with a label at 240 m. Nothing below changes after a 240 m number is seen. A bug-fix rerun is allowed only if it is recorded on #104.

## Context

The poster's results are on 480 m tiles (001). The plan's multi-scale panel is narrowed to one finer level, 240 m (#104, agreed 25 Nov). It asks one question: **does the product ranking change with tile size?** Absolute r and AUC will move for every product, because a smaller tile averages fewer pixels and has a noisier label. The ranking (TESSERA − AlphaEarth, Clay − AlphaEarth) can move too, and that is the result.

No study we found varies the tile size. Kamran et al. (NeurIPS 2026 REO-2) score severity on H3 res-8 cells (≈ 0.74 km²). Knezevic et al. (arXiv 2609.25731) and Stark et al. (arXiv 2609.34602) score burned area at 10–30 m. The other units are in the orchestrator's 25 Nov summary on #104. Knezevic et al. note that each AlphaEarth pixel carries about 1 km of spatial context, while TESSERA is per pixel. That gives an expected direction: at a smaller tile, AlphaEarth's change should blur across severity edges more than TESSERA's or Clay's.

Measured for this record (25–26 Nov, coverage and checks only):

- **Nesting.** The 240 m grid is the 2 × 2 children of each fire's 480 m grid (`grid.py --size 240 --subdivide-from 480`):

  | Fire | 480 m tiles | 240 m tiles |
  |---|---|---|
  | Camp | 4,398 | 17,592 |
  | Creek | 10,004 | 40,016 |
  | Dixie | 24,700 | 98,800 |
  | Marshall | 471 | 1,884 |
  | Hermits Peak | 9,346 | 37,384 |

  Every parent has exactly four children, which tile it exactly, and the MTBS alignment check passes (8 × 8 pixels per tile). At Marshall the subdivided grid is the 240 m ring (1,791 tiles) plus 93 children just beyond 2 km; on the tiles they share, the per-tile attributes are identical.
- **MTBS labels** (`zonal_severity_a480.py --level 240`, 007's rules). Every per-tile window and block-sum check passes. Each 480 m parent's valid-pixel count, class-6 count and dNBR mean equal its four children's exactly (Camp, Marshall). Inside-perimeter tiles with `n_valid < 0.9 × 64`: Camp 75, Creek 128, Dixie 901, Marshall 6, Hermits Peak 80.
- **Pixels per full 240 m tile:**

  | Product | Native unit | Expected | Observed |
  |---|---|---|---|
  | AlphaEarth (Earth Engine `--verify`, one tile per fire) | 10 m pixels | 576 | 573–576 |
  | TESSERA v1.1 (extractor) | 10 m pixels | 576 | median 576; ≥ 99.7% of tiles ≥ 90% full in every primary fire-year |
  | Landsat NDVI | 30 m pixels | 64 | 62–65 on sampled tiles |
  | MTBS | 30 m pixels | 64 | exactly 64 (lattice-aligned) |
  | Clay | 80 m patches | 9 | **7–10**, see below |

- **Clay patches do not nest.** Clay's 80 m patches lie on the UTM chip lattice, at an angle to the Albers tiles, so the number of patch centres in a 240 m tile depends on where the tile falls on that lattice. From the patch-map transforms alone (all patches, NaN or not):

  | Fire | 7 | 8 | 9 | 10 | Pass 0.9 × 9 (≥ 9) | Pass ≥ 8 |
  |---|---|---|---|---|---|---|
  | Camp | 0 | 4,012 | 9,641 | 3,939 | 77.2% | 100% |
  | Creek | 0 | 7,499 | 24,959 | 7,558 | 81.3% | 100% |
  | Dixie | 0 | 22,349 | 54,186 | 22,265 | 77.4% | 100% |
  | Marshall | 12 | 154 | 1,552 | 166 | 91.2% | 99.4% |
  | Hermits Peak | 187 | 3,010 | 31,060 | 3,127 | 91.4% | 99.5% |

  At 480 m every tile passes the 001 rule (33–38 patches against 32.4). At 240 m the literal rule would drop 9–23% of tiles that have no missing data, in a moiré pattern set by the lattice. On Camp's real maps, it keeps 77% of tiles; the rule below keeps 99.6%.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Level | 240 m, `tile_id = a240_{ix}_{iy}`, the 2 × 2 children of the 480 m grid; parent `(ix // 2, iy // 2)` (`grid.parent_index`). Files `grid/{fire}_a240.parquet`, `{product}/{fire}_{year}_a240.parquet`, `interim/mtbs/{fire}_severity_a240.parquet` |
| Products | AlphaEarth, TESSERA v1.1 (`tessera`), Clay recipe A (`clay`), Landsat ΔNDVI (reference row). Primary pairs (009), five fires. Same aggregation as 001/005 (centre-in, unweighted; mean, std, min and max stored) |
| Tile flags | Each level's own: `frac_in_perimeter`, `inside_perimeter` (≥ 0.5), `dist_to_perimeter_m` from the 240 m tile's geometry |
| Labels | 007's rules at 64 pixels: `n_valid ≥ 58` (0.9 × 64), `burned_frac` over (64 − class-6 pixels), NaN if all 64 are class 6 |
| Coverage, 10 m and 30 m products | 001's rule at 240 m: `n_pixels ≥ 0.9 ×` expected in both years: AlphaEarth and TESSERA ≥ 519 (0.9 × 576), NDVI ≥ 58 (0.9 × 64) |
| Coverage, Clay | **90% of the tile's own patch count**, both years: `n_pixels / (n_pixels + n_nan_patches) ≥ 0.9`, `n_pixels ≥ 1`. In a 7–10 patch tile this allows no NaN patch below 10 patches and one at 10. Clay at 480 m keeps 001's rule (≥ 32.4) |
| Extent groups | 004's rules on 240 m flags and labels: burned `burned_frac ≥ 0.5`; control `frac_in_perimeter == 0`, `dist_to_perimeter_m ≥ 480` m (001's distance, not one tile), not on another MTBS fire that ignited in [pre, post]. Harder test A: burned with `dnbr6_mode` Low |
| Comparison set (headline) | **480 m:** 009's shared set as the poster has it (labels pass; AlphaEarth, TESSERA and Clay all covered), so the 480 m numbers are the poster's. **240 m:** the children of those 480 m tiles that pass 240 m labels and coverage for all three products. Each test then takes its own subset at each level: `inside_perimeter` for severity; the burned, control and test A groups for extent |
| ΔNDVI rows | On the comparison set ∩ NDVI covered (both years) at that level (013). Their AlphaEarth reference is recomputed on the same tiles, so the difference is paired |
| Own-set check | Each level's own shared set (240 m: every 240 m tile that passes, not only children of the 480 m set) reported beside. Not read |
| Blocks | **The same 5.76 km blocks at both levels:** 24 × 24 tiles at 240 m (`floor(ix / 24), floor(iy / 24)`), 12 × 12 at 480 m. These are the same squares on the ground: `floor(jx / 24) = floor(floor(jx / 2) / 12)` |
| Bootstrap | 95% percentile, 2,000 resamples, seed 29 (009). **One resample of blocks serves both levels:** for each fire and test, the blocks holding any tile of either level's set are drawn once, and every 480 m and 240 m statistic is computed on that same resample. No CI below 10 blocks (Marshall: sign only, "no CI") |
| Metrics | Severity: Pearson r of cosine distance (ΔNDVI: NDVI loss) vs `dnbr_mean` (009). Extent: ROC AUC, burned vs control and test A, exact mid-ranks (013). Spearman and the own-set check are reported beside, not read |

### Readout

For product p and level L, let D_L(p) = metric(p) − metric(AlphaEarth) on level L's tiles. **The result is the change in the ranking: C(p) = D_240(p) − D_480(p)**, with its paired CI.

| Row | Metric | Product p | Expected C(p) | Kind |
|---|---|---|---|---|
| (a) | Severity r | TESSERA | above 0 | **read** |
| (a) | Severity r | Clay | above 0 | **read** |
| (b) | Burned vs control AUC | TESSERA | above 0 | **read** |
| (b) | Burned vs control AUC | Clay | above 0 | **read** |
| (c) | Severity r | ΔNDVI (NDVI loss) | above 0 | secondary: read the same way, reported beside |
| (d) | Test A AUC | TESSERA, Clay, ΔNDVI | above 0 | secondary |

The expected direction is "AlphaEarth loses ground at 240 m" (see Context): above 0 means the other product gains on AlphaEarth, or falls behind it less. It applies to every row, including (b), where AlphaEarth leads at 480 m (013).

**Reading, per fire and row, from the CI on C(p)** (017's rule): **agrees** if the CI is above 0, **not shown** if it spans 0, **disagrees** if it is below 0. The readout covers the four large fires; Marshall gets the sign only, marked "no CI" (4 inside blocks). There is no count across fires and no margin beyond the CI. Every reading is reported, including "not shown" and "disagrees".

**Reported, not read:** r and AUC per product and level with CIs, D_480 and D_240 with CIs, Spearman, the own-set check, and n per set.

### Tier 2 (optional; stops on 29 Nov wherever it stands)

| Rule | Value |
|---|---|
| Models | 004 leave-one-fire-out only, k = all, mean features; Ridge (severity) and logistic (extent) with 004's penalty grids, inner leave-one-training-fire-out CV and tie rules. No within-fire CV, no k sweep, no mean + stats, no 4,096-dim Clay |
| Order | AlphaEarth, TESSERA, ΔNDVI, then Clay |
| Beyond NDVI | 011's models A (`dnbr_mean ~ ΔNDVI`) and B (ΔNDVI + embedding, ΔNDVI bypasses the PCA), LOFO, k = all, mean; Δr = r(B) − r(A) per test fire |
| Tiles | The Tier 1 comparison set at each level (NDVI covered for every Tier 2 model, as in 011's shared set). Training drops every tile on the test fire's grid, as in 004 |
| Intervals | The paired block bootstrap above, on the out-of-fold predictions (011), so 480 m and 240 m share resamples |
| Reading | **None.** Tier 2 is descriptive: LOFO r, R² and AUC per level, D_L(p), C(p) and the change in Δr, each with its CI. The status (done / partial / not run) is stated in Results |

## Alternatives considered

- **Clay at 0.9 × 9 (≥ 9 patches), as for the other products.** Lost. It drops 9–23% of tiles for geometry alone (table above), not for missing data, and the dropped tiles follow the lattice phase, not the land.
- **Clay at a fixed ≥ 8 patches.** It keeps 99.4–100% of tiles by geometry, but in a 10-patch tile it accepts 2 missing patches (20%) and in an 8-patch tile none. Lost to the per-tile rule, which applies 001's 90% to each tile's own count.
- **The 240 m ring built on its own** (`make_grid(size_m=240)`). Lost, as 001 says: it is not exactly the children of the 480 m ring, so the two levels would not cover the same ground.
- **Each level on its own shared set (no nesting) as the headline.** Lost. The difference between levels would then partly reflect different ground. Kept as a check.
- **5.76 km blocks at 480 m and 2.88 km blocks (12 tiles) at 240 m.** Lost. Residuals are still correlated at 2–3 km (009). Different blocks would also make the two levels' resamples independent, so C(p) would get no paired interval.
- **Separate bootstraps per level, CI on C(p) from their spread.** Lost. It ignores that the two levels measure the same ground, so the interval would be too wide.
- **Clay mean only at 240 m** (to save disk). Not needed once space was available (26 Nov). Clay at 240 m stores all four statistics (005).
- **120 m or 30 m.** Out of scope (#104). 120 m is not a whole number of Clay patches, and at 30 m the result would partly measure Landsat/Sentinel-2 misregistration.

## Consequences

- If C(p) agrees at most large fires, the poster can say that the product ranking depends on tile size. If it is not shown, the 480 m ranking holds at 240 m. Each fire is reported on its own; the rule allows no stronger summary.
- Every 480 m file and result stays as it is. The 480 m side is recomputed by the same code with `--level 480` (default) and must reproduce the poster's 009/013 headline numbers. Any mismatch is a bug and blocks the readout.
- Clay's per-tile coverage rule is specific to finer levels. At 480 m nothing changes.
- The `s2a` same-scene baseline (015) has no 240 m files, so 015's control is not repeated at 240 m. Tier 2's beyond-NDVI rows are over Landsat ΔNDVI only.
- Timebox: Tier 1 by 29 Nov, or nothing from #104 goes on the poster. Results freeze on 30 Nov.

## Results

*To be filled after the run.*
