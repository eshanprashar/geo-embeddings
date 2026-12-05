# Decision records

One file per decision that shapes results or is costly to reverse: `NNN-short-title.md`, numbered in order. Proposed decisions are listed in the active plan (`docs/plans/`); a record is written when the decision is made, usually inside the issue that makes it.

Records are not edited after they are accepted. A later decision that overturns one gets a new record with `Supersedes: NNN`, and the old record's status becomes `Superseded by NNN`. A decision that only adds to one gets a new record with `Amends: NNN`. The old record stays in force and gets one-line `Amended by NNN` pointers (in its header and the amended section), and nothing else in it changes. A wrong citation in an accepted record is corrected by a one-line dated `Amendment (citation, YYYY-MM-DD, #N)` note under the sentence, and the sentence itself stays.

## Index

Keep this table current: add a row when a record is written, and update the status when it changes. Sessions read this to see what is settled.

| # | Decision | Status | Issue | Downstream handoff |
|---|---|---|---|---|
| [001](001-canonical-grid.md) | Canonical 480 m grid on the MTBS lattice, 2 km ring, output contract (amended by 005) | Accepted 2026-11-15 | #19 | #20, #21, #22, #26, #28, #29, #30 |
| [002](002-fire-year-condition.md) | Fire-year condition: E−1→E0 and E0→E+1 pairs for AlphaEarth and TESSERA as a sensitivity result; primary pairs stay the headline; cross-pair tile set and union control window for paired differences; expectation and verdict rule fixed before running | Accepted 2026-11-21 | #32 | #34 |
| [003](003-clay-input.md) | Clay input: Sentinel-2 date-matched scene (A) for every fire if it qualifies for all 10 fire-years, else Jun–Sep median (B); outcome A; Camp runs both; S2 cloud + smoke mask; model inputs, chip lattice, nodata patch rule | Accepted 2026-11-18 | #24 | #25, #26 |
| [004](004-change-readouts.md) | Difference vector → PCA → linear model; LOFO headline, block CV b = 12 tiles (5.76 km), k = all headline (k = 10 reported), r beside R² under LOFO, mean-only default, other-fire control rule | Accepted 2026-11-19 | #30 | #28, #29, #31, #32 |
| [005](005-tile-pooling-stats.md) | Tile pooling stores per-dimension std, min and max alongside the mean (amends 001) | Accepted 2026-11-15 | #38 | #20, #21, #26 |
| [006](006-seasonal-window.md) | Jun 1 – Sep 30 median composites, high-aerosol (smoke) mask, `ndvi_n_obs` | Accepted 2026-11-15 | #20 | #24 |
| [007](007-mtbs-label-rules.md) | MTBS labels on the grid: −32768 is fill at every fire, class 6 excluded from dNBR stats and `burned_frac`, label schema | Accepted 2026-11-16 | #22 | #28, #29 |
| [008](008-tessera-dataset.md) | TESSERA dataset: v1.1 "dclimate" streamed from the Zarr store; v1.0 kept for primary pairs as a comparison | Accepted 2026-11-19 | #21 | #28, #29, #30, #31, #32 |
| [009](009-severity-metric-rules.md) | Severity metrics: `dnbr_mean` inside the perimeter, shared tile set (own tiles as a check), 5.76 km spatial block bootstrap CIs, same blocks as #30 (none below 10 blocks), neighbouring-class AUC | Accepted 2026-11-19 | #29 | #30, #31, #32 |
| [010](010-clay-inference.md) | Clay inference: 64 px chip step (75% overlap), Hann-weighted blend, bf16, any band = 0 is nodata, Zarr patch maps in the bucket (amends 003) | Accepted 2026-11-19 | #25 | #26 |
| [011](011-beyond-ndvi-test.md) | Beyond-NDVI test: Q1 r of cosine distance / ‖d‖ with NDVI loss; Q2 ΔNDVI alone vs ΔNDVI + embedding PCs (ΔNDVI bypasses the PCA) on shared tiles and the same folds, gain with paired block-bootstrap CIs; LOFO Δr is the transfer gain | Accepted 2026-11-19 | #31 | #32, #34 |
| [012](012-clay-go-no-go.md) | Clay go/no-go at Camp: go (r = 0.931 [0.910, 0.948], scar visible); Clay is the third headline product at all five fires, recipe B stays Camp sensitivity, #45 unblocked | Accepted 2026-11-19 | #26 | #27, #28, #29, #30, #31, #32, #34, #45 |
| [013](013-extent-metric-rules.md) | Extent metrics: burned vs control from `tile_table()`, training-free cosine-distance AUC on shared tiles with 5.76 km block-bootstrap CIs; harder test A = low-severity burned (headline), B = partly burned (second row); ΔNDVI reference; trained AUC read from block_cv | Accepted 2026-11-20 | #28 | #34 |
| [014](014-held-out-fires.md) | Held-out fires: seven selection criteria; Cameron Peak (CO 2020), Moose (ID 2022), Schneider Springs (WA 2021); train on the five, test once, no tuning, reported separately; drop rule by data availability (26 Nov) (amended by 017, 021) | Accepted 2026-11-21 | #80 | held-out stage issues, #34 |
| [015](015-same-scene-s2-index-control.md) | Same-scene S2 index control: ΔNBR (B8A, B12) and ΔNDVI from the exact recipe A scenes, clear pixels, 10 m frame lattice, centre-in mean; 011's models with baseline A swapped, mean features, reduced shared set with a Landsat reference run; Clay claim stands if its LOFO Δr over S2 ΔNBR has a CI above 0 at ≥ 3 of 4 large fires | Accepted 2026-11-21 | #78 | #34 |
| [016](016-event-timed-clay-pair.md) | Event-timed Clay pair at Camp (amends 003; amended by 020): pre 1 Oct – 7 Nov 2018, post 26 Nov – 31 Dec 2018, clearest date under 003's mask (ties → nearer the event), stop-and-ask checks; product `clay_event` scored against `clay` with 009/013 rules on the same tiles | Accepted 2026-11-22 | #45 | #34 |
| [017](017-held-out-run-and-reading.md) | Held-out evaluation (amends 014): one run when Clay lands or at the 28 Nov cut-off; training tiles as the five-fire runs, test on the held-out shared set; readout from the training-free r / AUC differences and trained Δr, each read as agrees / not shown / disagrees from its 95% block-bootstrap CI | Accepted 2026-11-23 | #86 | #34 |
| [018](018-scale-240-comparison.md) | 240 m scale comparison: 2 × 2 children of the 480 m grid; 90% coverage at 240 m (Clay: of each tile's own 7–10 patches); 480 m poster shared set vs its 240 m children; the same 5.76 km blocks and one paired bootstrap for both levels; readout = change in product − AlphaEarth from 480 to 240 m, read as agrees / not shown / disagrees (017's rule); Tier 2 LOFO descriptive | Accepted 2026-11-26 | #104 | #34 |
| [019](019-stress-test-fires.md) | Stress-test fires Woolsey (CA 2018) and Shovel Creek (ID 2021): Marshall extent claim pre-registered; AUC(product) − AUC(Landsat ΔNDVI) > 0 per fire for AlphaEarth, TESSERA, Clay A, read by 017's rule on the headline test; ΔNDVI-AUC bands (≤ 0.60 Marshall-like, ≤ 0.90 partial, > 0.90 did not test); water rule; Woolsey label-date ΔNDVI reference; Clay targets 15 Jul / 28 Aug; training-free, run once, talk only (amended by 021) | Accepted 2026-12-02 | #111 | #112, #113, #114 |
| [020](020-event-pair-vs-responder-maps.md) | Camp event-timed Clay pair vs responders' maps (amends 016): BAER SBS (main), RAVG CBI and RAVG dNBR (per-fire bundle) on the a480 grid by centre-in; Spearman ρ on 016's tiles with every label; expectation (a) event ρ(SBS) − ρ(MTBS) > 0, (b) summer ρ(MTBS) − ρ(SBS) ≥ 0, (c) event ρ(SBS) on grass > 0, read by 017's rule; (d)–(e) RAVG dNBR reported, not read; talk only | Accepted 2026-12-03 | #120 | #35 |
| [021](021-fire-year-new-fires.md) | Fire-year (E0) pairs on the held-out and stress fires (amends 014 rule 3 and 019 for this run): AlphaEarth + TESSERA v1.1, 002's cross-pair set; expectations (a) E0 as "post" costs TESSERA, (b) at ≤ 50% after ignition E0 as "pre" costs less than as "post", (c) at mid-season fires TESSERA pays more than AlphaEarth; 017's reading at the held-out fires, one-way at the stress fires (label timing); run once after #113, talk only; addendum (after the run): bucket medians, Spearman ρ (amended by 023: poster fire by fire) | Accepted 2026-12-03 | #123 | – |
| [022](022-camp-recovery-teaser.md) | Camp recovery teaser: 2018 baseline, cosine distance (AlphaEarth, TESSERA v1.1) and NDVI loss 2019–2024 on one fixed tile set; `dnbr6_mode` classes vs 013's clean controls (other-fire window 2018–2024); reburned tiles excluded; median with paired 5.76 km block bootstrap; burned − control and remaining share; NLCD 2016 developed ≥ 0.25 shown with and without; descriptive, no product ranking | Accepted 2026-12-04 | #102 | #34, #35 |
| [023](023-seven-fire-medians.md) | Seven-fire medians (amends 014 rules 3–4, 019, 021): median over the 7 extended-assessment forest fires (4 large + 3 held out) for training-free metrics only (severity r and ρ, extent AUC burned and test A, per product, ΔNDVI rows), beside the unchanged 4-fire medians; no medians of trained metrics, Δr or product − AlphaEarth; training-free ΔNDVI severity r on the held-out fires (shared ∩ NDVI tiles; five fires = 011 Q1), run once; stress and 021 results on the poster fire by fire, never pooled | Accepted 2026-12-04 | #124 | #34, #35 |

## Handoff to downstream issues

When a decision is accepted, add a `## Handoff from #N` section to the **body** of every issue that depends on it. `gh issue view` does not show comments by default, so a comment alone can be missed. The section should list only the rules that issue needs, each pointing back to the record, and the issue should list the record under "Read first".

## Template

```markdown
# NNN: Title

**Status:** Proposed | Accepted | Superseded by NNN
**Date:** YYYY-MM-DD · **Issue:** #N · (optional) **Supersedes:** / **Amends:** NNN

## Context
What forces the decision; what we measured.

## Decision
What we will do, stated so someone can implement it.

## Alternatives considered
Each option and why it lost.

## Consequences
What changes downstream, what gets harder, what to watch for.
```
