# Gotchas

Things that cost time once and will again. Each entry: what bites, why, and what to do. Add an entry whenever a session loses more than a few minutes to something non-obvious.

---

## Grids and labels

### TESSERA tiles are misregistered against MTBS labels
AlphaEarth, NDVI and MTBS severity share one degree-based grid (`zonal_severity.py` borrows the AlphaEarth grid). TESSERA tiles are built on a separate per-fire UTM grid, so the same `tile_id` refers to different ground in the two grids. The offset comes from a different origin, UTM grid-convergence rotation and a ~0.3% scale error between degree and metre cells.

Measured against the MTBS dNBR actually under each TESSERA cell (2026-11-13):

| Fire | Median offset | Median shared ground | Ceiling on r (labels vs true dNBR) |
|---|---|---|---|
| Camp | 161 m | 62% | 0.93 |
| Creek | 436 m | 13% | 0.82 |
| Dixie | 658 m | 0% | 0.63 |
| Marshall | 9 m | 98% | 1.00 |
| Hermits Peak | 140 m | 70% | 0.94 |

So TESSERA correlations before the canonical grid (see `docs/plans/2026-12-conference.md`, decision 001) understate TESSERA, badly at Dixie. Never join two products on `tile_id` unless they were built on the same grid.

### MTBS rasters are CONUS Albers, not UTM or WGS84
MTBS dNBR / RdNBR / dnbr6 GeoTIFFs are in ESRI:102039 (USA Contiguous Albers Equal Area, USGS) with 30 m pixels whose corners sit at 15 m mod 30 (e.g. x = −2,000,015). A tile nests exactly on MTBS pixels only if its size is a multiple of 30 m **and** its corners are at 15 m mod 30 in that CRS. 500 m tiles split MTBS pixels (16.67 per side).

### A rectangle in Albers is not a rectangle in lat/lon or UTM
CONUS Albers (EPSG:5070) is rotated against lat/lon and UTM by the grid convergence, about 15° at the California fires (they sit ~25° west of Albers' central meridian). An Albers-aligned box around a fire has much larger lat/lon bounds than the UTM box in `{fire}_bbox.geojson`: at Dixie, the bbox + 2 km in Albers was 59,768 tiles and stuck out past the downloaded TESSERA tiles. That is why the canonical grid is a 2 km ring around the perimeter (decision 001). When choosing a download or export region for a grid, transform the grid's own geometry, not a box drawn in another CRS.

### MTBS: 0 is a valid dNBR, and dnbr6 is blank outside the perimeter
Camp and Creek dNBR/RdNBR rasters declare no nodata value, and `zonal_severity.py` then treats 0 as nodata. 0 is a legitimate dNBR (no change), so that rule drops real pixels. Continuous dNBR/RdNBR have values across the whole raster footprint, including outside the perimeter; dnbr6 is 0 (unclassified) outside it. Use dNBR for unburned controls, not dnbr6.

### MTBS: −32768 is fill in dNBR at every fire, and no file says so
dNBR declares **no** nodata at any fire, yet every dNBR raster contains −32768 (int16 minimum, MTBS's fill code): 17,828 pixels inside Dixie's grid, three quarters of them at Lake Almanor. RdNBR declares it only at Dixie, Marshall and Hermits Peak. Reading `src.nodata` is therefore not enough: mask −32768 explicitly (`MTBS_FILL`). One fill pixel in a 256-pixel tile moves the mean by 128. dnbr6 class 6 (cloud, shadow, missing data) still carries dNBR values, biased in no consistent direction; decision 007 excludes them (`DNBR6_NON_PROCESSING`).

### Dixie's "clean controls" include other fires
367 of Dixie's 4,513 clean control tiles overlap other MTBS fires from 2020–2021 (Sugar, Sheep, North Complex, Hog), and 420 have `dnbr_mean >= 200`. Embeddings see real change there. Before scoring extent, drop controls that overlap other MTBS perimeters in the pre-to-post window (`MTBS_PERIMETERS`). Camp, Creek, Marshall and Hermits Peak have ≤ 18 such tiles each (decision 007).

---

## Google Earth Engine

### GEE export fails at 250 m tile size — use 500 m (or chunk)
AlphaEarth extraction at 250 m generates ~9,900 tiles for Camp Fire, exceeding GEE limits on two fronts:
(1) client-side `ee.FeatureCollection` uploads have a practical cap of ~5,000 features;
(2) `reduceRegions` memory scales with `n_tiles × pixels_per_tile × n_bands`; at 250 m that's ~9,900 × 625 × 64 ≈ 396M pixel-band ops per year, hitting "Computed value is too large".
At 500 m (~2,475 tiles, 2,500 pixels per tile) both limits are comfortably avoided. Dixie at 250 m would be ~25,000 tiles. If smaller tiles are ever needed, split the AOI into quadrants and run separate exports. See #11.

### GEE 10 MB request payload limit — chunk the Python list, not the GEE collection
`ee.batch.Export.table.toDrive(...).start()` serialises the whole computation graph into the HTTP request body. For Dixie (~17,000 tiles at 500 m) this exceeds GEE's 10 MB cap before anything is computed.

**Wrong:** `tile_grid.toList(n_tiles).slice(start, end)` still serialises all N features in every chunk, because the full `ee.FeatureCollection` is a node in each chunk's graph.

**Right:** slice the **Python list** of `ee.Feature` objects before building any `ee.FeatureCollection`. `ee.FeatureCollection(features[start:end])` is an independent object. `create_tile_grid()` returns `(features: list[ee.Feature], n_tiles: int)` and the caller wraps per chunk. Chunked exports use CSV. See #13.

### Earth Engine `stdDev` is the population std; pandas `.std()` is not
`ee.Reducer.stdDev()` returns the population std (`ddof=0`). On an NDVI tile #20 matched numpy `ddof=0` to 5e-16 and differed from `ddof=1` by 2e-4. numpy's `np.std` defaults to `ddof=0`, but pandas `Series.std()` / `DataFrame.std()` default to `ddof=1`. Pass `ddof=0` explicitly when checking Earth Engine output or computing TESSERA/Clay std (decision 005). Earth Engine also returns std 0 for a one-pixel region; the contract stores null there.

### Earth Engine exports queue for hours
Batch exports can sit in the queue for hours before running. Launch them early and do other work meanwhile; never put an export on a critical path the day it is needed.

The task list can also lag behind the outputs. In #24, `hermits_peak_fire_2023_B` still showed `READY` (never started) more than an hour after both of its GeoTIFFs had been written to the bucket. A polling loop that waits for "no READY or RUNNING" never ends. Check the outputs as well: GCS objects appear only once fully uploaded, so a file that is listed and whose last block reads correctly is complete.

### Expired Earth Engine token: "Please authorize access…" although a credentials file exists
`~/.config/earthengine/credentials` holds a refresh token that Google eventually rejects (`invalid_grant`); `ee.Initialize` then reports it as missing credentials. Signing in on the Code Editor website does not refresh it. `earthengine authenticate` defaults to the gcloud flow when gcloud is installed, and that flow hangs under Claude Code's `!` prompt. What works from a session: `poetry run earthengine authenticate --force --auth_mode=localhost` run in the background. It opens the browser and catches the redirect on `localhost:8085`, so it needs no typed input (2026-11-15).

### Reducing on the canonical grid in Earth Engine (#20)
- **Pass the source projection explicitly.** `reduceRegions(..., crs=..., crsTransform=...)` on a mosaic or median; otherwise Earth Engine works in EPSG:4326. `export_a480.native_projection()` reads it from the source images.
- **AlphaEarth tiles are stored south-up**: their transform is `[10, 0, x, 0, +10, y]`. Same lattice as a north-up 10 m grid; just do not assert a negative y scale.
- **Use `.unweighted()`** for the centre-in rule. On a 480 m tile the default weighted reducer takes ~2,410 AlphaEarth pixels (every pixel touching the tile) instead of ~2,304, and ~290 Landsat pixels instead of 256.
- **`export_ndvi.compute_landsat_ndvi` returns an `ee.Element`**, not an `ee.Image` (it ends in `copyProperties`). Inside `ImageCollection.map` that is cast back silently; called directly, wrap it in `ee.Image(...)` before `.updateMask` or `.mask`.
- **QA_PIXEL does not flag smoke.** Landsat C2 L2 `SR_QA_AEROSOL` bits 6–7 are the aerosol level (3 = high). At Dixie 2020 the high-aerosol mask removes 14% of clear observations, mostly 18 Aug – 26 Sep (decision 006). The flag is not smoke-only: it is also set over water and bright drawdown lakebed in every scene, so 45 control tiles near reservoirs (Lake Almanor at Dixie, Creek) end up with no NDVI in some years. Burned tiles are not affected.
- **Edge ties:** Earth Engine's tile boundary in the native UTM grid is a few centimetres off the exact Albers boundary. Its pixel set therefore differs from an exact local centre-in test by 1–2 AlphaEarth pixels per tile (~0.1%), each within ~0.1 m of an edge, on either side; Landsat (30 m) matched exactly on the tiles checked. No 10 m tile is free of such pixels: on a rotated grid some centre always sits within ~7 cm of an edge. To compare statistics exactly, list the pixels Earth Engine used (`ee.Image.pixelCoordinates` + `Reducer.toList`, in pixel units: `X = a·x + c`, `Y = e·y + f` for `crsTransform [a, 0, c, 0, e, f]`) and run numpy on that set. `export_a480.py --verify` does this.
- **Landsat scenes at Creek and Dixie come in two UTM zones** (10 and 11): about a third of Creek scenes and 15% of Dixie scenes. They are resampled (nearest neighbour) into the majority zone before the median. Camp, Marshall and Hermits Peak are single-zone.

### "Too many concurrent aggregations" from a FeatureCollection of reduceRegion calls
Building one `ee.FeatureCollection` of ~50 per-date `reduceRegion` results and calling `getInfo()` makes Earth Engine run them as parallel aggregations, and it answers 429 "Too many concurrent aggregations" after five retries. Stack the per-date bands into one image (`data_0, clear_0, data_1, …`) and run a single `reduceRegion`; `export_s2_clay.date_stats` does this (#24).

### Sentinel-2: count dates, not granules
Neighbouring MGRS granules overlap by about 10 km, and a fire ring often spans several. Taking `S2_SR_HARMONIZED` image by image counts an acquisition twice where granules overlap, which biases a median and inflates `n_obs`. Mosaic per acquisition date first (`export_s2_clay.date_mosaic`). The `system:index` starts with the UTC date (`20200718T…`), which is the local date for US overpasses (~18:30 UTC).

### Sentinel-2 smoke: SCL misses it; Sen2Cor AOT catches it, sometimes per scene
SCL and Cloud Score+ remove little of the 2020 smoke (Cloud Score+ adds 2–5% beyond SCL). The L2A `AOT` band (×0.001) separates it: the 90th percentile over clear pixels is 0.11–0.25 on clean summer dates and 0.4–0.8 on smoke dates. Over semi-arid scenes without dark vegetation (Marshall), Sen2Cor falls back to a nearly uniform AOT, so a threshold removes whole dates. Decision 003 masks `AOT > 0.30` (#24).

---

## TESSERA

### Storage: 200 GB+ of raw tiles, vs AlphaEarth living on GEE
AlphaEarth never leaves Google's infrastructure until the final export (a few MB per fire-year). TESSERA tiles must be downloaded (~50 MB per 0.1° tile), stored, and moved to the VM before extraction. Dixie alone is ~50 tiles × 8 years × 50 MB ≈ 20 GB; all fires 200 GB+. On the VM, tiles live on the mounted disk at `/mnt/tessera-data` (`TESSERA_ROOT` in `constants.py`).

Transfer from the local machine after `download_tessera_tiles.py`:
```bash
gcloud compute scp --recurse \
    "<repo>/data/raw/tessera_tiles" \
    tessera-workstation:~/geo-embeddings/data/raw/tessera_tiles/ \
    --zone=us-west1-c
```

### `fetch_mosaic_for_region` is too heavy — use `iter_tiles_in_region` + `fetch_embeddings`
`fetch_mosaic_for_region` merges all tiles into one (H, W, 128) array in memory: impractical for large fires, and it mixes download with processing. Use geotessera's lower-level API instead: `iter_tiles_in_region` (registry lookup) + `fetch_embeddings` (one ~50 MB tile at a time). This gives the Mac/VM split:
- Mac runs `download_tessera_tiles.py`: queries the registry, downloads raw tiles, prints the scp command.
- VM runs `extract_tessera_embeddings.py` offline (`auto_download=False`), one tile at a time, tracking processed grid cells to avoid double counting at tile boundaries.
See #12.

---

## Data schemas

### Canonical-grid outputs share one contract
Per-tile products on the a480 grid are `data/processed/{product}/{fire}_{year}_a480.parquet` with `fire_key, year, tile_id, n_pixels` + values (`embedding` list column for embeddings), one row per grid tile, unweighted mean of native pixels whose centres fall in the tile. Decision 005 adds per-dimension `embedding_std`, `embedding_min`, `embedding_max` (and `ndvi_std`, `ndvi_min`, `ndvi_max`) over the same pixels; std is null when `n_pixels < 2`. Full spec in `docs/decisions/001-canonical-grid.md` and `docs/decisions/005-tile-pooling-stats.md`. Select `embedding` by name; it is no longer the only list column. The AlphaEarth `A00`…`A63` layout below is legacy.

### AlphaEarth vs TESSERA embedding schema mismatch
AlphaEarth parquet has 64 **separate columns** (`A00`…`A63`), because GEE `reduceRegions` names each output column after its band. TESSERA has a single `embedding` **list column** (128 floats). The metadata columns (`fire_key`, `year`, `tile_id`, `grid_col`, `grid_row`, `centroid_lon`, `centroid_lat`) match. Reshape at load time:
```python
ae_df["embedding"] = ae_df[[f"A{i:02d}" for i in range(64)]].values.tolist()
```

---

## Python libraries

### geopandas 1.x: `unary_union` → `union_all()`
`GeoSeries.unary_union` is deprecated in geopandas 1.0. Writing `aoi.geometry.union_all` without parentheses silently returns the bound method, and you get `AttributeError: 'function' object has no attribute 'bounds'` later. Always call `union_all()` with parentheses.

### geopandas centroid warning on geographic CRS
`.centroid` on an EPSG:4326 GeoDataFrame raises a `UserWarning` (planar centroid on a sphere). For UTM zone inference, use the midpoint of `total_bounds` instead; it is accurate enough for 6° zones. See `utils.get_utm_epsg()`.

---

## Workflow

### Git worktrees share `data/`
`DATA_ROOT` in `constants.py` is an absolute path to the main checkout's `data/`. Every worktree therefore reads and writes the same data directory. Two sessions writing the same interim file (e.g. `interim/mtbs/{fire}_severity.parquet`) will overwrite each other. Issues that write data must name their output paths, and new outputs from a changed method should go to a new path (e.g. a grid-version suffix) rather than overwrite the old one.

### Poetry makes a separate venv per worktree
Poetry keys virtualenvs on the project path, so each new worktree needs `poetry install` (a few minutes) before scripts run.
