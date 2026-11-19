"""
visualize.py — Step 4 of the RQ1 analysis pipeline.

LEGACY (500 m grids). Superseded on the canonical a480 grid by
src/analysis/severity_a480.py (#29, decision 009). Kept unchanged so the old
numbers in results/severity_a480/old_vs_new.md can be reproduced.

Figures produced:
  1. Scatter plots: cosine distance vs dNBR per fire, both models overlaid
  2. Correlation bar chart: Pearson r across fires, grouped by model
  3. Severity class boxplots: cosine distance distribution by dnbr6 class
  4. Sensitivity heatmap: correlation stability across year pairs

Reads from:
  - results/{fire_key}_{model}_correlation.json
  - data/interim/{model}/{fire_key}_merged.parquet
  - data/interim/{model}/{fire_key}_cosine_sens_*.parquet (for sensitivity)
  - data/interim/mtbs/{fire_key}_severity.parquet (for sensitivity merge)

Outputs to:
  - results/figures/

Usage:
  python -m src.analysis.visualize --data-dir data --results-dir results
  python -m src.analysis.visualize --only scatter bar  # specific figures
"""

import argparse
import json
import logging
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
import pandas as pd
from scipy import stats

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
FIRE_KEYS = [
    "camp_fire",
    "creek_fire",
    "dixie_fire",
    "marshall_fire",
    "hermits_peak_fire",
]

FIRE_LABELS = {
    "camp_fire": "Camp",
    "creek_fire": "Creek",
    "dixie_fire": "Dixie",
    "marshall_fire": "Marshall",
    "hermits_peak_fire": "Hermits Peak",
}

MODELS = ["alphaearth", "tessera"]

MODEL_COLORS = {
    "alphaearth": "#2563EB",   # blue
    "tessera": "#DC2626",      # red
}

MODEL_LABELS = {
    "alphaearth": "AlphaEarth",
    "tessera": "TESSERA",
}

SEVERITY_CLASS_ORDER = [
    "Unburned to Low",
    "Low",
    "Moderate",
    "High",
]

SEVERITY_CLASS_COLORS = {
    "Unburned to Low": "#4ADE80",
    "Low": "#FACC15",
    "Moderate": "#FB923C",
    "High": "#EF4444",
    "Increased Greenness": "#22D3EE",
    "Non-Processing Area": "#9CA3AF",
}

# Sensitivity year pairs (must match cosine_distance.py)
FIRE_SENSITIVITY = {
    "camp_fire": {
        "primary": (2018, 2019),
        "sensitivity": [(2017, 2019), (2017, 2018), (2018, 2020)],
    },
    "creek_fire": {
        "primary": (2019, 2021),
        "sensitivity": [(2019, 2022), (2020, 2021)],
    },
    "dixie_fire": {
        "primary": (2020, 2022),
        "sensitivity": [(2019, 2022), (2020, 2023)],
    },
    "marshall_fire": {
        "primary": (2020, 2022),
        "sensitivity": [(2021, 2022), (2020, 2023)],
    },
    "hermits_peak_fire": {
        "primary": (2021, 2023),
        "sensitivity": [(2020, 2023), (2021, 2024)],
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_result_json(results_dir: Path, fire_key: str, model: str) -> dict | None:
    path = results_dir / f"{fire_key}_{model}_correlation.json"
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


def load_merged_parquet(data_dir: Path, fire_key: str, model: str) -> pd.DataFrame | None:
    path = data_dir / "interim" / model / f"{fire_key}_merged.parquet"
    if not path.exists():
        return None
    return pd.read_parquet(path)


def setup_figure_dir(results_dir: Path) -> Path:
    fig_dir = results_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    return fig_dir


# ---------------------------------------------------------------------------
# Figure 1: Scatter plots — cosine distance vs dNBR
# ---------------------------------------------------------------------------
def plot_scatter(data_dir: Path, results_dir: Path, fig_dir: Path) -> None:
    """
    One panel per fire, both models overlaid as semi-transparent points
    with regression lines.
    """
    logger.info("Generating scatter plots...")

    n_fires = len(FIRE_KEYS)
    fig, axes = plt.subplots(1, n_fires, figsize=(4 * n_fires, 4), squeeze=False)
    axes = axes[0]

    for i, fire_key in enumerate(FIRE_KEYS):
        ax = axes[i]
        ax.set_title(FIRE_LABELS[fire_key], fontsize=13, fontweight="bold")

        for model in MODELS:
            df = load_merged_parquet(data_dir, fire_key, model)
            if df is None:
                continue

            mask = df["cos_dist"].notna() & df["dnbr_median"].notna()
            x = df.loc[mask, "dnbr_median"].values
            y = df.loc[mask, "cos_dist"].values

            # Subsample for readability if > 5000 tiles
            if len(x) > 5000:
                idx = np.random.RandomState(42).choice(len(x), 5000, replace=False)
                x_plot, y_plot = x[idx], y[idx]
            else:
                x_plot, y_plot = x, y

            color = MODEL_COLORS[model]
            label = MODEL_LABELS[model]

            ax.scatter(
                x_plot, y_plot,
                alpha=0.15, s=6, color=color, edgecolors="none",
                rasterized=True,
            )

            # Regression line (on full data)
            slope, intercept = np.polyfit(x, y, 1)
            x_line = np.linspace(x.min(), x.max(), 100)
            ax.plot(x_line, slope * x_line + intercept,
                    color=color, linewidth=2, label=label)

            # Annotate r
            r, _ = stats.pearsonr(x, y)
            # Position annotation based on model
            y_pos = 0.92 if model == "alphaearth" else 0.82
            ax.text(
                0.05, y_pos, f"{label}: r={r:.2f}",
                transform=ax.transAxes, fontsize=9,
                color=color, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.8),
            )

        ax.set_xlabel("dNBR (MTBS)", fontsize=10)
        if i == 0:
            ax.set_ylabel("Cosine Distance", fontsize=10)
        ax.tick_params(labelsize=9)

    fig.suptitle(
        "Embedding Cosine Distance vs. MTBS Burn Severity (dNBR)",
        fontsize=14, fontweight="bold", y=1.02,
    )
    plt.tight_layout()

    out_path = fig_dir / "scatter_cos_dist_vs_dnbr.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    logger.info(f"  Saved → {out_path}")


# ---------------------------------------------------------------------------
# Figure 2: Correlation bar chart
# ---------------------------------------------------------------------------
def plot_correlation_bars(results_dir: Path, fig_dir: Path) -> None:
    """
    Grouped bar chart: Pearson r across fires, one bar per model.
    """
    logger.info("Generating correlation bar chart...")

    fire_labels = []
    ae_vals = []
    te_vals = []

    for fire_key in FIRE_KEYS:
        fire_labels.append(FIRE_LABELS[fire_key])
        for model, val_list in [("alphaearth", ae_vals), ("tessera", te_vals)]:
            r = load_result_json(results_dir, fire_key, model)
            if r is not None:
                corr = r.get("correlations", {}).get("cos_dist_vs_dnbr", {})
                val_list.append(corr.get("pearson_r", 0) or 0)
            else:
                val_list.append(0)

    x = np.arange(len(fire_labels))
    width = 0.35

    fig, ax = plt.subplots(figsize=(10, 5))
    bars_ae = ax.bar(
        x - width / 2, ae_vals, width,
        label=MODEL_LABELS["alphaearth"], color=MODEL_COLORS["alphaearth"],
        edgecolor="white", linewidth=0.5,
    )
    bars_te = ax.bar(
        x + width / 2, te_vals, width,
        label=MODEL_LABELS["tessera"], color=MODEL_COLORS["tessera"],
        edgecolor="white", linewidth=0.5,
    )

    # Value labels on bars
    for bars in [bars_ae, bars_te]:
        for bar in bars:
            height = bar.get_height()
            if height > 0:
                ax.text(
                    bar.get_x() + bar.get_width() / 2, height + 0.01,
                    f"{height:.2f}", ha="center", va="bottom", fontsize=9,
                    fontweight="bold",
                )

    ax.set_ylabel("Pearson r (cos_dist vs dNBR)", fontsize=11)
    ax.set_xticks(x)
    ax.set_xticklabels(fire_labels, fontsize=11)
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_locator(ticker.MultipleLocator(0.2))
    ax.yaxis.set_minor_locator(ticker.MultipleLocator(0.1))
    ax.axhline(y=0.7, color="gray", linestyle="--", linewidth=0.8, alpha=0.5)
    ax.legend(fontsize=11, loc="upper right")
    ax.set_title(
        "Correlation: Embedding Cosine Distance vs. MTBS Burn Severity",
        fontsize=13, fontweight="bold",
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()
    out_path = fig_dir / "correlation_bar_chart.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    logger.info(f"  Saved → {out_path}")


# ---------------------------------------------------------------------------
# Figure 3: Severity class boxplots
# ---------------------------------------------------------------------------
def plot_severity_boxplots(data_dir: Path, results_dir: Path, fig_dir: Path) -> None:
    """
    For each fire, boxplot of cosine distance by severity class.
    One row per model, one column per fire.
    """
    logger.info("Generating severity class boxplots...")

    n_fires = len(FIRE_KEYS)
    fig, axes = plt.subplots(2, n_fires, figsize=(4 * n_fires, 8), squeeze=False)

    for row, model in enumerate(MODELS):
        for col, fire_key in enumerate(FIRE_KEYS):
            ax = axes[row][col]
            df = load_merged_parquet(data_dir, fire_key, model)

            if df is None or "dnbr6_class_name" not in df.columns:
                ax.text(0.5, 0.5, "No data", ha="center", va="center",
                        transform=ax.transAxes)
                continue

            # Filter to main severity classes
            mask = df["dnbr6_class_name"].isin(SEVERITY_CLASS_ORDER) & df["cos_dist"].notna()
            subset = df[mask].copy()

            if len(subset) == 0:
                ax.text(0.5, 0.5, "No data", ha="center", va="center",
                        transform=ax.transAxes)
                continue

            # Order classes
            subset["dnbr6_class_name"] = pd.Categorical(
                subset["dnbr6_class_name"],
                categories=SEVERITY_CLASS_ORDER,
                ordered=True,
            )

            # Build boxplot data
            box_data = []
            box_labels = []
            box_colors = []
            for cls in SEVERITY_CLASS_ORDER:
                vals = subset.loc[subset["dnbr6_class_name"] == cls, "cos_dist"].values
                if len(vals) > 0:
                    box_data.append(vals)
                    box_labels.append(cls.replace(" to ", "\nto "))
                    box_colors.append(SEVERITY_CLASS_COLORS[cls])

            if box_data:
                bp = ax.boxplot(
                    box_data, labels=box_labels, patch_artist=True,
                    widths=0.6, showfliers=False,
                    medianprops=dict(color="black", linewidth=1.5),
                )
                for patch, color in zip(bp["boxes"], box_colors):
                    patch.set_facecolor(color)
                    patch.set_alpha(0.7)

            if row == 0:
                ax.set_title(FIRE_LABELS[fire_key], fontsize=12, fontweight="bold")
            if col == 0:
                ax.set_ylabel(f"{MODEL_LABELS[model]}\nCosine Distance", fontsize=10)
            ax.tick_params(axis="x", labelsize=8, rotation=15)
            ax.tick_params(axis="y", labelsize=9)

    fig.suptitle(
        "Cosine Distance by Burn Severity Class",
        fontsize=14, fontweight="bold", y=1.01,
    )
    plt.tight_layout()

    out_path = fig_dir / "severity_class_boxplots.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    logger.info(f"  Saved → {out_path}")


# ---------------------------------------------------------------------------
# Figure 4: Sensitivity heatmap
# ---------------------------------------------------------------------------
def plot_sensitivity_heatmap(
    data_dir: Path, results_dir: Path, fig_dir: Path
) -> None:
    """
    For each fire × model, show Pearson r for primary + sensitivity year pairs.
    """
    logger.info("Generating sensitivity heatmap...")

    fig, axes = plt.subplots(1, 2, figsize=(14, 6), squeeze=False)
    axes = axes[0]

    for model_idx, model in enumerate(MODELS):
        ax = axes[model_idx]
        ax.set_title(MODEL_LABELS[model], fontsize=13, fontweight="bold")

        fire_labels = []
        pair_labels_set = set()
        data_rows = {}

        for fire_key in FIRE_KEYS:
            config = FIRE_SENSITIVITY[fire_key]
            fire_label = FIRE_LABELS[fire_key]
            fire_labels.append(fire_label)
            data_rows[fire_label] = {}

            # Primary pair
            pre, post = config["primary"]
            pair_label = f"{pre}→{post}"
            pair_labels_set.add(pair_label)

            result = load_result_json(results_dir, fire_key, model)
            if result:
                corr = result.get("correlations", {}).get("cos_dist_vs_dnbr", {})
                data_rows[fire_label][pair_label] = corr.get("pearson_r")
            else:
                data_rows[fire_label][pair_label] = None

            # Sensitivity pairs — need to compute correlation on the fly
            sev_path = data_dir / "interim" / "mtbs" / f"{fire_key}_severity.parquet"
            if not sev_path.exists():
                continue
            df_sev = pd.read_parquet(sev_path)

            for s_pre, s_post in config["sensitivity"]:
                pair_label = f"{s_pre}→{s_post}"
                pair_labels_set.add(pair_label)

                sens_path = (data_dir / "interim" / model /
                             f"{fire_key}_cosine_sens_{s_pre}_{s_post}.parquet")
                if not sens_path.exists():
                    data_rows[fire_label][pair_label] = None
                    continue

                df_cos = pd.read_parquet(sens_path)
                merged = df_cos.merge(df_sev, on="tile_id", how="inner",
                                      suffixes=("", "_sev"))
                mask = merged["cos_dist"].notna() & merged["dnbr_median"].notna()
                if mask.sum() < 3:
                    data_rows[fire_label][pair_label] = None
                    continue

                r, _ = stats.pearsonr(
                    merged.loc[mask, "cos_dist"],
                    merged.loc[mask, "dnbr_median"],
                )
                data_rows[fire_label][pair_label] = round(r, 4)

        # Build matrix — each fire gets its own set of year pairs
        # Display as a text-annotated grid
        max_pairs = max(len(v) for v in data_rows.values()) if data_rows else 0

        y_positions = []
        for fire_idx, fire_label in enumerate(fire_labels):
            pairs = data_rows[fire_label]
            y = len(fire_labels) - 1 - fire_idx
            y_positions.append(y)

            for pair_idx, (pair_label, r_val) in enumerate(sorted(pairs.items())):
                color = "white"
                text_color = "black"
                if r_val is not None:
                    # Color by correlation strength
                    if r_val >= 0.7:
                        color = "#22C55E"
                        text_color = "white"
                    elif r_val >= 0.5:
                        color = "#86EFAC"
                    elif r_val >= 0.3:
                        color = "#FDE68A"
                    else:
                        color = "#FECACA"

                    rect = plt.Rectangle(
                        (pair_idx - 0.4, y - 0.4), 0.8, 0.8,
                        facecolor=color, edgecolor="white", linewidth=1.5,
                    )
                    ax.add_patch(rect)
                    ax.text(
                        pair_idx, y, f"{r_val:.2f}",
                        ha="center", va="center", fontsize=10,
                        fontweight="bold", color=text_color,
                    )
                    ax.text(
                        pair_idx, y - 0.32, pair_label,
                        ha="center", va="center", fontsize=7,
                        color=text_color, alpha=0.8,
                    )

        ax.set_yticks(y_positions)
        ax.set_yticklabels(fire_labels, fontsize=11)
        ax.set_xlim(-0.6, max_pairs - 0.4)
        ax.set_ylim(-0.6, len(fire_labels) - 0.4)
        ax.set_xticks([])
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["bottom"].set_visible(False)
        ax.set_xlabel("Year pairs (primary + sensitivity)", fontsize=10)

    fig.suptitle(
        "Correlation Stability Across Year Pairs (Pearson r: cos_dist vs dNBR)",
        fontsize=13, fontweight="bold", y=1.02,
    )
    plt.tight_layout()

    out_path = fig_dir / "sensitivity_heatmap.png"
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    logger.info(f"  Saved → {out_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
FIGURE_FUNCS = {
    "scatter": plot_scatter,
    "bar": plot_correlation_bars,
    "boxplot": plot_severity_boxplots,
    "heatmap": plot_sensitivity_heatmap,
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate RQ1 visualizations from correlation results."
    )
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"),
        help="Root data directory (default: data)",
    )
    parser.add_argument(
        "--results-dir", type=Path, default=Path("results"),
        help="Results directory with JSON files (default: results)",
    )
    parser.add_argument(
        "--only", type=str, nargs="+", default=None,
        choices=list(FIGURE_FUNCS.keys()),
        help="Generate only specific figures.",
    )
    parser.add_argument(
        "--dpi", type=int, default=200,
        help="Figure DPI (default: 200)",
    )
    args = parser.parse_args()

    fig_dir = setup_figure_dir(args.results_dir)

    figures_to_run = args.only or list(FIGURE_FUNCS.keys())

    for fig_name in figures_to_run:
        func = FIGURE_FUNCS[fig_name]
        # Different functions need different args
        if fig_name in ("scatter", "boxplot", "heatmap"):
            func(args.data_dir, args.results_dir, fig_dir)
        elif fig_name == "bar":
            func(args.results_dir, fig_dir)

    logger.info(f"\nAll figures saved to {fig_dir}")