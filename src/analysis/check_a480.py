"""
check_a480.py — sanity checks for the a480 outputs: AlphaEarth + NDVI (#20), TESSERA (#21), Clay (#26),
and same-scene S2 NBR/NDVI (s2a, decision 015; checks 1–2 only, like NDVI).

  1. Coverage: every output has exactly the grid's tiles, in grid order; counts
     of empty tiles and of tiles at >= 90% of the expected n_pixels.
  2. n_pixels distribution per product (histogram, all fire-years pooled).
  3. Camp cosine distance 2018 → 2019 per tile for each embedding product,
     mapped over the perimeter: it should look like the burn scar. Also prints
     the median distance for clean burned vs clean control tiles, and a
     scatter of each product's per-tile distances against AlphaEarth's, and a
     one-row Camp panel (MTBS dNBR beside each product's distance) for the
     Clay go/no-go (#26).
  4. Primary-pair cosine distance vs MTBS dNBR per fire and embedding product
     (Pearson and Spearman), on tiles every product covers. "touches perimeter"
     (frac_in_perimeter > 0) mirrors the legacy perimeter-clipped 500 m grid,
     whose r used dnbr_median.

Writes to results/a480_checks/ (gitignored): coverage.csv, n_pixels_hist.png,
{fire}_{product}_cosine_2018_2019.png, camp_fire_cosine_scatter_2018_2019.png,
camp_fire_panel_2018_2019.png, severity_r.csv.

Held-out fires (decision 014, #83): --fire accepts them by name and then runs
checks 1–2 only, over each fire's primary-pair years, into
results/a480_checks/held_out/. Checks 3–4 compute change and r against dNBR,
which are held-out numbers (014 rule 3), so they are skipped; the default
(the five fires) is unchanged.

Stress-test fires (decision 019, #112) are treated the same way: coverage only, into
results/a480_checks/stress/; their metrics come only from #113's run (019). Only the
primary-pair years are checked, so Woolsey's s2_label 2017 file is not covered here.
Mixing groups (five, held-out, stress) in one run is refused.

Usage (from the project root):
    python src/analysis/check_a480.py
    python src/analysis/check_a480.py --staging --fire cameron_peak_fire moose_fire schneider_springs_fire
    python src/analysis/check_a480.py --staging --fire woolsey_fire shovel_creek_fire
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

from scipy import stats

from constants import ALL_FIRES, FIRE_PERIMETERS_DIR, FIRE_YEAR_CONFIG, FIRES, GRID_CRS, INTERIM_DIR, PROCESSED_DIR, fire_group
from constants import CLAY_EXPECTED_PATCHES, CLAY_PRODUCTS, CLAY_QA_COLUMN, TESSERA_EXPECTED_PIXELS, TESSERA_PRODUCTS
from grid import load_grid
from export_a480 import EXTRA_BANDS as EE_EXTRA_BANDS
from export_a480 import PRODUCTS as EE_PRODUCTS
from ingest_a480 import STAGING_DIR
from ingest_a480 import output_path as _output_path

ROOT = PROCESSED_DIR  # set to STAGING_DIR by --staging
CHECK_FIRES = list(FIRES)  # set by --fire


def output_path(product: str, fire_key: str, year: int) -> Path:
    return _output_path(product, fire_key, year, ROOT)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

OUT_DIR = Path("results/a480_checks")
FULL = 0.9  # decision 001 default coverage filter
MTBS_FULL = 0.9 * 256  # decision 007 coverage filter on MTBS pixels

# product → expected n_pixels of a full tile; years checked per product
EXPECTED = {**{p: s["expected_pixels"] for p, s in EE_PRODUCTS.items()},
            **{p: TESSERA_EXPECTED_PIXELS for p in TESSERA_PRODUCTS},
            **{p: CLAY_EXPECTED_PATCHES for p in CLAY_PRODUCTS}}
# Checks 3–4 (cosine maps, r vs dNBR) need an `embedding` column. The index products
# (ndvi; s2a, decision 015) have none, so they get coverage checks only.
EMBEDDINGS = ["alphaearth", *TESSERA_PRODUCTS, *CLAY_PRODUCTS]
YEARS = list(range(2017, 2026))  # TESSERA has 2025; absent files are reported, not errors
# (s2a exists for the primary fire-years only: its other years are present = False)


def fire_years(fire_key: str) -> list[int]:
    """Years checked: YEARS for the five, the primary pair (all_years) for a held-out (014) or stress (019) fire."""
    return YEARS if fire_key in FIRES else list(ALL_FIRES[fire_key]["all_years"])


def product_columns(product: str) -> tuple[list[str], list[str]]:
    """(std columns, QA columns) of a product file, named as ingest_a480.to_contract writes them.

    Embeddings have one list column `embedding_std`; an Earth Engine index product has
    `{band}_std` per band (ndvi: ndvi_std; s2a: nbr_std, ndvi_std). QA: EXTRA_BANDS
    (ndvi_n_obs, clear_frac) or the Clay recipe's column.
    """
    if product in CLAY_PRODUCTS:
        return ["embedding_std"], [CLAY_QA_COLUMN[CLAY_PRODUCTS[product]]]
    if product in EE_PRODUCTS and product != "alphaearth":
        return ([f"{b.lower()}_std" for b in EE_PRODUCTS[product]["bands"]],
                list(EE_EXTRA_BANDS.get(product, {}).values()))
    return ["embedding_std"], []


def coverage() -> pd.DataFrame:
    rows = []
    for fire_key in CHECK_FIRES:
        grid_ids = load_grid(fire_key)["tile_id"].to_numpy()
        for product, expected in EXPECTED.items():
            for year in fire_years(fire_key):
                path = output_path(product, fire_key, year)
                if not path.exists():
                    rows.append({"product": product, "fire": fire_key, "year": year, "present": False})
                    continue
                std_cols, extra = product_columns(product)
                df = pd.read_parquet(path, columns=["tile_id", "n_pixels", *std_cols, *extra])
                n = df["n_pixels"].to_numpy()
                rows.append({
                    "product": product, "fire": fire_key, "year": year, "present": True,
                    "tiles": len(df),
                    "matches_grid": len(df) == len(grid_ids) and bool((df["tile_id"].to_numpy() == grid_ids).all()),
                    "empty": int((n == 0).sum()),
                    # decision 005: null iff n_pixels < 2; a tile counts if any band's std is null
                    "std_null": int(df[std_cols].isna().any(axis=1).sum()),
                    "full": int((n >= FULL * expected).sum()),
                    "full_share": float((n >= FULL * expected).mean()),
                    "n_pixels_p5": float(np.percentile(n, 5)),
                    "n_pixels_median": float(np.median(n)),
                    "n_pixels_p95": float(np.percentile(n, 95)),
                    "n_obs_mean": float(df["ndvi_n_obs"].mean()) if product == "ndvi" else np.nan,
                    **{f"n_obs_{q}": float(df["ndvi_n_obs"].quantile(v)) if product == "ndvi" else np.nan
                       for q, v in (("p5", 0.05), ("median", 0.5), ("p95", 0.95))},
                    "qa_mean": float(df[extra[0]].mean()) if extra else np.nan,  # ndvi_n_obs / s2a clear_frac / Clay QA
                })
    return pd.DataFrame(rows)


def plot_n_pixels(path: Path, products: list[str]) -> None:
    fig, axes = plt.subplots(1, len(products), figsize=(5 * len(products), 3.5), squeeze=False)
    for ax, product in zip(axes[0], products):
        files = [output_path(product, f, y) for f in CHECK_FIRES for y in fire_years(f)]
        n = np.concatenate([pd.read_parquet(p, columns=["n_pixels"])["n_pixels"].to_numpy() for p in files if p.exists()] or [np.array([])])
        exp = EXPECTED[product]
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
    axes[0][0].set_ylabel("tiles (all fires × years)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def tile_cosine(product: str, fire_key: str, pre: int, post: int) -> tuple[np.ndarray, np.ndarray]:
    """Per-tile cosine distance of the mean embeddings (grid order) and min n_pixels of the two years."""
    a = pd.read_parquet(output_path(product, fire_key, pre), columns=["tile_id", "n_pixels", "embedding"])
    b = pd.read_parquet(output_path(product, fire_key, post), columns=["tile_id", "n_pixels", "embedding"])
    if not (a["tile_id"].to_numpy() == b["tile_id"].to_numpy()).all():
        raise ValueError(f"{product} {fire_key}: {pre} and {post} tiles differ")
    ok = a["embedding"].notna().to_numpy() & b["embedding"].notna().to_numpy()
    ea = np.stack(a.loc[ok, "embedding"].to_numpy())
    eb = np.stack(b.loc[ok, "embedding"].to_numpy())
    cos = np.full(len(a), np.nan)
    cos[ok] = 1 - (ea * eb).sum(1) / (np.linalg.norm(ea, axis=1) * np.linalg.norm(eb, axis=1))
    return cos, np.minimum(a["n_pixels"].to_numpy(), b["n_pixels"].to_numpy())


def cosine_map(product: str, fire_key: str, pre: int, post: int, path: Path) -> np.ndarray:
    grid = load_grid(fire_key)
    cos, _ = tile_cosine(product, fire_key, pre, post)
    ok = ~np.isnan(cos)
    grid["cos_dist"] = cos

    burned = grid["frac_in_perimeter"] >= 1 - 1e-9
    control = (grid["frac_in_perimeter"] == 0) & (grid["dist_to_perimeter_m"] >= 480)
    print(f"\n{fire_key} {product} cosine distance {pre}→{post}: "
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
    ax.set_title(f"{fire_key}: {product} change on the a480 grid (outline = MTBS perimeter)", fontsize=9, loc="left")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return cos


def cosine_scatter(fire_key: str, pre: int, post: int, cos: dict[str, np.ndarray], path: Path) -> None:
    """Per-tile cosine distance of each TESSERA product against AlphaEarth."""
    grid = load_grid(fire_key)
    burned = (grid["frac_in_perimeter"] >= 1 - 1e-9).to_numpy()
    control = ((grid["frac_in_perimeter"] == 0) & (grid["dist_to_perimeter_m"] >= 480)).to_numpy()
    others = [p for p in cos if p != "alphaearth"]
    fig, axes = plt.subplots(1, len(others), figsize=(4.5 * len(others), 4.2), squeeze=False)
    for ax, product in zip(axes[0], others):
        x, y = cos["alphaearth"], cos[product]
        ok = ~np.isnan(x) & ~np.isnan(y)
        for mask, colour, label in ((~burned & ~control, "#bbbbbb", "other"), (control, "#3a6ea5", "clean control"),
                                    (burned, "#c0392b", "clean burned")):
            m = ok & mask
            ax.scatter(x[m], y[m], s=2, alpha=0.4, color=colour, label=f"{label} (n={int(m.sum())})", linewidths=0)
        r = stats.pearsonr(x[ok], y[ok])[0]
        ax.set_title(f"{fire_key} {pre}→{post}: Pearson r = {r:.3f}", fontsize=9, loc="left")
        ax.set_xlabel("AlphaEarth cosine distance")
        ax.set_ylabel(f"{product} cosine distance")
        ax.legend(fontsize=7, markerscale=4, frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


PANEL_LABELS = {"alphaearth": "AlphaEarth", "tessera": "TESSERA v1.1", "tessera_v1": "TESSERA v1.0",
                "clay": "Clay (recipe A)", "clay_b": "Clay (recipe B, sensitivity)"}


def camp_panel(fire_key: str, pre: int, post: int, cos: dict[str, np.ndarray], path: Path) -> None:
    """MTBS dNBR beside each product's cosine distance, one map each (the Clay go/no-go figure, #26).

    Tiles a product covers < 90% in either year, or with MTBS n_valid < 231, are grey.
    Each product has its own colour scale (0 to its 99th percentile): distances are
    not comparable across feature spaces, the spatial pattern is.
    """
    grid = load_grid(fire_key)
    sev = grid[["tile_id"]].merge(pd.read_parquet(INTERIM_DIR / "mtbs" / f"{fire_key}_severity_a480.parquet"),
                                  on="tile_id", how="left", validate="1:1")
    labels_ok = sev["n_valid"].fillna(0).to_numpy() >= MTBS_FULL
    perim = gpd.read_file(FIRE_PERIMETERS_DIR / f"{fire_key}_perimeter.geojson").to_crs(GRID_CRS)
    shown = [p for p in ("alphaearth", "tessera", "clay", "clay_b") if p in cos]
    fig, axes = plt.subplots(1, len(shown) + 1, figsize=(3.6 * (len(shown) + 1), 4.2), squeeze=False)
    panels = [("dnbr", "MTBS dNBR (tile mean)", np.where(labels_ok, sev["dnbr_mean"].to_numpy(float), np.nan), "YlOrRd")]
    for p in shown:
        _, n_min = tile_cosine(p, fire_key, pre, post)
        v = np.where(labels_ok & (n_min >= FULL * EXPECTED[p]), cos[p], np.nan)
        panels.append((p, f"{PANEL_LABELS[p]}\ncosine distance {pre}→{post}", v, "Reds"))
    for ax, (key, title, v, cmap) in zip(axes[0], panels):
        g = grid.assign(v=v)
        lo = 0 if key != "dnbr" else np.nanpercentile(v, 1)
        g.plot(column="v", ax=ax, cmap=cmap, vmin=lo, vmax=np.nanpercentile(v, 99), legend=True,
               legend_kwds={"shrink": 0.6}, missing_kwds={"color": "#dddddd"})
        perim.boundary.plot(ax=ax, color="#222", linewidth=0.6)
        ax.set_title(title, fontsize=9, loc="left")
        ax.set_axis_off()
    fig.suptitle(f"{fire_key}: a480 tiles (outline = MTBS perimeter; grey = below the coverage filter; "
                 "own colour scale per panel)", fontsize=9, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def severity_r(products: list[str]) -> pd.DataFrame:
    """Primary-pair cosine distance vs dNBR per fire and product, on one tile set per fire."""
    rows = []
    for fire_key in CHECK_FIRES:
        pre, post = FIRE_YEAR_CONFIG[fire_key]["primary"]
        have = [p for p in products if output_path(p, fire_key, pre).exists() and output_path(p, fire_key, post).exists()]
        sev_path = INTERIM_DIR / "mtbs" / f"{fire_key}_severity_a480.parquet"
        if not have or not sev_path.exists():
            continue
        grid = load_grid(fire_key)
        sev = pd.read_parquet(sev_path)
        if not (sev["tile_id"].to_numpy() == grid["tile_id"].to_numpy()).all():
            sev = grid[["tile_id"]].merge(sev, on="tile_id", how="left", validate="1:1")
        common = (sev["n_valid"].fillna(0).to_numpy() >= MTBS_FULL)
        cos = {}
        for p in have:
            cos[p], n_min = tile_cosine(p, fire_key, pre, post)
            common &= (n_min >= FULL * EXPECTED[p]) & ~np.isnan(cos[p])
        subsets = {"touches perimeter": grid["frac_in_perimeter"].to_numpy() > 0,
                   "ring": np.ones(len(grid), bool)}
        for subset, sel in subsets.items():
            m = common & sel
            for p in have:
                for target in ("dnbr_median", "dnbr_mean"):
                    y = sev[target].to_numpy(dtype=float)
                    rows.append({
                        "fire": fire_key, "pair": f"{pre}→{post}", "subset": subset, "product": p, "target": target,
                        "n": int(m.sum()),
                        "pearson_r": stats.pearsonr(cos[p][m], y[m])[0],
                        "spearman_r": stats.spearmanr(cos[p][m], y[m])[0],
                    })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sanity checks for the a480 outputs (AlphaEarth, NDVI, TESSERA).")
    parser.add_argument("--out-dir", type=Path, default=None,
                        help=f"Default {OUT_DIR}, or {OUT_DIR}/held_out or {OUT_DIR}/stress for those fires.")
    parser.add_argument("--staging", action="store_true", help=f"Check the staged run in {STAGING_DIR}.")
    parser.add_argument("--fire", nargs="+", choices=list(ALL_FIRES), default=list(FIRES),
                        help="Fires to check (default: the five). Held-out and stress fires get coverage checks only.")
    args = parser.parse_args()
    global ROOT, CHECK_FIRES
    CHECK_FIRES = args.fire
    groups = {fire_group(f) for f in CHECK_FIRES}
    if len(groups) > 1:
        raise SystemExit(f"Check one group at a time (five, held_out, stress); got {sorted(groups)}")
    group = groups.pop()
    held_out = [f for f in CHECK_FIRES if f not in FIRES]
    if args.out_dir is None:
        args.out_dir = OUT_DIR if group == "five" else OUT_DIR / group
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
        plot_n_pixels(args.out_dir / "n_pixels_hist.png", list(present["product"].unique()))

    if held_out:  # 014 rule 3 (held-out) / 019's gate (stress): no change or r vs dNBR here
        rule = "014" if group == "held_out" else "019"
        print(f"\n{group} fire(s) {held_out}: coverage only; cosine maps and r vs dNBR skipped ({rule}).")
        logger.info(f"Wrote {args.out_dir}/")
        return

    pre, post = 2018, 2019
    cos = {}
    for product in EMBEDDINGS:
        if output_path(product, "camp_fire", pre).exists() and output_path(product, "camp_fire", post).exists():
            cos[product] = cosine_map(product, "camp_fire", pre, post,
                                      args.out_dir / f"camp_fire_{product}_cosine_{pre}_{post}.png")
    if "alphaearth" in cos and len(cos) > 1:
        cosine_scatter("camp_fire", pre, post, cos, args.out_dir / f"camp_fire_cosine_scatter_{pre}_{post}.png")
    if cos:
        camp_panel("camp_fire", pre, post, cos, args.out_dir / f"camp_fire_panel_{pre}_{post}.png")

    r = severity_r(EMBEDDINGS)
    if len(r):
        r.to_csv(args.out_dir / "severity_r.csv", index=False)
        print("\nPrimary-pair cosine distance vs dNBR, Pearson r (tiles every listed product covers ≥ 90%, MTBS ≥ 90%):")
        print(r.pivot_table(index=["subset", "target", "fire", "pair"], columns="product",
                            values="pearson_r").round(3).to_string())
        print("\nn tiles:")
        print(r.pivot_table(index=["subset", "fire"], columns="product", values="n", aggfunc="first").to_string())
    logger.info(f"Wrote {args.out_dir}/")


if __name__ == "__main__":
    main()
