# 020: Camp event-timed Clay pair against responders' maps (BAER SBS, RAVG): expectation and reading

**Status:** Proposed
**Date:** 2026-12-03 · **Issue:** #120 · **Amends:** 016

This record is written before any responder label has been compared with a cosine distance. Decision 016's Camp numbers and its post hoc by-cover table have been seen, so this test is descriptive and for the talk only (#35). It is not a held-out test.

## Context

016 scored Camp's event-timed Clay pair (6 Nov → 31 Dec 2018) against MTBS's **extended** assessment, which uses Landsat on 19 Jul 2018 and 22 Jul 2019. It failed:

| On 016's tiles (inside the perimeter, n = 2,016) | Summer pair | Event pair |
|---|---|---|
| Pearson r vs MTBS `dnbr_mean` | 0.926 | −0.145 [−0.385, 0.245] |
| Grass and open tiles (2018 NDVI < 0.4, n = 506) | −0.051 | −0.676 |
| Forest tiles (NDVI > 0.6, n = 1,029) | 0.948 | 0.672 |

016 itself says the failure partly measures label timing. Two maps made by responders soon after the fire give labels whose timing is closer to the event pair:

| Label | Made by | Imagery and dates | Form on the service | Role here |
|---|---|---|---|---|
| **BAER soil burn severity (SBS)** | BAER team: BARC (dNBR), thresholds adjusted after field checks | Sentinel-2. Dataset published 21 Nov 2018, so the post scene is on or before 21 Nov. **Scene dates not found** (see below) | 20 m, EPSG:26910, classes 1 unburned / very low, 2 low, 3 moderate, 4 high | Main row; carries expectations (a)–(c) |
| **RAVG initial assessment** | USFS GTAC | Landsat 8, path 44 row 32: **7 Dec 2017 → 10 Dec 2018** (USGS WFS `mtbs:burn_severity_fire_points`, `map_prog = 'RAVG'`) | 2018 national CBI-4 mosaic: 30 m, EPSG:5070 on the MTBS lattice, classes 0 outside perimeter, 1 unchanged, 2 low, 3 moderate, 4 high, 9 unmappable | Second row; reported, not read |
| MTBS extended (existing, 007) | MTBS | Landsat, 19 Jul 2018 → 22 Jul 2019 | `dnbr_mean` per tile | Reference row |

RAVG and MTBS take their pre scene from the same season a year earlier, so their labels carry no autumn-to-winter season shift. The event pair's pre image is 6 Nov 2018, so it does carry that shift (016's controls move 3.5 times as much as the summer pair's).

**What was searched for the SBS dates (3 Dec 2026).** These sources were checked:
- the image service's item metadata (`objectid 3333`), which holds raster properties only;
- the national ISO metadata, which gives dataset-level dates only;
- the USGS burn-severity WFS, whose BAER records for late 2018 have empty `pre_id` / `post_id` and include no Camp record.

Data Basin and the WERT report (UC ANR 304942) refuse scripted access. If a browser check finds the dates, they are added to the table. Otherwise the table says "not found; post scene ≤ 21 Nov 2018".

**Per-fire RAVG bundle.** The bundle with continuous CBI is only offered through the Burn Severity Portal's interactive viewer. The CBI-4 classes come from the national mosaic, which comes from the same assessment. If the per-fire bundle is downloaded by hand, its continuous CBI replaces the classes in the RAVG row; the expectation is unaffected.

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Pairs | `clay_event` (2018-11-06 → 2018-12-31) and `clay` recipe A (2018-07-24 → 2019-07-24), as in 016. Never a distance between their embeddings |
| Labels on the grid (001) | Pixel centres transformed into EPSG:5070 and assigned centre-in (`ix = floor((x − 15)/480)`). **SBS:** valid = classes 1–4 (nodata 256 and 0 excluded); expected 576 pixels per tile. **RAVG:** valid = classes 1–4 (0 outside the perimeter, 9 unmappable excluded); the mosaic sits on the MTBS lattice, so a tile is exactly 16 × 16 pixels and 256 are expected. Per tile: `n_pixels`, mean class, share of classes 3–4 (moderate + high), share of classes 2–4 (burned). Files: `data/processed/responders/camp_fire_{sbs,ravg}_a480.parquet`, one row per grid tile. One tile checked by hand against a raster window |
| Label coverage | `n_pixels >= 0.9 ×` expected: SBS ≥ 519 of 576, RAVG ≥ 231 of 256; MTBS `n_valid >= 231` (007) |
| Severity tile set | 016's scored tiles (Camp's headline shared tiles that `clay_event` also covers), `inside_perimeter`, with **all three labels covered**. One set for every label and pair, so every difference is paired |
| Severity measure | **Spearman ρ (main)**, because SBS and RAVG are ordinal classes. Pearson r beside it. Label value = tile mean class (SBS, RAVG), `dnbr_mean` (MTBS) |
| Extent | Training-free AUC of cosine distance, burned vs control. Burned is defined per label: share of classes 2–4 ≥ 0.5 (SBS, RAVG), 013's `burned_frac >= 0.5` (MTBS). Controls are 013's clean controls on 016's scored tiles for every label, because SBS and RAVG are mapped only inside the fire area |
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

### Reading a row (017's words)

| Expected | Agrees | Not shown | Disagrees |
|---|---|---|---|
| Above 0 ((a), (c)) | CI above 0 | CI spans 0 | CI below 0 |
| At least 0 ((b)) | CI not below 0 (spans 0 or above 0) | – | CI below 0 |

Each row is read from its own 95% block-bootstrap CI, with no margin and no count across rows. Pearson rows and the RAVG, extent and cloud rows are reported in full and are not read. Where Pearson would read differently from Spearman, the table says so.

### Output

`python src/analysis/clay_event_responders.py` writes `results/clay_event_responders/`:
- `table.md`: rows = label (with its scene dates), columns = event pair, summer pair, event − summer; n per cell;
- `severity.csv`, `by_cover.csv`, `extent.csv`, `readout.csv` (rows (a)–(c));
- `label_agreement.csv`: ρ between the three labels on the same tiles, with no distances involved.

The script refuses to score until this record is Accepted, the same guard `scale_240.py` uses for 018. Downloading the labels and putting them on the grid involve no distance and may run before acceptance.

## Alternatives considered

- **Pearson as the main measure** (016's headline). Lost: SBS and RAVG are 4-class ordinal labels, so a tile's mean class is not an interval scale. Pearson is reported beside Spearman.
- **Burned for extent from MTBS for every label.** Lost: then the AUC rows would not test the responder labels at all. Controls stay 013's, because the responder maps do not extend outside the fire.
- **Each label on its own covered tiles.** Lost: then label − label differences would partly reflect different ground (009's reason for shared tiles).
- **Read the RAVG row too.** Lost: RAVG uses Landsat, its post scene (10 Dec) sits between the event pair's two dates, and only its classes can be fetched by script. It is a useful second view, but the issue's expectation is about SBS.
- **Re-tune 016's cover classes for this test.** Lost: the classes were chosen post hoc in 016, and changing them now that the result is known would fit them to it. They are kept as they are.

## Consequences

- 016's results, the poster numbers and `results_table.py` do not change. The output is a talk panel.
- If (a) and (c) agree, the talk can say that the event pair's failure in 016 was mostly a failure of label timing. If they do not, label timing does not explain the failure, and season shift (grass green-up, low sun) remains the leading explanation.
- SBS is a *soil* burn severity map. A BAER team may class burned grass as low regardless of how much the surface changed, so (c) can fail for a reason that has nothing to do with the embeddings. The readout states this beside row (c).
- New code: `src/data/responders.py` (download, gridding, one-tile check) and `src/analysis/clay_event_responders.py` (reuses `clay_event_camp` and the `severity_a480` bootstrap).
