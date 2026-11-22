# 002: Fire-year condition: E−1→E0 and E0→E+1 pairs as a sensitivity result

**Status:** Accepted (2026-11-21)
**Date:** 2026-11-21 · **Issue:** #32 · **Builds on:** 004 (extent groups, other-fire rule), 007 (labels), 008 (TESSERA v1.1, 2017 gaps), 009 (severity rules, block bootstrap), 013 (extent rules)

Written before any fire-year metric was computed. The rules and the expectation below are fixed; results are added in a Results section without changing them. A rule that has to change after results exist is recorded there as a deviation, with the reason.

## Context

AlphaEarth and TESSERA give one embedding per calendar year. The primary pairs skip the fire year (E0) because its embedding mixes pre- and post-fire conditions; Camp is the exception, since its fire year (2018) is mostly pre-fire and the primary pair starts there. Knezevic et al. (arXiv 2609.25731) find that TESSERA's fire-year (E0) embedding separates burned from unburned ground best (k-means agreement 0.90 at E0 vs 0.65 at E−1 and 0.72 at E+1), and they map burned area from E0 alone. Whether a change pair that includes E0 also helps TESSERA on severity is untested; this decision tests it, since skipping E0 may understate TESSERA. The plan (decision 002, agreed in principle) adds the pairs that include E0 as a sensitivity result: the primary pairs stay the headline and every pair is reported.

How much of the fire year lies after ignition (MTBS ignition date):

| Fire | Ignition | Share of E0 after ignition | Primary | E−1→E0 | E0→E+1 |
|---|---|---|---|---|---|
| Camp | 2018-11-08 | 15% | 2018→2019 | 2017→2018 | 2018→2019 (= primary) |
| Creek | 2020-09-05 | 32% | 2019→2021 | 2019→2020 | 2020→2021 |
| Dixie | 2021-07-14 | 47% | 2020→2022 | 2020→2021 | 2021→2022 |
| Marshall | 2021-12-30 | 0.5% | 2020→2022 | 2020→2021 | 2021→2022 |
| Hermits Peak | 2022-04-06 | 74% | 2021→2023 | 2021→2022 | 2022→2023 |

Comparing a fire-year pair with the primary pair needs the same tiles in both, and two things would otherwise differ (tile counts measured on 2026-11-21, before any metric):

- **Coverage.** A tile is scored only if both products cover ≥ 90% of it in both years (009). TESSERA v1.1 has gaps in 2017 (008), so Camp's 2017→2018 pair loses tiles the primary pair has: 75 of 2,641 inside-perimeter tiles (2.8%) and 70 of 1,999 burned tiles (3.5%). Elsewhere, requiring every year of all three pairs costs 3 inside-perimeter tiles (Dixie) or none.
- **Extent controls.** Controls exclude tiles on another MTBS fire that ignited in [pre, post] (004), so the control set moves with the pair. At Dixie, the 2020 North Complex, Sheep and Hog fires are excluded from the primary (2020→2022) and E−1→E0 (2020→2021) controls, but would return as controls in E0→E+1 (2021→2022): 228 tiles, 5.3% of the controls, which are recovering from their own fires. Decision 013 found that regrowth on older fires inflates control change, more for TESSERA than AlphaEarth. Taking the union of the three pairs' windows instead drops 17 extra controls at Camp (Cherokee 2017; 969 → 952), keeps the primary's controls for Dixie's and Hermits Peak's E0→E+1 pairs (228 and 18 tiles), and changes nothing at Creek and Marshall.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Pairs | E−1→E0 and E0→E+1 per fire, E0 = `FIRE_YEAR_CONFIG[fire]["fire_year"]`, beside the primary pair. Camp's E0→E+1 is its primary pair: reported once, flagged "= primary". All needed years exist for both products (2017–2023) |
| Products | AlphaEarth and TESSERA v1.1 (008). **No Clay:** it has only the primary-pair years (012), and its input is one summer scene, so a fire-year scene would be mid-fire or pre-fire. Every table caption says so |
| Headline | The primary pairs stay the headline (009, 013). Fire-year pairs are a sensitivity result. No "best pair" is chosen per product or fire, whatever the results |
| Tile set (comparison) | **Cross-pair set**, per fire: labels pass (007) and AlphaEarth **and** TESSERA have `n_pixels >= 0.9 ×` expected in **every year of all three pairs** (Camp 2017–2019, Creek 2019–2021, Dixie and Marshall 2020–2022, Hermits Peak 2021–2023). All pairs and both products are scored on the same tiles |
| Extent controls (comparison) | Clean ring (004: `frac_in_perimeter == 0`, `dist_to_perimeter_m >= 480`) and **not on another MTBS fire that ignited in the union of the three pairs' windows** (Camp 2017–2019; the other fires' unions equal their primary windows). Same controls for every pair |
| Checks | Each pair on its own tile set (both products covered in that pair's two years) and with its own control window (004/013 as written). Reported beside the comparison set. The primary pair's own-set numbers reproduce 009 and 013 except for Clay leaving the shared set |
| Severity | Decision 009: Pearson r (headline) and Spearman of cosine distance against `dnbr_mean`, `inside_perimeter`. Other targets and subsets as in 009, in the CSV |
| Extent | Decision 013: training-free AUC of cosine distance, burned vs control (headline) and test A (burned, `dnbr6_mode` = Low) beside it; test B (partly burned) in the CSV; ΔNDVI loss as a reference row on the cross-pair tiles that NDVI also covers in every year. No trained metric for fire-year pairs |
| Intervals | 95% spatial block bootstrap, 12 × 12-tile (5.76 km) blocks, 2,000 resamples, seed 29, no interval below 10 blocks (Marshall inside the perimeter) (009) |
| Differences | On the cross-pair set and the **same resampled blocks**: (a) pair − primary, per product; (b) TESSERA − AlphaEarth, per pair; (c) **(TESSERA pair − primary) − (AlphaEarth pair − primary)**: does E0 help TESSERA more than AlphaEarth? For r (severity) and AUC (extent, both tests) |
| Multiplicity | No correction. Five fires × two pairs × two products is read as a sensitivity pattern, not as separate tests |

### Expectation and how it is read (fixed before running)

**Expectation (#32):** with a fire-year pair, TESSERA gains at Creek, Dixie and Hermits Peak, and not at Camp or Marshall, where the fire came too late in the year for E0 to see it.

**Deciding readout:** severity, Δr = r(pair) − r(primary) for TESSERA (Pearson, `dnbr_mean`, inside the perimeter, cross-pair set). Per fire and pair:

- **gains:** the 95% CI of Δr lies above 0;
- **loses:** the CI lies below 0;
- **no clear change:** the CI includes 0;
- **not testable:** fewer than 10 blocks (Marshall); Δr and n are reported.

The expectation is read **for each pair separately**, never for whichever pair scores best. For a pair it is **met** if TESSERA gains at all of Creek, Dixie and Hermits Peak and does not gain at Camp; **partly met** if some of those hold; **not met** if none do. Marshall is reported but cannot decide it. The difference-in-differences (c) says whether any gain is specific to TESSERA. Extent ΔAUC is reported with the same labels as supporting evidence; it does not change the verdict.

### Outputs

One command writes every table and figure:

```shell
python src/analysis/fire_year_a480.py      # → results/fire_year_a480/ (~5 min)
```

| File | Content |
|---|---|
| `counts.csv` | Tiles per fire × pair: inside perimeter, burned, low-severity burned, control; cross-pair set vs own set, union vs own window |
| `severity_r.csv` | r per fire × pair × product × tile set × subset × target, 95% CI |
| `severity_delta.csv` | Differences (a), (b), (c) for r, paired CIs, cross-pair set |
| `extent_auc.csv` | AUC per fire × pair × test × product (+ ΔNDVI) × tile set, 95% CI |
| `extent_delta.csv` | Differences (a), (b), (c) for AUC, paired CIs, cross-pair set |
| `verdict.csv` | TESSERA's label per fire and pair, and the verdict per pair |
| `headline.md` | Primary vs fire-year pairs, severity and extent, with the expectation verdict per pair |
| `figures/fire_year_delta.png` | Δr and ΔAUC (burned) against the primary pair per fire and fire-year pair, both products, paired CIs |

Per-tile tables for the fire-year pairs: `data/interim/severity_a480/{fire}_{pre}_{post}.parquet` (same columns as `{fire}_primary.parquet`, which is left untouched). `severity_a480.py` and `extent_a480.py` take a pair argument; their default (primary) outputs do not change.

## Results (2026-11-21, AlphaEarth and TESSERA v1.1)

Run with the rules above, unchanged (`python src/analysis/fire_year_a480.py`, 6.5 min). No deviations.

**Checks first.**
- On the cross-pair set, the primary pairs reproduce 009 and 013 to within 0.002 in r and 0.003 in AUC (Clay out of the tile set, Camp's 2017 coverage and Cherokee controls); scoring each pair on its own tiles and own control window instead moves r by at most 0.002 and AUC by at most 0.003. The cross-pair rules therefore cost tiles (Camp: 2,566 vs 2,641 inside the perimeter) but do not move any number.
- An independent recomputation of the fire-year cosine distances (through `block_cv.load_product`, not `severity_a480.tile_cosine`) gives the same r to 4 decimals at Creek, Dixie and Hermits Peak, every pair and product.
- Spearman and RdNBR (`rdnbr_mean`) give the same signs and the same CI-excludes-0 pattern for TESSERA as the Pearson / dNBR headline.

### Severity: no fire-year pair helps TESSERA

Pearson r of cosine distance vs `dnbr_mean`, inside the perimeter, cross-pair set; Δr = pair − primary with paired 95% CI:

| Fire (n) | Primary | | E−1→E0 | | | E0→E+1 | | |
|---|---|---|---|---|---|---|---|---|
| | **AlphaEarth** | **TESSERA** | AlphaEarth Δr | TESSERA Δr | TESSERA − AlphaEarth gain | AlphaEarth Δr | TESSERA Δr | TESSERA − AlphaEarth gain |
| Camp (2,566) | 0.871 | 0.916 | −0.491 [−0.724, −0.320] | −0.450 [−0.581, −0.364] | +0.041 [−0.092, +0.189] | = primary | = primary | – |
| Creek (6,665) | 0.687 | 0.897 | +0.045 [+0.001, +0.085] | −0.198 [−0.240, −0.157] | −0.243 [−0.292, −0.188] | +0.092 [+0.028, +0.152] | −0.025 [−0.037, −0.015] | −0.117 [−0.174, −0.054] |
| Dixie (16,871) | 0.840 | 0.878 | +0.005 [−0.014, +0.024] | −0.311 [−0.353, −0.270] | −0.317 [−0.359, −0.276] | −0.026 [−0.052, +0.001] | −0.038 [−0.048, −0.027] | −0.012 [−0.042, +0.016] |
| Hermits Peak (6,158) | 0.816 | 0.817 | −0.103 [−0.136, −0.073] | −0.061 [−0.096, −0.026] | +0.042 [+0.011, +0.075] | −0.169 [−0.203, −0.131] | −0.171 [−0.207, −0.132] | −0.002 [−0.048, +0.043] |
| Marshall (107, no CI) | 0.003 | 0.130 | −0.040 | −0.320 | −0.281 | +0.094 | −0.009 | −0.103 |

**Verdict, by the rule fixed above: partly met for both pairs, and only through Camp.** TESSERA gains at **none** of Creek, Dixie and Hermits Peak. It **loses** (CI below 0) at all three, in both pairs. The one condition that holds is "no gain at Camp", which E−1→E0 meets by losing (and E0→E+1 is Camp's primary). Read plainly: **the expectation is not supported**. For TESSERA, the primary pair gives the highest severity r at every large fire.

**This does not contradict Knezevic et al.** They score how well a single year's embedding (E0) separates burned from unburned chips; we score severity from the change between two annual embeddings. Their Section 4.3 finds TESSERA's recall drops for fires that ignite in November or December, which agrees with the Camp (November) result here.

- **E−1→E0 costs TESSERA the most at the mid-season fires:** Dixie −0.311 (E0 47% after ignition) and Creek −0.198 (32%). AlphaEarth holds steady there (Dixie +0.005) or gains (Creek +0.045), so E0 hurts TESSERA more than AlphaEarth (difference in differences −0.317 and −0.243, CIs exclude 0). At Dixie, AlphaEarth's 2020→2021 change ranks severity as well as its primary pair (0.845 vs 0.840), while TESSERA's falls to 0.566.
- **E0→E+1 is close to the primary for TESSERA in California** (Creek −0.025, Dixie −0.038): TESSERA's fire-year embedding at Creek and Dixie behaves largely like a pre-fire one.
- **Hermits Peak** (74% of E0 after ignition): both products lose in both pairs, most in E0→E+1 (−0.17 each), where the burn is already in E0 and the pair mostly sees the year after. In E−1→E0, TESSERA loses less than AlphaEarth (+0.042 [+0.011, +0.075]).
- **Camp** (15% of E0 after ignition): 2017→2018 still carries some signal (r 0.380 AlphaEarth, 0.467 TESSERA) from the last seven weeks of 2018, far below the primary.
- **AlphaEarth gains at Creek in both pairs** (+0.045, +0.092). Its primary-pair r there is the lowest of the large fires (0.687), and 013 traced part of that to a whole-scene shift between 2019 and 2021. Not part of the pre-registered question; reported as observed.

### Extent (supporting evidence)

Training-free AUC, burned vs control, cross-pair set. TESSERA ΔAUC against the primary:

| Fire | E−1→E0 | E0→E+1 |
|---|---|---|
| Camp | −0.152 [−0.218, −0.095] | = primary |
| Creek | −0.118 [−0.156, −0.086] | **+0.023 [+0.012, +0.036]** |
| Dixie | −0.028 [−0.039, −0.018] | **+0.013 [+0.001, +0.027]** |
| Hermits Peak | **+0.026 [+0.009, +0.044]** | −0.001 [−0.024, +0.022] |
| Marshall (no CI) | −0.256 | −0.180 |

- On extent, TESSERA gains in three fire-year cells (bold), from 0.01 to 0.03 AUC; on test A (low severity) by up to +0.059 (Hermits Peak E−1→E0) and +0.041 (Creek E0→E+1). Extent does not decide the verdict (rule above).
- **AlphaEarth's extent lead (013) flips in one cell:** at Creek E0→E+1, TESSERA 0.985 vs AlphaEarth 0.970, difference +0.015 [+0.006, +0.026] (test A +0.026 [+0.010, +0.044]). At Hermits Peak E−1→E0, AlphaEarth still leads (−0.031 [−0.054, −0.014]), with a smaller gap than on the primary (−0.051). Dixie ties in every pair.
- **ΔNDVI loss is not a fair reference in fire-year pairs.** It is signed, so where the later year is recovery it inverts (Hermits Peak 2022→2023: AUC 0.121), and where E0's Jun–Sep composite is pre-fire it is near or below chance (Creek 2019→2020: 0.348; Camp 2017→2018: 0.438). Cosine distance is unsigned and counts regrowth as change.

## Alternatives considered

- **Each pair on its own tiles and controls.** It applies 009 and 013 to the letter, but the difference between pairs would then mix the change of years with different ground (Camp's 2017 gaps) and different controls (Dixie's 2020 fires), and no paired interval exists across different tile sets. Kept as the check.
- **One tile set per comparison** (primary ∩ E−1→E0, primary ∩ E0→E+1). Gives two slightly different primary numbers per fire for no gain: the sets differ only at Camp, where E0→E+1 is the primary anyway.
- **Each pair's own control window, with the paired difference on the controls common to both.** Equivalent to the union for two pairs, but different intersections per comparison again. The union is one set per fire.
- **Choosing the better fire-year pair per product (or per fire).** Selects on the outcome; the plan keeps the primary pairs as the headline and reports all pairs. Out of scope (#32).
- **Clay with fire-year scenes.** Its single summer scene in the fire year is pre-fire or mid-fire, depending on the fire; that is not the same condition as an annual embedding that contains the fire, and Clay has no fire-year runs (012). Not run.
- **Extent as the deciding readout.** Extent saturates (AUC 0.91–0.99 at the four large fires on the primary pairs, 013) and depends on the controls' change as much as on the burn, so severity r is the cleaner test of what E0 adds.

## Consequences

- The primary-pair numbers in `results/fire_year_a480/` sit slightly off the 009 and 013 headlines: Clay is out of the tile set, Camp also requires 2017 (75 fewer inside-perimeter tiles) and drops 17 controls on the 2017 Cherokee fire. The own-set check rows show the size of this.
- Beyond-NDVI (011) rows for fire-year pairs are not run here (#69 is editing `beyond_ndvi.py`). If added later, they use the cross-pair set.
- Pairs ending in 2022 or later inherit the Landsat 9 change in `ndvi_n_obs` (011); this touches only the ΔNDVI reference row.
- The poster reports fire-year pairs as a sensitivity panel or caption, not in the headline numbers.
- **Poster message (#34):** skipping the fire year does not understate TESSERA. In change pairs of annual embeddings, a pair that includes E0 lowers TESSERA's severity r at every large fire (by 0.03–0.31), more than AlphaEarth's at Creek and Dixie. The primary pairs are, if anything, TESSERA's best case for severity. This does not contradict Knezevic et al., who show TESSERA's E0 embedding separates burned from unburned best as a single-year input; that is a different readout. On extent, a fire-year pair can add 0.01–0.03 AUC to TESSERA and closes AlphaEarth's lead at Creek (E0→E+1), but does not change the overall picture of 013.
- **What this does not test:** the fire-year embedding as a single-year input (e.g. a classifier on E0 alone, or burn timing), which is what Knezevic et al. (arXiv 2609.25731) score. Only change between two annual embeddings, and severity, are scored here; the poster should say the two results address different questions and do not conflict.
- The ΔNDVI loss row is uninformative for fire-year pairs (signed, inverts on recovery); do not quote it as a baseline for these pairs.
