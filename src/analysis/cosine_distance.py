"""
cosine_distance.py — Step 1 of the RQ1 analysis pipeline.

LEGACY (500 m grids). Superseded on the canonical a480 grid by
src/analysis/severity_a480.py (#29, decision 009). Kept unchanged so the old
numbers in results/severity_a480/old_vs_new.md can be reproduced.

Compute per-tile cosine distance between pre-fire and post-fire embeddings.

For each fire × model combination:
  1. Load pre-fire and post-fire parquets
  2. Inner join on tile_id
  3. Compute cosine distance = 1 - cosine_similarity(pre, post)
  4. For TESSERA, also compute on L2-normalized embeddings
  5. Save to data/interim/{model}/{fire_key}_cosine.parquet

Output schema:
  tile_id, grid_col, grid_row, centroid_lat, centroid_lon,
  cos_dist, [cos_dist_normalized (TESSERA only)]

Usage:
  python -m src.analysis.cosine_distance --fire camp_fire --model alphaearth
  python -m src.analysis.cosine_distance --fire camp_fire --model tessera
  python -m src.analysis.cosine_distance --all --model alphaearth
"""

import argparse
import logging
import sys
import os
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
# Import constants
# ---------------------------------------------------------------------------
from constants import (
    TILE_SIZE_M,
    FIRE_YEAR_CONFIG
)
# ---------------------------------------------------------------------------
# Core computation
# ---------------------------------------------------------------------------
def compute_cosine_distance(
    emb_pre: np.ndarray, emb_post: np.ndarray
) -> np.ndarray:
    """
    Compute cosine distance between paired embedding arrays.

    Parameters
    ----------
    emb_pre, emb_post : np.ndarray
        Shape (N, D) — N tiles, D embedding dimensions.

    Returns
    -------
    np.ndarray of shape (N,) — cosine distance per tile (1 - cosine_similarity).
    """
    # Dot product per row
    dot = np.sum(emb_pre * emb_post, axis=1)
    # Norms
    norm_pre = np.linalg.norm(emb_pre, axis=1)
    norm_post = np.linalg.norm(emb_post, axis=1)
    # Avoid division by zero
    denom = norm_pre * norm_post
    denom = np.where(denom == 0, 1e-10, denom)
    cos_sim = dot / denom
    # Clip for numerical stability (can slightly exceed [-1, 1])
    cos_sim = np.clip(cos_sim, -1.0, 1.0)
    return 1.0 - cos_sim


def l2_normalize(emb: np.ndarray) -> np.ndarray:
    """L2-normalize each row to unit length."""
    norms = np.linalg.norm(emb, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1e-10, norms)
    return emb / norms


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def compute_for_year_pair(
    model: str,
    fire_key: str,
    pre_year: int,
    post_year: int,
    processed_dir: Path,
) -> pd.DataFrame | None:
    """
    Load pre/post parquets, join on tile_id, compute cosine distance.

    Returns DataFrame with cosine distance per tile, or None if data missing.
    """
    pre_path = processed_dir / model / f"{fire_key}_{model}_{pre_year}_{TILE_SIZE_M}.parquet"
    post_path = processed_dir / model / f"{fire_key}_{model}_{post_year}_{TILE_SIZE_M}.parquet"

    # Check files exist
    for p, label in [(pre_path, "pre"), (post_path, "post")]:
        if not p.exists():
            logger.warning(f"  Missing {label}-fire parquet: {p}")
            raise FileNotFoundError

    df_pre = pd.read_parquet(pre_path)
    df_post = pd.read_parquet(post_path)
    logger.info(f"  Pre ({pre_year}): {len(df_pre):,} tiles | Post ({post_year}): {len(df_post):,} tiles")

    # Inner join on tile_id — only tiles present in both years
    df = df_pre.merge(
        df_post,
        on="tile_id",
        suffixes=("_pre", "_post"),
        how="inner",
    )
    logger.info(f"  Matched tiles: {len(df):,}")

    if len(df) == 0:
        logger.warning("  No matching tiles between pre and post. Skipping.")
        return None

    # Extract embedding arrays
    emb_pre = np.array(df["embedding_pre"].tolist(), dtype=np.float32)
    emb_post = np.array(df["embedding_post"].tolist(), dtype=np.float32)

    # Compute cosine distance
    cos_dist = compute_cosine_distance(emb_pre, emb_post)

    # Build result DataFrame — use metadata from pre (arbitrary, same grid)
    result = pd.DataFrame({
        "tile_id": df["tile_id"].values,
        "grid_col": df["grid_col_pre"].values,
        "grid_row": df["grid_row_pre"].values,
        "centroid_lat": df["centroid_lat_pre"].values,
        "centroid_lon": df["centroid_lon_pre"].values,
        "cos_dist": cos_dist,
        "pre_year": pre_year,
        "post_year": post_year,
    })

    # For TESSERA: also compute on L2-normalized embeddings
    # (AlphaEarth is already unit-length, so normalization is a no-op)
    if model == "tessera":
        emb_pre_norm = l2_normalize(emb_pre)
        emb_post_norm = l2_normalize(emb_post)
        cos_dist_norm = compute_cosine_distance(emb_pre_norm, emb_post_norm)
        result["cos_dist_normalized"] = cos_dist_norm

    # Summary stats
    logger.info(f"  Cosine distance — mean: {cos_dist.mean():.4f}, "
                f"median: {np.median(cos_dist):.4f}, "
                f"std: {cos_dist.std():.4f}, "
                f"range: [{cos_dist.min():.4f}, {cos_dist.max():.4f}]")

    return result


def run_cosine_distance(
    fire_key: str,
    model: str,
    data_dir: Path = Path("data"),
    include_sensitivity: bool = False,
    force: bool = False,
) -> None:
    """
    Run cosine distance computation for a fire × model combination.

    Saves primary result to data/interim/{model}/{fire_key}_cosine.parquet.
    Sensitivity pairs saved to data/interim/{model}/{fire_key}_cosine_sens_{pre}_{post}.parquet.
    """
    processed_dir = data_dir / "processed"
    interim_dir = data_dir / "interim" / model
    interim_dir.mkdir(parents=True, exist_ok=True)

    config = FIRE_YEAR_CONFIG[fire_key]
    pre_year, post_year = config["primary"]

    # --- Primary pair ---
    out_path = interim_dir / f"{fire_key}_cosine.parquet"
    if out_path.exists() and not force:
        logger.info(f"[{fire_key}/{model}] Primary cosine already exists → {out_path}")
    else:
        logger.info(f"\n{'='*60}")
        logger.info(f"[{fire_key}/{model}] Primary: {pre_year} → {post_year}")
        logger.info(f"{'='*60}")

        result = compute_for_year_pair(model, fire_key, pre_year, post_year, processed_dir)
        if result is not None:
            result.to_parquet(out_path, index=False)
            logger.info(f"  Saved → {out_path}")

    # --- Sensitivity pairs ---
    if include_sensitivity:
        for sens_pre, sens_post in config["sensitivity"]:
            sens_path = interim_dir / f"{fire_key}_cosine_sens_{sens_pre}_{sens_post}.parquet"
            if sens_path.exists() and not force:
                logger.info(f"  Sensitivity {sens_pre}→{sens_post} already exists")
                continue

            logger.info(f"\n  Sensitivity: {sens_pre} → {sens_post}")
            result = compute_for_year_pair(model, fire_key, sens_pre, sens_post, processed_dir)
            if result is not None:
                result.to_parquet(sens_path, index=False)
                logger.info(f"  Saved → {sens_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Compute per-tile cosine distance between pre/post fire embeddings."
    )
    parser.add_argument(
        "--fire", type=str, default=None,
        help=f"Fire key — one of: {list(FIRE_YEAR_CONFIG.keys())}",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="Run for all fires.",
    )
    parser.add_argument(
        "--model", type=str, required=True, choices=["alphaearth", "tessera"],
        help="Embedding model to process.",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"),
        help="Root data directory (default: data)",
    )
    parser.add_argument(
        "--sensitivity", action="store_true",
        help="Also compute sensitivity year pairs.",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Recompute even if output exists.",
    )
    args = parser.parse_args()

    if args.all:
        fire_keys = list(FIRE_YEAR_CONFIG.keys())
    elif args.fire:
        if args.fire not in FIRE_YEAR_CONFIG:
            raise SystemExit(
                f"Unknown fire '{args.fire}'. Available: {list(FIRE_YEAR_CONFIG.keys())}"
            )
        fire_keys = [args.fire]
    else:
        raise SystemExit("Provide --fire <name> or --all.")

    for fk in fire_keys:
        run_cosine_distance(
            fire_key=fk,
            model=args.model,
            data_dir=args.data_dir,
            include_sensitivity=args.sensitivity,
            force=args.force,
        )

    logger.info("\nDone.")