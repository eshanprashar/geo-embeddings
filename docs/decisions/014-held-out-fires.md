# 014: Held-out fires: selection criteria, choice and evaluation rules

**Status:** Accepted (2026-11-21) · **Amended by:** [017](017-held-out-run-and-reading.md) (one held-out run, training and test tile sets, how agreement is read)
**Date:** 2026-11-21 · **Issue:** #80 · **Builds on:** 001 (grid), 003 (Clay input), 004 (trained readouts), 007 (labels), 009 (severity metrics), 011 (beyond-NDVI test), 013 (extent metrics) · **Evidence:** [`docs/research/2026-11-held-out-fires/survey.md`](../research/2026-11-held-out-fires/survey.md)

## Context

Every result so far comes from five fires: Camp, Creek and Dixie in California, Marshall in Colorado and Hermits Peak in New Mexico. Leave-one-fire-out (LOFO, 004) tests transfer to a new fire, but three of the five are in the same region and the five were chosen before any results existed. With decisions 011–013 accepted early, there is time to test whether the conclusions hold on fires from regions the models have never seen. The user restricted the search to the US.

A survey on 20–21 Nov (see Evidence) found:
- **Kamran et al. (NeurIPS 2026 REO workshop) is the closest prior work:** AlphaEarth and TESSERA against MTBS severity, our year-pair rule, and a Sentinel-2 dNBR / dNDVI baseline, on 10 fires.
- **None of our five fires appears in any foundation-model study.** Beachie Creek (OR 2020) is the only US fire used in two.

About 30 large MTBS fires from 2017–2024 were screened. Fifteen were compared on the criteria below: the survey's shortlist plus all of Kamran et al.'s cohort.

This record fixes the choice and the evaluation rules **before any data for the new fires is pulled**, so the held-out test is pre-registered.

## Decision

### Selection criteria

Every candidate is judged on all seven:

1. **MTBS extended assessment:** same-season scenes about a year apart. Marshall shows what an initial assessment costs.
2. **Forest-dominated**, in a **region none of the five covers**.
3. **No large MTBS fire** intersecting the perimeter in the pair window (pre year − 1 to post year).
4. **Pair years inside 2017–2024**, our year span.
5. **Inside the CONUS grid** (EPSG:5070 on the MTBS lattice, 001).
6. **At least ~50,000 acres**, so the 5.76 km block bootstrap has enough blocks.
7. **No post-fire land use that confounds the post year**, such as salvage logging on private timberland.

### Chosen fires

| Fire | MTBS event ID | Region / ecosystem | Ignition | Acres | MTBS scenes (pre / post) | Primary pair |
|---|---|---|---|---|---|---|
| **Cameron Peak** | CO4060910587920200813 | CO, Southern Rockies (Front Range): lodgepole / spruce-fir | 13 Aug 2020 | 208,743 | 2018-09-15 / 2021-09-07 | 2019 → 2021 |
| **Moose** | ID4537511409120220717 | ID, Northern Rockies: Douglas-fir / lodgepole | 17 Jul 2022 | 142,291 | 2021-07-17 / 2023-08-01 | 2021 → 2023 |
| **Schneider Springs** | WA4684012114620210804 | WA, Eastern Cascades: dry mixed conifer | 4 Aug 2021 | 114,703 | 2021-07-25 / 2022-07-28 | 2020 → 2022 |

All three pass every criterion. Between them they add three regions with no fire in our set: the Southern Rockies subalpine, the Northern Rockies and the Pacific Northwest east of the Cascades. Cameron Peak burned into December 2020, which does not affect its 2019 → 2021 pair. Fire-year pairs (#32) are not run for these fires.

### Data rules

These are the same as for the five, with no changes:
- grid: 001;
- AlphaEarth and NDVI: 006;
- TESSERA v1.1: 008;
- MTBS labels: 007;
- coverage: ≥ 0.9 × `EXPECTED_N_PIXELS`;
- other-fire controls: `tile_table()` (004).

**Clay:**
- Recipe A, chosen by 003's date rule from these MTBS scenes, run with 010's inference settings.
- If recipe A does not qualify for a fire, **Clay is not reported for that fire**. Recipe B is never substituted, because every training fire uses A.
- The GPU VM needs cost approval before launch, as before.

### Evaluation rules

1. **Train on the five, test once.**
   - Trained models (004: difference vector → PCA → Ridge / logistic) are fitted on all five fires. The inner CV picks the penalty on those five, as in LOFO.
   - Each model is applied once to each held-out fire.
   - Settings: mean features; k = all is the headline and k = 10 is reported beside it.
2. **Metrics per held-out fire and product,** with 5.76 km block-bootstrap CIs and paired differences:
   - Training-free severity r (009) and extent AUC, including harder test A (013).
   - Trained severity R² and r, and extent AUC.
   - Beyond NDVI (011): ΔNDVI alone vs ΔNDVI + embedding, trained on the five. **Δr is the transfer gain.** If #78's same-scene S2 baseline exists by then, report it beside this.
3. **No tuning on held-out fires.** No rule, k, penalty grid, feature set, mask or tile filter changes after any held-out number has been seen. A rerun is allowed only to fix a bug, and is recorded on the issue.
4. **Reported separately and in full.**
   - Held-out results get their own table. They never enter the five-fire medians or the headline LOFO.
   - All three fires are reported whatever the result.
5. **Drop rule (data availability only, decided now):**
   - A fire not on the grid with AlphaEarth, NDVI and MTBS labels by **26 Nov** is dropped, and the reason is recorded.
   - A product missing for a fire by **28 Nov** is left out for that fire.
6. **How the results are read: as replication, with no new thresholds.** For each fire, say whether it agrees with the five-fire results on:
   - (a) the severity ranking of products (TESSERA and Clay ahead of AlphaEarth, 009 / 012);
   - (b) the extent ranking (AlphaEarth first, 013);
   - (c) the sign of the transfer gain Δr (011, "Update with Clay").

> **Amended by [017](017-held-out-run-and-reading.md):** one run (when Clay lands for all three fires or at the 28 Nov cut-off), training tiles as in the five-fire runs, test on each held-out fire's shared set, and each readout row read from its 95% CI as agrees / not shown / disagrees.

### Implementation

- `FIRES` gets a held-out flag. Headline scripts must default to the five, because several iterate over `list(FIRES)`.
- Stage issues follow this record: setup + grid + labels; AlphaEarth + NDVI exports (first, because Earth Engine queues take hours); TESSERA; Clay; held-out evaluation.

## Alternatives considered

The fifteen fires compared (MTBS: E = extended, I = initial):

| Fire | State / region | Ecosystem | Ignition | Acres | MTBS | Pair | Prior work | Failed criterion / reason | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Cameron Peak | CO, Southern Rockies | Lodgepole / spruce-fir, 86% tree | Aug 2020 | 209K | E | 2019→2021 | none | none | **Chosen** |
| Moose | ID, Northern Rockies | Douglas-fir / lodgepole, 78% tree | Jul 2022 | 142K | E | 2021→2023 | none | none | **Chosen** |
| Schneider Springs | WA, Eastern Cascades | Dry mixed conifer, 92% tree | Aug 2021 | 115K | E | 2020→2022 | none | none | **Chosen** |
| Beachie Creek | OR, Western Cascades | Wet Douglas-fir / hemlock, 93% tree | Aug 2020 | 194K | E | 2019→2021 | Kamran; Prithvi | 7: private salvage logging in the post year. Usable only with a fire-specific federal-land mask | Set aside |
| Cedar Creek | WA, North Cascades (Methow) | Mixed conifer, 91% tree | Jul 2021 | 59K | E | 2020→2022 | Prithvi | Small; same region as Schneider Springs | Backup |
| Riverside | OR, Western Cascades | Conifer, 96% tree | Sep 2020 | 138K | E | 2019→2021 | none | 7: same salvage problem as Beachie Creek, 3.9 km from it | Rejected |
| Black | NM, Gila | Ponderosa / mixed conifer, 75% tree | May 2022 | 328K | **I** | 2021→2023 | Kamran | 1: initial assessment (post scene Jul 2022). 2: Hermits Peak already covers NM | Rejected |
| Walker | CA, northern Sierra (Plumas) | Mixed conifer | Sep 2019 | 59K | E | 2018→2020 | Kamran | 2: no new region; 8% of it lies inside Dixie 2021, a training fire | Rejected |
| Woolsey | CA, Santa Monica Mountains | Chaparral / coastal sage | Nov 2018 | 98K | **I** | 2018→2019 | Kamran | 1: initial, December scenes. 2: not forest; urban-edge structure loss | Rejected |
| Shovel Creek | ID | Grassland, 78% grass | Jul 2021 | 110K | **I** | 2020→2022 | Kamran | 1, 2: initial; grass regrows before the post year | Rejected |
| Double Creek | OR, Hells Canyon | Grass / open forest, 55% grass | Aug 2022 | 171K | E | 2021→2023 | Kamran | 2: mostly grass | Rejected |
| Hadweenzic River | AK, interior | Boreal black spruce | Jun 2019 | 57K | E | 2018→2020 | Kamran | 5: outside the CONUS grid; TESSERA coverage of Alaska unverified | Rejected |
| Rhea | OK, southern Plains | Mixed-grass prairie / shrub | Apr 2018 | 278K | **I** | 2017→2019 | Kamran | 1, 2: initial, spring scenes; grass recovers within months | Rejected |
| Sarpy | MT, southeast | Grassland / ponderosa savanna | Sep 2020 | 52K | **I** | 2019→2021 | Kamran | 1: post scene four days after ignition, while still burning | Rejected |
| York | CA, Mojave | Desert shrub / Joshua tree | Jul 2023 | 95K | **I** | 2022→2024 | Kamran | 1, 2: initial; desert | Rejected |

Other options:
- **Beachie Creek in place of Schneider Springs, for a fire shared with Kamran et al.** It lost because:
  - Salvage logging on private land in 2021 inflates embedding change. It reaches dNBR only for land logged before MTBS's 10 Aug 2021 scene.
  - It favours Clay, whose scene date matches MTBS, over the annual products.
  - It adds clear-cut controls in the ring.
  - The fix, a federal-land mask, would be a rule for one fire only.
  - One shared fire gives only a single-fire comparison with a different method (training-free Spearman on H3 cells), and #78's S2 baseline aligns us with Kamran et al. more usefully.
- **Black (NM) as a Southwest fire.** Rejected: initial assessment, the same problem as Marshall, and Hermits Peak covers the region.
- **Adding the new fires to the LOFO pool** (eight-fire headline). This would change the headline after five-fire results are known, and every accepted number would need a rerun before 30 Nov. Lost.
- **More than three fires.** Each fire is four data pulls (AlphaEarth, NDVI, TESSERA, Clay) inside a five-day window. Three is what the 26 Nov cut-off allows.
- **Fires from 2024** (Red Rock ID and others). AlphaEarth 2025 exists, but this needs the year span extended. Not needed for three good fires.
- **No held-out fires.** Leaves the transfer claim resting on three California fires. Lost, because there was time.

## Consequences

- The plan moves "fires beyond our five" from Won't to Should, as held-out evaluation only.
  - Dates: fires chosen 21 Nov; on the grid by 25 Nov; cut-off 26 Nov; results 28 Nov; freeze 30 Nov.
  - If the stage work threatens the freeze, held-out fires are dropped before any Must item slips.
- `FIRES` must keep the five as the default everywhere. A script that iterates over all of `FIRES` would silently change a headline number. The setup issue adds the flag and checks every `list(FIRES)` default.
- The poster gains one held-out table, or a line if space is short. Disagreement on a held-out fire is reported, not explained away.
- Kamran et al. share no fire with us. Comparison with them rests on method, including #78's S2 baseline, not on shared fires.
