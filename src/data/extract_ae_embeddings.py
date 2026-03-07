"""
extract_ae_embeddings.py

Extract AlphaEarth tile embeddings for a fire across multiple years via
Google Earth Engine (GEE). Requires GEE authentication and project access.

Strategy
--------
For each (fire, year):
  1. Load the pre-saved fire perimeter GeoJSON from FIRE_PERIMETERS_DIR.
  2. Build a 500m tile grid locally in WGS84 (degree-based approximation),
     clipped to the fire perimeter polygon, and upload to GEE as a
     FeatureCollection.
  3. Fetch the AlphaEarth annual embedding image (GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL)
     for the given year, mosaicked over the fire geometry.
  4. Run reduceRegions (median or mean) at 10m native resolution to aggregate
     pixels within each tile to a single 64-dim vector.
  5. Add fire_key and year as properties, then export the FeatureCollection
     to Google Drive as a GeoJSON file.

Output
------
Google Drive folder: earth_embedding_atlas/

Small fires (n_tiles ≤ GEE_CHUNK_SIZE):
  {fire_key}_alphaearth_{year}_{tile_size}m.geojson

Large fires (n_tiles > GEE_CHUNK_SIZE, e.g. Dixie Fire):
  {fire_key}_alphaearth_{year}_{tile_size}m_chunk000.csv
  {fire_key}_alphaearth_{year}_{tile_size}m_chunk001.csv
  …

Merge chunks locally after Drive download:
  import glob, pandas as pd
  chunks = sorted(glob.glob(f'data/processed/alphaearth/{fire_key}_{year}_chunk*.csv'))
  df = pd.concat([pd.read_csv(c) for c in chunks])

Schema
------
fire_key, year, tile_id, grid_col, grid_row, centroid_lon, centroid_lat,
A00 … A63 (64 embedding dimensions)

Note: GEE exports are async. Run monitor_tasks() to block until completion,
then download from Drive manually (or via Drive API) to data/processed/alphaearth/.

Usage
-----
    python extract_ae_embeddings.py camp_fire
    python extract_ae_embeddings.py camp_fire --years 2017 2018
    python extract_ae_embeddings.py camp_fire --reducer mean
    python extract_ae_embeddings.py camp_fire --tile-size 500
"""

import argparse
import os
import sys
import time
import cProfile
import pstats
import io

import ee
import geopandas as gpd
import numpy as np
from shapely.geometry import box, Polygon, MultiPolygon
from typing import Union

import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (
    GEE_PROJECT,
    COLLECTION_ID,
    EMBEDDING_BANDS,
    AE_NUM_BANDS,
    EPSG,
    CRS,
    FIRES,
    FIRE_PERIMETERS_DIR,
    TILE_SIZE_M,
    GEE_CHUNK_SIZE,
)
from utils import pre_years, post_years

# Authenticate Earth Engine usage
# To force re-auth: earthengine authenticate --force
ee.Authenticate()
ee.Initialize(project=GEE_PROJECT)
print(ee.__version__)


# ---------------------------------------------------------------------------
# Tile grid
# ---------------------------------------------------------------------------

def create_tile_grid(
    name_prefix: str,
    aoi: Union[gpd.GeoDataFrame, Polygon, MultiPolygon],
    tile_size_m: int = TILE_SIZE_M,
    profile: bool = False,
) -> tuple[ee.FeatureCollection, int]:
    """
    Generate a regular grid of square tiles covering an AOI geometry.

    Creates the grid locally in GeoPandas (WGS84 degree-based approximation),
    then uploads to GEE as a FeatureCollection.

    Parameters
    ----------
    name_prefix : str
        Short label used as a tile ID prefix (e.g. 'camp_fire').
    aoi : GeoDataFrame, Polygon, or MultiPolygon
        Area of interest in EPSG:4326.
    tile_size_m : int
        Side length of each square tile in meters. Default TILE_SIZE_M (500).
    profile : bool
        If True, prints cProfile stats.

    Returns
    -------
    tuple[list[ee.Feature], int]
        The raw Python list of ee.Feature objects and the tile count.
        The caller is responsible for wrapping into ee.FeatureCollection
        so that chunking can slice the Python list before any GEE object
        is created — avoiding the payload inflation that occurs when a large
        ee.FeatureCollection is referenced inside a .toList().slice() chain.
    """
    pr = cProfile.Profile()
    if profile:
        pr.enable()

    if isinstance(aoi, gpd.GeoDataFrame):
        aoi_shape = aoi.geometry.union_all()  # geopandas 1.x; replaces deprecated unary_union
    elif isinstance(aoi, (Polygon, MultiPolygon)):
        aoi_shape = aoi
    else:
        raise TypeError(f"Expected GeoDataFrame, Polygon or MultiPolygon, got {type(aoi)}")

    min_lon, min_lat, max_lon, max_lat = aoi_shape.bounds
    center_lat = (min_lat + max_lat) / 2
    lat_step = tile_size_m / 111_320
    lon_step = tile_size_m / (111_320 * np.cos(np.radians(center_lat)))

    lon_edges = np.arange(min_lon, max_lon + lon_step, lon_step)
    lat_edges = np.arange(min_lat, max_lat + lat_step, lat_step)

    tiles = []
    for i in range(len(lon_edges) - 1):
        for j in range(len(lat_edges) - 1):
            tile = box(lon_edges[i], lat_edges[j], lon_edges[i + 1], lat_edges[j + 1])
            centroid = tile.centroid
            tiles.append({
                'geometry': tile,
                'tile_id': f'{name_prefix}_{tile_size_m}_{i}_{j}',
                'grid_col': i,
                'grid_row': j,
                'centroid_lon': centroid.x,
                'centroid_lat': centroid.y,
            })

    grid_gdf = gpd.GeoDataFrame(tiles, crs=CRS)
    grid_gdf = grid_gdf[grid_gdf.intersects(aoi_shape)].reset_index(drop=True)

    features = []
    for _, row in grid_gdf.iterrows():
        geom = ee.Geometry(row.geometry.__geo_interface__)
        props = {
            'tile_id': row['tile_id'],
            'grid_col': row['grid_col'],
            'grid_row': row['grid_row'],
            'centroid_lon': row['centroid_lon'],
            'centroid_lat': row['centroid_lat'],
        }
        features.append(ee.Feature(geom, props))

    if profile:
        pr.disable()
        s = io.StringIO()
        pstats.Stats(pr, stream=s).sort_stats('cumulative').print_stats(20)
        print(s.getvalue())

    return features, len(features)


# ---------------------------------------------------------------------------
# Embedding retrieval
# ---------------------------------------------------------------------------

def get_embedding_image(year: int, geometry: ee.Geometry) -> ee.Image:
    """
    Retrieve the AlphaEarth annual embedding image for a given year.

    Parameters
    ----------
    year : int
        Calendar year (2017–2024).
    geometry : ee.Geometry
        Spatial filter for the image collection.

    Returns
    -------
    ee.Image
        A 64-band image (A00–A63) mosaicked from overlapping tiles.
    """
    collection = (
        ee.ImageCollection(COLLECTION_ID)
        .filterDate(f"{year}-01-01", f"{year + 1}-01-01")
        .filterBounds(geometry)
    )
    return collection.mosaic().select(EMBEDDING_BANDS)


def extract_tile_embeddings(
    tile_grid: ee.FeatureCollection,
    embedding_image: ee.Image,
    reducer: str = "median",
) -> ee.FeatureCollection:
    """
    Aggregate pixel values within each tile to a single 64-dim vector.

    Parameters
    ----------
    tile_grid : ee.FeatureCollection
    embedding_image : ee.Image
    reducer : str
        'median' or 'mean'.
    """
    if reducer == "median":
        ee_reducer = ee.Reducer.median()
    elif reducer == "mean":
        ee_reducer = ee.Reducer.mean()
    else:
        raise ValueError(f"Unsupported reducer '{reducer}'. Use 'median' or 'mean'.")

    return embedding_image.reduceRegions(
        collection=tile_grid,
        reducer=ee_reducer,
        scale=10,  # Native AlphaEarth resolution
    )


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def export_to_drive(
    feature_collection: ee.FeatureCollection,
    description: str,
    folder: str = "earth_embedding_atlas",
    file_format: str = "GeoJSON",
) -> ee.batch.Task:
    """
    Export a FeatureCollection to Google Drive as an async GEE task.

    Parameters
    ----------
    feature_collection : ee.FeatureCollection
    description : str
        Task name and output filename (e.g. 'camp_fire_alphaearth_2018_250m').
    folder : str
        Google Drive folder (created automatically if absent).
    file_format : str
        'GeoJSON' (default) or 'CSV'.
    """
    task = ee.batch.Export.table.toDrive(
        collection=feature_collection,
        description=description,
        folder=folder,
        fileFormat=file_format,
    )
    task.start()
    logger.info(f"Started export task: {description}")
    return task


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def extract_embeddings_for_fire(
    fire_key: str,
    years: list[int] | None = None,
    tile_size_m: int = TILE_SIZE_M,
    reducer: str = "median",
    export_folder: str = "earth_embedding_atlas",
) -> list[ee.batch.Task]:
    """
    Extract AlphaEarth tile embeddings for a single fire across multiple years.

    Reads the pre-saved GeoJSON perimeter from FIRE_PERIMETERS_DIR, builds a
    tile grid once, then loops over years to extract and export embeddings.

    Parameters
    ----------
    fire_key : str
        Key in FIRES dict (e.g. 'camp_fire').
    years : list[int], optional
        Years to extract. Defaults to FIRES[fire_key]['all_years'].
    tile_size_m : int
        Tile side length in metres. Default TILE_SIZE_M.
    reducer : str
        Pixel aggregation: 'median' or 'mean'.
    export_folder : str
        Google Drive folder for exports.

    Returns
    -------
    list[ee.batch.Task]
        One started export task per year.
    """
    perimeter_path = FIRE_PERIMETERS_DIR / f"{fire_key}_perimeter.geojson"
    if not perimeter_path.exists():
        raise FileNotFoundError(
            f"Perimeter GeoJSON not found: {perimeter_path}\n"
            "Run create_fire_geos.py first."
        )

    gdf = gpd.read_file(perimeter_path).to_crs(epsg=EPSG)
    fire_years = years or FIRES[fire_key]['all_years']

    logger.info(f"Creating {tile_size_m}m tile grid for '{fire_key}'...")
    features, n_tiles = create_tile_grid(fire_key, gdf, tile_size_m=tile_size_m, profile=True)
    logger.info(f"  {n_tiles} tiles (GEE_CHUNK_SIZE={GEE_CHUNK_SIZE})")

    ee_geometry = ee.Geometry(gdf.geometry.iloc[0].__geo_interface__)
    chunked = n_tiles > GEE_CHUNK_SIZE

    tasks = []
    for year in fire_years:
        logger.info(f"Extracting '{fire_key}' / {year}...")
        image = get_embedding_image(year, geometry=ee_geometry)

        if not chunked:
            # Wrap all features into a single FeatureCollection — safe since n_tiles ≤ GEE_CHUNK_SIZE.
            tile_grid = ee.FeatureCollection(features)
            embeddings = extract_tile_embeddings(tile_grid, image, reducer=reducer)
            embeddings = embeddings.map(lambda f: f.set({'fire_key': fire_key, 'year': year}))
            description = f"{fire_key}_alphaearth_{year}_{tile_size_m}m"
            task = export_to_drive(embeddings, description=description, folder=export_folder)
            tasks.append(task)
        else:
            # Slice the Python list BEFORE creating ee.FeatureCollection so each chunk
            # is a fully independent GEE object with no reference to the full feature list.
            # This keeps the serialized computation graph small enough to stay under the
            # 10MB request payload limit. (toList().slice() on a large FeatureCollection
            # still serializes all N features in every chunk's graph — Python slicing avoids that.)
            n_chunks = (n_tiles + GEE_CHUNK_SIZE - 1) // GEE_CHUNK_SIZE
            logger.info(f"  Chunking into {n_chunks} tasks of ≤{GEE_CHUNK_SIZE} tiles each.")
            for chunk_idx in range(n_chunks):
                start = chunk_idx * GEE_CHUNK_SIZE
                end = min(start + GEE_CHUNK_SIZE, n_tiles)
                chunk_grid = ee.FeatureCollection(features[start:end])
                chunk_embeddings = extract_tile_embeddings(chunk_grid, image, reducer=reducer)
                chunk_embeddings = chunk_embeddings.map(
                    lambda f: f.set({'fire_key': fire_key, 'year': year})
                )
                description = f"{fire_key}_alphaearth_{year}_{tile_size_m}m_chunk{chunk_idx:03d}"
                task = export_to_drive(
                    chunk_embeddings,
                    description=description,
                    folder=export_folder,
                    file_format="CSV",
                )
                tasks.append(task)

    logger.info(f"Submitted {len(tasks)} export task(s) for '{fire_key}'.")
    return tasks


# ---------------------------------------------------------------------------
# Task monitoring
# ---------------------------------------------------------------------------

def monitor_tasks(
    tasks: list[ee.batch.Task],
    poll_interval_s: int = 30,
) -> dict[str, str]:
    """
    Block and poll GEE export tasks until all complete or fail.

    Returns
    -------
    dict[str, str]
        Mapping of task description → final state ('COMPLETED' or 'FAILED').
    """
    task_names = {
        id(t): t.status().get("description", f"task_{i}")
        for i, t in enumerate(tasks)
    }
    pending = set(range(len(tasks)))

    while pending:
        for i in list(pending):
            status = tasks[i].status()
            state = status.get("state", "UNKNOWN")
            name = task_names[id(tasks[i])]
            if state in ("COMPLETED", "FAILED", "CANCELLED"):
                symbol = "✓" if state == "COMPLETED" else "✗"
                print(f"  {symbol} {name}: {state}")
                if state == "FAILED":
                    print(f"    Error: {status.get('error_message', 'unknown')}")
                pending.discard(i)

        if pending:
            print(f"  {len(pending)} task(s) still running... (checking in {poll_interval_s}s)")
            time.sleep(poll_interval_s)

    print(f"\nAll {len(tasks)} tasks finished.")
    return {task_names[id(t)]: t.status().get("state", "UNKNOWN") for t in tasks}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description=(
            'Extract AlphaEarth tile embeddings for a fire defined in '
            'constants.FIRES. Exports one GeoJSON per year to Google Drive.'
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

    tasks = extract_embeddings_for_fire(
        fire_key=args.fire_key,
        years=args.years,
        tile_size_m=args.tile_size,
        reducer=args.reducer,
    )
    monitor_tasks(tasks)
