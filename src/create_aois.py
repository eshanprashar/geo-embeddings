import argparse
import os
import sys

import geopandas as gpd
import fiona
import folium

import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from constants import AOI_DICT, EPSG, CRS

# Root of the project (one level above src/)
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
AOI_OUTPUT_DIR = os.path.join(_PROJECT_ROOT, "data", "aoi")


def extract_aoi(
    aoi_key: str,
    source: str | None = None,
    filter_col: str | None = None,
    filter_val: str | None = None,
) -> gpd.GeoDataFrame:
    """
    Extract an AOI geometry from a raw source file.

    Looks up the aoi_key in AOI_DICT first. If the key exists, the source
    file and filter fields come from the dictionary. CLI overrides (source,
    filter_col, filter_val) take precedence when provided.

    Parameters
    ----------
    aoi_key : str
        Key in AOI_DICT (e.g. 'parks', 'campfire'). If the key is absent,
        source / filter_col / filter_val must all be supplied explicitly.
    source : str, optional
        Path to a GDB or shapefile. Overrides the AOI_DICT value if given.
    filter_col : str, optional
        Column name used to filter the source. Overrides AOI_DICT if given.
    filter_val : str, optional
        Value to match in filter_col. Overrides AOI_DICT if given.

    Returns
    -------
    gpd.GeoDataFrame
        Filtered and reprojected AOI geometry in EPSG:4326.
    """
    if aoi_key in AOI_DICT:
        entry = AOI_DICT[aoi_key]
        source = source or entry['source']
        filter_col = filter_col or entry.get('filter_col')
        filter_val = filter_val or entry.get('filter_val')
        logger.info(f"Using AOI_DICT entry for '{aoi_key}'")
    else:
        logger.warning(
            f"'{aoi_key}' not found in AOI_DICT. "
            "Falling back to supplied --source / --filter-col / --filter-val."
        )
        if not (source and filter_col and filter_val):
            raise SystemExit(
                f"AOI key '{aoi_key}' is not in AOI_DICT and no fallback "
                "source/filter was provided. Supply --source, --filter-col, "
                "and --filter-val, or add the key to AOI_DICT in constants.py."
            )

    logger.info(f"Loading source: {source}")
    gdf = gpd.read_file(source)

    # Filter to the specific AOI by name
    if filter_col and filter_val:
        mask = gdf[filter_col].str.contains(filter_val, case=False, na=False)
        gdf = gdf[mask].copy()
        if gdf.empty:
            raise SystemExit(
                f"No features found where {filter_col} contains '{filter_val}'. "
                "Check filter_col / filter_val in AOI_DICT or supply overrides."
            )
        logger.info(f"Filtered to {len(gdf)} feature(s) matching '{filter_val}'")

    # Reproject to standard CRS
    gdf = gdf.to_crs(epsg=EPSG)
    return gdf


def save_aoi(gdf: gpd.GeoDataFrame, aoi_key: str) -> str:
    """
    Save the AOI GeoDataFrame to data/aoi/<aoi_key>.parquet.

    Parameters
    ----------
    gdf : gpd.GeoDataFrame
    aoi_key : str

    Returns
    -------
    str
        Absolute path of the saved parquet file.
    """
    os.makedirs(AOI_OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(AOI_OUTPUT_DIR, f"{aoi_key}.parquet")
    gdf.to_parquet(out_path)
    logger.info(f"Saved AOI to {out_path}")
    return out_path


def summarise_aoi(gdf: gpd.GeoDataFrame, aoi_key: str, out_path: str) -> None:
    """Print a brief summary of the extracted AOI."""
    # Compute area in km² by projecting to an equal-area CRS
    area_km2 = (
        gdf.to_crs(epsg=6933)  # WGS 84 / NSIDC EASE-Grid 2.0 Global
        .geometry
        .area
        .sum()
        / 1e6
    )
    geom_types = gdf.geometry.geom_type.unique().tolist()
    print(
        f"\nAOI summary for '{aoi_key}'\n"
        f"  Features  : {len(gdf)}\n"
        f"  Geom types: {geom_types}\n"
        f"  Area      : {area_km2:,.1f} km²\n"
        f"  CRS       : {gdf.crs}\n"
        f"  Saved to  : {out_path}\n"
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description=(
            'Extract an AOI geometry from a raw source file, reproject to '
            'EPSG:4326, and save to data/aoi/<aoi_key>.parquet. '
            'AOI metadata (source, filter) is looked up in AOI_DICT '
            '(constants.py); CLI flags override when supplied.'
        )
    )
    parser.add_argument(
        'aoi_key',
        type=str,
        help=(
            'AOI identifier. If it exists in AOI_DICT, source and filter '
            'fields are pulled automatically. '
            f'Current keys: {list(AOI_DICT.keys())}'
        ),
    )
    parser.add_argument(
        '--source', type=str, default=None,
        help='Path to source GDB or shapefile (overrides AOI_DICT value).',
    )
    parser.add_argument(
        '--filter-col', type=str, default=None,
        help='Column name used to filter features (overrides AOI_DICT value).',
    )
    parser.add_argument(
        '--filter-val', type=str, default=None,
        help='Value to match in --filter-col (overrides AOI_DICT value).',
    )
    args = parser.parse_args()

    gdf = extract_aoi(
        aoi_key=args.aoi_key,
        source=args.source,
        filter_col=args.filter_col,
        filter_val=args.filter_val,
    )
    out_path = save_aoi(gdf, args.aoi_key)
    summarise_aoi(gdf, args.aoi_key, out_path)
