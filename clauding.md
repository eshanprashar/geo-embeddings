# clauding.md

A running log of Claude-assisted development sessions — one row per issue closed.

> **Tokens**: Claude Code does not expose per-session token counts directly.
> Fill in from the Anthropic Console usage dashboard after each session,
> or leave as `—` if not tracked.

---

## Issue Log

| Date | Issue | Title | Files Changed | Commit | Tokens |
|------|-------|-------|---------------|--------|--------|
| 2026-02-28 | [#7](https://github.com/eshanprashar/geo-embeddings/issues/7) | refactor: update constants.py with fire-centric metadata | `src/constants.py`, `src/utils.py` (new) | `9d73766` | — |
| 2026-02-28 | [#8](https://github.com/eshanprashar/geo-embeddings/issues/8) | feat: replace create_aois.py with create_fire_geos.py | `src/create_fire_geos.py` (new), `src/create_aois.py` (deleted) | `9a8b148` | — |
| 2026-02-28 | [#9](https://github.com/eshanprashar/geo-embeddings/issues/9) | feat: update extract_ae_embeddings.py for fire-centric workflow | `src/extract_ae_embeddings.py` | `2eb4aec` | — |
| 2026-02-28 | [#10](https://github.com/eshanprashar/geo-embeddings/issues/10) | feat: add extract_tessera_embeddings.py | `src/extract_tessera_embeddings.py` (new), `notebooks/01_ingestion_tessera.ipynb` | `c32774d` | — |
| 2026-03-03 | [#12](https://github.com/eshanprashar/geo-embeddings/issues/12) | refactor: split tessera workflow into download (Mac) and extract (VM) | `src/download_tessera_tiles.py` (new), `src/extract_tessera_embeddings.py` (rewrite) | TBD | — |
| 2026-03-03 | [#13](https://github.com/eshanprashar/geo-embeddings/issues/13) | feat: chunk GEE export by input tile grid to avoid 10MB payload limit | `src/constants.py`, `src/extract_ae_embeddings.py` | TBD | — |
| 2026-03-07 | [#14](https://github.com/eshanprashar/geo-embeddings/issues/14) | refactor: reorganize src/ into data/ and analysis/ subdirectories | `src/data/*`, `src/analysis/*`, `src/run_rq1.py`, `src/constants.py`, `CLAUDE.md` | `034624f` | — |
| 2026-11-13 | [#15](https://github.com/eshanprashar/geo-embeddings/issues/15) | docs: tile-grid figure, glossary, and README data-flow updates | `src/analysis/plot_tile_grid.py` (new), `assets/tile_grid.png` (new), `docs/glossary.md` (new), `README.md`, `CLAUDE.md`, `.gitignore` | `f4b4480` | — |

---

## Change Summaries

### #7 — constants.py refactor + utils.py
- Replaced `AOI_DICT` with `FIRES` dict (Camp, Creek, Dixie, Marshall, Hermits Peak)
- Each fire entry: `incid_name`, `name_match`, `ig_year`, `state`, `burn_bnd_ac_min`, `event_id` (cached), `fire_year`, `all_years`
- `state` used to filter `Event_ID[:2]` in MTBS to avoid cross-state collisions
- `pre_years` / `post_years` derived on demand via `utils.py` helpers, not stored
- Added `FIRE_PERIMETERS_DIR`, `PROCESSED_DIR`, `TESSERA_DIR`, `TESSERA_NUM_BANDS`, `TILE_SIZE_M = 250`, `BBOX_BUFFER_KM = 2.0`
- Renamed `NUM_BANDS` → `AE_NUM_BANDS`
- New `src/utils.py`: `get_utm_epsg()`, `pre_years()`, `post_years()`

### #8 — create_fire_geos.py (replaces create_aois.py)
- Reads MTBS once, filters each fire via state + year + name + optional acreage floor
- Saves `{fire_key}_perimeter.geojson` and `{fire_key}_bbox.geojson` to `data/raw/fire_perimeters/`
- Bbox buffer applied in UTM for metric accuracy (default 2 km)
- Caches resolved `Event_ID` back into `FIRES` dict entry
- Accepts `--fire` to process a single fire; defaults to all five
- `create_aois.py` deleted

### #9 — extract_ae_embeddings.py update
- Replaced `AOI_DICT` with `FIRES`; reads perimeter from saved GeoJSON instead of raw MTBS
- `aoi_key` → `fire_key`; orchestrator renamed to `extract_embeddings_for_fire()`
- Default tile size: 500 m → `TILE_SIZE_M` (250 m)
- `years` defaults to `FIRES[fire_key]['all_years']`; override with `--years`
- Removed file-size guard; Drive export format unchanged

---

### #13 — GEE chunked export for large fires
- Added `GEE_CHUNK_SIZE = 5000` to `constants.py` (tunable in one place)
- `create_tile_grid()` now returns `(ee.FeatureCollection, n_tiles: int)` — Python-side count avoids `.size().getInfo()` round-trip
- When `n_tiles > GEE_CHUNK_SIZE`, `extract_embeddings_for_fire()` splits the **input** tile grid (before `reduceRegions`) into chunks; each chunk is an independent, smaller computation graph
- Chunked exports use **CSV** format (no geometry overhead, easy `pd.concat`)
- Small fires unchanged: single GeoJSON task as before
- Merge chunks locally: `pd.concat([pd.read_csv(c) for c in sorted(glob.glob(...))])`

---

## Gotchas

### geopandas 1.x — `unary_union` → `union_all()`
`GeoSeries.unary_union` was deprecated in geopandas 1.0 in favour of `GeoSeries.union_all()`.
Using the old name without parentheses (e.g. `aoi.geometry.unary_union`) silently returns
the bound method object instead of a geometry, causing downstream `AttributeError: 'function'
object has no attribute 'bounds'`. Always use `union_all()` with parentheses in this codebase.
Fixed in commit `cebdad0` (2026-03-01).

### TESSERA: storage bottleneck — 200GB+ raw tiles vs AE living entirely on GEE
AlphaEarth embeddings never leave Google's infrastructure until the final GeoJSON/CSV export
(a few MB per fire-year). TESSERA tiles must be physically downloaded (~50MB per 0.1° tile),
stored locally, and transferred to the VM before extraction — a major operational difference.

Rough storage budget for all 5 fires × 8 years:
- Each fire bbox spans ~5–50 TESSERA tiles depending on size
- Dixie Fire alone: ~50 tiles × 8 years × 50MB ≈ 20GB raw
- All fires combined: expect **200GB+** in `data/raw/tessera_tiles/`
- Plan for this on the VM before running extract_tessera_embeddings.py

Transfer command (run from local machine after download_tessera_tiles.py):
```bash
gcloud compute scp --recurse \
    "/Users/eshan23/Documents/UChicago Local/coding/alphaearth/geo-embeddings/data/raw/tessera_tiles" \
    tessera-workstation:~/geo-embeddings/data/raw/tessera_tiles/ \
    --zone=us-west1-c
```

### TESSERA: fetch_mosaic_for_region is too heavy — use iter_tiles_in_region + fetch_embeddings
fetch_mosaic_for_region merges all tiles into a single (H, W, 128) array in memory, which
is impractical for large fires and mixes download + processing into one step. The fix is to
use geotessera's lower-level API: iter_tiles_in_region (registry lookup) + fetch_embeddings
(fetches one ~50MB tile at a time). This also enables a clean Mac/VM split:
- Mac runs download_tessera_tiles.py — queries registry, downloads raw tiles to TESSERA_DIR, prints scp command
- VM runs extract_tessera_embeddings.py — offline mode (auto_download=False), processes one tile at a time,
  tracks processed grid cells to avoid double-counting at tile boundaries
See issue [#12](https://github.com/eshanprashar/geo-embeddings/issues/12).

### GEE export fails at 250m tile size — use 500m
AlphaEarth extraction at 250m generates ~9,900 tiles for Camp Fire, exceeding GEE limits on two fronts:
(1) client-side `ee.FeatureCollection` uploads have a practical cap of ~5,000 features;
(2) `reduceRegions` memory scales with `n_tiles × pixels_per_tile × n_bands` —
at 250m that's ~9,900 × 625 × 64 ≈ 396M pixel-band ops per year, hitting "Computed value is too large".
At 500m (~2,475 tiles, 2,500 pixels/tile) both limits are comfortably avoided.
Dixie Fire at 250m would be ~25,000 tiles — even worse.

**Precision trade-off:** each 500m tile aggregates 2,500 pixels vs 625 at 250m, but the loss
is acceptable: embeddings are annual composites (sub-250m variability already smoothed);
MTBS validation is Landsat-derived (~30m) so spatial mismatch exists either way;
recovery trajectories are regional trends. If 250m is ever needed, split the AOI
into spatial quadrants and run 4 separate exports.

`TILE_SIZE_M` reverted to 500 in `constants.py`. See issue [#11](https://github.com/eshanprashar/geo-embeddings/issues/11), commit `3b15ef3`.

### GEE 10MB request payload limit — Python-list chunk, not GEE-side slice
`ee.batch.Export.table.toDrive(...).start()` serializes the entire computation graph
into an HTTP request body. For large fires like Dixie (~17,000 tiles at 500m), this
exceeds GEE's 10MB payload cap even though no data has been computed yet.

**First attempt (wrong):** `tile_grid.toList(n_tiles).slice(start, end)` still serializes
all N features in every chunk's graph because `tile_grid` (an `ee.FeatureCollection` with
all 17K features) is a node in the computation graph for every slice.

**Fix:** Slice the **Python list** of `ee.Feature` objects *before* creating any
`ee.FeatureCollection`. `ee.FeatureCollection(features[start:end])` creates a completely
independent GEE object — no reference to the full 17K list.
`create_tile_grid()` now returns `(features: list[ee.Feature], n_tiles: int)` and the caller
wraps per-chunk. See issue [#13](https://github.com/eshanprashar/geo-embeddings/issues/13).

### AE vs TESSERA embedding schema mismatch — defer to downstream tasks
AE outputs 64 **separate columns** (`A00`…`A63`) because GEE `reduceRegions` names each output
column after the image band. TESSERA outputs a **single `embedding` list column** (128 floats)
because it's built locally in Python. The 7 metadata columns (`fire_key`, `year`, `tile_id`,
`grid_col`, `grid_row`, `centroid_lon`, `centroid_lat`) match exactly.
No fix applied yet — reshape at load time when the downstream analysis pattern is known:
```python
ae_df['embedding'] = ae_df[[f'A{i:02d}' for i in range(64)]].values.tolist()
```

### geopandas geographic CRS centroid warning
Calling `.centroid` on a GeoDataFrame in EPSG:4326 raises a `UserWarning` because planar
centroid calculation is inaccurate on a sphere. For UTM zone inference, use
`total_bounds` midpoint instead — it's arithmetic only, raises no warning, and is accurate
enough for 6-degree UTM band selection. Fixed in `utils.get_utm_epsg()`, commit `d674a72`.

---

### #14 — src/ reorganization + temporal alignment notes in CLAUDE.md
- Moved all 5 data pipeline scripts from `src/` to `src/data/`
- Fixed `sys.path.insert` in all moved scripts to go two levels up (`dirname(dirname(...))`) so they still resolve `constants.py` and `utils.py` at `src/`
- Added `sys.path.insert` to `ingest_alphaearth.py` which previously had none
- Created `src/analysis/` with stubs: `cosine_distance.py`, `zonal_severity.py`, `correlate.py`, `visualize.py`
- Created `src/run_rq1.py` orchestrator stub
- Added `INTERIM_DIR = DATA_ROOT / "interim"` to `constants.py` (caching layer between analysis steps)
- Updated `CLAUDE.md`: new repo structure, updated running instructions, added temporal alignment section with primary year pairs, sensitivity analysis table, Camp Fire contamination test rationale
- VM storage fix: added `TESSERA_ROOT` per environment (`/mnt/tessera-data` on VM, `data/raw/tessera_tiles` locally); `TESSERA_DIR` now derives from `TESSERA_ROOT`

### #15 — tile-grid figure, glossary, README embed
- `plot_tile_grid.py` renders `assets/tile_grid.png` (3 panels): Camp perimeter → 500 m tiles; one Moderate-mode Camp tile that is ~35% High, with 10 m / 30 m pixel anatomy; Dixie AlphaEarth-vs-TESSERA offset for tiles sharing a `tile_id` (up to ~2.5 km)
- Rebuilds the degree grid locally (can't import `extract_ae_embeddings.create_tile_grid`, which needs `ee`); writes to `assets/` because `results/` is gitignored
- `docs/glossary.md`: fire hazard science, remote sensing & data products (MTBS, NDVI, burned-area products, products-at-a-glance table), engineering, modeling & evaluation, business & applications, plus use-case positioning (severity, recovery, pre-fire prediction, timing)
- Session findings, not yet acted on:
  - TESSERA tiles are misregistered against MTBS labels; the best possible r is 0.63 at Dixie, 0.82 at Creek (needs a shared canonical grid)
  - the TESSERA paper (arXiv 2609.25731) finds the fire-year embedding (E0) is the most informative for TESSERA, and our year pairs skip it (proposed: a fire-year condition)

### #10 — extract_tessera_embeddings.py (new) + notebook cleanup
- Fetches full TESSERA mosaic per (fire, year) via `geotessera` — no GEE needed
- Tile grid built in UTM (exact metres) vs. WGS84 degree approximation in AE script
- Pixels sampled from mosaic per tile using `rasterio.transform.rowcol`; zero pixels treated as nodata
- Output: `data/processed/tessera/{fire_key}_{year}.parquet`
- Schema: `fire_key`, `year`, `tile_id`, `grid_col`, `grid_row`, `centroid_lon`, `centroid_lat`, `embedding` (list of 128 floats)
- Notebook: fixed `fire_name` bug, broken column references, hardcoded paths, wrong download dir; updated to new 5-fire list
