"""
Ingest AlphaEarth Earth Engine exports into standardized parquet files.

Handles two export formats:
  - GeoJSON (single file per fire/year): Camp, Creek, Marshall
  - CSV (chunked per fire/year): Dixie, Hermits Peak

Input naming conventions:
  GeoJSON:  {fire_key}_alphaearth_{year}_500m.geojson
  CSV:      {fire_key}_alphaearth_{year}_500m_chunk{NNN}.csv

Output:
  data/processed/alphaearth/{fire_key}_alphaearth_{year}_500.parquet

Schema (output parquet):
  tile_id       : str   — e.g. "camp_fire_500_12_34"
  grid_col      : int
  grid_row      : int
  centroid_lat  : float
  centroid_lon  : float
  fire_key      : str
  year          : int
  embedding     : list[float]  — length-64 vector (A00–A63)

Note: Tile geometries are NOT stored — they can be reconstructed from
centroids + grid spacing in the analysis layer. This keeps the schema
consistent with TESSERA parquets.

Usage:
  python ingest_alphaearth.py --input-dir data/raw/alphaearth --output-dir data/processed/alphaearth
"""

import argparse
import os
import sys
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
from constants import (
    EMBEDDING_BANDS,
    EMBED_METADATA_COLS,
    TILE_SIZE_M
)

# Columns to drop (EE artifacts)
DROP_COLS = {"system:index", ".geo"}


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------
def read_geojson(path: Path) -> pd.DataFrame:
    """Read a single EE GeoJSON export into a flat DataFrame."""
    logger.info(f"Reading GeoJSON: {path.name}")
    with open(path) as f:
        data = json.load(f)

    features = data.get("features", [])
    rows = []
    for feat in features:
        row = feat.get("properties", {})
        rows.append(row)

    df = pd.DataFrame(rows)
    logger.info(f"  → {len(df):,} features")
    return df


def read_chunked_csvs(paths: list[Path]) -> pd.DataFrame:
    """Read and concatenate chunked CSV exports."""
    logger.info(f"Reading {len(paths)} CSV chunks")
    frames = []
    for p in sorted(paths):
        df = pd.read_csv(p)
        logger.info(f"  {p.name}: {len(df):,} rows")
        frames.append(df)

    df = pd.concat(frames, ignore_index=True)
    logger.info(f"  → {len(df):,} total rows after concat")
    return df


# ---------------------------------------------------------------------------
# Standardization
# ---------------------------------------------------------------------------
def standardize(df: pd.DataFrame) -> pd.DataFrame:
    """
    Validate and standardize an AlphaEarth DataFrame.

    - Ensures all expected columns exist
    - Packs A00–A63 into a single 'embedding' column (list of floats)
    - Drops EE artifact columns
    - Casts types
    - Deduplicates on tile_id (safety for chunk overlaps)
    """
    # --- Validate required columns ---
    missing_embed = [c for c in EMBEDDING_BANDS if c not in df.columns]
    if missing_embed:
        raise ValueError(f"Missing embedding columns: {missing_embed}")

    missing_meta = [c for c in EMBED_METADATA_COLS if c not in df.columns]
    if missing_meta:
        raise ValueError(f"Missing metadata columns: {missing_meta}")

    # --- Pack embeddings ---
    embeddings = df[EMBEDDING_BANDS].values.astype(np.float32)
    # Validate no NaNs in embeddings
    nan_count = np.isnan(embeddings).any(axis=1).sum()
    if nan_count > 0:
        logger.warning(f"  {nan_count} tiles have NaN embeddings — dropping them")
        valid_mask = ~np.isnan(embeddings).any(axis=1)
        df = df[valid_mask].copy()
        embeddings = embeddings[valid_mask.values]

    df["embedding"] = [row.tolist() for row in embeddings]

    # --- Cast types ---
    df["grid_col"] = df["grid_col"].astype(int)
    df["grid_row"] = df["grid_row"].astype(int)
    df["year"] = df["year"].astype(int)
    df["centroid_lat"] = df["centroid_lat"].astype(float)
    df["centroid_lon"] = df["centroid_lon"].astype(float)
    df["tile_id"] = df["tile_id"].astype(str)
    df["fire_key"] = df["fire_key"].astype(str)

    # --- Drop EE artifacts and raw embedding columns ---
    cols_to_drop = [c for c in DROP_COLS if c in df.columns]
    cols_to_drop += EMBEDDING_BANDS
    df = df.drop(columns=cols_to_drop)

    # --- Deduplicate ---
    n_before = len(df)
    df = df.drop_duplicates(subset="tile_id", keep="first")
    n_after = len(df)
    if n_before != n_after:
        logger.warning(f"  Dropped {n_before - n_after} duplicate tile_ids")

    # --- Final column order ---
    output_cols = EMBED_METADATA_COLS + ["embedding"]
    df = df[output_cols]

    return df


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------
def discover_exports(input_dir: Path) -> dict[tuple[str, int], list[Path]]:
    """
    Scan input directory and group files by (fire_key, year).

    Returns dict mapping (fire_key, year) → list of file paths.
    GeoJSON entries will have a single path; CSV entries may have multiple chunks.
    """
    groups: dict[tuple[str, int], list[Path]] = {}

    for f in sorted(input_dir.iterdir()):
        if f.suffix not in (".geojson", ".csv"):
            continue

        # Parse fire_key and year from filename
        # Pattern: {fire_key}_alphaearth_{year}_500m[_chunkNNN].{ext}
        name = f.stem  # e.g. "camp_fire_alphaearth_2018_500m" or "dixie_fire_alphaearth_2020_500m_chunk001"

        # Split on "_alphaearth_" to isolate fire_key
        if "_alphaearth_" not in name:
            logger.warning(f"Skipping unrecognized file: {f.name}")
            continue

        fire_key, remainder = name.split("_alphaearth_", 1)
        # remainder is like "2018_500m" or "2020_500m_chunk001"
        year_str = remainder.split("_")[0]

        try:
            year = int(year_str)
        except ValueError:
            logger.warning(f"Cannot parse year from {f.name}, skipping")
            continue

        key = (fire_key, year)
        groups.setdefault(key, []).append(f)

    return groups


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def ingest(input_dir: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    groups = discover_exports(input_dir)
    if not groups:
        logger.error(f"No AlphaEarth exports found in {input_dir}")
        return

    logger.info(f"Found {len(groups)} fire/year combinations")

    for (fire_key, year), paths in sorted(groups.items()):
        logger.info(f"\n{'='*60}")
        logger.info(f"Processing: {fire_key} / {year}")
        logger.info(f"{'='*60}")

        # Determine format
        extensions = {p.suffix for p in paths}
        if extensions == {".geojson"}:
            if len(paths) != 1:
                logger.warning(f"Multiple GeoJSON files for {fire_key}/{year} — using first")
            df = read_geojson(paths[0])
        elif extensions == {".csv"}:
            df = read_chunked_csvs(paths)
        else:
            logger.error(f"Mixed formats for {fire_key}/{year}: {extensions} — skipping")
            continue

        # Standardize
        df = standardize(df)
        logger.info(f"  Standardized: {len(df):,} tiles, {len(df.columns)} columns")

        # Embedding sanity check
        sample_emb = df["embedding"].iloc[0]
        logger.info(f"  Embedding dim: {len(sample_emb)}, sample L2 norm: {np.linalg.norm(sample_emb):.4f}")

        # Spatial extent from centroids
        logger.info(
            f"  Spatial extent: lon [{df['centroid_lon'].min():.4f}, {df['centroid_lon'].max():.4f}], "
            f"lat [{df['centroid_lat'].min():.4f}, {df['centroid_lat'].max():.4f}]"
        )

        # Write parquet
        out_path = output_dir / f"{fire_key}_alphaearth_{year}_{TILE_SIZE_M}.parquet"
        df.to_parquet(out_path, index=False)
        size_mb = out_path.stat().st_size / (1024 * 1024)
        logger.info(f"  Wrote: {out_path} ({size_mb:.1f} MB)")

    logger.info(f"\nDone. All parquets written to {output_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest AlphaEarth EE exports to parquet")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("data/raw/alphaearth"),
        help="Directory containing GeoJSON and CSV exports",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed/alphaearth"),
        help="Output directory for parquet files",
    )
    args = parser.parse_args()

    ingest(args.input_dir, args.output_dir)