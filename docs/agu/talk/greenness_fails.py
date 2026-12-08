"""Appendix figures, "where greenness fails" (#35): the grass fires on a map, and Marshall tile by tile.

Run from the repo root:
    poetry run python docs/agu/talk/greenness_fails.py <cb_2018_us_state_20m.shp>

1. img/greenness_fails_map.png: the ten fires, grass and shrub fires highlighted with their extent AUC
   (Landsat ΔNDVI vs the embeddings; numbers from results/poster_table, decisions 013 and 019).
2. img/marshall_tiles.png: Marshall's burned and control tiles (013's extent groups, 015's reduced set as in #133),
   coloured by each score's percentile rank. AUC is a ranking measure, so dark burned tiles and light controls
   = a good score. Reads extent_a480's tile table (#133's --reference code) and checks the AUCs against
   results/extent_a480_s2a_{landsat,nbr}/auc.csv. Marshall is a study fire; no held-out or stress data is read.
"""
import os
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.lines import Line2D
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, os.environ.get("GEO_SRC", str(ROOT / "src")))
sys.path.insert(0, os.path.join(os.environ.get("GEO_SRC", str(ROOT / "src")), "analysis"))
HERE = Path(__file__).resolve().parent
PERIM = ROOT / "data/raw/fire_perimeters"
FOREST, GRASS = "#2F6A20", "#C98E0C"
INK, INK2, LAND, EDGE, NOSET = "#1E3E49", "#4A626B", "#EEF3F5", "#B9C6CC", "#E4EAED"
WEST = {"WA", "OR", "CA", "NV", "ID", "MT", "WY", "UT", "AZ", "CO", "NM"}
FOREST_FIRES = ["camp_fire", "creek_fire", "dixie_fire", "hermits_peak_fire", "cameron_peak_fire", "moose_fire",
                "schneider_springs_fire"]
# grass fires: label, extent AUC line (ΔNDVI; embeddings range), label offset in km east, north
GRASS_FIRES = {
    "marshall_fire": ("Marshall, CO (Dec 2021)", "ΔNDVI 0.58 · embeddings 0.77–0.87", 60, -170),
    "shovel_creek_fire": ("Shovel Creek, ID (Jul 2021)", "ΔNDVI 0.60 · embeddings 0.77–0.81", 40, 130),
    "woolsey_fire": ("Woolsey, CA (Nov 2018)", "ΔNDVI 0.91 · embeddings 0.80–0.97", 40, -190),
}


def fonts() -> None:
    for f in Path.home().glob("Library/Fonts/Montserrat-*.ttf"):
        font_manager.fontManager.addfont(str(f))
    plt.rcParams.update({"font.family": "Montserrat", "text.color": INK})


def fire_map(states_shp: str, out: Path) -> None:
    states = gpd.read_file(states_shp).to_crs(5070)
    fig, ax = plt.subplots(figsize=(6.2, 7.0), facecolor="white")
    states[states["STUSPS"].isin(WEST)].plot(ax=ax, color=LAND, edgecolor=EDGE, linewidth=0.8)
    for key in FOREST_FIRES:
        g = gpd.read_file(PERIM / f"{key}_perimeter.geojson").to_crs(5070)
        g.plot(ax=ax, color="#A9B6BB", edgecolor="#A9B6BB", linewidth=0.4)
        c = g.geometry.union_all().centroid
        ax.plot(c.x, c.y, marker="o", ms=4, mfc="#A9B6BB", mec="white", mew=0.6, zorder=4)
    for key, (label, auc, dx, dy) in GRASS_FIRES.items():
        g = gpd.read_file(PERIM / f"{key}_perimeter.geojson").to_crs(5070)
        g.plot(ax=ax, color=GRASS, edgecolor=GRASS, linewidth=0.6)
        c = g.geometry.union_all().centroid
        ax.plot(c.x, c.y, marker="s", ms=7, mfc=GRASS, mec="white", mew=0.9, zorder=5)
        ax.annotate(f"{label}\n{auc}", (c.x, c.y), (c.x + dx * 1000, c.y + dy * 1000), fontsize=9.5, color=INK,
                    ha="left", va="center", fontweight="semibold", linespacing=1.4, zorder=6,
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.7, shrinkA=0, shrinkB=5))
    ax.set_axis_off()
    ax.set_aspect("equal")
    handles = [Line2D([], [], marker="s", ls="", mfc=GRASS, mec="white", ms=9, label="Grass and shrub fire"),
               Line2D([], [], marker="o", ls="", mfc="#A9B6BB", mec="white", ms=7, label="Forest fire (greenness works)")]
    ax.legend(handles=handles, loc="lower left", frameon=False, fontsize=9.5, labelcolor=INK)
    fig.savefig(out, dpi=250, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print(f"wrote {out}")


def marshall_tiles(out: Path) -> None:
    import extent_a480 as ext
    from grid import load_grid

    fire = "marshall_fire"
    ext.use_reference("s2a_nbr")                 # 015's reduced set + s2a columns, as in #133's runs
    df = ext.load_tiles(fire)
    shared = ext.shared_set(df)
    pos, neg = ext.test_masks(df, "burned")
    keep = shared & (pos | neg)
    y = pos[keep].astype(int)
    panels = [("ndvi", "Landsat ΔNDVI loss", "June–September median"),
              ("s2a_nbr", "Sentinel-2 ΔNBR loss", "one July scene per year, with SWIR"),
              ("alphaearth", "AlphaEarth change", "cosine distance, annual")]
    want = {}
    for folder in ("results/extent_a480_s2a_landsat", "results/extent_a480_s2a_nbr"):
        a = pd.read_csv(ROOT / folder / "auc.csv")
        a = a[(a["fire"] == fire) & (a["test"] == "burned") & (a["tile_set"] == "shared")]
        want.update(dict(zip(a["product"], a["auc"])))
    grid = load_grid(fire).set_index("tile_id").loc[df["tile_id"]].reset_index()
    perim = gpd.read_file(PERIM / f"{fire}_perimeter.geojson").to_crs(grid.crs)
    fig, axes = plt.subplots(1, 4, figsize=(13.0, 3.9), facecolor="white")
    # panel 0: the label
    ax = axes[0]
    grid[~keep].plot(ax=ax, color=NOSET, edgecolor="white", linewidth=0.3)
    grid[keep & neg].plot(ax=ax, color="#CFE3EC", edgecolor="white", linewidth=0.3)
    grid[keep & pos].plot(ax=ax, color=GRASS, edgecolor="white", linewidth=0.3)
    ax.set_title(f"MTBS label: {int(y.sum())} burned (gold),\n{int((1 - y).sum())} unburned controls (blue)", fontsize=10.5, loc="left")
    for ax, (p, title, sub) in zip(axes[1:], panels):
        s = df[f"cos_{p}"].to_numpy(float)
        auc = roc_auc_score(y, s[keep])
        if abs(auc - want[p]) > 1e-6:
            raise SystemExit(f"{p}: AUC {auc:.4f} does not reproduce {want[p]:.4f} (#133)")
        rank = pd.Series(s[keep]).rank(pct=True).to_numpy()
        g = grid[keep].assign(rank=rank)
        grid[~keep].plot(ax=ax, color=NOSET, edgecolor="white", linewidth=0.3)
        g.plot(ax=ax, column="rank", cmap="Oranges", vmin=0, vmax=1, edgecolor="white", linewidth=0.3)
        ax.set_title(f"{title}: AUC {auc:.2f}\n{sub}", fontsize=10.5, loc="left")
    for ax in axes:
        perim.boundary.plot(ax=ax, color=INK, linewidth=1.0)
        ax.set_axis_off()
        ax.set_aspect("equal")
    sm = plt.cm.ScalarMappable(cmap="Oranges", norm=plt.Normalize(0, 1))
    cb = fig.colorbar(sm, ax=axes[1:].tolist(), orientation="horizontal", fraction=0.05, pad=0.04, aspect=50)
    cb.set_ticks([0, 0.5, 1])
    cb.set_ticklabels(["least change", "rank among these tiles", "most change"])
    cb.ax.tick_params(labelsize=9, colors=INK2, length=0)
    cb.outline.set_visible(False)
    fig.savefig(out, dpi=250, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print(f"wrote {out}  (AUCs reproduce #133: " + ", ".join(f"{p} {want[p]:.3f}" for p, _, _ in panels) + ")")


if __name__ == "__main__":
    fonts()
    fire_map(sys.argv[1], HERE / "img/greenness_fails_map.png")
    os.chdir(ROOT)
    marshall_tiles(HERE / "img/marshall_tiles.png")
