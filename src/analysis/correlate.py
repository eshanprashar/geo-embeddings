"""
correlate.py — Step 3 of the RQ1 analysis pipeline.

LEGACY (500 m grids). Superseded on the canonical a480 grid by
src/analysis/severity_a480.py (#29, decision 009). Kept unchanged so the old
numbers in results/severity_a480/old_vs_new.md can be reproduced.

Merge cosine distance (from Step 1) with MTBS severity (from Step 2),
compute correlations, and output structured results.

For each fire × model:
  1. Load cosine distance parquet (data/interim/{model}/{fire_key}_cosine.parquet)
  2. Load severity parquet (data/interim/mtbs/{fire_key}_severity.parquet)
  3. Inner join on tile_id
  4. Compute Pearson & Spearman correlation: cos_dist vs dNBR, cos_dist vs RdNBR
  5. Compute mean cosine distance per dnbr6 severity class
  6. For TESSERA, repeat with cos_dist_normalized
  7. Save results JSON to results/{fire_key}_{model}_correlation.json
  8. Save merged tile-level data to data/interim/{model}/{fire_key}_merged.parquet

Usage:
  python -m src.analysis.correlate --fire camp_fire --model alphaearth
  python -m src.analysis.correlate --fire camp_fire --model tessera
  python -m src.analysis.correlate --all --model alphaearth tessera
"""

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Fire keys (must match cosine_distance.py and zonal_severity.py)
# ---------------------------------------------------------------------------
FIRE_KEYS = [
    "camp_fire",
    "creek_fire",
    "dixie_fire",
    "marshall_fire",
    "hermits_peak_fire",
]


# ---------------------------------------------------------------------------
# Correlation computation
# ---------------------------------------------------------------------------
def compute_correlations(
    df: pd.DataFrame,
    cos_col: str,
    severity_col: str,
) -> dict:
    """
    Compute Pearson and Spearman correlations between cosine distance and severity.

    Returns dict with r, p-value, and n for both metrics.
    """
    # Drop rows where either value is NaN
    mask = df[cos_col].notna() & df[severity_col].notna()
    x = df.loc[mask, cos_col].values
    y = df.loc[mask, severity_col].values
    n = len(x)

    if n < 3:
        return {
            "n": n,
            "pearson_r": None,
            "pearson_p": None,
            "spearman_r": None,
            "spearman_p": None,
        }

    pearson_r, pearson_p = stats.pearsonr(x, y)
    spearman_r, spearman_p = stats.spearmanr(x, y)

    return {
        "n": int(n),
        "pearson_r": round(float(pearson_r), 4),
        "pearson_p": float(pearson_p),
        "spearman_r": round(float(spearman_r), 4),
        "spearman_p": float(spearman_p),
    }


def compute_class_summary(
    df: pd.DataFrame,
    cos_col: str,
) -> list[dict]:
    """
    Compute summary statistics of cosine distance by dnbr6 severity class.

    Returns list of dicts, one per class, sorted by class code.
    """
    if "dnbr6_mode" not in df.columns or "dnbr6_class_name" not in df.columns:
        return []

    mask = df[cos_col].notna() & df["dnbr6_mode"].notna()
    subset = df[mask].copy()

    if len(subset) == 0:
        return []

    summaries = []
    for (code, name), group in subset.groupby(["dnbr6_mode", "dnbr6_class_name"]):
        vals = group[cos_col].values
        summaries.append({
            "dnbr6_code": int(code),
            "class_name": name,
            "n_tiles": int(len(vals)),
            "cos_dist_mean": round(float(np.mean(vals)), 4),
            "cos_dist_median": round(float(np.median(vals)), 4),
            "cos_dist_std": round(float(np.std(vals)), 4),
        })

    return sorted(summaries, key=lambda x: x["dnbr6_code"])


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------
def run_correlation(
    fire_key: str,
    model: str,
    data_dir: Path = Path("data"),
    results_dir: Path = Path("results"),
    force: bool = False,
) -> dict | None:
    """
    Merge cosine distance with MTBS severity and compute correlations.

    Returns the results dict (also saved to JSON).
    """
    interim_dir = data_dir / "interim"
    results_dir.mkdir(parents=True, exist_ok=True)

    out_json = results_dir / f"{fire_key}_{model}_correlation.json"
    if out_json.exists() and not force:
        logger.info(f"[{fire_key}/{model}] Results already exist → {out_json}")
        with open(out_json) as f:
            return json.load(f)

    logger.info(f"\n{'='*60}")
    logger.info(f"[{fire_key}/{model}] Correlating cosine distance vs MTBS severity")
    logger.info(f"{'='*60}")

    # --- Load inputs ---
    cos_path = interim_dir / model / f"{fire_key}_cosine.parquet"
    sev_path = interim_dir / "mtbs" / f"{fire_key}_severity.parquet"

    for p, label in [(cos_path, "cosine distance"), (sev_path, "severity")]:
        if not p.exists():
            logger.error(f"  Missing {label} file: {p}")
            return None

    df_cos = pd.read_parquet(cos_path)
    df_sev = pd.read_parquet(sev_path)
    logger.info(f"  Cosine tiles: {len(df_cos):,} | Severity tiles: {len(df_sev):,}")

    # --- Merge on tile_id ---
    df = df_cos.merge(df_sev, on="tile_id", how="inner", suffixes=("", "_sev"))
    logger.info(f"  Matched tiles: {len(df):,}")

    if len(df) < 3:
        logger.error("  Too few matched tiles for correlation.")
        return None

    # Resolve duplicate columns from merge (keep cosine side for grid metadata)
    for col in ["grid_col", "grid_row", "centroid_lat", "centroid_lon"]:
        sev_col = f"{col}_sev"
        if sev_col in df.columns:
            df = df.drop(columns=[sev_col])

    # --- Save merged tile-level data ---
    merged_dir = interim_dir / model
    merged_dir.mkdir(parents=True, exist_ok=True)
    merged_path = merged_dir / f"{fire_key}_merged.parquet"
    df.to_parquet(merged_path, index=False)
    logger.info(f"  Merged data → {merged_path}")

    # --- Compute correlations ---
    results = {
        "fire_key": fire_key,
        "model": model,
        "n_tiles_cosine": int(len(df_cos)),
        "n_tiles_severity": int(len(df_sev)),
        "n_tiles_matched": int(len(df)),
        "cos_dist_summary": {
            "mean": round(float(df["cos_dist"].mean()), 4),
            "median": round(float(df["cos_dist"].median()), 4),
            "std": round(float(df["cos_dist"].std()), 4),
        },
        "correlations": {},
        "severity_class_summary": [],
    }

    # Primary: cos_dist vs dNBR
    logger.info("\n  --- cos_dist vs dNBR ---")
    corr_dnbr = compute_correlations(df, "cos_dist", "dnbr_median")
    results["correlations"]["cos_dist_vs_dnbr"] = corr_dnbr
    logger.info(f"    Pearson  r={corr_dnbr['pearson_r']}, p={corr_dnbr['pearson_p']:.2e}")
    logger.info(f"    Spearman r={corr_dnbr['spearman_r']}, p={corr_dnbr['spearman_p']:.2e}")

    # cos_dist vs RdNBR
    if "rdnbr_median" in df.columns and df["rdnbr_median"].notna().sum() > 2:
        logger.info("\n  --- cos_dist vs RdNBR ---")
        corr_rdnbr = compute_correlations(df, "cos_dist", "rdnbr_median")
        results["correlations"]["cos_dist_vs_rdnbr"] = corr_rdnbr
        logger.info(f"    Pearson  r={corr_rdnbr['pearson_r']}, p={corr_rdnbr['pearson_p']:.2e}")
        logger.info(f"    Spearman r={corr_rdnbr['spearman_r']}, p={corr_rdnbr['spearman_p']:.2e}")

    # TESSERA: normalized embeddings
    if "cos_dist_normalized" in df.columns:
        logger.info("\n  --- cos_dist_normalized vs dNBR (TESSERA L2-norm) ---")
        corr_norm = compute_correlations(df, "cos_dist_normalized", "dnbr_median")
        results["correlations"]["cos_dist_normalized_vs_dnbr"] = corr_norm
        logger.info(f"    Pearson  r={corr_norm['pearson_r']}, p={corr_norm['pearson_p']:.2e}")
        logger.info(f"    Spearman r={corr_norm['spearman_r']}, p={corr_norm['spearman_p']:.2e}")

        if "rdnbr_median" in df.columns and df["rdnbr_median"].notna().sum() > 2:
            logger.info("\n  --- cos_dist_normalized vs RdNBR (TESSERA L2-norm) ---")
            corr_norm_rdnbr = compute_correlations(df, "cos_dist_normalized", "rdnbr_median")
            results["correlations"]["cos_dist_normalized_vs_rdnbr"] = corr_norm_rdnbr
            logger.info(f"    Pearson  r={corr_norm_rdnbr['pearson_r']}, p={corr_norm_rdnbr['pearson_p']:.2e}")
            logger.info(f"    Spearman r={corr_norm_rdnbr['spearman_r']}, p={corr_norm_rdnbr['spearman_p']:.2e}")

    # Severity class breakdown
    logger.info("\n  --- Cosine distance by severity class ---")
    class_summary = compute_class_summary(df, "cos_dist")
    results["severity_class_summary"] = class_summary
    for cs in class_summary:
        logger.info(
            f"    {cs['class_name']:20s}: n={cs['n_tiles']:5d}, "
            f"mean={cs['cos_dist_mean']:.4f}, median={cs['cos_dist_median']:.4f}"
        )

    # TESSERA normalized class summary
    if "cos_dist_normalized" in df.columns:
        logger.info("\n  --- Cosine distance (normalized) by severity class ---")
        class_summary_norm = compute_class_summary(df, "cos_dist_normalized")
        results["severity_class_summary_normalized"] = class_summary_norm
        for cs in class_summary_norm:
            logger.info(
                f"    {cs['class_name']:20s}: n={cs['n_tiles']:5d}, "
                f"mean={cs['cos_dist_mean']:.4f}, median={cs['cos_dist_median']:.4f}"
            )

    # --- Save JSON ---
    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)
    logger.info(f"\n  Results → {out_json}")

    return results


# ---------------------------------------------------------------------------
# Cross-fire summary
# ---------------------------------------------------------------------------
def print_cross_fire_summary(
    results_dir: Path,
    models: list[str],
) -> None:
    """Print a summary table across all fires and models."""
    logger.info(f"\n{'='*80}")
    logger.info("CROSS-FIRE SUMMARY")
    logger.info(f"{'='*80}")

    header = f"{'Fire':<20} {'Model':<12} {'N':>6} {'Pearson r':>10} {'Spearman r':>10} {'p (Pears)':>12}"
    logger.info(header)
    logger.info("-" * len(header))

    for fire_key in FIRE_KEYS:
        for model in models:
            json_path = results_dir / f"{fire_key}_{model}_correlation.json"
            if not json_path.exists():
                continue
            with open(json_path) as f:
                r = json.load(f)

            corr = r.get("correlations", {}).get("cos_dist_vs_dnbr", {})
            pr = corr.get("pearson_r", "—")
            sr = corr.get("spearman_r", "—")
            pp = corr.get("pearson_p", None)
            n = corr.get("n", 0)

            pp_str = f"{pp:.2e}" if pp is not None else "—"
            logger.info(f"{fire_key:<20} {model:<12} {n:>6} {pr:>10} {sr:>10} {pp_str:>12}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Correlate cosine distance with MTBS burn severity."
    )
    parser.add_argument(
        "--fire", type=str, default=None,
        help=f"Fire key — one of: {FIRE_KEYS}",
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
    parser.add_argument(
        "--summary", action="store_true",
        help="Print cross-fire summary table after running.",
    )
    args = parser.parse_args()

    if args.all:
        fire_keys = FIRE_KEYS
    elif args.fire:
        if args.fire not in FIRE_KEYS:
            raise SystemExit(
                f"Unknown fire '{args.fire}'. Available: {FIRE_KEYS}"
            )
        fire_keys = [args.fire]
    else:
        raise SystemExit("Provide --fire <name> or --all.")

    for fk in fire_keys:
        for model in args.model:
            run_correlation(
                fire_key=fk,
                model=model,
                data_dir=args.data_dir,
                results_dir=args.results_dir,
                force=args.force,
            )

    # Cross-fire summary
    if args.summary or args.all:
        print_cross_fire_summary(args.results_dir, args.model)

    logger.info("\nAll done.")