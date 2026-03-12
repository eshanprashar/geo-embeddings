"""
recovery_comparison.py — RQ3 recovery trajectory comparison.

Merges embedding-based recovery curves (from recovery_trajectory.py)
with NDVI-based recovery curves (from ingested NDVI parquets).

For each fire × model:
  1. Load embedding recovery trajectory (cosine distance from baseline per year)
  2. Load NDVI time series (per tile per year)
  3. Compute NDVI change from pre-fire baseline (delta_ndvi)
  4. Normalize both curves to [0, 1] where 1 = max disturbance, 0 = full recovery
  5. Compare: per-tile correlation, fire-level curve shape, divergence analysis
  6. Save results + generate recovery curve figures

Output:
  results/{fire_key}_{model}_recovery_comparison.json
  results/figures/recovery_curve_{fire_key}.png

Usage:
  python -m src.analysis.recovery_comparison --fire camp_fire --model alphaearth
  python -m src.analysis.recovery_comparison --all --model alphaearth tessera
"""

import argparse
import json
import logging
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration (must match recovery_trajectory.py)
# ---------------------------------------------------------------------------
FIRE_CONFIG = {
    "camp_fire": {"baseline_year": 2018, "fire_year": 2018, "label": "Camp Fire"},
    "creek_fire": {"baseline_year": 2019, "fire_year": 2020, "label": "Creek Fire"},
    "dixie_fire": {"baseline_year": 2020, "fire_year": 2021, "label": "Dixie Fire"},
    "marshall_fire": {"baseline_year": 2020, "fire_year": 2021, "label": "Marshall Fire"},
    "hermits_peak_fire": {"baseline_year": 2021, "fire_year": 2022, "label": "Hermits Peak Fire"},
}

ALL_YEARS = list(range(2017, 2025))

MODEL_COLORS = {
    "alphaearth": "#2563EB",
    "tessera": "#DC2626",
}
NDVI_COLOR = "#16A34A"

MODEL_LABELS = {
    "alphaearth": "AlphaEarth",
    "tessera": "TESSERA",
}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def load_embedding_recovery(
    data_dir: Path, fire_key: str, model: str
) -> pd.DataFrame | None:
    """Load recovery trajectory parquet from recovery_trajectory.py output."""
    path = data_dir / "interim" / model / f"{fire_key}_recovery.parquet"
    if not path.exists():
        logger.warning(f"  Missing embedding recovery: {path}")
        return None
    return pd.read_parquet(path)


def load_ndvi_time_series(
    data_dir: Path, fire_key: str
) -> pd.DataFrame | None:
    """
    Load all available NDVI parquets for a fire and combine into a time series.
    """
    ndvi_dir = data_dir / "processed" / "ndvi"
    if not ndvi_dir.exists():
        logger.warning(f"  NDVI directory not found: {ndvi_dir}")
        return None

    frames = []
    for year in ALL_YEARS:
        path = ndvi_dir / f"{fire_key}_{year}.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path)
        df["year"] = year
        frames.append(df)

    if not frames:
        logger.warning(f"  No NDVI parquets found for {fire_key}")
        return None

    combined = pd.concat(frames, ignore_index=True)
    logger.info(f"  NDVI: {len(combined):,} tile-year records across {len(frames)} years")
    return combined


# ---------------------------------------------------------------------------
# NDVI recovery computation
# ---------------------------------------------------------------------------
def compute_ndvi_recovery(
    ndvi_df: pd.DataFrame,
    baseline_year: int,
) -> pd.DataFrame:
    """
    Compute NDVI change from pre-fire baseline.

    For each tile, delta_ndvi = ndvi_baseline - ndvi_year
    (positive = NDVI declined = disturbance, negative = greening beyond baseline)
    """
    # Get baseline NDVI per tile
    baseline = ndvi_df[ndvi_df["year"] == baseline_year][["tile_id", "ndvi_median"]].copy()
    baseline = baseline.rename(columns={"ndvi_median": "ndvi_baseline"})

    if len(baseline) == 0:
        logger.warning(f"  No NDVI data for baseline year {baseline_year}")
        return pd.DataFrame()

    # Merge baseline onto all years
    merged = ndvi_df.merge(baseline, on="tile_id", how="inner")

    # Compute delta (positive = disturbance)
    merged["delta_ndvi"] = merged["ndvi_baseline"] - merged["ndvi_median"]

    # Also compute relative recovery (0 = no change from baseline, 1 = full NDVI loss)
    # Clip to avoid division by zero for tiles with near-zero baseline NDVI
    merged["ndvi_recovery_ratio"] = np.where(
        merged["ndvi_baseline"].abs() > 0.01,
        merged["delta_ndvi"] / merged["ndvi_baseline"],
        0.0,
    )

    return merged


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------
def compare_recovery(
    fire_key: str,
    model: str,
    data_dir: Path,
    results_dir: Path,
    force: bool = False,
) -> dict | None:
    """
    Compare embedding and NDVI recovery trajectories for a fire × model.
    """
    config = FIRE_CONFIG[fire_key]
    baseline_year = config["baseline_year"]

    out_json = results_dir / f"{fire_key}_{model}_recovery_comparison.json"
    if out_json.exists() and not force:
        logger.info(f"[{fire_key}/{model}] Recovery comparison exists → {out_json}")
        return None

    logger.info(f"\n{'='*60}")
    logger.info(f"[{fire_key}/{model}] Recovery comparison (baseline: {baseline_year})")
    logger.info(f"{'='*60}")

    # Load data
    emb_df = load_embedding_recovery(data_dir, fire_key, model)
    ndvi_df = load_ndvi_time_series(data_dir, fire_key)

    if emb_df is None or ndvi_df is None:
        logger.error("  Missing data — cannot compare.")
        return None

    # Compute NDVI recovery
    ndvi_recovery = compute_ndvi_recovery(ndvi_df, baseline_year)
    if len(ndvi_recovery) == 0:
        logger.error("  Empty NDVI recovery DataFrame.")
        return None

    # --- Fire-level summary curves ---
    # Embedding: mean cosine distance per year
    emb_yearly = (
        emb_df.groupby("year")["cos_dist_from_baseline"]
        .agg(["mean", "median", "std", "count"])
        .reset_index()
    )
    emb_yearly.columns = ["year", "emb_mean", "emb_median", "emb_std", "emb_n"]

    # NDVI: mean delta per year
    ndvi_yearly = (
        ndvi_recovery.groupby("year")["delta_ndvi"]
        .agg(["mean", "median", "std", "count"])
        .reset_index()
    )
    ndvi_yearly.columns = ["year", "ndvi_delta_mean", "ndvi_delta_median", "ndvi_delta_std", "ndvi_n"]

    # Merge yearly summaries
    yearly = emb_yearly.merge(ndvi_yearly, on="year", how="outer").sort_values("year")

    logger.info("\n  Year-by-year summary:")
    logger.info(f"  {'Year':>6} {'Emb Mean':>10} {'NDVI Δ Mean':>12} {'Emb N':>7} {'NDVI N':>7}")
    for _, row in yearly.iterrows():
        emb_str = f"{row['emb_mean']:.4f}" if pd.notna(row['emb_mean']) else "—"
        ndvi_str = f"{row['ndvi_delta_mean']:.4f}" if pd.notna(row['ndvi_delta_mean']) else "—"
        emb_n = f"{int(row['emb_n']):,}" if pd.notna(row['emb_n']) else "—"
        ndvi_n = f"{int(row['ndvi_n']):,}" if pd.notna(row['ndvi_n']) else "—"
        logger.info(f"  {int(row['year']):>6} {emb_str:>10} {ndvi_str:>12} {emb_n:>7} {ndvi_n:>7}")

    # --- Per-tile correlation (for years where both exist) ---
    # Merge embedding and NDVI at tile × year level
    tile_merged = emb_df[["tile_id", "year", "cos_dist_from_baseline"]].merge(
        ndvi_recovery[["tile_id", "year", "delta_ndvi"]],
        on=["tile_id", "year"],
        how="inner",
    )

    tile_corr = {}
    if len(tile_merged) > 2:
        mask = tile_merged["cos_dist_from_baseline"].notna() & tile_merged["delta_ndvi"].notna()
        valid = tile_merged[mask]
        if len(valid) > 2:
            r, p = stats.pearsonr(valid["cos_dist_from_baseline"], valid["delta_ndvi"])
            sr, sp = stats.spearmanr(valid["cos_dist_from_baseline"], valid["delta_ndvi"])
            tile_corr = {
                "n_tile_years": int(len(valid)),
                "pearson_r": round(float(r), 4),
                "pearson_p": float(p),
                "spearman_r": round(float(sr), 4),
                "spearman_p": float(sp),
            }
            logger.info(f"\n  Tile-level correlation (embedding vs NDVI delta):")
            logger.info(f"    n={tile_corr['n_tile_years']:,}, Pearson r={tile_corr['pearson_r']}, Spearman r={tile_corr['spearman_r']}")

    # --- Curve-level correlation (year means) ---
    curve_corr = {}
    both = yearly.dropna(subset=["emb_mean", "ndvi_delta_mean"])
    if len(both) > 2:
        r, p = stats.pearsonr(both["emb_mean"], both["ndvi_delta_mean"])
        curve_corr = {
            "n_years": int(len(both)),
            "pearson_r": round(float(r), 4),
            "pearson_p": float(p),
        }
        logger.info(f"\n  Curve-level correlation (yearly means):")
        logger.info(f"    n={curve_corr['n_years']} years, Pearson r={curve_corr['pearson_r']}")

    # --- Build result ---
    result = {
        "fire_key": fire_key,
        "model": model,
        "baseline_year": baseline_year,
        "fire_year": config["fire_year"],
        "yearly_summary": yearly.to_dict(orient="records"),
        "tile_level_correlation": tile_corr,
        "curve_level_correlation": curve_corr,
    }

    results_dir.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w") as f:
        json.dump(result, f, indent=2, default=str)
    logger.info(f"\n  Results → {out_json}")

    return result


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------
def plot_recovery_curves(
    fire_key: str,
    models: list[str],
    data_dir: Path,
    results_dir: Path,
) -> None:
    """
    Plot recovery curves: embedding cosine distance + NDVI delta over time.
    Dual y-axis: left = cosine distance, right = NDVI delta.
    """
    config = FIRE_CONFIG[fire_key]
    fig, ax1 = plt.subplots(figsize=(10, 5))
    ax2 = ax1.twinx()

    has_data = False

    # Plot embedding curves
    for model in models:
        json_path = results_dir / f"{fire_key}_{model}_recovery_comparison.json"
        if not json_path.exists():
            # Try loading just the recovery JSON
            json_path = results_dir / f"{fire_key}_{model}_recovery.json"
            if not json_path.exists():
                continue

        with open(json_path) as f:
            data = json.load(f)

        if "yearly_summary" in data:
            yearly = pd.DataFrame(data["yearly_summary"])
            if "emb_mean" in yearly.columns:
                valid = yearly.dropna(subset=["emb_mean"])
                ax1.plot(
                    valid["year"], valid["emb_mean"],
                    color=MODEL_COLORS[model], linewidth=2,
                    marker="o", markersize=5,
                    label=f"{MODEL_LABELS[model]} (cos dist)",
                )
                # Shaded std
                if "emb_std" in valid.columns:
                    ax1.fill_between(
                        valid["year"],
                        valid["emb_mean"] - valid["emb_std"],
                        valid["emb_mean"] + valid["emb_std"],
                        color=MODEL_COLORS[model], alpha=0.1,
                    )
                has_data = True
        elif "year_summaries" in data:
            # From recovery_trajectory.py JSON format
            summaries = [s for s in data["year_summaries"] if s.get("available") and s.get("cos_dist_mean")]
            if summaries:
                years = [s["year"] for s in summaries]
                means = [s["cos_dist_mean"] for s in summaries]
                ax1.plot(
                    years, means,
                    color=MODEL_COLORS[model], linewidth=2,
                    marker="o", markersize=5,
                    label=f"{MODEL_LABELS[model]} (cos dist)",
                )
                has_data = True

    # Plot NDVI curve (model-independent, plot once)
    ndvi_plotted = False
    for model in models:
        json_path = results_dir / f"{fire_key}_{model}_recovery_comparison.json"
        if not json_path.exists():
            continue
        with open(json_path) as f:
            data = json.load(f)
        if "yearly_summary" not in data:
            continue

        yearly = pd.DataFrame(data["yearly_summary"])
        if "ndvi_delta_mean" in yearly.columns and not ndvi_plotted:
            valid = yearly.dropna(subset=["ndvi_delta_mean"])
            ax2.plot(
                valid["year"], valid["ndvi_delta_mean"],
                color=NDVI_COLOR, linewidth=2, linestyle="--",
                marker="s", markersize=5,
                label="NDVI delta (from baseline)",
            )
            if "ndvi_delta_std" in valid.columns:
                ax2.fill_between(
                    valid["year"],
                    valid["ndvi_delta_mean"] - valid["ndvi_delta_std"],
                    valid["ndvi_delta_mean"] + valid["ndvi_delta_std"],
                    color=NDVI_COLOR, alpha=0.1,
                )
            ndvi_plotted = True
            has_data = True
        break  # NDVI is same for all models

    if not has_data:
        plt.close(fig)
        return

    # Fire year marker
    fire_year = config["fire_year"]
    ax1.axvline(x=fire_year, color="gray", linestyle=":", linewidth=1, alpha=0.7)
    ax1.text(fire_year + 0.1, ax1.get_ylim()[1] * 0.95, "fire",
             fontsize=9, color="gray", ha="left", va="top")

    ax1.set_xlabel("Year", fontsize=11)
    ax1.set_ylabel("Cosine Distance from Baseline", fontsize=11, color="#333")
    ax2.set_ylabel("NDVI Delta (baseline − current)", fontsize=11, color=NDVI_COLOR)

    ax1.set_xticks(ALL_YEARS)
    ax1.tick_params(axis="x", rotation=45)

    # Combined legend
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=9)

    ax1.set_title(
        f"Recovery Trajectory: {config['label']}",
        fontsize=13, fontweight="bold",
    )
    ax1.spines["top"].set_visible(False)

    plt.tight_layout()
    fig_dir = results_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    out_path = fig_dir / f"recovery_curve_{fire_key}.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    logger.info(f"  Figure → {out_path}")

# Recovery by dnbr severity
def compare_recovery_by_severity(
    fire_key: str,
    model: str,
    data_dir: Path,
    results_dir: Path,
) -> None:
    """
    Plot recovery curves broken out by MTBS severity class.
    Produces a grid: rows = severity class, overlaid embedding + NDVI.
    """
    config = FIRE_CONFIG[fire_key]
    baseline_year = config["baseline_year"]
 
    # Load data
    emb_df = load_embedding_recovery(data_dir, fire_key, model)
    ndvi_df = load_ndvi_time_series(data_dir, fire_key)
    sev_path = data_dir / "interim" / "mtbs" / f"{fire_key}_severity.parquet"
 
    if emb_df is None or ndvi_df is None or not sev_path.exists():
        logger.warning(f"[{fire_key}/{model}] Missing data for severity breakdown")
        return
 
    sev_df = pd.read_parquet(sev_path)[["tile_id", "dnbr6_class_name"]]
 
    # Compute NDVI recovery
    ndvi_recovery = compute_ndvi_recovery(ndvi_df, baseline_year)
 
    # Join severity onto both
    emb_sev = emb_df.merge(sev_df, on="tile_id", how="inner")
    ndvi_sev = ndvi_recovery.merge(sev_df, on="tile_id", how="inner")
 
    classes = ["Low", "Moderate", "High"]
    class_colors = {"Low": "#FACC15", "Moderate": "#FB923C", "High": "#EF4444"}
 
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5), sharey=False)
 
    for idx, cls in enumerate(classes):
        ax1 = axes[idx]
        ax2 = ax1.twinx()
 
        # Filter
        emb_cls = emb_sev[emb_sev["dnbr6_class_name"] == cls]
        ndvi_cls = ndvi_sev[ndvi_sev["dnbr6_class_name"] == cls]
 
        n_tiles = emb_cls["tile_id"].nunique()
 
        # Embedding yearly mean
        if len(emb_cls) > 0:
            emb_yearly = emb_cls.groupby("year")["cos_dist_from_baseline"].agg(["mean", "std"]).reset_index()
            ax1.plot(emb_yearly["year"], emb_yearly["mean"],
                     color=MODEL_COLORS[model], linewidth=2, marker="o", markersize=4,
                     label=f"{MODEL_LABELS[model]}")
            ax1.fill_between(emb_yearly["year"],
                             emb_yearly["mean"] - emb_yearly["std"],
                             emb_yearly["mean"] + emb_yearly["std"],
                             color=MODEL_COLORS[model], alpha=0.1)
 
        # NDVI yearly mean
        if len(ndvi_cls) > 0:
            ndvi_yearly = ndvi_cls.groupby("year")["delta_ndvi"].agg(["mean", "std"]).reset_index()
            ax2.plot(ndvi_yearly["year"], ndvi_yearly["mean"],
                     color=NDVI_COLOR, linewidth=2, linestyle="--", marker="s", markersize=4,
                     label="NDVI delta")
            ax2.fill_between(ndvi_yearly["year"],
                             ndvi_yearly["mean"] - ndvi_yearly["std"],
                             ndvi_yearly["mean"] + ndvi_yearly["std"],
                             color=NDVI_COLOR, alpha=0.1)
 
        ax1.axvline(x=config["fire_year"], color="gray", linestyle=":", linewidth=1, alpha=0.7)
        ax1.set_title(f"{cls} Severity (n={n_tiles:,})", fontsize=11, fontweight="bold",
                      color=class_colors[cls])
        ax1.set_xlabel("Year", fontsize=9)
        ax1.tick_params(axis="x", rotation=45, labelsize=8)
        ax1.tick_params(axis="y", labelsize=8)
        ax2.tick_params(axis="y", labelsize=8)
 
        if idx == 0:
            ax1.set_ylabel("Cosine Distance", fontsize=9)
        if idx == 2:
            ax2.set_ylabel("NDVI Delta", fontsize=9, color=NDVI_COLOR)
 
        if idx == 0:
            lines1, labels1 = ax1.get_legend_handles_labels()
            lines2, labels2 = ax2.get_legend_handles_labels()
            ax1.legend(lines1 + lines2, labels1 + labels2, fontsize=8, loc="upper left")
 
    fig.suptitle(
        f"Recovery by Severity Class: {config['label']} ({MODEL_LABELS[model]})",
        fontsize=13, fontweight="bold", y=1.02,
    )
    plt.tight_layout()
 
    fig_dir = results_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    out_path = fig_dir / f"recovery_by_severity_{fire_key}_{model}.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    logger.info(f"  Saved → {out_path}")

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Compare embedding and NDVI recovery trajectories (RQ3)."
    )
    parser.add_argument("--fire", type=str, default=None)
    parser.add_argument("--all", action="store_true")
    parser.add_argument(
        "--model", type=str, required=True, nargs="+",
        choices=["alphaearth", "tessera"],
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--plot", action="store_true", help="Generate figures.")
    # New 
    parser.add_argument("--by-severity", action="store_true", help="Recovery curves by burn severity class.")
    args = parser.parse_args()

    fire_keys = list(FIRE_CONFIG.keys()) if args.all else (
        [args.fire] if args.fire else None
    )
    if not fire_keys:
        raise SystemExit("Provide --fire <n> or --all.")

    for fk in fire_keys:
        if fk not in FIRE_CONFIG:
            raise SystemExit(f"Unknown fire '{fk}'. Available: {list(FIRE_CONFIG.keys())}")
        for model in args.model:
            compare_recovery(fk, model, args.data_dir, args.results_dir, args.force)

    if args.plot:
        for fk in fire_keys:
            plot_recovery_curves(fk, args.model, args.data_dir, args.results_dir)
    
    if args.by_severity:
        for fk in fire_keys:
            for model in args.model:
                compare_recovery_by_severity(fk, model, args.data_dir, args.results_dir)

    logger.info("\nDone.")