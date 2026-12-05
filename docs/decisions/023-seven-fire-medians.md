# 023: Seven-fire medians (4 large + 3 held out), a training-free ΔNDVI severity r, and the new fires on the poster

**Status:** Accepted (2026-12-04)
**Date:** 2026-12-04 · **Issue:** #124 · **Amends:** 014 (rule 4; rule 3 for the ΔNDVI severity r only), 019 ("Reporting"), 021 ("Reporting") · **Builds on:** 007 (labels), 009 (severity r, shared set, block bootstrap), 011 (Q1), 013 (extent AUC, ΔNDVI reference), 017 (held-out run, tile sets, reading)

These rules are fixed before any seven-fire median, and before any ΔNDVI severity r on a held-out fire, has been computed. What has been looked at so far (2026-12-04): the per-fire numbers already published by 009, 013, 011 and 017; a coverage-only count of NDVI on the severity tiles (below; `n_pixels` and NDVI presence, no feature compared with a label); and `Asmnt_Type` in the MTBS perimeters.

## Context

**What 014 rule 4 was for.** Held-out results "never enter the five-fire medians or the headline LOFO". The rule stopped held-out numbers being picked into the headline after they were seen. The held-out run is done (017, 23 Nov) and all three fires are reported in full, whatever they showed.

**What the user wants** (orchestrator chat and #124 comments, 2026-12-03 and 04). One simpler summary for the poster and the talk: a median over the **seven large forest fires**, beside the existing median over the four large development fires. The talk and the poster carry the same messages, so the stress fires (019) and the fire-year results on the new fires (021) may appear on the poster too, fire by fire.

**Why it is safe only if fixed now.** This change is post hoc: every held-out per-fire number is known. What keeps it honest is that this record fixes, before any pooled number exists, *every* metric that gets a seven-fire median (all training-free ones, mechanically) and keeps the four-fire medians beside the new ones. No metric is picked by how its median comes out.

**Why these seven.** All seven have MTBS **extended** assessments: same-season scenes about a year apart, the change our primary pairs measure (006). The other three fires we have scored have **initial** assessments, with post scenes 5–11 weeks after the fire, so their r and AUC score a different label.

| Fire | Group | `Asmnt_Type` | Pooled here |
|---|---|---|---|
| Camp, Creek, Dixie, Hermits Peak | five (large) | Extended | yes |
| Cameron Peak, Moose, Schneider Springs | held out | Extended | yes |
| Marshall | five | **Initial** (March scenes, Sentinel-2) | no, shown alone (009) |
| Woolsey, Shovel Creek | stress | **Initial** (014's survey; 021) | no; also chosen for ΔNDVI's failure (019) |

(From the perimeter files in `data/raw/fire_perimeters/` for the eight fires on the grid; the stress fires from 014's candidate table and 021's context.)

**The missing ΔNDVI number.** The poster compares embedding medians with ΔNDVI for severity. The ΔNDVI r quoted so far (Camp 0.975, Creek 0.980, Dixie 0.968, Hermits Peak 0.868) is `lofo_severity_r`, the r of a one-predictor trained model (dNBR ~ ΔNDVI, 004) on that model's tiles. The 017 run computed no training-free ΔNDVI severity r at the held-out fires. The user chose to compute it directly rather than borrow the trained one.

At the five fires the training-free number **already exists**: 011's Q1 row r(NDVI loss, `dnbr_mean`), inside the perimeter, on 011's shared set (NDVI and every embedding cover the tile), with 009's bootstrap (`results/beyond_ndvi/q1.csv`; already in the poster table as `q1_r_ndvi_loss_vs_dnbr`). Its tile counts equal the coverage count below at every one of the five fires. So the only new computation is at the three held-out fires.

**Coverage-only count** (2026-12-04): inside-perimeter tiles of each fire's severity shared set (labels pass, AlphaEarth, TESSERA and Clay ≥ 90% covered in both years; reproduces the `n` of the saved severity r at all eight fires), and how many of them lack ΔNDVI (either year below 90% of 256 Landsat pixels or no value).

| Fire | Shared set, inside | With ΔNDVI | Dropped | 011 Q1 `n` |
|---|---|---|---|---|
| Camp | 2,641 | 2,641 | 0 | 2,641 |
| Creek | 6,664 | 6,657 | 7 (0.1%) | 6,657 |
| Dixie | 16,874 | 16,873 | 1 | 16,873 |
| Marshall | 104 | 104 | 0 | 104 |
| Hermits Peak | 6,158 | 6,133 | 25 (0.4%) | 6,133 |
| Cameron Peak | 3,607 | 3,356 | **251 (7.0%)** | – |
| Moose | 2,427 | 2,427 | 0 | – |
| Schneider Springs | 1,898 | 1,898 | 0 | – |

Cameron Peak's loss is its thin Landsat record (2–3 clear observations per pixel, #83).

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Seven fires | Camp, Creek, Dixie, Hermits Peak (development) + Cameron Peak, Moose, Schneider Springs (held out). Never Marshall, Woolsey or Shovel Creek |
| What gets a seven-fire median | **Training-free metrics only**, each per product, every one listed below. No other metric gets one |
| What never gets one | Trained metrics (004: R², r, AUC), Δr / ΔR² over Landsat ΔNDVI (011) and over S2 ΔNBR / ΔNDVI (015), 017's readout, paired differences (product − AlphaEarth), the fire-year rows (002, 021), Clay event rows (016) |
| The median | The plain median of the seven per-fire point estimates (the 4th value). A median is reported only if all seven fires have the row; otherwise none (no fire is dropped to make one) |
| No CI on a median | None computed. Each fire keeps its own 95% block-bootstrap CI |
| Shown with | Every seven-fire median sits beside the four-fire median of the same metric and product, and the per-fire points. The four-fire and five-fire medians are unchanged |
| Ranking | Read per fire only (017). Never from medians, and no median of a difference is formed |
| Label | "Median over 7 large forest fires (4 development + 3 held out)"; the existing one is "Median over 4 large development fires". The poster says which one each number is |

### Metrics that get a seven-fire median

All on the primary pair, from files that already exist, except the held-out ΔNDVI severity r (next section).

| Metric | Products | Measure | Tile set | Five fires: source | Held-out fires: source |
|---|---|---|---|---|---|
| Severity r (Pearson) | AlphaEarth, TESSERA, Clay | 009: r of cosine distance with `dnbr_mean`, inside the perimeter | 009's shared set | `severity_a480/severity_r.csv` | `held_out/severity_r.csv` (017) |
| Severity ρ (Spearman) | AlphaEarth, TESSERA, Clay | as above, Spearman | same | same files, `spearman_r` | same |
| Severity r and ρ | Landsat ΔNDVI | r of NDVI loss (pre − post, Jun–Sep medians, 006) with `dnbr_mean`, inside the perimeter | 009's shared set ∩ NDVI-covered | `beyond_ndvi/q1.csv` (011 Q1) | **new run** (below) |
| Extent AUC, burned vs control | AlphaEarth, TESSERA, Clay, Landsat ΔNDVI | 013: training-free AUC of cosine distance (ΔNDVI: NDVI loss) | 013's shared set; ΔNDVI on its tiles that NDVI also covers | `extent_a480/auc.csv` | `held_out/auc.csv` (017) |
| Extent AUC, harder test A (low-severity burned vs control) | same | same | same | same, `burned_low` | same |

Each held-out source used the same tile-set rule as the five-fire one (017: "test tiles"), so a seven-fire median mixes no tile-set definitions. 16 seven-fire medians in all: 4 metrics × 4 rows (3 embeddings + ΔNDVI), with severity counted as Pearson and Spearman.

### The ΔNDVI severity r (amends 014 rule 3 for this metric only)

| Rule | Value |
|---|---|
| Measure | Pearson r (and Spearman ρ beside it) of Landsat NDVI loss against tile-mean MTBS dNBR (`dnbr_mean`), inside the perimeter, primary pair. The same measure as 011's Q1 row and 009's severity r |
| Tiles | Each fire's 009 shared set (the tiles its embedding severity r uses), ∩ NDVI-covered (013's rule for the ΔNDVI reference row; 011's shared set). The dropped count is printed beside every value. At five of eight fires it is 0–1 tile; at Cameron Peak 251 (7%) |
| Not done | Embeddings are **not** re-scored on the reduced set. That would be a second new metric on the held-out fires and would move 017's published numbers' tile set |
| CI | 009: 95% spatial block bootstrap, 5.76 km blocks, 2,000 resamples, seed 29; none below 10 blocks (Marshall: 4) |
| Fires computed | The three held-out fires. The five fires take 011's Q1 values, which are this measure on these tiles. The stress fires keep #113's ΔNDVI r (`stress_fires/severity_r.csv`, 019's shared set) and are not recomputed |
| Check before the run | The new code is run on the five fires and must reproduce 011's Q1 r, CI and `n` (Pearson and Spearman). These numbers are public, so the check reads no new number |
| Run | Once, after this record is Accepted. A rerun only to fix a bug, with `--rerun-reason`, recorded on #124. Outputs only to `results/ndvi_severity/` (never over 017's files or `data/interim/`), with a run log |
| Trained ΔNDVI r | `lofo_severity_r` for ΔNDVI stays in the table, labelled "trained one-predictor r (dNBR ~ ΔNDVI, leave-one-fire-out)". It is not the training-free r and is never quoted as it |

Nothing else changes for the held-out fires: 017's trained results, readout and messages stand.

### Caveats (printed with the medians)

- **Cameron Peak's ΔNDVI** rests on 2–3 clear Landsat observations per pixel; its ΔNDVI rows (extent and severity) are on fewer tiles than its embedding rows (severity: 3,356 of 3,607).
- **The severity ranking did not replicate** on the held-out fires (017: TESSERA leads AlphaEarth at none, Clay only at Cameron Peak, AlphaEarth leads both at Moose). A seven-fire median does not change that per-fire reading, and the poster does not read a ranking from medians.
- **Seven is few.** One fire moves a median of seven, and three of the seven are in California.
- **ΔNDVI out-of-range tiles** (#95: 101 Dixie, 5 Creek tiles with NDVI tile means outside [−1, 1]) are in the ΔNDVI rows, as in 011 and 013.

### The poster may show the stress and fire-year results, fire by fire (amends 019 and 021)

| Source | On the poster | Never |
|---|---|---|
| Stress fires (019, #113) | Per fire, as read: D(p) = AUC(p) − AUC(ΔNDVI) with its band (Woolsey "did not test the claim", Shovel Creek "partial test") and reading; AUC per product; severity r reported, not read. With Marshall, in a "where greenness fails" panel | In any median or pooled number; read as anything other than 019 read it |
| Fire-year pairs on the new fires (021) | Per fire, as read: (a)–(c) with 021's readings, stress fires marked one-way ("did not test" stays as is); the nine-fire figure | 021's addendum bucket medians and Spearman ρ (they pool across groups, stress fires included): talk only, as 021 states them |
| Marshall | Alone, as now (009) | In any median beyond the existing five-fire median |

`results_table.py` gets these as per-fire rows in their own blocks (`stress`, `fire-year-new`), so every poster number has a source cell. No median is formed in either block.

### `results_table.py`

- New rows: severity Spearman per fire (both blocks); ΔNDVI severity r and ρ per fire (five-fire block from 011 Q1, held-out block from `results/ndvi_severity/`); the stress and fire-year-new blocks above.
- New block `seven-fire`, rows `fire = median_7_large`, decision 023, built only from the seven per-fire rows of the metrics above. The script refuses to write it until this record is Accepted and `results/ndvi_severity/run_log.csv` exists.
- Self-check additions: every input cell re-read (as now); every existing median row byte-identical to the table before this change; every seven-fire median recomputes from exactly the seven fires; no Marshall, Woolsey or Shovel Creek in any median; every metric in the list above has its 16 seven-fire medians and no other metric has one; ΔNDVI's five-fire severity rows equal 011's Q1 cells.
- `results_wide.md`: a seven-fire section per metric showing the seven per-fire values, the seven-fire median and the four-fire median side by side.

## Alternatives considered

- **Keep 014 rule 4 as written** (held-out fires only in their own table). The safest. Lost: the user wants one summary over every extended-assessment forest fire, and the per-fire held-out results are already public in full, so the rule's purpose (no selective use) is kept by fixing the metric list here.
- **Pool the trained metrics too** (the issue's first draft). Lost by the user's rule: no pooling where predictions come from models trained on the five. The design also differs (five-fire LOFO trains on four fires, held-out on five), even though both answer "a fire the model never saw".
- **Medians of product − AlphaEarth differences.** Lost: a median of seven differences with no CI reads as a ranking claim, and the ranking is read per fire (017). The user agreed (2026-12-04).
- **Eight fires with Marshall, or ten with the stress fires.** Lost: initial assessments score a different label, Marshall has 4 blocks, and the stress fires were chosen for ΔNDVI's failure.
- **A CI on the median** (bootstrap over fires). Lost: seven points, and a new method chosen after the per-fire values were seen.
- **Mean instead of median.** Lost: every existing summary in the table is a median (004, 011).
- **ΔNDVI r on exactly the embedding shared set.** Not possible where NDVI is missing (Cameron Peak: 251 tiles). **Re-scoring the embeddings on shared ∩ NDVI** to compare on identical tiles lost: a second new metric on the held-out fires, and it would move 017's published numbers.
- **Borrow `lofo_severity_r` for ΔNDVI.** Lost (user, 2026-12-04): it is a trained model's r on that model's tiles.
- **Recompute the ΔNDVI r at the five fires.** Unnecessary: 011's Q1 is the same measure on the same tiles. The new code reproduces it as its check.

## Consequences

- 014, 019 and 021 get one-line "Amended by 023" pointers (021's already exists; its wording is aligned with the stress / fire-year blocks above).
- `held_out.py` gains a guarded mode for the ΔNDVI severity r: `--check` reproduces 011's Q1 at the five fires; the run refuses before this record is Accepted, refuses a second run without `--rerun-reason`, and writes only `results/ndvi_severity/`.
- `results_table.py` grows by the rows above; the four-fire and five-fire medians stay byte-identical.
- CLAUDE.md: the held-out note says 014 rule 4 is amended by 023 (seven-fire medians of training-free metrics) and rule 3 for the ΔNDVI severity r.
- The poster (#34) and talk (#35) get a Handoff section: which numbers are seven-fire medians, the label, the caveats, and that the ranking is read per fire.
- Whatever the medians show, all 16 are reported.

## Results (2026-12-04, #124)

Run order, as fixed above:
1. `held_out.py --fire-set ndvi_severity --check` reproduced 011's Q1 at the five fires: 40 of 40 cells.
2. The one held-out run (`results/ndvi_severity/run_log.csv`, commit 3c464a0, no rerun).
3. `results_table.py --baseline`: all 679 earlier rows were byte-identical, including the 128 existing medians, and the self-check passed. The table now has 790 rows.

**Training-free ΔNDVI severity r on the held-out fires.** Pearson r of NDVI loss vs dnbr_mean inside the perimeter, on shared ∩ NDVI tiles, with 95% block-bootstrap CIs:

| Fire | Shared tiles | With NDVI (n) | Dropped | Blocks | Pearson r | Spearman ρ |
|---|---|---|---|---|---|---|
| Cameron Peak | 3,607 | 3,356 | 251 (7%) | 47 | 0.954 [0.941, 0.964] | 0.958 [0.946, 0.969] |
| Moose | 2,427 | 2,427 | 0 | 29 | 0.971 [0.960, 0.977] | 0.963 [0.929, 0.978] |
| Schneider Springs | 1,898 | 1,898 | 0 | 26 | 0.991 [0.989, 0.993] | 0.993 [0.991, 0.995] |

**Seven-fire medians, all 16.** The label is "Median over 7 large forest fires (4 development + 3 held out)". There is no CI, and each median is shown beside the four-fire median:

| Metric | Product | Median of 7 | Median of 4 large |
|---|---|---|---|
| Severity r (Pearson) | AlphaEarth | 0.840 | 0.828 |
| | TESSERA v1.1 | 0.878 | 0.887 |
| | Clay | 0.868 | 0.852 |
| | Landsat ΔNDVI | 0.971 | 0.972 |
| Severity ρ (Spearman) | AlphaEarth | 0.836 | 0.833 |
| | TESSERA v1.1 | 0.893 | 0.907 |
| | Clay | 0.911 | 0.910 |
| | Landsat ΔNDVI | 0.973 | 0.977 |
| Extent AUC, burned | AlphaEarth | 0.981 | 0.973 |
| | TESSERA v1.1 | 0.962 | 0.959 |
| | Clay | 0.945 | 0.943 |
| | Landsat ΔNDVI | 0.992 | 0.989 |
| Extent AUC, low-severity test A | AlphaEarth | 0.958 | 0.948 |
| | TESSERA v1.1 | 0.933 | 0.924 |
| | Clay | 0.911 | 0.903 |
| | Landsat ΔNDVI | 0.985 | 0.985 |

**What the medians show:**
- Every seven-fire median is within 0.015 of its four-fire median.
- Landsat ΔNDVI has the highest median for every metric, as it does in the four-fire median.
- The order of the embedding products is not read from these medians, by the rule above; 017's per-fire reading stands.
- The caveats above apply as written.
