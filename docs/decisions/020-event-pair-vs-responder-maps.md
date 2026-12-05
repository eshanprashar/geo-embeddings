# 020: Camp event-timed Clay pair against responders' maps (BAER SBS, RAVG): expectation and reading

**Status:** Accepted (2026-12-03)
**Date:** 2026-12-03 · **Issue:** #120 · **Amends:** 016

This record is written before any responder label has been compared with a cosine distance. Decision 016's Camp numbers and its post hoc by-cover table have been seen, so this test is descriptive and for the talk only (#35). It is not a held-out test. The labels have also been compared with each other, with no distances involved (`--labels-only`), before rows (d) and (e) were added.

## Context

016 scored Camp's event-timed Clay pair (6 Nov → 31 Dec 2018) against MTBS's **extended** assessment, which uses Landsat on 19 Jul 2018 and 22 Jul 2019. It failed:

| On 016's tiles (inside the perimeter, n = 2,016) | Summer pair | Event pair |
|---|---|---|
| Pearson r vs MTBS `dnbr_mean` | 0.926 | −0.145 [−0.385, 0.245] |
| Grass and open tiles (2018 NDVI < 0.4, n = 506) | −0.051 | −0.676 |
| Forest tiles (NDVI > 0.6, n = 1,029) | 0.948 | 0.672 |

016 itself says the failure partly measures label timing. Two assessments made by responders soon after the fire give labels whose timing is closer to the event pair:

| Label | Made by | Imagery and dates | Form | Role here |
|---|---|---|---|---|
| **BAER soil burn severity (SBS)** | BAER team: BARC (dNBR), thresholds adjusted after field checks | Sentinel-2, 20 m SWIR dNBR. The WERT report (Appendix E) states pre scene **10 Nov 2018**, post scene **18 Nov 2018**; these dates are **unverified** (below). Published 21 Nov 2018 | Image service: 20 m, EPSG:26910, classes 1 unburned / very low, 2 low, 3 moderate, 4 high | Main row; carries expectations (a)–(c) |
| **RAVG initial assessment, CBI** | USFS GTAC | Landsat 8, path 44 row 32: **7 Dec 2017 → 10 Dec 2018** (USGS WFS `pre_id` / `post_id`) | Per-fire bundle from the Burn Severity Portal: continuous CBI (0–3, from RdNBR), 30 m, EPSG:5070 on the MTBS lattice | Reported, not read |
| **RAVG initial assessment, dNBR** | USFS GTAC | The same pair | Same bundle: dNBR, the index MTBS uses | Rows (d)–(e): reported with a direction, not read |
| MTBS extended (existing, 007) | MTBS | Landsat, 19 Jul 2018 → 22 Jul 2019 | `dnbr_mean` per tile | Reference row |

RAVG and MTBS take their pre scene from the same season a year earlier, so their labels carry no autumn-to-winter season shift. The event pair's pre image is 6 Nov 2018, so it does carry that shift (016's controls move 3.5 times as much as the summer pair's). RAVG's dNBR and MTBS's dNBR are the same index from the same sensor; only their dates differ. Comparing them is the most direct check of label timing.

**SBS scene dates (checked 3 Dec 2026).**
- **Source.** The WERT report (UC ANR 304942, Appendix E) says: "pre-fire image Sentinel 2 acquired on 11/10/2018 and post-fire image acquired on 11/18/2018".
- **Other sources have no dates.** The image service's item metadata, the national ISO metadata, Data Basin's FGDC record and the USGS burn-severity WFS were all checked. None gives scene dates or scene IDs.
- **Neither stated date checks out.**
  - The Earth Search Sentinel-2 L1C catalogue has no acquisition over the fire on either date. It lists 9 Nov (tile 10TEK only), 11, 14 (10TEK only), 16 and 19 Nov.
  - 10 Nov is two days after ignition, so it cannot be a pre-fire image.
- **How they are recorded.** As stated, marked unverified. The post scene is most likely 16 Nov, the clear acquisition before 18 Nov. The pre scene is unknown.
- **Effect on (a).** None. It needs only a post scene within two weeks of ignition, and publication on 21 Nov bounds it.

**RAVG source.**
- **Downloaded by hand.** The per-fire bundle (`ravg_ca3982012144020181108_10008952_20171207_20181210`) was downloaded from the Burn Severity Portal on 3 Dec 2026. It is in `data/raw/responders/camp_fire/ravg_bundle/`.
- **Why it replaces the national class mosaic.** The mosaic was used before the bundle was available. Its CBI-4 classes agree with the bundle's own classes on only 79% of pixels inside the fire. The bundle's classes in turn agree with thresholds of its continuous CBI on only 75% of pixels: they are generalised maps.
- **What is used.** The continuous CBI carries the RAVG row. The bundle's classes are used only to define burned tiles for extent.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Pairs | `clay_event` (2018-11-06 → 2018-12-31) and `clay` recipe A (2018-07-24 → 2019-07-24), as in 016. Never a distance between their embeddings |
| Labels on the grid (001) | Pixel centres transformed into EPSG:5070 and assigned centre-in (`ix = floor((x − 15)/480)`). **SBS:** valid = classes 1–4 (nodata 15 and 0 excluded); expected 576 pixels per tile; per tile: mean class, share of classes 3–4 (moderate + high), share of classes 2–4 (burned). **RAVG:** valid = CBI not −32768; on the MTBS lattice, so a tile is exactly 16 × 16 pixels and 256 are expected; per tile: mean CBI, mean dNBR (dNBR's own nodata tag, 0, is wrong and ignored; −32768 excluded), and shares of classes 2–4 and 3–4 from the bundle's CBI-4 layer over all valid pixels (outside RAVG's perimeter counts as not burned). Files: `data/processed/responders/camp_fire_{sbs,ravg}_a480.parquet`, one row per grid tile. One tile per label checked by hand against a raster window |
| Label coverage | `n_pixels >= 0.9 ×` expected: SBS ≥ 519 of 576; RAVG CBI and dNBR each ≥ 231 of 256; MTBS `n_valid >= 231` (007) |
| Severity tile set | 016's scored tiles (Camp's headline shared tiles that `clay_event` also covers), `inside_perimeter`, with **every label covered**. One set for every label and pair, so every difference is paired |
| Severity measure | **Spearman ρ (main)**, because SBS is an ordinal class and the labels' scales differ. Pearson r beside it. Label value = tile mean class (SBS), mean CBI (RAVG), mean dNBR (RAVG dNBR), `dnbr_mean` (MTBS) |
| Extent | Training-free AUC of cosine distance, burned vs control. Burned is defined per label: share of classes 2–4 ≥ 0.5 (SBS; RAVG from its CBI-4 layer), 013's `burned_frac >= 0.5` (MTBS). No separate extent row for RAVG dNBR. Controls are 013's clean controls on 016's scored tiles for every label |
| By cover | 016's classes from summer 2018 Landsat NDVI: < 0.4 grass and open, 0.4–0.6 mixed, > 0.6 forest. Severity on the same tile set within each class |
| Intervals | 95% spatial block bootstrap, 5.76 km blocks, 2,000 resamples, seed 29 (009). One set of resampled blocks per tile set, shared by every label and both pairs, so event − summer and label − label differences are paired. No interval below 10 blocks; no measure below 10 tiles (013) |
| Cloud | Reported as in 016: the same rows without tiles whose event `clear_frac` < 0.9, beside the main rows; not read |

### Expectation (read on Spearman ρ, severity tile set)

| | Comparison | Expected direction |
|---|---|---|
| (a) | Event pair: ρ(SBS) − ρ(MTBS) | above 0 |
| (b) | Summer pair: ρ(MTBS) − ρ(SBS) | at least 0 (no loss) |
| (c) | Event pair: ρ(SBS) on grass and open tiles | above 0 (it was −0.676 Pearson against MTBS) |

Why each direction is expected:
- (a) SBS's post scene falls within two weeks of ignition, so the label and the event pair see the same immediate damage.
- (b) The summer pair and MTBS share a season and include delayed mortality, which SBS cannot see.
- (c) Grass burned in November is bare in SBS's post scene but had regrown by MTBS's July 2019 scene.

### Reported with a direction, not read

| | Comparison | Direction stated |
|---|---|---|
| (d) | Event pair: ρ(RAVG dNBR) − ρ(MTBS) | above 0 |
| (e) | Event pair: ρ(RAVG dNBR) on grass and open tiles | above 0 |

These are (a) and (c) with RAVG's dNBR in place of SBS. They are the cleaner test of timing, because the index and sensor are MTBS's. They are not read, for two reasons:
- they were added after the labels had been compared with each other: on grass, RAVG's median dNBR is 157 against MTBS's 5;
- the issue's expectation is about SBS.

### Reading a row (017's words)

| Expected | Agrees | Not shown | Disagrees |
|---|---|---|---|
| Above 0 ((a), (c)) | CI above 0 | CI spans 0 | CI below 0 |
| At least 0 ((b)) | CI not below 0 (spans 0 or above 0) | – | CI below 0 |

Each row is read from its own 95% block-bootstrap CI, with no margin and no count across rows. The following are reported in full and not read: Pearson rows, the RAVG CBI rows, rows (d)–(e), and the extent and cloud rows. Where Pearson would read differently from Spearman, the table says so.

### Output

`python src/analysis/clay_event_responders.py` writes `results/clay_event_responders/`:
- `table.md`: rows = label (with its scene dates), columns = event pair, summer pair, event − summer; n per cell;
- `severity.csv`, `extent.csv`, `readout.csv` (rows (a)–(e), with a `read` flag);
- `label_agreement.csv`: ρ between the four labels on the same tiles, with no distances involved;
- `counts.csv`.

The script refuses to score until this record is Accepted, the same guard `scale_240.py` uses for 018. Downloading the labels and putting them on the grid involve no distance and may run before acceptance.

## Alternatives considered

- **Pearson as the main measure** (016's headline). Lost: SBS is a 4-class ordinal label, so a tile's mean class is not an interval scale. Pearson is reported beside Spearman.
- **RAVG's CBI-4 classes (national mosaic or bundle) as the RAVG value.** Lost: both are generalised class maps (above), and they differ from each other on 21% of pixels. Continuous CBI is the assessment's own value.
- **Read rows (d)–(e).** Lost: they were added after the label-only comparison was seen, and the issue's expectation is about SBS. They are reported with their direction stated, so the talk can show them as supporting evidence and not as the test.
- **Burned for extent from MTBS for every label.** Lost: then the AUC rows would not test the responder labels at all. Controls stay 013's, because the responder maps do not extend outside the fire.
- **Each label on its own covered tiles.** Lost: then label − label differences would partly reflect different ground (009's reason for shared tiles).
- **Re-tune 016's cover classes for this test.** Lost: the classes were chosen post hoc in 016, and changing them now that the result is known would fit them to it. They are kept as they are.

## Consequences

- 016's results, the poster numbers and `results_table.py` do not change. The output is a talk panel.
- If (a) and (c) agree, the talk can say that the event pair's failure in 016 was mostly a failure of label timing. If they do not, label timing does not explain the failure, and season shift (grass green-up, low sun) remains the leading explanation. Rows (d)–(e) are shown beside them as the same question asked with MTBS's own index.
- SBS is a *soil* burn severity map. A BAER team may class burned grass as low regardless of how much the surface changed, so (c) can fail for a reason that has nothing to do with the embeddings. The readout states this beside row (c).
- SBS's scene dates stay unverified. The talk says "Sentinel-2, mid-November 2018".
- New code: `src/data/responders.py` (SBS export, RAVG bundle, gridding, one-tile check) and `src/analysis/clay_event_responders.py` (reuses `clay_event_camp` and the `severity_a480` bootstrap).
