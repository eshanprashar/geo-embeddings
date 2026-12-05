# 019: Stress-test fires Woolsey and Shovel Creek: the Marshall extent claim, pre-registered

**Status:** Accepted (2026-12-02) · **Amended by:** [021](021-fire-year-new-fires.md) (fire-year pairs on these fires, run once after #113); [023](023-seven-fire-medians.md) (poster and `results_table.py`, fire by fire)
**Date:** 2026-12-02 · **Issue:** #111 · **Builds on:** 001 (grid), 003 (Clay recipe A, target-date rule), 004 (other-fire rule), 006 (NDVI window), 007 (labels), 008 (TESSERA v1.1), 009 (severity r, shared set, block bootstrap), 010 (Clay inference), 013 (extent tests), 014 (held-out pattern), 015 (same-scene S2 index), 017 (reading rule)

These rules are fixed before any number exists for either fire. What has been looked at so far (pre-checks on #111, 2026-12-02): MTBS metadata, other MTBS perimeters near each ring, the water share of each ring, and Sentinel-2 clear dates. None of these compares a feature with a label or shows change.

## Context

**The claim.** At Marshall (grass and suburbs, ignited 30 Dec 2021), Landsat ΔNDVI barely separates burned tiles from clean controls: training-free extent AUC 0.584. Embedding change from the **same summers** reaches 0.77–0.87 (AlphaEarth 0.865, TESSERA 0.853, Clay 0.774; 013). The median summer NDVI of burned tiles was 0.37 before the fire and 0.37 after: the grass had regrown and the burned houses were never green. This is the one place in our results where embeddings beat an index. It rests on one fire with 75 burned tiles in 8 blocks, too few for a confidence interval.

Stated as a claim to test: **where summer greenness misses a fire, embedding change still separates burned from unburned ground better than ΔNDVI.**

**Why the held-out fires do not test it.** 014 chose forest fires with extended assessments and rejected grass fires and initial assessments. ΔNDVI led at all three (AUC 0.985–0.9999). They replicate "ΔNDVI works at a typical forest fire", not the Marshall case.

**How much greenness saw each fire so far** (013, 014; NDVI medians on burned tiles and clean controls, pre → post summer):

| Fire | ΔNDVI extent AUC | Burned NDVI drop | Control NDVI drop | Gap |
|---|---|---|---|---|
| **Marshall** | **0.584** | 0.00 | −0.03 | **+0.03** |
| Hermits Peak | 0.954 | 0.15 | 0.01 | 0.14 |
| Dixie | 0.986 | 0.27 | −0.01 | 0.28 |
| Camp | 0.992 | 0.24 | −0.02 | 0.26 |
| Creek | 0.992 | 0.27 | 0.03 | 0.24 |
| Held-out (Cameron Peak, Moose, Schneider Springs) | 0.985–0.9999 | – | – | – |

**The two fires.** The user chose them on 2026-12-02, with no further screening. Both were rejected by 014 for the reasons that now make them useful, and both are in Kamran et al.'s cohort.

| Key | Fire | MTBS event ID | Ignition | Acres | Assessment | MTBS pre / post scene | Primary pair | What it stresses |
|---|---|---|---|---|---|---|---|---|
| `woolsey_fire` | Woolsey, CA | CA3424011870020181108 | 2018-11-08 | 97,962 | Initial | 2017-12-15 / 2018-12-15, **Sentinel-2** (tile 11SLT) | 2018 → 2019 | Structure loss at the urban edge: chaparral and coastal sage, ~1,600 structures |
| `shovel_creek_fire` | Shovel Creek, ID | ID4601211691120210707 | 2021-07-07 | 109,829 | Initial | 2020-08-27 / 2021-08-30, Landsat 8 | 2020 → 2022 | Grass regrowth before the post year (78% grass) |

- **Woolsey's pair** follows Camp's rule: it ignited the same day as Camp, so its 2018 calendar year is about 85% pre-fire and serves as "pre".
- **Woolsey's label** comes from two December Sentinel-2 scenes, the post scene a month after the fire. It is not the near-copy of Landsat summer ΔNDVI that dNBR is at the California forest fires (concepts §9).
- **Shovel Creek's label** is summer to summer, but its post scene is 7 weeks after ignition, inside the fire year. Our inputs compare summer 2020 with summer 2022, a year after the label's post scene: the grass-regrowth case by construction.

**Pre-checks (#111, 2026-12-02).**
- **Other fires.** No MTBS fire in either pair window touches either 2 km ring. The Hill Fire (same day as Woolsey) is 6.4 km away. The nearest are Easy (Oct 2019, 2.1 km from Woolsey) and Dry Creek (Jun 2021, 2.9 km from Shovel Creek); 004's other-fire rule removes any ring tile that reaches them.
- **Water.** 22% of Woolsey's ring band outside the perimeter is ocean (ESA WorldCover); Shovel Creek 4%. Ocean tiles would enter as controls that never change.
- **Clay recipe A dates** (approximate: ring = perimeter + 2 km, 200 m sampling). Woolsey, target 15 Jul: qualifying clear dates on 18 Jun, 13 Jul, 23 Jul, 2 Aug and 7 Aug 2018 and on 28 Jun and 2 Aug 2019, so a qualifying pair exists. Shovel Creek, target 28 Aug: clear on 29 Aug 2020 and 29 Aug 2022. #114's inventory applies 003's rule.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Fires | Woolsey and Shovel Creek, primary pairs above. In `STRESS_FIRES` (#112), never in `FIRES` or `HELD_OUT_FIRES`. No fire-year pairs (amended by [021](021-fire-year-new-fires.md): one run, after #113) |
| Products | AlphaEarth; TESSERA v1.1 (008); Clay recipe A (003, 010); Landsat ΔNDVI, Jun–Sep median (006) as the index under test |
| Reference row (Woolsey only) | Label-date ΔNDVI from MTBS's own scenes (below). No expectation |
| Labels and groups | 007 labels; 013 groups from `tile_table()` (004): burned `burned_frac ≥ 0.5`; control outside the perimeter, ≥ 480 m from it, not on another MTBS fire in [pre, post]; `n_valid ≥ 231` |
| Water rule (stress fires only) | Tiles with ESA WorldCover v200 (2021) water share (class 80, centre-in pixels) **≥ 0.5** are excluded from **both** groups. Burned and control counts reported with and without the rule. The five and the held-out fires are unchanged |
| Tests computed | All three of 013: headline (burned vs control), harder test A (low-severity burned vs control), harder test B (partly burned vs control), plus the other-fire check |
| Test read | **The headline test only.** A, B and the other-fire check are reported, not read |
| Tile set | Shared: every product available at the run covers the tile in both years (`n_pixels ≥ 0.9 ×` expected, 009), and NDVI covers it, so every row is paired on the same tiles. Each product on its own tiles is a check |
| Readout | Per fire and product p ∈ {AlphaEarth, TESSERA, Clay}: **D(p) = AUC(p) − AUC(ΔNDVI)**, training-free cosine distance vs NDVI(pre) − NDVI(post), on the same resamples |
| Expected | D(p) **above 0**, at each fire, for each product |
| Intervals | 95% spatial block bootstrap: 5.76 km blocks, 2,000 resamples, seed 29, exact mid-ranks (009, 013). No CI below 10 blocks (sign only, "no CI"); no AUC when a group has fewer than 10 tiles |
| Reading | 017's rule: CI above 0 **agrees**, spans 0 **not shown**, below 0 **disagrees**. Per fire and row; no count across fires, no margin beyond the CI |
| Did the fire test the claim | Set by that fire's ΔNDVI headline AUC (point estimate), below |
| Training | None. Training-free only |
| Severity r | Reported beside the readout, not read (below) |
| Run | Once (#113), when the last product lands or at the 5 Dec cut-off, whichever is first. Rerun only to fix a bug, recorded on #113 |
| Reporting | Own table, for the 10 Dec talk only. Never in five-fire medians, `results_table.py`, held-out tables or the poster *(Amended by [023](023-seven-fire-medians.md): also on the poster and in `results_table.py`, fire by fire, as read; never in any median.)* |

### Did the fire test the claim? (ΔNDVI gate)

The claim is about fires where greenness misses the fire. If a stress fire turns out forest-like, ΔNDVI leaves no room for an embedding to beat it, and a "not shown" or "disagrees" there would say nothing about the claim. Each fire is therefore placed in one band by its **Landsat ΔNDVI AUC on the headline test** (the point estimate on the shared tiles, from the same run). The gate uses only ΔNDVI, never an embedding, and is fixed here before any number exists.

| ΔNDVI headline AUC | Band | How the fire's three rows are reported |
|---|---|---|
| **≤ 0.60** | **Marshall-like**: greenness largely missed the fire (Marshall 0.584) | Read with 017's rule as a **test** of the claim |
| **> 0.60 and ≤ 0.90** | **Partial**: greenness saw part of the fire | Read with 017's rule, labelled **partial test** |
| **> 0.90** | **Forest-like**: greenness saw the fire (every forest fire so far: 0.954–0.9999) | Reported with CIs, labelled **did not test the claim**. A "not shown" or "disagrees" here is not evidence against the claim |

A fire with no ΔNDVI AUC (a group under 10 tiles) did not test the claim.

The NDVI-drop table from Context (burned and control medians, pre → post summer, and their gap) is reported for each stress fire as the mechanism check, beside the band. It is not the gate.

### Expected direction of each row

| Row | Comparison | Product | Expected |
|---|---|---|---|
| 1 | AUC(p) − AUC(ΔNDVI), headline test | AlphaEarth | above 0 |
| 2 | AUC(p) − AUC(ΔNDVI), headline test | TESSERA v1.1 | above 0 |
| 3 | AUC(p) − AUC(ΔNDVI), headline test | Clay recipe A | above 0 |

Six rows in all, three per fire. Every reading is reported, whatever it is.

### Label-date ΔNDVI (Woolsey only, reference)

Sentinel-2 NDVI from MTBS's own two scenes (15 Dec 2017, S2B; 15 Dec 2018, S2A; tile 11SLT), NDVI(pre) − NDVI(post), tile mean, computed like 015's same-scene index (clear pixels under 003's mask, centre-in mean on the a480 grid). Its AUC (all three tests) and severity r are reported on the shared tiles it covers, with n.

It answers one question: would an index work if it were given the label's dates? It carries **no expectation**, is not part of the gate, and is never the test. The pre-registered index stays the Landsat Jun–Sep ΔNDVI.

### Clay recipe A

- 003's rule unchanged: one date per year, ≥ 95% of ring pixels clear under 003's cloud and smoke mask, within ±30 days of the target day of year, pre and post within 30 days of each other by day of year; ties broken by 003's ordering. 010's inference settings.
- **Woolsey: target 15 Jul.** MTBS's day of year (15 Dec) falls after the fire in the 2018 pre year, so it cannot be used. Mid-July follows Marshall's precedent (003: summer when MTBS's scenes are dormant-season) and matches the summer of the NDVI composites.
- **Shovel Creek: target 28 Aug**, 003's MTBS day-of-year rule (scenes 27 Aug and 30 Aug). No exception needed.
- If recipe A does not qualify at a fire, Clay is **not reported** there. Recipe B is never substituted (014).
- The Clay cloud check of 013 (AUC without controls whose `clear_frac` < 0.9 in either scene) is reported beside Clay's row, not read.

### Severity r: reported, not read

*(Amended by [021](021-fire-year-new-fires.md): its fire-year Δr is read one-way at these fires.)*

Pearson r (and Spearman) of cosine distance with `dnbr_mean` inside the perimeter, on the shared set, with 009's CIs, for every product, Landsat ΔNDVI and (Woolsey) the label-date row. It is not the test, and how to read it differs by fire:

- **Woolsey:** the label is an initial assessment from December Sentinel-2 scenes, one month after the fire. r measures agreement with immediate winter effects, not delayed mortality, and our inputs see summer 2018 vs summer 2019 (or whole years).
- **Shovel Creek:** the label's post scene is 7 weeks after ignition; our post year is the summer after. r measures how much of the immediate effect is still visible after a year of regrowth.

At either fire, a low r is not evidence that a product misses severity.

### Before the run

Allowed before #113's run, as for the held-out fires (014 rule 3, 017):
- coverage, `n_pixels`, group and class counts, with and without the water rule;
- the water-share column and the other-fire check of the rings;
- Clay's clear-date inventory, single-scene quick-looks of the input images, and ingest QA.

Not allowed until the run: any metric, change map, or NDVI or embedding difference on these fires, and any comparison of a feature with a label.

### Drop rule

- A fire without AlphaEarth, Landsat NDVI and MTBS labels on the grid by **Fri 4 Dec** is reported as **dropped**, with the reason.
- A product (TESSERA, Clay, the label-date row) missing for a fire by **Sat 5 Dec** is left out for that fire and reported as "not available".
- The run does not happen before every product is in or the 5 Dec cut-off has passed, because a later product would shrink the shared set after numbers had been seen (017).

## Alternatives considered

- **Gate on ΔNDVI AUC above 0.95 only** (first draft). Lost. It separates forest-like fires from the rest, but a fire at 0.90 would then count as a full test although it looks nothing like Marshall. The three bands keep "Marshall-like" close to Marshall's 0.584.
- **Gate on the NDVI-drop gap** (burned drop minus control drop, Marshall +0.03, forest fires 0.14–0.28). Closer to the mechanism, but a new scale with no precedent in our decisions. Reported as the mechanism check instead.
- **Gate on ΔNDVI's CI rather than its point estimate.** A band read from an interval adds a second layer of reading to a label that only sorts fires. Lost for simplicity.
- **Compare products with AlphaEarth** (017's rows a and b). Lost. The claim is embeddings against an index, not between products. The product AUCs are reported, so the ranking is visible.
- **Read harder test A as well.** Lost. It would double the rows and the chances of a "win". At Marshall every burned tile was Low, so A equalled the headline there. A and B are computed and reported.
- **Trained models (004, 011) on the stress fires.** Lost. The claim is training-free (013), and a model trained on forest fires would add a transfer question the test does not need.
- **Same-scene S2 index on Clay's dates (015's `s2a`).** Not run. Out of #111's product list and time. The Woolsey label-date row covers the "index given the right dates" question for the fire where the dates differ most.
- **Woolsey Clay target 15 Dec (MTBS day of year).** Impossible: in the 2018 pre year it falls after the fire. Event-timed dates (016) answer a different question and failed at Camp.
- **No water rule.** Lost. 22% of Woolsey's outer ring band is ocean: never-changing controls would raise every AUC, ΔNDVI's included, and say nothing about land.
- **Screening more fires.** Out of scope: the user chose these two.

## Consequences

- **#112** adds `STRESS_FIRES`, `FIRE_YEAR_CONFIG` and `FIRE_EVENT_IDS` entries, `CLAY_TARGET_DATE` (Woolsey 15 Jul, Shovel Creek 28 Aug), the WorldCover water-share column, and the Woolsey label-date S2 NDVI.
- **#114** runs Clay recipe A with these targets; recipe B is never a fallback.
- **#113** runs the test once, writing only its own output directory, with the six-row readout, the band per fire, the NDVI-drop mechanism table, counts with and without the water rule, the reported-not-read rows, and severity r. Analysis CLIs keep rejecting non-headline keys; like `held_out.py`, the run calls their functions without writing to `data/interim/`.
- Both fires may turn out forest-like (ΔNDVI > 0.90). Then the claim stays as untested as before, and the talk says so: the stress fires did not reproduce Marshall's conditions.
- A Marshall-like fire with rows that agree is the first evidence beyond one 75-tile fire. Rows that disagree there are reported as such, not explained away.
- Neither fire enters a median, the poster or `results_table.py`. The cause at Marshall (structure loss seen by radar or 10 m texture) stays untested: this tests the outcome, not the mechanism.
