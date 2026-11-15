"""
export_ndvi.py — Earth Engine script to export annual NDVI composites.

Exports growing-season (Jun–Sep) median NDVI from Landsat 8/9
per 500m tile grid for each fire region, 2017–2024.

Tile grids are reconstructed inline from fire perimeter GeoJSONs
(same approach as extract_ae_embeddings.py — no EE asset upload needed).

This script runs locally but requires Earth Engine authentication.
Exports go to Google Drive as CSVs, then ingested with ingest_ndvi.py.

Prerequisites:
  - Earth Engine account authenticated (ee.Authenticate())
  - Fire perimeter GeoJSONs in data/raw/fire_perimeters/{fire_key}_perimeter.geojson

Usage:
  python export_ndvi.py --fire camp_fire
  python export_ndvi.py --all
  python export_ndvi.py --fire camp_fire --years 2019 2020 2021
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import ee
import geopandas as gpd
import numpy as np
from shapely.geometry import box

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
from constants import (
    GEE_PROJECT,
    TILE_SIZE_M,
    LANDSAT_8,
    LANDSAT_9,
    GEE_CHUNK_SIZE
)
FIRE_KEYS = [
    "camp_fire",
    "creek_fire",
    "dixie_fire",
    "marshall_fire",
    "hermits_peak_fire",
]

ALL_YEARS = list(range(2017, 2025))

# Growing season window
SEASON_START_MONTH = 6  # June
SEASON_END_MONTH = 9    # September

# Drive export settings
DRIVE_FOLDER = "ndvi_exports"

# ---------------------------------------------------------------------------
# Tile grid construction (local, same pattern as AlphaEarth extraction)
# ---------------------------------------------------------------------------
def create_tile_grid_local(
    perimeter_gdf: gpd.GeoDataFrame,
    fire_key: str,
    tile_size_m: int = TILE_SIZE_M,
) -> list[dict]:
    """
    Generate a regular grid of square tiles covering a fire perimeter.
    Creates the grid locally in Python (no EE dependency for grid creation).
    """
    aoi_shape = perimeter_gdf.geometry.union_all()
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
            if not tile.intersects(aoi_shape):
                continue
            centroid = tile.centroid
            tiles.append({
                "geometry": tile,
                "tile_id": f"{fire_key}_{tile_size_m}_{i}_{j}",
                "grid_col": i,
                "grid_row": j,
                "centroid_lon": centroid.x,
                "centroid_lat": centroid.y,
            })

    logger.info(f"  Tile grid: {len(tiles)} tiles at {tile_size_m}m")
    return tiles


def tiles_to_ee_features(tiles: list[dict]) -> list:
    """Convert local tile dicts to ee.Feature objects."""
    features = []
    for t in tiles:
        geom = ee.Geometry(t["geometry"].__geo_interface__)
        props = {
            "tile_id": t["tile_id"],
            "grid_col": t["grid_col"],
            "grid_row": t["grid_row"],
            "centroid_lon": t["centroid_lon"],
            "centroid_lat": t["centroid_lat"],
        }
        features.append(ee.Feature(geom, props))
    return features


# ---------------------------------------------------------------------------
# NDVI computation
# ---------------------------------------------------------------------------
def compute_landsat_ndvi(image):
    """Compute NDVI from Landsat 8/9 Collection 2 Level 2 surface reflectance."""
    nir = image.select("SR_B5").multiply(0.0000275).add(-0.2)
    red = image.select("SR_B4").multiply(0.0000275).add(-0.2)
    ndvi = nir.subtract(red).divide(nir.add(red)).rename("NDVI")

    qa = image.select("QA_PIXEL")
    cloud_mask = (
        qa.bitwiseAnd(1 << 3).eq(0)
        .And(qa.bitwiseAnd(1 << 4).eq(0))
        .And(qa.bitwiseAnd(1 << 5).eq(0))
    )
    return ndvi.updateMask(cloud_mask).copyProperties(image, ["system:time_start"])


def get_ndvi_composite(year: int, geometry) -> ee.Image:
    """Get growing-season median NDVI for a given year and region."""
    start = ee.Date.fromYMD(year, SEASON_START_MONTH, 1)
    end = ee.Date.fromYMD(year, SEASON_END_MONTH, 30)

    l8 = (
        ee.ImageCollection(LANDSAT_8)
        .filterDate(start, end)
        .filterBounds(geometry)
        .map(compute_landsat_ndvi)
    )
    l9 = (
        ee.ImageCollection(LANDSAT_9)
        .filterDate(start, end)
        .filterBounds(geometry)
        .map(compute_landsat_ndvi)
    )

    return l8.merge(l9).median().clip(geometry)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def export_ndvi_for_fire(
    fire_key: str,
    perimeter_dir: Path,
    years: list[int] | None = None,
    tile_size_m: int = TILE_SIZE_M,
) -> None:
    """Export growing-season NDVI per tile to Google Drive."""
    perimeter_path = perimeter_dir / f"{fire_key}_perimeter.geojson"
    if not perimeter_path.exists():
        logger.error(f"Perimeter not found: {perimeter_path}")
        return

    logger.info(f"\n{'='*60}")
    logger.info(f"[{fire_key}] Exporting NDVI")
    logger.info(f"{'='*60}")

    perimeter_gdf = gpd.read_file(perimeter_path)
    if perimeter_gdf.crs is None:
        perimeter_gdf = perimeter_gdf.set_crs(epsg=4326)
    else:
        perimeter_gdf = perimeter_gdf.to_crs(epsg=4326)

    # Build tile grid locally
    tiles = create_tile_grid_local(perimeter_gdf, fire_key, tile_size_m)
    n_tiles = len(tiles)

    # Convert to EE features
    ee_features = tiles_to_ee_features(tiles)
    logger.info("ee features created from tiles...")

    # Fire geometry for EE filtering
    aoi_shape = perimeter_gdf.geometry.union_all()
    ee_geometry = ee.Geometry(aoi_shape.__geo_interface__)

    export_years = years or ALL_YEARS
    chunked = n_tiles > GEE_CHUNK_SIZE

    tasks = []
    for year in export_years:
        logger.info(f"  {year}: computing NDVI composite...")
        ndvi_composite = get_ndvi_composite(year, ee_geometry)
        logger.info(f"  {year}: NDVI composite computation done...")

        if not chunked:
            tile_grid = ee.FeatureCollection(ee_features)
            reduced = ndvi_composite.reduceRegions(
                collection=tile_grid,
                reducer=ee.Reducer.median().setOutputs(["ndvi_median"]),
                scale=30,
            )
            task_name = f"{fire_key}_ndvi_{year}"
            logger.info(f"  {year}: Created task for {fire_key} with year {year}")
            task = ee.batch.Export.table.toDrive(
                collection=reduced,
                description=task_name,
                folder=DRIVE_FOLDER,
                fileNamePrefix=task_name,
                fileFormat="CSV",
                selectors=[
                    "tile_id", "grid_col", "grid_row",
                    "centroid_lat", "centroid_lon",
                    "ndvi_median",
                ]
            )
            task.start()
            tasks.append(task)
            logger.info(f"    Started task: {task_name}")
        else:
            n_chunks = (n_tiles + GEE_CHUNK_SIZE - 1) // GEE_CHUNK_SIZE
            logger.info(f"    Chunking into {n_chunks} tasks (n_tiles={n_tiles})")
            for chunk_idx in range(n_chunks):
                start_idx = chunk_idx * GEE_CHUNK_SIZE
                end_idx = min(start_idx + GEE_CHUNK_SIZE, n_tiles)
                chunk_grid = ee.FeatureCollection(ee_features[start_idx:end_idx])
                reduced = ndvi_composite.reduceRegions(
                    collection=chunk_grid,
                    reducer=ee.Reducer.median().setOutputs(["ndvi_median"]),
                    scale=30,
                )
                task_name = f"{fire_key}_ndvi_{year}_chunk{chunk_idx:03d}"
                task = ee.batch.Export.table.toDrive(
                    collection=reduced,
                    description=task_name,
                    folder=DRIVE_FOLDER,
                    fileNamePrefix=task_name,
                    fileFormat="CSV",
                    selectors=[
                        "tile_id", "grid_col", "grid_row",
                        "centroid_lat", "centroid_lon",
                        "ndvi_median",
                    ],
                )
                task.start()
                tasks.append(task)
                logger.info(f"    Started task: {task_name}")

    logger.info(
        f"\n[{fire_key}] {len(tasks)} export tasks submitted.\n"
        f"  Check progress: https://code.earthengine.google.com/tasks\n"
        f"  Files will appear in Drive/{DRIVE_FOLDER}/"
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Export growing-season NDVI composites from Earth Engine."
    )
    parser.add_argument(
        "--fire", type=str, default=None,
        help=f"Fire key — one of: {FIRE_KEYS}",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="Export for all fires.",
    )
    parser.add_argument(
        "--years", type=int, nargs="+", default=None,
        help=f"Years to export (default: {ALL_YEARS})",
    )
    parser.add_argument(
        "--perimeter-dir", type=Path,
        default=Path("data/raw/fire_perimeters"),
        help="Directory containing {fire_key}_perimeter.geojson files.",
    )
    parser.add_argument(
        "--project", type=str, default=None,
        help="EE project ID for initialization.",
    )
    args = parser.parse_args()

    # EE authentication (here, not at import, so export_a480.py can import
    # compute_landsat_ndvi without triggering auth).
    ee.Authenticate()
    ee.Initialize(project=GEE_PROJECT)
    print(ee.__version__)

    if args.all:
        fire_keys = FIRE_KEYS
    elif args.fire:
        if args.fire not in FIRE_KEYS:
            raise SystemExit(f"Unknown fire '{args.fire}'. Available: {FIRE_KEYS}")
        fire_keys = [args.fire]
    else:
        raise SystemExit("Provide --fire <n> or --all.")

    for fk in fire_keys:
        export_ndvi_for_fire(fk, perimeter_dir=args.perimeter_dir, years=args.years)

    logger.info("\nAll tasks submitted. Monitor at https://code.earthengine.google.com/tasks")