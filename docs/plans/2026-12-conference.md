# Workplan: December 2026 conference

**Status:** draft for review · **Owner:** Eshan · **Last updated:** 2026-11-23

## Goal

Present the benchmark promised in the submitted abstract: an open, reproducible comparison of AlphaEarth, TESSERA and Clay embeddings for wildfire disturbance, evaluated against MTBS extent and severity, with an explicit test of whether embeddings add information beyond NDVI.

## Deliverables

| Deliverable | Due | Notes |
|---|---|---|
| Poster | **3 Dec** (print deadline); results frozen 30 Nov | Main results, figures, QR code to repo |
| Geoburst talk | 10 Dec | 5 minutes, ~4–5 slides: question → method → headline result → caveat → link. Format rules parked until after the poster |
| Open benchmark repo | 10 Dec | `main` reproduces every poster number from documented commands |

## Scope

The abstract sets the scope. Each claim maps to work:

| Abstract claim | Work needed | Status |
|---|---|---|
| Three products: AlphaEarth, TESSERA, Clay | Clay pipeline from zero; TESSERA re-extracted on the shared grid | AE on the grid (#20 ✓); TESSERA on the grid (#21 ✓, decision 008); Clay imagery #24 ✓, inference #25 ✓ (all 12 maps, ~$0.90); aggregation #26 ✓ (maps downloaded to the Mac; Camp go/no-go **go**, decision 012); trained and beyond-NDVI rows #69 ✓ |
| Evaluate against MTBS **extent** and severity | Extent needs unburned tiles outside the perimeter | Grid ring gives controls (#19 ✓); labels on the grid (#22 ✓); severity metrics #29 ✓ (decision 009; TESSERA and Clay ahead of AlphaEarth on the five fires, **not confirmed on the held-out fires**, 017); extent metrics #28 ✓ (decision 013): training-free AUC 0.86–0.99, AlphaEarth first (the reverse of severity); ΔNDVI matches or beats every embedding except at Marshall. Held-out fires (#86): AlphaEarth first or tied at all three |
| Year-over-year change between pre- and post-fire epochs | Exists; add fire-year pairs for fairness to TESSERA | Primary + sensitivity pairs done; fire-year pairs #32 ✓ (decision 002): a pair including E0 lowers TESSERA's severity r at every large fire (−0.03 to −0.31), so the primary pairs are its best case |
| PCA, spatial block cross-validation | New analysis code | Done (#30 ✓, decision 004): `src/analysis/block_cv.py`, run for AlphaEarth, TESSERA, ΔNDVI and Clay (#69 ✓). Median LOFO severity R² / r, k = all: Clay 0.948 / 0.987, TESSERA 0.888 / 0.965, AlphaEarth 0.775 / 0.952, ΔNDVI 0.745 / 0.968 |
| Q1: do embedding deltas track NDVI? | Correlate embedding change with ΔNDVI | Done (#31 ✓, decision 011): embedding change shares 48–83% of its variance with NDVI loss at the four large fires (largely, not only, greenness); Clay 68–81% (#69 ✓) |
| Q2: do embeddings predict severity beyond NDVI? | Compare severity ~ ΔNDVI vs severity ~ ΔNDVI + embedding PCs, block CV | Done (#31 ✓, decision 011): within a fire the embedding adds R² +0.03 to +0.05 (California) and +0.20 to +0.22 (Hermits Peak) over ΔNDVI; on a new fire no ranking gain in California (Δr −0.025 to 0.000), TESSERA Δr +0.065 at Hermits Peak. Clay (#69 ✓): Δr +0.009 to +0.032 at all four large fires over Landsat ΔNDVI. **Same-scene control (#78 ✓, decision 015): that gain comes from Clay's input, not the model.** Over a ΔNBR from the same Sentinel-2 scenes Clay embedded, Clay's LOFO Δr is −0.003 to −0.036 (CI above 0 at 0 of 4 large fires; AlphaEarth and TESSERA also 0 of 4). SWIR carries it: over same-scene ΔNDVI Clay is 3 of 4. Caveat: S2 ΔNBR alone has LOFO r ≈ 0.995 in California, so Hermits Peak (r 0.936, Clay −0.036) carries the claim. **Held-out fires (#86 ✓, 017): replicates.** No embedding adds to S2 ΔNBR at any of the three (S2 ΔNBR alone r 0.989–0.997). Clay's gain over Landsat ΔNDVI recurs (+0.004 to +0.033); AlphaEarth +0.007 at Moose is the one disagreement |
| Open, reproducible benchmark | Documented commands, pinned environment, results regenerate | Partial |

### Must (poster fails without these)

1. **Canonical grid** shared by every product; covers the bounding box with an `inside_perimeter` flag, so unburned controls come for free.
2. **Re-extract** AlphaEarth, NDVI, TESSERA and MTBS severity on that grid.
3. **Clay** embeddings for all five fires, primary pair years only.
4. **Extent and severity metrics** for all three products.
5. **PCA + spatial block CV**, and the **beyond-NDVI test**.
6. **Fire-year condition** (pairs including E0) as a sensitivity result.

### Should (if time allows)

- Multi-scale panel: the same metric at 30 / 120 / 240 / 480 m (90 m does not nest in 480; decision 001).
- Clay for extra years (sensitivity pairs).
- Event-timed Clay pair for Camp (#45 ✓, decision 016): 6 Nov vs 31 Dec 2018, next to the summer pair. Done 22 Nov: it does not track one-year severity at Camp (r −0.145 vs 0.926 on the same tiles; extent AUC 0.773 vs 0.949). Post hoc: it tracks severity in forest (r 0.67) but grassland green-up after the late-November storms dominates elsewhere. 24% of inside tiles are unscored (winter blue = 0), mostly high severity. Panel: `assets/poster/clay_event_camp_fire.png`.
- Recovery teaser for Camp (not in the abstract).
- **Held-out fires** (scope change 21 Nov, #80, decisions 014 and 017): Cameron Peak (CO 2020), Moose (ID 2022), Schneider Springs (WA 2021). Train on the five, test once on each, reported separately, never in the headline. **Done 23 Nov (#82–#86 ✓)**, every product at every fire, one run:
  - The transfer result replicates: nothing beats a same-scene S2 ΔNBR.
  - The extent ranking replicates where shown: AlphaEarth is first or tied.
  - The severity ranking does **not** replicate. TESSERA leads AlphaEarth at no held-out fire and Clay only at Cameron Peak; at Moose AlphaEarth leads both (r 0.935 vs 0.847 / 0.869).
  - Poster wording: #34's "Handoff from #86". Cameron Peak's Landsat ΔNDVI is thin (2–3 clear observations per pixel), so its Δr over it is an upper bound.
- **NDVI out-of-range sensitivity check** (#95, nice to have; found in #83): 101 Dixie and 5 Creek primary-pair tiles have NDVI tile means outside [−1, 1]. Re-run the ΔNDVI-based numbers without them and report the change; no rule change before the conference. Only if it doesn't displace the poster.
- **Same-scene S2 index control** (#78 ✓, decision 015): Clay's transfer gain over ΔNDVI comes from its input (a date-matched scene with SWIR), not the model. Sets the poster's Q2 wording (015, "Poster wording for Q2").

### Won't (for December)

- Pre-fire severity prediction (Experiment 2).
- Timing / day-of-burn prediction.
- Small fires; burned-area mapping beyond our five fires and the three held-out fires (014).
- Python library (post-conference, December 2026).

## Workstreams and issues

Dependencies flow downward; items at the same level can run in parallel sessions.

```
0. Process housekeeping #17 ✓ · workflow rules #40 ─── (no deps)
1. Canonical grid [pilot] #19 ✓ ──┬── 1a. Re-extract AE + NDVI #20 ✓
   tile pooling std #38 ──────────┼── 1b. Re-extract TESSERA #21 ✓ (streamed, v1.1 dclimate)
   (before 1a, 1b, 2c run)        └── 1c. MTBS labels on grid #22 ✓
2. Clay pipeline #23 (needs only the grid, not 1a–1c)
   ├── 2a. Imagery: Sentinel-2 date-matched scenes #24 ✓
   ├── 2b. Inference: Clay v1.5 on GPU VM #25 ✓
   ├── 2c. Aggregate to grid tiles + Camp go/no-go #26 ✓ (go)
   └── 2d. Event-timed Clay pair, Camp (Should) #45 ✓
3. Analysis #27 (needs 1; Clay rows need 2)
   ├── 3a. Extent metrics #28 ✓
   ├── 3b. Severity metrics #29 ✓
   ├── 3c. PCA + spatial block CV framework #30 ✓
   ├── 3d. Beyond-NDVI test #31 ✓
   ├── 3e. Fire-year condition #32 ✓
   ├── 3f. Clay through the analysis (trained models, beyond-NDVI rows, cloud check) #69 ✓
   └── 3g. Same-scene S2 index control (Should) #78 ✓
5. Held-out fires (Should; decision 014, #80; needs 1–3 code, not results)
   ├── 5a. Setup: constants, perimeters, grid, MTBS labels #82 ✓ (all three on the grid 21 Nov)
   ├── 5b. AlphaEarth + NDVI exports #83 ✓; also the two-zone TESSERA extractor for Moose (UTM 11/12)
   ├── 5c. TESSERA #84 ✓ · 5d. Clay #85 ✓ (recipe A at all three, ≈ $1) + same-scene S2 index (015)
   ├── 5e. Held-out evaluation #86 ✓ (decision 017; run once 23 Nov)
   └── NDVI out-of-range sensitivity check #95 (nice to have)
4. Deliverables #33
   ├── 4a. Poster #34
   ├── 4b. Geoburst slides #35
   └── 4c. Reproducibility pass #36
```

AlphaEarth, NDVI and TESSERA are all on the a480 grid (#20, #21), with MTBS labels (#22); Clay is on the grid too (#26 ✓). 3a–3g are done (22 Nov), as is #45 (2d). The held-out fires (5) are done (23 Nov). Left in analysis: only #95 (nice to have).

## Timeline

| Week | Dates | Focus | Checkpoint |
|---|---|---|---|
| 1 | 13–19 Nov | 0; 1 (grid spec + implementation); launch 1a exports; 2a imagery spike | Grid decision record written; Earth Engine exports queued |
| 2 | 20–26 Nov | 1b, 1c; 2b on Camp; 3c, 3d on existing data; 3g; 5a–5d (held-out data) | **24 Nov Clay go/no-go:** Camp Clay change vs MTBS on the grid. Done 19 Nov: go (decision 012) |
| 3 | 27 Nov–3 Dec | 4a (5e done 23 Nov); #95 if time allows | **30 Nov results frozen; 3 Dec poster submitted for print** |
| 4 | 4–10 Dec | 4b; 4c; rehearse | Talk rehearsed |

**25–29 Nov is a full-time work block** (7–8 h/day over Thanksgiving). Plan it as the crunch. Clay is already on all fires (2b, 2c done 19 Nov), 3e–3g and #45 finished by 22 Nov, and the held-out fires finished on 23 Nov. The block goes to the poster (#34), with #95 only if it fits, so results can freeze on 30 Nov.

## Decisions (to record in `docs/decisions/`)

| # | Decision | Status |
|---|---|---|
| 001 | Canonical grid. Proposed: MTBS's own lattice (CONUS Albers, ESRI:102039, 30 m pixels with corners at 15 m mod 30), 480 m tiles = 16 × 16 MTBS pixels, over the bounding box with an `inside_perimeter` flag. Scales 30 / 90 / 240 / 480 m nest exactly. Embeddings (10 m UTM) are area-averaged into it. Alternative: UTM per fire aligned to the 10 m embedding pixels (labels resampled instead) | **Accepted 2026-11-15** (`docs/decisions/001-canonical-grid.md`, #19): as proposed, but EPSG:5070, a 2 km ring instead of the bbox, unweighted centre-in mean, and 90 m does not nest (use 30 / 120 / 240 / 480) |
| 002 | Fire-year condition: add E−1→E0 and E0→E+1 pairs as sensitivity results for AlphaEarth and TESSERA; primary pairs stay the headline; all pairs reported. Not applied to Clay (its input is one summer scene per year; a fire-year scene would be mid-fire or pre-fire) | **Accepted 2026-11-21** (`docs/decisions/002-fire-year-condition.md`, #32, PR #79). Rules fixed before results. The expectation (TESSERA gains with E0) is not supported: TESSERA loses at Creek, Dixie and Hermits Peak in both pairs; extent gains 0.01–0.03 AUC in three cells. Does not contradict Knezevic et al. (arXiv 2609.25731), who score E0 alone for burned vs unburned |
| 003 | Clay input (locked 2026-11-18; evidence on #24): Sentinel-2 `S2_SR_HARMONIZED`, 10 bands at 10 m. **Recipe A**, a date-matched single scene (clearest date within ±30 days of the MTBS scene day-of-year, ≥ 95% of the ring clear, one date for the whole fire), is used for every fire if it qualifies for all 10 fire-years; otherwise **recipe B**, the Jun–Sep median (006), for every fire. The rule depends only on data availability (no labels, no Clay output); recipes are never mixed; Camp runs both as a sensitivity result. Why: Clay was trained on single least-cloudy scenes and no one has tested it on composites. Model inputs: time and lat/lon zeros (as in 20% of Clay's training), `gsd=10`, `metadata.yaml` normalisation. Fixed chip lattice per fire, overlapping chips, patch tokens; within-chip token similarity reported. Precomputed Clay ruled out (Stewart et al., arXiv 2608.03410, Table 2) | **Accepted 2026-11-18** (`docs/decisions/003-clay-input.md`, #24): recipe A qualified at all 10 fire-years (≥ 99.7% of the ring clear), so **A for every fire**; Camp also runs B. Smoke mask `AOT ≤ 0.30` added; nodata rule: drop patch tokens with any nodata. 20 images (28.1 GB) in `gs://geo-embeddings-clay-usw1/s2_composites/` |
| 004 | Change readouts: keep cosine distance (training-free); add the difference vector (post − pre) → StandardScaler → PCA → Ridge / logistic, fitted inside folds. **Headline k = all** (k = 10 beside it); **leave-one-fire-out** is the headline scheme (R² and r), within-fire spatial block CV (5.76 km blocks, as in 009) second | **Accepted 2026-11-19** (`docs/decisions/004-change-readouts.md`, #30). Found there: random-vs-block CV gap is small; the drop comes from moving across fires. Median over fires, k = all: severity LOFO R² / r AlphaEarth 0.775 / 0.952, TESSERA 0.888 / 0.965, ΔNDVI alone 0.745 / 0.968; extent saturated (AUC ≥ 0.98). Mean + stats (005) does not help |
| 005 | Tile pooling stores per-dimension **std, min and max** alongside the mean (`embedding_std/_min/_max`, `ndvi_std/_min/_max`); population std; all four are mergeable across source tiles and grid levels; median rejected (not mergeable). Amends 001's output contract. Use in analysis is optional (mean-only vs mean + stats under block CV) | **Accepted 2026-11-15** (`docs/decisions/005-tile-pooling-stats.md`, #38) |
| 006 | Seasonal window for NDVI (and Clay recipe B, Camp sensitivity only; Clay's primary input is a date-matched scene, 003): Jun 1 – Sep 30 median, high-aerosol (smoke) mask, per-tile clear-observation count. **The window follows the evaluation target:** MTBS used an *extended assessment* (same-season scenes about a year apart, including delayed mortality) at Camp, Creek, Dixie and Hermits Peak, and a Jun–Sep composite a year after the fire measures the same thing. Also gives the same season pre/post, the same window as NDVI and the most clear scenes. Marshall (MTBS *initial* assessment, March scenes) is a stated limitation. Event-timed windows answer a different question (rapid assessment), tracked as #45 | **Accepted 2026-11-15** (`docs/decisions/006-seasonal-window.md`, #20) |
| 007 | MTBS label rules on the grid: −32768 is fill in dNBR/RdNBR at every fire; dnbr6 class 6 (cloud, shadow, missing) excluded from dNBR/RdNBR statistics and from `burned_frac`; `burned_frac` = classes 2–4 / (256 − class 6); coverage filter `n_valid >= 0.9 × 256` | **Accepted 2026-11-16** (`docs/decisions/007-mtbs-label-rules.md`, #22). Found there: 367 Dixie controls overlap other 2020–21 fires; #28 excludes them or reports both |
| 008 | TESSERA dataset: v1.1 "dclimate" streamed from geotessera 0.11's Zarr store is the headline product (`tessera/`), every fire, 2017–2025; v1.0 "vultr" (the model behind the old 500 m results) kept for the primary pairs only (`tessera_v1/`), as a comparison. Never mix the two | **Accepted 2026-11-19** (`docs/decisions/008-tessera-dataset.md`, #21). Found there: the old low TESSERA r came from the misregistered 500 m grid, not the model (v1.0 on a480: Dixie 0.55 → 0.89, Creek 0.78 → 0.92; AlphaEarth reproduces its old r to ±0.003). v1.1 has gaps mostly in 2017; apply the ≥ 90% coverage filter |
| 009 | Severity metric rules: Pearson r (and Spearman) of primary-pair cosine distance vs `dnbr_mean` on `inside_perimeter` tiles; products compared on the **shared** tile set (own tiles as a check); 95% spatial block bootstrap with 5.76 km blocks, the same as 004's CV blocks (no interval below 10 blocks); per-class breakdown by `dnbr6_mode` with neighbouring-class AUC | **Accepted 2026-11-19** (`docs/decisions/009-severity-metric-rules.md`, #29). Found there: TESSERA beats AlphaEarth at Camp, Creek and Dixie (CIs on the difference exclude 0), tie at Hermits Peak; Marshall has no within-perimeter signal (limitation); both products saturate between Moderate and High; AlphaEarth's unburned tiles move at Creek |
| 010 | Clay inference (amends 003): 64 px chip step (75% overlap), Hann-weighted blend of the inner 30 × 30 tokens, bf16, nodata = **any** spectral band 0, Zarr patch maps (80 m, 1,024-d, float16) in `gs://geo-embeddings-clay-usw1/clay_embeddings/` | **Accepted 2026-11-19** (`docs/decisions/010-clay-inference.md`, #25). 12 runs in 1.23 VM hours (~$0.90); no chip seams left; within-chip token similarity ≈ 0.6 (Clay v0: 0.999), so 80 m tokens carry local detail |
| 011 | Beyond-NDVI test: Q1 is r of cosine distance (and ‖d‖) with NDVI loss; Q2 compares ΔNDVI alone with ΔNDVI + embedding PCs (ΔNDVI bypasses the PCA) on shared tiles and the same folds; the gain gets a paired spatial block-bootstrap CI; under leave-one-fire-out, Δr is the transfer gain; medians over five fires and over the four large fires | **Accepted 2026-11-19** (`docs/decisions/011-beyond-ndvi-test.md`, #31). Within fire the embedding gains in 15/15 folds at every large fire; on a new fire no ranking gain in California (agrees with Kamran et al.), TESSERA +0.065 at Hermits Peak; joint-model LOFO R² is unstable (calibration across fires; RdNBR is the next test). **Update with Clay** (21 Nov, #69): Clay's transfer gain over Landsat ΔNDVI is above 0 at all four large fires; 015 traces it to Clay's input |
| 012 | Clay go/no-go at Camp: **go**. Clay v1.5 recipe A is the third headline product at all five fires; recipe B stays a Camp sensitivity result; #45's precondition is met | **Accepted 2026-11-19** (`docs/decisions/012-clay-go-no-go.md`, #26). Camp Clay r 0.931 [0.910, 0.948] (AlphaEarth 0.869, TESSERA 0.916); Creek 0.858, Dixie 0.846, Hermits Peak 0.752 (below both; cloud check in #69). Clay loses 0–3 tiles per fire to coverage |
| 013 | Extent metric rules: burned vs control from `tile_table()` (004); training-free AUC of cosine distance on shared tiles with 5.76 km block-bootstrap CIs and paired differences; harder test A = low-severity burned (headline harder test), B = partly burned (second row); ΔNDVI reference row; Clay cloud check reported, not filtered; trained AUC read from `block_cv.py` | **Accepted 2026-11-20** (`docs/decisions/013-extent-metric-rules.md`, #28). AlphaEarth leads on training-free extent (CIs on the difference exclude 0 at Camp, Creek, Hermits Peak; tie at Dixie) because TESSERA's and Clay's controls change more, partly real regrowth on older fires; test A widens the gaps (Hermits Peak 0.927 / 0.833 / 0.756); the other-fire rule matters only at Dixie; trained extent saturates |
| 014 | Held-out fires: seven criteria (extended MTBS, forest in a new region, no overlapping fire, 2017–2024, CONUS grid, ≥ ~50K acres, no confounding post-fire land use); Cameron Peak, Moose, Schneider Springs; train on the five, test once, no tuning, reported separately; Clay only where recipe A qualifies | **Accepted 2026-11-21** (`docs/decisions/014-held-out-fires.md`, #80, PR #81); evidence in `docs/research/2026-11-held-out-fires/`. **Results (23 Nov, #86, PR #97):** transfer result replicates; extent ranking replicates where shown; severity ranking does not (Moose: AlphaEarth leads both) |
| 015 | Same-scene S2 index control: ΔNBR (B8A, B12) and ΔNDVI from the exact recipe A scenes Clay embedded, clear pixels, 10 m frame lattice; 011's Q2 models with the baseline swapped, mean features, reduced shared set plus a Landsat reference run; the Clay claim stands if its LOFO Δr over S2 ΔNBR has a CI above 0 at ≥ 3 of 4 large fires | **Accepted 2026-11-21** (`docs/decisions/015-same-scene-s2-index-control.md`, #78, PR #87). **0 of 4:** Clay's edge over ΔNDVI comes from its input (SWIR in a date-matched scene), not the model; AlphaEarth and TESSERA also 0 of 4. S2 ΔNBR alone is near the ceiling in California (LOFO r ≈ 0.995), so Hermits Peak carries the claim |
| 016 | Event-timed Clay pair at Camp (amends 003): pre 1 Oct – 7 Nov 2018, post 26 Nov – 31 Dec 2018, clearest date under 003's mask (ties → nearer the event), stop-and-ask checks; `clay_event` scored against `clay` on the same tiles with 009/013 rules | **Accepted 2026-11-22** (`docs/decisions/016-event-timed-clay-pair.md`, #45, PR #91). 6 Nov → 31 Dec: r −0.145 vs summer 0.926; AUC 0.773 vs 0.949. A lower r measures what delayed mortality and season add, not a failure of the pair. 24% of inside tiles unscored, mostly high severity |
| 017 | Held-out evaluation (amends 014): one run, when Clay lands for all three fires or on 28 Nov; training tiles as in the five-fire runs, each held-out fire scored on its own shared set; each readout row (severity r and burned AUC vs AlphaEarth, Δr over Landsat ΔNDVI and S2 ΔNBR) read from its 95% CI as agrees / not shown / disagrees, no counts across fires | **Accepted 2026-11-23** (`docs/decisions/017-held-out-run-and-reading.md`, #86, PR #97). Run once on 23 Nov (triggered by #98); results in 014 → Results |

## Open questions

- Poster size? (Print deadline answered: 3 Dec.)
- Geoburst slide template or format rules? Parked until after 3 Dec.
- ~~GPU access for Clay~~ Answered: a Google Cloud GPU VM, paid by Eshan. Issue 2b should estimate hours and cost before launching and shut the VM down after each run.
