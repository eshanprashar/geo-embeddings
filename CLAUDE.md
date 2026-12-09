# CLAUDE.md

Guidelines for AI assistants working on the **geo-embeddings** repository.

---

## Project Overview

**geo-embeddings** is a Python research project benchmarking foundation-model embeddings of the land surface (AlphaEarth, TESSERA, Clay) as features for wildfire analysis, validated against MTBS. Licensed under MIT (Copyright 2026 Eshan Prashar).

**Current focus:** the December 2026 conference (poster due 3 Dec, 5-minute Geoburst talk 10 Dec). The active workplan is `docs/plans/2026-12-conference.md`: read it before starting any issue. Work outside that plan's scope needs an explicit scope change (see Workflow).

**Working title:** *Foundation Model Embeddings as Universal Features for Wildfire Burn Severity: Detection, Prediction, and Recovery*

### Research Design — Three Experiments

**Experiment 1 — Severity Detection (post-fire)** · *conference scope*
Compare AlphaEarth, TESSERA and Clay for mapping burn extent and severity from pre/post embedding change (cosine distance; difference vector → PCA → linear model). Validate against MTBS extent and severity on one shared tile grid. Test whether embedding change adds information beyond ΔNDVI.

**Experiment 2 — Severity Prediction (pre-fire)** · *after the conference*
Use pre-fire year embeddings as input features; MTBS burn severity as target. Train a simple model (linear probe or random forest) on Camp Fire. Test on Dixie Fire (temporal transfer) and one fire in a different ecosystem (spatial transfer). Benchmark against hand-engineered features from Klimas et al. 2025.

**Experiment 3 — Recovery Trajectories** · *Camp teaser only for the conference*
Track cosine distance to the pre-fire baseline annually from the fire year through 2024. Characterise recovery curve shape and compare against NDVI recovery for the same areas.

### Fires of Interest

| Fire | State | Year | Acres | Role |
|------|-------|------|-------|------|
| Camp | CA | 2018 | 153K | Train (Exp 2), 6-yr recovery anchor (Exp 3) |
| Creek | CA | 2020 | 379K | Cross-fire validation |
| Dixie | CA | 2021 | 963K | Temporal transfer test (Exp 2) |
| Marshall | CO | 2021 | ~6K | Ecosystem transfer test |
| Hermits Peak | NM | 2022 | 341K | Ecosystem transfer test |

**Held-out fires** (decision 014; never in headline runs or five-fire medians): train on the five above, test once on each. They live in `HELD_OUT_FIRES` in `constants.py`, not in `FIRES`. Decision 023 amends 014 rule 4: they enter one more median, the seven-fire median of training-free metrics only (Camp, Creek, Dixie, Hermits Peak + these three; never Marshall or the stress fires), always shown beside the four-fire median, with ranking read per fire. It also amends rule 3 for one metric, the training-free ΔNDVI severity r.

| Fire | State | Year | Acres | Region |
|------|-------|------|-------|--------|
| Cameron Peak | CO | 2020 | 209K | Southern Rockies subalpine |
| Moose | ID | 2022 | 142K | Northern Rockies mixed conifer |
| Schneider Springs | WA | 2021 | 115K | Eastern Cascades dry conifer |

**Stress-test fires** (decision 019; talk only, never in medians, the poster or held-out tables): a pre-registered, training-free test of the Marshall extent result (embedding AUC − ΔNDVI AUC > 0). In `STRESS_FIRES` (#112).

| Fire | State | Year | Acres | Pair | Stresses |
|------|-------|------|-------|------|----------|
| Woolsey | CA | 2018 | 98K | 2018 → 2019 | Urban-edge structure loss; label from Dec Sentinel-2 scenes |
| Shovel Creek | ID | 2021 | 110K | 2020 → 2022 | Grass regrowth before the post year |

All years span 2017–2024 (full AlphaEarth embedding availability).

---

## Workflow

Durable state lives in GitHub and in repo files, never only in a chat.

- **Plans** live in `docs/plans/`. The orchestrator session writes a plan and breaks it into GitHub issues and sub-issues. **Only the orchestrator edits `docs/plans/`.** Issue sessions never touch the plan: they report scope changes on their issue and decisions in decision records, and the orchestrator syncs the plan from those.
- **One issue = one session = one worktree.** Each issue uses the template in `.github/ISSUE_TEMPLATE/task.md` (Context, Goal, Out of scope, Read first, Tasks, Definition of done, Decisions made, Scope changes). Start a session by reading the issue with its comments (`gh issue view N --comments`), including any `Handoff from #N` section, then everything under "Read first".
- **Start an issue:** `start-issue N` (`scripts/start-issue`, symlinked onto PATH) creates or reuses the worktree `../geo-embeddings-N` on `<type>/<N>-<slug>`, links its `results` to the main checkout's `results/` (symlink `../geo-embeddings/results`; a worktree whose `results/` is a real directory is left alone with a warning), opens it in a new VS Code window, and starts Claude there with a prompt to read the issue and its Read-first list (a git-excluded `.vscode/tasks.json` folder-open task; reopening the folder runs `claude --continue`). `--no-open` creates the worktree only.
- **Worktrees by hand:** branch from `main` as `<type>/<issue>-<slug>` (e.g. `feat/18-canonical-grid`) in a sibling directory:
  ```shell
  git fetch && git worktree add ../geo-embeddings-18 -b feat/18-canonical-grid origin/main
  cd ../geo-embeddings-18 && poetry install
  ln -s ../geo-embeddings/results results   # share the main checkout's results/
  ```
  All worktrees share the same `data/` (through `DATA_ROOT`) and the same `results/` (through the symlink); see `docs/gotchas.md`. Removing a worktree deletes only its `results` link, never the results. Remove a worktree after its PR merges: `git worktree remove ../geo-embeddings-18`.
- **Scope changes:** if the work turns out bigger, smaller or different than the issue says, stop and agree the change with the user. Then (1) comment on the issue with what changed and why, (2) update the issue's "Scope changes" section, (3) open sub-issues for split-off work. The orchestrator picks scope changes up from the issue, so the issue must be accurate.
- **Decisions** that shape results or are costly to reverse get a record in `docs/decisions/NNN-title.md` (format in `docs/decisions/README.md`), plus a line in the issue's "Decisions made" and a row in the index in `docs/decisions/README.md`. When a decision is accepted, add a `## Handoff from #N` section to the body of each downstream issue (see the README).
- **Accepting a decision** happens on the PR: the user writes `accept NNN` in a PR comment or review, and the session sets the record's status to `Accepted (YYYY-MM-DD)` and updates the index in `docs/decisions/README.md` in the same PR, before merge. Without that, the record stays `Proposed`.
- **When an issue closes,** the orchestrator re-reads its decision records and scope changes, checks that every downstream issue has a current Handoff section, refreshes stale tasks, and updates the plan.
- **Gotchas:** when something non-obvious costs time, add it to `docs/gotchas.md` in the same PR.
- **Finish:** every Definition-of-done box checked, PR opened against `main` with `Closes #N`. The user merges.

### Git

- Conventional commits: `feat:`, `fix:`, `refactor:`, `docs:`, `chore:`; reference the issue (`(#N)`).
- Never push directly to `main`; all changes go through a PR.
- Do not commit `.env` files, credentials, or API keys.

---

## Repository Structure

```
geo-embeddings/
├── CLAUDE.md                        # This file
├── README.md                        # Public front page: question, findings, fires, products, grid, pipeline, reproducing
├── LICENSE                          # MIT License
├── pyproject.toml / poetry.lock     # Poetry dependencies
├── .github/ISSUE_TEMPLATE/task.md   # Issue template (one issue = one session)
├── scripts/start-issue              # Worktree + VS Code window + primed Claude for one issue
├── scripts/clay-vm                  # Clay GPU VM: create (6 h hard stop) / push / setup / stop / delete (#25)
├── scripts/clay_vm/                 # VM setup.sh + pinned requirements.txt (Clay commit, checkpoint sha256)
├── assets/                          # Committed figures (README); poster/ and talk/ (stress-test figure, 019)
│
├── docs/
│   ├── plans/                       # Workplans (active: 2026-12-conference.md)
│   ├── decisions/                   # Decision records NNN-title.md
│   ├── research/                    # Dated research notes behind decisions (e.g. 2026-11-held-out-fires/ for 014)
│   ├── gotchas.md                   # Known pitfalls and fixes
│   ├── glossary.md                  # Project jargon: fire science, data, engineering, modeling, business
│   ├── agu/talk/                    # Talk decks (#35): build.js (pptxgenjs) → agu26_talk.pptx (master, 31 slides) and agu26_geoburst.pptx (5-minute GeoBurst talk + backup); figure scripts (fire_map, scatter, greenness_fails, motif) → img/
│   ├── agu/poster/                  # AGU26 poster, 36 × 24 in (#34): build_poster.js (reuses the deck's pptxgenjs and theme) → agu26_poster.pptx; marshall_poster.py, motif.py → img/
│   └── papers/                      # Reference papers (gitignored)
│
├── src/                             # Scripts (run directly, not a package)
│   ├── constants.py                 # FIRES dict, paths, grid and model constants
│   ├── utils.py                     # get_utm_epsg(), pre_years(), post_years(), fire_year_pairs()
│   ├── grid.py                      # Canonical a480 grid (decision 001): make/load/check; 240 m children (subdivide_grid) and level rules (decision 018)
│   ├── run_rq1.py                   # Orchestrator: RQ1 Steps 1–4 (legacy 500 m)
│   │
│   ├── data/                        # Acquisition and ingest
│   │   ├── create_fire_geos.py      # MTBS → perimeter and bbox GeoJSONs
│   │   ├── extract_ae_embeddings.py # AlphaEarth tiles via GEE → Drive
│   │   ├── ingest_alphaearth.py     # Drive exports → parquet
│   │   ├── extract_tessera_embeddings.py # TESSERA streamed (geotessera 0.11 Zarr) → a480 parquet (#21)
│   │   ├── export_ndvi.py           # Landsat 8/9 Jun–Sep median NDVI via GEE → Drive
│   │   ├── ingest_ndvi.py           # NDVI CSVs → parquet
│   │   ├── export_a480.py           # AlphaEarth + NDVI (#20) and s2a, same-scene S2 NBR/NDVI on Clay's recipe A scenes (#78, decision 015), on the a480 grid via GEE → Drive
│   │   ├── ingest_a480.py           # a480 Drive CSVs → {product}/{fire}_{year}_a480.parquet
│   │   ├── export_s2_clay.py        # Sentinel-2 Clay inputs (decision 003): mask, inventory, GeoTIFFs → GCS (#24)
│   │   ├── clay_inference.py        # Clay v1.5 patch embeddings on the GPU VM (decision 010) → Zarr in GCS (#25)
│   │   ├── ingest_clay.py           # Clay Zarr patch maps → {clay,clay_b}/{fire}_{year}_a480.parquet (#26); clay_event/camp_fire_{pre,post}_a480.parquet (#45)
│   │   └── responders.py            # Responders' maps for Camp: BAER SBS (USFS image service) and the RAVG per-fire bundle (continuous CBI, dNBR, CBI-4; downloaded by hand) → responders/camp_fire_{sbs,ravg}_a480.parquet (#120, decision 020)
│   │
│   └── analysis/
│       ├── severity_a480.py         # Cosine distance vs MTBS severity on a480: r + block-bootstrap CIs, classes, old vs new (decision 009); --cloud-check (#69)
│       ├── extent_a480.py           # Burned vs unburned AUC on a480: training-free + harder tests, block-bootstrap CIs, trained AUC from block_cv (decision 013); --reference s2a_nbr|s2a_ndvi same-scene S2 reference row (#133, talk only)
│       ├── fire_year_a480.py        # Fire-year (E0) pairs vs primary: severity r + extent AUC on one cross-pair tile set, paired CIs, expectation verdict (decision 002); --fire-set new: held-out + stress fires, run once (021) → results/fire_year_new/
│       ├── cosine_distance.py       # Step 1: pre/post cosine distance per tile (legacy 500 m)
│       ├── zonal_severity.py        # Step 2: MTBS severity per tile (legacy 500 m grid)
│       ├── zonal_severity_a480.py   # MTBS severity + extent labels on the a480 grid (decision 007)
│       ├── block_cv.py              # Difference vector → PCA → linear model, block CV + leave-one-fire-out (decision 004)
│       ├── beyond_ndvi.py           # Q1 (embedding change vs ΔNDVI) and Q2 (severity ~ ΔNDVI vs ΔNDVI + embedding PCs) (decision 011); --baseline s2a_nbr|s2a_ndvi same-scene control (decision 015)
│       ├── correlate.py             # Step 3: cosine distance vs severity (legacy 500 m)
│       ├── visualize.py             # Step 4: maps, scatter plots, tables (legacy 500 m)
│       ├── recovery_trajectory.py   # RQ3: distance from baseline, every year (legacy 500 m)
│       ├── recovery_comparison.py   # RQ3: embedding vs NDVI recovery, by severity (legacy 500 m)
│       ├── marshall_label_date.py   # Marshall label-date S2 ΔNDVI / ΔNBR (MTBS's 10 Mar 2019 / 14 Mar 2022 scenes) vs Landsat ΔNDVI, July s2a and the embeddings, extent AUC + severity r, no CI (#118, talk only) → results/marshall_label_date/
│       ├── recovery_a480.py         # Camp recovery teaser on a480 (decision 022): distance from 2018 (AE, TESSERA) and NDVI loss 2019–2024 by severity class vs controls → results/recovery_a480/ + assets/poster/recovery_camp_fire.png
│       ├── plot_tile_grid.py        # legacy 500 m figure: perimeter → tiles (assets/tile_grid.png)
│       ├── plot_canonical_grid.py   # Decision 001 figure: a480 grid over MTBS
│       ├── held_out.py              # Held-out fires (decisions 014, 017): train on the five, test once; training-free, trained, beyond NDVI, replication readout → results/held_out/; `--fire-set stress`: stress-test fires (019), training-free extent vs ΔNDVI → results/stress_fires/; `--predictions`: per-tile held-out severity predictions after a check against trained.csv (#130) → results/held_out_predictions/
│       ├── clay_event_camp.py       # Event-timed Clay pair vs summer pair at Camp: severity r, extent AUC, control contrast, poster panel (decision 016)
│       ├── clay_event_responders.py # Both Camp Clay pairs vs BAER SBS, RAVG CBI, RAVG dNBR and MTBS on one tile set, by cover; expectation (a)–(c) read by 017's rule, (d)–(e) reported (decision 020, talk only)
│       ├── scale_240.py             # 240 m vs 480 m product ranking (decision 018): coverage counts, training-free r / AUC at both levels, paired change in product − AlphaEarth → results/scale_240/
│       ├── results_table.py         # One poster results table (block × fire × product × metric) read from results/, with a self-check (#101); seven-fire medians, stress and fire-year-new blocks (023) → results/poster_table/
│       ├── check_a480.py            # a480 AE/NDVI/TESSERA/Clay/s2a coverage, n_pixels, Camp maps + go/no-go panel, r vs dNBR; --ndvi-range / --ndvi-range-report: NDVI out-of-range sensitivity (#95)
│       └── plot_extraction_paths.py # How AE / TESSERA / Clay pixels reach the grid
│
├── notebooks/                       # Exploration only
│
└── data/                            # Gitignored; shared by all worktrees (as is results/, via symlink)
    ├── raw/        (fire_perimeters/, mtbs_fire_severity/, ndvi/, {product}_a480/, clay_embeddings/ (local Zarr copies), responders/camp_fire/sbs.tif and ravg_bundle/ (RAVG per-fire bundle, by hand; never in mtbs_fire_severity/) (020))
    ├── interim/    (per-step cache: {model}/{fire}_cosine.parquet, mtbs/{fire}_severity.parquet, mtbs/{fire}_severity_a480.parquet, severity_a480/{fire}_primary.parquet and {fire}_{pre}_{post}.parquet for fire-year pairs)
    └── processed/  (grid/{fire}_a480.parquet and {fire}_a240.parquet (2 × 2 children, decision 018); {alphaearth,ndvi,tessera,clay}/{fire}_{year}_a240.parquet for the primary years; alphaearth/, tessera/, tessera_v1/, ndvi/, s2a/ (same-scene S2 indices, primary pairs), clay/ (recipe A), clay_b/ (Camp recipe B): one parquet per fire × year; clay_event/ (Camp event-timed pair: pre/post, not years); s2_label/ (label-date S2 on MTBS's scene dates, keyed by scene year: Woolsey NDVI 2017, 2018 (019); Marshall NBR + NDVI 2019, 2022 (#118)), responders/ (camp_fire_{sbs,ravg}_a480.parquet: BAER SBS classes; RAVG mean CBI, mean dNBR and CBI-4 classes per tile; 020) and water/ ({fire}_a480.parquet, WorldCover water share, stress fires; 019), developed/ (camp_fire_a480.parquet, NLCD 2016 developed share; 022); clay_inputs/ and clay_embeddings/ manifests)
```

Results (`src/analysis/results/`, `results/`) are gitignored; poster figures that must be versioned go in `assets/`.

---

## Language and Tooling

- **Language:** Python 3.12+
- **Package manager:** Poetry (`pyproject.toml` is the single source of truth)
- **Key runtime dependencies:** `geopandas`, `pandas`, `earthengine-api`, `geotessera`, `rasterio`, `numpy`, `shapely`, `scikit-learn`
- **Dev dependencies:** `jupyter`
- **Linting/formatting:** ruff (not yet configured, use when adding)
- **Testing:** pytest — no tests yet; when added place in `tests/`, mirror `src/` structure

---

## Development Conventions

### Project setup

```shell
poetry install              # Install all dependencies
poetry install --with dev   # Include dev dependencies (jupyter)
eval $(poetry env activate)  # Activate the virtual environment (Poetry 2 has no `poetry shell`)
```

### Running scripts

Scripts use `sys.path.insert` to import from `src/constants.py` and `src/utils.py` — always run from the project root:

```shell
python src/data/create_fire_geos.py                                   # perimeters + bboxes
python src/data/extract_ae_embeddings.py camp_fire                    # AlphaEarth → Drive
python src/data/ingest_alphaearth.py --input-dir data/raw/alphaearth --output-dir data/processed/alphaearth
python src/data/export_ndvi.py                                        # NDVI → Drive
python src/data/ingest_ndvi.py --input-dir data/raw/ndvi --output-dir data/processed/ndvi
python src/run_rq1.py --fire camp_fire --model tessera                # RQ1 Steps 1–4 (legacy 500 m)
python src/data/export_a480.py                                        # AE + NDVI on a480 → Drive (--verify, --dry-run, --status)
python src/data/ingest_a480.py --download --staging                   # Drive CSVs → data/interim/a480_staging/
python src/analysis/check_a480.py --staging                           # check the staged run, then:
python src/data/ingest_a480.py --force                                # replace data/processed/{alphaearth,ndvi}/*_a480
python src/analysis/check_a480.py                                     # coverage + sanity plots → results/a480_checks/
python src/analysis/check_a480.py --staging --fire cameron_peak_fire moose_fire schneider_springs_fire   # held-out coverage only (014) → results/a480_checks/held_out/staging/
python src/analysis/check_a480.py --staging --fire woolsey_fire shovel_creek_fire   # stress fires, coverage only (019) → results/a480_checks/stress/staging/
python src/data/export_a480.py --product s2_label --fire woolsey_fire  # Woolsey label-date S2 NDVI (019 reference row) → s2_label/woolsey_fire_{2017,2018}_a480
python src/data/export_a480.py --product s2_label --fire marshall_fire --years 2019 2022   # Marshall label-date S2 NBR + NDVI (#118); then ingest_a480.py --product s2_label --fire marshall_fire --years 2019 2022 --download
python src/data/export_a480.py --water --fire woolsey_fire            # WorldCover water share per tile (019), interactive → data/processed/water/{fire}_a480.parquet
python src/data/export_a480.py --developed --fire camp_fire          # NLCD 2016 developed share (classes 21–24) per tile (022), interactive → data/processed/developed/
python src/analysis/zonal_severity_a480.py                            # MTBS labels on a480 → interim/mtbs/{fire}_severity_a480.parquet
python src/analysis/severity_a480.py                                  # severity r + CIs, class tables, old vs new, figures → results/severity_a480/ (~2.5 min)
python src/analysis/severity_a480.py --cloud-check                    # Clay cloud check (#69): r without Clay-cloudy tiles, plain and 2.56 km neighbourhood → cloud_check.{csv,md} (~30 s)
python src/data/extract_tessera_embeddings.py --staging --check-tile auto   # TESSERA on a480 → data/interim/a480_staging/tessera/
python src/data/extract_tessera_embeddings.py --product tessera_v1 --fire dixie_fire --years 2020 2022 --staging   # legacy v1.0 model
python src/analysis/check_a480.py --staging                           # coverage, Camp maps, primary-pair r vs dNBR
python src/data/export_s2_clay.py --inventory                         # Clay recipe A clear-date inventory (decision 003)
python src/data/export_s2_clay.py --export --fire camp_fire --recipe A B   # S2 GeoTIFFs → gs://geo-embeddings-clay-usw1/s2_composites/
python src/data/export_s2_clay.py --status | --manifest | --quicklooks
python src/data/export_s2_clay.py --inventory --fire held_out          # held-out fires (014) → results/clay_inputs/inventory_*_held_out.csv
python src/data/export_s2_clay.py --export --fire held_out --recipe A  # recipe A only, skips a fire where A does not qualify
python src/data/export_s2_clay.py --inventory --fire stress            # stress fires (019) → results/clay_inputs/inventory_*_stress.csv
python src/data/export_s2_clay.py --export --fire stress --recipe A    # Woolsey 2018/2019, Shovel Creek 2020/2022 (#114)
python src/data/ingest_clay.py --fire woolsey_fire shovel_creek_fire --download --prune --check-tile   # → clay/{fire}_{year}_a480.parquet
python src/data/export_s2_clay.py --event-inventory --fire camp_fire       # event-timed pair dates (decision 016) → results/clay_inputs/event_*.csv
python src/data/export_s2_clay.py --export --fire camp_fire --recipe Epre Epost   # refuses if a 016 stop-and-ask flag fired
python src/analysis/block_cv.py --product alphaearth                  # PCA + block CV + leave-one-fire-out → results/block_cv/alphaearth/ (saves parts/ per fire)
python src/analysis/block_cv.py --product clay --stage within --fires dixie_fire &   # Clay (~13 h): split into processes (gotchas) ...
python src/analysis/block_cv.py --product clay --stage within --fires creek_fire hermits_peak_fire marshall_fire camp_fire &
python src/analysis/block_cv.py --product clay --stage lofo &
python src/analysis/block_cv.py --product clay --resume               # ... then assemble the saved parts (seconds); --resume also restarts a crashed run
python src/analysis/beyond_ndvi.py                                    # Q1 + Q2 beyond-NDVI tables and figures → results/beyond_ndvi/ (~5 min without Clay; ~7 h with Clay, mostly its 4,096-dim check)
python src/data/export_a480.py --product s2a                          # same-scene S2 NBR/NDVI (decision 015) → Drive; --verify --fire camp_fire --years 2019
python src/data/ingest_a480.py --product s2a --download               # → data/processed/s2a/{fire}_{year}_a480.parquet (10 primary fire-years)
python src/analysis/beyond_ndvi.py --baseline s2a_nbr --features mean --out-dir results/beyond_ndvi_s2a_nbr     # decision 015 control (never write results/beyond_ndvi/)
python src/analysis/beyond_ndvi.py --baseline s2a_ndvi --features mean --out-dir results/beyond_ndvi_s2a_ndvi
python src/analysis/beyond_ndvi.py --baseline ndvi --also-cover s2a --features mean --out-dir results/beyond_ndvi_s2a_landsat   # Landsat reference on the reduced set
python src/analysis/extent_a480.py                                    # extent AUC tables and figures → results/extent_a480/ (~1 min; needs block_cv results in results/block_cv/)
python src/analysis/extent_a480.py --reference s2a_nbr --out-dir results/extent_a480_s2a_nbr     # #133 (talk only): S2 ΔNBR extent reference row on 015's reduced set (out-dir must be extent_a480_s2a*)
python src/analysis/extent_a480.py --reference s2a_ndvi --out-dir results/extent_a480_s2a_ndvi   # #133: S2 ΔNDVI on the same tiles
python src/analysis/extent_a480.py --also-cover s2a --out-dir results/extent_a480_s2a_landsat    # #133: Landsat ΔNDVI + embeddings on the same reduced set
python src/analysis/check_a480.py --ndvi-range                        # #95: tiles with an NDVI tile mean outside [−1, 1] (primary pair), counted per analysis set, five + held-out fires → results/ndvi_range/{counts,tiles}.csv
python src/analysis/beyond_ndvi.py --ndvi-range-screen --features mean --out-dir results/beyond_ndvi_ndvi_screen   # #95 sensitivity: those tiles out of NDVI coverage (out-dir must be *ndvi_screen*; also extent_a480.py)
python src/analysis/check_a480.py --ndvi-range-report                 # #95: every *_ndvi_screen run vs its headline folder, ΔNDVI medians, Q2 flips → results/ndvi_range/report.md
python src/analysis/fire_year_a480.py                                 # fire-year (E0) pairs vs primary, severity + extent → results/fire_year_a480/ (~5 min)
python src/analysis/fire_year_a480.py --check                         # five fires + 021's difference (iv), compared with results/fire_year_a480/ → results/fire_year_new/check/ (~6 min)
python src/analysis/fire_year_a480.py --fire-set new --dry-run       # 021 inputs: tile and group counts per pair, n_pixels only, writes nothing
python src/analysis/fire_year_a480.py --fire-set new                 # THE 021 run (held-out + stress fires): once, after `accept 021` and #113's run → results/fire_year_new/ + assets/talk/fire_year_e0_share.png
python src/analysis/fire_year_a480.py --fire-set new --figures-only  # redraw the 021 figures (incl. the talk figure) from the saved CSVs; recomputes nothing
python src/analysis/fire_year_a480.py --fire-set new --buckets       # 021 addendum: Δr medians by ignition-share third + Spearman ρ, from the saved CSVs → results/fire_year_new/addendum_*.csv
python src/analysis/check_a480.py --fire woolsey_fire shovel_creek_fire --out-dir results/fire_year_new/a480_checks/stress   # coverage incl. the 021 years, without touching #112's checks
python src/analysis/severity_a480.py --pair e0_e_plus1 --out-dir results/severity_a480_e0_e_plus1   # one fire-year pair, full 009 outputs (also extent_a480.py)
scripts/clay-vm create && scripts/clay-vm push && scripts/clay-vm setup     # GPU VM (costs money; 6 h hard stop)
scripts/clay-vm ssh "cd ~/geo-embeddings && ~/clay-env/bin/python src/data/clay_inference.py --fire camp_fire --years 2018 2019 --recipe A B"
scripts/clay-vm ssh "cd ~/geo-embeddings && ~/clay-env/bin/python src/data/clay_inference.py --manifest"   # or --check (seams + PCA png)
scripts/clay-vm stop                                                       # after every run; `delete` after the last
python src/data/ingest_clay.py --fire camp_fire --download --check-tile   # Clay patches → a480 (local copy in data/raw/clay_embeddings/)
python src/data/ingest_clay.py --download --prune --check-tile            # every run; delete each local map after it passes
python src/data/ingest_clay.py --report                                   # coverage per fire-year (short tiles, nodata, QA)
scripts/clay-vm ssh "cd ~/geo-embeddings && ~/clay-env/bin/python src/data/clay_inference.py --fire camp_fire --years 2018 --recipe Epre Epost"   # event pair
python src/data/ingest_clay.py --fire camp_fire --years 2018 --recipe Epre Epost --download --check-tile   # → clay_event/camp_fire_{pre,post}_a480.parquet
python src/analysis/clay_event_camp.py                                    # event vs summer pair → results/clay_event/ + assets/poster/clay_event_camp_fire.png
python src/data/responders.py --download --check-tile auto               # BAER SBS export + RAVG bundle (by hand, raw/responders/camp_fire/ravg_bundle/) → data/processed/responders/ (020)
python src/analysis/clay_event_responders.py --labels-only               # label vs label agreement and tile counts (no distances; allowed before accept)
python src/analysis/clay_event_responders.py                             # event and summer pairs vs SBS / RAVG CBI / RAVG dNBR / MTBS → results/clay_event_responders/ (refuses until 020 is Accepted)
python src/analysis/recovery_a480.py                                     # Camp recovery teaser (022): curves, burned − control, remaining share → results/recovery_a480/ + assets/poster/recovery_camp_fire.png (~10 s; needs --developed first)
python src/analysis/held_out.py --check                                  # five-fire self-check + Camp rehearsal → results/held_out/check.csv, check_run/ (no held-out data)
python src/analysis/held_out.py --dry-run                                # held-out inputs: coverage and class counts only, writes nothing
python src/analysis/held_out.py                                          # THE held-out run (014, 017): once → results/held_out/; a bug-fix rerun needs --rerun-reason
python src/analysis/held_out.py --fire-set stress --check               # 019 code path on Marshall + Hermits Peak vs 013's saved AUCs; rehearsal → results/stress_fires/check_run/ (no stress data)
python src/analysis/held_out.py --fire-set stress --dry-run             # stress inputs: groups with and without the water rule, class counts; writes nothing
python src/analysis/held_out.py --fire-set stress                       # THE stress run (019): once, after every product or the 5 Dec cut-off → results/stress_fires/ + assets/talk/stress_fires_auc.png
python src/analysis/held_out.py --fire-set ndvi_severity --check        # 023: reproduces 011's Q1 ΔNDVI r at the five fires → results/ndvi_severity/check/
python src/analysis/held_out.py --fire-set ndvi_severity --dry-run      # held-out tile counts: shared, with NDVI, dropped; writes nothing
python src/analysis/held_out.py --fire-set ndvi_severity                # THE 023 run (done 2026-12-04): training-free ΔNDVI severity r, held-out fires, once → results/ndvi_severity/
python src/analysis/marshall_label_date.py                              # #118 (talk only): Marshall label-date ΔNDVI / ΔNBR (MTBS's March scenes) beside Landsat ΔNDVI, July S2 ΔNDVI / ΔNBR and the embeddings on one tile set; self-check vs 013 and #134 → results/marshall_label_date/ (seconds)
python src/analysis/held_out.py --predictions                           # #130 (014 exception, user OK 2026-12-04): refit the held-out severity models, reproduce trained.csv to 1e-9, then per-tile predictions + slopes → results/held_out_predictions/
cd docs/agu/talk && npm install && node build.js                         # both talk decks (#35): agu26_talk.pptx (master) + agu26_geoburst.pptx (GeoBurst); `node build.js master|geoburst` for one. Speaker notes put internal refs in [[...]], stripped from the decks; render: FONTCONFIG_FILE=fonts.conf soffice --headless --convert-to pdf agu26_geoburst.pptx
poetry run python docs/agu/talk/greenness_fails.py <cb_2018_us_state_20m.shp>   # appendix figures: grass-fire map, Marshall tile ranks (reproduces #133's AUCs)
poetry run python docs/agu/talk/fire_map.py <states.shp> docs/agu/poster/img/fire_map.png 14 320   # poster fire map (larger labels, 300+ dpi printed)
poetry run python docs/agu/poster/marshall_poster.py                     # poster Marshall extent maps (reproduces results/extent_a480 AUCs)
cd docs/agu/poster && python3 motif.py && node build_poster.js          # AGU26 poster, 36 × 24 in (#34) → agu26_poster.pptx; print PDF: FONTCONFIG_FILE=$PWD/../talk/fonts.conf soffice --headless --convert-to pdf --outdir render agu26_poster.pptx
gs -q -o render/agu26_poster_cmyk.pdf -sDEVICE=pdfwrite -sColorConversionStrategy=CMYK -dProcessColorModel=/DeviceCMYK -dPDFSETTINGS=/prepress -dAutoRotatePages=/None render/agu26_poster.pdf   # (in docs/agu/poster) CMYK copy for print shops that ask for it; layout keeps a 1 in safe zone, images 300 dpi
python src/analysis/results_table.py                                     # every poster number, read from results/ → results/poster_table/results_long.csv + results_wide.md; self-check (--check re-checks only). Writes the SHARED table: test with --out-dir <scratch>
python src/analysis/results_table.py --baseline OLD/results_long.csv    # also require every row of an earlier table to be unchanged byte for byte
# 240 m level (#104, decision 018): every script defaults to 480 m and is unchanged there; --level 240 writes *_a240 files beside the a480 ones
python src/grid.py --size 240 --subdivide-from 480                       # → grid/{fire}_a240.parquet (2 × 2 children, nesting checked)
python src/analysis/zonal_severity_a480.py --level 240                   # → interim/mtbs/{fire}_severity_a240.parquet
python src/data/export_a480.py --level 240 --check-level --fire camp_fire   # 40 tiles vs the 480 m code path, then:
python src/data/export_a480.py --level 240                               # AE + NDVI, primary years: 10 tasks (one per fire part) → Drive a240/; --status
python src/data/ingest_a480.py --level 240 --download                    # waits on fires whose parts are incomplete
python src/data/extract_tessera_embeddings.py --level 240 --check-tile auto
python src/data/ingest_clay.py --level 240 --download --prune --check-tile
python src/analysis/scale_240.py --counts-only                           # coverage and tile counts at both levels (no metrics)
python src/analysis/scale_240.py                                         # Tier 1 readout → results/scale_240/; refuses until 018 is Accepted
python src/analysis/scale_240.py --tier2                                 # Tier 2 LOFO (k = all, mean) → results/scale_240/tier2_*; skips saved parts (~50 min without Clay)
python src/analysis/scale_240.py --tier2 --models clay ndvi+clay         # Clay's two models (~50 min; memory-heavy, do not run beside other Clay jobs); --tier2-assemble rebuilds tables from parts
```

### Code style

- Follow PEP 8
- Use type hints for function signatures
- `snake_case` for functions and variables, `PascalCase` for classes
- Keep modules focused and small — prefer editing existing files over creating new ones

---

## Key Files to Know

| File | Purpose |
|------|---------|
| `docs/plans/2026-12-conference.md` | Active workplan: scope, workstreams, timeline, pending decisions |
| `docs/gotchas.md` | Known pitfalls (read before data work) |
| `src/constants.py` | `FIRES` (the five), `HELD_OUT_FIRES` (014), `ALL_FIRES`, all path/model/grid constants (incl. `DATA_ROOT`, `INTERIM_DIR`, `EXPECTED_N_PIXELS`); settings `GEO_EMBEDDINGS_DATA_ROOT` and `GEE_PROJECT` from the environment or the main checkout's gitignored `.env` (`.env.example`), `DATA_ROOT` defaulting to the main checkout's `data/` from any worktree |
| `src/utils.py` | `get_utm_epsg()`, `pre_years()`, `post_years()`, `fire_year_pairs()` (primary, E−1→E0, E0→E+1; decision 002) |
| `src/grid.py` | Canonical grid: `make_grid()`, `load_grid()`, `grid_to_crs()`, MTBS alignment check |
| `src/run_rq1.py` | RQ1 orchestrator (Steps 1–4; legacy 500 m, see `severity_a480.py`) |
| `src/data/extract_ae_embeddings.py` | GEE tile grid + Drive export (AlphaEarth) |
| `src/data/extract_tessera_embeddings.py` | TESSERA streamed from the pinned Zarr dataset (`TESSERA_PRODUCTS`) → a480 parquet with decision 005 stats; a grid spanning two UTM zones (Moose) is read from both, each pixel from its own zone (#83) |
| `src/analysis/zonal_severity.py` | MTBS severity per tile (borrows the AlphaEarth grid; legacy) |
| `src/analysis/zonal_severity_a480.py` | MTBS severity and extent labels on the a480 grid (decision 007) |
| `src/analysis/severity_a480.py` | Severity metrics on a480 (decision 009): per-tile table, Pearson/Spearman with spatial block-bootstrap CIs, class AUC, old vs new. Replaces the legacy `cosine_distance` → `correlate` → `visualize` chain |
| `src/analysis/extent_a480.py` | Extent metrics (decision 013): groups from `block_cv.tile_table()`, training-free cosine-distance AUC (burned, low-severity burned, partly burned, with other-fire controls) on the shared tiles with block-bootstrap CIs and paired differences, ΔNDVI reference, Clay cloud check, trained LOFO/block-CV AUC read from `results/block_cv/`. `--reference s2a_nbr|s2a_ndvi` (#133, talk only): the reference row becomes same-scene S2 ΔNBR / ΔNDVI loss (015's `s2a/`); that run, or `--also-cover s2a`, scores every row on 015's reduced set (embeddings + Landsat NDVI + s2a), no trained or sensitivity rows, out-dir `extent_a480_s2a*` only |
| `src/analysis/fire_year_a480.py` | Fire-year condition (decision 002): primary, E−1→E0 and E0→E+1 pairs for AlphaEarth and TESSERA on one cross-pair tile set and one control window per fire; severity r and extent AUC with paired block-bootstrap differences (pair − primary, TESSERA − AlphaEarth, difference in differences) and the pre-registered verdict. Reuses `severity_a480.build_tiles(pair=…)` and `extent_a480.add_groups(window=…)`. `--fire-set new` (decision 021): the same rules on the held-out and stress fires plus difference (iv) r(E0→E+1) − r(E−1→E0), 021's readout (017's rule at held-out fires, one-way at stress fires), 019's water rule, the nine-fire talk figure; run once (refuses before `accept 021`, before #113's run log, and a second run without `--rerun-reason`); `build_tiles(write=False)`, writes only `results/fire_year_new/` |
| `src/data/export_s2_clay.py` | Sentinel-2 Clay input imagery: frame, cloud + smoke mask, recipe A/B, manifest (decision 003) |
| `src/analysis/block_cv.py` | Evaluation framework (decision 004): `tile_table()` (labels, coverage, other-fire controls), `change_data()`, block folds, leave-one-fire-out |
| `src/analysis/beyond_ndvi.py` | Beyond-NDVI test (decision 011): Q1 r of cosine distance and ‖d‖ with NDVI loss (block-bootstrap CIs); Q2 ΔNDVI alone vs embedding alone vs ΔNDVI + embedding PCs on the same tiles and folds, gain with paired block-bootstrap CIs, LOFO + within fire. `--baseline s2a_nbr/s2a_ndvi`, `--also-cover s2a`, `--features mean`: the same-scene S2 control (decision 015) |
| `src/analysis/held_out.py` | Held-out evaluation (decisions 014, 017): `block_cv.fit_apply` trains 004 / 011 models on the five fires (inner CV leaves one training fire out) and applies them once to each held-out fire; training-free r / AUC via `severity_a480` and `extent_a480`; replication readout (agrees / not shown / disagrees); writes only `results/held_out/` and refuses to overwrite a finished run. `--fire-set stress` (019, #113): training-free only; water rule, shared set incl. NDVI, D(p) = AUC(p) − AUC(ΔNDVI) with paired CIs, ΔNDVI gate band, 017 reading, NDVI mechanism table, Marshall reference row, Woolsey label-date row; writes only `results/stress_fires/` and the talk figure. `--fire-set ndvi_severity` (023): training-free ΔNDVI severity r (NDVI loss vs dnbr_mean, 009's bootstrap) on the shared set ∩ NDVI tiles of the held-out fires; `--check` reproduces 011's Q1 at the five fires; refuses before `accept 023` and a second run without `--rerun-reason`; writes only `results/ndvi_severity/`. `--predictions` (#130, an exception to 014's "test once" approved 2026-12-04): refits the 004 severity models of the held-out run through the same functions, checks every severity row of `results/held_out/trained.csv` to 1e-9 and only then writes per-tile observed / predicted dNBR (k = all, shared tiles), OLS slopes and quick-look PNGs; writes only `results/held_out_predictions/` |
| `src/analysis/results_table.py` | The poster results table (#101, epic #27): reads the CSVs of 002, 004, 009, 011, 013–017 into `results/poster_table/results_long.csv` (block, fire, product, metric, value, lo, hi, n, source, decision) and `results_wide.md`. Computes only medians over fires: 5 and 4 large; plus, per decision 023, block `seven-fire` (`median_7_large`), 16 medians of training-free metrics (severity r and ρ, extent AUC burned and test A × AlphaEarth, TESSERA, Clay, ΔNDVI) over the 4 large and 3 held-out fires, written only once 023 is Accepted and `results/ndvi_severity/run_log.csv` exists. Per-fire blocks `stress` (019) and `fire-year-new` (021) have no medians. `lofo_severity_r`'s ΔNDVI column is the trained one-predictor r; the training-free one is `severity_r` (five fires: 011 Q1; held out: `results/ndvi_severity/`). Self-check: every cell re-read from its source, every median recomputed from its fire list (none with Marshall or a stress fire beyond the five-fire median), medians match `block_cv` / `q2_summary` and the plan; `--baseline` checks earlier rows are unchanged. Writes nothing else |
| `src/analysis/clay_event_camp.py` | Event-timed Clay pair at Camp (decision 016): `clay_event` vs `clay` on the same tiles, severity r and extent AUC with paired differences, control-referenced contrast, cloud check, poster panel |
| `src/analysis/clay_event_responders.py` | Decision 020 (talk only): both Camp Clay pairs scored against BAER SBS (main), RAVG CBI, RAVG dNBR and MTBS on 016's tiles with every label; Spearman ρ main, one shared block bootstrap so event − summer and label − label differences are paired; readout (a)–(c) in 017's words, (d)–(e) reported. Builds the per-tile table in memory (`build_tiles(write=False)`) and checks it reproduces 016's r |
| `src/analysis/recovery_a480.py` | Camp recovery teaser (#102, decision 022; Experiment 3): cosine distance from the 2018 embedding (AlphaEarth, TESSERA v1.1) and NDVI loss from 2018, each year 2019–2024, on one fixed tile set; medians by `dnbr6_mode` class vs 013's clean controls (other-fire window 2018–2024, reburned tiles excluded) with paired 5.76 km block-bootstrap CIs; burned − control and its remaining share of 2019; all tiles and without NLCD developed tiles. Descriptive, no product ranking |
| `src/analysis/scale_240.py` | 240 m scale comparison (decision 018): the 480 m shared set and its 240 m children, one paired 5.76 km block bootstrap for both levels, change in TESSERA − AlphaEarth and Clay − AlphaEarth from 480 to 240 m read as agrees / not shown / disagrees. Switches `severity_a480` and `block_cv` with their `use_level()` and restores 480 m; refuses metrics until 018 is Accepted |
| `src/data/clay_inference.py` | Clay v1.5 on the GPU VM: 64 px chip step, Hann blend, nodata rule, Zarr patch maps + manifest in `clay_embeddings/` (decision 010) |
| `src/data/ingest_clay.py` | Clay patches → a480 tiles (decisions 001, 005): centre-in mean/std/min/max, QA column (`clear_frac` A / `n_obs_mean` B), `n_nan_patches`, one-tile numpy check |
| `scripts/clay-vm` | The only way to make the Clay VM: bakes in `--max-run-duration=6h` → STOP and the size limits |

---

## Tile Grid

**Canonical grid** (`docs/decisions/001-canonical-grid.md`, `src/grid.py`): 480 m tiles on the MTBS pixel lattice in EPSG:5070, corners at `15 + 480·k`, `tile_id = a480_{ix}_{iy}` from the global lattice, covering every tile within 2 km of the perimeter. Grid files: `data/processed/grid/{fire}_a480.parquet`. New per-tile outputs follow the output contract in decision 001 (`{product}/{fire}_{year}_a480.parquet`, one row per grid tile, `n_pixels`, unweighted centre-in mean), plus per-dimension std, min and max of the same pixels (decision 005). Load the grid with `grid.load_grid(fire)`; never build a grid inside an extractor.

**Legacy grids** (the 500 m outputs, kept for comparison): `tile_id = {fire}_500_{col}_{row}` counted from each grid's own origin. AlphaEarth, NDVI and MTBS severity share one degree-based grid; TESSERA's 500 m files have their own per-fire UTM grid, are **misregistered** against the others, and come from the v1.0 model, not the pinned v1.1 (see `docs/gotchas.md`). Do not join products on `tile_id` across different grids.

---

## Temporal Alignment & Embedding Resolution

AlphaEarth and TESSERA produce **annual** (calendar-year) embeddings. For fires that ignite mid-year, the fire-year (E0) embedding mixes pre- and post-fire conditions. The primary pairs avoid the fire year. Knezevic et al. (arXiv 2609.25731) find TESSERA's E0 embedding separates burned from unburned best, so pairs that include E0 are run as a sensitivity condition (decision 002, `docs/decisions/002-fire-year-condition.md`; `src/analysis/fire_year_a480.py`); primary pairs stay the headline. Result: in change pairs, E0 lowers TESSERA's severity r at every large fire; this scores a different readout from Knezevic et al. (single-year E0 input, burned vs unburned) and does not contradict it. Clay embeds a single image, so its "year" is a composite we define (decision 003).

### Primary Year Pairs

| Fire | Ignition | Embed Pre | Embed Post |
|------|----------|-----------|------------|
| Camp | Nov 2018 | 2018 | 2019 |
| Creek | Sep 2020 | 2019 | 2021 |
| Dixie | Jul 2021 | 2020 | 2022 |
| Marshall | Dec 2021 | 2020 | 2022 |
| Hermits Peak | Apr 2022 | 2021 | 2023 |
| *Cameron Peak (held out)* | Aug 2020 | 2019 | 2021 |
| *Moose (held out)* | Jul 2022 | 2021 | 2023 |
| *Schneider Springs (held out)* | Aug 2021 | 2020 | 2022 |

### Sensitivity Analysis (±1 Year)

| Fire | Primary | Sensitivity pairs |
|------|---------|-------------------|
| Camp | 2018 → 2019 | (2017→2019), (2017→2018), (2018→2020) |
| Creek | 2019 → 2021 | (2019→2022), (2020→2021) |
| Dixie | 2020 → 2022 | (2019→2022), (2020→2023) |
| Marshall | 2020 → 2022 | (2021→2022), (2020→2023) |
| Hermits Peak | 2021 → 2023 | (2020→2023), (2021→2024) |

### Camp Fire: late-season fire-year test

Camp Fire (Nov 2018) is ~83% pre-fire in the 2018 annual composite. Comparing `cos_dist(2017→2018)`, `cos_dist(2017→2019)`, and `cos_dist(2018→2019)` tests how strongly a late-year fire shows up in an annual embedding.

---

## Notes for AI Assistants

- Scripts in `src/data/` and `src/analysis/` are run directly (not installed as a package). Each uses `sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))` to import from `src/constants.py` and `src/utils.py`. `src/run_rq1.py` uses one level up.
- Always read existing files before editing. Understand the pattern before adding to it.
- `FIRES` in `constants.py` is the single source of truth for fire metadata. Do not hardcode fire names or years in scripts — look them up from `FIRES`.
- **Held-out fires (decision 014)** are in `HELD_OUT_FIRES`, so every `list(FIRES)` default stays the five. `ALL_FIRES = {**FIRES, **HELD_OUT_FIRES}` is for looking up a fire key: setup and data scripts (`create_fire_geos`, `grid`, `zonal_severity_a480`, `export_a480`, `ingest_a480`, `extract_tessera_embeddings`, `export_s2_clay`, `clay_inference`, `ingest_clay`) accept held-out keys by name and still default to the five. Analysis scripts (`severity_a480`, `extent_a480`, `fire_year_a480`, `block_cv`, `beyond_ndvi`) and the legacy 500 m scripts accept only the five. `held_out.py` is the analysis entry point for held-out keys (it calls those scripts' functions, with `build_tiles(write=False)`, and writes only `results/held_out/`); the one exception is `fire_year_a480.py --fire-set new` (decision 021), which runs the fire-year pairs on the held-out and stress fires once, the same way, into `results/fire_year_new/`. `check_a480 --fire <held-out keys>` runs the coverage checks only (no change maps, no r vs dNBR: 014 rule 3) into `results/a480_checks/held_out/`; its default is the five. `FIRE_YEAR_CONFIG`, `FIRE_EVENT_IDS` and `CLAY_TARGET_DATE` hold all eight fires for lookups: iterate over `FIRES`, never over them. Held-out and stress fires have their primary-pair years plus E0 (Woolsey: E−1 = 2017) for 021's fire-year pairs; `all_years` lists them, and only 021's run reads the extra years.
- **Stress-test fires (decision 019)** follow the same pattern in `STRESS_FIRES`: `ALL_FIRES = {**FIRES, **HELD_OUT_FIRES, **STRESS_FIRES}`, the same setup and data scripts accept them by name, the analysis CLIs do not. `constants.fire_group(key)` returns `five`, `held_out` or `stress`; `FIRE_GROUPS` maps the last two to their dicts. Group-specific outputs: `check_a480 --fire` → `results/a480_checks/stress/` (coverage only; metrics only in #113's run, 019: `held_out.py --fire-set stress`, the analysis entry point for stress keys, except 021's fire-year pairs in `fire_year_a480.py --fire-set new`), `export_s2_clay --fire stress` → `inventory_*_stress.csv` (recipe A only). `CLAY_TARGET_DATE` holds their 019 targets (Woolsey 15 Jul, Shovel Creek 28 Aug). Two stress-only inputs: `s2_label/` (Woolsey NDVI on MTBS's own 15 Dec 2017 / 2018 scenes, keyed by scene year; `S2_LABEL_DATES`) and `water/` (WorldCover v200 water share per tile, no year; 019's water rule is applied by the analysis, not here).
- `pre_years()` and `post_years()` in `utils.py` derive year lists on demand from `fire['all_years']` and `fire['fire_year']` — do not store them as separate fields.
- `event_id` in each `FIRES` entry starts as `None` and is populated by `create_fire_geos.py` after the first MTBS lookup. Downstream scripts should use the saved GeoJSON, not re-filter MTBS.
- AlphaEarth and NDVI exports go to Google Drive via GEE batch tasks (they can queue for hours); ingest with the matching `ingest_*.py`. TESSERA is streamed from a public Zarr store with geotessera ≥ 0.11 (no tile downloads) and written locally as parquet.
- TESSERA datasets (model runs) are separate feature spaces. `TESSERA_PRODUCTS` in constants maps each output directory to its dataset: `tessera/` is the pinned headline (v1.1 dclimate), `tessera_v1/` the legacy v1.0 model for primary-pair years only. Never compare embeddings across them.
- Analysis steps write intermediate outputs to `data/interim/` (cached per step). If a file exists, the step skips recomputation — use `--force` to override. `data/` and `results/` are shared across worktrees, so do not overwrite outputs another issue depends on.
- Before creating new files, check if an existing module can be extended.
- Update this `CLAUDE.md` whenever the repo structure, tooling, workflow or research design changes.
