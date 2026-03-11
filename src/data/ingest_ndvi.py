"""
ingest_ndvi.py — Ingest NDVI CSVs exported from Earth Engine.

Reads CSV files from data/raw/ndvi/, combines chunks where needed,
and produces per-fire per-year parquets at data/processed/ndvi/{fire_key}_{year}.parquet

Input naming conventions (matching export_ndvi.py):
  Non-chunked: {fire_key}_ndvi_{year}.csv
  Chunked:     {fire_key}_ndvi_{year}_chunk{NNN}.csv

Output schema:
  tile_id, grid_col, grid_row, centroid_lat, centroid_lon, ndvi_median

Usage:
  python -m src.data.ingest_ndvi --input-dir data/raw/ndvi --output-dir data/processed/ndvi
"""

import argparse
import logging
import re
from pathlib import Path

import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

OUTPUT_COLS = [
    "tile_id",
    "grid_col",
    "grid_row",
    "centroid_lat",
    "centroid_lon",
    "ndvi_median",
]

# Pattern: {fire_key}_ndvi_{year}[_chunk{NNN}].csv
FILENAME_PATTERN = re.compile(
    r"^(.+)_ndvi_(\d{4})(?:_chunk\d+)?\.csv$"
)


def discover_ndvi_files(input_dir: Path) -> dict[tuple[str, int], list[Path]]:
    """
    Scan input directory and group CSV files by (fire_key, year).
    """
    groups: dict[tuple[str, int], list[Path]] = {}

    for f in sorted(input_dir.glob("*.csv")):
        match = FILENAME_PATTERN.match(f.name)
        if not match:
            logger.warning(f"Skipping unrecognized file: {f.name}")
            continue

        fire_key = match.group(1)
        year = int(match.group(2))
        groups.setdefault((fire_key, year), []).append(f)

    return groups


def ingest(input_dir: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    groups = discover_ndvi_files(input_dir)
    if not groups:
        logger.error(f"No NDVI CSV files found in {input_dir}")
        return

    logger.info(f"Found {len(groups)} fire/year combinations")

    for (fire_key, year), paths in sorted(groups.items()):
        logger.info(f"\n  {fire_key} / {year}: {len(paths)} file(s)")

        frames = []
        for p in sorted(paths):
            df = pd.read_csv(p)
            logger.info(f"    {p.name}: {len(df):,} rows")
            frames.append(df)

        df = pd.concat(frames, ignore_index=True)

        # Drop EE artifact columns
        drop_cols = [c for c in ["system:index", ".geo"] if c in df.columns]
        if drop_cols:
            df = df.drop(columns=drop_cols)

        # Validate expected columns
        missing = [c for c in OUTPUT_COLS if c not in df.columns]
        if missing:
            logger.warning(f"    Missing columns: {missing} — skipping")
            continue

        # Cast types
        df["grid_col"] = df["grid_col"].astype(int)
        df["grid_row"] = df["grid_row"].astype(int)
        df["centroid_lat"] = df["centroid_lat"].astype(float)
        df["centroid_lon"] = df["centroid_lon"].astype(float)
        df["tile_id"] = df["tile_id"].astype(str)

        # Handle null NDVI (tiles with no valid Landsat pixels)
        n_null = df["ndvi_median"].isna().sum()
        if n_null > 0:
            logger.info(f"    {n_null} tiles with null NDVI (no valid pixels)")

        # Deduplicate
        n_before = len(df)
        df = df.drop_duplicates(subset="tile_id", keep="first")
        if len(df) < n_before:
            logger.info(f"    Dropped {n_before - len(df)} duplicate tile_ids")

        # Reorder
        df = df[OUTPUT_COLS]

        # Summary
        valid = df["ndvi_median"].dropna()
        logger.info(
            f"    {len(df):,} tiles, {len(valid):,} with valid NDVI"
        )
        if len(valid) > 0:
            logger.info(
                f"    NDVI — mean: {valid.mean():.4f}, "
                f"range: [{valid.min():.4f}, {valid.max():.4f}]"
            )

        # Save
        out_path = output_dir / f"{fire_key}_{year}.parquet"
        df.to_parquet(out_path, index=False)
        logger.info(f"    Saved → {out_path}")

    logger.info(f"\nDone. All parquets written to {output_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Ingest NDVI CSVs from Earth Engine into parquets."
    )
    parser.add_argument(
        "--input-dir", type=Path, default=Path("data/raw/ndvi"),
        help="Directory containing NDVI CSV exports.",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path("data/processed/ndvi"),
        help="Output directory for parquet files.",
    )
    args = parser.parse_args()
    ingest(args.input_dir, args.output_dir)