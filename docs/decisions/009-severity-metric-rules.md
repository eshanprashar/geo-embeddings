# 009: Severity metric rules: target, tile set, block-bootstrap intervals, class breakdown

**Status:** Accepted (2026-11-19)
**Date:** 2026-11-19 · **Issue:** #29 · **Builds on:** 001 (grid, `inside_perimeter`, coverage filter), 007 (labels), 008 (TESSERA v1.1)

## Context

#29 measures how well primary-pair cosine distance tracks MTBS severity, for each product and fire on the a480 grid. Decisions 001, 007 and 008 fix the inputs. That still leaves choices that change the poster's numbers:
- which severity column to use;
- which tiles enter each product's r, now and once Clay (#26) arrives;
- how to put an interval on r;
- how to break results down by class.

Measured on 2026-11-19 (`python src/analysis/severity_a480.py`):

- **The inputs reproduce earlier numbers exactly.** Restricted to decision 008's subset (tiles touching the perimeter, AlphaEarth + both TESSERA datasets + MTBS ≥ 90%, `dnbr_median`), n and Pearson r match decision 008 at every fire (e.g. Camp n = 2,980, TESSERA v1.1 0.930, AlphaEarth 0.881). The #20 reference medians also match: Camp AlphaEarth 0.145 burned vs 0.020 control, TESSERA 0.173 vs 0.032.
- **Neighbouring tiles are not independent.** Residuals of distance regressed on `dnbr_mean` (inside the perimeter) are correlated between tiles k tiles apart:

  | Fire | Product | 1 tile | 3 | 5 | 10 (4.8 km) | **12 (5.76 km)** | 20 (9.6 km) |
  |---|---|---|---|---|---|---|---|
  | Camp | AlphaEarth / TESSERA | 0.72 / 0.56 | 0.41 / 0.26 | 0.24 / 0.16 | 0.03 / 0.05 | 0.00 / 0.05 | −0.07 / 0.02 |
  | Creek | AlphaEarth / TESSERA | 0.83 / 0.78 | 0.58 / 0.58 | 0.43 / 0.47 | 0.30 / 0.29 | 0.30 / 0.24 | 0.17 / 0.16 |
  | Dixie | AlphaEarth / TESSERA | 0.82 / 0.72 | 0.59 / 0.47 | 0.48 / 0.37 | 0.34 / 0.20 | 0.30 / 0.14 | 0.20 / 0.05 |
  | Hermits Peak | AlphaEarth / TESSERA | 0.75 / 0.68 | 0.44 / 0.35 | 0.28 / 0.22 | 0.12 / 0.07 | 0.09 / 0.03 | 0.05 / −0.04 |

  Treating tiles as independent would make intervals far too narrow. The p-values from the legacy `correlate.py` (≈ 0) say nothing.
- **Interval width by block size** (95% block bootstrap of Pearson r, AlphaEarth, and of r(TESSERA) − r(AlphaEarth)):

  | Fire | 0.48 km (tiles) | 2.4 km | 4.8 km | **5.76 km** | 9.6 km |
  |---|---|---|---|---|---|
  | Camp, r | 0.860–0.878 | 0.840–0.893 | 0.836–0.901 (46 blocks) | 0.833–0.898 (33) | 0.837–0.894 (16) |
  | Creek, Δr | +0.198…+0.222 | +0.174…+0.250 | +0.157…+0.264 (100) | +0.155…+0.271 (77) | +0.142…+0.271 (31) |
  | Dixie, Δr | +0.034…+0.042 | +0.027…+0.049 | +0.021…+0.058 (256) | +0.019…+0.058 (189) | +0.014…+0.063 (83) |
  | Hermits Peak, Δr | −0.006…+0.008 | −0.018…+0.018 | −0.027…+0.026 (95) | −0.023…+0.024 (71) | −0.036…+0.032 (32) |

  No conclusion changes between 4.8 and 9.6 km; 4.8 → 5.76 km widens any headline interval by at most 0.013. Below 4.8 km the intervals shrink while residuals are still correlated at 0.2–0.5.
- **Marshall** has 107 tiles inside the perimeter, in 4 blocks of 4.8 or 5.76 km (10 blocks of 2.4 km). No block size gives it a usable interval.
- **Shared vs own tiles.** AlphaEarth covers every tile in the primary-pair years and TESSERA v1.1 ≥ 99%. Scoring each product on its own covered tiles changes r by at most 0.0006 (Dixie AlphaEarth: 16,941 own vs 16,874 shared tiles).
- **Spearman intervals must re-rank each resample.** Holding the full-data ranks fixed across resamples is a tempting shortcut. It put Camp TESSERA's lower bound at 0.893 instead of 0.847. The implementation re-ranks exactly, and both Pearson and Spearman match explicit tile resampling to within 1e-15, ties included.

## Decision

### Rules at a glance

| Rule | Value | Used by |
|---|---|---|
| Pair | Primary pair per fire (`FIRE_YEAR_CONFIG`); fire-year pairs belong to #32 | #29 |
| Products | `alphaearth`, `tessera` (v1.1), `clay` when its files exist; `tessera_v1` only in the old-vs-new table | #29 |
| Headline subset | `inside_perimeter` (001). Also reported: tiles touching the perimeter, whole ring | #29 |
| Coverage | Every compared product `n_pixels >= 0.9 ×` expected in **both** years (2,074 of 2,304 for 10 m pixels; 32.4 of 36 Clay patches), and `n_valid >= 231` (007); RdNBR targets also need `n_valid_rdnbr >= 231` | #29, #30, #31, #32 |
| Headline target | `dnbr_mean`: same reducer as the embeddings (001). `rdnbr_mean` and both medians are reported too; `dnbr_median` is the like-for-like target against the 500 m results | #29 |
| Tile set | **Shared** is the headline: a tile counts only if every headline product covers it, so products are compared on the same ground. **Own** (each product on all tiles it covers) is reported beside it as a check. The shared set changes when Clay is added; compare the two columns then | #29, #30 |
| Interval | 95% percentile **spatial block bootstrap**: square blocks of 12 × 12 grid tiles (5.76 km) on the global lattice (`floor(ix / 12), floor(iy / 12)`; floor, not truncation, since indices are negative), 2,000 resamples, seed 29. **The same blocks as #30's spatial CV** (`block_cv.assign_blocks`). The product difference r(p) − r(alphaearth) uses the same resampled blocks. **No interval with fewer than 10 blocks** (Marshall inside the perimeter) | #29, #30 |
| Correlations | Pearson (headline) and Spearman | #29 |
| Classes | Tile class = `dnbr6_mode` (007). Per class: n, median, quartiles of distance. Separability: AUC between neighbouring classes (Unburned–Low vs Low, Low vs Moderate, Moderate vs High), classes with ≥ 10 tiles. `dnbr_mean` is reported as a reference row, the ceiling given mixed tiles | #29 |

### Output

`python src/analysis/severity_a480.py` writes:
- `data/interim/severity_a480/{fire}_primary.parquet`: one row per grid tile, holding the grid flags, the decision 007 labels, and `cos_{product}`, `n_min_{product}` and `ok_{product}` for each product.
- `results/severity_a480/`: `severity_r.csv`, `severity_delta_r.csv`, `class_summary.csv`, `class_auc.csv`, `old_vs_new.csv` / `.md` and `figures/`.

## Alternatives considered

- **`dnbr_median` as the headline target.** It matches the legacy results and resists outliers. Lost: decision 001 makes the mean the tile statistic for every product, and decision 007 already removes the fill and class-6 pixels that the median was absorbing. Kept as a reported target.
- **Each product on its own tiles as the headline.** Lost: differences in r would then partly reflect different ground. With today's coverage the two agree to 0.001, so it stays as a check.
- **Tile-level (iid) bootstrap or analytic intervals.** Lost: residuals are correlated over several km (table above), and the intervals come out 2–3× too narrow.
- **2.4 km blocks.** These would give Marshall 10 blocks. Lost: residuals are still correlated at 0.2–0.5 at that distance at the large fires, and one block size for every fire keeps the rule fixed before results are seen.
- **4.8 km blocks** (first choice in #29). Lost to 5.76 km so the poster states one block size for the intervals here and the cross-validation folds in #30. The two give the same conclusions (table above). 5.76 km is also slightly closer to independence at Creek and Dixie.
- **9.6 km blocks.** Lost: Camp has only 16 blocks and Marshall 4, and the intervals barely widen beyond 4.8 km.
- **Classes from tile purity (e.g. ≥ 50% of pixels in one class) instead of the mode.** Lost for now: it drops mixed tiles and needs a threshold. `frac_c*` is in the per-tile file if a reviewer asks.

## Consequences

**Headline** (inside the perimeter, shared tiles, Pearson r vs `dnbr_mean`, 95% block-bootstrap CI):

| Fire | n | AlphaEarth | TESSERA v1.1 | TESSERA − AlphaEarth |
|---|---|---|---|---|
| Camp | 2,641 | 0.869 [0.833, 0.898] | 0.916 [0.892, 0.936] | +0.047 [+0.018, +0.076] |
| Creek | 6,665 | 0.687 [0.621, 0.750] | 0.897 [0.874, 0.920] | +0.210 [+0.155, +0.271] |
| Dixie | 16,874 | 0.840 [0.816, 0.859] | 0.878 [0.861, 0.893] | +0.038 [+0.019, +0.058] |
| Hermits Peak | 6,158 | 0.816 [0.783, 0.847] | 0.817 [0.776, 0.855] | +0.001 [−0.023, +0.024] |
| Marshall | 107 | 0.003 | 0.130 | +0.127 (no CI: 4 blocks) |

- **TESSERA tracks severity better than AlphaEarth at Creek and Dixie** on both Pearson and Spearman: the intervals on the difference exclude 0. **At Camp** only the Pearson difference excludes 0 (Spearman +0.034, interval −0.015 to +0.076). The two are tied at Hermits Peak. RdNBR gives the same ranking.
- **Marshall has no within-perimeter severity signal** for either product (r ≈ 0; RdNBR −0.09 / 0.19). Decision 008's Marshall r of 0.25–0.31 comes from tiles that only touch the perimeter, where burned and unburned ground are mixed. Neighbouring-class AUC is below 0.5 (AlphaEarth 0.27, TESSERA 0.38): tiles classed Low change *less* than tiles classed Unburned to Low. Marshall was a December grass and suburban fire, and its MTBS assessment is the initial one from March scenes (decision 006). The poster should report this as a limitation, not average it in.
- **Where each product stops separating classes.** AUC between neighbouring classes (AlphaEarth / TESSERA; `dnbr_mean` reference in brackets):
  - At Creek, AlphaEarth separates Low from Moderate at 0.73, TESSERA at 0.96 [0.98].
  - Moderate vs High is the weakest step for both products at Creek (0.73 / 0.73 [0.97]), Dixie (0.78 / 0.78 [0.95]) and Hermits Peak (0.71 / 0.75 [0.93]). Embedding change saturates at high severity, which one overall r hides.
- **Creek's unburned ground moves for AlphaEarth.** Median AlphaEarth distance on Unburned-to-Low tiles is 0.160, against 0.040 for TESSERA (Camp: 0.056 / 0.058). This raised floor is most of AlphaEarth's lower r at Creek. Why it happens (the 2019→2021 composites, the 2020 smoke season) is not investigated here; it matters for extent (#28).
- **Old vs new** (`results/severity_a480/old_vs_new.md`) reproduces decision 008: TESSERA's old low r came from the misregistered 500 m grid, and AlphaEarth reproduces its old r to ±0.003 at the four large fires. The headline subset and target lower r slightly against the like-for-like column, because tiles that only touch the perimeter add easy low-change ground.
- **When Clay lands (#26),** re-run the same command. Clay joins the shared set, and AlphaEarth and TESSERA may move slightly; the own-tiles column shows by how much. Clay needs ≥ 33 of 36 patches in both years.
- **#30, #31 and #32** can read `data/interim/severity_a480/{fire}_primary.parquet` for the tile flags and labels, and use the same 12-tile blocks: `block_ids` here and `block_cv.assign_blocks` in #30 give the same partition. The folds (which blocks go together) are #30's own step.
- The legacy 500 m pipeline (`cosine_distance.py`, `correlate.py`, `visualize.py`) is retired for the poster. It is kept, unchanged, to reproduce the old numbers in the old-vs-new table.
