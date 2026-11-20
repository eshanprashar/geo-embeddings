# 012: Clay go/no-go at Camp: go

**Status:** Accepted (2026-11-19)
**Date:** 2026-11-19 · **Issue:** #26 (epic #23) · **Builds on:** 003 (recipe), 009 (severity metric rules), 010 (inference)

## Context

The plan puts a **Clay go/no-go checkpoint on 24 Nov**: before Clay's full runs and the analysis crunch, check on one fire that Clay change tracks the burn. The rule is in the body of #23 (opened 15 Nov, before any Clay output existed): *"Camp Clay cosine distance (2018→2019) vs MTBS dNBR on the grid. Go if the burn scar is clearly visible and r is in a plausible range; no-go means the poster reports Clay as a Camp-only preliminary result and the remaining fires are dropped."* It applies to the chosen recipe (A, decision 003). It is scored with decision 009's rules so Clay is measured exactly like AlphaEarth and TESSERA. "Plausible range" was not given a number. It is read here as: r clearly above 0, with a block-bootstrap interval in the range the two products already on the grid reach at Camp.

Measured on 2026-11-19 (`python src/analysis/severity_a480.py`, `python src/analysis/check_a480.py`; posted on #23):

- **Map** (`assets/clay_go_no_go_camp_fire.png`): Clay A's per-tile cosine distance shows the Camp scar and follows the dNBR pattern inside the perimeter, as AlphaEarth and TESSERA do. Unburned ground in the ring stays near 0.
- **Severity tracking** (inside the perimeter, shared tiles, n = 2,641, 33 blocks; Pearson r vs `dnbr_mean`, 95% spatial block bootstrap):

  | Product | Pearson r [95% CI] | Spearman | r − r(AlphaEarth) [95% CI] | Median distance, clean burned / clean control |
  |---|---|---|---|---|
  | AlphaEarth | 0.869 [0.833, 0.898] | 0.887 | | 0.145 / 0.020 |
  | TESSERA v1.1 | 0.916 [0.892, 0.936] | 0.921 | +0.047 [+0.018, +0.076] | 0.173 / 0.032 |
  | **Clay A** | **0.931 [0.910, 0.948]** | 0.946 | **+0.062 [+0.033, +0.094]** | **0.202 / 0.012** |

  Clay covers every Camp tile, so adding it leaves the shared set and 009's AlphaEarth and TESSERA values unchanged. Clean burned = `frac_in_perimeter == 1` (n = 2,338); clean control n = 969.
- **Class separability** (`dnbr6_mode`, neighbouring-class AUC, AlphaEarth / TESSERA / Clay): Moderate vs High 0.756 / 0.840 / 0.886 (dNBR reference 0.930). At Camp, Clay saturates least at high severity.
- **Recipe B (sensitivity, does not change the recipe; 003):** 0.933 [0.912, 0.948]; B − A = +0.001 [−0.001, +0.004]. Medians 0.203 / 0.006.
- **Within-chip similarity** (#25, on #23): ≈ 0.6 for a typical patch pair, so 80 m tokens carry local detail. The "mostly 2.56 km chip context" caveat does not apply.
- **Inputs:** Camp A has no cloud in the ring (`clear_frac` = 1 on every tile). 3 tiles fall below 33 of 36 patches in 2018, all because of nodata patches. The decision 005 one-tile check matches numpy exactly.

## Decision

**Go.** Both parts of the criterion hold. The scar is clearly visible, and r = 0.931 [0.910, 0.948] is above AlphaEarth and level with TESSERA (Clay − TESSERA ≈ +0.015; that difference was not bootstrapped).

| Rule | Value | Used by |
|---|---|---|
| Clay in the benchmark | Clay v1.5 is the third headline product (`clay`, recipe A) at all five fires, scored with the same rules as AlphaEarth and TESSERA | #27, #28, #29, #30, #31, #32, #34 |
| Recipe B | Stays a Camp-only sensitivity result (`clay_b`), never a headline product | #29, #34 |
| #45 (event-timed Camp pair, Should) | Its precondition (a go on 24 Nov) is met; it runs in the 25–29 Nov block only if time allows | #45 |

The go was posted on #23 on 19 Nov, ahead of the 24 Nov checkpoint. The decision rests on Camp alone, as the checkpoint was defined. The other four fires were aggregated after the Camp result was posted. Their numbers (below) are reported for the analysis issues and do not reopen it.

## Alternatives considered

- **No-go: Clay as a Camp-only preliminary result, the other four fires dropped** (#23's no-go outcome). Would apply if the scar were not visible, or r were near 0 or far below the other two. Neither holds.
- **Go with recipe B instead of A.** Not needed. A meets the criterion, B tracks severity the same (difference +0.001), and 003's rule chose A from data availability alone. Switching after seeing results would break that pre-registration.
- **Delay the call until all five fires are scored.** The checkpoint exists to decide early on one clean fire. Waiting adds nothing to the go/no-go question, and the other fires' results belong to the analysis issues.

## Consequences

- Analysis issues include `clay` in every headline comparison. Re-run `severity_a480.py` and `block_cv.py --product clay` once `data/processed/clay/` exists, which it now does (#26).
- **Other fires** (for #27/#29, not part of this decision): headline Clay r is Creek 0.858 [0.833, 0.883], Dixie 0.846 [0.825, 0.868], Hermits Peak 0.752 [0.708, 0.793] and Marshall −0.066 (no CI). Hermits Peak is below AlphaEarth (−0.064 [−0.096, −0.035]) and TESSERA. Clay is not the best product everywhere, so the poster should not generalise from Camp.
- Clay QA to carry into the analysis: cloud in the ring at Hermits Peak 2021 (63 tiles with `clear_frac` < 0.9) and Dixie 2022 (26 tiles). Decision 003 leaves filtering to the analysis.
- Clay's std/min/max come from ~36 patches per tile and are noisier than the 10 m products' (005). Report this next to any use of them.
- The poster can state the go/no-go as pre-registered: criterion set on #23 before results, checked on Camp, all fires reported.
