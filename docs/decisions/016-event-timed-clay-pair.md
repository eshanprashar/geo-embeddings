# 016: Event-timed Clay pair at Camp: windows, date rule, scoring

**Status:** Accepted (2026-11-22) · **Amended by:** [020](020-event-pair-vs-responder-maps.md) (the same two pairs scored against responders' maps: BAER SBS, RAVG; talk only)
**Date:** 2026-11-21 · **Issue:** #45 · **Amends:** 003

## Context

The primary Clay inputs (003, recipe A) are single Sentinel-2 scenes from the same season a year apart. At Camp that is 2018-07-24 → 2019-07-24, matching MTBS's **extended assessment**: same-season Landsat scenes a year apart, so the label includes delayed tree mortality (006). A pair taken **just before ignition and just after containment** answers a different question: rapid post-fire assessment, the BAER-style map made within weeks. Only Clay can answer it here. AlphaEarth and TESSERA exist only as calendar years, and Clay embeds whatever single image it is given.

Camp Fire: ignition **8 Nov 2018** (about 06:30 PST), 100% containment **25 Nov 2018** (CAL FIRE). Sentinel-2 passes over Camp at about 10:50 PST, so the 8 Nov scene already shows the fire.

What is expected to differ from the summer pair, before any data is looked at:

| Factor | Pre window (Oct – early Nov) | Post window (late Nov – Dec) |
|---|---|---|
| Sun elevation at overpass (≈ 39.8° N) | ~45° (1 Oct) to ~32° (7 Nov) | ~29° (26 Nov) to ~25° (21 Dec) |
| Terrain shadow | Moderate | Strong on north-facing canyon walls (Feather River, Butte Creek); SCL may call it "dark area" (class 2, not masked) or cloud shadow (class 3, masked) |
| Surface | Dry, end of the dry season | Wet: the first winter storms came 21–23 Nov 2018; possible snow on the high eastern ring |
| Smoke | None expected (no large fires nearby in Oct 2018) | Residual smoke from smouldering fuels in late November |
| Label | MTBS dNBR/RdNBR compares Jul 2018 with Jul 2019: one-year severity, not the immediate damage this pair sees | |

These are reported, not corrected (#45). The season-only change between the two dates is measured on unburned controls instead (Decision, Scoring).

## Decision

### Rules at a glance

| Rule | Value | Used by |
|---|---|---|
| Fire | Camp only; a Clay sensitivity product, never a headline product | #45 |
| Pre window | **1 Oct – 7 Nov 2018**, both days included (ends the day before ignition) | #45 |
| Post window | **26 Nov – 31 Dec 2018**, both days included (starts the day after containment) | #45 |
| Date in each window | Highest **ring clear fraction** under 003's mask (one mosaic per acquisition date, 20 m, ring = all Camp grid tiles). A tie (equal when rounded to 0.1%) goes to the date **nearer the event**: the latest pre date and the earliest post date | #45 |
| Not applied | 003's ≥ 95% clear threshold, ±30-day target window and 30-day pair gap (they are recipe A's rules) | |
| Stop and ask (before export) | (a) the chosen date's ring clear fraction is below **80%**; (b) on the chosen date, clean burned tiles are more than **5 points** less clear than clean controls (the mask is removing the scar, or smoke sits over it) | #45 |
| Image | 003's recipe A image built for one date (`recipe_a_image`): 10 bands + `clear`, uint16, nodata 0, clouds kept and flagged, on Camp's export frame (`frame("camp_fire")`), so the chip lattice is the one Camp's A and B maps use | #45 |
| Names | Recipes **`Epre`** and **`Epost`**: images `s2_composites/camp_fire_2018_Epre/`, `…_Epost/`; Zarr maps `clay_embeddings/camp_fire_2018_Epre.zarr`, `…_Epost.zarr` | #45 |
| Inference | Exactly 003 + 010: zeros for time and lat/lon, `gsd = 10`, 64 px step, Hann blend of the inner 30 × 30 tokens, bf16, nodata = any band 0 | #45 |
| Aggregation | 001 + 005 as in #26. Product **`clay_event`**; tile tables `data/processed/clay_event/camp_fire_pre_a480.parquet` and `…_post_a480.parquet` (year column 2018 in both, date in the metadata); QA column `clear_frac` | #45 |
| Compared with | **`clay`** (recipe A, 2018-07-24 → 2019-07-24), on the same tiles. Never a distance between `clay_event` and `clay` (or `clay_b`) embeddings | #45, #34 |

### Inventory (run before any image is built)

For every acquisition date in both windows, report: the ring clear fraction (the rule), the share of ring pixels with data, the clear fraction on clean burned tiles (`frac_in_perimeter == 1`) and on clean controls (`frac_in_perimeter == 0`, ≥ 480 m out; as in 003's mask check), the shares of ring pixels in SCL 2 (dark area / terrain shadow), 3 (cloud shadow) and 11 (snow), the AOT 90th percentile over SCL-clear pixels, and the mean solar zenith angle. Posted on #45, with a note if no date reaches 95%.

### Scoring

Rules from 009 (severity) and 013 (extent), applied to the two pairs on **one tile set**: the headline shared tiles of Camp (AlphaEarth, TESSERA and Clay A each cover the tile in both years) that `clay_event` also covers (≥ 33 of 36 patches in both images). This is the set `clay_b` uses.

| Metric | Definition |
|---|---|
| Severity | Pearson r (and Spearman) of cosine distance vs `dnbr_mean` (headline) and `rdnbr_mean`, `inside_perimeter` tiles, 95% spatial block bootstrap (5.76 km blocks), paired difference r(event) − r(summer) on the same resamples |
| Extent | Training-free AUC, burned vs control (013 headline) and low-severity burned vs control (013 test A), same bootstrap, paired difference |
| Season-only change | Median cosine distance on 013's **controls** for each pair: what the dates alone change |
| Contrast | Median on burned tiles − median on controls, and that difference divided by the controls' spread (1.4826 × MAD). AUC is the scale-free contrast. Raw distances are not compared between the pairs |
| Cloud and snow | `clear_frac` reported for both event images. Scored on all tiles (013: report, do not filter), plus one row without tiles whose `clear_frac` < 0.9 in either event image |

> **Amended by [020](020-event-pair-vs-responder-maps.md):** the same two pairs are also scored against labels made soon after the fire (BAER SBS, RAVG CBI and dNBR), Spearman ρ by cover, for the talk. 016's numbers do not change.

**How to read it.** The label is one-year severity. If the event-timed pair tracks it worse than the summer pair, that measures what delayed mortality and season add, not a failure of the pair. The poster states the confounders from Context next to the numbers.

## Alternatives considered

- **A variant section in 003.** That is what the issue says, but 003 is accepted and the README keeps accepted records unchanged (an addition gets its own record with `Amends`). A separate record also gets its own `accept` step.
- **Take the date nearest the event regardless of cloud.** That is closest to rapid assessment, but in November–December the nearest date can be mostly cloud, and Clay's own fire demo found that clouds move embeddings about as much as the fire. Clear fraction comes first, as in 003; nearness to the event breaks ties.
- **Apply 003's ≥ 95% rule and skip the pair if it fails.** That rule exists to choose between recipes A and B across fires. Here there is one fire and one design, so the clear fraction is reported and the 80% stop-and-ask is the safety net.
- **A late-season median (e.g. 26 Nov – 31 Dec).** More robust to cloud, but recipe B showed that a median adds nothing at Camp (B − A = +0.001, 012), and a median spanning a month of changing sun angle smears the event timing this pair exists for.
- **A post window of a few weeks (e.g. until 15 Dec).** That would be closer to BAER timing, but there would be fewer dates in the wettest part of the season. 31 Dec keeps the window a full five weeks.
- **Store the post image as "2019".** That needs the least code, but the file name would give the wrong year for a December 2018 scene. Rejected in favour of role names (`pre`/`post`; #45 scope change, 2026-11-21).
- **Real time inputs.** Clay could be given the week of year, but 003 sets zeros for every run. Keeping zeros means the pre and post weeks do not enter the embedding as a difference of their own.

## Consequences

- `export_s2_clay.py` gets an event-window inventory and export, `clay_inference.py` and `ingest_clay.py` the recipes `Epre`/`Epost`, `constants.py` the product `clay_event` (36 expected patches), and `severity_a480.py` a pair hook so `clay_event` reads `pre`/`post` files.
- Two Clay maps (~4,745 chips each) take a few minutes of GPU; the VM is created only after the user approves the estimate, and deleted afterwards.
- The result is a Camp-only sensitivity panel (`assets/poster/`). It does not change any headline Clay number.
- The illumination and moisture differences in Context are part of what the pair measures; the controls' season-only change shows their size.
