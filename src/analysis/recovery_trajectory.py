"""
recovery_trajectory.py — RQ3 embedding recovery analysis.

For each fire × model, compute cosine distance from the pre-fire baseline
to every available year (2017–2024), producing a recovery time series.

The recovery curve shows how the landscape's embedding representation
evolves after fire: peak disturbance at fire year, then (ideally)
gradual return toward pre-fire baseline.

Output:
  data/interim/{model}/{fire_key}_recovery.parquet
    — tile_id, year, cos_dist_from_baseline, [cos_dist_normalized (tessera)]

  results/{fire_key}_{model}_recovery.json
    — per-year summary stats (mean, median, std cosine distance)

Usage:
  python -m src.analysis.recovery_trajectory --fire camp_fire --model alphaearth
  python -m src.analysis.recovery_trajectory --all --model alphaearth tessera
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
# Configuration
# ---------------------------------------------------------------------------
# All years available in both AlphaEarth and TESSERA
ALL_YEARS = list(range(2017, 2025))  # 2017–2024
from constants import (
    FIRE_YEAR_CONFIG,
    TILE_SIZE_M
)

# ---------------------------------------------------------------------------
# Cosine distance (reused from cosine_distance.py)
# ---------------------------------------------------------------------------
def compute_cosine_distance(emb_a: np.ndarray, emb_b: np.ndarray) -> np.ndarray:
    dot = np.sum(emb_a * emb_b, axis=1)
    norm_a = np.linalg.norm(emb_a, axis=1)
    norm_b = np.linalg.norm(emb_b, axis=1)
    denom = norm_a * norm_b
    denom = np.where(denom == 0, 1e-10, denom)
    cos_sim = np.clip(dot / denom, -1.0, 1.0)
    return 1.0 - cos_sim


def l2_normalize(emb: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(emb, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1e-10, norms)
    return emb / norms


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def compute_recovery_trajectory(
    fire_key: str,
    model: str,
    data_dir: Path = Path("data"),
    results_dir: Path = Path("results"),
    force: bool = False,
) -> None:
    """
    Compute cosine distance from pre-fire baseline to every available year.
    """
    config = FIRE_YEAR_CONFIG[fire_key]
    baseline_year = config["baseline_year"]

    processed_dir = data_dir / "processed" / model
    interim_dir = data_dir / "interim" / model
    interim_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    out_parquet = interim_dir / f"{fire_key}_recovery.parquet"
    out_json = results_dir / f"{fire_key}_{model}_recovery.json"

    if out_parquet.exists() and out_json.exists() and not force:
        logger.info(f"[{fire_key}/{model}] Recovery trajectory already exists. Use --force to recompute.")
        return

    logger.info(f"\n{'='*60}")
    logger.info(f"[{fire_key}/{model}] Recovery trajectory (baseline: {baseline_year})")
    logger.info(f"{'='*60}")

    # Load baseline embeddings
    baseline_path = processed_dir / f"{fire_key}_{model}_{baseline_year}_{TILE_SIZE_M}.parquet"
    if not baseline_path.exists():
        logger.error(f"  Baseline parquet not found: {baseline_path}")
        return

    df_base = pd.read_parquet(baseline_path)
    logger.info(f"  Baseline ({baseline_year}): {len(df_base):,} tiles")

    # Compute distance to each year
    all_records = []
    year_summary = []

    for year in ALL_YEARS:
        if year == baseline_year:
            # Distance to self is 0 by definition, but compute anyway
            # to verify and to have complete time series
            pass

        year_path = processed_dir / f"{fire_key}_{model}_{year}_{TILE_SIZE_M}.parquet"
        if not year_path.exists():
            logger.info(f"  {year}: no parquet found, skipping")
            year_summary.append({
                "year": year,
                "n_tiles": 0,
                "available": False,
            })
            continue

        df_year = pd.read_parquet(year_path)

        # Inner join on tile_id
        merged = df_base.merge(
            df_year, on="tile_id", suffixes=("_base", "_year"), how="inner",
        )

        if len(merged) == 0:
            logger.info(f"  {year}: no matching tiles")
            year_summary.append({
                "year": year,
                "n_tiles": 0,
                "available": True,
            })
            continue

        emb_base = np.array(merged["embedding_base"].tolist(), dtype=np.float32)
        emb_year = np.array(merged["embedding_year"].tolist(), dtype=np.float32)

        cos_dist = compute_cosine_distance(emb_base, emb_year)

        records = pd.DataFrame({
            "tile_id": merged["tile_id"].values,
            "year": year,
            "cos_dist_from_baseline": cos_dist,
        })

        # TESSERA: also normalized
        if model == "tessera":
            emb_base_norm = l2_normalize(emb_base)
            emb_year_norm = l2_normalize(emb_year)
            cos_dist_norm = compute_cosine_distance(emb_base_norm, emb_year_norm)
            records["cos_dist_normalized"] = cos_dist_norm

        all_records.append(records)

        # Year-level summary
        summary = {
            "year": int(year),
            "n_tiles": int(len(merged)),
            "available": True,
            "cos_dist_mean": round(float(cos_dist.mean()), 4),
            "cos_dist_median": round(float(np.median(cos_dist)), 4),
            "cos_dist_std": round(float(cos_dist.std()), 4),
            "cos_dist_min": round(float(cos_dist.min()), 4),
            "cos_dist_max": round(float(cos_dist.max()), 4),
        }

        is_baseline = "← baseline" if year == baseline_year else ""
        is_fire = "← fire year" if year == config["fire_year"] else ""
        marker = is_baseline or is_fire

        logger.info(
            f"  {year}: n={len(merged):,}, "
            f"mean={summary['cos_dist_mean']:.4f}, "
            f"median={summary['cos_dist_median']:.4f} "
            f"{marker}"
        )

        year_summary.append(summary)

    if not all_records:
        logger.error("  No year data found. Aborting.")
        return

    # Concatenate all years into one DataFrame
    trajectory_df = pd.concat(all_records, ignore_index=True)

    # Add tile metadata from baseline
    tile_meta = df_base[["tile_id", "grid_col", "grid_row",
                          "centroid_lat", "centroid_lon"]].copy()
    trajectory_df = trajectory_df.merge(tile_meta, on="tile_id", how="left")

    # Save parquet
    trajectory_df.to_parquet(out_parquet, index=False)
    logger.info(f"\n  Tile-level trajectory → {out_parquet}")
    logger.info(f"  Total records: {len(trajectory_df):,} ({len(trajectory_df) // len(all_records):,} tiles × {len(all_records)} years)")

    # Save JSON summary
    result_json = {
        "fire_key": fire_key,
        "model": model,
        "baseline_year": baseline_year,
        "fire_year": config["fire_year"],
        "label": config["label"],
        "year_summaries": year_summary,
    }

    with open(out_json, "w") as f:
        json.dump(result_json, f, indent=2)
    logger.info(f"  Summary JSON → {out_json}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Compute embedding recovery trajectories (RQ3)."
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
        "--model", type=str, required=True, nargs="+",
        choices=["alphaearth", "tessera"],
        help="Embedding model(s) to process.",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"),
        help="Root data directory (default: data)",
    )
    parser.add_argument(
        "--results-dir", type=Path, default=Path("results"),
        help="Output directory for result JSONs (default: results)",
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
        for model in args.model:
            compute_recovery_trajectory(
                fire_key=fk,
                model=model,
                data_dir=args.data_dir,
                results_dir=args.results_dir,
                force=args.force,
            )

    logger.info("\nDone.")