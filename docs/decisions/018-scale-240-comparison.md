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

**Tier 1 run on 26 Nov 2026** (`python src/analysis/scale_240.py`, branch `feat/104-240-m-scale-comparison-against`; outputs in `results/scale_240/`: `headline.md`, `readout.csv`, `levels.csv`, `own_set.csv`, `counts.csv`, `check_480.csv`, `readout.png`).

**Checks.**
- The 480 m side reproduces the poster's 009 / 013 numbers: 55 of 55 rows have the same n and the same value (|difference| ≤ 1.1e-16, summation order).
- Comparison sets, 480 m → 240 m: Camp 4,326 → 17,168; Creek 9,926 → 39,326; Dixie 24,203 → 96,270; Marshall 465 → 1,845; Hermits Peak 9,305 → 37,175. That is 97.4–99.9% of the 4 × 480 m possible.
- AlphaEarth and NDVI 240 m children pooled back to their parent match the 480 m files. Means agree to ≤ 4e-3 (NDVI at Dixie, where Landsat spans two UTM zones) and ≤ 3.3e-4 (AlphaEarth). The few pixel-count differences are centre-in ties at tile edges (`docs/gotchas.md`).

**Readout** (C = D_240 − D_480; expected above 0; 95% paired block-bootstrap CI):

| Fire | Severity r, TESSERA | Severity r, Clay | Burned AUC, TESSERA | Burned AUC, Clay |
|---|---|---|---|---|
| Camp | not shown: +0.000 [−0.008, +0.007] | not shown: +0.000 [−0.006, +0.005] | **disagrees**: −0.004 [−0.007, −0.001] | not shown: −0.003 [−0.006, +0.001] |
| Creek | **disagrees**: −0.024 [−0.034, −0.015] | **disagrees**: −0.024 [−0.034, −0.015] | **disagrees**: −0.005 [−0.008, −0.002] | **disagrees**: −0.006 [−0.010, −0.003] |
| Dixie | **disagrees**: −0.007 [−0.010, −0.004] | **disagrees**: −0.005 [−0.011, −0.001] | **disagrees**: −0.004 [−0.006, −0.002] | **disagrees**: −0.003 [−0.006, −0.001] |
| Hermits Peak | not shown: −0.004 [−0.007, +0.001] | **disagrees**: −0.028 [−0.037, −0.018] | not shown: −0.004 [−0.008, +0.001] | not shown: −0.004 [−0.012, +0.004] |
| Marshall (no CI) | − (−0.025) | + (+0.040) | − (−0.010) | + (+0.014) |

No row agrees. Where C's CI excludes 0, it is below 0: TESSERA's and Clay's lead over AlphaEarth shrinks, or their deficit grows, at 240 m. Every C is small (|C| ≤ 0.028) next to the 480 m differences it changes (up to +0.210 in r). **The 480 m ranking holds at 240 m at every large fire.** No difference changes sign where its 480 m CI excludes 0.

**Per level (reported, not read).**
- Absolute r and AUC fall from 480 m to 240 m for almost every product at every fire (the expected cost of fewer pixels and noisier labels).
- AlphaEarth's severity r falls least, or rises: Creek 0.687 → 0.701, Dixie 0.840 → 0.841, Camp 0.869 → 0.863, Hermits Peak 0.816 → 0.815.
- TESSERA's falls by 0.005–0.010 and Clay's by 0.004–0.029 (the largest drop at Hermits Peak).

**Secondary rows.**
- (c) ΔNDVI severity r: not shown at Camp and Hermits Peak, disagrees at Creek (−0.019) and Dixie (−0.004).
- (d) Test A AUC: TESSERA disagrees at all four large fires (−0.009 to −0.012). Clay disagrees at Creek and is not shown at the other three.
- ΔNDVI's burned and test A AUC rows agree at Camp and Dixie: NDVI loss gains on AlphaEarth at 240 m.

**Own-set check.** At 480 m the own shared set is the comparison set. At 240 m, every 240 m tile that passes gives D_240 within 0.0004 of the comparison set's at the large fires, with the same direction of change in every row (`own_set.csv`).

**On the expected direction** (a note, not a change to the reading). The expectation came from one argument: each AlphaEarth pixel carries about 1 km of context, while TESSERA embeds each pixel on its own (Context). It fits TESSERA, but Clay was included in it although Clay's 80 m patches also see a 2.56 km chip. Both 240 m and 480 m are well inside a 1 km context, so the argument may only bite at finer scales. Explanations for the opposite direction have not been tested and are not offered. One is that per-pixel products get noisier faster as the tile shrinks (Clay has only 8–10 patches per 240 m tile).

**Suggested poster line:** "At 240 m tiles the product ranking is unchanged: TESSERA and Clay keep their severity lead over AlphaEarth at the large fires where they have one at 480 m, and AlphaEarth keeps its extent lead where it has one. Where the gaps move, they move slightly toward AlphaEarth."

**Tier 2: done** (26–27 Nov; `python src/analysis/scale_240.py --tier2`, then `--tier2 --models clay ndvi+clay`). All seven models (AlphaEarth, TESSERA, ΔNDVI, Clay, and ΔNDVI + each embedding) ran at both levels for all five fires, with no penalty-grid edge warnings. Outputs: `results/scale_240/tier2_headline.md`, `tier2_levels.csv`, `tier2_diffs.csv`, and out-of-fold predictions in `tier2/parts/`. Descriptive only: there is no reading.

*Check.* Run on `block_cv`'s own AlphaEarth tile set, the Tier 2 code reproduces `block_cv`'s LOFO k = all r, R² and AUC at all five fires.

*Change from 480 m to 240 m* (LOFO, k = all, mean features; 95% paired block-bootstrap CI; Marshall has no CI):

| Fire | Severity r, TESSERA − AE | Severity r, Clay − AE | Burned AUC, TESSERA − AE | Burned AUC, Clay − AE | Δr over ΔNDVI, AE | Δr, TESSERA | Δr, Clay |
|---|---|---|---|---|---|---|---|
| Camp | +0.007 [+0.002, +0.014] | +0.001 [−0.002, +0.004] | +0.006 [+0.000, +0.013] | −0.002 [−0.005, +0.000] | −0.001 [−0.004, +0.002] | +0.005 [−0.002, +0.014] | −0.000 [−0.002, +0.001] |
| Creek | −0.002 [−0.004, −0.001] | −0.000 [−0.002, +0.000] | +0.004 [+0.002, +0.006] | +0.001 [+0.000, +0.002] | +0.029 [+0.020, +0.039] | +0.004 [−0.001, +0.010] | +0.001 [−0.000, +0.002] |
| Dixie | −0.010 [−0.014, −0.007] | −0.003 [−0.005, −0.001] | +0.000 [−0.000, +0.001] | +0.001 [+0.000, +0.001] | +0.001 [−0.001, +0.002] | +0.001 [+0.000, +0.003] | +0.002 [+0.001, +0.003] |
| Hermits Peak | +0.003 [−0.004, +0.009] | +0.012 [+0.008, +0.015] | −0.006 [−0.010, −0.002] | −0.004 [−0.008, −0.001] | +0.017 [+0.010, +0.026] | −0.014 [−0.032, +0.007] | +0.004 [−0.003, +0.011] |
| Marshall | −0.028 | −0.085 | +0.008 | +0.008 | −0.063 | −0.078 | −0.129 |

- **Size.** At the large fires, every TESSERA − AE and Clay − AE difference moves by at most 0.012 (r or AUC). Every Δr moves by at most 0.029. Trained r is 0.87–0.99 at the large fires at both levels.
- **Direction.** It is mixed, with no consistent sign by product or fire. This differs from Tier 1, where every change whose CI excludes 0 points toward AlphaEarth.
- **Ranking.** No product − AlphaEarth difference changes sign where both levels' CIs exclude 0. Clay's severity lead over AlphaEarth holds at Camp, Creek and Dixie (+0.012 to +0.035). At Hermits Peak that lead spans 0 at both levels. TESSERA's severity lead at Dixie, +0.013 [+0.006, +0.020] at 480 m, is +0.002 [−0.003, +0.008] at 240 m.
- **Beyond NDVI.** At 480 m, AlphaEarth's Δr at Creek is −0.025 [−0.035, −0.016]; at 240 m it is +0.004 [+0.002, +0.007]. This is the largest move, and the one Tier 2 difference whose sign changes with both CIs excluding 0. Clay's Δr is above 0 at both levels at every large fire (+0.009 to +0.036).
- **R².** LOFO R² moves much more than r between levels. For example, ΔNDVI alone at Camp goes from R² 0.893 to 0.728 while its r goes from 0.976 to 0.972. LOFO R² also scores how well the cross-fire scale and offset transfer, and this changes with tile size. R² differences are in `tier2_diffs.csv` and are not summarised here.
- **Marshall.** With 104 tiles at 480 m, 422 at 240 m, and 4 blocks, Clay's lead (+0.243 → +0.158) and every Δr fall most there.
