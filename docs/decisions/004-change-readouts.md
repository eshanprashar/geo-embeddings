# 004: Change readouts and the evaluation framework (difference vector → PCA → linear model, block CV, leave-one-fire-out)

**Status:** Accepted (2026-11-19)
**Date:** 2026-11-18 · **Issue:** #30

## Context

Cosine distance between the pre- and post-fire embedding is one training-free number per tile. It discards the *direction* of change and cannot be compared fairly across products of 64 (AlphaEarth), 128 (TESSERA) and 1,024 (Clay) dimensions. The DeltaBit post (Robinson and Corley 2026, geospatialml.com) maps AlphaEarth change with the difference vector → PCA → logistic regression and finds that a linear model is enough. However, it fits PCA on all pixels and scores with random pixel-level CV. Neighbouring tiles are near-duplicates, so random CV can inflate scores. Decision 005 also added per-dimension std, min and max to every product file, and whether they help burn severity was open.

Measured for this decision (2026-11-18, AlphaEarth on the a480 grid, primary year pairs, labels from decision 007):

**Spatial autocorrelation (exponential variogram, practical range):**

| Fire | Raw dNBR, ring tiles | Raw dNBR, inside tiles | Severity model residuals¹ |
|---|---|---|---|
| Camp | 14.6 km | no sill (fire-wide gradient) | **3.9 km** |
| Creek | 12.1 km | no sill (short plateau at ~3 km, then a trend) | **3.3 km** |
| Dixie | 11.8 km | 16.3 km | **5.4 km** |
| Marshall | 4.6 km | 2.2 km (n = 107) | **4.4 km** (n = 107) |
| Hermits Peak | 6.9 km | 4.8 km | **13.3 km** |

¹ Ridge on PCA-10 of the mean difference vector, random-CV out-of-fold residuals. Extent (logistic) residuals give no usable range: they are ~0 almost everywhere because the classes separate well, and the fits run to the bounds.

**Spatial overlap between fires:** the Camp and Dixie rings share 127 tiles (Dixie started next to the Camp scar). Creek is 270–290 km from both.

## Decision

### Rules at a glance

| Rule | Value | Used by |
|---|---|---|
| Readouts | Keep **cosine distance** (training-free; #28, #29). Add the **difference vector** `d = x_post − x_pre` → StandardScaler → PCA(k) → **Ridge** (severity) or **LogisticRegression** (extent) | #28, #29, #31, #32 |
| Fitting | Scaler and PCA are fitted **inside each training fold only**; nothing sees test tiles. No whitening | all |
| Penalty | Ridge alpha ∈ 10^−2…10^6 (9 values), logistic C ∈ 10^−5…10^2 (8 values), picked per fold and per k by an inner CV **of the same kind** as the outer one (3 inner block folds; leave-one-training-fire-out for LOFO). **Ties go to the least regularisation** (smallest alpha, largest C). Inner folds with no defined score (a 1-tile test fold) are skipped. The run warns when the grid **binds**: the chosen value sits on an edge *and* beats its neighbour by > 0.001 in > 50% of folds. See "Penalty grid" | all |
| k | **Headline k = all**: Ridge / logistic on every dimension (PCA only rotates). **k = 10 is reported beside it** (`headline.csv`), and the sweep k ∈ {3, 5, 10, 20, all} is always reported (`k_comparison.csv`, `k_sweep.png`). See "Choosing k" | #29, #31, posters |
| Features | **Mean only** (`embedding`) is the default. Mean + std/min/max (decision 005) is reported beside it, not instead of it | all |
| **Headline scheme** | **Leave-one-fire-out (LOFO):** train on four fires, test on the fifth; report each test fire, the mean **and** the median over fires | #28, #29, #31 |
| LOFO overlap | Training drops every tile on the test fire's grid (Camp ↔ Dixie: 25–42 severity and 72–95 extent tiles) | all pooled analyses |
| Within-fire scheme | Spatial block CV, 5 folds, blocks `(ix // b, iy // b)` on the global lattice with **b = 12 tiles (5.76 km)** | #28, #29 |
| Fold rules | Folds ≤ number of blocks. Extent: folds ≤ blocks holding each class, and every training and test fold holds both burned and control tiles (reshuffled until true). Severity: GroupKFold balanced by tile count | all |
| Repeats | 3 fold shuffles per within-fire scheme; scores are averaged over them | all |
| Metrics | Severity: R², RMSE and Pearson r on pooled out-of-fold predictions; **under LOFO, always report r beside R²** (see "Why r beside R²"). Extent: ROC AUC, as the **mean of the per-fold AUCs** within fire (the pooled AUC is kept as `auc_pooled`); under LOFO each test fire is one model. Per-fold SD reported | all |
| Tiles | Product `n_pixels >= 0.9 ×` expected in **both** years (`EXPECTED_N_PIXELS`), labels `n_valid >= 231`, `burned_frac` not NaN | all |
| Severity target | `dnbr_mean` on inside-perimeter tiles (`inside_perimeter`) | #29 |
| Extent groups | Burned = `burned_frac >= 0.5`. Control = `frac_in_perimeter == 0`, `dist_to_perimeter_m >= 480` and **not overlapping another MTBS perimeter whose ignition year is in [pre, post]** (inclusive) | #28 |

Code: `src/analysis/block_cv.py`. `tile_table()` applies the label and control rules, `change_data()` builds the difference matrix for any product in the decision 001 contract, and `cv_predict()` runs one scheme. One command runs everything:

```shell
python src/analysis/block_cv.py --product alphaearth              # → results/block_cv/alphaearth/
python src/analysis/block_cv.py --product alphaearth --variogram  # also redraw the dNBR variograms
```

It works with any `data/processed/{product}/` folder: `embedding` list columns, or a scalar product such as `ndvi`, where only `k = all` applies. It checks the #20 reference number first (Camp 2018→2019 cosine distance, median 0.145 burned / 0.020 control).

### Why b = 12

Leakage in block CV comes from model **errors** that are correlated across the train/test boundary, not from the target being correlated (Roberts et al. 2017, *Ecography* 40:913). Much of dNBR's 12–15 km structure is the fire's own pattern, which the features capture. b = 12 (5.76 km) covers the severity residual range at four of five fires. Hermits Peak (13.3 km) is a stated caveat. The run also writes a score-vs-block-size curve for b = 1, 2, 4, 8, 12, 16 and 25, so other choices stay visible.

Blocks at b = 12 (severity / extent): Camp 33 / 42, Creek 77 / 94, Dixie 189 / 220, **Marshall 4 / 8** (4 folds each), Hermits Peak 71 / 90.

### Why LOFO is the headline

It answers the question the abstract's "universal features" framing asks: does a model trained elsewhere work on a new fire with no labels? Within-fire block CV answers a narrower question (mapping the rest of a partly labelled fire). It is reported second, together with the random-vs-block gap.

### Why r beside R² (leave-one-fire-out)

dNBR is how far the Normalised Burn Ratio fell. How far it *can* fall depends on how much vegetation there was. A crown fire in dense conifer drops it by 600–1,000; a complete burn in grass or shrub may drop it by only 100–300. The same severity therefore has different dNBR values in different ecosystems, and MTBS analysts set the class thresholds by hand for each fire:

| Fire | MTBS assessment | dNBR thresholds: Low / Moderate / High | Median dNBR, inside tiles | SD |
|---|---|---|---|---|
| Camp | Extended | 60 / 301 / 570 | 216 | 181 |
| Creek | Extended | 65 / 324 / 610 | 306 | 184 |
| Dixie | Extended | 70 / 304 / 570 | 357 | 206 |
| Hermits Peak | Extended | 32 / 202 / 425 | 179 | 155 |
| Marshall | Initial | 31 / none / none (9999) | 69 | 47 |

(Thresholds from the MTBS perimeter attributes `Low_T`, `Mod_T`, `High_T`. At Marshall the analyst assigned no moderate or high class.)

A model trained on four fires predicts dNBR on their scale. On a test fire with another scale, its predictions are off by a shift or a stretch even when the tiles are in the right order:

- **R²** asks whether the predicted *numbers* are right on the new fire. It counts the shift and stretch as error, and goes negative when those errors exceed the test fire's own spread (Marshall: SD 47).
- **Pearson r** asks whether the predictions *rank* the tiles in the right order, ignoring any linear rescaling.

So under LOFO, r measures transfer and R² measures transfer plus recalibration; both are reported. RdNBR (dNBR relative to pre-fire NBR) puts fires on a closer scale (median 291–583 at all five fires, Marshall 448). #29 can test it as a cross-fire target.

### Other-fire controls

The window is the primary pair [pre, post] inclusive, because a fire in either year changes that year's annual embedding. At the primary pairs this drops 367 Dixie controls (Sugar 2021, Sheep 2020, North Complex 2020, Hog 2020; the same 367 #22 found) and 18 Hermits Peak controls (Cuervito 2021). None are dropped at Camp, Creek or Marshall (Cherokee 2017, near Camp, is outside Camp's 2018–2019 window).

## Results (AlphaEarth, 2026-11-19)

Run of 2026-11-19 with the widened ridge grid (see "Penalty grid"). `results/block_cv/alphaearth/`: `headline.csv`, `k_comparison.csv`, `summary.csv`, `k_sweep.png`, `cv_gap.png`, `block_size.png`, `variogram.png`. Mean features.

**Headline, k = all:**

| Fire | Severity R²: random CV | block CV | **LOFO** | **LOFO r** | Extent AUC: block CV | **LOFO** |
|---|---|---|---|---|---|---|
| Camp | 0.983 | 0.979 | **0.906** | **0.959** | 0.998 | **0.999** |
| Creek | 0.978 | 0.973 | **0.892** | **0.975** | 1.000 | **0.998** |
| Dixie | 0.974 | 0.972 | **0.761** | **0.952** | 1.000 | **0.997** |
| Marshall | 0.621 | 0.157² | **−0.302** | **0.464** | 0.978 | **0.726** |
| Hermits Peak | 0.946 | 0.935 | **0.775** | **0.896** | 0.998 | **0.989** |
| Median over fires | 0.974 | 0.972 | **0.775** | **0.952** | 0.998 | **0.997** |
| Mean over fires | 0.901 | 0.803 | **0.607** | **0.849** | 0.995 | **0.942** |

² Four blocks, one test fold of 4 tiles: not a usable estimate (it moved from 0.53 to 0.16 when the ridge grid was widened). Marshall's number is the LOFO one.

**k = 10 beside k = all** (every number from the same folds):

| Summary | k = 10 | k = all |
|---|---|---|
| LOFO severity, median R² | 0.738 | **0.775** |
| LOFO severity, mean R² | 0.293 | **0.607** |
| LOFO severity, median r | 0.931 | **0.952** |
| Within-fire (block CV) severity, median R² | 0.938 | **0.972** |
| Hermits Peak, LOFO R² | 0.469 | **0.775** |
| Hermits Peak, block CV R² | 0.808 | **0.935** |
| LOFO extent, median AUC | 0.991 | **0.997** |

**Every k** (LOFO severity unless stated):

| k | 3 | 5 | 10 | 20 | all |
|---|---|---|---|---|---|
| Median R² | 0.467 | 0.588 | 0.738 | 0.751 | **0.775** |
| Mean R² | 0.171 | 0.358 | 0.293 | 0.489 | **0.607** |
| Median r | 0.838 | 0.883 | 0.931 | 0.941 | **0.952** |
| Within-fire median R² (block CV) | 0.710 | 0.807 | 0.938 | 0.955 | **0.972** |

### Choosing k

The first draft of this record (2026-11-18) made **k = 10** the headline. It was chosen from one statistic, the LOFO median R², which then peaked at k = 10 (0.840 vs 0.775 at all). Changed to **k = all** on 2026-11-19 because:

1. Every other summary favoured k = all. Once the ridge grid was widened (see "Penalty grid"), k = all wins on **every** summary, the median included (0.775 vs 0.738): the k = 10 peak was partly an artifact of the capped grid.
2. With five fires, the median is the third-best fire. In the first run that was Dixie (0.840 at k = 10, 0.761 at all), so the peak was essentially Dixie's.
3. Choosing k by looking at LOFO scores means choosing on the test fires.
4. PCA ranks components by variance, not by how useful they are for severity ("variance is not the same as predictive signal", DeltaBit). The signal that ΔNDVI misses lives in the smaller components: at Hermits Peak, AlphaEarth beats ΔNDVI clearly only at k = all (see Consequences).
5. Equal footing across 64 / 128 / 1,024-d products does not need a fixed k. Ridge (or logistic L2) on every dimension, with its penalty chosen by inner CV, is also comparable across products.

k = 10 stays in every output as the reduced-dimension comparison.

### Penalty grid

The first run used ridge alpha ∈ 10^−2…10^4. The orchestrator review (PR #55, 2026-11-19) found the inner CV picking **α = 10^4, the upper edge, in 21 of 25 LOFO fire × k cells**. Fixes:

- **Ridge grid widened to 10^−2…10^6.** A probe with the grid out to 10^8 put the LOFO optimum at 10^5 or below in every fold, so 10^6 is wide enough. The k = all headline is unchanged (its α was already 10^1–10^4). Small k under LOFO drops (k = 10: Camp 0.918 → 0.834, Creek 0.886 → 0.738, Hermits Peak 0.586 → 0.469). Within fire nothing moves except Marshall.
- **No ridge row picks 10^6** for AlphaEarth, ΔNDVI or TESSERA. Ridge often picks the *lower* edge (α = 0.01) within fire. With thousands of tiles and ≤ 256 standardised features, that is indistinguishable from no penalty, so it does not bind.
- **Logistic C, upper edge:** these picks are ties. Extent AUC is ~0.999 for every C; the edge's inner-CV gain over its neighbour is 0, and extending C to 10^5 changes no LOFO test AUC in the third decimal.
- **The warning therefore checks binding, not just the edge:** an edge pick that beats its neighbour by > 0.001 in > 50% of folds. `scores.csv` records both `penalty_at_edge` and `penalty_binding`.
- **Logistic C, lower edge:** with that check, TESSERA Camp extent (within fire) bound at C = 10^−3 (gains 0.002–0.004 AUC). A probe to 10^−6 put the optimum at 10^−4, so the C grid now starts at 10^−5. The AUC moved by ≤ 0.003.
- **Tie-breaking.** The first code took the first grid value on a tie, which became the *most* regularised C once the grid widened. For a 1-d feature (ΔNDVI), AUC is identical at every C. At C = 10^−5 the scores shrink to fold-specific intercepts, and the pooled AUC broke (Camp ΔNDVI 0.99 → 0.78). Ties now go to the least regularisation.
- **AUC averaged over folds.** Even with sensible C, each fold's logistic model has its own intercept and scale, so pooling their scores before ranking understates discrimination (TESSERA Camp, k = all: 0.983 pooled vs 0.992 averaged). Within-fire extent AUC is therefore the mean of per-fold AUCs (Forman and Scholz 2010, *SIGKDD Explorations* 12:49), with `auc_pooled` kept. This raised within-fire values slightly (AlphaEarth Marshall 0.948 → 0.978; ΔNDVI Marshall 0.36 → 0.59). LOFO is unaffected.
- **Undefined inner scores.** At Marshall with the largest blocks of the block-size curve, an inner test fold can hold one tile, where R² is undefined. The first code's `argmax` silently picked the NaN position; such folds are now skipped.
- **Still binding after all fixes:** one non-headline cell, TESSERA mean + stats, k = 3, LOFO extent (C = 10^−5 in 4 of 5 folds, gains 0.003–0.007). As C → 0, logistic weights approach the class-mean-difference direction, so lower C changes the ranking less and less. It is left as is and reported by the warning.
- Severity numbers did not change with any of the logistic fixes (differences < 10^−4).

### What the results show

1. **The random-vs-block gap is small at the four large fires** (severity R² −0.002 to −0.011 at k = all, −0.002 to −0.03 at k = 10; extent AUC ≤ 0.002), and flat from 0.5 to 12 km blocks. At 480 m, the mapping from embedding change to dNBR is local enough that neighbours leak little. The gap is large only at Marshall, where 107 tiles in 4 blocks leave little to train on. **The bigger drop comes from moving across fires:** LOFO severity R² is 0.76–0.91 at the California fires, 0.78 at Hermits Peak and below zero at Marshall.
2. **Severity transfer keeps the ranking better than the scale:** LOFO r is 0.90–0.98 at four fires, with R² well below it at Dixie, Hermits Peak and Marshall (see "Why r beside R²").
3. **Extent is saturated** at the four large fires (AUC ≥ 0.989 within fire and under LOFO). Marshall reaches 0.98 within fire and 0.73 under LOFO. AUC on burned vs clean control barely separates methods at the large fires; #28 may want the harder "edge" tiles as a second test.
4. **Mean + stats does not help at the headline k = all.** Within fire it ties at the four large fires (±0.003); under LOFO it is worse (median −0.02; Creek −0.07, Hermits Peak −0.08) and at Marshall. At k = 10 it is worse within fire (median −0.04: 192 extra standardised dimensions dilute the leading components) but better under LOFO (median +0.08), because mean-only k = 10 transfers poorly. Extent is unchanged. For AlphaEarth burn severity at 480 m, decision 005's stats add nothing; TESSERA and Clay should still be checked.
5. **Marshall** (~6K acres, grass and suburban, December fire, MTBS *initial* assessment; decision 006) is out of distribution for the other four fires and too small for within-fire block CV. Report its n, and give the median over fires beside the mean, since Marshall's R² dominates the mean.

## Alternatives considered

- **Random CV (tile-level KFold).** Kept only as the inflated reference. The measured gap is small here, but this is not knowable in advance, and the gap at Marshall is large.
- **b from the raw dNBR range (b = 25, 12 km).** Leaves 12 severity blocks at Camp and 3 at Marshall (2–3 per fold), so scores swing with block placement. Over-conservative for the reason above.
- **Per-fire b from each fire's residual range** (Camp 8, Creek 7, Dixie 12, Marshall 9, Hermits Peak 28). Blocks of different size make per-fire scores harder to compare; rejected for one global b.
- **b = 8 (3.8 km), the median residual range.** Less conservative at Dixie and Hermits Peak; the block-size curve shows the scores barely differ.
- **PCA fitted on all tiles (as in DeltaBit).** Unsupervised, but it sees test tiles. Fitting inside folds costs nothing here.
- **No standardisation before PCA (as in DeltaBit).** Fine for mean-only within one product, but mean + stats mixes scales. Standardising always keeps the two feature sets like-for-like.
- **Headline k = 10** (first draft). Rejected 2026-11-19; see "Choosing k". Still reported.
- **Choosing k by nested CV.** Out of scope for #30 (only k and the penalty are swept). A fixed headline plus the full sweep is simpler to read on a poster.

## Consequences

- #28 imports `tile_table()` for its extent groups, so the other-fire rule lives in one place. Its trained metric is `cv_predict(task="extent", …)`.
- #29 reports severity with LOFO as the headline (R² **and** r, k = all, with k = 10 beside it), within-fire block CV second. RdNBR is worth testing as a cross-fire target. This framework's target is `dnbr_mean`, matching decision 001's mean aggregation; #21's reference r table used `dnbr_median`. #29 should state which is its headline and report the other.
- #31 can pass `--product ndvi` (ΔNDVI is 1-d, so only `k = all`; `results/block_cv/ndvi/`). ΔNDVI alone is a strong baseline because dNBR and our NDVI both come from Landsat, in the same season a year apart (decision 006). Severity R², ΔNDVI → AlphaEarth k = all:
  - **California fires:** within fire 0.94–0.96 → 0.97–0.98. Under LOFO, ΔNDVI ranks tiles slightly *better* (r 0.97–0.98 vs 0.95–0.98).
  - **Hermits Peak:** within fire 0.74 → 0.94; LOFO 0.56 → 0.78 (r 0.87 → 0.90). This is where the embeddings add the most.
  - **Marshall:** ΔNDVI has no severity signal (within-fire r −0.34) and weak extent (AUC 0.59 within fire, 0.58 LOFO); AlphaEarth has more (LOFO r 0.46, extent AUC 0.98 within fire), but only 107 inside tiles.

  These compare each feature set alone; the joint model (ΔNDVI + embedding) is #31's test. The comparison was posted on #31 on 2026-11-19.
- TESSERA (#21) runs with `--product tessera` (v1.1, decision 008); its reference check (Camp 0.173 / 0.032) passes. Test run of 2026-11-19, mean features, k = all: within-fire severity R² 0.97–0.99 at the four large fires; LOFO severity median R² 0.888, median r 0.965; LOFO extent median AUC 0.994. These are #29's and #28's to report. Clay (#26) runs with `--product clay` once its files exist. `EXPECTED_N_PIXELS` in `constants.py` sets the coverage filters (`tessera` refers to `TESSERA_EXPECTED_PIXELS`).
- Marshall's within-fire block-CV numbers are not usable estimates. Report LOFO for Marshall, with its n.
- A full AlphaEarth run takes ~12 minutes on a laptop.
