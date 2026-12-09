# Do Earth embeddings see fire?

A comparative analysis of multi-sensor foundation models for wildfire: **AlphaEarth** (Google DeepMind), **TESSERA v1.1** (University of Cambridge) and **Clay v1.5** (Clay Foundation), scored against the US burn-severity record (**MTBS**) at ten western US fires, side by side with a simple greenness index (**Landsat ΔNDVI**).

Presented at AGU26 as GeoBurst talk **NH52D-02** (Friday 11 Dec 2026, 10:35 PST, Moscone Center 2 South) with a poster. Slides: [`docs/agu/talk/`](docs/agu/talk/) · poster: [`docs/agu/poster/`](docs/agu/poster/).

![Marshall Fire: MTBS burned tiles, then each tile's change ranked for Landsat ΔNDVI (AUC 0.58), AlphaEarth (0.87), TESSERA (0.85) and Clay (0.77)](docs/agu/poster/img/marshall_extent.png)

*Marshall Fire, Colorado (grass and suburbs, 30 Dec 2021). Darker = more change between 2020 and 2022. Greenness barely beats a coin flip here; the embeddings still find the burn.*

## The question

Foundation models turn satellite imagery into **embeddings**: a short list of numbers for every patch of ground. If a fire changes the ground, the embedding should change too. For every 480 m tile, I take the embedding from the year before the fire and the year after, and measure how much it changed (**cosine distance**). Then I ask:

- **Severity:** does more change go with a worse burn? Pearson r with MTBS dNBR, tile by tile, inside the perimeter.
- **Extent:** does it separate burned from unburned ground? AUC of burned tiles against unburned tiles in a 2 km ring (0.5 = coin flip, 1 = perfect).
- **As features:** trained on some fires, does it predict severity on fires it has never seen, and does it add anything to a spectral index?

Every test runs Landsat ΔNDVI (June–September median) beside the embeddings as the bar to beat.

## Findings: eight questions, short answers

| # | Question | Short answer |
|---|---|---|
| 1 | Does embedding change track burn severity? | Yes on forest fires (seven-fire median r 0.84–0.88), weakly on grass fires. Landsat ΔNDVI tracks it more closely (0.97). |
| 2 | Does it separate burned from unburned ground? | Yes, at every fire: median AUC 0.94–0.98 on forest fires (ΔNDVI 0.99). On grass fires, where ΔNDVI scores 0.58 (Marshall) and 0.60 (Shovel Creek), the embeddings score 0.77–0.87. Shovel Creek was a test with rules set in advance: all three beat ΔNDVI by 0.17–0.20. |
| 3 | Trained on five fires, does it predict severity on fires it has never seen? | Yes: all four rank the tiles well (r 0.93–0.995; ΔNDVI alone 0.95–0.99). Clay also gets the dNBR values right (R² 0.92–0.99, slope 0.96–0.99); the others' predictions are squeezed toward the middle (slope 0.62–0.78). |
| 4 | Does it add anything a spectral index doesn't? | Over greenness, Clay adds a little at all four forest study fires (Δr 0.01–0.03). Over a shortwave-infrared index from the same Sentinel-2 scenes (ΔNBR), no embedding adds to severity. That test leaves little room: the target, MTBS dNBR, is itself a shortwave-infrared index. Measuring what an embedding adds beyond its imagery needs targets not built from the same bands, such as field-plot severity (CBI), building damage or recovery. |
| 5 | Does when you look matter? | Yes. Using the fire-year annual embedding as "after" lowers r by up to 0.49, more than switching models does (largest gap between two models at any fire: 0.21). For Clay at Camp, images from weeks after the fire match the severity maps made then; summer images match MTBS, made a year later. |
| 6 | How fast does a burned forest recover? | Slowly. At Camp, six years on, high-severity tiles have closed 38–62% of their 2019 gap. One fire: a first look. |
| 7 | Does tile size change the answer? | No. The ranking of the three embeddings holds at 240 m; leads move by at most 0.03. |
| 8 | So which one should you use? | No single winner. A spectral index where greenness works (forest severity); embeddings where it fails (grass extent); Clay when the image date or the predicted values matter. |

Grass fires are reported one by one, never pooled. Which embedding leads changes from fire to fire, so products are not ranked from medians. Every number is read from `results/` by `src/analysis/results_table.py`, which re-checks each cell against its source.

## Fires

Ten fires, 2018–2022: five study fires; three held-out fires, scored once after the methods were fixed; two stress-test fires, chosen to test the Marshall grass result with rules written down in advance (decision 019).

| Fire | State | Ignition | Cover | Role | Before → after |
|---|---|---|---|---|---|
| Camp | CA | Nov 2018 | forest | study | 2018 → 2019 |
| Creek | CA | Sep 2020 | forest | study | 2019 → 2021 |
| Dixie | CA | Jul 2021 | forest | study | 2020 → 2022 |
| Hermits Peak | NM | Apr 2022 | forest | study | 2021 → 2023 |
| Marshall | CO | Dec 2021 | grass and suburbs | study | 2020 → 2022 |
| Cameron Peak | CO | Aug 2020 | forest | held out | 2019 → 2021 |
| Moose | ID | Jul 2022 | forest | held out | 2021 → 2023 |
| Schneider Springs | WA | Aug 2021 | forest | held out | 2020 → 2022 |
| Woolsey | CA | Nov 2018 | chaparral, urban edge | stress test | 2018 → 2019 |
| Shovel Creek | ID | Jul 2021 | grass and sagebrush | stress test | 2020 → 2022 |

The pairs skip the fire year: an annual embedding of the year a fire burned mixes before and after (question 5). Camp and Woolsey burned in November, so their 2018 is mostly before the fire.

## What is compared

| Input | From | Per tile | Time step | Source |
|---|---|---|---|---|
| AlphaEarth | Google DeepMind | 64 numbers | calendar year | Earth Engine `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL` |
| TESSERA v1.1 | University of Cambridge | 128 numbers | calendar year | streamed with `geotessera` 0.11 (dataset "dclimate") |
| Clay v1.5 | Clay Foundation | 1,024 numbers | one Sentinel-2 scene | run on a GPU VM on one clear scene per year, within 30 days of MTBS's scene date |
| Landsat ΔNDVI | reference | 1 | June–September median | Earth Engine, Landsat 8/9 |
| Sentinel-2 ΔNBR, ΔNDVI | control (question 4) | 1 | Clay's exact scenes | Earth Engine |
| MTBS dNBR, severity classes | label | 1 | per fire | MTBS rasters, 30 m |

## One grid for everything

![Camp Fire: every 480 m tile within 2 km of the fire, on the MTBS pixel lattice](assets/grid_a480_camp_fire.png)

Every product is averaged onto one grid (decision 001): 480 m tiles in CONUS Albers (EPSG:5070), each exactly 16 × 16 MTBS pixels, covering every tile within 2 km of the perimeter. Tiles at least half inside the perimeter are scored for severity; burned tiles and unburned tiles in the ring (at least 480 m from the fire) are scored for extent. A pixel belongs to the tile its centre falls in; each tile stores the mean of its pixels, plus their per-dimension std, min and max (decision 005).

Putting every product on the same registered grid matters: an earlier per-product grid was misregistered for TESSERA, and fixing it changed TESSERA's severity r more than changing the model version did (decision 008).

## Pipeline

```mermaid
flowchart LR
    MTBS[("MTBS perimeters<br/>and severity rasters")] --> GEO["create_fire_geos.py"] --> GRID["grid.py<br/>480 m tiles, 2 km ring"]
    GRID --> AE["export_a480.py → ingest_a480.py<br/>AlphaEarth, Landsat NDVI,<br/>same-scene Sentinel-2 indices (GEE)"]
    GRID --> TE["extract_tessera_embeddings.py<br/>TESSERA (streamed)"]
    GRID --> CL["export_s2_clay.py → clay_inference.py → ingest_clay.py<br/>Clay (Sentinel-2 scenes, GPU VM)"]
    GRID --> LAB["zonal_severity_a480.py<br/>MTBS labels per tile"]
    AE & TE & CL & LAB --> AN["analysis<br/>severity_a480 · extent_a480 · block_cv<br/>beyond_ndvi · held_out · fire_year_a480<br/>recovery_a480 · scale_240"]
    AN --> TAB["results_table.py<br/>every poster number, self-checked"]
```

- **Training-free:** `severity_a480.py` (r with spatial block-bootstrap CIs), `extent_a480.py` (AUC).
- **Trained:** `block_cv.py` turns each embedding's change (after − before) into principal components and fits a ridge regression, scored leave-one-fire-out and with spatial block cross-validation. `beyond_ndvi.py` compares an index alone with the index plus the embedding's change.
- **Held-out and stress-test fires:** `held_out.py`, run once per set; it refuses to overwrite a finished run.

## Reproducing

```shell
poetry install                     # Python 3.12+
eval $(poetry env activate)
```

Before running anything:

- **Settings:** copy [`.env.example`](.env.example) to `.env` (gitignored) or set the same environment variables. `GEE_PROJECT` is your Google Earth Engine cloud project. `GEO_EMBEDDINGS_DATA_ROOT` is optional: data lives in `data/` at the repo root by default, and git worktrees share the main checkout's `data/` and `.env`.
- **Data is not in the repo.** `data/` and `results/` are gitignored; the scripts below rebuild them.
- **Earth Engine:** AlphaEarth, Landsat NDVI and the Sentinel-2 indices are exported through Google Earth Engine to Google Drive. Authenticate once with `earthengine authenticate`.
- **MTBS:** download the perimeter shapefile and each fire's severity bundle into `data/raw/` (paths in `src/constants.py`).
- **Clay** needs a GPU. `scripts/clay-vm` creates a Google Cloud VM with a 6-hour hard stop; it costs money.
- **TESSERA** streams with no downloads or cloud account.

Run every script from the repo root. The main steps (each defaults to the five study fires):

```shell
python src/data/create_fire_geos.py                       # perimeters + 2 km boxes
python src/grid.py                                        # 480 m grid per fire
python src/data/export_a480.py && python src/data/ingest_a480.py --download   # AlphaEarth + NDVI via GEE
python src/data/extract_tessera_embeddings.py             # TESSERA
python src/analysis/zonal_severity_a480.py                # MTBS labels per tile
python src/analysis/severity_a480.py                      # severity r → results/severity_a480/
python src/analysis/extent_a480.py                        # extent AUC → results/extent_a480/
python src/analysis/block_cv.py --product alphaearth      # trained models
python src/analysis/beyond_ndvi.py                        # beyond-an-index test
python src/analysis/results_table.py                      # every poster number, self-checked
```

[`CLAUDE.md`](CLAUDE.md) lists every command with its options, including Clay, the held-out and stress-test runs, the fire-year pairs and the 240 m comparison. [`docs/gotchas.md`](docs/gotchas.md) lists the pitfalls that cost time.

## How the work was run

- **Decisions** that shape results have a record in [`docs/decisions/`](docs/decisions/) (23 so far): the grid, label rules, metrics, which fires, and what each test expects, written and accepted before the run.
- **Held-out and stress-test fires** were chosen by written criteria and scored once, after the methods were fixed.
- **Glossary:** [`docs/glossary.md`](docs/glossary.md).
- **AI tools:** I used AI tools, mainly [Claude Code](https://claude.com/claude-code), to brainstorm, conduct research, and produce the work in this repository: code, analyses, figures, documentation, the talk and the poster. Commits made with it carry a `Co-Authored-By: Claude` line. I set the research questions, accepted every decision record and approved every merge.

## Limits

- Ten fires, three of them grass or shrub. Grass-fire results are per fire; Marshall has too few tiles for a confidence interval.
- MTBS is itself an estimate. At all three grass fires it is an initial assessment made from scenes close to the fire, while the images used here are summers a year or more later.
- Three of many foundation models, at one tile size (480 m; 240 m checked for the ranking only).
- AlphaEarth and TESSERA are annual, so a fire's own year mixes before and after.
- Recovery is one fire (Camp).

## Credits

Data: MTBS (USGS and US Forest Service); Landsat 8/9 (USGS) and Sentinel-2 (ESA Copernicus) via Google Earth Engine; AlphaEarth Foundations satellite embeddings (Google DeepMind); TESSERA (University of Cambridge); Clay v1.5 (Clay Foundation); US Census state boundaries.

Eshan Prashar, University of Chicago · eshanprashar@uchicago.edu · prashareshan@gmail.com

To cite: Prashar, E. (2026). *Do Earth Embeddings See Fire? An Open Benchmark of Multi-Sensor Foundation Models for Wildfire.* AGU26 Annual Meeting, NH52D-02.

MIT License; see [`LICENSE`](LICENSE).
