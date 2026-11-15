"""
check_a480.py — sanity checks for the a480 AlphaEarth + NDVI outputs (#20).

  1. Coverage: every output has exactly the grid's tiles, in grid order; counts
     of empty tiles and of tiles at >= 90% of the expected n_pixels.
  2. n_pixels distribution per product (histogram, all fire-years pooled).
  3. AlphaEarth Camp cosine distance 2018 → 2019 per tile, mapped over the
     perimeter: it should look like the burn scar. Also prints the median
     distance for clean burned vs clean control tiles.

Writes to results/a480_checks/ (gitignored): coverage.csv, n_pixels_hist.png,
camp_fire_cosine_2018_2019.png.

Usage (from the project root):
    python src/analysis/check_a480.py
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))

from constants import FIRE_PERIMETERS_DIR, FIRES, GRID_CRS
from grid import load_grid
from export_a480 import PRODUCTS, YEARS
from constants import PROCESSED_DIR
from ingest_a480 import STAGING_DIR
from ingest_a480 import output_path as _output_path

ROOT = PROCESSED_DIR  # set to STAGING_DIR by --staging


def output_path(product: str, fire_key: str, year: int) -> Path:
    return _output_path(product, fire_key, year, ROOT)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

OUT_DIR = Path("results/a480_checks")
FULL = 0.9  # decision 001 default coverage filter


def coverage() -> pd.DataFrame:
    rows = []
    for fire_key in FIRES:
        grid_ids = load_grid(fire_key)["tile_id"].to_numpy()
        for product, spec in PRODUCTS.items():
            for year in YEARS:
                path = output_path(product, fire_key, year)
                if not path.exists():
                    rows.append({"product": product, "fire": fire_key, "year": year, "present": False})
                    continue
                std_col = "embedding_std" if product == "alphaearth" else "ndvi_std"
                extra = ["ndvi_n_obs"] if product == "ndvi" else []
                df = pd.read_parquet(path, columns=["tile_id", "n_pixels", std_col, *extra])
                n = df["n_pixels"].to_numpy()
                rows.append({
                    "product": product, "fire": fire_key, "year": year, "present": True,
                    "tiles": len(df),
                    "matches_grid": len(df) == len(grid_ids) and bool((df["tile_id"].to_numpy() == grid_ids).all()),
                    "empty": int((n == 0).sum()),
                    "std_null": int(df[std_col].isna().sum()),  # decision 005: null iff n_pixels < 2
                    "full": int((n >= FULL * spec["expected_pixels"]).sum()),
                    "full_share": float((n >= FULL * spec["expected_pixels"]).mean()),
                    "n_pixels_p5": float(np.percentile(n, 5)),
                    "n_pixels_median": float(np.median(n)),
                    "n_pixels_p95": float(np.percentile(n, 95)),
                    "n_obs_mean": float(df["ndvi_n_obs"].mean()) if extra else np.nan,
                })
    return pd.DataFrame(rows)


def plot_n_pixels(path: Path) -> None:
    fig, axes = plt.subplots(1, len(PRODUCTS), figsize=(10, 3.5))
    for ax, (product, spec) in zip(axes, PRODUCTS.items()):
        files = [output_path(product, f, y) for f in FIRES for y in YEARS]
        n = np.concatenate([pd.read_parquet(p, columns=["n_pixels"])["n_pixels"].to_numpy() for p in files if p.exists()] or [np.array([])])
        exp = spec["expected_pixels"]
        pos = n[n > 0]
        if len(pos):
            ax.hist(pos, bins=np.arange(pos.min(), pos.max() + 2) - 0.5, color="#3a6ea5")  # one bin per count
        ax.axvline(exp, color="#222", linewidth=1)
        ax.axvline(FULL * exp, color="#222", linewidth=1, linestyle="--")
        low = int((pos < FULL * exp).sum())
        ax.set_title(f"{product}: n_pixels per tile (expected {exp}; dashed = 90%)\n"
                     f"{int((n == 0).sum()):,} empty tiles not shown; {low:,} tiles below 90%; "
                     f"min {int(pos.min()) if len(pos) else 0}", fontsize=9, loc="left")
        ax.set_xlabel("n_pixels")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("tiles (all fires × years)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def cosine_map(fire_key: str, pre: int, post: int, path: Path) -> None:
    a = pd.read_parquet(output_path("alphaearth", fire_key, pre))
    b = pd.read_parquet(output_path("alphaearth", fire_key, post))
    grid = load_grid(fire_key)
    ok = a["embedding"].notna().to_numpy() & b["embedding"].notna().to_numpy()
    ea = np.stack(a.loc[ok, "embedding"].to_numpy())
    eb = np.stack(b.loc[ok, "embedding"].to_numpy())
    cos = np.full(len(grid), np.nan)
    cos[ok] = 1 - (ea * eb).sum(1) / (np.linalg.norm(ea, axis=1) * np.linalg.norm(eb, axis=1))
    grid["cos_dist"] = cos

    burned = grid["frac_in_perimeter"] >= 1 - 1e-9
    control = (grid["frac_in_perimeter"] == 0) & (grid["dist_to_perimeter_m"] >= 480)
    print(f"\n{fire_key} AlphaEarth cosine distance {pre}→{post}: "
          f"median clean burned {np.nanmedian(cos[burned]):.4f} (n={int(burned.sum())}), "
          f"clean control {np.nanmedian(cos[control]):.4f} (n={int(control.sum())}), "
          f"{int((~ok).sum())} tiles without both years")

    perim = gpd.read_file(FIRE_PERIMETERS_DIR / f"{fire_key}_perimeter.geojson").to_crs(GRID_CRS)
    fig, ax = plt.subplots(figsize=(7, 7))
    vmax = np.nanpercentile(cos, 99)
    grid.plot(column="cos_dist", ax=ax, cmap="Reds", vmin=0, vmax=vmax, legend=True,
              legend_kwds={"label": f"cosine distance {pre}→{post}", "shrink": 0.6},
              missing_kwds={"color": "#dddddd"})
    perim.boundary.plot(ax=ax, color="#222", linewidth=0.8)
    ax.set_title(f"{fire_key}: AlphaEarth change on the a480 grid (outline = MTBS perimeter)", fontsize=9, loc="left")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sanity checks for the a480 AlphaEarth + NDVI outputs.")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--staging", action="store_true", help=f"Check the staged run in {STAGING_DIR}.")
    args = parser.parse_args()
    global ROOT
    if args.staging:
        ROOT = STAGING_DIR
        args.out_dir = args.out_dir / "staging"
    print(f"Checking {ROOT}")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    cov = coverage()
    cov.to_csv(args.out_dir / "coverage.csv", index=False)
    present = cov[cov["present"]]
    print(f"\n{len(present)}/{len(cov)} product × fire × year files present; "
          f"all match the grid: {bool(present['matches_grid'].all()) if len(present) else 'n/a'}")
    if len(present):
        print("\nShare of tiles ≥ 90% full (mean over years):")
        print(present.pivot_table(index="fire", columns="product", values="full_share").round(3).to_string())
        print(f"\nTiles with null std (sum): {int(present['std_null'].sum())}")
        ndvi = present[present["product"] == "ndvi"]
        if len(ndvi):
            print("\nNDVI clear observations per pixel, Jun–Sep (Landsat 9 from 2022):")
            print(ndvi.pivot_table(index="fire", columns="year", values="n_obs_mean").round(1).to_string())
        print("\nEmpty tiles (sum over years):")
        print(present.pivot_table(index="fire", columns="product", values="empty", aggfunc="sum").to_string())
        plot_n_pixels(args.out_dir / "n_pixels_hist.png")

    pre, post = 2018, 2019
    if output_path("alphaearth", "camp_fire", pre).exists() and output_path("alphaearth", "camp_fire", post).exists():
        cosine_map("camp_fire", pre, post, args.out_dir / f"camp_fire_cosine_{pre}_{post}.png")
    logger.info(f"Wrote {args.out_dir}/")


if __name__ == "__main__":
    main()
