# 021: Fire-year (E0) pairs on the held-out and stress fires, pre-registered and run once

**Status:** Accepted (2026-12-03)
**Date:** 2026-12-03 · **Issue:** #123 · **Amends:** 014 (rule 3, and "Fire-year pairs (#32) are not run for these fires"), 019 ("No fire-year pairs"; severity r "reported, not read"), for this run only · **Builds on:** 002 (fire-year condition), 004 (other-fire rule), 007 (labels), 008 (TESSERA v1.1), 009 (severity r, block bootstrap), 013 (extent), 017 (reading rule) · **Amended by:** 023 (#124; poster reporting)

These rules are fixed before any fire-year number exists for the five fires below. What has been looked at so far (2026-12-03): TESSERA v1.1 pixel coverage of the new years, read from the store's `scales` array only (no embedding values), and the ignition dates. The primary-pair numbers at these fires are already public (017, #113); the shifted pairs have never been computed.

## Context

**The pattern.** Decision 002 found that putting the fire year (E0) into a change pair lowers TESSERA's severity r at every large fire, by up to 0.45. That is more than the largest gap between products at any fire (0.21). How much it costs seems to depend on how much of E0 lies after ignition:

| Fire | Share of E0 after ignition | TESSERA Δr, E−1→E0 (E0 as "post") | TESSERA Δr, E0→E+1 (E0 as "pre") | TESSERA − AlphaEarth, E−1→E0 (difference in differences) |
|---|---|---|---|---|
| Camp | 15% | −0.450 [−0.581, −0.364] | = primary | +0.041 [−0.092, +0.189] |
| Creek | 32% | −0.198 [−0.240, −0.157] | −0.025 [−0.037, −0.015] | −0.243 [−0.292, −0.188] |
| Dixie | 47% | −0.311 [−0.353, −0.270] | −0.038 [−0.048, −0.027] | −0.317 [−0.359, −0.276] |
| Hermits Peak | 74% | −0.061 [−0.096, −0.026] | −0.171 [−0.207, −0.132] | +0.042 [+0.011, +0.075] |

(Δr = r(pair) − r(primary), Pearson, `dnbr_mean`, inside the perimeter, 002's cross-pair set; `results/fire_year_a480/severity_delta.csv`. Marshall, 0.5% after ignition and 4 blocks, has no CI.)

Four fires make a pattern, not a rule. The user wants it as a talk highlight (orchestrator chat, 2026-12-03) and agreed to test it on the five fires it has not been fitted to: the held-out fires (014) and the stress fires (019). Both records forbid any metric on these fires outside their one-time runs (014 rule 3; 019 "Before the run"), and both say no fire-year pairs are run. This record amends them for this one run. Both one-time runs are done: the held-out run on 2026-11-23 (017) and #113's stress run on 2026-12-03 at 14:07 (`results/stress_fires/run_log.csv`). So 019's run stays the first metric ever computed on Woolsey and Shovel Creek.

**The five fires.** Share of E0 after ignition = days from the MTBS ignition date to 31 Dec, inclusive, over the days in the year (002's method; it reproduces 002's 15 / 32 / 47 / 0.5 / 74%).

| Fire | Group | Ignition | Share of E0 after ignition | Primary | E−1→E0 | E0→E+1 | Years | Year added |
|---|---|---|---|---|---|---|---|---|
| Woolsey | stress | 2018-11-08 | 14.8% | 2018→2019 | 2017→2018 | = primary (as Camp) | 2017–2019 | 2017 |
| Cameron Peak | held out | 2020-08-13 | 38.5% | 2019→2021 | 2019→2020 | 2020→2021 | 2019–2021 | 2020 |
| Schneider Springs | held out | 2021-08-04 | 41.1% | 2020→2022 | 2020→2021 | 2021→2022 | 2020–2022 | 2021 |
| Moose | held out | 2022-07-17 | 46.0% | 2021→2023 | 2021→2022 | 2022→2023 | 2021–2023 | 2022 |
| Shovel Creek | stress | 2021-07-07 | 48.8% | 2020→2022 | 2020→2021 | 2021→2022 | 2020–2022 | 2021 |

**TESSERA coverage of the added years** (v1.1, tiles with ≥ 90% of 2,304 pixels holding an embedding; read from `scales` only, checked against the stored Woolsey 2018 file, which it matches tile for tile):

| Fire-year | All tiles | Perimeter-touching tiles |
|---|---|---|
| Woolsey 2017 | 3,086 / 3,089 (99.9%) | 1,963 / 1,965 |
| Cameron Peak 2020 | 6,312 / 6,325 (99.8%) | 4,152 / 4,162 |
| Schneider Springs 2021 | 3,221 / 3,270 (98.5%) | 2,193 / 2,233 |
| Moose 2022 | 3,750 / 3,766 (99.6%) | 2,675 / 2,689 |
| Shovel Creek 2021 | 3,134 / 3,167 (99.0%) | 2,084 / 2,103 |

v1.1's large 2017 gaps at the five fires (gotchas: Creek 80%, Hermits Peak 90% of tiles full) do not occur at Woolsey, so Woolsey's E−1→E0 pair is kept.

**What the label timing does at the stress fires.** At the held-out fires MTBS made extended assessments: the post scene is about a year after the fire, the same timing as our primary pairs. At the two stress fires the assessments are initial:

| Fire | MTBS pre / post scene | Primary pair's "post" | E−1→E0's "post" |
|---|---|---|---|
| Woolsey | 2017-12-15 / 2018-12-15 (one month after the fire) | 2019 (a year of chaparral regrowth after the label) | 2018 (ends in the month the label was taken) |
| Shovel Creek | 2020-08-27 / 2021-08-30 (7 weeks after ignition) | 2022 (after the grass regrew) | 2021 (the year the label was taken) |

At both fires the E−1→E0 pair's "post" year is closer in time to the label's post scene than the primary pair's is. So the label is expected to favour E0 as "post" against the primary: it pushes Δr(E−1→E0) **up**, against expectation (a), and with it pushes (b) **down**, against expectation (b). This is the reason for the one-way reading below. It is reasoning from the scene dates, fixed here before any number exists, not a measured effect.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Fires and pairs | The five above. E0 = `FIRE_YEAR_CONFIG[fire]["fire_year"]`, pairs from `utils.fire_year_pairs`. Woolsey's E0→E+1 is its primary pair: reported once, flagged "= primary" (as Camp, 002) |
| Products | AlphaEarth and TESSERA v1.1 (008). No Clay (it embeds one summer scene per year and has primary-pair years only; 002). Landsat Jun–Sep ΔNDVI (006) as a reference row on extent only, as in 002 |
| Not in scope | Marshall (no burn in E0), any median or pooled number across fires (014 rule 4, 019), any change to the five-fire, held-out (017) or stress (#113) results, new fires |
| Data | AlphaEarth and NDVI for the added years via `export_a480.py`, TESSERA via `extract_tessera_embeddings.py`, all with the existing rules (001, 005, 006, 008). MTBS labels unchanged (007) |
| Tile set | 002's **cross-pair set**, per fire: labels pass (007) and AlphaEarth **and** TESSERA have `n_pixels ≥ 0.9 ×` expected in **every year of all the fire's pairs** (Years column above). All pairs and both products scored on the same tiles. Each pair on its own tiles is a check (002) |
| Extent controls | 002: clean ring (004) and not on another MTBS fire that ignited in the union of the pairs' windows (Woolsey 2017–2019; the others equal their primary window). Same controls for every pair |
| Water rule | Woolsey and Shovel Creek: 019's water rule (WorldCover water share ≥ 0.5) removes tiles from **every extent group**, as in #113. Not applied to severity, as in #113 (no tile inside either perimeter is mostly water, #112) |
| Severity (read) | 009: Pearson r of cosine distance against `dnbr_mean`, inside the perimeter, cross-pair set. Spearman and 009's other targets and subsets in the CSV |
| Extent (reported, not read) | 013 via 002: training-free AUC, burned vs control, tests A and B; ΔNDVI loss reference row on the cross-pair tiles NDVI covers in every year, primary pair first, then each shifted pair labelled with its years (concepts convention, 2026-12-02) |
| Intervals | 95% spatial block bootstrap, 5.76 km blocks, 2,000 resamples, seed 29; no interval below 10 blocks (009) |
| Differences | On the same resampled blocks, as 002: (i) pair − primary per product; (ii) TESSERA − AlphaEarth per pair; (iii) difference in differences. **New:** (iv) Δr(E0→E+1) − Δr(E−1→E0) per product, which is r(E0→E+1) − r(E−1→E0) |
| Run | Once, after this record is Accepted and after #113's run log exists. A rerun only to fix a bug, with `--rerun-reason`, recorded on #123. Output: `results/fire_year_new/` only; talk figure in `assets/talk/` |
| Reporting | Its own table, for the talk. Never in medians, `results_table.py`, the held-out table, the stress table or the poster (unless the user adds it as a caption, with this table's labels). *Amended by [023](023-seven-fire-medians.md) (#124, 2026-12-04): the poster and `results_table.py` show it fire by fire, with the stress fires marked one-way; never in any median. The addendum's bucket medians and ρ stay talk only.* |

### Expectations (fixed before running)

Written from the four large five-fire fires. All three concern **TESSERA**; AlphaEarth enters only through (c).

| # | Expectation | Readout (paired 95% CI) | Expected | Applies to | Record at the four large fires |
|---|---|---|---|---|---|
| (a) | E0 as "post" costs TESSERA | TESSERA Δr(E−1→E0) = r(E−1→E0) − r(primary) | below 0 | all five | agrees at 4 of 4 (Camp −0.450, Creek −0.198, Dixie −0.311, Hermits Peak −0.061) |
| (b) | Where ≤ 50% of E0 lies after ignition, E0 as "pre" costs TESSERA less than E0 as "post" | TESSERA r(E0→E+1) − r(E−1→E0) (difference iv) | above 0 | the four fires with an E0→E+1 pair (all ≤ 50%); not Woolsey (= primary) | agrees at 2 of 2 in range: Creek +0.173 [+0.134, +0.216], Dixie +0.274 [+0.232, +0.317] (five-fire check, 2026-12-03). Hermits Peak (74%, outside the condition): −0.109 [−0.148, −0.075] |
| (c) | At mid-season fires (30–50% of E0 after ignition), E0 as "post" hurts TESSERA more than AlphaEarth | difference in differences for E−1→E0: (TESSERA Δr) − (AlphaEarth Δr) | below 0 | Cameron Peak, Schneider Springs, Moose, Shovel Creek | agrees at 2 of 2 in range (Creek −0.243, Dixie −0.317) |

(b) replaces the issue's "E0 as pre costs little". "Little" would need a new size threshold, chosen after seeing Creek's and Dixie's −0.025 and −0.038, and "no cost" is already contradicted by those two fires (CIs below 0). Comparing the two shifted pairs needs no new number and states the pattern that was seen. Its weakness: it would hold even if E0 as "pre" cost a lot, so each fire's raw Δr(E0→E+1) is printed beside it.

"Woolsey's cost is Camp-like" (the issue's example) is **described, not read**: Woolsey's Δr(E−1→E0) is shown beside Camp's on the plot, with no test of size.

The trend itself (cost against share of E0 after ignition) is **shown, not tested**: no line is fitted across fires (014 rule 4). The talk says "the new fires fall where the pattern predicts" or "do not", per fire, not "a trend was confirmed".

### Reading rule

**Held-out fires (Cameron Peak, Schneider Springs, Moose):** 017's rule, per fire and row.

| Expected | Agrees | Not shown | Disagrees |
|---|---|---|---|
| Below 0 | CI below 0 | CI spans 0 | CI above 0 |
| Above 0 | CI above 0 | CI spans 0 | CI below 0 |

**Stress fires (Woolsey, Shovel Creek): one-way**, because the label timing (Context) is expected to push (a) and (b) against the expectation.

| Row | CI on the expected side | Otherwise |
|---|---|---|
| (a), (b) | **agrees** | **did not test (label timing, 021)**: reported with its CI, not counted against the pattern |
| (c), Shovel Creek | reported, not read | reported, not read |

(c) is not read at Shovel Creek: the label timing affects both products' pairs alike, and there is no reason given in advance for which way it moves their difference, so neither "agrees" nor "disagrees" would be safe to read.

So the stress fires can confirm the pattern but cannot refute it. Every table caption and the figure say so. An "agrees" there is a conservative result: the cost showed up even though the label favoured the shifted pair.

Fewer than 10 blocks: sign only, "no CI" (009). Not expected at these fires.

Read cells: 9 at the held-out fires (3 rows × 3 fires), 1 at Woolsey ((a)), 2 at Shovel Creek ((a), (b)). No count across fires is read; each cell is reported on its own (017).

### Reported beside the readout, not read

- r per pair and product with CIs; AlphaEarth Δr; TESSERA − AlphaEarth per pair; the E0→E+1 difference in differences.
- Extent AUC per pair and product (all three tests), with ΔNDVI as above. ΔNDVI on a shifted pair is not a fair test of the index (002, concepts); it is never quoted alone.
- The own-set check (each pair on its own tiles and control window), and tile and group counts per pair, with and without the water rule at the stress fires.
- The four large five-fire fires' points, read from `results/fire_year_a480/` (not recomputed), for the plot and the table.

### Caveats (printed with the results)

- **Ignition share is a proxy for when the fire burned.** A fire that grew late in the season has less burn in E0 than its share suggests. Cameron Peak burned into December 2020, and much of its area burned in September and October.
- **The early-season side rests on Hermits Peak alone** (74%). All five new fires are at 15–49%.
- **Woolsey and Shovel Creek have initial MTBS assessments** (Context). Shovel Creek is 78% grass, which regrows before the post year. Woolsey is chaparral and coastal sage at the urban edge, with ~1,600 structures lost.
- **Cameron Peak's NDVI** rests on 2–3 clear Landsat observations per pixel (gotchas). It affects only the extent reference row.
- **Moose's grid spans UTM zones 11 and 12**; both products read each pixel from its own zone (#83).

### Allowed before the run

As in 017 and 019: coverage, `n_pixels`, tile, group and class counts per pair (`--dry-run`), with and without the water rule; the TESSERA scale-only coverage probe above; and the five-fire check (the new code reproduces `results/fire_year_a480/` and gives (b)'s five-fire CIs). Not allowed until the run: any cosine distance, NDVI difference or metric on these fires in a shifted pair, and any comparison of a feature with a label.

### Drop rule

- A fire without AlphaEarth and TESSERA in every year of its pairs by **Sun 6 Dec** is reported as dropped, with the reason. Missing NDVI leaves only the extent reference row out.
- The run happens when every fire has its data, or on Mon 7 Dec with what exists.

### Before the run: checks done (2026-12-03)

- **Data.** AlphaEarth and NDVI for the five added fire-years (12 Earth Engine tasks) and TESSERA v1.1 (one-tile numpy check passed at each) are on the grid. Tiles ≥ 90% full: AlphaEarth 100% at every added year; TESSERA 98.5–99.9%; NDVI 95–100% (Woolsey 2017: 2,926 of 3,089, ocean). `check_a480` coverage only, into `results/fire_year_new/a480_checks/`.
- **Five-fire check** (`fire_year_a480.py --check`): the new code reproduces all 1,566 numbers in `results/fire_year_a480/` (severity r, Δr, AUC, ΔAUC) with a maximum difference of 0, and gives (b)'s five-fire CIs above.
- **Dry run** (`--fire-set new --dry-run`, `n_pixels` only): cross-pair set, inside-perimeter (severity) tiles and burned / control tiles per fire:

  | Fire | Cross-pair tiles | Inside perimeter | Burned / control | Control without the water rule |
  |---|---|---|---|---|
  | Woolsey | 3,086 of 3,089 | 1,716 | 1,554 / 567 | 805 |
  | Cameron Peak | 6,274 of 6,325 | 3,606 | 3,062 / 1,546 | – |
  | Schneider Springs | 3,120 of 3,270 | 1,896 | 1,446 / 758 | – |
  | Moose | 3,687 of 3,766 | 2,427 | 1,578 / 801 | – |
  | Shovel Creek | 3,117 of 3,167 | 1,908 | 1,599 / 785 | 785 |

  Woolsey's union window (2017–2019) adds no other fire: its 2 other-fire tiles are on the 2019 Easy fire, which the primary window already excludes. No fire is dropped.

## Results (2026-12-03, #123)

Run once, as above, on 2026-12-03 at 18:44 from commit 68ba303 (`python src/analysis/fire_year_a480.py --fire-set new`, ~3 min). No fire dropped, no rerun. Full tables: `results/fire_year_new/headline.md`; talk figure: `assets/talk/fire_year_e0_share.png` (redrawn from the saved CSVs with `--figures-only` to fix a label overlap; no number changed).

### Readout

TESSERA, Pearson r vs dNBR inside the perimeter, cross-pair set, 95% paired block-bootstrap CI.

| Fire | Share | (a) Δr(E−1→E0), below 0 | (b) r(E0→E+1) − r(E−1→E0), above 0 | (c) difference in differences, E−1→E0, below 0 |
|---|---|---|---|---|
| Woolsey (stress) | 15% | −0.200 [−0.289, −0.098] **agrees** | – (= primary) | – (not mid-season) |
| Cameron Peak | 39% | −0.287 [−0.380, −0.206] **agrees** | +0.303 [+0.207, +0.415] **agrees** | +0.114 [+0.033, +0.189] **disagrees** |
| Schneider Springs | 41% | −0.201 [−0.292, −0.139] **agrees** | +0.194 [+0.122, +0.297] **agrees** | +0.174 [+0.057, +0.336] **disagrees** |
| Moose | 46% | −0.358 [−0.459, −0.248] **agrees** | +0.308 [+0.192, +0.416] **agrees** | −0.015 [−0.129, +0.062] **not shown** |
| Shovel Creek (stress) | 49% | +0.326 [+0.171, +0.541] **did not test** (label timing) | −0.083 [−0.157, −0.032] **did not test** (label timing) | +0.154 [+0.006, +0.409] reported, not read |

### What replicates

- **(a) E0 as "post" costs TESSERA: replicates** at all three held-out fires (−0.20 to −0.36) and at Woolsey (−0.20), whose label was expected to work against it. These are the sizes of Creek and Dixie (−0.20, −0.31).
- **(b) E0 as "pre" costs TESSERA much less: replicates** at all three held-out fires. TESSERA's Δr(E0→E+1) is +0.016, −0.006 and −0.050, against −0.20 to −0.36 for E0 as "post", as at Creek and Dixie.
- **(c) E0 hurts TESSERA more than AlphaEarth: does not replicate.** At Cameron Peak and Schneider Springs AlphaEarth loses **more** (Δr −0.40 and −0.37 against TESSERA's −0.29 and −0.20); Moose ties. The five-fire result (Creek, Dixie) does not carry to the held-out fires. In the E0 → E+1 pair AlphaEarth also loses more than TESSERA at all three (difference in differences +0.05 to +0.22, CIs above 0). Read plainly: a pair that includes the fire year costs both products; which one pays more is not stable across fires.

### Described, not read

- **Woolsey vs Camp** (both 15%): TESSERA −0.20 at Woolsey, −0.45 at Camp; AlphaEarth −0.29 and −0.49. The cost is there at both, smaller at Woolsey.
- **Shovel Creek** went the other way in every cell, as the label timing predicted: both products rank severity **better** with a pair that includes 2021 (TESSERA r 0.34 in E−1→E0 against 0.015 in the primary pair; AlphaEarth 0.54 against 0.37). The initial label (7 weeks after ignition) agrees with the fire-year embedding and barely with the year after the grass regrew. This says nothing about the pattern (021: did not test).
- **The trend with ignition share** is shown, not tested. The three held-out fires (38–46%) sit with Creek and Dixie (32–47%); Woolsey sits above Camp.

### For the talk

Suggested line: "Should a change pair use the fire year? On three fires we had never used for this, putting the fire year in as the 'after' year cost TESSERA 0.20–0.36 of severity r, as at Creek and Dixie; as the 'before' year it cost almost nothing. Our earlier finding that TESSERA pays more than AlphaEarth did not hold: on the new fires AlphaEarth paid as much or more. Skip the fire year, for both."

## Addendum (2026-12-04, after the run): bucket medians

**When this was specified and when it was added.** The summary was specified before the run, in the orchestrator's comment on #123 (posted 18:12 CST on 3 Dec). That was after this record was written (17:59) and before the run (18:44). It was not added to this record before the run. It is added now, after the results were seen, at the orchestrator's request (PR #125 review, 4 Dec). The "Not in scope" row ("any median or pooled number across fires") and the rank-correlation alternative above still describe the rules the run was read under. These numbers are descriptive: none of them is read as agrees or disagrees, and none of them changes the readout above.

**What was computed.** The numbers come from the saved per-fire Δr (pair − primary) in `results/fire_year_a480/severity_delta.csv` and `results/fire_year_new/severity_delta.csv`: Pearson r of cosine distance against dNBR inside the perimeter, on the cross-pair set. Nothing was recomputed on any fire. The command is `python src/analysis/fire_year_a480.py --fire-set new --buckets`, which writes `results/fire_year_new/addendum_{buckets,spearman}.csv`. The buckets are thirds of the year by share after ignition, as the comment set them, with cutoffs fixed from timing alone. Marshall is left out, as in 002's table.

- **Late (< 33%):** Camp 14.8%, Woolsey 14.8%, Creek 32.2%. Creek sits at the boundary, and the cutoff was not moved to place it.
- **Mid (33–67%):** Cameron Peak 38.5%, Schneider Springs 41.1%, Moose 46.0%, Dixie 46.8%, Shovel Creek 48.8%.
- **Early (> 67%):** Hermits Peak 74.0%. It is one fire, so its value is given, not a median.

Camp and Woolsey have no "E0 as pre" row, because their E0 → E+1 pair is their primary pair. The late bucket's "E0 as pre" row is therefore Creek alone.

| Bucket | Pair | AlphaEarth median Δr (n; range) | TESSERA median Δr (n; range) |
|---|---|---|---|
| Late | E0 as "post" (E−1 → E0) | −0.290 (3; −0.491 to +0.045) | −0.200 (3; −0.450 to −0.198) |
| Mid | E0 as "post" | −0.343 (5; −0.402 to +0.172) | −0.287 (5; −0.358 to +0.326) |
| Early | E0 as "post" | −0.103 (Hermits Peak) | −0.061 (Hermits Peak) |
| Late | E0 as "pre" (E0 → E+1) | +0.092 (Creek) | −0.025 (Creek) |
| Mid | E0 as "pre" | −0.061 (5; −0.204 to +0.171) | −0.006 (5; −0.050 to +0.242) |
| Early | E0 as "pre" | −0.169 (Hermits Peak) | −0.171 (Hermits Peak) |

The mid bucket includes Shovel Creek, which this record reads as "did not test" (label timing). It is the top of every mid range. The mid medians without it were added by this session; the 18:12 comment did not specify them:

| Mid bucket, without Shovel Creek (n = 4) | AlphaEarth | TESSERA |
|---|---|---|
| E0 as "post" | −0.359 | −0.299 |
| E0 as "pre" | −0.080 | −0.022 |

**Spearman ρ**, share after ignition against Δr, across fires. The 95% CIs use a Fisher z interval with the Bonett–Wright standard error. With n = 7 to 9 fires from three groups, this is weak: one fire moves ρ a lot, and every interval spans 0.

| Pair | AlphaEarth ρ [95% CI] | TESSERA ρ [95% CI] | n |
|---|---|---|---|
| E0 as "post" | +0.50 [−0.29, +0.89] | +0.41 [−0.38, +0.85] | 9 |
| E0 as "pre" | +0.04 [−0.74, +0.77] | −0.32 [−0.87, +0.59] | 7 |

**What the summary shows.** It agrees with the readout and adds no new claim:

- With E0 as "post", both products pay in the late and mid buckets, and AlphaEarth's median cost is as large as TESSERA's or larger. This is (c) not replicating, seen across buckets.
- With E0 as "pre", the mid-bucket cost is small for both products.
- Hermits Peak, the only early fire, pays a little in both pairs. It pays more with E0 as "pre" (−0.17) than as "post" (−0.06 to −0.10), as in 002.
- The ρ values give no evidence of a trend with ignition share in either direction.
- The message stays "skip the fire year, for both products". It is not "TESSERA pays more than AlphaEarth".

**Figure.** `assets/talk/fire_year_e0_share.png` was redrawn on 2026-12-04 from the saved CSVs (`--figures-only`), and no number changed:

- the fire names moved to a strip under each panel;
- the y-axis now fits the data (about −0.79 to +0.60), where it used to run to −1.25 to leave room for the names.

## Alternatives considered

- **(b) as a size threshold** (e.g. Δr(E0→E+1) above −0.05). Lost: a new number chosen after seeing the values it would be tested on (014 rule 6, 017).
- **(b) as "no cost"** (Δr(E0→E+1) CI not below 0). Lost: Creek and Dixie, the fires the pattern came from, would disagree with it.
- **Stress fires read like the held-out fires.** Lost: the label timing is expected to push (a) and (b) against the expectation, so a "disagrees" there could come from the label, not the embedding, and would then be explained away after the fact.
- **Stress fires reported only, not read** (019's rule for severity). The safest option. Lost because it leaves Woolsey, the only new late-season fire, with no reading, so the late side of the pattern would rest on Camp alone. The one-way rule keeps 019's caution, since a stress fire can never count against the pattern.
- **A trend line or rank correlation across the nine fires.** Lost: pooling across fire groups (014 rule 4, 019). Points per fire only.
- **Run inside `held_out.py`.** Lost on practicality: `fire_year_a480.py` already has the pair, cross-pair and difference logic, and `held_out.py` is being rewritten on #117. The run guards (refusal before acceptance, run once, own output directory, no `data/interim/` writes) are the same as `held_out.py`'s.
- **Clay with fire-year scenes, Marshall, a spring fire to fill the early side.** Out of scope (#123).

## Consequences

- `fire_year_a480.py` gains a guarded mode, `--fire-set new`, which refuses until this record is Accepted and `results/stress_fires/run_log.csv` exists, refuses a second run without `--rerun-reason`, writes only `results/fire_year_new/` and never `data/interim/`. Its default (the five fires) is unchanged.
- New data files: AlphaEarth, NDVI and TESSERA a480 parquets for the five added fire-years. They are additive: the held-out and stress runs read only primary-pair years, and their results do not change.
- When accepted: 014 and 019 get one-line "Amended by 021" pointers.
- The talk gets one figure: Δr against the share of E0 after ignition, one panel for E0 as "post" and one for E0 as "pre". It shows nine fires (the four large five-fire fires and the five new ones), CIs, and stress fires marked as one-way. No pooled line.
- Whatever the readings, all of them are reported, including "disagrees", "not shown" and "did not test".
