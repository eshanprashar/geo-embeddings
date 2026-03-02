"""
extract_tessera_embeddings.py

Extract TESSERA tile embeddings for a fire across multiple years using the
geotessera Python package (no GEE required).

Strategy
--------
For each (fire, year):
  1. Fetch a full mosaic over the buffered bounding box in UTM via
     gt.fetch_mosaic_for_region(). This downloads missing tiles to TESSERA_DIR
     and merges them into a single (H, W, 128) array.
  2. Build a 500m tile grid in UTM, clipped to the fire perimeter polygon.
  3. For each tile, sample pixels from the mosaic and reduce to a 128-dim vector.
  4. Save results to data/processed/tessera/{fire_key}_{year}.parquet.

Output schema
-------------
fire_key, year, tile_id, grid_col, grid_row, centroid_lon, centroid_lat,
embedding (list of 128 floats)

Usage
-----
    python extract_tessera_embeddings.py camp_fire
    python extract_tessera_embeddings.py camp_fire --years 2017 2018
    python extract_tessera_embeddings.py camp_fire --reducer mean
    python extract_tessera_embeddings.py camp_fire --tile-size 250
"""

import argparse
import os
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box
from rasterio.transform import rowcol

import logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import (
    EPSG,
    FIRES,
    FIRE_PERIMETERS_DIR,
    PROCESSED_DIR,
    TESSERA_DIR,
    TESSERA_NUM_BANDS,
    TILE_SIZE_M,
)
from utils import get_utm_epsg, pre_years, post_years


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

    Unlike the degree-based grid in extract_ae_embeddings.py, this creates
    tiles in projected coordinates (exact meters) and clips to the perimeter.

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
    aoi_shape = gdf_utm.geometry.union_all()  # geopandas 1.x; replaces deprecated unary_union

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
# Mosaic sampling
# ---------------------------------------------------------------------------

def sample_tile(
    mosaic: np.ndarray,
    transform,
    tile_geom,
    reducer: str = "median",
) -> np.ndarray | None:
    """
    Aggregate mosaic pixels within a single tile geometry.

    Parameters
    ----------
    mosaic : np.ndarray
        Shape (H, W, 128) in the same CRS as tile_geom.
    transform : rasterio.Affine
        Geospatial transform for the mosaic.
    tile_geom : shapely geometry
        Tile polygon in the same CRS as the mosaic.
    reducer : str
        'median' or 'mean'.

    Returns
    -------
    np.ndarray of shape (128,), or None if no valid pixels in the tile.
    """
    minx, miny, maxx, maxy = tile_geom.bounds

    # rasterio rowcol: row increases downward, so top of tile = maxy
    row_top, col_left = rowcol(transform, minx, maxy)
    row_bot, col_right = rowcol(transform, maxx, miny)

    H, W = mosaic.shape[:2]
    r0 = max(0, int(row_top))
    r1 = min(H, int(row_bot) + 1)
    c0 = max(0, int(col_left))
    c1 = min(W, int(col_right) + 1)

    if r1 <= r0 or c1 <= c0:
        return None

    patch = mosaic[r0:r1, c0:c1, :]           # (h, w, 128)
    valid_mask = ~np.all(patch == 0, axis=-1)  # zero pixels are nodata
    if not valid_mask.any():
        return None

    valid_pixels = patch[valid_mask]           # (n, 128)
    return np.median(valid_pixels, axis=0) if reducer == "median" else np.mean(valid_pixels, axis=0)


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def extract_tessera_for_fire(
    fire_key: str,
    years: list[int] | None = None,
    tile_size_m: int = TILE_SIZE_M,
    reducer: str = "median",
) -> None:
    """
    Extract TESSERA tile embeddings for a fire across multiple years.

    Reads the pre-saved GeoJSON perimeter and bbox from FIRE_PERIMETERS_DIR.
    Saves one parquet file per year to PROCESSED_DIR/tessera/.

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
    utm_crs = f"EPSG:{utm_epsg}"

    # bbox as (minx, miny, maxx, maxy) in WGS84 for geotessera
    bbox_wgs84 = tuple(bbox_gdf.to_crs(epsg=EPSG).total_bounds)

    TESSERA_DIR.mkdir(parents=True, exist_ok=True)
    gt = GeoTessera(embeddings_dir=str(TESSERA_DIR))

    tile_grid = create_utm_tile_grid(perimeter_gdf, fire_key, tile_size_m, utm_epsg)

    out_dir = PROCESSED_DIR / "tessera"
    out_dir.mkdir(parents=True, exist_ok=True)

    fire_years = years or FIRES[fire_key]['all_years']

    for year in fire_years:
        logger.info(f"[{fire_key}] Fetching TESSERA mosaic for {year}...")
        try:
            mosaic, transform, crs = gt.fetch_mosaic_for_region(
                bbox_wgs84, year=year, target_crs=utm_crs
            )
        except Exception as e:
            logger.warning(f"  Skipping {year}: {e}")
            continue

        logger.info(f"  Mosaic shape: {mosaic.shape}, CRS: {crs}")

        records = []
        skipped = 0
        for _, row in tile_grid.iterrows():
            embedding = sample_tile(mosaic, transform, row.geometry, reducer=reducer)
            if embedding is None:
                skipped += 1
                continue
            records.append({
                'fire_key': fire_key,
                'year': year,
                'tile_id': row['tile_id'],
                'grid_col': row['grid_col'],
                'grid_row': row['grid_row'],
                'centroid_lon': row['centroid_lon'],
                'centroid_lat': row['centroid_lat'],
                'embedding': embedding.tolist(),
            })

        if not records:
            logger.warning(f"  No valid tiles for {fire_key} / {year}. Skipping.")
            continue

        df = pd.DataFrame(records)
        out_path = out_dir / f"{fire_key}_{year}.parquet"
        df.to_parquet(out_path, index=False)
        logger.info(f"  Saved {len(df)} tiles ({skipped} skipped) → {out_path}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description=(
            'Extract TESSERA tile embeddings for a fire defined in '
            'constants.FIRES. Saves one parquet per year to '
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
    )
