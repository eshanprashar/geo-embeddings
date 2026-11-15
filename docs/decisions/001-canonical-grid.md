# 001: Canonical 480 m grid on the MTBS lattice

**Status:** Accepted (2026-11-15) · **Amended by:** [005](005-tile-pooling-stats.md) (output contract: adds std, min and max)
**Date:** 2026-11-14 · **Issue:** #19

## Context

Every product had its own tile grid. AlphaEarth, NDVI and MTBS severity share a degree-step grid clipped to the perimeter. TESSERA has a per-fire UTM grid, misregistered against the labels by a median of 658 m at Dixie, which caps r at 0.63 there (`docs/gotchas.md`). The poster needs one grid shared by AlphaEarth, TESSERA, Clay, NDVI and MTBS, and it needs unburned ground outside the perimeter so extent can be evaluated.

Measured for this decision (2026-11-14):

- **MTBS rasters.** All 15 rasters (dNBR, RdNBR, dnbr6 × 5 fires) are ESRI:102039, 30 m, unrotated, with pixel corners at 15 m mod 30 on both axes. ESRI:102039 is parameter-identical to **EPSG:5070** (NAD83 CONUS Albers: lat_0 23, lon_0 −96, standard parallels 29.5/45.5); pyproj reports them equal. EPSG:5070 is the code to use in Earth Engine and everywhere else.
- **Rotation.** Albers is rotated against lat/lon and UTM by the grid convergence, about 15° at the California fires. A rectangle in Albers therefore has much larger lat/lon bounds than the UTM-based `{fire}_bbox.geojson`. A full Albers bbox would have had 59,768 tiles at Dixie, and about 6,450 tiles across fires outside the TESSERA tiles already downloaded.
- **MTBS outside the perimeter.** Continuous dNBR and RdNBR have values across the whole raster footprint, which covers every grid tile at every fire. dnbr6 is 0 (unclassified) outside the perimeter, apart from 0.3–0.5% of pixels at the edge.

## Decision

### Rules at a glance

Every rule below is agreed. Details follow in the sections after this table.

| Rule | Value | Used by |
|---|---|---|
| Grid | EPSG:5070, corners at `15 + 480·k`, 480 m = 16 × 16 MTBS pixels | all |
| Tile ID | `a480_{ix}_{iy}` from the global lattice | all |
| Extent | 2 km ring: every tile within 2 km of the perimeter | all |
| `inside_perimeter` | ≥ 50% of the tile's area inside the perimeter | #22, #28, #29 |
| Clean control | `frac_in_perimeter == 0` and `dist_to_perimeter_m >= 480` | #28 |
| Burned label for extent | Defined in #28 from #22's `burned_frac` (planned: `burned_frac >= 0.5`); `frac_in_perimeter == 1` is the perimeter-only fallback | #28 |
| Aggregation | Unweighted mean of valid native pixels whose centres fall in the tile (the old pipeline used the median) | #20, #21, #26 |
| Output file | `data/processed/{product}/{fire}_{year}_a480.parquet`, one row per grid tile (`n_pixels = 0` if empty) | #20, #21, #26 |
| Coverage filter (default) | Use a tile when every compared product has `n_pixels >= 0.9 ×` expected | #28, #29, #30, #31 |
| Extent metric | AUC or balanced accuracy, never accuracy or F1 | #28, #30 |
| Multi-scale levels | 30 / 120 / 240 / 480 m (90 m does not nest) | Should-scope panel |

### Grid

| Item | Rule |
|---|---|
| CRS | EPSG:5070 (`GRID_CRS`) |
| Lattice | Tile corners at `15 + s·k` m on both axes (`GRID_ORIGIN_M = 15`), so every tile edge is an MTBS pixel edge |
| Tile size | `s = 480` m (`GRID_TILE_SIZE_M`) = 16 × 16 MTBS pixels. Any multiple of 30 is a valid level |
| Tile ID | `a{s}_{ix}_{iy}` from the **global** lattice (`ix = floor((x − 15)/s)`, `iy` grows northward), e.g. `a480_-4472_4466`. The same ground has the same ID in every product, fire and run. Indices are negative west of −96°; that is expected |
| Extent | **2 km ring:** every lattice tile within `BBOX_BUFFER_KM` (2 km) of the MTBS perimeter, inside tiles included. Scope change from the issue's bbox, agreed 2026-11-14 (see Alternatives) |
| `frac_in_perimeter` | Share of tile area inside the perimeter polygon (unburned islands are holes, so they count as outside) |
| `inside_perimeter` | `frac_in_perimeter >= 0.5` |
| `dist_to_perimeter_m` | Distance from the tile to the perimeter, 0 if they touch |
| Perimeter source | `data/raw/fire_perimeters/{fire}_perimeter.geojson` (from `create_fire_geos.py`) |

Code: `src/grid.py` (`make_grid`, `load_grid`, `grid_to_crs`, `parent_index`, `check_mtbs_alignment`). Files: `data/processed/grid/{fire}_a480.parquet` (GeoParquet, EPSG:5070) with columns `tile_id, ix, iy, frac_in_perimeter, inside_perimeter, dist_to_perimeter_m, centroid_lon, centroid_lat, geometry`. Rebuild with `python src/grid.py --force`.

| Fire | Tiles | Inside | Outside | Clean burned¹ | Clean control² |
|---|---|---|---|---|---|
| Camp | 4,398 | 2,694 | 1,704 | 2,338 | 969 |
| Creek | 10,004 | 6,722 | 3,282 | 6,095 | 1,969 |
| Dixie | 24,700 | 17,224 | 7,476 | 15,901 | 4,513 |
| Marshall | 471 | 108 | 363 | 63 | 225 |
| Hermits Peak | 9,346 | 6,191 | 3,155 | 5,578 | 1,836 |

¹ `frac_in_perimeter == 1` (to 1e-9; it is a float area ratio). Perimeter-only count; #28's `burned_frac` rule will differ slightly. ² `frac_in_perimeter == 0` and `dist_to_perimeter_m >= 480`.

**Check:** `python src/grid.py --check-only` asserts, for every fire and all three MTBS rasters, that each raster is EPSG:5070 with 30 m unrotated pixels, that every tile's corner offsets are whole pixels, and that every tile window is exactly 16 × 16 pixels. It passes for all five fires; every tile lies inside the MTBS raster footprint.

**Nesting.** Levels nest when one size divides the other: 30 → 60 → 120 → 240 → 480. Parent index is `(ix // r, iy // r)` (`parent_index`). This was checked: each 480 m tile at Marshall has exactly four 240 m children that tile it exactly. **The plan's 30 / 90 / 240 / 480 does not nest**, because 90 divides neither 240 nor 480. For the multi-scale panel, use 30 / 120 / 240 / 480, or 30 / 60 / 120 / 240 / 480. A 90 m grid is still a valid lattice level, but it is not a subdivision of the 480 m tiles. The ring is computed per level, so for a multi-scale panel subdivide the 480 m grid rather than building separate rings.

### Output contract (#20 AlphaEarth + NDVI, #21 TESSERA, #26 Clay)

> **Amended by [005](005-tile-pooling-stats.md):** each product also stores per-dimension std, min and max of the same pixels (`embedding_std`, `embedding_min`, `embedding_max`; `ndvi_std`, `ndvi_min`, `ndvi_max`). Read 005 with this section.

| Item | Rule |
|---|---|
| Path | `data/processed/{product}/{fire}_{year}_a480.parquet`; the old 500 m files stay untouched |
| Rows | **One row per grid tile**, every tile in the grid file. A tile with no valid native pixels has `n_pixels = 0` and null values, so coverage checks are a join |
| Columns | `fire_key` (str), `year` (int), `tile_id` (str), `n_pixels` (int), then values |
| Values | Embeddings: one list column `embedding` (float32, length 64 / 128 / 1024). NDVI: `ndvi` (float) |
| Aggregation | **Unweighted mean of the valid native pixels whose centres fall in the tile.** Pixels stay in their native CRS and resolution; nothing is resampled |
| `n_pixels` | Number of valid native pixels averaged |
| Not in the file | Geometry, centroids and perimeter flags. Join to the grid file on `tile_id` |

Expected `n_pixels` for a full tile:

| Native unit | Expected `n_pixels` per tile |
|---|---|
| 10 m embedding pixels | ≈ 2,304 (UTM scale factor and rotation move this by about ±1–2%) |
| 30 m Landsat pixels | ≈ 256 |
| Clay ~80 m patches | ≈ 36 |

Suggested analysis default: use a tile when every product in the comparison has `n_pixels >= 0.9 ×` expected. The analysis issues own the final threshold.

**Assigning pixels to tiles.** Transform each pixel centre into EPSG:5070 and take `ix = floor((x − 15)/480)`, `iy = floor((y − 15)/480)`. No polygon operations are needed, and it handles source tiles that straddle grid tiles. #21 should accumulate per-tile sums and counts across TESSERA tiles and divide at the end. Clay (#26) does the same with patch centres.

**Earth Engine (#20).**
- Build tile polygons in EPSG:5070 with `geodesic=False` (or use `grid_to_crs(grid, 4326)` with planar edges) so edges stay straight lines in Albers.
- Use `ee.Reducer.mean().unweighted()` combined with `ee.Reducer.count()`. The default weighted reducer gives boundary pixels fractional weights. Verify on one tile.
- Reduce in the image's native projection at its native scale (10 m AlphaEarth, 30 m Landsat), not in EPSG:5070.
- Dixie needs 5 chunks of 5,000 tiles per year.

**Why mean, not median.** The 500 m pipeline used a per-dimension median.
- The mean is linear, so sums and counts accumulate across source tiles and coarser levels are count-weighted means of finer ones.
- A per-dimension median is not a coherent embedding vector.
- Cosine distance ignores the shrinking norm of an averaged unit vector.
- It is the "area average" the plan describes.

**MTBS labels (#22)** follow their own schema in `data/interim/mtbs/{fire}_severity_a480.parquet`. Each tile is an exact 16 × 16 block, so no resampling is needed. Two cautions:
- dNBR/RdNBR have values outside the perimeter, so controls get a measured dNBR.
- `zonal_severity.py` treats 0 as nodata when a raster declares none. That is wrong for dNBR/RdNBR (0 is a valid value; Camp and Creek dNBR declare no nodata), so do not copy that rule.

### Extent analysis rules (for #28)

- **Report AUC (or balanced accuracy), not accuracy or F1.** The burned share of tiles depends on how much surrounding ground the grid includes: 23–70% across fires in the ring. Scores that depend on that share would partly measure the extent choice.
- **Headline groups:** burned vs clean control (`frac_in_perimeter == 0` and `dist_to_perimeter_m >= 480`). Report everything in between separately. About 20% of ring controls are partly inside the perimeter, and the band just outside can carry spot fires, scorch and suppression lines.
- **Burned** is defined in #28. Its planned rule (`burned_frac >= 0.5` from #22's dnbr6 classes 2–4) is preferred because it drops unburned islands inside the perimeter. `frac_in_perimeter == 1` is the fallback if MTBS labels are unavailable.

## Alternatives considered

- **UTM grid per fire, aligned to the 10 m embedding pixels; resample MTBS onto it.** Lost: the labels are the reference, so they should be exact and the 10 m embeddings averaged instead (≈ 2,300 pixels per tile; centre-in assignment changes tile area by well under 1%). UTM zones differ across fires, so IDs would not be stable, and MTBS would need resampling.
- **500 m tiles.** 500 m splits MTBS pixels (16.67 per side). 450 or 510 m nest on 30 m but not in powers of two.
- **Perimeter bbox + 2 km, snapped to the lattice (the issue's proposal).** Rejected on 2026-11-14 in favour of the ring:
  - Because of the ~15° Albers rotation, the box adds distant corners (Dixie 59,768 tiles vs 24,700).
  - About 6,450 tiles fall outside the TESSERA tiles already downloaded.
  - It adds Earth Engine work.
  - The extra controls come from a different landscape.

  The ring still gives 225–4,513 clean controls per fire, all next to the fire, and all of them inside the downloaded TESSERA tiles (assuming the downloaded set is every 0.1° tile over the old bbox; #21 confirms).
- **Clip to the perimeter (current pipeline).** No controls, so no extent evaluation.
- **Per-fire tile origins (current `{fire}_500_{col}_{row}`).** IDs change whenever the extent changes and collide across grids. The global lattice avoids both.

## Consequences

- #20, #21, #22 and #26 read `load_grid(fire)` and write the contract above. Nobody builds their own grid.
- Results on the old 500 m grids are not comparable tile by tile with a480 results. The reducer also changes from median to mean, so a changed r reflects both.
- Marshall has only 108 inside tiles (63 clean burned), so its block-CV estimates will be noisy. Report the n.
- `{fire}_bbox.geojson` remains the download region for TESSERA and Earth Engine. The ring lies inside the TESSERA tiles that region selects.
- The multi-scale panel needs sizes that divide 480; drop 90 m or accept that it does not nest.
