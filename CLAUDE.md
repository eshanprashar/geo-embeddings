# CLAUDE.md

Guidelines for AI assistants working on the **geo-embeddings** repository.

---

## Project Overview

**geo-embeddings** is a Python research project studying whether foundation model embeddings (AlphaEarth, TESSERA) can serve as universal features for wildfire analysis. Licensed under MIT (Copyright 2026 Eshan Prashar).

**Working title:** *Foundation Model Embeddings as Universal Features for Wildfire Burn Severity: Detection, Prediction, and Recovery*

### Research Design — Three Experiments

**Experiment 1 — Severity Detection (post-fire)**
Compare AlphaEarth vs. TESSERA for mapping burn severity using pre/post cosine distance. Validate against MTBS burn severity labels. Establishes the baseline and contribution is the cross-model comparison at matched spatial resolution (250m tiles).

**Experiment 2 — Severity Prediction (pre-fire)**
Use pre-fire year embeddings as input features; MTBS burn severity as target. Train a simple model (linear probe or random forest) on Camp Fire. Test on Dixie Fire (temporal transfer) and one fire in a different ecosystem (spatial transfer). Benchmark against hand-engineered features from Klimas et al. 2025. Key claim: *foundation model embeddings are a drop-in replacement for bespoke feature engineering in severity prediction, enabling global-scale pre-fire risk assessment.*

**Experiment 3 — Recovery Trajectories**
Track cosine similarity to pre-fire baseline annually from fire year through 2024. Characterize the recovery curve shape (linear, logarithmic, plateau, permanent transformation). Compare embedding-derived recovery rate against NDVI recovery for the same areas. Key claim: *embeddings capture recovery information NDVI alone misses (structure, phenology, moisture, not just greenness).*

### Fires of Interest

| Fire | State | Year | Acres | Role |
|------|-------|------|-------|------|
| Camp | CA | 2018 | 153K | Train (Exp 2), 6-yr recovery anchor (Exp 3) |
| Creek | CA | 2020 | 379K | Cross-fire validation |
| Dixie | CA | 2021 | 963K | Temporal transfer test (Exp 2) |
| Marshall | CO | 2021 | ~6K | Ecosystem transfer test |
| Hermits Peak | NM | 2022 | 341K | Ecosystem transfer test |

All years span 2017–2024 (full AlphaEarth embedding availability).

---

## Repository Structure

```
geo-embeddings/
├── CLAUDE.md                        # This file
├── clauding.md                      # Log of Claude-assisted issue work
├── LICENSE                          # MIT License
├── README.md                        # Project documentation
├── pyproject.toml                   # Poetry dependencies and project metadata
├── poetry.lock                      # Locked dependency versions
├── .gitignore                       # Python-focused gitignore
│
├── src/                             # Source scripts (run directly, not a package)
│   ├── constants.py                 # All shared constants and FIRES dict
│   ├── utils.py                     # Shared helpers (get_utm_epsg, pre/post years)
│   ├── run_rq1.py                   # Orchestrator: runs Steps 1–4 for RQ1
│   │
│   ├── data/                        # Stage 0: Data acquisition & preparation
│   │   ├── create_fire_geos.py      # MTBS → GeoJSON perimeters and bboxes
│   │   ├── extract_ae_embeddings.py # AlphaEarth tile extraction via GEE → Drive
│   │   ├── ingest_alphaearth.py     # GEE Drive exports → standardized parquet
│   │   ├── download_tessera_tiles.py# Pre-download TESSERA tiles (local machine only)
│   │   └── extract_tessera_embeddings.py # geotessera → local parquet (TESSERA)
│   │
│   └── analysis/                    # Stage 1+: Analysis pipeline
│       ├── cosine_distance.py       # Step 1: Pre/post cosine distance per tile
│       ├── zonal_severity.py        # Step 2: MTBS severity per tile (zonal stats)
│       ├── correlate.py             # Step 3: Cosine distance vs severity correlation
│       └── visualize.py             # Step 4: Maps, scatter plots, tables
│
├── docs/
│   ├── glossary.md                  # Project jargon: fire science, data, engineering, modeling, business
│   └── papers/                      # Reference papers
│
├── notebooks/
│   ├── 01_ingestion_AOIs.ipynb      # Exploratory AOI ingestion
│   └── 01_ingestion_tessera.ipynb   # TESSERA mosaic exploration (Camp Fire)
│
└── data/                            # Gitignored
    ├── raw/
    │   ├── fire_perimeters/
    │   │   ├── mtbs_perimeter_data/ # Source MTBS shapefile
    │   │   ├── {fire}_perimeter.geojson
    │   │   └── {fire}_bbox.geojson
    │   └── tessera_tiles/           # Cached geotessera tile downloads (VM: /mnt/tessera-data)
    ├── interim/                     # Per-step cache (cosine, severity parquets)
    │   ├── alphaearth/              # {fire_key}_cosine.parquet
    │   ├── tessera/                 # {fire_key}_cosine.parquet
    │   └── mtbs/                    # {fire_key}_severity.parquet (model-independent)
    └── processed/
        ├── alphaearth/              # Downloaded from Drive after GEE export
        └── tessera/                 # {fire_key}_{year}.parquet
```

---

## Language and Tooling

- **Language:** Python 3.12+
- **Package manager:** Poetry (`pyproject.toml` is the single source of truth)
- **Key runtime dependencies:** `geopandas`, `pandas`, `earthengine-api`, `geotessera`, `rasterio`, `numpy`, `shapely`
- **Dev dependencies:** `jupyter`
- **Linting/formatting:** ruff (not yet configured, use when adding)
- **Testing:** pytest — no tests yet; when added place in `tests/`, mirror `src/` structure

---

## Development Conventions

### Project setup

```shell
poetry install              # Install all dependencies
poetry install --with dev   # Include dev dependencies (jupyter)
poetry shell                # Activate the virtual environment
```

### Running scripts

Scripts use `sys.path.insert` to import from `src/constants.py` and `src/utils.py` — always run from the project root:

```shell
# Generate GeoJSONs for all fires
python src/data/create_fire_geos.py

# Extract AlphaEarth embeddings for one fire (exports to Google Drive)
python src/data/extract_ae_embeddings.py camp_fire

# Ingest AlphaEarth Drive exports to parquet
python src/data/ingest_alphaearth.py --input-dir data/raw/alphaearth --output-dir data/processed/alphaearth

# Extract TESSERA embeddings for one fire (saves locally as parquet)
python src/data/extract_tessera_embeddings.py camp_fire --years 2017 2018

# Run full RQ1 pipeline for a fire/model
python src/run_rq1.py --fire camp_fire --model tessera
```

### Code style

- Follow PEP 8
- Use type hints for function signatures
- `snake_case` for functions and variables, `PascalCase` for classes
- Keep modules focused and small — prefer editing existing files over creating new ones

### Git

- Use conventional commits: `feat:`, `fix:`, `refactor:`, `docs:`
- Always branch from `main`; never push directly to `main`
- Do not commit `.env` files, credentials, or API keys
- Create a GitHub issue before starting work; reference it in the commit message
- Log completed issues in `clauding.md`

---

## Key Files to Know

| File | Purpose |
|------|---------|
| `src/constants.py` | `FIRES` dict, all path/model/grid constants (incl. `INTERIM_DIR`) |
| `src/utils.py` | `get_utm_epsg()`, `pre_years()`, `post_years()` |
| `src/run_rq1.py` | RQ1 orchestrator (Steps 1–4) |
| `src/data/create_fire_geos.py` | MTBS → GeoJSON perimeters and bboxes |
| `src/data/extract_ae_embeddings.py` | GEE tile grid + Drive export (AlphaEarth) |
| `src/data/ingest_alphaearth.py` | GEE Drive exports → standardized parquet |
| `src/data/download_tessera_tiles.py` | Pre-download TESSERA tiles (local machine only) |
| `src/data/extract_tessera_embeddings.py` | geotessera → local parquet (TESSERA) |
| `src/analysis/cosine_distance.py` | Pre/post cosine distance per tile |
| `src/analysis/zonal_severity.py` | MTBS severity per tile via zonal stats |
| `src/analysis/correlate.py` | Cosine distance vs severity correlation |
| `src/analysis/visualize.py` | Maps, scatter plots, summary tables |
| `clauding.md` | Log of Claude-assisted issues, commits, and token usage |

---

## Temporal Alignment & Embedding Resolution

Both models produce **annual** embeddings only. For fires that ignite mid-year, the fire-year embedding is a contaminated composite of pre- and post-fire conditions. We avoid the fire year in pre/post pairs where possible.

### Primary Year Pairs

| Fire | Ignition | Embed Pre | Embed Post |
|------|----------|-----------|------------|
| Camp | Nov 2018 | 2018 | 2019 |
| Creek | Sep 2020 | 2019 | 2021 |
| Dixie | Jul 2021 | 2020 | 2022 |
| Marshall | Dec 2021 | 2020 | 2022 |
| Hermits Peak | Apr 2022 | 2021 | 2023 |

### Sensitivity Analysis (±1 Year)

| Fire | Primary | Sensitivity pairs |
|------|---------|-------------------|
| Camp | 2018 → 2019 | (2017→2019), (2017→2018), (2018→2020) |
| Creek | 2019 → 2021 | (2019→2022), (2020→2021) |
| Dixie | 2020 → 2022 | (2019→2022), (2020→2023) |
| Marshall | 2020 → 2022 | (2021→2022), (2020→2023) |
| Hermits Peak | 2021 → 2023 | (2020→2023), (2021→2024) |

### Camp Fire: Fire-Year Contamination Test

Camp Fire (Nov 2018) is ~83% pre-fire in the 2018 annual composite. Comparing `cos_dist(2017→2018)`, `cos_dist(2017→2019)`, and `cos_dist(2018→2019)` tests how strongly a late-year fire event dominates an annual embedding.

---

## Notes for AI Assistants

- Scripts in `src/data/` and `src/analysis/` are run directly (not installed as a package). Each uses `sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))` to import from `src/constants.py` and `src/utils.py`. `src/run_rq1.py` uses one level up.
- Always read existing files before editing. Understand the pattern before adding to it.
- `FIRES` in `constants.py` is the single source of truth for fire metadata. Do not hardcode fire names or years in scripts — look them up from `FIRES`.
- `pre_years()` and `post_years()` in `utils.py` derive year lists on demand from `fire['all_years']` and `fire['fire_year']` — do not store them as separate fields.
- `event_id` in each `FIRES` entry starts as `None` and is populated by `create_fire_geos.py` after the first MTBS lookup. Downstream scripts should use the saved GeoJSON, not re-filter MTBS.
- AlphaEarth exports go to Google Drive via GEE batch tasks; ingest with `ingest_alphaearth.py`. TESSERA extractions save locally as parquet via `extract_tessera_embeddings.py`. Keep these patterns consistent.
- On the VM, TESSERA tiles are stored at `/mnt/tessera-data` (mounted HDD). `TESSERA_DIR` in constants resolves this automatically per environment.
- Analysis steps write intermediate outputs to `data/interim/` (cached per step). If a file exists, the step skips recomputation — use `--force` to override.
- Before creating new files, check if an existing module can be extended.
- Update `clauding.md` at the end of each session with issues closed, commits, and token usage.
- Update this `CLAUDE.md` whenever the repo structure, tooling, or research design changes.
