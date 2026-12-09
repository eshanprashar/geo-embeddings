"""Predicted vs observed dNBR at a held-out fire, Landsat ΔNDVI | Clay, for talk slide 11 (#35).

Run from the repo root (reads only results/held_out_predictions/, written by held_out.py --predictions, #130):
    poetry run python docs/agu/talk/scatter.py [fire_key] [out.png]
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "results/held_out_predictions"
INK, INK2, GRID = "#1E3E49", "#4A626B", "#D5DEE2"
PANELS = [("ndvi", "Landsat ΔNDVI", "#5E6B70"), ("clay", "Clay v1.5", "#582F8C")]   # deck product colours


def main(fire: str, out: str) -> None:
    for f in Path.home().glob("Library/Fonts/Montserrat-*.ttf"):
        font_manager.fontManager.addfont(str(f))
    plt.rcParams.update({"font.family": "Montserrat", "font.size": 10, "text.color": INK, "axes.labelcolor": INK2,
                         "xtick.color": INK2, "ytick.color": INK2})
    pred = pd.read_csv(SRC / "predictions.csv")
    slopes = pd.read_csv(SRC / "slope.csv")
    g_all = pred[pred["fire"] == fire]
    lim = (-150, 1050)
    fig, axes = plt.subplots(1, 2, figsize=(5.9, 3.35), sharex=True, sharey=True)
    for ax, (p, label, col) in zip(axes, PANELS):
        g = g_all[g_all["product"] == p]
        s = slopes[(slopes["fire"] == fire) & (slopes["product"] == p)].iloc[0]
        ax.scatter(g["observed_dnbr"], g["predicted_dnbr"], s=5, alpha=0.3, color=col, linewidths=0, rasterized=True)
        xs = np.array(lim, dtype=float)
        ax.plot(xs, xs, color=INK2, lw=1.2, ls=(0, (4, 3)))
        ax.plot(xs, s["intercept"] + s["slope"] * xs, color=INK, lw=2)
        ax.text(0.04, 0.96, f"{label}\nslope {s['slope']:.2f} · R² {s['r2']:.2f}", transform=ax.transAxes,
                va="top", fontsize=10, color=INK, fontweight="semibold")
        ax.set_xlim(lim)
        ax.set_ylim(lim)
        ax.set_aspect("equal")
        ax.set_xticks([0, 300, 600, 900])
        ax.set_yticks([0, 300, 600, 900])
        ax.grid(color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
        ax.set_xlabel("Observed MTBS dNBR")
    axes[0].set_ylabel("Predicted dNBR")
    axes[1].annotate("1 : 1", xy=(860, 860), xytext=(560, 960), fontsize=9, color=INK2,
                     arrowprops=dict(arrowstyle="-", color=INK2, lw=0.6))
    fig.tight_layout(w_pad=1.0)
    fig.savefig(out, dpi=300, facecolor="white")
    print(f"wrote {out}")


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    fire = sys.argv[1] if len(sys.argv) > 1 else "moose_fire"
    main(fire, sys.argv[2] if len(sys.argv) > 2 else str(here / f"img/scatter_{fire}.png"))
