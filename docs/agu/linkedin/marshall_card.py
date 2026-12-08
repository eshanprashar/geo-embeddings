"""LinkedIn image (#128): the Marshall Fire, MTBS's burned area vs four maps of change, one score each.

Run from the repo root:
    poetry run python docs/agu/linkedin/marshall_card.py [out.png]

Marshall is a study fire. Tiles: 013's extent groups on its shared set (burned vs clean controls); every
panel's AUC must reproduce results/extent_a480/auc.csv (the numbers in the deck and poster), or the
script stops. Colour = each score's percentile rank among the scored tiles (AUC is a ranking measure).
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "src/analysis")]
BG, INK, MUTED, YELLOW, CORAL = "#1E3E49", "#FFFFFF", "#9FB4BC", "#FCDF3E", "#EF5857"
NOSET, CONTROL = "#2C5260", "#49A5DC"
CMAP = "inferno"
FIRE = "marshall_fire"
PANELS = [  # key, name, who / what
    ("ndvi", "Greenness change", "Landsat ΔNDVI · a classic index"),
    ("alphaearth", "AlphaEarth", "Google DeepMind · embedding"),
    ("tessera", "TESSERA", "Univ. of Cambridge · embedding"),
    ("clay", "Clay", "Clay Foundation · embedding"),
]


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
    xmin, ymin, xmax, ymax = grid[keep].total_bounds
    pad = 600

    fig = plt.figure(figsize=(8, 10), facecolor=BG)
    fig.text(0.06, 0.955, "AGU26  ·  GEOBURST TALK NH52D-02", fontsize=10, color=YELLOW, fontweight="bold")
    fig.text(0.06, 0.905, "How well do Earth embeddings see fire?", fontsize=24.5, fontweight="bold")
    fig.text(0.06, 0.868, "Marshall Fire, Colorado · 30 Dec 2021 · grass and suburbs, about 1,000 homes lost",
             fontsize=10.5, color=MUTED)

    axes = [fig.add_axes([0.04 + c * 0.315, y, 0.30, 0.28]) for y in (0.535, 0.20) for c in range(3)]
    # panel 0: the answer key
    ax = axes[0]
    grid[~keep].plot(ax=ax, color=NOSET, edgecolor=BG, linewidth=0.4)
    grid[keep & neg].plot(ax=ax, color=CONTROL, edgecolor=BG, linewidth=0.4)
    grid[keep & pos].plot(ax=ax, color=CORAL, edgecolor=BG, linewidth=0.4)
    ax.set_title("What burned (MTBS)", fontsize=12, fontweight="bold", loc="left", color=INK, pad=22)
    ax.text(0, 1.015, "red: burned · blue: unburned", transform=ax.transAxes, fontsize=8.5, color=MUTED, va="bottom")
    for ax, (p, name, who) in zip(axes[1:], PANELS):
        k = keep & (df[f"ok_{p}"].to_numpy(bool) if p == "ndvi" else True)
        s = df[f"cos_{p}"].to_numpy(float)
        auc = roc_auc_score(pos[k], s[k])
        if abs(auc - pub[p]) > 1e-9:
            raise SystemExit(f"{p}: AUC {auc:.4f} does not reproduce results/extent_a480 ({pub[p]:.4f})")
        rank = pd.Series(s[k]).rank(pct=True).to_numpy()
        grid[~k].plot(ax=ax, color=NOSET, edgecolor=BG, linewidth=0.4)
        grid[k].assign(rank=rank).plot(ax=ax, column="rank", cmap=CMAP, vmin=0, vmax=1, edgecolor=BG, linewidth=0.4)
        good = auc >= 0.75
        ax.set_title(name, fontsize=12, fontweight="bold", loc="left", color=INK, pad=22)
        ax.text(0, 1.015, who, transform=ax.transAxes, fontsize=8.5, color=MUTED, va="bottom")
        ax.text(1.0, 1.095, f"{auc:.2f}", transform=ax.transAxes, ha="right", va="bottom", fontsize=21,
                fontweight="bold", color=YELLOW if good else CORAL)
    # panel 5: how to read
    ax = axes[5]
    ax.add_patch(FancyBboxPatch((0.02, 0.06), 0.96, 0.86, boxstyle="round,pad=0,rounding_size=0.05",
                                facecolor="#26495A", edgecolor="none", transform=ax.transAxes))
    ax.text(0.09, 0.84, "How to read", fontsize=11.5, fontweight="bold", va="top", transform=ax.transAxes)
    ax.text(0.09, 0.72, "Brighter = more change\nbetween 2020 and 2022.\n\nThe number: chance a burned\ntile scores above an\nunburned one.\n0.5 = coin flip · 1 = perfect.",
            fontsize=9, color=MUTED, va="top", linespacing=1.45, transform=ax.transAxes)
    gx = np.linspace(0.09, 0.91, 128)
    ax.scatter(gx, np.full_like(gx, 0.2), c=gx, cmap=CMAP, marker="s", s=22, transform=ax.transAxes)
    ax.text(0.09, 0.12, "less change", fontsize=8, color=MUTED, va="top", transform=ax.transAxes)
    ax.text(0.91, 0.12, "more", fontsize=8, color=MUTED, va="top", ha="right", transform=ax.transAxes)
    for a in axes:
        if a is not axes[5]:
            perim.boundary.plot(ax=a, color=INK, linewidth=0.9)
            a.set_xlim(xmin - pad, xmax + pad)
            a.set_ylim(ymin - pad, ymax + pad)
            a.set_aspect("equal")
        a.set_axis_off()

    fig.text(0.06, 0.135, "Greenness barely beats a coin flip here: the burned grass was as green the next summer.",
             fontsize=10.5, fontweight="bold")
    fig.text(0.06, 0.108, "The embeddings still find the burn. On forest fires, all four do well.",
             fontsize=10.5, fontweight="bold")
    fig.text(0.06, 0.055, "Embedding change = cosine distance between each 480 m tile's 2020 and 2022 embeddings. Tiles inside the fire and in a 2 km ring.",
             fontsize=7.5, color=MUTED)
    fig.savefig(out, dpi=150, facecolor=BG)
    plt.close(fig)
    print(f"wrote {out}  (AUCs reproduce results/extent_a480: " + ", ".join(f"{p} {pub[p]:.3f}" for p, *_ in PANELS) + ")")


if __name__ == "__main__":
    fonts()
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "marshall_card.png")
