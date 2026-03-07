"""
zonal_severity.py — Step 2 of the RQ1 analysis pipeline.

Extract MTBS burn severity metrics per 500m tile grid.

For each fire:
  1. Discover MTBS raster files (dnbr, rdnbr, dnbr6) from the folder structure
  2. Load tile centroids from ANY available embedding parquet (model-independent)
  3. For each tile, reconstruct the 500m bounding box
  4. Extract median dNBR, median RdNBR, and modal dnbr6 class via rasterio
  5. Save to data/interim/mtbs/{fire_key}_severity.parquet

This output is MODEL-INDEPENDENT — same MTBS severity values regardless of whether
you're comparing against AlphaEarth or TESSERA. Run once per fire.

Output schema:
  tile_id, grid_col, grid_row, centroid_lat, centroid_lon,
  dnbr_median, rdnbr_median, dnbr6_mode, dnbr6_class_name

Usage:
  python -m src.analysis.zonal_severity --fire camp_fire
  python -m src.analysis.zonal_severity --all
"""

import argparse
import logging
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# MTBS severity class labels (dnbr6 thematic raster)
# ---------------------------------------------------------------------------
DNBR6_CLASSES = {
    1: "Unburned to Low",
    2: "Low",
    3: "Moderate",
    4: "High",
    5: "Increased Greenness",
    6: "Non-Processing Area",
}

# MTBS Event IDs for each fire — used to locate folder names
FIRE_EVENT_IDS = {
    "camp_fire": "ca3982012144020181108",
    "creek_fire": "ca3720111927220200905",
    "dixie_fire": "ca3987612137920210714",
    "marshall_fire": "co3995610523120211230",
    "hermits_peak_fire": "nm3571810539920220406",
}

# Approximate 500m half-width in degrees at different latitudes
# At 35-40°N, 500m ≈ 0.0045° lat and ≈ 0.0055° lon
# We use a fixed approximation; exact values computed per tile below
TILE_SIZE_M = 500


# ---------------------------------------------------------------------------
# MTBS file discovery
# ---------------------------------------------------------------------------
def discover_mtbs_rasters(
    mtbs_dir: Path, fire_key: str
) -> dict[str, Path]:
    """
    Find dNBR, RdNBR, and dNBR6 rasters for a fire.

    Scans mtbs_dir for a folder matching the fire's event ID,
    then finds TIF files by suffix pattern.

    Returns dict with keys 'dnbr', 'rdnbr', 'dnbr6' mapping to file paths.
    """
    event_id = FIRE_EVENT_IDS.get(fire_key)
    if event_id is None:
        raise ValueError(f"No MTBS event ID configured for fire '{fire_key}'")

    # Find folder — could be exact match or case-insensitive
    fire_folder = None
    for d in mtbs_dir.iterdir():
        if d.is_dir() and event_id.lower() in d.name.lower():
            fire_folder = d
            break

    if fire_folder is None:
        raise FileNotFoundError(
            f"No MTBS folder found for {fire_key} (event_id={event_id}) in {mtbs_dir}"
        )

    logger.info(f"  MTBS folder: {fire_folder.name}")

    # Find TIFs by suffix
    rasters = {}
    for tif in fire_folder.glob("*.tif"):
        name_lower = tif.name.lower()
        if name_lower.endswith("_dnbr6.tif"):
            rasters["dnbr6"] = tif
        elif name_lower.endswith("_rdnbr.tif"):
            rasters["rdnbr"] = tif
        elif name_lower.endswith("_dnbr.tif"):
            rasters["dnbr"] = tif

    found = list(rasters.keys())
    missing = [k for k in ["dnbr", "rdnbr", "dnbr6"] if k not in rasters]
    logger.info(f"  Found rasters: {found}")
    if missing:
        logger.warning(f"  Missing rasters: {missing}")

    return rasters


# ---------------------------------------------------------------------------
# Tile geometry reconstruction
# ---------------------------------------------------------------------------
def tile_bbox_in_raster_crs(
    centroid_lon: float,
    centroid_lat: float,
    tile_size_m: float,
    raster_crs,
) -> tuple[float, float, float, float]:
    """
    Compute the bounding box of a tile in the raster's native CRS.

    Parameters
    ----------
    centroid_lon, centroid_lat : float
        Tile centroid in WGS84 (EPSG:4326).
    tile_size_m : float
        Tile side length in metres.
    raster_crs : rasterio CRS
        The CRS of the MTBS raster.

    Returns
    -------
    (left, bottom, right, top) in the raster's CRS.
    """
    from pyproj import Transformer

    # Transform centroid from WGS84 to raster CRS
    transformer = Transformer.from_crs("EPSG:4326", raster_crs, always_xy=True)
    cx, cy = transformer.transform(centroid_lon, centroid_lat)

    half = tile_size_m / 2.0
    return (cx - half, cy - half, cx + half, cy + half)


# ---------------------------------------------------------------------------
# Zonal extraction for a single tile
# ---------------------------------------------------------------------------
def extract_tile_severity(
    src,
    transformer,
    centroid_lon: float,
    centroid_lat: float,
    tile_size_m: float,
    is_thematic: bool = False,
) -> float | int | None:
    """
    Extract severity value for one tile from an open rasterio dataset.

    Parameters
    ----------
    src : rasterio.DatasetReader
        Open MTBS raster.
    transformer : pyproj.Transformer
        WGS84 → raster CRS transformer (reused across tiles for speed).
    centroid_lon, centroid_lat : float
        Tile centroid in WGS84.
    tile_size_m : float
        Tile side length in metres.
    is_thematic : bool
        If True, return mode (most common class). If False, return median.

    Returns
    -------
    Median (continuous) or mode (thematic) value, or None if no valid pixels.
    """
    # Transform centroid to raster CRS
    cx, cy = transformer.transform(centroid_lon, centroid_lat)
    half = tile_size_m / 2.0
    left, bottom, right, top = cx - half, cy - half, cx + half, cy + half

    # Get pixel window
    try:
        window = from_bounds(left, bottom, right, top, src.transform)
    except rasterio.errors.WindowError:
        return None

    # Clamp window to raster bounds
    window = window.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
    if window.width < 1 or window.height < 1:
        return None

    # Read pixels
    data = src.read(1, window=window)

    # Mask nodata
    nodata = src.nodata
    if nodata is not None:
        valid = data[data != nodata]
    else:
        valid = data[data != 0]  # MTBS uses 0 as background in some products

    if len(valid) == 0:
        return None

    if is_thematic:
        # Mode: most common class
        counts = Counter(valid.astype(int))
        return counts.most_common(1)[0][0]
    else:
        return float(np.median(valid))


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------
def extract_severity_for_fire(
    fire_key: str,
    data_dir: Path = Path("data"),
    tile_size_m: float = TILE_SIZE_M,
    force: bool = False,
) -> None:
    """
    Extract MTBS severity per tile for a single fire.

    Loads tile grid from any available embedding parquet (checks alphaearth first,
    then tessera). The tile grid is model-independent — we just need centroids.
    """
    from pyproj import Transformer

    interim_dir = data_dir / "interim" / "mtbs"
    interim_dir.mkdir(parents=True, exist_ok=True)
    out_path = interim_dir / f"{fire_key}_severity.parquet"

    if out_path.exists() and not force:
        logger.info(f"[{fire_key}] Severity parquet already exists → {out_path}")
        return

    logger.info(f"\n{'='*60}")
    logger.info(f"[{fire_key}] Extracting MTBS severity per tile")
    logger.info(f"{'='*60}")

    # --- Load tile grid from embedding parquets ---
    # Try alphaearth first (typically has more tiles), fall back to tessera
    processed_dir = data_dir / "processed"
    tile_df = None
    for model in ["alphaearth", "tessera"]:
        model_dir = processed_dir / model
        if not model_dir.exists():
            continue
        parquets = sorted(model_dir.glob(f"{fire_key}_*.parquet"))
        if parquets:
            # Load any year — we just need tile_id and centroids
            tile_df = pd.read_parquet(parquets[0])
            logger.info(f"  Tile grid source: {parquets[0].name} ({len(tile_df):,} tiles)")
            break

    if tile_df is None:
        logger.error(f"  No embedding parquets found for {fire_key}. Cannot build tile grid.")
        return

    # Deduplicate tile_id (same grid across years)
    tile_grid = tile_df[["tile_id", "grid_col", "grid_row", "centroid_lat", "centroid_lon"]].copy()
    tile_grid = tile_grid.drop_duplicates(subset="tile_id")
    logger.info(f"  Unique tiles: {len(tile_grid):,}")

    # --- Discover MTBS rasters ---
    mtbs_dir = data_dir / "raw" / "mtbs_fire_severity"
    rasters = discover_mtbs_rasters(mtbs_dir, fire_key)

    if "dnbr" not in rasters:
        logger.error("  dNBR raster not found — cannot proceed.")
        return

    # --- Extract severity per tile ---
    results = {
        "tile_id": [],
        "dnbr_median": [],
        "rdnbr_median": [],
        "dnbr6_mode": [],
    }

    # Process each raster type
    for raster_key, is_thematic in [("dnbr", False), ("rdnbr", False), ("dnbr6", True)]:
        if raster_key not in rasters:
            logger.info(f"  Skipping {raster_key} (not found)")
            # Fill with NaN/None
            col = f"{raster_key}_{'mode' if is_thematic else 'median'}"
            results[col] = [None] * len(tile_grid)
            continue

        logger.info(f"  Processing {raster_key}...")
        with rasterio.open(rasters[raster_key]) as src:
            raster_crs = src.crs
            logger.info(f"    CRS: {raster_crs}, shape: {src.shape}, nodata: {src.nodata}")

            # Create transformer once (reuse for all tiles)
            transformer = Transformer.from_crs("EPSG:4326", raster_crs, always_xy=True)

            col = f"{raster_key}_{'mode' if is_thematic else 'median'}"
            values = []
            for _, row in tile_grid.iterrows():
                val = extract_tile_severity(
                    src=src,
                    transformer=transformer,
                    centroid_lon=row["centroid_lon"],
                    centroid_lat=row["centroid_lat"],
                    tile_size_m=tile_size_m,
                    is_thematic=is_thematic,
                )
                values.append(val)

            results[col] = values

            # Stats
            valid_count = sum(1 for v in values if v is not None)
            logger.info(f"    Valid tiles: {valid_count:,} / {len(tile_grid):,}")

    # Only need tile_id once
    results["tile_id"] = tile_grid["tile_id"].tolist()

    # Build output DataFrame
    severity_df = pd.DataFrame(results)

    # Merge with tile metadata
    severity_df = severity_df.merge(
        tile_grid[["tile_id", "grid_col", "grid_row", "centroid_lat", "centroid_lon"]],
        on="tile_id",
        how="left",
    )

    # Add severity class name from dnbr6
    if "dnbr6_mode" in severity_df.columns:
        severity_df["dnbr6_class_name"] = severity_df["dnbr6_mode"].map(
            lambda x: DNBR6_CLASSES.get(int(x), "Unknown") if pd.notna(x) else None
        )

    # Drop tiles with no severity data at all
    has_data = severity_df["dnbr_median"].notna()
    n_dropped = (~has_data).sum()
    if n_dropped > 0:
        logger.info(f"  Tiles outside MTBS raster extent: {n_dropped:,}")
    severity_df = severity_df[has_data].copy()

    # Reorder columns
    col_order = [
        "tile_id", "grid_col", "grid_row", "centroid_lat", "centroid_lon",
        "dnbr_median", "rdnbr_median", "dnbr6_mode", "dnbr6_class_name",
    ]
    col_order = [c for c in col_order if c in severity_df.columns]
    severity_df = severity_df[col_order]

    # Summary
    logger.info(f"\n  Summary ({len(severity_df):,} tiles with severity data):")
    logger.info(f"    dNBR  — mean: {severity_df['dnbr_median'].mean():.1f}, "
                f"range: [{severity_df['dnbr_median'].min():.1f}, {severity_df['dnbr_median'].max():.1f}]")
    if "rdnbr_median" in severity_df.columns and severity_df["rdnbr_median"].notna().any():
        logger.info(f"    RdNBR — mean: {severity_df['rdnbr_median'].mean():.1f}")
    if "dnbr6_class_name" in severity_df.columns:
        class_counts = severity_df["dnbr6_class_name"].value_counts()
        for cls, count in class_counts.items():
            logger.info(f"    dnbr6 {cls}: {count:,} tiles ({100*count/len(severity_df):.1f}%)")

    # Save
    severity_df.to_parquet(out_path, index=False)
    logger.info(f"\n  Saved → {out_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract MTBS burn severity per tile (model-independent)."
    )
    parser.add_argument(
        "--fire", type=str, default=None,
        help=f"Fire key — one of: {list(FIRE_EVENT_IDS.keys())}",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="Run for all fires.",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"),
        help="Root data directory (default: data)",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Recompute even if output exists.",
    )
    args = parser.parse_args()

    if args.all:
        fire_keys = list(FIRE_EVENT_IDS.keys())
    elif args.fire:
        if args.fire not in FIRE_EVENT_IDS:
            raise SystemExit(
                f"Unknown fire '{args.fire}'. Available: {list(FIRE_EVENT_IDS.keys())}"
            )
        fire_keys = [args.fire]
    else:
        raise SystemExit("Provide --fire <name> or --all.")

    for fk in fire_keys:
        extract_severity_for_fire(
            fire_key=fk,
            data_dir=args.data_dir,
            force=args.force,
        )

    logger.info("\nAll done.")