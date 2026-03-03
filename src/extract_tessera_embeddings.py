"""
extract_tessera_embeddings.py

Extract TESSERA tile embeddings for a fire across multiple years.
Processes pre-downloaded tiles into 500m grid cell embeddings via zonal stats.

Run on VM (or any machine with sufficient RAM). Tiles must already be
downloaded to TESSERA_DIR — use download_tessera_tiles.py on local machine
first if the VM cannot reach dl.geotessera.org.

Strategy
--------
For each (fire, year):
  1. Query the TESSERA registry for tiles covering the fire bbox.
  2. Use fetch_embeddings() to lazily load one tile at a time (no mosaic merge).
  3. For each tile, find overlapping 500m grid cells and compute zonal median.
  4. Save results to data/processed/tessera/{fire_key}_{year}.parquet.

Memory usage: ~50MB per tile (one tile in memory at a time).

Output schema
-------------
fire_key, year, tile_id, grid_col, grid_row, centroid_lon, centroid_lat,
embedding (list of 128 floats)

Usage
-----
    python extract_tessera_embeddings.py camp_fire
    python extract_tessera_embeddings.py camp_fire --years 2017 2018
    python extract_tessera_embeddings.py camp_fire --reducer mean
    python extract_tessera_embeddings.py camp_fire --tile-size 500
"""

import argparse
import logging
import os
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box
from rasterio.transform import rowcol

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import (
    EPSG,
    FIRES,
    FIRE_PERIMETERS_DIR,
    PROCESSED_DIR,
    TESSERA_DIR,
    TILE_SIZE_M,
)
from utils import get_utm_epsg


# ---------------------------------------------------------------------------
# Tile grid (UTM)
# ---------------------------------------------------------------------------

def create_utm_tile_grid(
    perimeter_gdf: gpd.GeoDataFrame,
    fire_key: str,
    tile_size_m: int = TILE_SIZE_M,
    utm_epsg: int | None = None,
) -> gpd.GeoDataFrame:
    """
    Build a regular square tile grid in UTM over the fire perimeter.

    Parameters
    ----------
    perimeter_gdf : gpd.GeoDataFrame
        Fire perimeter in any CRS — reprojected to UTM internally.
    fire_key : str
        Used as tile ID prefix.
    tile_size_m : int
        Tile side length in metres.
    utm_epsg : int, optional
        UTM EPSG code. Inferred from centroid if not provided.

    Returns
    -------
    gpd.GeoDataFrame
        Tile grid in UTM with columns: tile_id, grid_col, grid_row,
        centroid_lon, centroid_lat, geometry.
    """
    gdf_wgs84 = perimeter_gdf.to_crs(epsg=EPSG)
    if utm_epsg is None:
        utm_epsg = get_utm_epsg(gdf_wgs84)

    gdf_utm = gdf_wgs84.to_crs(epsg=utm_epsg)
    aoi_shape = gdf_utm.geometry.union_all()

    minx, miny, maxx, maxy = aoi_shape.bounds
    x_edges = np.arange(minx, maxx + tile_size_m, tile_size_m)
    y_edges = np.arange(miny, maxy + tile_size_m, tile_size_m)

    tiles = []
    for i in range(len(x_edges) - 1):
        for j in range(len(y_edges) - 1):
            tile = box(x_edges[i], y_edges[j], x_edges[i + 1], y_edges[j + 1])
            if not tile.intersects(aoi_shape):
                continue
            centroid_utm = tile.centroid
            tiles.append({
                'geometry': tile,
                'tile_id': f'{fire_key}_{tile_size_m}_{i}_{j}',
                'grid_col': i,
                'grid_row': j,
                'centroid_utm_x': centroid_utm.x,
                'centroid_utm_y': centroid_utm.y,
            })

    grid_utm = gpd.GeoDataFrame(tiles, crs=f'EPSG:{utm_epsg}')

    # Compute WGS84 centroids for the output schema
    centroids_wgs84 = grid_utm.to_crs(epsg=EPSG).geometry.centroid
    grid_utm['centroid_lon'] = centroids_wgs84.x
    grid_utm['centroid_lat'] = centroids_wgs84.y

    logger.info(f"  Tile grid: {len(grid_utm)} tiles at {tile_size_m}m in EPSG:{utm_epsg}")
    return grid_utm


# ---------------------------------------------------------------------------
# Zonal sampling from a single TESSERA tile
# ---------------------------------------------------------------------------

def sample_grid_cells_from_tile(
    tile_array: np.ndarray,
    tile_transform,
    tile_crs,
    grid_cells: gpd.GeoDataFrame,
    utm_epsg: int,
    reducer: str = "median",
) -> list[dict]:
    """
    Extract zonal-median embeddings for grid cells that overlap one TESSERA tile.

    Parameters
    ----------
    tile_array : np.ndarray
        Shape (H, W, 128) — one dequantized TESSERA tile.
    tile_transform : rasterio.Affine
        Geospatial transform for the tile.
    tile_crs : CRS
        Coordinate reference system of the tile.
    grid_cells : gpd.GeoDataFrame
        Subset of the 500m grid in UTM that overlaps this TESSERA tile.
    utm_epsg : int
        UTM EPSG code for the grid cells.
    reducer : str
        'median' or 'mean'.

    Returns
    -------
    list of dicts with tile_id and embedding for each valid grid cell.
    """
    # Reproject grid cells to the TESSERA tile's CRS for pixel lookup
    grid_in_tile_crs = grid_cells.to_crs(tile_crs)

    H, W = tile_array.shape[:2]
    results = []

    for _, row in grid_in_tile_crs.iterrows():
        geom = row.geometry
        minx, miny, maxx, maxy = geom.bounds

        # Convert geographic bounds to pixel coordinates
        row_top, col_left = rowcol(tile_transform, minx, maxy)
        row_bot, col_right = rowcol(tile_transform, maxx, miny)

        r0 = max(0, int(row_top))
        r1 = min(H, int(row_bot) + 1)
        c0 = max(0, int(col_left))
        c1 = min(W, int(col_right) + 1)

        if r1 <= r0 or c1 <= c0:
            continue

        patch = tile_array[r0:r1, c0:c1, :]
        valid_mask = ~np.all(patch == 0, axis=-1)
        if not valid_mask.any():
            continue

        valid_pixels = patch[valid_mask]
        if reducer == "median":
            embedding = np.median(valid_pixels, axis=0)
        else:
            embedding = np.mean(valid_pixels, axis=0)

        results.append({
            'tile_id': row['tile_id'],
            'embedding': embedding.tolist(),
        })

    return results


def find_overlapping_grid_cells(
    tile_lon: float,
    tile_lat: float,
    grid_utm: gpd.GeoDataFrame,
    utm_epsg: int,
) -> gpd.GeoDataFrame:
    """
    Find 500m grid cells whose centroid falls within a TESSERA 0.1° tile.

    Using centroid-within (rather than geometry intersection) as the membership
    rule means each grid cell is claimed by exactly one TESSERA tile, avoiding
    double-counting at boundaries.

    Parameters
    ----------
    tile_lon, tile_lat : float
        Center coordinates of the TESSERA tile in WGS84.
    grid_utm : gpd.GeoDataFrame
        Full 500m grid in UTM.
    utm_epsg : int
        UTM EPSG code.

    Returns
    -------
    gpd.GeoDataFrame
        Subset of grid_utm whose centroids fall within the TESSERA tile.
    """
    # TESSERA tiles are 0.1° x 0.1° centered on (tile_lon, tile_lat)
    half = 0.05
    tessera_box_wgs84 = box(
        tile_lon - half, tile_lat - half,
        tile_lon + half, tile_lat + half,
    )

    tessera_gdf = gpd.GeoDataFrame(
        geometry=[tessera_box_wgs84], crs=f"EPSG:{EPSG}"
    ).to_crs(epsg=utm_epsg)
    tessera_box_utm = tessera_gdf.geometry.iloc[0]

    centroids = grid_utm.geometry.centroid
    mask = centroids.within(tessera_box_utm)

    return grid_utm[mask].copy()


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def extract_tessera_for_fire(
    fire_key: str,
    years: list[int] | None = None,
    tile_size_m: int = TILE_SIZE_M,
    reducer: str = "median",
    auto_download: bool = False,
) -> None:
    """
    Extract TESSERA tile embeddings for a fire across multiple years.

    Processes one TESSERA tile at a time (no mosaic merge) for low memory usage.
    Tiles must be pre-downloaded unless auto_download=True.

    Parameters
    ----------
    fire_key : str
        Key in FIRES dict (e.g. 'camp_fire').
    years : list[int], optional
        Years to extract. Defaults to FIRES[fire_key]['all_years'].
    tile_size_m : int
        Tile side length in metres.
    reducer : str
        Pixel aggregation: 'median' or 'mean'.
    auto_download : bool
        If True, allow geotessera to download missing tiles.
        Default False (offline mode — assumes tiles already in TESSERA_DIR).
    """
    from geotessera import GeoTessera

    perimeter_path = FIRE_PERIMETERS_DIR / f"{fire_key}_perimeter.geojson"
    bbox_path = FIRE_PERIMETERS_DIR / f"{fire_key}_bbox.geojson"

    for path in (perimeter_path, bbox_path):
        if not path.exists():
            raise FileNotFoundError(
                f"GeoJSON not found: {path}\nRun create_fire_geos.py first."
            )

    perimeter_gdf = gpd.read_file(perimeter_path)
    bbox_gdf = gpd.read_file(bbox_path)

    gdf_wgs84 = perimeter_gdf.to_crs(epsg=EPSG)
    utm_epsg = get_utm_epsg(gdf_wgs84)

    bbox_wgs84 = tuple(float(x) for x in bbox_gdf.to_crs(epsg=EPSG).total_bounds)

    TESSERA_DIR.mkdir(parents=True, exist_ok=True)
    gt = GeoTessera(embeddings_dir=str(TESSERA_DIR))

    # Build the 500m grid once (shared across all years)
    tile_grid = create_utm_tile_grid(perimeter_gdf, fire_key, tile_size_m, utm_epsg)

    out_dir = PROCESSED_DIR / "tessera"
    out_dir.mkdir(parents=True, exist_ok=True)

    fire_years = years or FIRES[fire_key]['all_years']

    for year in fire_years:
        out_path = out_dir / f"{fire_key}_{year}.parquet"
        if out_path.exists():
            logger.info(f"[{fire_key}] {year} already processed → {out_path}")
            continue

        logger.info(f"[{fire_key}] Processing TESSERA tiles for {year}...")

        tessera_tiles = list(gt.registry.iter_tiles_in_region(bbox_wgs84, year))
        if not tessera_tiles:
            logger.warning(f"  No TESSERA tiles for {fire_key} / {year}. Skipping.")
            continue

        logger.info(f"  Found {len(tessera_tiles)} TESSERA tiles to process.")

        all_records = []
        processed_tile_ids = set()  # prevents double-counting at tile boundaries

        try:
            # TODO: verify fetch_embeddings kwarg name for auto_download once
            # geotessera API is confirmed (likely auto_download=auto_download)
            tile_gen = gt.fetch_embeddings(tessera_tiles, auto_download=auto_download)
            for t_year, t_lon, t_lat, tile_array, tile_crs, tile_transform in tile_gen:
                overlap = find_overlapping_grid_cells(
                    t_lon, t_lat, tile_grid, utm_epsg
                )

                # Skip grid cells already claimed by a previous TESSERA tile
                new_cells = overlap[~overlap['tile_id'].isin(processed_tile_ids)]
                if new_cells.empty:
                    continue

                results = sample_grid_cells_from_tile(
                    tile_array=tile_array,
                    tile_transform=tile_transform,
                    tile_crs=tile_crs,
                    grid_cells=new_cells,
                    utm_epsg=utm_epsg,
                    reducer=reducer,
                )

                for r in results:
                    processed_tile_ids.add(r['tile_id'])

                all_records.extend(results)
                logger.info(
                    f"    Tile ({t_lon:.2f}, {t_lat:.2f}): "
                    f"{len(results)} grid cells extracted"
                )

        except FileNotFoundError as e:
            logger.error(
                f"  Missing tile files for {year}. "
                f"Run download_tessera_tiles.py on local machine first.\n  {e}"
            )
            continue

        if not all_records:
            logger.warning(f"  No valid grid cells for {fire_key} / {year}.")
            continue

        # Merge embedding results with grid metadata
        records_df = pd.DataFrame(all_records)
        grid_meta = tile_grid[
            ['tile_id', 'grid_col', 'grid_row', 'centroid_lon', 'centroid_lat']
        ]
        df = records_df.merge(grid_meta, on='tile_id', how='left')
        df['fire_key'] = fire_key
        df['year'] = year

        df = df[[
            'fire_key', 'year', 'tile_id', 'grid_col', 'grid_row',
            'centroid_lon', 'centroid_lat', 'embedding'
        ]]

        df.to_parquet(out_path, index=False)
        logger.info(
            f"  Saved {len(df)} tiles "
            f"({len(tile_grid) - len(df)} skipped) → {out_path}"
        )

    logger.info(f"[{fire_key}] Extraction complete.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description=(
            'Extract TESSERA tile embeddings for a fire defined in '
            'constants.FIRES. Processes pre-downloaded tiles into 500m '
            'grid cell embeddings. Saves one parquet per year to '
            'data/processed/tessera/.'
        )
    )
    parser.add_argument(
        'fire_key',
        type=str,
        help=f'Fire key — one of: {list(FIRES.keys())}',
    )
    parser.add_argument(
        '--years', type=int, nargs='+', default=None,
        help='Subset of years to extract (default: all_years from FIRES dict).',
    )
    parser.add_argument(
        '--tile-size', type=int, default=TILE_SIZE_M,
        help=f'Tile side length in metres (default: {TILE_SIZE_M})',
    )
    parser.add_argument(
        '--reducer', type=str, default='median', choices=['median', 'mean'],
        help='Pixel aggregation method (default: median)',
    )
    parser.add_argument(
        '--auto-download', action='store_true',
        help='Allow geotessera to download missing tiles (use if VM has access).',
    )
    args = parser.parse_args()

    if args.fire_key not in FIRES:
        raise SystemExit(
            f"Unknown fire key '{args.fire_key}'. Available: {list(FIRES.keys())}"
        )

    extract_tessera_for_fire(
        fire_key=args.fire_key,
        years=args.years,
        tile_size_m=args.tile_size,
        reducer=args.reducer,
        auto_download=args.auto_download,
    )
