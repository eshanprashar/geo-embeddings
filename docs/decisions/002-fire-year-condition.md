# 002: Fire-year condition: E−1→E0 and E0→E+1 pairs as a sensitivity result

**Status:** Proposed
**Date:** 2026-11-21 · **Issue:** #32 · **Builds on:** 004 (extent groups, other-fire rule), 007 (labels), 008 (TESSERA v1.1, 2017 gaps), 009 (severity rules, block bootstrap), 013 (extent rules)

Written before any fire-year metric was computed. The rules and the expectation below are fixed; results are added in a Results section without changing them. A rule that has to change after results exist is recorded there as a deviation, with the reason.

## Context

AlphaEarth and TESSERA give one embedding per calendar year. The primary pairs skip the fire year (E0) because its embedding mixes pre- and post-fire conditions; Camp is the exception, since its fire year (2018) is mostly pre-fire and the primary pair starts there. The TESSERA paper (arXiv 2609.25731) finds E0 the most informative year for TESSERA, so skipping it may understate TESSERA. The plan (decision 002, agreed in principle) adds the pairs that include E0 as a sensitivity result: the primary pairs stay the headline and every pair is reported.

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
python src/analysis/fire_year_a480.py      # → results/fire_year_a480/
```

| File | Content |
|---|---|
| `counts.csv` | Tiles per fire × pair: inside perimeter, burned, low-severity burned, control; cross-pair set vs own set, union vs own window |
| `severity_r.csv` | r per fire × pair × product × tile set × subset × target, 95% CI |
| `severity_delta.csv` | Differences (a), (b), (c) for r, paired CIs, cross-pair set |
| `extent_auc.csv` | AUC per fire × pair × test × product (+ ΔNDVI) × tile set, 95% CI |
| `extent_delta.csv` | Differences (a), (b), (c) for AUC, paired CIs, cross-pair set |
| `headline.md` | Primary vs fire-year pairs, severity and extent, with the expectation verdict per pair |
| `figures/fire_year.png` | r and AUC per fire, three pairs side by side, both products |

Per-tile tables for the fire-year pairs: `data/interim/severity_a480/{fire}_{pre}_{post}.parquet` (same columns as `{fire}_primary.parquet`, which is left untouched). `severity_a480.py` and `extent_a480.py` take a pair argument; their default (primary) outputs do not change.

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
