# 013: Extent metric rules: groups, harder tests, tile set, intervals

**Status:** Accepted (2026-11-20)
**Date:** 2026-11-20 · **Issue:** #28 · **Builds on:** 001 (grid, clean control, AUC only), 004 (extent groups in `block_cv.tile_table()`, trained metric), 007 (labels), 009 (tile sets, block bootstrap)

## Context

#28 measures how well primary-pair embedding change separates burned tiles from unburned ones, for each product and fire. Earlier decisions already fix most of the rule:

- 001: the clean control, and AUC only (no accuracy or F1).
- 007: the label filter and `burned_frac`.
- 004: the extent groups in `tile_table()`, including the other-fire exclusion, and the trained readout.
- 009: the shared tile set and the 5.76 km block bootstrap.

Three things were still open:
- a harder test, because the headline test saturates;
- what to do with the tiles in neither group;
- how to put intervals on AUC.

Measured on 2026-11-20 (`python src/analysis/extent_a480.py`):

- **The inputs reproduce earlier numbers.** On Camp's tiles wholly inside the perimeter (n = 2,340) against clean controls (n = 969), the median cosine distance is 0.145 / 0.020 for AlphaEarth, 0.173 / 0.032 for TESSERA and 0.202 / 0.012 for Clay. These match the #20, #21 and #26 handoffs.
- **Training-free AUC, burned vs control, shared tiles** (95% block-bootstrap CI; n = burned / control):

  | Fire | n | AlphaEarth | TESSERA v1.1 | Clay | ΔNDVI (reference) |
  |---|---|---|---|---|---|
  | Camp | 1,999 / 968 | **0.989** [0.970, 0.999] | 0.968 [0.944, 0.988] | 0.959 [0.925, 0.987] | 0.992 |
  | Creek | 6,287 / 1,957 | **0.981** [0.971, 0.990] | 0.962 [0.945, 0.977] | 0.942 [0.916, 0.965] | 0.992 |
  | Dixie | 15,307 / 4,025 | 0.957 [0.936, 0.973] | 0.956 [0.935, 0.973] | 0.945 [0.919, 0.967] | 0.986 |
  | Marshall | 75 / 225 | 0.865 | 0.853 | 0.774 | 0.584 |
  | Hermits Peak | 5,125 / 1,813 | **0.964** [0.948, 0.976] | 0.913 [0.882, 0.938] | 0.855 [0.801, 0.899] | 0.954 |

  AUC(TESSERA) − AUC(AlphaEarth) on the same resamples excludes 0 at Camp (−0.020), Creek (−0.019) and Hermits Peak (−0.051). AUC(Clay) − AUC(AlphaEarth) excludes 0 at Camp, Creek and Hermits Peak (−0.029, −0.039, −0.109). At Dixie all three products tie. **The extent ranking is the reverse of the severity ranking (009).** Scoring each product on its own tiles changes AUC by at most 0.018.
- **Why the ranking reverses: the control tails.** TESSERA and Clay controls have heavier upper tails. Camp's 95th percentile of control distance is 0.050 for AlphaEarth, 0.101 for TESSERA and 0.158 for Clay. The share of burned tiles below that 95th percentile is 1% (AlphaEarth), 16% (TESSERA) and 29% (Clay) at Camp, and 14% / 34% / 63% at Hermits Peak. Some of that tail is real change that the labels do not call fire:
  - At Dixie, 409 of 4,025 controls lie on MTBS fires from 2012–2019, mostly Chips 2012 and Walker 2019. They make up 38–41% of every product's top 5% of controls, and those tiles have negative dNBR and NDVI gain, i.e. regrowth.
  - At Camp, a third of the top 5% of controls have `dnbr_mean` > 100.
- **The harder test (A, low severity) widens the gaps without changing the ranking.** Burned tiles whose `dnbr6_mode` is Low (class 2) against the same controls:

  | Fire | n | AlphaEarth | TESSERA v1.1 | Clay | ΔNDVI |
  |---|---|---|---|---|---|
  | Camp | 1,065 / 968 | 0.985 | 0.951 | 0.936 | 0.990 |
  | Creek | 3,367 / 1,957 | 0.970 | 0.932 | 0.896 | 0.988 |
  | Dixie | 5,956 / 4,025 | 0.921 | 0.916 | 0.911 | 0.981 |
  | Hermits Peak | 2,344 / 1,813 | 0.927 | 0.833 | 0.756 | 0.917 |

  At Marshall every burned tile has a Low mode, so test A equals the headline there.
- **Test B (partly burned, 0.1 ≤ `burned_frac` < 0.5) is hard for every product.** AlphaEarth scores 0.66–0.92, TESSERA 0.55–0.73 and Clay 0.62–0.80. Clay beats AlphaEarth only at Dixie (0.801 vs 0.722; the difference's CI is [+0.030, +0.131]). ΔNDVI leads at Dixie (0.874).
- **The other-fire rule matters only at Dixie.** It drops 367 controls there, and with them kept AlphaEarth's AUC falls from 0.957 to 0.936 (TESSERA 0.956 → 0.931, Clay 0.945 → 0.925). Hermits Peak loses 18 controls (AUC changes by ≤ 0.001). No other fire loses any.
- **Distance from the perimeter does not matter.** Median control distance is flat across 0.5–1, 1–1.4 and > 1.4 km at every fire and for every product. Creek's AlphaEarth controls sit at 0.10 at every distance (TESSERA 0.036, Clay 0.015). That is the whole-scene shift #29 suspected, not spill-over from the fire. AlphaEarth's burned tiles move further (median 0.28), so its Creek AUC stays at 0.981.
- **Clay cloud** (`clear_frac` < 0.9 in either scene). There are 42 such controls at Hermits Peak, with median distance 0.196 against 0.014 for all controls. Dropping them raises Clay's AUC from 0.855 to 0.871. There are 21 at Dixie (0.945 → 0.945) and 3 at Creek.
- **Trained extent saturates** (block_cv.py, k = all, LOFO). AlphaEarth scores 0.989–0.999 and TESSERA 0.977–0.999 at the four large fires, against ΔNDVI 0.954–0.992. At Marshall, AlphaEarth gets 0.726 and TESSERA 0.994 under LOFO. Clay's trained rows come from #69.

## Decision

### Rules at a glance

| Rule | Value | Used by |
|---|---|---|
| Groups | From `block_cv.tile_table()` (004): **burned** `burned_frac >= 0.5`; **control** `frac_in_perimeter == 0`, `dist_to_perimeter_m >= 480`, not on another MTBS fire that ignited in [pre, post]; **other_fire** would be a control but lies on such a fire; **edge** is everything else with valid labels. All need `n_valid >= 231` and a non-NaN `burned_frac` (007) | #28, #34 |
| Headline test | Burned vs control, training-free: ROC AUC of primary-pair cosine distance | #28, #34 |
| Harder test A (headline harder test) | Burned tiles whose `dnbr6_mode` is Low (class 2) vs control | #28, #34 |
| Harder test B (second row, not on the poster figure) | Tiles with `frac_in_perimeter > 0` and 0.1 ≤ `burned_frac` < 0.5 vs control | #28 |
| Other-fire check | Burned vs control + other_fire, reported beside the headline | #28 |
| Edge and other-fire tiles | Not scored. Counted and described (distance quartiles by group) | #28 |
| Tile set | Shared: every headline product covers the tile (`n_pixels >= 0.9 ×` expected) in both years (009). Each product on its own tiles is a check | #28 |
| Intervals | 95% spatial block bootstrap, 5.76 km blocks, 2,000 resamples, none below 10 blocks (009). AUC(product) − AUC(AlphaEarth) on the same resamples. Each resample's AUC uses exact mid-ranks of the resampled copies, so ties count half | #28 |
| Minimum group | No AUC when either side has fewer than 10 tiles | #28 |
| ΔNDVI reference | NDVI(pre) − NDVI(post) scored the same way, on the shared tiles that NDVI also covers. A reference row, not a product | #28, #34 |
| Clay cloud | AUC reported as is (003: `clear_frac` is QA, not a filter). AUC without controls whose `clear_frac` < 0.9 in either scene reported beside it | #28 |
| Trained metric | Not refitted. Read from `block_cv.py`'s `headline.csv`: LOFO headline, within-fire block CV second, k = all (004) | #28, #34 |

### Outputs

`python src/analysis/extent_a480.py` writes `results/extent_a480/`:

| File | Content |
|---|---|
| `counts.csv` | Tiles per group and fire, before and after each coverage filter |
| `auc.csv` | AUC with CI per fire × test × tile set × product |
| `auc_delta.csv` | AUC(product) − AUC(AlphaEarth), paired CI |
| `group_summary.csv` | Distance quartiles by group, with controls split by distance band |
| `clay_cloud.csv` | The Clay cloud check |
| `trained.csv` | Trained extent AUC per product and fire |
| `headline.md` | The poster table |
| `figures/extent_auc.png` | AUC by product × fire: three panels (burned, low severity, trained LOFO) |
| `figures/group_distributions.png` | Distance distributions by group |

Pass `--block-cv-dir` when the trained results live in another checkout.

## Alternatives considered

- **Test B (partly burned) as the headline harder test.** Lost. It mixes two questions: how much of the tile burned, and how a product averages change across 2,304 pixels (or 36 patches). It is reported as a second row.
- **Near controls only (480–1,440 m) as the harder test.** Lost. Control distance is flat with distance from the perimeter at every fire, so this test would not be harder.
- **Balanced accuracy at a fixed threshold.** Lost. A threshold needs choosing, and on cosine distance it would be fitted per fire. AUC needs no threshold, and 001 allows either.
- **Pooling fires into one AUC.** Lost. Each fire has its own distance scale (Creek's AlphaEarth floor is 0.10, Camp's 0.02), so a pooled AUC would partly measure that scale. The trained LOFO readout is the across-fire test.
- **Dropping cloudy Clay controls.** Lost. Decision 003 keeps `clear_frac` as QA. The check is reported instead.
- **Also excluding controls on older fires (before `pre`).** Not adopted. Regrowth on older scars is real land-surface change, and excluding it would favour whichever product ignores it. It is reported as a finding. A later decision can revisit it if the poster needs it.

## Consequences

- **The poster's extent and severity results rank the products differently.** For severity, TESSERA and Clay rank higher (009, 012). For training-free extent, AlphaEarth ranks higher, because its unburned tiles barely move. A single "best product" claim needs both.
- **Training-free ΔNDVI matches or beats every embedding** at Camp, Creek and Dixie, and nearly does at Hermits Peak. Extent alone does not show what embeddings add. That case rests on severity and the beyond-NDVI test (011), and on Marshall, where ΔNDVI fails (0.58; the March MTBS scenes, decision 006) and the embeddings reach 0.77–0.87.
- **Marshall has 8 blocks and so no intervals.** Report its n (75 / 225).
- **Clay's trained rows** appear when #69 has run `block_cv.py --product clay`. Rerun `extent_a480.py` then. Nothing else changes.
- Cloud is flagged only inside the perimeter (007), so cloud-affected controls are visible to Clay's `clear_frac` but not to the labels.
