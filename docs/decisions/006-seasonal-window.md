# 006: Seasonal window and smoke mask for annual composites

**Status:** Accepted (2026-11-15)
**Date:** 2026-11-15 · **Issue:** #20

## Context

NDVI (#20) and the Clay inputs (#24) are composites built from many scenes per year, unlike AlphaEarth and TESSERA, which arrive as annual embeddings. The window, the statistic and the pixel mask decide what "the year" means for these products, and a change after the runs means re-running every export.

**MTBS scene dates.** MTBS dNBR compares one pre-fire and one post-fire Landsat scene. Their dates, taken from the raster filenames (`{event}_{pre}_{post}_dnbr.tif`):

| Fire | Ignition | MTBS pre scene | MTBS post scene | Our pair |
|---|---|---|---|---|
| Camp | 2018-11-08 | 2018-07-19 | 2019-07-22 | 2018 → 2019 |
| Creek | 2020-09-05 | 2020-08-27 | 2021-08-30 | 2019 → 2021 |
| Dixie | 2021-07-14 | 2020-07-08 | 2022-07-14 | 2020 → 2022 |
| Marshall | 2021-12-30 | 2019-03-10 | 2022-03-14 | 2020 → 2022 |
| Hermits Peak | 2022-04-06 | 2020-09-13 | 2023-09-06 | 2021 → 2023 |

Jun–Sep brackets MTBS's own scene season at Camp, Creek, Dixie and Hermits Peak. At those four fires MTBS used an *extended assessment*: same-season scenes about a year apart, so the post-fire scene includes delayed mortality. A Jun–Sep composite a year after the fire measures the same thing, with the same season before and after. Marshall is the exception: MTBS made an *initial assessment* from dormant-season March scenes (grassland and suburbs near Boulder).

**Smoke.** The QA_PIXEL cloud, shadow and snow bits do not flag smoke. Aug–Sep 2020 was an extreme smoke season in California and Colorado, and 2020 is the pre-fire year for Dixie and Marshall. Landsat C2 L2 records the aerosol retrieval in `SR_QA_AEROSOL`; bits 6–7 are the aerosol level (0 climatology, 1 low, 2 medium, 3 high), checked in the Earth Engine catalog for Landsat 8 and 9 on 2026-11-15.

Measured at Dixie 2020 (`python src/data/export_a480.py --smoke-report --fire dixie_fire --years 2020`, 52 scenes, 24,700 a480 tiles):

- Masking high aerosol removes **14.1%** of the cloud-clear observations (mean per pixel 8.66 → 7.43). No tile loses all its observations.
- The flagged scenes cluster in **mid-August to late September** (18 Aug – 26 Sep: 16 scenes with 13–100% of clear pixels flagged), plus 13–15 June (3 scenes, 44–100%).
- Tile NDVI changes little, because the median already rejects most smoky looks: median ΔNDVI +0.0001, 5th–95th percentile −0.006 to +0.009; 2.8% of tiles move by more than 0.02 and 1.3% by more than 0.05.

**The flag is not smoke-specific.** `SR_QA_AEROSOL` level 3 is also set where the aerosol retrieval fails over water and bright, bare ground, in every scene. Measured on the full a480 run (2026-11-15), split by tile group (`--smoke-report`, clean burned = `frac_in_perimeter == 1`, clean control as in 001):

| Fire-year | Group | Observations removed | Median tile ΔNDVI | Tiles with \|ΔNDVI\| > 0.02 | Tiles left with no observation |
|---|---|---|---|---|---|
| Dixie 2020 (pre-fire, smoke) | burned / control | 14.2% / 14.4% | +0.0002 / +0.0000 | 1.0% / 7.8% | 0 / 0 |
| Dixie 2022 (post-fire) | burned / control | 4.0% / 8.1% | +0.0002 / +0.0005 | 0.0% / 4.5% | 0 / 33 |
| Camp 2019 (post-fire) | burned / control | 1.5% / 4.0% | 0.0000 / 0.0000 | 0.0% / 0.8% | 0 / 0 |

Freshly burned ground is **not** systematically masked. The fully masked tiles are 43 Dixie controls (10 in 2021, 33 in 2022) and 2 Creek controls, all 600–1,950 m outside the perimeter around reservoirs (Lake Almanor at Dixie); their unmasked NDVI was 0.05–0.11, i.e. drawdown lakebed.

**Observation counts.** Landsat 9 data start in 2022, so the Jun–Sep window holds about twice as many scenes from 2022 on (Camp: 22–24 scenes a year in 2017–2021, 43–47 in 2022–2024; Dixie: 52–55 vs 102–110). Post-fire composites at Dixie, Marshall and Hermits Peak therefore rest on about twice the observations of their pre-fire composites.

## Decision

| Rule | Value |
|---|---|
| Window | **1 June – 30 September** of the calendar year, both days included (`filterDate(Jun 1, Oct 1)`) |
| Statistic | Per-pixel **median** of the clear observations |
| Cloud mask | QA_PIXEL bits 3 (cloud), 4 (cloud shadow) and 5 (snow) clear, as in the 500 m run (`export_ndvi.compute_landsat_ndvi`) |
| Smoke mask | Drop pixels whose `SR_QA_AEROSOL` aerosol level (bits 6–7) is **3 (high)**. Medium and low stay |
| Sensors | Landsat 8 and 9 together, Collection 2 Level 2 |
| Observation count | Record `ndvi_n_obs`: per tile, the mean over its pixels of the number of clear observations in the window (0 for pixels with none) |

The same window and median apply to the Clay composites (#24). Sentinel-2 has no `SR_QA_AEROSOL`, so #24 defines its own equivalent of the smoke mask (SCL does not flag smoke well; e.g. Cloud Score+, or the L2A aerosol optical thickness band) and records it in decision 003.

**Marshall** keeps the same window. Its MTBS labels compare March scenes, so a Jun–Sep composite sees the landscape in a different phenological state from the labels. That is a known limitation and a poster caveat, not a reason to give one fire its own window.

## Alternatives considered

- **Event-timed windows** (just before ignition vs just after containment). These answer a different question, rapid assessment rather than MTBS's extended assessment, and are tracked separately for Clay at Camp (#45).
- **Match MTBS scene dates per fire** (a window around each pre/post scene, or single scenes). Closest to the labels, but it gives each fire a different definition of "the year", leaves AlphaEarth and TESSERA (annual) unmatched anyway, and single scenes inherit their clouds and smoke.
- **Peak season only (Jul–Aug).** Fewer phenological differences, but half the scenes and more gaps, and August is the smokiest month in 2020.
- **No smoke mask.** Tile NDVI barely changes at Dixie 2020 thanks to the median, so the mask is cheap insurance rather than a large correction; but per-pixel composites with few clear looks (and the Clay composites, which embed the image, not just NDVI) are more exposed. Kept.
- **Also mask medium aerosol.** Medium is common in ordinary summer haze; masking it removes many more observations for little expected gain. Not tested.
- **Drop Landsat 9 so pre and post years have equal observation counts.** Throws away half the post-2022 data. Recording `ndvi_n_obs` makes the imbalance visible instead.
- **Mean instead of median.** The mean is pulled by residual cloud edges and smoke; the median is the usual composite and what the 500 m run used.

## Consequences

- NDVI on the a480 grid (#20) is exported with the smoke mask and with `ndvi_n_obs`; the 500 m NDVI used neither, and its window ended 29 Sep.
- #24 (Clay imagery) uses the same window and median and must define a Sentinel-2 smoke mask.
- Analyses that compare pre- and post-fire NDVI should report `ndvi_n_obs`, especially across 2021 → 2022, where Landsat 9 roughly doubles the count.
- Marshall's severity labels (March scenes) and our composites (Jun–Sep) describe different seasons; state this on the poster.
- The aerosol flag also removes water and bright lakebed: 45 control tiles near reservoirs (Dixie, Creek) have `n_pixels == 0` in some years and fall out under the coverage filter. Burned tiles are unaffected (table above).
