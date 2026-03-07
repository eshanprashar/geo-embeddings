"""
download_tessera_tiles.py

Download raw TESSERA tiles for fire regions. Run on LOCAL machine only
(the TESSERA server blocks cloud provider IPs).

This script downloads the .npy tile files to a local cache directory.
After downloading, scp the cache to the VM for processing.

Strategy
--------
For each (fire, year):
  1. Read the fire's bounding box from the saved GeoJSON.
  2. Query the TESSERA registry for tiles covering the bbox.
  3. Download each tile (if not already cached).

Usage
-----
    # Download all years for one fire
    python download_tessera_tiles.py camp_fire

    # Download specific years
    python download_tessera_tiles.py camp_fire --years 2017 2018

    # Download all fires
    python download_tessera_tiles.py --all

    # Check coverage without downloading
    python download_tessera_tiles.py camp_fire --check-only

After downloading, transfer to VM:
    gcloud compute scp --recurse data/raw/tessera_cache/ \\
        tessera-workstation:~/geo-embeddings/data/raw/tessera_cache/ \\
        --zone=us-west1-c
"""

import argparse
import logging
import os
import sys

import geopandas as gpd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (
    EPSG,
    FIRES,
    FIRE_PERIMETERS_DIR,
    TESSERA_DIR,
)


def check_coverage(gt, bbox_wgs84: tuple, fire_key: str, years: list[int]) -> dict:
    """
    Check which TESSERA tiles are available for a fire across years.

    Returns dict: {year: {'n_tiles': int, 'tiles': list}}
    """
    report = {}
    for year in years:
        tiles = list(gt.registry.iter_tiles_in_region(bbox_wgs84, year))
        report[year] = {
            'n_tiles': len(tiles),
            'tiles': tiles,
        }
        status = "✓" if len(tiles) > 0 else "✗"
        logger.info(f"  {fire_key} / {year}: {status} ({len(tiles)} tiles)")
    return report


def download_tiles_for_fire(
    fire_key: str,
    years: list[int] | None = None,
    check_only: bool = False,
) -> None:
    """
    Download TESSERA tiles for a fire's bounding box.

    Parameters
    ----------
    fire_key : str
        Key in FIRES dict.
    years : list[int], optional
        Years to download. Defaults to FIRES[fire_key]['all_years'].
    check_only : bool
        If True, only report coverage without downloading.
    """
    from geotessera import GeoTessera

    bbox_path = FIRE_PERIMETERS_DIR / f"{fire_key}_bbox.geojson"
    if not bbox_path.exists():
        raise FileNotFoundError(
            f"Bounding box GeoJSON not found: {bbox_path}\n"
            f"Run create_fire_geos.py first."
        )

    bbox_gdf = gpd.read_file(bbox_path)
    bbox_wgs84 = tuple(float(x) for x in bbox_gdf.to_crs(epsg=EPSG).total_bounds)

    TESSERA_DIR.mkdir(parents=True, exist_ok=True)
    gt = GeoTessera(embeddings_dir=str(TESSERA_DIR))

    fire_years = years or FIRES[fire_key]['all_years']

    logger.info(f"[{fire_key}] Checking TESSERA coverage...")
    report = check_coverage(gt, bbox_wgs84, fire_key, fire_years)

    if check_only:
        total = sum(r['n_tiles'] for r in report.values())
        logger.info(f"  Coverage check complete. Total tiles: {total}")
        return

    # Download tiles year by year
    for year in fire_years:
        tiles = report[year]['tiles']
        if not tiles:
            logger.warning(f"  No tiles for {fire_key} / {year}. Skipping.")
            continue

        logger.info(f"[{fire_key}] Downloading {len(tiles)} tiles for {year}...")

        downloaded = 0
        skipped = 0
        for tile_year, tile_lon, tile_lat in tiles:
            try:
                # download_tile saves to embeddings_dir and returns the path
                gt.download_tile(tile_lon, tile_lat, tile_year)
                downloaded += 1
            except Exception as e:
                # If tile already exists or download fails
                err_str = str(e).lower()
                if "already" in err_str or "exists" in err_str:
                    skipped += 1
                else:
                    logger.warning(
                        f"  Failed tile ({tile_lon}, {tile_lat}, {tile_year}): {e}"
                    )

        logger.info(
            f"  {year}: {downloaded} downloaded, {skipped} already cached"
        )

    logger.info(f"[{fire_key}] Done. Tiles saved to: {TESSERA_DIR}")
    logger.info(
        f"\nTo transfer to VM:\n"
        f"  gcloud compute scp --recurse {TESSERA_DIR} \\\n"
        f"    tessera-workstation:~/geo-embeddings/data/raw/tessera_cache/ \\\n"
        f"    --zone=us-west1-c"
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description=(
            'Download TESSERA tiles for fires defined in constants.FIRES. '
            'Run on local machine only (TESSERA server blocks cloud IPs).'
        )
    )
    parser.add_argument(
        'fire_key',
        type=str,
        nargs='?',
        default=None,
        help=f'Fire key — one of: {list(FIRES.keys())}',
    )
    parser.add_argument(
        '--all', action='store_true',
        help='Download tiles for all fires.',
    )
    parser.add_argument(
        '--years', type=int, nargs='+', default=None,
        help='Subset of years to download (default: all_years from FIRES dict).',
    )
    parser.add_argument(
        '--check-only', action='store_true',
        help='Only check coverage, do not download.',
    )
    args = parser.parse_args()

    if args.all:
        fire_keys = list(FIRES.keys())
    elif args.fire_key:
        if args.fire_key not in FIRES:
            raise SystemExit(
                f"Unknown fire key '{args.fire_key}'. "
                f"Available: {list(FIRES.keys())}"
            )
        fire_keys = [args.fire_key]
    else:
        raise SystemExit("Provide a fire_key or use --all.")

    for fk in fire_keys:
        download_tiles_for_fire(
            fire_key=fk,
            years=args.years,
            check_only=args.check_only,
        )
