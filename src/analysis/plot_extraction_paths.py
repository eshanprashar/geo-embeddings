"""
plot_extraction_paths.py — how AlphaEarth, TESSERA and Clay pixels reach the a480 grid.

Six panels for one fire (default Camp):
  (a)–(c) The whole a480 grid with each product's source units: none for
          AlphaEarth/NDVI (Earth Engine reduces server-side), TESSERA's 0.1°
          tiles, and an illustrative Clay chip lattice. Grid tiles whose pixels
          come from more than one source unit are orange: their running totals
          (n, Σx, Σx², min, max; decision 005) are merged.
  (d)–(f) A 3 x 3 block of tiles at native resolution: 10 m pixels, the two
          TESSERA files feeding one tile, and 80 m Clay patches assigned by centre.

The TESSERA panels show the 0.1° tile API used by the current pipeline
(geotessera 0.7.5). Clay chip size and origin are illustrative until #24/#25
fix them.

Output: assets/extraction_paths_{fire}.png

Usage:
  python src/analysis/plot_extraction_paths.py
  python src/analysis/plot_extraction_paths.py --fire dixie_fire
"""

import argparse
import math
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PolyCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from pyproj import Transformer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import GEE_CHUNK_SIZE, GRID_CRS, GRID_ORIGIN_M, GRID_TILE_SIZE_M  # noqa: E402
from grid import load_grid, load_perimeter  # noqa: E402
from plot_tile_grid import INK, INK_2, MUTED, SURFACE  # noqa: E402
from utils import get_utm_epsg  # noqa: E402

ASSETS = Path(__file__).resolve().parents[2] / "assets"
TILE = float(GRID_TILE_SIZE_M)
ORIGIN = float(GRID_ORIGIN_M)
TESSERA_DEG = 0.1   # TESSERA tile API: 0.1° x 0.1° tiles
CHIP_M = 2560.0     # illustrative Clay chip: 256 x 256 px at 10 m
PATCH_M = 80.0      # Clay v1.5 patch: 8 x 8 px at 10 m
PIXEL_M = 10.0
KM = 1000.0

# Categorical slots 1–3 (validated all-pairs) and their tints.
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
BLUE_T, AQUA_T, GREY_T = "#bcd5f3", "#b5e6d3", "#e4e2dc"
LINE = "#b9b7b0"


class Frame:
    """Coordinate helpers for one fire: grid lattice, lon/lat and the fire's UTM zone."""

    def __init__(self, fire_key: str):
        self.grid = load_grid(fire_key).to_crs(GRID_CRS)
        self.perimeter = load_perimeter(fire_key)
        self.utm = f"EPSG:{get_utm_epsg(self.perimeter.to_crs(4326))}"
        self.alb2ll = Transformer.from_crs(GRID_CRS, "EPSG:4326", always_xy=True)
        self.ll2alb = Transformer.from_crs("EPSG:4326", GRID_CRS, always_xy=True)
        self.alb2utm = Transformer.from_crs(GRID_CRS, self.utm, always_xy=True)
        self.utm2alb = Transformer.from_crs(self.utm, GRID_CRS, always_xy=True)
        self.utm2ll = Transformer.from_crs(self.utm, "EPSG:4326", always_xy=True)
        self.x0 = ORIGIN + TILE * self.grid["ix"].min()
        self.y0 = ORIGIN + TILE * self.grid["iy"].min()
        self.bounds = self.grid.total_bounds

    def corners(self, ix, iy) -> list[tuple[np.ndarray, np.ndarray]]:
        x = ORIGIN + TILE * np.asarray(ix)
        y = ORIGIN + TILE * np.asarray(iy)
        return [(x, y), (x + TILE, y), (x + TILE, y + TILE), (x, y + TILE)]

    def km(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        return (np.asarray(x) - self.x0) / KM, (np.asarray(y) - self.y0) / KM

    def tile_polys(self, sub) -> list[list[tuple[float, float]]]:
        return [[tuple(np.ravel(self.km(x, y))) for x, y in self.corners(ix, iy)]
                for ix, iy in zip(sub["ix"], sub["iy"])]

    def lonlat_box(self) -> tuple[float, float, float, float]:
        xmin, ymin, xmax, ymax = self.bounds
        lon, lat = self.alb2ll.transform([xmin, xmax, xmin, xmax], [ymin, ymin, ymax, ymax])
        return min(lon), min(lat), max(lon), max(lat)


def flag_straddlers(f: Frame) -> None:
    """Mark grid tiles whose corners fall in more than one TESSERA tile / Clay chip."""
    tess, chip = [], []
    for cx, cy in f.corners(f.grid["ix"].values, f.grid["iy"].values):
        lon, lat = f.alb2ll.transform(cx, cy)
        tess.append(np.floor(lon / TESSERA_DEG).astype(int) * 100000 + np.floor(lat / TESSERA_DEG).astype(int))
        ux, uy = f.alb2utm.transform(cx, cy)
        chip.append(np.floor(ux / CHIP_M).astype(int) * 100000 + np.floor(uy / CHIP_M).astype(int))
    tess, chip = np.array(tess), np.array(chip)
    f.grid["tess_straddle"] = (tess != tess[0]).any(axis=0)
    f.grid["chip_straddle"] = (chip != chip[0]).any(axis=0)
    # Zoom candidates: exactly two source units, split two corners each (edge crosses mid-tile).
    f.grid["tess_even"] = (tess == tess[0]).sum(axis=0) == 2
    f.grid["chip_even"] = ((chip == chip[0]).sum(axis=0) == 2) & (
        np.array([len(set(c)) for c in chip.T]) == 2)
    f.n_tess = len(np.unique(tess))
    f.n_chip = len(np.unique(chip))


def style(ax, title: str, subtitle: str) -> None:
    ax.set_aspect("equal")
    ax.set_facecolor(SURFACE)
    ax.set_title(title, loc="left", fontsize=13, color=INK, pad=36)
    ax.text(0, 1.015, subtitle, transform=ax.transAxes, fontsize=9.5, color=INK_2, va="bottom")
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)


def overview(ax, f: Frame, straddle_col: str | None, title: str, subtitle: str) -> None:
    ax.add_collection(PolyCollection(f.tile_polys(f.grid), facecolor=GREY_T, edgecolor=SURFACE, linewidth=0.3))
    if straddle_col:
        s = f.grid[f.grid[straddle_col]]
        ax.add_collection(PolyCollection(f.tile_polys(s), facecolor=ORANGE, edgecolor=SURFACE, linewidth=0.3))
    for geom in f.perimeter.geometry.explode(index_parts=False):
        ax.plot(*f.km(*geom.exterior.xy), color=INK, lw=0.9)
    xmin, ymin, xmax, ymax = f.bounds
    ax.set_xlim(-1, (xmax - f.x0) / KM + 1)
    ax.set_ylim(-1, (ymax - f.y0) / KM + 1)
    style(ax, title, subtitle)


def tessera_edges(ax, f: Frame) -> None:
    lon0, lat0, lon1, lat1 = f.lonlat_box()
    lons = np.arange(math.floor(lon0 / TESSERA_DEG) * TESSERA_DEG, lon1 + TESSERA_DEG, TESSERA_DEG)
    lats = np.arange(math.floor(lat0 / TESSERA_DEG) * TESSERA_DEG, lat1 + TESSERA_DEG, TESSERA_DEG)
    lat_s = np.linspace(lat0 - TESSERA_DEG, lat1 + TESSERA_DEG, 200)
    lon_s = np.linspace(lon0 - TESSERA_DEG, lon1 + TESSERA_DEG, 200)
    kw = dict(color=INK_2, lw=0.9, ls=(0, (4, 3)))
    for lo in lons:
        ax.plot(*f.km(*f.ll2alb.transform(np.full_like(lat_s, lo), lat_s)), **kw)
    for la in lats:
        ax.plot(*f.km(*f.ll2alb.transform(lon_s, np.full_like(lon_s, la))), **kw)


def chip_edges(ax, f: Frame) -> None:
    xmin, ymin, xmax, ymax = f.bounds
    ux, uy = f.alb2utm.transform([xmin, xmax, xmin, xmax], [ymin, ymin, ymax, ymax])
    xs = np.arange(math.floor(min(ux) / CHIP_M) * CHIP_M, max(ux) + CHIP_M, CHIP_M)
    ys = np.arange(math.floor(min(uy) / CHIP_M) * CHIP_M, max(uy) + CHIP_M, CHIP_M)
    t = np.linspace(0, 1, 50)
    kw = dict(color=INK_2, lw=0.6, ls=(0, (4, 3)))
    for x in xs:
        ax.plot(*f.km(*f.utm2alb.transform(np.full_like(t, x), ys[0] + t * (ys[-1] - ys[0]))), **kw)
    for y in ys:
        ax.plot(*f.km(*f.utm2alb.transform(xs[0] + t * (xs[-1] - xs[0]), np.full_like(t, y))), **kw)


def pick_window(f: Frame, col: str) -> tuple[int, int]:
    """An interior tile flagged `col`, nearest the grid centre, with all 8 neighbours in the grid."""
    keys = set(zip(f.grid["ix"], f.grid["iy"]))
    cand = f.grid[(f.grid["frac_in_perimeter"] == 1) & f.grid[col]].copy()
    cand["d"] = (cand["ix"] - f.grid["ix"].median()) ** 2 + (cand["iy"] - f.grid["iy"].median()) ** 2
    for _, r in cand.sort_values("d").iterrows():
        if all((r.ix + i, r.iy + j) in keys for i in (-1, 0, 1) for j in (-1, 0, 1)):
            return int(r.ix), int(r.iy)
    raise RuntimeError(f"No interior tile flagged {col} with a full 3 x 3 neighbourhood")


def utm_cells(f: Frame, ix: int, iy: int, size: float):
    """UTM cells of `size` m whose centres fall in the 3 x 3 window around tile (ix, iy).

    Returns UTM centres, window-relative Albers centres, and window-relative cell polygons.
    """
    wx0, wy0 = ORIGIN + TILE * (ix - 1), ORIGIN + TILE * (iy - 1)
    wx1, wy1 = wx0 + 3 * TILE, wy0 + 3 * TILE
    ux, uy = f.alb2utm.transform([wx0, wx1, wx0, wx1], [wy0, wy0, wy1, wy1])
    gx = np.arange(math.floor(min(ux) / size) * size - size, max(ux) + size, size)
    gy = np.arange(math.floor(min(uy) / size) * size - size, max(uy) + size, size)
    GX, GY = np.meshgrid(gx, gy)
    cu, cv = GX.ravel() + size / 2, GY.ravel() + size / 2
    ax_, ay_ = f.utm2alb.transform(cu, cv)
    keep = (ax_ >= wx0) & (ax_ < wx1) & (ay_ >= wy0) & (ay_ < wy1)
    cu, cv, ax_, ay_ = cu[keep], cv[keep], ax_[keep], ay_[keep]
    h = size / 2
    polys = np.stack([
        np.stack([px - wx0, py - wy0], axis=1)
        for px, py in (f.utm2alb.transform(cu + dx, cv + dy)
                       for dx, dy in [(-h, -h), (h, -h), (h, h), (-h, h)])
    ], axis=1)
    return cu, cv, ax_ - wx0, ay_ - wy0, polys


def zoom_frame(ax, highlight: bool, title: str, subtitle: str) -> None:
    for k in range(4):
        ax.axvline(k * TILE, color=INK, lw=1.0)
        ax.axhline(k * TILE, color=INK, lw=1.0)
    if highlight:
        ax.add_patch(plt.Rectangle((TILE, TILE), TILE, TILE, fill=False, ec=ORANGE, lw=3.0, zorder=5))
    ticks = [0, TILE, 2 * TILE, 3 * TILE]
    ax.set_xlim(0, 3 * TILE)
    ax.set_ylim(0, 3 * TILE)
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    style(ax, title, subtitle)


def unit_colours(ids: np.ndarray, palette: list[str]) -> np.ndarray:
    order = list(np.unique(ids))
    return np.array([palette[order.index(i) % len(palette)] for i in ids])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--fire", default="camp_fire")
    args = parser.parse_args()

    f = Frame(args.fire)
    flag_straddlers(f)
    n = len(f.grid)
    name = args.fire.replace("_", " ").title()
    n_chunks = math.ceil(n / GEE_CHUNK_SIZE)

    fig = plt.figure(figsize=(19, 13.5), facecolor=SURFACE)
    gs = fig.add_gridspec(2, 3, hspace=0.42, wspace=0.18, left=0.03, right=0.99, top=0.86, bottom=0.12)
    fig.text(0.03, 0.955, f"How each product's pixels reach the 480 m grid, {name}", fontsize=17, color=INK)
    fig.text(0.03, 0.93, f"{n:,} grid tiles in the 2 km ring. Orange = a grid tile whose pixels come from more "
             "than one source unit, so its running totals must be merged. Decision 005's stats merge "
             "exactly, in any order.", fontsize=10.5, color=INK_2)

    # (a) AlphaEarth / NDVI
    ax = fig.add_subplot(gs[0, 0])
    overview(ax, f, None, "(a) AlphaEarth (and NDVI): Earth Engine",
             f"No source tiles to manage: all {n:,} tile polygons go to Google in\n"
             f"{n_chunks} export task{'s' if n_chunks > 1 else ''} per year "
             f"(≤ {GEE_CHUNK_SIZE:,} tiles per chunk).")
    ax.set_xlabel("km east of grid corner (EPSG:5070)", color=INK_2, fontsize=9)

    # (b) TESSERA
    ax = fig.add_subplot(gs[0, 1])
    n_st = int(f.grid["tess_straddle"].sum())
    overview(ax, f, "tess_straddle", "(b) TESSERA: 0.1° tiles, files on the VM",
             f"Tile API (current pipeline). The ring touches {f.n_tess} source tiles (dashed);\n"
             f"{n_st:,} grid tiles ({n_st / n:.0%}) straddle a source-tile edge.")
    tessera_edges(ax, f)

    # (c) Clay
    ax = fig.add_subplot(gs[0, 2])
    n_cs = int(f.grid["chip_straddle"].sum())
    overview(ax, f, "chip_straddle", "(c) Clay: chips we cut from a Sentinel-2 composite",
             f"Illustrative 2.56 km UTM chips (dashed; #24/#25 fix the real layout):\n"
             f"{f.n_chip} chips, and {n_cs:,} grid tiles ({n_cs / n:.0%}) straddle a chip edge.")
    chip_edges(ax, f)

    # (d) AlphaEarth zoom
    ix, iy = pick_window(f, "tess_even")
    ax = fig.add_subplot(gs[1, 0])
    *_, polys = utm_cells(f, ix, iy, PIXEL_M)
    ax.add_collection(PolyCollection(polys, facecolor=GREY_T, edgecolor=SURFACE, linewidth=0.15))
    zoom_frame(ax, False, "(d) Zoom, AlphaEarth: 10 m pixels stay in Google",
               "Earth Engine reads ~2,304 pixels per tile (too small to see here), reduces\n"
               "them server-side and returns one CSV row per tile. We never handle a pixel.")
    ax.set_xlabel("m within the 3 × 3 tile window", color=INK_2, fontsize=9)

    # (e) TESSERA zoom
    ax = fig.add_subplot(gs[1, 1])
    cu, cv, _, _, polys = utm_cells(f, ix, iy, PIXEL_M)
    lon, lat = f.utm2ll.transform(cu, cv)
    sid = np.floor(lon / TESSERA_DEG).astype(int) * 100000 + np.floor(lat / TESSERA_DEG).astype(int)
    ax.add_collection(PolyCollection(polys, facecolor=unit_colours(sid, [BLUE_T, AQUA_T, GREY_T]),
                                     edgecolor=SURFACE, linewidth=0.15))
    zoom_frame(ax, True, "(e) Zoom, TESSERA: one tile, two files",
               "Blue pixels come from one 0.1° file, green from the next. The orange tile\n"
               "gets (n, Σx, Σx², min, max) from each file; adding them is exact.")
    ax.legend(handles=[Patch(fc=BLUE_T, label="source tile A (file 1)"),
                       Patch(fc=AQUA_T, label="source tile B (file 2)"),
                       Patch(fc="none", ec=ORANGE, lw=2.5, label="grid tile fed by both")],
              loc="upper left", bbox_to_anchor=(0, -0.06), ncol=3, frameon=False, fontsize=9)

    # (f) Clay zoom
    cix, ciy = pick_window(f, "chip_even")
    ax = fig.add_subplot(gs[1, 2])
    cu, cv, axw, ayw, polys = utm_cells(f, cix, ciy, PATCH_M)
    cid = np.floor(cu / CHIP_M).astype(int) * 100000 + np.floor(cv / CHIP_M).astype(int)
    ax.add_collection(PolyCollection(polys, facecolor=unit_colours(cid, [BLUE_T, AQUA_T, GREY_T]),
                                     edgecolor=SURFACE, linewidth=1.2))
    ax.scatter(axw, ayw, s=9, c=unit_colours(cid, [BLUE, AQUA, LINE]), zorder=4, linewidths=0)
    in_mid = (axw >= TILE) & (axw < 2 * TILE) & (ayw >= TILE) & (ayw < 2 * TILE)
    zoom_frame(ax, True, "(f) Zoom, Clay: 80 m patches, assigned by centre",
               "Each square is one patch embedding (1024-d); a dot is its centre.\n"
               f"The orange tile holds {int(in_mid.sum())} patch centres, from two chips.")
    ax.legend(handles=[Patch(fc=BLUE_T, label="patches from chip A"),
                       Patch(fc=AQUA_T, label="patches from chip B"),
                       Line2D([], [], marker="o", ls="", color=INK_2, ms=4, label="patch centre")],
              loc="upper left", bbox_to_anchor=(0, -0.06), ncol=2, frameon=False, fontsize=9)

    fig.text(0.03, 0.02, f"Sources: data/processed/grid/{args.fire}_a480.parquet; MTBS perimeter. TESSERA "
             "source-tile edges are the 0.1° lattice; Clay chip size and origin are illustrative. Pixel and "
             f"patch lattices are {f.utm}, drawn in EPSG:5070 (hence the tilt). "
             "Generated by src/analysis/plot_extraction_paths.py.", fontsize=8.5, color=MUTED)

    ASSETS.mkdir(exist_ok=True)
    out = ASSETS / f"extraction_paths_{args.fire}.png"
    fig.savefig(out, dpi=130, facecolor=SURFACE)
    print(f"Wrote {out}: tiles={n} tessera_tiles={f.n_tess} tessera_straddle={n_st} "
          f"chips={f.n_chip} chip_straddle={n_cs} clay_patches_in_zoom_tile={int(in_mid.sum())}")


if __name__ == "__main__":
    main()
