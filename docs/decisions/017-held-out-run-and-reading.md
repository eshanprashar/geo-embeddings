# 017: Held-out evaluation: one run, tile sets, and how agreement is read

**Status:** Accepted (2026-11-23)
**Date:** 2026-11-23 · **Issue:** #86 · **Amends:** 014

These rules are fixed before any held-out number exists. The only held-out data read so far is coverage and label counts from the dry run (below), which compares no feature with a label.

## Context

Decision 014 says how the three held-out fires are evaluated: train on the five, test once, and report each fire as a replication. It leaves three things open.

1. **When to run.** Issue #86 says to "run on each product as it arrives". On 23 Nov the held-out fires have:

   | Fire | AlphaEarth | NDVI | TESSERA | Clay (#85) | S2 ΔNBR, `s2a` (#85) |
   |---|---|---|---|---|---|
   | Cameron Peak | yes | yes (2–3 clear obs. per pixel) | yes | no | no |
   | Moose | yes | yes | yes | no | no |
   | Schneider Springs | yes | yes | yes | no | no |

   Clay and `s2a` arrived with #85 (PR #98, merged 23 Nov), which triggered the run.

   009's headline tile set is the **shared** set: tiles that every headline product covers. When Clay arrives, the shared set shrinks wherever Clay misses tiles, so a run now followed by a rerun with Clay would change the AlphaEarth and TESSERA numbers after they had been seen. 014 rule 3 forbids changing a tile filter once a held-out number has been seen.
2. **Tile sets for the trained models.** 014 says "trained on the five" but not on which tiles, or which tiles each held-out fire is scored on.
3. **How agreement is read.** 014 rule 6 says to say, for each fire, whether it agrees with the five-fire results on (a) the severity ranking, (b) the extent ranking, and (c) the sign of Δr, with no new thresholds. It does not say how a difference with a confidence interval counts as agreeing.

The code (`src/analysis/held_out.py`, #86) was written and checked before any held-out run. `--check` trains on four of the five fires, tests on Camp, and reproduces the saved five-fire results: training-free r and AUC, the LOFO R², r and AUC of 004, and the LOFO Δr of 011. All 34 numbers match to 1e-6.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| One run | The held-out run happens **once**: when #85 delivers Clay for all three fires, or at 014's 28 Nov product cut-off, whichever comes first. A product missing then is "not available" for that fire (014 rule 5). There is no partial run before it |
| Allowed before the run | The five-fire self-check and a full rehearsal on Camp (`held_out.py --check`). A dry run on the held-out inputs (`--dry-run`): coverage, extent-group and severity-class counts only, no feature compared with a label, nothing written |
| Rerun | Only to fix a bug (014 rule 3), with `--rerun-reason`, recorded as a comment on #86. Otherwise the script refuses to overwrite `results/held_out/headline.md`. Every run is logged in `run_log.csv` |
| S2 ΔNBR baseline | Reported where `s2a` exists for the held-out fire by the run; otherwise "not available" (#78 handoff) |
| Training tiles | The same tiles as the five-fire runs. 004: each product's own tiles at the five. 011: the five-fire shared set (NDVI plus every embedding product that has files at all five). 015: that set reduced to `s2a` coverage. Tiles on the held-out fire's grid are dropped from training, as in LOFO |
| Test tiles | The held-out fire's own shared set. Training-free and trained (004): every headline product available at that fire (009). Beyond NDVI: NDVI plus those products, plus `s2a` for the S2 ΔNBR baseline (011, 015). Own tiles are a check. ΔNDVI rows use the shared tiles that NDVI also covers (013) |
| Readout sources | The same measures that carry the five-fire result. (a) Training-free Pearson r, product − AlphaEarth, `dnbr_mean` inside the perimeter, shared tiles (009). (b) Training-free AUC, product − AlphaEarth, burned vs control, shared tiles (013). (c) Trained Δr = r(B) − r(A) at k = all, per baseline (011, 015). Each has its 95% spatial block-bootstrap CI (5.76 km blocks, 2,000 resamples, seed 29) |
| Reading | Per fire and row, from that CI: **agrees**, **not shown** or **disagrees** (table below). Not a count across fires, and no margin beyond the CI |
| No CI | Fewer than 10 blocks: the sign only, marked "no CI" (009). Not expected at these fires |

### Reading a row

| Five-fire direction | Agrees | Not shown | Disagrees |
|---|---|---|---|
| Above 0 | CI above 0 | CI spans 0 | CI below 0 |
| Below 0 | CI below 0 | CI spans 0 | CI above 0 |
| No gain | CI not above 0 (spans 0 or below 0) | – | CI above 0 |

"No gain" matches how the five-fire result was stated: AlphaEarth and TESSERA "show no gain" over ΔNDVI whether their Δr CI spanned 0 or lay below it.

### Expected direction of each row

These are taken from the five-fire results on the four large fires; 009 keeps Marshall (4 blocks) out. The five-fire record column applies this reading rule to those fires.

| Row | Comparison | Product | Expected | Five-fire record (4 large fires) |
|---|---|---|---|---|
| (a) | severity r − AlphaEarth | TESSERA | above 0 | agrees at 3 of 4 (Camp, Creek, Dixie; Hermits Peak not shown) |
| (a) | severity r − AlphaEarth | Clay | above 0 | agrees at 2 of 4 (Camp, Creek; Dixie not shown; Hermits Peak below 0) |
| (b) | burned AUC − AlphaEarth | TESSERA | below 0 | agrees at 3 of 4 (Camp, Creek, Hermits Peak; Dixie not shown) |
| (b) | burned AUC − AlphaEarth | Clay | below 0 | agrees at 3 of 4 (Camp, Creek, Hermits Peak; Dixie not shown, upper bound +0.0002) |
| (c) | Δr over Landsat ΔNDVI | AlphaEarth | no gain | agrees at 4 of 4 |
| (c) | Δr over Landsat ΔNDVI | TESSERA | no gain | agrees at 3 of 4 (Hermits Peak +0.065, CI above 0) |
| (c) | Δr over Landsat ΔNDVI | Clay | above 0 | agrees at 4 of 4 |
| (c) | Δr over S2 ΔNBR | AlphaEarth, TESSERA, Clay | no gain | agrees at 4 of 4 each |

The expected direction is the one 014 rule 6 names for (a) and (b). For (c) it is the five-fire majority: TESSERA's single gain (Hermits Peak) does not make "gain" its expected sign.

### Reported beside the readout, not read

Trained R², r and AUC with paired differences, k = 10, Spearman r, harder test A, own-tile checks, and the per-class counts (#84). They are reported in full but carry no reading.

## Alternatives considered

- **Run AlphaEarth and TESSERA now, rerun when Clay lands** (what "run on each product as it arrives" implies). This lost because the rerun would change the shared tile set, and so the AlphaEarth and TESSERA numbers, after they had been seen (014 rule 3).
- **Freeze the AlphaEarth + TESSERA shared set now and score Clay on its own tiles later.** This lost because Clay's rows would not be paired with AlphaEarth on the same tiles, which departs from 009, and readouts (a) and (b) are paired differences.
- **Read the sign of the point estimate only.** This lost because it ignores the CI. The five-fire results were stated with CIs, so a held-out fire would be judged by a looser rule than the fires it is compared with.
- **A margin, e.g. |Δ| > 0.02, or "agrees at ≥ 2 of 3 fires".** These lost because 014 rule 6 allows no new thresholds. Each fire is reported on its own.
- **Read the trained ranking for (a) and (b).** This lost because the five-fire rankings that 014 names (009, 012, 013) are training-free. Trained differences are reported beside them.
- **TESSERA over ΔNDVI expected "gain"** (its Hermits Peak result). This lost because that is 1 of 4 large fires.

## Consequences

- Held-out numbers appear by 28 Nov at the latest, two days before results freeze on 30 Nov (014). If #85 is late, every Clay row and the S2 ΔNBR rows read "not available", and the run still happens on 28 Nov.
- The readout has 10 rows per fire. Every reading is reported, including "disagrees" and "not shown" (014 rule 4).
- Cameron Peak's ΔNDVI rests on 2–3 clear Landsat observations per pixel (#83), so its Δr over Landsat ΔNDVI is an upper bound. That row is read like the others, and the caveat is printed beside it.
- A bug found after the run allows one rerun, recorded on #86. Any other change to these rules needs a new record.
