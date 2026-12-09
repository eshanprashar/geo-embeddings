"""Poster figure (#34): the Marshall Fire, MTBS's burned area vs four maps of change, one extent AUC each.

Run from the repo root:
    poetry run python docs/agu/poster/marshall_poster.py

Marshall is a study fire. Tiles: 013's extent groups on its shared set (burned vs clean controls), the same set
as the headline extent numbers; every panel's AUC must reproduce results/extent_a480/auc.csv or the script stops.
Colour = each score's percentile rank among the scored tiles (AUC is a ranking measure).
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "src/analysis")]
INK, INK2, NOSET, CONTROL, BURNED = "#1E3E49", "#4A626B", "#E4EAED", "#CFE3EC", "#C98E0C"
CMAP = "Oranges"
FIRE = "marshall_fire"
PANELS = [("ndvi", "Landsat ΔNDVI"), ("alphaearth", "AlphaEarth"), ("tessera", "TESSERA"), ("clay", "Clay")]


def fonts() -> None:
    for f in Path.home().glob("Library/Fonts/Montserrat-*.ttf"):
        font_manager.fontManager.addfont(str(f))
    plt.rcParams.update({"font.family": "Montserrat", "text.color": INK})


def main(out: Path) -> None:
    import extent_a480 as ext
    from grid import load_grid

    df = ext.load_tiles(FIRE)
    pos, neg = ext.test_masks(df, "burned")
    keep = ext.shared_set(df) & (pos | neg)
    pub = pd.read_csv(ROOT / "results/extent_a480/auc.csv")
    pub = pub[(pub["fire"] == FIRE) & (pub["test"] == "burned") & (pub["tile_set"] == "shared")].set_index("product")["auc"]
    grid = load_grid(FIRE).set_index("tile_id").loc[df["tile_id"]].reset_index()
    perim = gpd.read_file(ROOT / f"data/raw/fire_perimeters/{FIRE}_perimeter.geojson").to_crs(grid.crs)

    fig, axes = plt.subplots(1, 5, figsize=(12.0, 3.0), facecolor="white")
    ax = axes[0]
    grid[~keep].plot(ax=ax, color=NOSET, edgecolor="white", linewidth=0.3)
    grid[keep & neg].plot(ax=ax, color=CONTROL, edgecolor="white", linewidth=0.3)
    grid[keep & pos].plot(ax=ax, color=BURNED, edgecolor="white", linewidth=0.3)
    ax.set_title(f"MTBS label\n{int((keep & pos).sum())} burned (gold)",
                 fontsize=15, loc="left", fontweight="semibold")
    for ax, (p, name) in zip(axes[1:], PANELS):
        k = keep & (df[f"ok_{p}"].to_numpy(bool) if p == "ndvi" else True)
        s = df[f"cos_{p}"].to_numpy(float)
        auc = roc_auc_score(pos[k], s[k])
        if abs(auc - pub[p]) > 1e-9:
            raise SystemExit(f"{p}: AUC {auc:.4f} does not reproduce results/extent_a480 ({pub[p]:.4f})")
        rank = pd.Series(s[k]).rank(pct=True).to_numpy()
        grid[~k].plot(ax=ax, color=NOSET, edgecolor="white", linewidth=0.3)
        grid[k].assign(rank=rank).plot(ax=ax, column="rank", cmap=CMAP, vmin=0, vmax=1, edgecolor="white", linewidth=0.3)
        ax.set_title(f"{name}\nAUC {auc:.2f}", fontsize=15, loc="left", fontweight="semibold",
                     color="#B23B3A" if auc < 0.75 else INK)
    for ax in axes:
        perim.boundary.plot(ax=ax, color=INK, linewidth=1.0)
        ax.set_axis_off()
        ax.set_aspect("equal")
    # no colour bar: the poster's caption says darker = more change (rank among these tiles)
    fig.subplots_adjust(wspace=0.08)
    fig.savefig(out, dpi=360, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print(f"wrote {out}  (AUCs reproduce results/extent_a480: " + ", ".join(f"{p} {pub[p]:.3f}" for p, _ in PANELS) + ")")


if __name__ == "__main__":
    fonts()
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "img/marshall_extent.png")
