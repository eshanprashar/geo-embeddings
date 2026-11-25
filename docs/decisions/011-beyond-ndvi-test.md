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

## Update with Clay (2026-11-21, #69)

Clay v1.5 (recipe A, decisions 003 and 010) re-run through the same command. Nothing in the rules changes. The results above are kept as they were; the changes they need are listed under "What changes for AlphaEarth and TESSERA".

```shell
python src/analysis/beyond_ndvi.py      # → results/beyond_ndvi/ (6 h 49 min with Clay, run beside the Clay block CV)
```

Almost all of the runtime is Clay's 4,096-dim mean+stats check (2 h 13 min for its LOFO alone). Peak memory footprint was 14.8 GB.

Shared inside-perimeter tiles with Clay in the set: Camp 2,641, Creek 6,657 (−1), Dixie 16,873, Marshall 104 (−3), Hermits Peak 6,133. The penalty grid binds in 0 of 320 score rows. The Landsat 9 check is unchanged.

### Q1 with Clay

Pearson r, inside the perimeter, 95% block-bootstrap CI:

| Fire | Clay cos vs NDVI loss | Clay ‖d‖ vs NDVI loss | Clay cos vs dNBR | AlphaEarth cos vs NDVI loss | TESSERA cos vs NDVI loss |
|---|---|---|---|---|---|
| Camp | 0.902 [0.875, 0.924] | 0.897 [0.867, 0.922] | 0.931 [0.910, 0.948] | 0.855 | 0.904 |
| Creek | 0.871 [0.850, 0.891] | 0.950 [0.939, 0.960] | 0.858 [0.833, 0.883] | 0.693 | 0.912 |
| Dixie | 0.842 [0.815, 0.868] | 0.933 [0.923, 0.942] | 0.846 [0.825, 0.868] | 0.837 | 0.901 |
| Hermits Peak | 0.824 [0.786, 0.854] | 0.841 [0.793, 0.880] | 0.752 [0.708, 0.794] | 0.791 | 0.796 |
| Marshall (n = 104) | 0.524 | 0.244 | −0.066 | 0.127 | 0.037 |

- Clay's cosine distance shares 68–81% of its variance with NDVI loss at the large fires, inside the 48–83% range of the other two products. The Q1 reading does not change.
- **Clay is the opposite of TESSERA on ‖d‖.** For Clay, ‖d‖ tracks NDVI loss as well as cosine distance or better (Creek 0.950 vs 0.871, Dixie 0.933 vs 0.842). Cosine distance stays the training-free readout (004). r(‖d‖, dNBR) is not computed here.
- Hermits Peak is Clay's weakest fire against dNBR (0.752, against 0.816 for both other products). The #69 cloud check (`severity_a480.py --cloud-check`) shows the gap does not close when Clay-cloudy tiles go.

### Q2 with Clay

**Within fire (block CV), k = all:**

| Fire | ΔNDVI alone | + Clay | ΔR² | Folds > 0 |
|---|---|---|---|---|
| Camp | 0.949 | 0.996 | +0.047 [+0.037, +0.065] | 15/15 |
| Creek | 0.959 | 0.991 | +0.032 [+0.026, +0.038] | 15/15 |
| Dixie | 0.938 | 0.995 | +0.058 [+0.051, +0.065] | 15/15 |
| Hermits Peak | 0.744 | 0.938 | +0.193 [+0.145, +0.245] | 15/15 |
| Marshall | −0.181 | 0.570 | +0.751 (no CI) | 12/12 |

- Clay ties TESSERA within fire. Median gain over five fires: Clay +0.058, TESSERA +0.055, AlphaEarth +0.041.
- As for the other products, B is at most 0.001 above the embedding alone.
- At k = 10 the gain is +0.039, the same as TESSERA's.

**Leave-one-fire-out (headline), k = all:**

| Fire | ΔNDVI alone R² (r) | Clay alone R² (r) | ΔNDVI + Clay R² (r) | ΔR² | Δr |
|---|---|---|---|---|---|
| Camp | 0.893 (0.976) | 0.962 (0.993) | 0.972 (0.994) | +0.079 [+0.058, +0.114] | **+0.018 [+0.013, +0.026]** |
| Creek | 0.854 (0.980) | 0.975 (0.988) | 0.978 (0.989) | +0.124 [+0.114, +0.135] | **+0.009 [+0.007, +0.012]** |
| Dixie | 0.744 (0.969) | 0.947 (0.987) | 0.931 (0.988) | +0.187 [+0.164, +0.212] | **+0.019 [+0.015, +0.023]** |
| Hermits Peak | 0.562 (0.868) | 0.679 (0.898) | 0.682 (0.899) | +0.120 [+0.054, +0.181] | **+0.032 [+0.005, +0.058]** |
| Marshall | −6.340 (0.118) | 0.028 (0.715) | 0.143 (0.725) | +6.482 | +0.607 |

- **Clay is the only product whose transfer gain (Δr) has a CI above 0 at all four large fires, including California.** On a new fire, Clay alone ranks tiles better than ΔNDVI alone (r 0.987–0.993 vs 0.969–0.980 in California).
- **How this relates to Kamran et al.** They found AlphaEarth has "no consistent advantage" over a spectral-index baseline for ordering severity. We find the same for AlphaEarth, and for TESSERA, in California. With Clay the conclusion is different: a model trained on other fires ranks severity better with Clay than with ΔNDVI alone, at every large fire. They did not test Clay. Whether the gain reflects the model or its input is not yet known: see "Confound" below and #78.
- **The difference appears only in the trained, transferred model.** Clay's training-free cosine distance does not beat the index: r with dNBR is 0.931, 0.858 and 0.846 in California, against 0.969–0.980 for NDVI loss. Kamran et al.'s comparison is training-free, so on that comparison Clay would likely land where AlphaEarth did.
- **Calibration transfers too.** LOFO ΔNDVI alone tilts by class: High is under-predicted and Unburned-to-Low over-predicted (Creek −125 / +76 dNBR, Dixie −166 / +60). With Clay added, the bias in California is almost flat across classes, with a per-fire offset (Camp +21 to +32, Creek −13 to +9, Dixie −58 to −35; `q2_classes.csv`). That flat bias is why Clay's LOFO R² is high and stable. At Hermits Peak the tilt remains (+104 Unburned-to-Low, 0 High).
- **It needs k = all.** At k = 10, Clay's LOFO gain is negative at Dixie (ΔR² −0.104, Δr −0.006) and Hermits Peak (ΔR² −0.214). Median over the four large fires: ΔR² −0.056, Δr −0.013. Ten PCs of 1,024 dimensions lose what transfers.
- **Confound: Clay's input is closer to the target than the baseline's.** Clay's gain may come from its input rather than from the foundation model. Two differences point that way:
  - **Timing:** recipe A is a single Sentinel-2 scene within ±30 days of the MTBS scene's day of year (decision 003). ΔNDVI is a Landsat Jun–Sep median, and AlphaEarth and TESSERA are annual.
  - **Bands:** recipe A includes SWIR (B11, B12). dNBR is computed from NIR and SWIR on the MTBS scenes, and ΔNDVI has no SWIR.

  Marshall fits this reading. Its MTBS scenes are from March, but Clay's target there is 15 July (decision 003), and Clay's LOFO R² at Marshall is 0.03.

  The control is #78: a same-scene Sentinel-2 ΔNBR / ΔNDVI baseline. If Clay's gain survives that baseline, it is a new result; otherwise it comes from input timing and bands. Camp's recipe B (Jun–Sep median, `clay_b/`) would separate timing only, not bands.

  The LOFO comparison between products stays a fair *product* comparison (each product as it is delivered), but Clay's lead is partly an input difference.
- **Mean + stats (005), k = all:** within fire it lowers Clay slightly (Camp 0.996 → 0.989, Creek 0.991 → 0.986, Hermits Peak 0.938 → 0.927; Dixie ties). Under LOFO it ties in California (±0.002) and raises Hermits Peak (0.682 → 0.744).

### What changes for AlphaEarth and TESSERA

Every AlphaEarth and TESSERA row is within ±0.003 of the results above, except these:

| Row | Was | Now | Why |
|---|---|---|---|
| LOFO Dixie, ΔNDVI + TESSERA, k = all | R² 0.765, ΔR² +0.021 [−0.002, +0.043], Δr −0.010 [−0.017, −0.005] | R² 0.927, ΔR² +0.183 [+0.154, +0.212], Δr −0.005 [−0.011, +0.001] | Inner CV now picks penalty 10⁴, not 10⁵ |
| LOFO Camp, ΔNDVI + TESSERA mean+stats, k = all | R² 0.945 | R² 0.863 | Inner CV now picks 10⁵, not 10⁻² |
| Marshall, every row | n = 107 | n = 104 | Three tiles fail Clay's coverage. r moves by up to 0.045 (TESSERA cos vs dNBR 0.130 → 0.175); LOFO ΔNDVI alone −6.404 → −6.340 |
| Q1 ring rows, Creek and Dixie | | up to +0.005 | The ring loses 8 and 10 tiles |

Both TESSERA changes are penalty flips. Losing 4 tiles from the training fires moves the inner-CV choice by one or more powers of ten. Δr moves by 0.007 or less in both, so the ranking reading holds and the instability is in calibration, as the Results already said. Three sentences above no longer hold:
- **"below 0 (CI excludes 0) … at Dixie for TESSERA"** (LOFO bullets): TESSERA's Δr at Dixie now has a CI that includes 0. Creek, for both products, still excludes 0.
- **The Dixie TESSERA example of unstable LOFO R² (0.744 / 0.930 / 0.765):** it is now 0.744 / 0.930 / 0.927. Creek AlphaEarth (0.854 / 0.891 / 0.772) still shows the effect. The Dixie row going away under a 4-tile change is itself the clearest example.
- **"raises B's R² in 7 of the 8 large-fire cells"** (mean + stats check): now 5 of 8. Camp TESSERA (0.897 → 0.863) and Dixie TESSERA (0.927 → 0.839) now go down, as does Dixie AlphaEarth (−0.018).

### Consequences of the update

- **Poster message for Q2:**
  - Within a fire, all three embeddings explain most of what ΔNDVI misses.
  - Transferred to a new fire, AlphaEarth and TESSERA do not improve the ranking in California.
  - Clay does, at every large fire (Δr +0.009 to +0.032), and only at k = all.
  - **Provisional until #78:** if Clay's gain survives a same-scene ΔNBR baseline, it is a new result. Otherwise the gain comes from the input's timing and bands.
  - Framing: for AlphaEarth we reproduce Kamran et al. (no consistent advantage over a spectral index). Clay, which they did not test, ranks severity better than ΔNDVI alone when trained on other fires. Whether that comes from the model or from its date-matched, SWIR-bearing input is open until #78.
- The penalty flips mean a single LOFO R² for the joint model should not be quoted without its r. Δr is the number to quote, as 004 already says.
- Clay's LOFO gain at k = all against its loss at k = 10 is a feature-count result, not a separate model. Report both, as for the other products.
- **2026-11-21:** the same-scene Sentinel-2 control for Clay's gain is pre-registered in [015](015-same-scene-s2-index-control.md) (#78). Its results are recorded there, not here.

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

    > **Amendment (citation, 2026-11-25, #101):** only Kamran et al. (post-fire change against MTBS severity, our year-pair rule) is a direct comparison. Read the Stark et al. half as "consistent in direction with Stark et al., who test frozen pre-fire embeddings for burned vs unburned, a different task".
- **Poster message for Q1:**
  - Embedding change shares 48–83% of its variance with NDVI loss at the large fires: largely, but not only, greenness.
  - Q1 cannot separate greenness from severity where ΔNDVI ≈ dNBR, which is why Q2 is the test.
- The ΔNDVI baseline and dNBR are both Landsat. The California gains are measured against a near-copy of the target; a non-Landsat reference (e.g. CBI plots) is a post-conference item.
- **When Clay lands (#26),** re-run the same command. Clay joins the shared set, so every row may move slightly. Done in #69: see "Update with Clay".
- **RdNBR as a cross-fire target** may stabilise LOFO R² for the joint model. Not done here (009 reports RdNBR for the training-free r only).
- `block_cv.cv_predict` and `Reducer` take `keep=` (columns that bypass the PCA). `change_data` takes a precomputed tile table. Default behaviour, and #30's numbers, are unchanged.
- #32 (fire-year condition) can reuse `beyond_ndvi.fire_data()` and the paired bootstrap for other year pairs.
