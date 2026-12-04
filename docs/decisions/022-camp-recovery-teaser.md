# 022: Camp recovery teaser: baseline, tile set, groups, reburn and developed tiles

**Status:** Accepted (2026-12-04)
**Date:** 2026-12-03 · **Issue:** #102 · **Builds on:** 001 (grid, coverage), 004 (other-fire rule), 006 (NDVI window), 007 (labels, `dnbr6_mode`), 008 (TESSERA v1.1), 009 (block bootstrap), 013 (clean controls)

These rules are fixed before any recovery curve exists on the a480 grid. What has been looked at so far (2026-12-03):
- coverage counts per product and year;
- which other MTBS fires overlap Camp's ring;
- the NLCD developed share per tile, as counts by group.

None of these is a distance or an NDVI change after 2019. Already public: the primary-pair (2018 → 2019) distances at Camp (009, 013), and the legacy 500 m AlphaEarth curve quoted in #102 (0.138, 0.118 and 0.127 in 2019–2021).

## Context

Experiment 3 asks what happens after the fire. #102 is a descriptive teaser for Camp, the fire with the most post-fire years (2019–2024). The legacy recovery scripts use the 500 m grids. Their TESSERA rows come from the misregistered grid and the v1.0 model (008), and they have no unburned controls. That matters because drought and annual drift move every tile, burned or not (Creek's unburned AlphaEarth tiles move 0.10 between its primary years, 013).

**The question** (orchestrator, #102): do the embedding curves stay away from the 2018 state longer than NDVI does, by severity class? If they do, embeddings may be registering structural change (canopy loss, forest → shrub) that greenness misses. They might equally track NDVI, or AlphaEarth and TESSERA might disagree. **There is no independent recovery target**, so the panel describes curves and does not say which one is right.

Measured for this record (counts only):

- **Coverage.** AlphaEarth is full in every year (median 2,303 of 2,304 pixels). TESSERA v1.1 has gaps in every year, most in 2017. NDVI is full in most tiles. Requiring AlphaEarth, TESSERA and NDVI to cover a tile in all of 2018–2024 (and labels to pass 007) keeps 4,302 of 4,398 tiles. Requiring the same coverage for 2018–2019 only keeps 4,318. Adding 2017 would drop the set to 4,200.
- **Other fires in the ring, 2019–2024.** North Complex (2020) overlaps 585 tiles and Dixie (2021) 36. **150 of these lie inside Camp's perimeter (a reburn)**, 225 touch it, and 286 would otherwise be clean controls. With the window [2018, 2024], the clean controls on the shared set fall from 968 (013) to about 680.
- **NLCD 2016 developed share** (classes 21–24, pre-fire, 256 pixels per tile on the MTBS lattice). Inside the perimeter, excluding reburned tiles:

  | Share ≥ | Inside tiles | Controls |
  |---|---|---|
  | 0.10 | 452 of 2,514 | 172 of 683 |
  | 0.25 | 218 of 2,514 | 81 of 683 |
  | 0.50 | 121 of 2,514 | 42 of 683 |

  The ≥ 0.25 inside tiles fall mostly in Low (104) and Moderate (91); 17 are Unburned to low and 6 High. One tile was checked by hand against the NLCD pixels (`a480_-4499_4453`: 0.3047 both ways).

## Decision

### Rules at a glance

| Rule | Value |
|---|---|
| Fire | Camp only. No other fire, no held-out or stress fire |
| Products | AlphaEarth; TESSERA v1.1 (`tessera/`, 008); Landsat Jun–Sep median NDVI (006). Clay is out: it has primary-pair years only |
| Baseline | **2018** for every product: the AlphaEarth and TESSERA annual embeddings (the fire was 8 Nov; 85% of the year is pre-fire) and the Jun–Sep 2018 NDVI (wholly pre-fire). It is the primary pair's pre year, so each 2019 value equals the primary-pair value |
| Years | 2019–2024 (six post-fire years) |
| Embedding curve | Per tile and year *t*: cosine distance between the 2018 and year-*t* tile-mean embeddings (001, 005). 0 = same direction as 2018. It has no sign: it counts any change, loss or regrowth |
| NDVI curve | Per tile: **NDVI loss** = NDVI(2018) − NDVI(*t*). Positive = less green than 2018, so every curve rises when a tile moves away from 2018. It is signed: a tile greener than 2018 goes below 0 |
| Tile set | **One fixed set for every year, product and group:** AlphaEarth, TESSERA and NDVI each have `n_pixels ≥ 0.9 ×` expected in **every** year 2018–2024 (001), and the labels pass 007 (`n_valid ≥ 231`, non-NaN `burned_frac`). 2017 is not used |
| Severity groups | Tiles with `inside_perimeter` (001), split by `dnbr6_mode` (007): 1 Unburned to low, 2 Low, 3 Moderate, 4 High. Classes 0 and 5 (29 and 1 tiles) are not shown. The class describes the 2018 → 2019 change (MTBS's extended assessment) |
| Control | 013's clean control: `frac_in_perimeter == 0`, `dist_to_perimeter_m ≥ 480`, not on another MTBS fire that ignited in **[2018, 2024]** (004's rule over the whole window) |
| Reburn | Tiles inside or touching the perimeter that lie on another MTBS fire ignited in 2018–2024 are **excluded from every group**: a second fire resets the curve. Counted and reported |
| Statistic | Per group and year, the **median** across tiles |
| Headline curve | **Burned − control:** median(class) − median(control), per product and year. This removes drought and drift that move every tile |
| Remaining share | Per product and class: (burned − control)(*t*) ÷ (burned − control)(2019). 1 = as far from 2018 as in 2019; 0 = no further from 2018 than the controls. It puts cosine distance and NDVI loss on one scale. Reported only where the 2019 gap's CI is above 0 |
| Intervals | 95% spatial block bootstrap (009): 5.76 km blocks (`floor(ix / 12)`, `floor(iy / 12)`), 2,000 resamples, seed 29. **One set of resampled blocks** over the whole tile set, shared by every product, group and year, so every difference and ratio is paired. Medians are taken over each resample's copies of the tiles (weighted median). No interval with fewer than 10 blocks in a group |
| Developed tiles | NLCD 2016 (2019 release) classes 21–24, share of each tile's 256 pixels (`export_a480.py --developed`). A tile is **developed** if the share is **≥ 0.25**. Every number is computed twice, on all tiles (main) and without developed tiles in any group (beside it) |
| Salvage logging | No data. Stated as a confound beside the figure |

### How the panel is read

Descriptive, with no expected direction. For each class and year, the gap in remaining share, embedding − NDVI, gets its paired CI, and the summary describes it in these words:

| CI of remaining share (embedding) − remaining share (NDVI) | Words |
|---|---|
| Above 0 | The embedding stays further from 2018 than NDVI |
| Spans 0 | Not distinguishable from NDVI |
| Below 0 | The embedding returns towards 2018 sooner than NDVI |

AlphaEarth and TESSERA are described separately, and their disagreement, where they disagree, is reported. **None of these is a claim that a product tracks recovery better.** That needs an independent reference (next step, below).

### Outputs

`python src/analysis/recovery_a480.py` writes `results/recovery_a480/`:

| File | Content |
|---|---|
| `tiles.parquet` | Per tile: group, developed share, reburn flag, and for each year the AlphaEarth and TESSERA distances and the NDVI loss from 2018 |
| `counts.csv` | Tiles per group, all and without developed tiles; tiles dropped for coverage and reburn |
| `curves.csv` | Group median with CI per product × group × year × tile set (all / no developed) |
| `contrast.csv` | Burned − control and remaining share with CIs, and remaining share (embedding − NDVI) with its CI and words |
| `summary.md` | The plain-language readout with the confounds |

`assets/poster/recovery_camp_fire.png`: top row, one panel per product (group medians); bottom row, remaining share by class for the three products; the confounds printed beside it.

## Alternatives considered

- **2017 baseline (wholly pre-fire for the embeddings).** Lost. TESSERA 2017 has the most gaps (102 tiles fewer), and 2018 keeps the 2019 point equal to the primary pair that every other result uses. The 15% post-fire share of the 2018 embedding makes 2018 slightly closer to every later year, the same for burned and control tiles.
- **Year-to-year distance (*t* − 1 → *t*).** Lost. It measures the speed of change, not distance from the pre-fire state, which is what "recovered" means here.
- **Mean instead of median.** Lost. A few rebuilt or logged tiles can pull a mean; the median is the same reducer the 013 contrast uses.
- **Normalising each curve to [0, 1] per tile (as the legacy `recovery_comparison.py`).** Lost. Per-tile ratios blow up where the 2019 change is small. The group-level remaining share uses one denominator per class.
- **Raw curves as the headline.** Lost. They include drift that moves controls too (#102 orchestrator note).
- **Developed threshold 0.10 or 0.50.** 0.10 removes 18% of inside tiles, many of them forest with a road (class 21 counts open space); 0.50 keeps the edge of Paradise. 0.25 drops the town and its dense edge. The without-developed run is a sensitivity row either way.
- **Excluding developed tiles from the main curves.** Lost: the panel would then be about wildland only, and the town is a large part of Camp. Both are shown.
- **Split by pre-fire cover (016's NDVI classes) as well.** Not adopted for the teaser. Cover and severity class are correlated at Camp, and a second split would halve every group. A possible follow-up.

## Consequences

- The panel describes; it never ranks products on recovery. The next step is an independent structure reference: Annual NLCD land-cover change or RAP tree cover. AlphaEarth was trained with NLCD land cover among its targets (Brown et al. 2025, arXiv 2507.22291), so tree cover is the cleaner reference.
- Paradise's rebuilding and salvage logging both change tiles after 2019 for reasons other than regrowth. The developed split handles only the first. Both go beside the figure, not in a footnote.
- Cosine distance cannot tell further loss (delayed mortality, logging) from regrowth into a different state. A distance that stays high is consistent with type conversion **or** with continued disturbance.
- Where the result goes (poster, talk slide or neither) is decided after the PR (#102 orchestrator note).
