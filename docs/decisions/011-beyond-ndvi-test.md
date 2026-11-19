# 011: Beyond-NDVI test: how Q1 and Q2 are measured

**Status:** Accepted (2026-11-19)
**Date:** 2026-11-19 · **Issue:** #31 · **Builds on:** 004 (models, folds, LOFO), 006 (NDVI window), 007 (labels), 009 (tile set, block bootstrap)

## Context

The abstract asks two questions:
- **Q1:** does embedding change track ΔNDVI? If almost perfectly, an embedding is mostly a greenness index.
- **Q2:** do embeddings predict severity beyond ΔNDVI?

Decisions 004 and 009 fix the models, folds, tiles and intervals for each feature set on its own. Comparing two nested models still leaves four choices, and each changes the poster's numbers:
- how ΔNDVI enters the joint model when only k PCs are kept;
- which tiles and folds the models share;
- how to put an interval on the gain;
- how to treat Marshall.

ΔNDVI alone is a strong baseline (#30): dNBR and our NDVI are both Landsat, in the same season a year apart (decision 006). Closest prior work:
- **Kamran et al. (NeurIPS 2026 REO-2):** AlphaEarth displacement orders severity within 10 MTBS fires (median ρ 0.71) with "no consistent advantage" over a Sentinel-2 burn-ratio / vegetation-index baseline.
- **Stark et al. (arXiv 2609.34602):** frozen pre-fire embeddings beat spectral indices within fire but lose 0.15–0.18 AUC on a held-out fire, against 0.06 for the indices.

Neither fits a joint model of index + embedding, which is what Q2 tests.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Pair, target, subset | Primary pair; `dnbr_mean`; `inside_perimeter` (004, 009) |
| Tiles | **Shared set:** labels pass (007), and NDVI **and every embedding product** have `n_pixels >= 0.9 ×` expected in both years. Every model and every product is scored on the same tiles. Clay joins the set when its files exist (the set then shrinks slightly; re-run) |
| Q1 | Pearson (headline) and Spearman r of cosine distance and of ‖d‖ against **NDVI loss = −ΔNDVI** (positive r = more change where more greenness is lost). Reference rows on the same tiles: r(NDVI loss, dNBR) and r(cosine distance, dNBR). Whole ring (burned + unburned) reported too |
| Q2 models | **A** `dnbr_mean ~ ΔNDVI`; **E** `~ PC1…PCk(d)` (embedding alone, the 004 model); **B** `~ ΔNDVI + PC1…PCk(d)`. StandardScaler → PCA → Ridge with the penalty chosen by inner CV, as in 004 |
| ΔNDVI in B | **Bypasses the PCA** (`block_cv.cv_predict(..., keep=1)`): standardised, always in the model; k counts embedding PCs only. At k = all this equals PCA on all columns |
| k | Headline k = all, k = 10 beside it (004) |
| Folds | Within fire: block CV, 5.76 km blocks, 5 folds, 3 repeats. Each repeat's outer folds are generated once and **passed to every model** (`splits=`). LOFO: the same four-train / one-test splits for every model, training tiles on the test fire's grid dropped (004) |
| Gain | ΔR² = R²(B) − R²(A) and Δr = r(B) − r(A) on the pooled out-of-fold predictions. **Under LOFO, Δr is the transfer gain**; ΔR² also counts cross-fire recalibration (004, "Why r beside R²") |
| Intervals | (i) **Paired spatial block bootstrap** of the out-of-fold predictions: A and B on the same resampled 5.76 km blocks, 2,000 resamples, seed 29 (009). Within fire, each resample's gain is averaged over the 3 repeats. No CI below 10 blocks. (ii) Within fire, the per-fold ΔR² (15 folds): mean, SD, range and folds > 0 |
| Summaries | Median over all five fires (004) **and** median over the four large fires (009 keeps Marshall out of averages) |
| Marshall | Reported per fire with n, no CI (4 blocks), flagged: MTBS initial assessment from March scenes vs Jun–Sep NDVI (006). Left out of the Q2 figure: ΔNDVI alone has LOFO R² −6.4 there, so its "gain" (+4 to +6) would set the axis |
| Checks | Penalty binding per row (004). Embedding mean + std/min/max (005) in B, k = all, once. Landsat 9: mean `ndvi_n_obs` per pair year and r(ΔNDVI, Δ`ndvi_n_obs`) on clean controls (#20 handoff). RMSE and bias per `dnbr6_mode` class for A, E and B |

Code: `src/analysis/beyond_ndvi.py`. One command writes every table and figure:

```shell
python src/analysis/beyond_ndvi.py      # → results/beyond_ndvi/ (~5 min for AlphaEarth + TESSERA)
```

Outputs: `headline.md` (all tables below), `q1.csv`, `landsat9_check.csv`, `q2_scores.csv`, `q2_gain.csv`, `q2_summary.csv`, `q2_classes.csv`, `q1.png`, `q2_gain.png`.

## Results (2026-11-19, AlphaEarth and TESSERA v1.1)

Shared inside-perimeter tiles: Camp 2,641, Creek 6,658, Dixie 16,873, Marshall 107, Hermits Peak 6,133. The penalty grid binds in 0 of 220 score rows. The "alone" rows reproduce #30 to ±0.003. The differences come from the shared tile set, e.g. LOFO ΔNDVI at Camp: 0.893 here vs 0.890.

### Q1: embedding change tracks NDVI loss strongly, but not completely

Pearson r, inside the perimeter, 95% block-bootstrap CI:

| Fire | AlphaEarth cos vs NDVI loss | TESSERA cos vs NDVI loss | NDVI loss vs dNBR | AlphaEarth cos vs dNBR | TESSERA cos vs dNBR |
|---|---|---|---|---|---|
| Camp | 0.855 [0.822, 0.885] | 0.904 [0.875, 0.927] | 0.976 | 0.869 | 0.916 |
| Creek | 0.693 [0.630, 0.755] | 0.912 [0.890, 0.932] | 0.980 | 0.686 | 0.897 |
| Dixie | 0.837 [0.810, 0.860] | 0.901 [0.886, 0.914] | 0.969 | 0.840 | 0.878 |
| Hermits Peak | 0.791 [0.746, 0.831] | 0.796 [0.740, 0.844] | 0.868 | 0.816 | 0.816 |
| Marshall (n = 107) | 0.113 | 0.030 | 0.122 | 0.003 | 0.130 |

- At the four large fires, NDVI loss explains 48–83% of the variance in cosine distance (r² from r = 0.69–0.91). So embedding change is largely, but not only, a greenness signal.
- Cosine distance tracks NDVI loss about as well as it tracks dNBR, and the two agree within 0.03 at every large fire. In California, NDVI loss is itself almost dNBR (r 0.97–0.98), so Q1 alone cannot separate "greenness" from "severity". Q2 can.
- ‖d‖ agrees with cosine distance for AlphaEarth (±0.01). For TESSERA it is lower and noisier (Camp 0.644 [0.479, 0.787]), so cosine distance stays the training-free readout (004).

### Q2: within a fire, the embedding adds clearly; on a new fire, it adds to the ranking only at Hermits Peak (TESSERA)

**Within fire (block CV), k = all:** R² of ΔNDVI alone → ΔNDVI + embedding, with ΔR² [95% CI] and folds > 0.

| Fire | ΔNDVI alone | + AlphaEarth | ΔR² | + TESSERA | ΔR² |
|---|---|---|---|---|---|
| Camp | 0.949 | 0.983 | +0.035 [+0.026, +0.050] (15/15) | 0.994 | +0.045 [+0.036, +0.063] (15/15) |
| Creek | 0.959 | 0.984 | +0.025 [+0.021, +0.030] (15/15) | 0.991 | +0.032 [+0.027, +0.039] (15/15) |
| Dixie | 0.938 | 0.979 | +0.041 [+0.035, +0.048] (15/15) | 0.993 | +0.055 [+0.049, +0.062] (15/15) |
| Hermits Peak | 0.744 | 0.940 | +0.196 [+0.145, +0.250] (15/15) | 0.966 | +0.221 [+0.170, +0.276] (15/15) |
| Marshall | −0.214 | 0.154 | +0.368 (no CI) | 0.647 | +0.860 (no CI) |

- The CI excludes 0 at every large fire for both products, and every fold gains. The embedding removes 61–89% of the variance ΔNDVI leaves unexplained.
- B is at most 0.011 above E (the embedding alone, e.g. TESSERA 0.990 → 0.991 at Creek). Within a fire, the embedding already carries what ΔNDVI knows.
- At k = 10 the gains are smaller but still positive everywhere (median +0.025 AlphaEarth, +0.039 TESSERA).

**Leave-one-fire-out (headline), k = all:** Δr is the transfer gain; ΔR² also counts recalibration.

| Fire | ΔNDVI alone R² (r) | + AlphaEarth: ΔR² | Δr | + TESSERA: ΔR² | Δr |
|---|---|---|---|---|---|
| Camp | 0.893 (0.976) | −0.017 [−0.066, +0.032] | −0.007 [−0.018, +0.001] | +0.005 [−0.051, +0.060] | −0.002 [−0.014, +0.008] |
| Creek | 0.853 (0.980) | −0.082 [−0.108, −0.056] | −0.025 [−0.035, −0.015] | +0.045 [+0.005, +0.079] | −0.014 [−0.021, −0.007] |
| Dixie | 0.744 (0.969) | +0.125 [+0.090, +0.159] | +0.000 [−0.005, +0.005] | +0.021 [−0.002, +0.043] | −0.010 [−0.017, −0.005] |
| Hermits Peak | 0.562 (0.868) | +0.061 [−0.030, +0.134] | +0.013 [−0.023, +0.045] | +0.226 [+0.157, +0.297] | **+0.065 [+0.038, +0.093]** |
| Marshall | −6.404 (0.122) | +4.426 | +0.345 | +6.303 | +0.520 |

- **California fires:** adding the embedding does not improve how a model trained elsewhere ranks tiles. Δr is −0.025 to 0.000, and below 0 (CI excludes 0) at Creek for both products and at Dixie for TESSERA. ΔNDVI alone already ranks at r 0.97–0.98. This agrees with Kamran et al.
- **Hermits Peak:** TESSERA adds to the ranking (Δr +0.065, CI excludes 0; R² 0.56 → 0.79). AlphaEarth's gain there has a CI that includes 0.
- **LOFO R² of the joint model is unstable:** it can fall below both single models (Creek AlphaEarth: 0.853 / 0.891 / 0.772; Dixie TESSERA: 0.744 / 0.930 / 0.765) while r barely moves. This is calibration, not ranking. Per class, LOFO errors are mostly bias: ΔNDVI alone under-predicts High tiles by 40–170 dNBR and over-predicts Unburned-to-Low tiles by 60–140 (`q2_classes.csv`). Adding ΔNDVI shifts that bias pattern differently at each fire. dNBR's scale differs between fires (004), and a target on a common scale (RdNBR) is the obvious next test.

### Checks

- **Landsat 9 (`ndvi_n_obs`):**
  - Observations rise from 2022: Dixie 7.2 → 14.7, Hermits Peak 4.0 → 9.0, Marshall 8.1 → 21.4 per tile, inside the perimeter.
  - On clean controls, ΔNDVI does not track the change in observation count at Camp, Creek or Dixie (r −0.09 to +0.09, CIs include 0). At Hermits Peak it does: r +0.36 [+0.26, +0.46], from an implied SD of 0.018 in ΔNDVI against 0.085 inside the perimeter.
  - Giving model A the observation counts (pre, post and change) lifts Hermits Peak within-fire R² from 0.745 to 0.765. With TESSERA added, R² stays at 0.966. A sparse pre-fire composite (4 clear scenes in 2021) costs ΔNDVI about 0.02 of the 0.22 gap at Hermits Peak, not the gap.
- **Mean + stats (005), k = all:**
  - Within fire, it ties (±0.003 at the large fires).
  - Under LOFO, it raises B's R² in 7 of the 8 large-fire cells (+0.016 to +0.086; Dixie AlphaEarth −0.018). In #30 it lowered the embedding alone under LOFO.
  - It is reported as a check, not the main model.

## Alternatives considered

- **ΔNDVI inside the PCA** (PCA of [ΔNDVI, d]). At k = 10, ΔNDVI would be blended into the components, so B would no longer contain ΔNDVI whole and could score below A for that reason alone. Lost; identical at k = all.
- **Each model on its own tiles.** Then gains would partly reflect different ground. Lost, as in 009; the shared set costs 18–68 inside tiles per fire today (Dixie: 68 of 16,941).
- **Per-fold differences only.** They give a spread within fire, but nothing under LOFO, where each fire is one fold. The paired block bootstrap works for both schemes. Both are kept within fire.
- **Tile-level bootstrap or a nested F-test.** These treat tiles as independent. Residuals stay correlated over several km (009), so the intervals would be far too narrow.
- **Two-stage model** (predict the residual of dNBR ~ ΔNDVI from the embedding). It fixes the ΔNDVI coefficient before the embedding is seen, so it can only do worse than B in-sample. The issue and the abstract specify the joint model.
- **Mean over fires as the only summary.** Marshall's LOFO R² (−6.4 for ΔNDVI) would dominate it.

## Consequences

- **Poster message for Q2:**
  - Within a fire, embeddings explain most of what ΔNDVI misses (ΔR² +0.03 to +0.05 in California, +0.20 to +0.22 at Hermits Peak; every fold gains).
  - Transferred to a new fire, they do not improve the ranking in California. They do at Hermits Peak with TESSERA (Δr +0.065).
  - A small or null transfer gain in California agrees with Kamran et al. and Stark et al.
- **Poster message for Q1:**
  - Embedding change shares 48–83% of its variance with NDVI loss at the large fires: largely, but not only, greenness.
  - Q1 cannot separate greenness from severity where ΔNDVI ≈ dNBR, which is why Q2 is the test.
- The ΔNDVI baseline and dNBR are both Landsat. The California gains are measured against a near-copy of the target; a non-Landsat reference (e.g. CBI plots) is a post-conference item.
- **When Clay lands (#26),** re-run the same command. Clay joins the shared set, so every row may move slightly.
- **RdNBR as a cross-fire target** may stabilise LOFO R² for the joint model. Not done here (009 reports RdNBR for the training-free r only).
- `block_cv.cv_predict` and `Reducer` take `keep=` (columns that bypass the PCA). `change_data` takes a precomputed tile table. Default behaviour, and #30's numbers, are unchanged.
- #32 (fire-year condition) can reuse `beyond_ndvi.fire_data()` and the paired bootstrap for other year pairs.
