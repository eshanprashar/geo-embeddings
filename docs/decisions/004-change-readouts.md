# 004: Change readouts and the evaluation framework (difference vector → PCA → linear model, block CV, leave-one-fire-out)

**Status:** Proposed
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
| Penalty | Ridge alpha ∈ 10^−2…10^4, logistic C ∈ 10^−3…10^2, picked per fold and per k by an inner CV **of the same kind** as the outer one (3 inner block folds; leave-one-training-fire-out for LOFO) | all |
| k | Sweep k ∈ {3, 5, 10, 20, all}. **Headline k = 10** for every product (equal footing across 64 / 128 / 1,024-d); the full sweep is always reported | #29, #31, posters |
| Features | **Mean only** (`embedding`) is the default. Mean + std/min/max (decision 005) is reported beside it, not instead of it | all |
| **Headline scheme** | **Leave-one-fire-out (LOFO):** train on four fires, test on the fifth; report each test fire, the mean **and** the median over fires | #28, #29, #31 |
| LOFO overlap | Training drops every tile on the test fire's grid (Camp ↔ Dixie: 25–42 severity and 72–95 extent tiles) | all pooled analyses |
| Within-fire scheme | Spatial block CV, 5 folds, blocks `(ix // b, iy // b)` on the global lattice with **b = 12 tiles (5.76 km)** | #28, #29 |
| Fold rules | Folds ≤ number of blocks. Extent: folds ≤ blocks holding each class, and every training and test fold holds both burned and control tiles (reshuffled until true). Severity: GroupKFold balanced by tile count | all |
| Repeats | 3 fold shuffles per within-fire scheme; scores are averaged over them | all |
| Metrics | Severity: R², RMSE and Pearson r on pooled out-of-fold predictions. Extent: ROC AUC. Per-fold SD reported | all |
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

### Other-fire controls

The window is the primary pair [pre, post] inclusive, because a fire in either year changes that year's annual embedding. At the primary pairs this drops 367 Dixie controls (Sugar 2021, Sheep 2020, North Complex 2020, Hog 2020; the same 367 #22 found) and 18 Hermits Peak controls (Cuervito 2021). None are dropped at Camp, Creek or Marshall (Cherokee 2017, near Camp, is outside Camp's 2018–2019 window).

## Results (AlphaEarth, 2026-11-18)

`results/block_cv/alphaearth/`: `summary.csv`, `k_sweep.png`, `cv_gap.png`, `block_size.png`, `variogram.png`. Mean features, k = 10:

| Fire | Severity R²: random CV | block CV | **LOFO** | LOFO r | Extent AUC: block CV | **LOFO** |
|---|---|---|---|---|---|---|
| Camp | 0.946 | 0.938 | **0.918** | 0.959 | 0.999 | **0.996** |
| Creek | 0.964 | 0.960 | **0.886** | 0.962 | 0.999 | **0.993** |
| Dixie | 0.943 | 0.941 | **0.840** | 0.931 | 0.999 | **0.991** |
| Marshall | 0.549 | 0.039² | **−1.414** | 0.420 | 0.939 | **0.681** |
| Hermits Peak | 0.838 | 0.808 | **0.586** | 0.849 | 0.996 | **0.971** |
| Median over fires | 0.943 | 0.938 | **0.840** | 0.931 | 0.999 | **0.991** |
| Mean over fires | 0.848 | 0.737 | **0.363** | 0.824 | 0.986 | **0.927** |

² Four blocks, one test fold of 4 tiles: not a usable estimate. Marshall's number is the LOFO one.

What this shows:

1. **The random-vs-block gap is small at the four large fires** (severity R² drops by 0.002–0.03; extent AUC by ≤ 0.002), and it stays flat from 0.5 km to 12 km blocks. At 480 m, the mapping from embedding change to dNBR is local enough that neighbours leak little. The gap is large only at Marshall (0.55 → 0.04), where 107 tiles in 4 blocks leave little to train on. **The bigger drop is across fires:** LOFO severity R² falls to 0.84–0.92 at the California fires, 0.59 at Hermits Peak and below zero at Marshall.
2. **Severity transfer keeps the ranking better than the scale.** At Hermits Peak and Marshall, LOFO r (0.85, 0.42) is much higher than R² (0.59, −1.41): the model ranks tiles, but dNBR's scale differs between ecosystems. Report r beside R² for LOFO.
3. **Extent is saturated** (AUC ≥ 0.99 within fire, ≥ 0.97 LOFO) except Marshall LOFO (0.68). AUC on burned vs clean control barely separates methods at the large fires; #28 may want the harder "edge" tiles as a second test.
4. **k:** within fire, R² rises with k up to all 64 dimensions (median 0.71 → 0.94 → 0.97 for k = 3 → 10 → all). Under LOFO the median peaks at k = 10 (0.84; k = 20: 0.80, all: 0.78). k = 10 was chosen after seeing this AlphaEarth sweep and before any other product was run. It is not tuned per test fire, but it is not blind either, so the sweep is always reported.
5. **Mean + stats does not help.** At fixed k it is worse for severity (median −0.04 at k = 10), because 192 extra standardised dimensions dilute the leading components. At k = all it ties at the four large fires (±0.003), and at Marshall it is much worse. Extent is unchanged. For AlphaEarth burn severity at 480 m, decision 005's stats add nothing; TESSERA and Clay should still be checked.
6. **Marshall** (~6K acres, grass and suburban, December fire, MTBS *initial* assessment; decision 006) is out of distribution for the other four fires and too small for within-fire block CV. Report its n, and give the median over fires beside the mean, since Marshall's R² dominates the mean.

## Alternatives considered

- **Random CV (tile-level KFold).** Kept only as the inflated reference. The measured gap is small here, but this is not knowable in advance, and the gap at Marshall is large.
- **b from the raw dNBR range (b = 25, 12 km).** Leaves 12 severity blocks at Camp and 3 at Marshall (2–3 per fold), so scores swing with block placement. Over-conservative for the reason above.
- **Per-fire b from each fire's residual range** (Camp 8, Creek 7, Dixie 12, Marshall 9, Hermits Peak 28). Blocks of different size make per-fire scores harder to compare; rejected for one global b.
- **b = 8 (3.8 km), the median residual range.** Less conservative at Dixie and Hermits Peak; the block-size curve shows the scores barely differ.
- **PCA fitted on all tiles (as in DeltaBit).** Unsupervised, but it sees test tiles. Fitting inside folds costs nothing here.
- **No standardisation before PCA (as in DeltaBit).** Fine for mean-only within one product, but mean + stats mixes scales. Standardising always keeps the two feature sets like-for-like.
- **Choosing k by nested CV.** Out of scope for #30 (only k and the penalty are swept). A fixed headline k plus the full sweep is simpler to read on a poster.

## Consequences

- #28 imports `tile_table()` for its extent groups, so the other-fire rule lives in one place. Its trained metric is `cv_predict(task="extent", …)`.
- #29 reports severity with LOFO as the headline (R² **and** r), within-fire block CV second.
- #31 can pass `--product ndvi` (ΔNDVI is 1-d, so only `k = all`). On Camp, ΔNDVI alone reaches block-CV severity R² 0.947 against AlphaEarth's 0.938 at k = 10 and 0.979 at k = all. Both NDVI and dNBR come from Landsat red/NIR-type bands, so the beyond-NDVI test is where the embedding has to earn its place.
- TESSERA (#21) and Clay (#26) run with `--product tessera` / `--product clay` once their files exist; `EXPECTED_N_PIXELS` in `constants.py` sets their coverage filters.
- Marshall's within-fire block-CV numbers are not usable estimates. Report LOFO for Marshall, with its n.
- A full AlphaEarth run takes ~12 minutes on a laptop.
