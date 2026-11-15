"""
plot_canonical_grid.py — quick-look figure for decision 001 (canonical grid).

Two panels for one fire (default Camp):
  (a) The whole a480 grid over the MTBS dnbr6 raster: the 2 km ring of tiles
      around the perimeter, and tiles flagged inside_perimeter.
  (b) A 3 x 3 block of tiles on the perimeter edge at full resolution, so the
      16 x 16 MTBS pixels per tile and the shared edges are visible.

Reuses the palette and helpers from plot_tile_grid.py.

Output: assets/grid_a480_{fire}.png

Usage:
  python src/analysis/plot_canonical_grid.py
  python src/analysis/plot_canonical_grid.py --fire dixie_fire
"""

import argparse
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from rasterio.windows import from_bounds

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import FIRE_YEAR_CONFIG, GRID_PIXEL_M, GRID_TILE_SIZE_M  # noqa: E402
from grid import load_grid, load_perimeter, mtbs_rasters  # noqa: E402
from plot_tile_grid import (  # noqa: E402
    INK, INK_2, MUTED, OTHER_COLOR, OUTSIDE, SEVERITY_COLORS, SEVERITY_LABELS, SURFACE,
    panel_titles, style_map_axes,
)

ASSETS = Path(__file__).resolve().parents[2] / "assets"
CMAP = ListedColormap([OUTSIDE, SEVERITY_COLORS[1], SEVERITY_COLORS[2], SEVERITY_COLORS[3],
                       SEVERITY_COLORS[4], OTHER_COLOR, OTHER_COLOR])
NORM = BoundaryNorm(np.arange(-0.5, 7.5, 1), CMAP.N)


def read_window(path: Path, bounds: tuple[float, float, float, float]) -> np.ndarray:
    """Read raster pixels for exact lattice bounds; pad with 0 outside the raster."""
    with rasterio.open(path) as src:
        win = from_bounds(*bounds, src.transform).round_offsets().round_lengths()
        return src.read(1, window=win, boundless=True, fill_value=0)


def panel_overview(ax, fire_key: str, grid, x0: float, y0: float) -> tuple[str, str]:
    minx, miny, maxx, maxy = grid.total_bounds
    data = read_window(mtbs_rasters(fire_key)["dnbr6"], (minx, miny, maxx, maxy))
    km = lambda v, o: (v - o) / 1000  # noqa: E731
    ax.imshow(data, cmap=CMAP, norm=NORM, interpolation="nearest",
              extent=(km(minx, x0), km(maxx, x0), km(miny, y0), km(maxy, y0)))

    to_km = lambda g: g.translate(-x0, -y0).scale(1e-3, 1e-3, origin=(0, 0))  # noqa: E731
    to_km(grid.boundary).plot(ax=ax, color=SURFACE, lw=0.25, alpha=0.7)
    to_km(grid.dissolve().boundary).plot(ax=ax, color=MUTED, lw=0.8)
    to_km(grid[grid["inside_perimeter"]].dissolve().boundary).plot(ax=ax, color=INK, lw=1.0)
    to_km(load_perimeter(fire_key).boundary).plot(ax=ax, color=INK_2, lw=0.6, linestyle=(0, (2, 1.5)))

    ax.set_xlim(km(minx, x0), km(maxx, x0))
    ax.set_ylim(km(miny, y0), km(maxy, y0))
    ax.set_xlabel("km east of grid corner (EPSG:5070)")
    style_map_axes(ax)

    n, n_in = len(grid), int(grid["inside_perimeter"].sum())
    clean = int(((grid["frac_in_perimeter"] == 0) & (grid["dist_to_perimeter_m"] >= GRID_TILE_SIZE_M)).sum())
    label = FIRE_YEAR_CONFIG[fire_key]["label"]
    return (
        f"(a) {label}: every 480 m tile within 2 km of the fire",
        f"{n:,} tiles. {n_in:,} inside the perimeter (≥ 50% of area, black outline);\n"
        f"{n - n_in:,} outside (grey outline = ring edge), of which {clean:,} are clean controls (≥ 480 m away).",
    )


def pick_edge_block(grid):
    """Centre tile of a 3 x 3 block that straddles the perimeter edge."""
    edge = grid[(grid["frac_in_perimeter"] > 0.4) & (grid["frac_in_perimeter"] < 0.6)]
    mid = edge.iloc[len(edge) // 2]
    return int(mid["ix"]), int(mid["iy"])


def panel_zoom(ax, fire_key: str, grid) -> tuple[str, str]:
    ix, iy = pick_edge_block(grid)
    block = grid[grid["ix"].between(ix - 1, ix + 1) & grid["iy"].between(iy - 1, iy + 1)]
    minx, miny, maxx, maxy = block.total_bounds
    data = read_window(mtbs_rasters(fire_key)["dnbr6"], (minx, miny, maxx, maxy))
    ax.imshow(data, cmap=CMAP, norm=NORM, interpolation="nearest",
              extent=(0, maxx - minx, 0, maxy - miny))

    # MTBS pixel edges (hairlines) and tile edges (bold): tile edges land on pixel edges
    px = np.arange(0, maxx - minx + 1, GRID_PIXEL_M)
    ax.vlines(px, 0, maxy - miny, color=SURFACE, lw=0.3, alpha=0.6)
    ax.hlines(px, 0, maxx - minx, color=SURFACE, lw=0.3, alpha=0.6)
    tx = np.arange(0, maxx - minx + 1, GRID_TILE_SIZE_M)
    ax.vlines(tx, 0, maxy - miny, color=INK, lw=1.4)
    ax.hlines(tx, 0, maxx - minx, color=INK, lw=1.4)

    load_perimeter(fire_key).boundary.translate(-minx, -miny).clip(
        (0, 0, maxx - minx, maxy - miny)).plot(ax=ax, color=INK_2, lw=1.0, linestyle=(0, (2, 1.5)))

    for _, t in block.iterrows():
        b = t.geometry.bounds
        ax.text(b[0] - minx + 12, b[3] - miny - 14, f"{t['tile_id']}\n{t['frac_in_perimeter']:.0%} inside",
                fontsize=6.2, color=INK, va="top", ha="left",
                bbox=dict(facecolor=SURFACE, edgecolor="none", alpha=0.75, pad=1.2))

    ax.set_xlim(0, maxx - minx)
    ax.set_ylim(0, maxy - miny)
    ax.set_xticks(tx)
    ax.set_yticks(tx)
    ax.set_xlabel("m (tile corners at 15 + 480·k in EPSG:5070)")
    style_map_axes(ax)
    return (
        "(b) Nine tiles on the perimeter edge",
        "Each tile is exactly 16 × 16 MTBS pixels (30 m): tile edges are pixel edges,\n"
        "so labels need no resampling. IDs come from the global lattice, not the fire.",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--fire", default="camp_fire")
    args = parser.parse_args()

    grid = load_grid(args.fire)
    x0, y0 = grid.total_bounds[:2]

    fig, axes = plt.subplots(1, 2, figsize=(13, 6.8), gridspec_kw={"width_ratios": [1.25, 1]})
    fig.patch.set_facecolor(SURFACE)
    titles = [panel_overview(axes[0], args.fire, grid, x0, y0), panel_zoom(axes[1], args.fire, grid)]

    handles = [Patch(facecolor=SEVERITY_COLORS[k], label=SEVERITY_LABELS[k]) for k in (1, 2, 3, 4)]
    handles += [
        Patch(facecolor=OTHER_COLOR, label="Increased greenness / non-processing"),
        Patch(facecolor=OUTSIDE, edgecolor=MUTED, lw=0.5, label="Not classified (dnbr6 = 0, outside perimeter)"),
        Line2D([], [], color=INK_2, lw=1.0, linestyle=(0, (2, 1.5)), label="MTBS perimeter"),
        Line2D([], [], color=INK, lw=1.2, label="inside_perimeter tiles / tile edges"),
        Line2D([], [], color=MUTED, lw=1.0, label="Outer edge of the 2 km ring"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=8,
               bbox_to_anchor=(0.5, 0.02), labelcolor=INK_2, title="MTBS dnbr6 class (30 m)",
               title_fontsize=8)
    fig.text(0.01, 0.005, "Sources: MTBS perimeter and dnbr6; data/processed/grid/"
             f"{args.fire}_a480.parquet. Generated by src/analysis/plot_canonical_grid.py.",
             fontsize=7, color=MUTED)
    fig.subplots_adjust(left=0.04, right=0.99, top=0.80, bottom=0.2, wspace=0.12)
    panel_titles(fig, axes, titles)

    out = ASSETS / f"grid_a480_{args.fire}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180, facecolor=SURFACE)
    plt.close(fig)
    print(f"Saved → {out}")


if __name__ == "__main__":
    main()
