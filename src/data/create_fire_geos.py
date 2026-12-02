"""
create_fire_geos.py

Read the MTBS perimeter shapefile, filter to each fire defined in FIRES or
HELD_OUT_FIRES or STRESS_FIRES (constants.py), and save two GeoJSON files per fire:

  data/raw/fire_perimeters/{fire_name}_perimeter.geojson  — exact perimeter
  data/raw/fire_perimeters/{fire_name}_bbox.geojson       — bounding box + buffer

Also caches the resolved Event_ID back into the FIRES dict entry so downstream
scripts can skip re-filtering MTBS.

Usage:
    python create_fire_geos.py              # the five FIRES
    python create_fire_geos.py --fire camp_fire
    python create_fire_geos.py --fire moose_fire   # a held-out fire (decision 014)
    python create_fire_geos.py --fire woolsey_fire # a stress-test fire (decision 019)
"""

import argparse
import json
import os

import geopandas as gpd
from shapely.geometry import box

import logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (
    MTBS_PERIMETERS,
    FIRE_PERIMETERS_DIR,
    ALL_FIRES,
    FIRES,
    EPSG,
    BBOX_BUFFER_KM,
)


def filter_mtbs(mtbs: gpd.GeoDataFrame, fire_key: str) -> gpd.GeoDataFrame:
    """
    Filter the MTBS GeoDataFrame to a single fire using the criteria in ALL_FIRES.

    Applies filters in order:
      1. State via Event_ID[:2] == state
      2. Ignition year via Ig_Date.dt.year == ig_year
      3. Incident name (exact or contains) via Incid_Name
      4. Optional acreage floor via BurnBndAc >= burn_bnd_ac_min

    Parameters
    ----------
    mtbs : gpd.GeoDataFrame
        Full MTBS perimeter dataset.
    fire_key : str
        Key in ALL_FIRES (e.g. 'camp_fire').

    Returns
    -------
    gpd.GeoDataFrame
        Filtered rows matching the fire. Raises SystemExit if 0 or >1 rows found.
    """
    meta = ALL_FIRES[fire_key]
    mask = (
        (mtbs['Event_ID'].str[:2].str.upper() == meta['state'].upper()) &
        (mtbs['Ig_Date'].dt.year == meta['ig_year'])
    )

    if meta['name_match'] == 'exact':
        mask &= mtbs['Incid_Name'].str.upper() == meta['incid_name'].upper()
    else:
        mask &= mtbs['Incid_Name'].str.contains(meta['incid_name'], case=False, na=False)

    if meta['burn_bnd_ac_min'] is not None:
        mask &= mtbs['BurnBndAc'] >= meta['burn_bnd_ac_min']

    result = mtbs[mask].copy()

    if result.empty:
        raise SystemExit(
            f"No MTBS record found for '{fire_key}'. "
            "Check incid_name, ig_year, and state in FIRES (constants.py)."
        )
    if len(result) > 1:
        raise SystemExit(
            f"Multiple MTBS records ({len(result)}) matched '{fire_key}'. "
            "Add a burn_bnd_ac_min filter or tighten incid_name in constants.py.\n"
            f"{result[['Event_ID', 'Incid_Name', 'Ig_Date', 'BurnBndAc']].to_string()}"
        )

    return result


def save_perimeter(gdf: gpd.GeoDataFrame, fire_key: str) -> str:
    """Save the fire perimeter as GeoJSON in EPSG:4326."""
    os.makedirs(FIRE_PERIMETERS_DIR, exist_ok=True)
    out = FIRE_PERIMETERS_DIR / f"{fire_key}_perimeter.geojson"
    gdf.to_crs(epsg=EPSG).to_file(out, driver="GeoJSON")
    logger.info(f"Saved perimeter: {out}")
    return str(out)


def save_bbox(gdf: gpd.GeoDataFrame, fire_key: str, buffer_km: float = BBOX_BUFFER_KM) -> str:
    """
    Compute a buffered bounding box around the fire perimeter and save as GeoJSON.

    The buffer is applied in a local UTM projection for metric accuracy, then
    the result is reprojected back to EPSG:4326.
    """
    from utils import get_utm_epsg
    utm_epsg = get_utm_epsg(gdf.to_crs(epsg=EPSG))
    gdf_utm = gdf.to_crs(epsg=utm_epsg)

    minx, miny, maxx, maxy = gdf_utm.total_bounds
    buf = buffer_km * 1000
    bbox_geom = box(minx - buf, miny - buf, maxx + buf, maxy + buf)

    bbox_gdf = gpd.GeoDataFrame(geometry=[bbox_geom], crs=f"EPSG:{utm_epsg}")
    bbox_gdf = bbox_gdf.to_crs(epsg=EPSG)

    os.makedirs(FIRE_PERIMETERS_DIR, exist_ok=True)
    out = FIRE_PERIMETERS_DIR / f"{fire_key}_bbox.geojson"
    bbox_gdf.to_file(out, driver="GeoJSON")
    logger.info(f"Saved bbox ({buffer_km} km buffer): {out}")
    return str(out)


def process_fire(mtbs: gpd.GeoDataFrame, fire_key: str) -> None:
    """Filter, save perimeter + bbox, and cache the Event_ID for one fire."""
    logger.info(f"Processing '{fire_key}'...")
    gdf = filter_mtbs(mtbs, fire_key)

    event_id = gdf['Event_ID'].iloc[0]
    ALL_FIRES[fire_key]['event_id'] = event_id
    logger.info(f"  Event_ID: {event_id}  |  {gdf['BurnBndAc'].iloc[0]:,} acres")

    save_perimeter(gdf, fire_key)
    save_bbox(gdf, fire_key)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description=(
            'Extract fire perimeters and bounding boxes from MTBS and save '
            'as GeoJSON files to data/raw/fire_perimeters/.'
        )
    )
    parser.add_argument(
        '--fire', type=str, default=None,
        help=(
            f'Fire key to process. One of: {list(ALL_FIRES)}. '
            'Omit to process the five FIRES (held-out and stress fires only by name).'
        ),
    )
    parser.add_argument(
        '--buffer-km', type=float, default=BBOX_BUFFER_KM,
        help=f'Bounding box buffer in km (default: {BBOX_BUFFER_KM})',
    )
    args = parser.parse_args()

    keys = [args.fire] if args.fire else list(FIRES)
    if args.fire and args.fire not in ALL_FIRES:
        raise SystemExit(f"Unknown fire key '{args.fire}'. Available: {list(ALL_FIRES)}")

    logger.info(f"Loading MTBS from {MTBS_PERIMETERS}...")
    mtbs = gpd.read_file(MTBS_PERIMETERS)

    for key in keys:
        process_fire(mtbs, key)

    logger.info("Done.")
