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
│   ├── create_fire_geos.py          # Extract fire perimeters/bboxes from MTBS
│   ├── extract_ae_embeddings.py     # AlphaEarth tile extraction via GEE → Drive
│   └── extract_tessera_embeddings.py# TESSERA tile extraction via geotessera → parquet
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
    │   └── tessera_tiles/           # Cached geotessera tile downloads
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

Scripts in `src/` import from `constants.py` and `utils.py` via `sys.path` — always run from `src/` or the project root:

```shell
# Generate GeoJSONs for all fires
python src/create_fire_geos.py

# Extract AlphaEarth embeddings for one fire (exports to Google Drive)
python src/extract_ae_embeddings.py camp_fire

# Extract TESSERA embeddings for one fire (saves locally as parquet)
python src/extract_tessera_embeddings.py camp_fire --years 2017 2018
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
| `src/constants.py` | `FIRES` dict, all path/model/grid constants |
| `src/utils.py` | `get_utm_epsg()`, `pre_years()`, `post_years()` |
| `src/create_fire_geos.py` | MTBS → GeoJSON perimeters and bboxes |
| `src/extract_ae_embeddings.py` | GEE tile grid + Drive export (AlphaEarth) |
| `src/extract_tessera_embeddings.py` | geotessera mosaic → local parquet (TESSERA) |
| `clauding.md` | Log of Claude-assisted issues, commits, and token usage |

---

## Notes for AI Assistants

- Scripts live in `src/` and are run directly (not installed as a package). Use `sys.path.insert` to import from `constants` and `utils`.
- Always read existing files before editing. Understand the pattern before adding to it.
- `FIRES` in `constants.py` is the single source of truth for fire metadata. Do not hardcode fire names or years in scripts — look them up from `FIRES`.
- `pre_years()` and `post_years()` in `utils.py` derive year lists on demand from `fire['all_years']` and `fire['fire_year']` — do not store them as separate fields.
- `event_id` in each `FIRES` entry starts as `None` and is populated by `create_fire_geos.py` after the first MTBS lookup. Downstream scripts should use the saved GeoJSON, not re-filter MTBS.
- AlphaEarth exports go to Google Drive via GEE batch tasks. TESSERA extractions save locally as parquet. Keep these patterns consistent.
- Before creating new files, check if an existing module can be extended.
- Update `clauding.md` at the end of each session with issues closed, commits, and token usage.
- Update this `CLAUDE.md` whenever the repo structure, tooling, or research design changes.
