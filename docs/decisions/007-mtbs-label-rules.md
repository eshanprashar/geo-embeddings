# 007: MTBS label rules on the canonical grid: fill values, class 6 and `burned_frac`

**Status:** Accepted (2026-11-16)
**Date:** 2026-11-15 · **Issue:** #22 · **Builds on:** 001 (grid; MTBS labels in `data/interim/mtbs/{fire}_severity_a480.parquet`)

## Context

#22 computes per-tile MTBS labels on the a480 grid. Each tile is an exact 16 × 16 block of MTBS pixels (decision 001), so nothing is resampled. What is left to decide is which pixels count. The #19 handoff covered 0 (a valid dNBR) and RdNBR's declared nodata. Reading all 15 rasters (dNBR, RdNBR, dnbr6 × 5 fires) on 2026-11-15 found two more cases.

**1. −32768 in dNBR and RdNBR at every fire, mostly undeclared.** −32768 is the smallest int16 value and MTBS's fill code: no index could be computed there. RdNBR declares it as nodata at Dixie, Marshall and Hermits Peak. dNBR declares no nodata at any fire, and neither raster does at Camp and Creek. Read naively, one fill pixel among a tile's 256 pulls the tile's mean dNBR down by 128.

| Fire | dNBR fill pixels in the grid | Tiles with any | Tiles ≥ 10% fill | Of the tiles with any, outside the perimeter |
|---|---|---|---|---|
| Camp | 74 | 45 | 0 | 33 |
| Creek | 591 | 69 | 7 | 51 |
| Dixie | 17,828 | 309 | 133 | 247 |
| Marshall | 9 | 1 | 0 | 1 |
| Hermits Peak | 4 | 3 | 0 | 2 |

At Dixie, 13,457 of the 17,828 (75%) form one connected patch at 40.27°N, 121.19°W, where Lake Almanor is. That is inferred from coordinates and not checked against a water mask, but water is the usual reason MTBS leaves dNBR blank. The fill sits mostly outside the perimeter (median 666 m out), so it mostly affects controls. At Dixie the dNBR and RdNBR fill masks differ slightly (17,828 vs 16,616 pixels in the grid).

**2. dnbr6 class 6 (non-processing area: cloud, cloud shadow or missing data in the pre- or post-fire scene).** dNBR and RdNBR still have values at these pixels, computed through the cloud. Class 6 is marked only inside the perimeter, because MTBS classifies nothing outside it.

| Fire | Class-6 pixels | Tiles with any | ≥ 10% | ≥ 50% | All 256 | Median dNBR on class 6 | Median dNBR, other classified pixels in the same tiles |
|---|---|---|---|---|---|---|---|
| Camp | 2,738 | 47 | 30 | 8 | 0 | 62 | 177 |
| Creek | 5,360 | 64 | 46 | 17 | 1 | 56 | 226 |
| Dixie | 32,096 | 519 | 283 | 90 | 18 | 154 | 251 |
| Marshall | 98 | 8 | 1 | 0 | 0 | 160 | 67 |
| Hermits Peak | 3,142 | 47 | 25 | 10 | 0 | 226 | 145 |

The values under class 6 are biased in no consistent direction: lower than their surroundings at the California fires, higher at Hermits Peak and Marshall. They are not a measurement of either burn or no burn.

What keeping class 6 would change (measured against dropping it):

| Fire | Tiles whose `dnbr_mean` moves > 25 (max) | Tiles crossing `burned_frac >= 0.5` if class 6 counts as unburned |
|---|---|---|
| Camp | 15 (280) | 9 |
| Creek | 29 (151) | 17 |
| Dixie | 141 (297) | 73 |
| Marshall | 1 (32) | 0 |
| Hermits Peak | 14 (264) | 11 |

The effect is small overall (about 0.4% of Dixie's burned labels) but clustered: half of Dixie's class-6 pixels sit in five cloud patches, so a few spatial-CV blocks could be wrong while the totals look fine.

## Decision

### Rules at a glance

| Rule | Value | Used by |
|---|---|---|
| Fill | −32768 is missing in dNBR and RdNBR at every fire, whether or not the file declares it (`MTBS_FILL`) | #22 |
| Zero | 0 is a valid dNBR/RdNBR value (as in the #19 handoff) | #22 |
| Class 6 | Excluded from dNBR/RdNBR statistics and from `burned_frac` (`DNBR6_NON_PROCESSING`). Still reported in `frac_c6` and `n_class6` | #22, #28, #29 |
| Class 0 | Counted as `frac_c0` (unclassified; it covers everything outside the perimeter) | #22 |
| `burned_frac` | Pixels in classes 2–4 / (256 − class-6 pixels); **NaN when all 256 are class 6** (`DNBR6_BURNED_CLASSES`) | #28 |
| `n_valid` | dNBR pixels that are neither fill nor class 6; `n_valid_rdnbr` likewise for RdNBR | #28, #29 |
| `dnbr6_mode` | Most common class among 0–5; ties go to the higher class; null if all are class 6 | #29 |
| Coverage | The decision 001 filter applies to labels too: use a tile only if `n_valid >= 0.9 × 256` (231 pixels) | #28, #29 |

### Output (`data/interim/mtbs/{fire}_severity_a480.parquet`)

One row per grid tile, joined to the grid on `tile_id`: `fire_key, tile_id, in_raster, n_valid, n_valid_rdnbr, n_fill, n_class6, dnbr_mean, dnbr_median, rdnbr_mean, rdnbr_median, frac_c0 … frac_c6, dnbr6_mode, burned_frac`. `in_raster` is False for a tile whose block is not wholly inside the raster footprint; its labels are NaN. That count is 0 at all five fires, and every raster reaches at least 2,961 m beyond the perimeter's bounds. Code: `src/analysis/zonal_severity_a480.py`, which checks each block against a direct raster window and block totals against raster totals over the grid footprint.

## Alternatives considered

- **Trust only declared nodata** (what `zonal_severity.py` does, plus treating 0 as nodata when nothing is declared). Lost: it keeps −32768 as a value at every fire's dNBR and at Camp/Creek RdNBR. The 500 m pipeline survived only because it used the median.
- **Keep dNBR at class-6 pixels; exclude class 6 only from class-based labels.** Lost: MTBS flags these values as invalid, and they are biased (table above). It also gives the continuous and class labels different pixel sets within one tile.
- **`burned_frac` over all 256 pixels (class 6 counts as unburned).** Lost: a cloud-covered tile reads as unburned. Dixie's 18 fully clouded tiles get `burned_frac = 0` and look like unburned islands inside the perimeter. #28 plans to use `burned_frac` to drop exactly those islands from the burned group. Excluding class 6 follows the TESSERA paper's refined mask, which excludes it.
  > **Amendment (citation, 2026-11-25, #101):** the refined mask is Knezevic et al.'s (arXiv 2609.25731, Section 2.2), not the TESSERA paper's (Feng et al., arXiv 2506.20380). It treats classes 2–4 as burned and 0, 1 and 5 as unburned, and does not mention class 6, so excluding class 6 is this record's own rule, on the reasons above.
- **Drop the tiles affected by class 6 or fill entirely.** Lost: that throws away mostly valid tiles. `n_valid` plus the coverage filter does the same job with a threshold the analysis can change.

## Consequences

- **Lake tiles stop being perfect controls.** Water barely changes between years, so every product sees almost no change there. The coverage filter (`n_valid >= 231`) removes the tiles that are mostly lake: 132 outside-perimeter tiles at Dixie and 7 at Creek. #28 and #29 must apply it to the label file as well as to the products.
- **Cloud is flagged only inside the perimeter.** Clouded pixels outside it keep their dNBR. A stated limitation; outside the perimeter dNBR is only used to describe controls.
- **18 Dixie tiles and 1 Creek tile have `burned_frac = NaN`.** #28 should drop them, not fill them.
- **Not decided here, found while checking: Dixie's clean controls include other fires.** 367 of Dixie's 4,513 clean controls (`frac_in_perimeter == 0`, `dist_to_perimeter_m >= 480`) overlap other MTBS fires from 2020–2021: Sugar 2021 (139 tiles), Sheep 2020 (109), North Complex 2020 (90) and Hog 2020 (29). 420 Dixie controls have `dnbr_mean >= 200`, and 226 of those overlap these fires. Elsewhere such controls are rare (≤ 1.1%) and none overlap another fire. Embeddings would correctly see change there, and #28 would score it as a false positive. **#28 should exclude controls that overlap other MTBS fires in the pre-to-post window** (the perimeters are in `MTBS_PERIMETERS`), or report the result with and without them.
- The legacy `{fire}_severity.parquet` files are untouched. They follow the old rules and are not comparable tile by tile.
