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

So TESSERA correlations before the canonical grid (see `docs/plans/2026-12-conference.md`, decision 001) understate TESSERA, badly at Dixie. Confirmed in #21: the same v1.0 model on the a480 grid gives r = 0.89 at Dixie (was 0.55) and 0.92 at Creek (was 0.78); see decision 008. Never join two products on `tile_id` unless they were built on the same grid.

### MTBS rasters are CONUS Albers, not UTM or WGS84
MTBS dNBR / RdNBR / dnbr6 GeoTIFFs are in ESRI:102039 (USA Contiguous Albers Equal Area, USGS) with 30 m pixels whose corners sit at 15 m mod 30 (e.g. x = −2,000,015). A tile nests exactly on MTBS pixels only if its size is a multiple of 30 m **and** its corners are at 15 m mod 30 in that CRS. 500 m tiles split MTBS pixels (16.67 per side).

### A rectangle in Albers is not a rectangle in lat/lon or UTM
CONUS Albers (EPSG:5070) is rotated against lat/lon and UTM by the grid convergence, about 15° at the California fires (they sit ~25° west of Albers' central meridian). An Albers-aligned box around a fire has much larger lat/lon bounds than the UTM box in `{fire}_bbox.geojson`: at Dixie, the bbox + 2 km in Albers was 59,768 tiles and stuck out past the downloaded TESSERA tiles. That is why the canonical grid is a 2 km ring around the perimeter (decision 001). When choosing a download or export region for a grid, transform the grid's own geometry, not a box drawn in another CRS.

### MTBS: 0 is a valid dNBR, and dnbr6 is blank outside the perimeter
Camp and Creek dNBR/RdNBR rasters declare no nodata value, and `zonal_severity.py` then treats 0 as nodata. 0 is a legitimate dNBR (no change), so that rule drops real pixels. Continuous dNBR/RdNBR have values across the whole raster footprint, including outside the perimeter; dnbr6 is 0 (unclassified) outside it. Use dNBR for unburned controls, not dnbr6.

### MTBS: −32768 is fill in dNBR at every fire, and no file says so
dNBR declares **no** nodata at any fire, yet every dNBR raster contains −32768 (int16 minimum, MTBS's fill code): 17,828 pixels inside Dixie's grid, three quarters of them at Lake Almanor. RdNBR declares it only at Dixie, Marshall and Hermits Peak. Reading `src.nodata` is therefore not enough: mask −32768 explicitly (`MTBS_FILL`). One fill pixel in a 256-pixel tile moves the mean by 128. dnbr6 class 6 (cloud, shadow, missing data) still carries dNBR values, biased in no consistent direction; decision 007 excludes them (`DNBR6_NON_PROCESSING`).

### MTBS's newer bundle layout: renamed folder, declared nodata 0, RdNBR cut at ~3 km
The held-out fires' bundles (downloaded 2026-11-21 from the USGS burn severity portal: product **MTBS**, projection **Albers**; #82) differ from the five fires' 2026-03 downloads:
- **Folder and file names:** the zip unpacks to `mtbs/{year}/mtbs_{event_id}_{n}/` with files `mtbs_{event_id}_{n}_{pre}_{post}_dnbr.tif` etc. `grid.mtbs_rasters()` looks in `data/raw/mtbs_fire_severity/{event_id}/` (lowercase), so rename the folder to the bare event ID; the `*_dnbr.tif` globs still match. The perimeter shapefile is `*_burn_area.shp` (was `*_burn_bndy.shp`) and the mask `*_mask_area.shp`.
- **dNBR and dnbr6 declare `nodata = 0`.** 0 is a valid dNBR and dnbr6 class 0 counts as `frac_c0` (decision 007). `zonal_severity_a480.read_blocks` reads raw arrays and ignores the declared nodata; any reader that uses `masked=True` or `src.nodata` drops real pixels.
- **RdNBR is −32768 beyond ~3 km from the perimeter** (17–35% of each raster; nearest fill pixel 3.0 km out). The 2 km ring is clear of it (dNBR and RdNBR valid counts are equal at all three fires), but a wider ring would lose RdNBR there while dNBR continues.
- Moose's MTBS assessment uses Sentinel-2 scenes (`*_s2b_refl.tif`, `*_s2a_refl.tif`); its dNBR is still delivered at 30 m on the Albers lattice and passes the alignment check.

### MTBS's portal also serves annual CONUS mosaics: class-only, not usable as 007 labels
`mtbs_CONUS_{year}.zip` (one `mtbs_CONUS_{year}.tif` + `.xml`, ~89 MB) is MTBS's **thematic burn severity mosaic**: one uint8 band of classes 0–6 for every fire in CONUS that year, EPSG:5070 on the MTBS lattice. It has no continuous dNBR or RdNBR, so decision 007 can't run on it: no `dnbr_mean`/`rdnbr_mean`, no `n_valid` coverage filter, no −32768 fill (ocean is class 0, like unburned land), and `grid.py`'s alignment check looks for `*_dnbr.tif`. It came down instead of the per-fire bundles in #112 (2026-12-02). Download the **per-fire bundle** (dNBR, RdNBR, dnbr6, burn boundary) for the event ID, as in #82.

### Proving "defaults unchanged": diff against main's code, not against `results/`
`results/` holds whatever each script last wrote, sometimes days before later changes on `main`. In #112, `severity_a480/sensitivity_r.csv` and `extent_a480/trained.csv` differed from `results/`, and `sensitivity_auc.csv` was missing there, all because the shared files predate the current code. To isolate a change, export `main`'s code (`git archive origin/main src | tar -x -C <scratch>`), run it and the branch on the same data into two scratch dirs (`--no-figures --out-dir`), and `cmp` the CSVs.

### Woolsey: the ocean has valid dNBR, so the label rules keep ocean tiles
At Dixie, MTBS left the lake as −32768 fill, and 007's `n_valid >= 231` filter removed most lake tiles. At Woolsey (stress fire, 019; Sentinel-2 scenes) MTBS computed dNBR over the Pacific: the grid has **no** fill pixel, and all 238 of Woolsey's mostly-water controls pass every label rule, with a median `dnbr_mean` of 0.3. Landsat NDVI is also present on those tiles (full `n_pixels`), with pixels outside [−1, 1] on most of them (276 of the 314 tiles with such pixels in 2018). Nothing in 001 / 007 / 013 removes ocean tiles; 019's water rule does (WorldCover share ≥ 0.5, `data/processed/water/`, `export_a480.py --water`), cutting Woolsey's controls from 806 to 568 (#112). Any coastal fire needs the same check.

Woolsey's NDVI is short somewhere else: 82 tiles in 2018 and 206 in 2019 are below 90% full (19 and 38 inside the perimeter), in the inland half of the grid, not on the water. Their pixels have no clear Jun–Sep Landsat observation. Not investigated further (019's data rules are fixed); report n after the coverage filter.

Clay is short at the shoreline in 2019 only (#114). The 2 Aug 2019 scene has 377 nodata patches (2018: 0). They lie along the coast in the PCA quick-look, so a band is 0 on some shoreline pixels; which band was not checked. Under 010's rule this makes 27 grid tiles short (< 33 patches). Of these, 26 have a water share ≥ 0.5, so 019's water rule removes them anyway, and 5 touch the perimeter, which runs out over the water. After the water rule, one short tile is left. The 2018 scene has none.

### Marshall's "0.37 → 0.37" NDVI is inside-perimeter tiles, not the burned group
019 and `docs/concepts.md` quote Marshall's median summer NDVI as 0.37 → 0.37 (burned) and 0.37 → 0.40 (controls). That burned figure comes from tiles **inside the perimeter** with NDVI coverage (n = 108: 0.371 → 0.372). The 013 burned group the extent test actually scores (`burned_frac` ≥ 0.5, n = 75) gives 0.40 → 0.40. The gap (burned drop − control drop, +0.03) is the same either way. `held_out.py --fire-set stress` therefore reports both definitions (`ndvi_mechanism.csv`, column `definition`); its `--check` reproduces 0.37 → 0.37 with the inside-perimeter one (#113).

### Marshall's March scenes: dormant grass, so label-date ΔNDVI is blind and label-date ΔNBR is the label (#118)
MTBS's Marshall scenes (10 Mar 2019, 14 Mar 2022) catch the grass dormant: median NDVI is 0.18 in burned and control tiles on both dates, so burning it moves no greenness. Label-date ΔNDVI scores extent AUC 0.456 (below chance), worse than the July S2 scenes (0.685). The burn is in the shortwave infrared (char): label-date ΔNBR scores 0.972 and r 0.995 with MTBS dNBR, because it *is* MTBS's index on MTBS's scenes. Read it as a ceiling, never as a competitor. Also: `s2_label` now exports NBR and NDVI. Woolsey's files and Drive CSVs predate that (NDVI only), so re-ingesting Woolsey with the current `PRODUCTS` fails on missing `nbr_*` columns; re-export it first.

### Dixie's "clean controls" include other fires
367 of Dixie's 4,513 clean control tiles overlap other MTBS fires from 2020–2021 (Sugar, Sheep, North Complex, Hog), and 420 have `dnbr_mean >= 200`. Embeddings see real change there. Before scoring extent, drop controls that overlap other MTBS perimeters in the pre-to-post window (`MTBS_PERIMETERS`). Camp, Creek, Marshall and Hermits Peak have ≤ 18 such tiles each (decision 007).

### Camp's ring reburned in 2020: any multi-year Camp analysis must drop it
North Complex (Sep 2020) overlaps 585 of Camp's ring tiles and Dixie (2021) 36. **150 of them are inside Camp's perimeter**, so their curves after 2020 show a second fire, not recovery. The primary-pair window (2018–2019) never sees this, which is why 013 found no other-fire tiles at Camp. `block_cv.tile_table(fire, first, last)` takes the window: pass the whole span (e.g. 2018–2024) and drop tiles that are on another fire and touch the perimeter, not only controls (decision 022, #102). Clean controls fall from 968 to 675 over that window.

### Camp and Dixie grids share ground
Dixie started next to the Camp scar, so their 2 km rings share 127 tiles (same `tile_id`, same ground; Creek is 270–290 km from both). Their year pairs differ (Camp 2018→2019, Dixie 2020→2022), but any analysis that pools fires must keep the same ground out of both train and test. `block_cv.py` drops training tiles on the test fire's grid in leave-one-fire-out (#30).

### Raw dNBR autocorrelation is too long for block size
dNBR on the a480 grid stays correlated to 12–15 km at the California fires, and inside the perimeter Camp and Creek follow a fire-wide gradient with no sill, so blocks sized to raw dNBR leave Camp with ~12 blocks. Size blocks from the autocorrelation of the model's residuals instead (3–5 km for severity; decision 004). A variogram of logistic (extent) residuals gives no range: they are ~0 almost everywhere (#30).

### Cross-validated AUC: don't pool fold scores, and break penalty ties on purpose
Two traps in `block_cv.py` (#30) that each cost a full rerun:
- **Pooling out-of-fold logistic scores before computing AUC** mixes models with different intercepts and scales and understates discrimination (TESSERA Camp 0.983 pooled vs 0.992 averaged). Average per-fold AUCs (Forman and Scholz 2010); under leave-one-fire-out each test fire is one model, so it is unaffected.
- **`np.argmax` over inner-CV scores takes the first value on a tie.** AUC is often identical at every C (always for a 1-d feature such as ΔNDVI). With C ascending, that picks the *most* regularised model, whose scores shrink to the fold intercept, and pooled AUC collapsed (Camp ΔNDVI 0.99 → 0.78). Break ties towards the least regularisation. `np.argmax` also returns the position of a NaN (an R² on a 1-tile fold), silently.

---

## Statistics on the grid

### Neighbouring tiles are not independent: p-values and iid intervals mislead
Residuals of cosine distance regressed on dNBR stay correlated for kilometres (0.7–0.8 between adjacent tiles; 0.2–0.3 at 4.8 km at Creek and Dixie). The legacy `correlate.py` p-values (≈ 0) mean nothing, and a tile-level bootstrap gives intervals 2–3× too narrow. Use the 5.76 km spatial block bootstrap in `severity_a480.py` (decision 009); with fewer than 10 blocks (Marshall inside the perimeter has 4) report no interval. Blocks are `floor(ix / 12), floor(iy / 12)` on the global lattice: indices are negative at every fire, so use `//` or `np.floor_divide`, never `int(ix / 12)` or `np.trunc`, which shift every block boundary by one block.

### LOFO R² of a joint model can jump when a few tiles change
The inner CV picks the Ridge penalty from a grid in powers of ten. Under LOFO, a small change in the training tiles can move that choice by a decade or more. When Clay joined the shared set in #69, 4 tiles left the training fires:
- Dixie ΔNDVI + TESSERA: penalty 10⁵ → 10⁴, R² 0.765 → 0.927.
- Camp ΔNDVI + TESSERA mean+stats: 10⁻² → 10⁵, R² 0.945 → 0.863.

Δr moved by 0.007 or less in both. Quote Δr (the transfer gain) beside any LOFO R² for a joint model, and expect a single LOFO R² to move between runs (decision 011, "Update with Clay").

### Adding Landsat NDVI coverage to the extent set removes Dixie's high-change controls
013's shared extent set needs only the three embeddings; its ΔNDVI row is scored on that set ∩ NDVI. A set that also needs Landsat NDVI (and s2a) for every row, #133's reduced set, drops 79 of Dixie's 4,025 controls (59 lack NDVI, 20 lack s2a). They are not typical controls: median cosine distance 0.40 (AlphaEarth), 0.37 (TESSERA), 0.85 (Clay) against 0.05, 0.03, 0.01 for the kept controls; the NDVI-less ones fit the reservoir aerosol-mask gap (see "Reducing on the canonical grid"). So every embedding's Dixie extent AUC rises on the reduced set by 0.012–0.014 (AlphaEarth 0.957 → 0.969). At Hermits Peak, s2a's clear-pixels-only rule (015) drops cloudy controls, and Clay rises 0.855 → 0.870 (test A 0.756 → 0.773), as in 013's cloud check; AlphaEarth and TESSERA move by ≤ 0.001 there. Everything else moves by ≤ 0.002. Comparisons inside one set stay fair; never compare an AUC across the two sets.

### Block-bootstrap Spearman must re-rank each resample
Ranking all tiles once and taking Pearson of those fixed ranks in each resample looks like a harmless speed-up. At Camp it moved the lower bound of TESSERA's Spearman interval from 0.847 to 0.893. `severity_a480.boot_r` re-ranks every resample exactly: a tile drawn c times gets the mid-rank of its c copies, and ties share a rank. Check any new bootstrap shortcut against resampling the tiles explicitly.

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

In #83 (16 small tasks launched at 00:05 on 22 Nov), the first started 5.7 h later, and after that Earth Engine started **one task about every 30 minutes**, each running under a minute. Total time scales with the number of tasks, not their size: budget ~30 min per task after the first, and avoid splitting work into more tasks than needed.

The task list can also lag behind the outputs. In #24, `hermits_peak_fire_2023_B` still showed `READY` (never started) more than an hour after both of its GeoTIFFs had been written to the bucket. A polling loop that waits for "no READY or RUNNING" never ends. Check the outputs as well: GCS objects appear only once fully uploaded, so a file that is listed and whose last block reads correctly is complete.

### Expired Earth Engine token: "Please authorize access…" although a credentials file exists
`~/.config/earthengine/credentials` holds a refresh token that Google eventually rejects (`invalid_grant`); `ee.Initialize` then reports it as missing credentials. Signing in on the Code Editor website does not refresh it. `earthengine authenticate` defaults to the gcloud flow when gcloud is installed, and that flow hangs under Claude Code's `!` prompt. What works from a session: `poetry run earthengine authenticate --force --auth_mode=localhost` run in the background. It opens the browser and catches the redirect on `localhost:8085`, so it needs no typed input (2026-11-15).

### s2a exports start about an hour apart, and `--status` counts every session's tasks (#78)
The 24 `s2a` chunks (decision 015) ran one after another, about 45 min apart, so 18 h in all. Earth Engine runs this account's batch tasks one at a time. Launch exports the day before they are needed.

The wait is in the queue, not the run (#85). Earth Engine's timestamps for the 8 held-out s2a tasks, all launched at 23:06 on 22 Nov:
- Each task ran for 6–55 s from start to COMPLETED.
- The gaps between starts grew from 63 to 116 min.
- The last task finished 15 h after launch.

Smaller tasks do not shorten the wait. Fewer tasks (each one is a queue slot) and an earlier launch do.

`export_a480.py --status` counts every `_a480_chunk` task on the account, including other sessions' tasks (e.g. held-out fires). A loop that waits for "no READY" keeps waiting on someone else's queue. Filter the task list by product (`_s2a_` in the description) to see your own.

### Finer levels: "Computed value is too large" is per `reduceRegions` call, not per task (#104)
At 240 m the five fires have 195,676 tiles: 5,000-tile chunks × 2 products × 2 years would be 168 tasks, at ~30–60 min each in the queue. `export_a480.py --level 240` therefore packs one fire part (≤ 25,000 tiles, built on the server from their `(ix, iy)`, so the 10 MB payload limit does not apply) with both products and both years into **one** task. The first version reduced all 25,000 tiles × 2 stacked years in a single `reduceRegions` call; every task failed within minutes with `Image.reduceRegions: Computed value is too large.` What works: inside the task, keep each call as small as a 480 m export chunk (≤ `GEE_CHUNK_SIZE` tiles, one product, one year), tag each result with `product` and `year`, and `flatten()` the list of collections. Camp (17,592 tiles × 2 products × 2 years) then ran in ~3 min (3,176 EECU-s). `--check-level` compares a few tiles with the 480 m code path before launching.

### Reducing on the canonical grid in Earth Engine (#20)
- **Pass the source projection explicitly.** `reduceRegions(..., crs=..., crsTransform=...)` on a mosaic or median; otherwise Earth Engine works in EPSG:4326. `export_a480.native_projection()` reads it from the source images.
- **AlphaEarth tiles are stored south-up**: their transform is `[10, 0, x, 0, +10, y]`. Same lattice as a north-up 10 m grid; just do not assert a negative y scale.
- **Use `.unweighted()`** for the centre-in rule. On a 480 m tile the default weighted reducer takes ~2,410 AlphaEarth pixels (every pixel touching the tile) instead of ~2,304, and ~290 Landsat pixels instead of 256.
- **`export_ndvi.compute_landsat_ndvi` returns an `ee.Element`**, not an `ee.Image` (it ends in `copyProperties`). Inside `ImageCollection.map` that is cast back silently; called directly, wrap it in `ee.Image(...)` before `.updateMask` or `.mask`.
- **QA_PIXEL does not flag smoke.** Landsat C2 L2 `SR_QA_AEROSOL` bits 6–7 are the aerosol level (3 = high). At Dixie 2020 the high-aerosol mask removes 14% of clear observations, mostly 18 Aug – 26 Sep (decision 006). The flag is not smoke-only: it is also set over water and bright drawdown lakebed in every scene, so 45 control tiles near reservoirs (Lake Almanor at Dixie, Creek) end up with no NDVI in some years. Burned tiles are not affected.
- **Edge ties:** Earth Engine's tile boundary in the native UTM grid is a few centimetres off the exact Albers boundary. Its pixel set therefore differs from an exact local centre-in test by 1–2 AlphaEarth pixels per tile (~0.1%), each within ~0.1 m of an edge, on either side; Landsat (30 m) matched exactly on the tiles checked. At 240 m (#104) `--verify` reported FAIL at Creek NDVI and Hermits Peak AlphaEarth: one or two pixels within ~0.15 m of an edge, and the 480 m parent tile has the same pixel (Landsat too, e.g. 257 vs 256). So a FAIL from `--verify` can be a tie; check the distance of the differing pixel centres to the edge before reworking the export. Pooled over a 480 m parent, the four 240 m children's pixel counts differ from the parent's by ±1–3 at about a third of Camp AlphaEarth parents (11% for NDVI), and the means by ≤ 5e-4. No 10 m tile is free of such pixels: on a rotated grid some centre always sits within ~7 cm of an edge. To compare statistics exactly, list the pixels Earth Engine used (`ee.Image.pixelCoordinates` + `Reducer.toList`, in pixel units: `X = a·x + c`, `Y = e·y + f` for `crsTransform [a, 0, c, 0, e, f]`) and run numpy on that set. `export_a480.py --verify` does this.
- **Landsat scenes at Creek and Dixie come in two UTM zones** (10 and 11): about a third of Creek scenes and 15% of Dixie scenes. They are resampled (nearest neighbour) into the majority zone before the median. Camp, Marshall and Hermits Peak are single-zone.

### a480 NDVI has values outside [−1, 1]: pixels, and some tile means
`export_ndvi.compute_landsat_ndvi` scales SR_B4/SR_B5 and divides, with no screen for negative or near-zero reflectance. Pixels where `nir + red` is close to 0 give NDVI far outside [−1, 1] (−205 to +469 at Creek). Found in #83 (2026-11-22) on the existing five-fire files: 38 of 40 NDVI fire-years have pixels outside the range. Tiles at ≥ 90% coverage with an out-of-range **mean**: Dixie 428 tile-years (5 touch the perimeter), Creek 15; tiles with at least one out-of-range pixel: Dixie 1,731, Creek 884, Camp 55, Marshall 51, Hermits Peak 19. The median per pixel resists one wild observation but not a pixel whose only clear observations are bad: at Cameron Peak 2019, tiles with ~0.03 clear observations per pixel had tile NDVI of 1.2 and −33.8 before the aerosol mask removed them. Check `ndvi_min`/`ndvi_max` before using `ndvi` as a feature; changing the rule changes the five fires' accepted ΔNDVI numbers, so it needs its own issue and decision (held-out fires keep the rule, 014 rule 3). **Sensitivity (#95, 2026-12-04): immaterial to the accepted numbers.** In the primary pairs, 82 tiles have an out-of-range mean (Creek 5, Dixie 77); none is inside a perimeter, so every severity and Q2 number is unchanged, and the held-out fires have none. Only 13 extent controls are in a set (Creek 2, Dixie 11): excluding them raises ΔNDVI extent AUC by ≤ 0.0025 and the four-fire medians by ≤ 0.0015, leaves the seven-fire medians unchanged, and moves Q1's whole-ring r by ≤ 0.019 (`check_a480.py --ndvi-range`, `--ndvi-range-screen`, `results/ndvi_range/report.md`).

### Cameron Peak NDVI rests on 2–3 clear Landsat observations per pixel
At Cameron Peak (held out, 014; Colorado Front Range, Path/Row 033–034/032) Jun–Sep is cloudy and smoky: clear observations per pixel after the aerosol mask are a median of 2.0 in 2019 (p5 1.0) and 3.0 in 2021 (p5 1.6). The other held-out fire-years have 13–31. In 2019, 18 tiles have no NDVI at all, all fully inside the perimeter: 4 had no clear observation, and for 14 the aerosol mask removed the only ones, which were junk (see the NDVI range gotcha above), and only 94.5% of tiles are ≥ 90% full. Expect Cameron Peak's ΔNDVI to be noisier than any other fire's; with 014 rule 3 the rule stays as it is, so report it as a caveat, not a reason to retune. Landsat 9 is in no Cameron Peak year (its post year is 2021); it is in the post years of Moose (2023) and Schneider Springs (2022).

### Moose's ring straddles UTM zones 11 and 12, for AlphaEarth too
The 114°W zone line runs through Moose (held out, 014): 753 of its 3,766 tiles (20%), 385 of them inside the perimeter, have centres east of it. It is the first fire where **AlphaEarth** comes in two zones (the five are single-zone for AlphaEarth; only Landsat at Creek and Dixie was split). The two AlphaEarth images are 164 km tiles whose footprints both cover the grid, but each is masked at the zone line: the zone-11 image is valid on 94% of the west part and the zone-12 image on 78% of the east part. `export_a480.native_projection` reduces in the majority lattice (EPSG:32611) and nearest-neighbour resamples the zone-12 pixels into it, as it does for Landsat.

Measured on 200 tiles east of the line, 2021 and 2023 (#83): zone-11 (as exported) vs a native zone-12 reduction differ by cosine distance ≤ 2×10⁻⁶ in the mean embedding, ≤ 6×10⁻⁴ in any mean or std dimension, and a few pixels in `n_pixels`; about 7 of the 128 min/max entries differ (resampling drops or repeats edge pixels). Negligible, so the export keeps the existing rule.

**TESSERA:** `extract_tessera_embeddings.py` used to raise `NotImplementedError` on a two-zone grid. Since #83 it reads each zone's array into the same per-tile totals (005's totals merge exactly). The zone arrays **overlap**: at Moose, zone 11 has embeddings up to 0.034° (~2.7 km) east of 114°W and zone 12 up to 0.25° (~20 km) west of it. Merging both would count those pixels twice, so each pixel is taken only from the zone its centre lies in. The assignment is the same every year, so a tile's change never compares two zones. Checked on Moose 2021 (#83):
- one-tile numpy checks pass exactly on a tile the line cuts (2,308 pixels from both zones) and on a zone-12 tile;
- the 24 tiles the line cuts have 2,288–2,314 pixels (no gap, no double count);
- where both zones have data, zone 11 vs zone 12 tile means differ by cosine distance 0.005 median (max 0.0095), against 0.03–0.09 median year-to-year change on the five fires' unburned controls;
- single-zone outputs are unchanged (Marshall 2020 and Camp 2019 re-extracted: identical tables).

### "Too many concurrent aggregations" from a FeatureCollection of reduceRegion calls
Building one `ee.FeatureCollection` of ~50 per-date `reduceRegion` results and calling `getInfo()` makes Earth Engine run them as parallel aggregations, and it answers 429 "Too many concurrent aggregations" after five retries. Stack the per-date bands into one image (`data_0, clear_0, data_1, …`) and run a single `reduceRegion`; `export_s2_clay.date_stats` does this (#24).

### Sentinel-2: count dates, not granules
Neighbouring MGRS granules overlap by about 10 km, and a fire ring often spans several. Taking `S2_SR_HARMONIZED` image by image counts an acquisition twice where granules overlap, which biases a median and inflates `n_obs`. Mosaic per acquisition date first (`export_s2_clay.date_mosaic`). The `system:index` starts with the UTC date (`20200718T…`), which is the local date for US overpasses (~18:30 UTC).

### Sentinel-2 smoke: SCL misses it; Sen2Cor AOT catches it, sometimes per scene
SCL and Cloud Score+ remove little of the 2020 smoke (Cloud Score+ adds 2–5% beyond SCL). The L2A `AOT` band (×0.001) separates it: the 90th percentile over clear pixels is 0.11–0.25 on clean summer dates and 0.4–0.8 on smoke dates. Over semi-arid scenes without dark vegetation (Marshall), Sen2Cor falls back to a nearly uniform AOT, so a threshold removes whole dates. Decision 003 masks `AOT > 0.30` (#24).

---

## TESSERA

### TESSERA is streamed from a Zarr store; the NPY tile pipeline is retired (#21)
geotessera ≥ 0.10 reads embeddings from a public Zarr store (one array per UTM zone, anonymous HTTPS, served from Source Cooperative's S3 bucket), so nothing is downloaded up front. `extract_tessera_embeddings.py` reads strips of rows over each fire's a480 ring, each strip limited to the columns that hold grid tiles, so 82–90% of what it reads lies inside the ring. The #21 run (2026-11-18) read 156 GB for v1.1 (44 fire-years) in 2.1 h, and 35 GB for v1.0 (10 primary-pair fire-years) in 0.4 h, at 21–22 MB/s on the Mac with 6 strips prefetched. Dixie alone is half of it (9 GB a year). Notes:
- Chunks are 32 × 32 pixels × 128 bands (128 KB as int8) inside 4096 × 4096 shards. int8 barely compresses: Camp 2018 moved 1.5 GB over the network for 1.6 GB decoded.
- `GeoTesseraZarr.iter_region` / `read_region` read **one UTM zone**, the zone of the bbox centre. Each zone's array holds embeddings some way past the zone line, and the neighbour zone holds them too: the two overlap. The five rings lie in one zone each (Dixie's east edge is 0.16° from the zone 10/11 line). Moose (held out) spans 11/12; the extractor reads both and takes each pixel from its own zone (see "Moose's ring straddles UTM zones 11 and 12").
- Missing pixels have a **non-finite scale** (NaN = water or no source data in v1.1, +inf = never written), not an all-zero vector. The extractor drops both, and all-zero vectors too.
- The store holds 2017–2025. `FIRES[...]['all_years']` runs to 2025 for every fire but Camp, so `tessera/` has 2025 at four fires while the a480 AlphaEarth and NDVI exports (#20) stop at 2024. Check the year exists in both products before pairing them.
- The 2026-11 NPY tile pipeline (`download_tessera_tiles.py` on the Mac, `scp` to a VM, `fetch_embeddings` tile by tile, ~200 GB on disk) is gone. Its notes on the TESSERA server blocking cloud IPs and on `fetch_mosaic_for_region` apply to the NPY API only.

### TESSERA dataset versions are different feature spaces: pin one
The Zarr store publishes several model runs: v1.0 "vultr" (`zarr/v1`, the legacy model), v1.1 "dclimate" (`zarr/v1.1-dclimate`, the 0.11 default), v1.1 "cambridge", and v2 betas. Embeddings from different runs do not interoperate: at Camp 2018 the same tile's v1.0 and v1.1 median embeddings have cosine similarity ≈ 0 (−0.09 to 0.02). The legacy 500 m files (`{fire}_tessera_{year}_500.parquet`) are **v1.0**: recomputed v1.0 medians match them at cosine ≥ 0.9999. The a480 headline product is pinned in `constants.py` (`TESSERA_PRODUCTS`), and each output's parquet metadata records its dataset. Never compute a distance between embeddings from two datasets.

### v1.1 has gaps: large in 2017, a few percent at the held-out fires
v1.1 "dclimate" leaves some pixels without an embedding (non-finite scale) where v1.0 has values. In 2017 the gaps are large: Creek 1.64 M pixels (7,956 of 10,004 tiles ≥ 90% full), Dixie 1.27 M (23,244 of 24,700; 9 tiles empty), Hermits Peak 0.74 M (8,417 of 9,346), Camp 0.12 M (4,244 of 4,398). From 2018 on, every fire-year of the five has ≥ 99% of tiles ≥ 90% full (lowest: Camp 2019, 99.0%). v1.0 has at most 45 missing pixels per fire-year. 2017 is in no primary pair, but it is in Camp's sensitivity pairs (2017→2018, 2017→2019): apply the decision 001 coverage filter (`n_pixels >= 0.9 × 2304`) before comparing products or years. `results/a480_checks/coverage.csv` lists every fire-year, and `data/processed/tessera/_extract_log.jsonl` the pixel counts (held-out fires included).

The held-out fires (014, #84) break the "≥ 99% from 2018" rule: Schneider Springs 2020 97.5% and 2022 96.3%, Moose 2023 98.2% (Cameron Peak 99.4–99.5%, Moose 2021 99.3%). No tile is empty, but the short tiles sit inside the perimeter, mostly in the post-fire year, so the coverage filter removes burned tiles there: Schneider Springs keeps 2,110 of 2,233 perimeter-touching tiles for its primary pair (94.5%), Moose 2,613 of 2,689 (97.2%). Report n after the filter for held-out fires.

---

## Google Cloud GPU VM (Clay)

### L4 stockouts in us-west1: try every zone
`g2-standard-4` + L4 creation failed with `STOCKOUT` (`resource_availability`) in us-west1-b and -c on 2026-11-19, and succeeded in us-west1-a on the second attempt. `scripts/clay-vm create` tries b, a, c in turn; if all fail, wait a few minutes and rerun. On 2026-11-21 (Friday evening PT) all three zones stayed in stockout for over an hour (#45). The fallback is `CLAY_VM_ZONES="us-west1-b us-west1-a us-west1-c us-central1-a us-central1-b us-central1-c us-east4-a us-east4-c" scripts/clay-vm create`. Each of those regions has an L4 quota of 1. A VM outside us-west1 reads and writes the bucket cross-region (about $0.02/GB), so get approval first. The project's GPU quota is 1, so a stopped VM keeps its zone: `start` can also hit a stockout (it did once, a minute later it worked). `scripts/clay-vm start` retries and then waits for sshd, which answers about a minute after the VM shows `RUNNING`; an `ssh` sent earlier fails with "Connection refused" while the VM bills.

On 2026-11-23 (Monday morning PT, #85) us-west1 was in stockout again. A retry loop over the full fallback list, one `create` every 5 min, got a VM in us-east4-c on the 8th attempt (~45 min). Plan for this: launch the retry loop as soon as the inputs are ready, and get the cross-region approval up front.

On 2026-12-03 (Thursday morning CT, #114) every zone in the fallback list failed for three rounds, 5 min apart. A VM showed up in us-central1-a at `STAGING` and then disappeared, and the next round made one in us-central1-c, about 20 min after the first attempt. So read the zone from `scripts/clay-vm status` once the VM is `RUNNING`, not from an earlier listing. The script finds the zone itself, but a hand-typed `gcloud compute scp --zone …` does not.

### Long runs on the VM: detach them, and wait for sshd after `create`
- `scripts/clay-vm create` returns as soon as the VM exists. Unlike `start`, it does not wait for sshd, so a `push` straight after fails with `scp ... exited with return code [255]`. Retry it after a minute (#85).
- Start long jobs with `nohup ... > ~/run.log 2>&1 < /dev/null &`, then check `~/run.log` over separate `clay-vm ssh` calls. Without `< /dev/null`, the launching `ssh` stays attached until the job ends. A run in the foreground of an `ssh` dies if the connection drops.

### A Sentinel-2 export pixel can be missing one band only
`export_s2_clay.spectral` clamps valid values to ≥ 1, but `unmask(0)` runs per band afterwards, so a pixel whose source had one band masked (saturated or defective) is 0 in that band only. Camp 2018 A has 167 such pixels (mostly blue) and none with all bands 0. Treat **any** band = 0 as nodata (decision 010), not "all bands 0", or the 0 enters the encoder as a real reflectance.

### Winter scenes: blue = 0 on dark pixels costs whole patches
In Camp's 2018-12-31 scene (#45), Sen2Cor's blue surface reflectance (sometimes green as well) is 0 on dark char and terrain-shadow pixels under the low sun, while the other bands are normal (median NIR ≈ 1,300). Only 0.3% of pixels are affected, but a patch with any such pixel is NaN under decision 010's nodata rule. One bad pixel costs the whole 80 m patch (64 pixels). As a result, 906 of 4,398 tiles fell below 33 of 36 patches, 25% of the tiles inside the perimeter, and these are the more severely burned ones (median dNBR 321 vs 202 on full tiles). The summer scenes lose 3–4 tiles. Check `tiles_short_with_nan_patches` in the ingest log before trusting a late-season scene's tile set.

### `gcloud config list` asks to enable the Cloud Resource Manager API
With `geo-embeddings-clay` as the active project, `gcloud config list` prompts to enable `cloudresourcemanager.googleapis.com` and warns about a missing `environment` tag. Neither is needed for Compute Engine or Cloud Storage; answer N.

### Clay `n_views` is 16, 12 or 9 inside the image, not always 16
Decision 010 says "about 16 views per patch". With a 64 px (8-patch) step and the outer token ring dropped (token positions 1–30 of 0–31 kept), a patch at position ≡ 0 or 7 (mod 8) along an axis lands on the dropped ring in one of its four chips. So 2 in 8 positions per axis get 3 views, and a patch gets 4 × 4 = 16, 3 × 4 = 12 or 3 × 3 = 9 views, in the ratio 36 : 24 : 4 (Camp: 156k : 115k : 21k). That is the design, not missing chips. Fewer than 9 occurs only near the image edge, outside the grid ring (#26).

### Clay patches do not nest in 240 m tiles (#104)
A Clay patch is 80 m on the scene's UTM lattice, not on the Albers grid, so a centre-in 240 m tile holds 8, 9 or 10 patches by geometry alone (Camp 2018: 4,034 / 9,612 / 3,922 tiles), against 35–37 for a 480 m tile. A fixed "≥ 90% of 9" rule would drop every 8-patch tile, a quarter of Camp, with no nodata in it. Decision 018 counts coverage per tile instead: `grid.coverage_ok` keeps a 240 m Clay tile when its valid patches are ≥ 90% of its own valid + nodata patches (`n_pixels / (n_pixels + n_nan_patches)`). The 240 m Clay files with full stats are 5.7 GB for the 10 fire-years (Dixie 1.1 GB per year); check free disk before ingesting.

### `gcloud storage du` over Zarr stores is slow
A Zarr store is hundreds of small objects. Listing sizes of `clay_embeddings/` takes minutes; read `size_mb` from the run records or the manifest instead.

### `ingest_clay.py` reads a local copy of the embeddings manifest
`clay_inference.py --manifest` (on the VM) writes `gs://geo-embeddings-clay-usw1/clay_embeddings/manifest.csv` only. `ingest_clay.py` reads `data/processed/clay_embeddings/manifest.csv`, so after new runs copy it down first (`gcloud storage cp gs://geo-embeddings-clay-usw1/clay_embeddings/manifest.csv data/processed/clay_embeddings/`), or ingest logs `0 runs` and writes nothing, without an error.

---

## Responders' maps (BAER SBS, RAVG)

### USFS image services: the issue's URL has moved; download is disabled; export with the item locked (#120)
The BAER soil burn severity and RAVG image services are no longer under `apps.fs.usda.gov/arcx/rest/services/EDW/` (404). They now live at `https://imagery.geoplatform.gov/iipp/rest/services/Fire_Aviation/USFS_EDW_BAER_SoilBurnSeverityClassification/ImageServer` (and `USFS_EDW_RAVG_CompositeBurnIndex`, `…BasalAreaPercentChange`, `…CanopyCoverPercentChange`). The service's `download` operation is refused ("Requested operation is not supported"), and the S3 path in the item's `_FileList` is private. What works without login:
- `exportImage` with `mosaicRule={"mosaicMethod":"esriMosaicLockRaster","lockRasterIds":[id]}`;
- `interpolation=RSP_NearestNeighbor`;
- `bboxSR = imageSR` set to the item's own wkid, and `size` = extent / native pixel.

`{id}/info` gives the item's origin, pixel size and value histogram, and `{id}/info/keyProperties` gives the file name. `src/data/responders.py` does this and checks that the returned transform is native.

### SBS export: nodata is 15, not 256; RAVG's 0 and 9 are not classes
The Camp SBS export (`camp_sbs`, U8) uses **15** for nodata, not the 256 the issue quoted (256 does not fit in U8). RAVG's CBI-4 layers (national mosaic and per-fire bundle) use 0 for outside the perimeter and 9 for unmappable (cloud, smoke, water). Count only classes 1–4 (`RESPONDER_VALID_CLASSES`). RAVG rasters are EPSG:5070 / ESRI:102039 with corners at 15 m mod 30, i.e. the MTBS lattice: every a480 tile is exactly 256 pixels.

### Per-fire dates and bundles are behind interactive pages
- **SBS scene dates.** None of these give a fire's scene dates: the image service's item metadata, the national ISO metadata, Data Basin's FGDC record (`…/layers/5637e5c69c854319957f034acfd63e5f/metadata/fgdc/`, which scripts can read) and the USGS WFS `mtbs:burn_severity_fire_points` (its `map_prog = 'BAER'` rows have empty `pre_id` / `post_id`, and there is none for Camp). The Data Basin dataset page and the WERT PDF (ucanr.edu) return 403 to scripts. The dates were found by hand in the WERT report's Appendix E ("pre-fire … 11/10/2018 … post-fire … 11/18/2018"), but **neither is a Sentinel-2 acquisition over Camp**. Earth Search's `sentinel-2-l1c` STAC (public, no key) lists 9, 11, 14, 16 and 19 Nov, and 10 Nov is after ignition. Check stated scene dates against the catalogue before quoting them (020).
- **RAVG per-fire bundle.** Only offered through the Burn Severity Portal's viewer; downloaded by hand into `data/raw/responders/camp_fire/ravg_bundle/`. Do **not** put it in `raw/mtbs_fire_severity/`. Its folder name (`ravg_<event_id>_…`) contains the MTBS event ID, and the legacy `zonal_severity.py` picks a fire's MTBS folder by substring, so it could load RAVG's dNBR as MTBS.
- **What is scriptable.** RAVG's scene IDs are in the WFS (`pre_id`, `post_id` = Landsat path/row + date), and its class mosaics are in the image services.

### RAVG bundle: dNBR's nodata tag is wrong, and rasterio's `fill_value` acts on it
- **The tag.** The bundle's `*_dnbr.tif` is int16 tagged `nodata = 0`. Its real fill value is −32768, and 7,988 pixels inside the fire have a genuine dNBR of 0.
- **The trap.** In rasterio 1.5, `src.read(1, fill_value=x)` rewrites every pixel equal to the file's nodata tag to `x`, **even without `boundless=True`**. Reading this file with `fill_value=-32768` silently dropped the real 0s; the one-tile check caught it as a two-pixel mismatch.
- **What to do.** Read without `fill_value` and mask by value: valid = CBI ≠ −32768, and also dNBR ≠ −32768 for dNBR (`responders.read_layers`). The same applies to MTBS rasters with a nodata tag that is a real value.

### RAVG classes are generalised, and the national mosaic differs from the bundle
- **Bundle classes vs thresholds.** The bundle's `rdnbr_cbi4` classes match thresholds of its own continuous `rdnbr_cbi` (0.1 / 1.25 / 2.25) on only 75% of pixels: the classes are smoothed.
- **National mosaic vs bundle.** The 2018 national CBI-4 mosaic on the image service matches the bundle's classes on only 79% of pixels inside the fire.
- **What 020 uses.** Continuous CBI and dNBR for severity; the bundle's classes only for extent.

## Data schemas

### Canonical-grid outputs share one contract
Per-tile products on the a480 grid are `data/processed/{product}/{fire}_{year}_a480.parquet` with `fire_key, year, tile_id, n_pixels` + values (`embedding` list column for embeddings), one row per grid tile, unweighted mean of native pixels whose centres fall in the tile. Decision 005 adds per-dimension `embedding_std`, `embedding_min`, `embedding_max` (and `ndvi_std`, `ndvi_min`, `ndvi_max`) over the same pixels; std is null when `n_pixels < 2`. Full spec in `docs/decisions/001-canonical-grid.md` and `docs/decisions/005-tile-pooling-stats.md`. Select `embedding` by name; it is no longer the only list column. The AlphaEarth `A00`…`A63` layout below is legacy.

Clay (#26) adds `n_nan_patches` and a QA column whose name depends on the recipe: `clear_frac` in `clay/` (recipe A) and `n_obs_mean` in `clay_b/` (recipe B, Camp only). `clay_b` is a sensitivity product: never compute a distance between `clay` and `clay_b` embeddings.

An Earth Engine index product has one column per band and statistic, not `embedding_*`: `ndvi/` has `ndvi, ndvi_std, …`, and `s2a/` (decision 015) has two bands, `nbr*` and `ndvi*`, plus `clear_frac`. Derive column names from `export_a480.PRODUCTS[p]["bands"]` and `EXTRA_BANDS`, never from an ndvi/embedding switch: `check_a480.py` hard-coded that switch and crashed on every default run from #78 (21 Nov) until #106 (`check_a480.product_columns()`). A new product in `PRODUCTS` reaches every script that loops over it.

`clay_event/` (#45, decision 016) breaks the `{fire}_{year}` pattern: both images of Camp's event-timed pair are from 2018, so the files are `camp_fire_pre_a480.parquet` and `camp_fire_post_a480.parquet` (the `year` column is 2018 in both). Read them through `severity_a480.product_path(product, fire, key)` with `pair_keys()`, not by building `{fire}_{year}` paths yourself; a loop over `post_years()` finds nothing for `clay_event`.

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

### pandas 3: `Series.to_numpy()` can be read-only
With copy-on-write (pandas 3), `df["ok"].to_numpy(bool)` may return a read-only view of the frame's data, and an in-place update (`ok &= other`) raises `ValueError: output array is read-only`. Take `.copy()` before updating in place, or write `ok = ok & other` (#31).

---

## Workflow

### Git worktrees share `data/`
`DATA_ROOT` in `constants.py` resolves to the main checkout's `data/` (a worktree's `.git` file points back to the main checkout), unless `GEO_EMBEDDINGS_DATA_ROOT` says otherwise. Every worktree therefore reads and writes the same data directory. Two sessions writing the same interim file (e.g. `interim/mtbs/{fire}_severity.parquet`) will overwrite each other. Issues that write data must name their output paths, and new outputs from a changed method should go to a new path (e.g. a grid-version suffix) rather than overwrite the old one.

### `caffeinate` does not stop lid-closed sleep
`caffeinate -ims` keeps a Mac awake while idle, but closing the lid still sleeps it ("Clamshell Sleep" in `pmset -g log`) unless an external display is attached. Long streamed runs (TESSERA extraction) then pause until the lid opens. Keep the lid open, or attach a display.

### The system `pip` hides geotessera ≥ 0.8
geotessera 0.8+ requires Python ≥ 3.12. `pip index versions geotessera` run with the system Python 3.11 lists 0.7.5 as the latest. Check PyPI or the Poetry venv (Python 3.13) instead.

### Git worktrees share `results/` through a symlink
`results/` is gitignored and scripts write to it by a relative path, so each worktree used to have its own copy: a new worktree saw none of the main checkout's results (#28), and `git worktree remove` deleted the worktree's own (#21, #25, #28, #29). Lost this way: the five fires' Clay inventory (`results/clay_inputs/inventory_{dates,pairs}.csv`, #24). Their dates survive in `data/processed/clay_inputs/manifest.csv` and decision 003 (found in #85). `start-issue` now makes `results` in each worktree a symlink to `../geo-embeddings/results` (#75); for a worktree made by hand, run `ln -s ../geo-embeddings/results results`. `git worktree remove` deletes only the link. The `/results` line in `.gitignore` (no trailing slash) ignores the link too.

- **Same risk as `data/interim/`:** two issues running the same script write the same `results/` folder and overwrite each other. Issues that run the same script at the same time need distinct output dirs (the a480 scripts take `--out-dir`, the legacy ones `--results-dir`).
- **Deleting is shared too:** `rm -r results/<something>` in a worktree deletes it in the main checkout.
- **Older worktrees** made before #75 still have a real `results/` directory; `start-issue` warns and leaves it. Once its session is idle: `rsync -a results/ ../geo-embeddings/results/ && rm -r results && ln -s ../geo-embeddings/results results`.
- `--block-cv-dir` and similar path flags stay useful for reading results from somewhere else.

### Clay makes `block_cv.py` a 13-hour run: split it and keep the parts
Clay has 1,024 mean dims and 4,096 mean+stats dims, against 64 for AlphaEarth. The PCA cost grows faster than the column count. At Dixie, within-fire severity took 1.2 h with mean features and 6.3 h with mean+stats. A single process uses about 2 of 8 cores and would take ~12–13 h. Before #69 it saved nothing until the end, so a crash late in the run lost everything.

`block_cv.py` now saves each fire and the LOFO scores to `results/block_cv/{product}/parts/` as they finish:
- `--stage within --fires …` and `--stage lofo` run pieces in separate processes;
- `--resume` reuses the saved parts and assembles the outputs.

Split and assembled results are byte-identical to a single run (tested on ΔNDVI). `--resume` checks product, block size, repeats and fire order, but not whether the input data changed since the parts were saved. After any re-ingest, delete `parts/` or run without `--resume`. In #69 Dixie alone took 12 h 52 min, the other four fires 13 h, and LOFO 4 h 42 min.

Do not run other heavy jobs beside it. Each process's numpy uses every core, so `beyond_ndvi.py` (6 h 49 min with Clay, mostly its 4,096-dim check) and the block CV slowed each other all night. Peak memory footprints: LOFO 11.5 GB, Dixie 7.9 GB, `beyond_ndvi.py` 14.8 GB, on a 16 GB Mac (no swapping).

### Poetry makes a separate venv per worktree
Poetry keys virtualenvs on the project path, so each new worktree needs `poetry install` (a few minutes) before scripts run.
If `poetry install` reports "No dependencies to install or update" but `poetry env info -p` prints nothing (and `poetry run` exits 1 silently), Poetry picked the system Python 3.11, which the project rejects (≥ 3.12). Run `poetry env use python3.13` and then `poetry install` (#86).

### `cv_predict` drops k values passed as strings
`block_cv.cv_predict(ks=…)` keeps only the k values in `_k_list()`, which are the ints 3, 5, 10, 20 and the string `"all"`. A k of `"10"` (a string, as in the `k` column of every results CSV) is dropped without a warning, so the model comes back with k = all only. Pass `[bcv.HEADLINE_K, bcv.COMPARE_K]` and convert to strings only for output (#86).

### Held-out fires: one run, and only through `held_out.py`
The analysis CLIs reject held-out keys by design (#82). `held_out.py` calls their functions instead, with `severity_a480.build_tiles(write=False)`, so `data/interim/severity_a480/` gets no held-out tables, and it writes only `results/held_out/`. A finished run is final (014 rule 3, 017). The script refuses to overwrite `results/held_out/headline.md` unless you pass `--rerun-reason`, which is for a bug fix recorded on #86. To test the code path, use `--check` (five fires, with a Camp rehearsal written to `results/held_out/check_run/`) or `--dry-run` (counts only). Never run it on held-out fires to "see if it works".

### Fire-year pairs on the held-out and stress fires: `check_a480` and the dry run (021)
`check_a480 --fire <held-out or stress keys>` checks each fire's `all_years` only, so for 021 (#123) `all_years` now includes the fire year (E0; Woolsey also 2017). Its default output directory belongs to #84 / #112 (`results/a480_checks/held_out/`, `stress/`): point `--out-dir` at `results/fire_year_new/a480_checks/…` instead. `fire_year_a480.py --fire-set new --dry-run` swaps `severity_a480.tile_cosine` and `extent_a480.ndvi_loss` for loaders that read `n_pixels` only (`coverage_only()`), because 021 allows no cosine distance or NDVI difference on these fires' shifted pairs before the run; the `ok_` flags and tile counts come out exactly as in the real run. The Earth Engine exports for the five added fire-years (12 tasks, 3,000–6,300 tiles each) completed within 8 minutes of launch on 3 Dec, so small exports are not always stuck in the queue.

### `results_table.py` writes the shared poster table: test with `--out-dir`
With no `--out-dir`, `results_table.py` overwrites `results/poster_table/`. That folder is shared by every worktree through the `results` symlink, so a test build from a branch replaces the table that the poster and talk sessions read. During #124 one test build did this; it was restored from a copy. Test into a scratch folder (`--out-dir <scratch>`). Before a real rebuild, copy the current `results_long.csv` and pass it as `--baseline`; the script then fails if any earlier row changed.

### LibreOffice renders the deck without Montserrat unless pointed at the user fonts
`soffice --headless --convert-to pdf` on macOS does not see fonts in `~/Library/Fonts`, so the deck renders in a fallback serif and text widths are wrong for layout checks. Run it with `FONTCONFIG_FILE=docs/agu/talk/fonts.conf`, which lists the user and system font folders (#35).

### macOS empties old files in `/private/tmp`, including Claude scratchpads
Files under `/private/tmp` that have not been read for about three days are deleted around midnight; directories are left behind, empty. A Python package installed there with `pip --target` loses its `.py` files (its `.so` files, read on every import, survive) and stops importing. Keep anything worth keeping in the repo, and reinstall scratch packages instead of debugging them (#35, 2026-12-08).

