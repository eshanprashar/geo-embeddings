"""
plot_tile_grid.py — Documentation figure: from fire perimeter to 500 m tiles.

Three panels, built from the data the pipeline actually uses:
  (a) Camp Fire: perimeter, 2 km bbox, and the AlphaEarth/NDVI 500 m grid —
      cells kept (they touch the perimeter; filled by modal MTBS class) vs dropped.
  (b) One Camp tile up close: the 30 m MTBS pixels behind a single tile label.
  (c) Dixie Fire: distance between the AlphaEarth and TESSERA cells that share
      a tile_id, with an inset at the worst-offset tile.

The degree-based grid is rebuilt with the same arithmetic as
extract_ae_embeddings.create_tile_grid(), which can't be imported without ee.

Output: assets/tile_grid.png

Usage:
  python src/analysis/plot_tile_grid.py
"""

import os
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from mpl_toolkits.axes_grid1.inset_locator import inset_axes, mark_inset
from pyproj import Transformer
from rasterio.windows import from_bounds
from shapely.geometry import box

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (
    DATA_ROOT,
    FIRE_EVENT_IDS,
    FIRE_PERIMETERS_DIR,
    INTERIM_DIR,
    PROCESSED_DIR,
    TILE_SIZE_M,
)
from utils import get_utm_epsg

OUT_PATH = Path(__file__).resolve().parents[2] / "assets" / "tile_grid.png"

# ---------------------------------------------------------------------------
# Style (dataviz reference palette)
# ---------------------------------------------------------------------------
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
HAIRLINE = "#e1e0d9"
BASELINE = "#c3c2b7"
OUTSIDE = "#f0efec"

# Ordinal severity ramp: one hue, light -> dark (validated --ordinal)
SEVERITY_COLORS = {1: "#86b6ef", 2: "#3987e5", 3: "#1c5cab", 4: "#0d366b"}
SEVERITY_LABELS = {1: "Unburned to Low", 2: "Low", 3: "Moderate", 4: "High"}
OTHER_COLOR = BASELINE  # increased greenness / non-processing

# Second sequential context takes the next hue (orange)
OFFSET_CMAP = LinearSegmentedColormap.from_list(
    "offset", ["#fbe0d3", "#eb6834", "#7a2a0c"]
)
TESSERA_MARK = "#eb6834"

plt.rcParams.update({
    "font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 9,
    "axes.edgecolor": BASELINE,
    "axes.labelcolor": INK_2,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.titlecolor": INK,
})


# ---------------------------------------------------------------------------
# Grid reconstruction
# ---------------------------------------------------------------------------
def degree_grid(perimeter_wgs84: gpd.GeoDataFrame, fire_key: str) -> tuple[gpd.GeoDataFrame, tuple]:
    """Rebuild the AlphaEarth/NDVI degree-step grid over the perimeter bounds."""
    shape = perimeter_wgs84.geometry.union_all()
    min_lon, min_lat, max_lon, max_lat = shape.bounds
    center_lat = (min_lat + max_lat) / 2
    lat_step = TILE_SIZE_M / 111_320
    lon_step = TILE_SIZE_M / (111_320 * np.cos(np.radians(center_lat)))
    lon_edges = np.arange(min_lon, max_lon + lon_step, lon_step)
    lat_edges = np.arange(min_lat, max_lat + lat_step, lat_step)

    rows = []
    for i in range(len(lon_edges) - 1):
        for j in range(len(lat_edges) - 1):
            rows.append({
                "tile_id": f"{fire_key}_{TILE_SIZE_M}_{i}_{j}",
                "geometry": box(lon_edges[i], lat_edges[j], lon_edges[i + 1], lat_edges[j + 1]),
            })
    grid = gpd.GeoDataFrame(rows, crs="EPSG:4326")
    grid["kept"] = grid.intersects(shape)
    return grid, (min_lon, min_lat)


def load_perimeter(fire_key: str) -> gpd.GeoDataFrame:
    return gpd.read_file(FIRE_PERIMETERS_DIR / f"{fire_key}_perimeter.geojson").to_crs(epsg=4326)


def to_km(gs: gpd.GeoSeries, x0: float, y0: float) -> gpd.GeoSeries:
    """Shift UTM geometries to the grid origin and convert to km."""
    return gs.translate(-x0, -y0).scale(1e-3, 1e-3, origin=(0, 0))


def mtbs_raster(fire_key: str, suffix: str) -> Path:
    folder = DATA_ROOT / "raw" / "mtbs_fire_severity" / FIRE_EVENT_IDS[fire_key]
    return next(folder.glob(f"*_{suffix}.tif"))


def style_map_axes(ax) -> None:
    ax.set_aspect("equal")
    ax.set_facecolor(SURFACE)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, labelsize=8)


def panel_titles(fig, axes, titles: list[tuple[str, str]]) -> None:
    """Place titles in figure coordinates so panels of different heights line up."""
    fig.canvas.draw()  # resolve equal-aspect axes positions
    for ax, (title, subtitle) in zip(axes, titles):
        x0 = ax.get_position().x0
        fig.text(x0, 0.955, title, fontsize=11, fontweight="bold", color=INK, ha="left", va="top")
        fig.text(x0, 0.915, subtitle, fontsize=8.5, color=INK_2, ha="left", va="top", linespacing=1.4)


# ---------------------------------------------------------------------------
# Panel (a): perimeter -> grid
# ---------------------------------------------------------------------------
def panel_perimeter_to_grid(ax, fire_key: str = "camp_fire") -> tuple[str, str]:
    perimeter = load_perimeter(fire_key)
    bbox = gpd.read_file(FIRE_PERIMETERS_DIR / f"{fire_key}_bbox.geojson").to_crs(epsg=4326)
    grid, origin = degree_grid(perimeter, fire_key)

    severity = pd.read_parquet(INTERIM_DIR / "mtbs" / f"{fire_key}_severity.parquet")
    grid = grid.merge(severity[["tile_id", "dnbr6_mode"]], on="tile_id", how="left")

    epsg = get_utm_epsg(perimeter)
    grid_utm = grid.to_crs(epsg=epsg)
    x0, y0 = gpd.GeoSeries(gpd.points_from_xy([origin[0]], [origin[1]]), crs=4326).to_crs(epsg).iloc[0].coords[0]

    cells = to_km(grid_utm.geometry, x0, y0)
    kept = grid_utm["kept"].values
    colors = [
        SEVERITY_COLORS.get(int(m), OTHER_COLOR) if pd.notna(m) else OTHER_COLOR
        for m in grid_utm["dnbr6_mode"]
    ]

    gpd.GeoSeries(cells[~kept]).plot(ax=ax, facecolor="none", edgecolor=HAIRLINE, linewidth=0.35)
    gpd.GeoSeries(cells[kept]).plot(
        ax=ax, color=np.array(colors, dtype=object)[kept], edgecolor=SURFACE, linewidth=0.2
    )
    to_km(bbox.to_crs(epsg).geometry, x0, y0).boundary.plot(
        ax=ax, color=INK_2, linewidth=0.9, linestyle=(0, (4, 3))
    )
    to_km(perimeter.to_crs(epsg).geometry, x0, y0).boundary.plot(ax=ax, color=INK, linewidth=1.0)

    ax.plot(0, 0, marker="o", ms=5, color=INK, zorder=5)
    ax.annotate("grid origin (col 0, row 0)", (0, 0), xytext=(1.2, 1.6), fontsize=8, color=INK,
                bbox=dict(fc=SURFACE, ec="none", pad=1.5),
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.6))

    n_cells, n_kept = len(grid), int(kept.sum())
    ax.set_xlabel("km east of grid origin")
    ax.set_ylabel("km north of grid origin")
    style_map_axes(ax)

    handles = [Patch(facecolor=SEVERITY_COLORS[k], label=v) for k, v in SEVERITY_LABELS.items()]
    handles += [
        Patch(facecolor=OTHER_COLOR, label="Other MTBS class"),
        Patch(facecolor="none", edgecolor=BASELINE, label="Dropped cell"),
        Line2D([], [], color=INK, lw=1.0, label="MTBS perimeter"),
        Line2D([], [], color=INK_2, lw=0.9, linestyle=(0, (4, 3)), label="Bbox + 2 km"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=4,
              frameon=False, fontsize=7.5, title="Kept cells: most common MTBS class in the cell",
              title_fontsize=7.5, handlelength=1.2, columnspacing=1.0)
    return (
        "(a) Camp Fire: perimeter → 500 m grid",
        f"{n_cells:,} cells cover the perimeter's bounding box; {n_kept:,} touch the\n"
        "perimeter and are kept. The 2 km buffered box is not used for the grid.",
    )


# ---------------------------------------------------------------------------
# Panel (b): one tile up close
# ---------------------------------------------------------------------------
def pick_mixed_tile(fire_key: str, src) -> tuple[pd.Series, dict]:
    """Pick a tile labelled Moderate whose pixels include a large High share."""
    severity = pd.read_parquet(INTERIM_DIR / "mtbs" / f"{fire_key}_severity.parquet")
    candidates = severity[severity["dnbr6_mode"] == 3]
    to_raster = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
    half = TILE_SIZE_M / 2

    best, best_score, best_fracs = None, np.inf, None
    for _, row in candidates.iterrows():
        cx, cy = to_raster.transform(row["centroid_lon"], row["centroid_lat"])
        win = from_bounds(cx - half, cy - half, cx + half, cy + half, src.transform)
        px = src.read(1, window=win)
        px = px[np.isin(px, [1, 2, 3, 4])]
        if px.size < 200:
            continue
        fracs = {k: float(np.mean(px == k)) for k in (1, 2, 3, 4)}
        if fracs[2] < 0.10:
            continue
        score = abs(fracs[4] - 0.35)
        if score < best_score:
            best, best_score, best_fracs = row, score, fracs
    return best, best_fracs


def panel_one_tile(ax, fire_key: str = "camp_fire") -> tuple[str, str]:
    with rasterio.open(mtbs_raster(fire_key, "dnbr6")) as src:
        tile, fracs = pick_mixed_tile(fire_key, src)
        to_raster = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
        cx, cy = to_raster.transform(tile["centroid_lon"], tile["centroid_lat"])
        pad = 650
        win = from_bounds(cx - pad, cy - pad, cx + pad, cy + pad, src.transform)
        win = win.round_offsets().round_lengths()
        data = src.read(1, window=win)
        left, top = src.window_transform(win) * (0, 0)
        right, bottom = src.window_transform(win) * (win.width, win.height)

    cmap = ListedColormap([OUTSIDE, SEVERITY_COLORS[1], SEVERITY_COLORS[2], SEVERITY_COLORS[3],
                           SEVERITY_COLORS[4], OTHER_COLOR, OTHER_COLOR])
    norm = BoundaryNorm(np.arange(-0.5, 7.5, 1), cmap.N)
    ax.imshow(data, cmap=cmap, norm=norm, interpolation="nearest",
              extent=(left - cx, right - cx, bottom - cy, top - cy))

    half = TILE_SIZE_M / 2
    lim = pad - 30
    for x, y, w, h in [(-lim, -lim, 2 * lim, lim - half), (-lim, half, 2 * lim, lim - half),
                       (-lim, -half, lim - half, 2 * half), (half, -half, lim - half, 2 * half)]:
        ax.add_patch(Rectangle((x, y), w, h, facecolor=SURFACE, alpha=0.6, edgecolor="none"))
    ax.add_patch(Rectangle((-half, -half), 2 * half, 2 * half, facecolor="none", edgecolor=INK, lw=1.6))

    # One 30 m MTBS pixel, split into its 3 x 3 embedding pixels (10 m)
    px0 = (-half + 30 * 2, half - 30 * 3)
    ax.add_patch(Rectangle(px0, 30, 30, facecolor="none", edgecolor=SURFACE, lw=1.2))
    for k in (1, 2):
        ax.plot([px0[0] + 10 * k] * 2, [px0[1], px0[1] + 30], color=SURFACE, lw=0.6)
        ax.plot([px0[0], px0[0] + 30], [px0[1] + 10 * k] * 2, color=SURFACE, lw=0.6)
    ax.annotate("one 30 m MTBS pixel\n= 3 × 3 embedding pixels (10 m)",
                (px0[0] + 30, px0[1] + 15), xytext=(-half + 20, half + 95), fontsize=7.5,
                color=INK, arrowprops=dict(arrowstyle="-", color=INK_2, lw=0.6))

    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_xlabel("m from tile centre")
    style_map_axes(ax)

    mix = " · ".join(f"{SEVERITY_LABELS[k]} {fracs[k]:.0%}" for k in (4, 3, 2, 1) if fracs[k] >= 0.005)
    return (
        "(b) One tile up close",
        "500 m tile ≈ 17 × 17 MTBS pixels (30 m) = 50 × 50 embedding pixels (10 m).\n"
        "The tile is labelled Moderate (its most common class). Its pixels:\n"
        f"{mix}",
    )


# ---------------------------------------------------------------------------
# Panel (c): AlphaEarth vs TESSERA cells with the same tile_id
# ---------------------------------------------------------------------------
def panel_grid_offset(ax, fire_key: str = "dixie_fire", year: int = 2020) -> tuple[str, str]:
    perimeter = load_perimeter(fire_key)
    grid, origin = degree_grid(perimeter, fire_key)
    grid = grid[grid["kept"]].reset_index(drop=True)
    epsg = get_utm_epsg(perimeter)

    ae = pd.read_parquet(PROCESSED_DIR / "alphaearth" / f"{fire_key}_alphaearth_{year}_{TILE_SIZE_M}.parquet",
                         columns=["tile_id", "centroid_lon", "centroid_lat"])
    te = pd.read_parquet(PROCESSED_DIR / "tessera" / f"{fire_key}_tessera_{year}_{TILE_SIZE_M}.parquet",
                         columns=["tile_id", "centroid_lon", "centroid_lat"])
    pairs = ae.merge(te, on="tile_id", suffixes=("_ae", "_te"))
    to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
    ax_, ay_ = to_utm.transform(pairs["centroid_lon_ae"].values, pairs["centroid_lat_ae"].values)
    tx_, ty_ = to_utm.transform(pairs["centroid_lon_te"].values, pairs["centroid_lat_te"].values)
    pairs["offset_m"] = np.hypot(ax_ - tx_, ay_ - ty_)
    pairs["ae_x"], pairs["ae_y"], pairs["te_x"], pairs["te_y"] = ax_, ay_, tx_, ty_

    grid = grid.merge(pairs[["tile_id", "offset_m"]], on="tile_id", how="left")
    grid_utm = grid.to_crs(epsg=epsg)
    x0, y0 = to_utm.transform(*origin)
    cells = to_km(grid_utm.geometry, x0, y0)

    has = grid_utm["offset_m"].notna().values
    vmax = float(np.ceil(pairs["offset_m"].max() / 500) * 500)
    gpd.GeoSeries(cells[~has]).plot(ax=ax, color=HAIRLINE, linewidth=0)
    gpd.GeoDataFrame({"offset_m": grid_utm.loc[has, "offset_m"].values}, geometry=cells[has].values).plot(
        ax=ax, column="offset_m", cmap=OFFSET_CMAP, vmin=0, vmax=vmax, linewidth=0,
    )
    to_km(perimeter.to_crs(epsg).geometry, x0, y0).boundary.plot(ax=ax, color=INK, linewidth=0.6)
    ax.plot(0, 0, marker="o", ms=5, color=INK, zorder=5)
    ax.annotate("grid origin", (0, 0), xytext=(2.5, 6), fontsize=8, color=INK,
                bbox=dict(fc=SURFACE, ec="none", pad=1.5),
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.6))

    sm = plt.cm.ScalarMappable(cmap=OFFSET_CMAP, norm=plt.Normalize(0, vmax))
    cbar = plt.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.04, pad=0.14, aspect=35)
    cbar.set_label("Distance between the AlphaEarth and TESSERA cells with the same tile_id (m)",
                   fontsize=7.5, color=INK_2)
    cbar.outline.set_visible(False)
    cbar.ax.tick_params(labelsize=7.5, length=0)

    ax.set_xlabel("km east of grid origin")
    style_map_axes(ax)

    # Inset at the worst tile: its AE cell and its TESSERA cell
    worst = pairs.loc[pairs["offset_m"].idxmax()]
    wx, wy = (worst["ae_x"] - x0) / 1e3, (worst["ae_y"] - y0) / 1e3
    tx, ty = (worst["te_x"] - x0) / 1e3, (worst["te_y"] - y0) / 1e3
    pad = 0.9
    xlo, xhi = min(wx, tx) - pad, max(wx, tx) + pad
    ylo, yhi = min(wy, ty) - pad, max(wy, ty) + pad
    side = max(xhi - xlo, yhi - ylo)
    xc, yc = (xlo + xhi) / 2, (ylo + yhi) / 2

    ins = inset_axes(ax, width="38%", height="38%", loc="upper right", borderpad=0.4)
    window = box(xc - side / 2, yc - side / 2, xc + side / 2, yc + side / 2)
    near = cells[cells.intersects(window)]
    near.plot(ax=ins, facecolor=SURFACE, edgecolor=BASELINE, linewidth=0.5)
    ae_cell = cells[grid_utm["tile_id"] == worst["tile_id"]]
    ae_cell.plot(ax=ins, facecolor="none", edgecolor=INK, linewidth=1.6)
    h = TILE_SIZE_M / 2e3
    ins.add_patch(Rectangle((tx - h, ty - h), 2 * h, 2 * h, facecolor="none", edgecolor=TESSERA_MARK, lw=1.6))
    ins.annotate("", (tx, ty), (wx, wy), arrowprops=dict(arrowstyle="->", color=INK_2, lw=0.8))
    ins.text(wx, wy + h + 0.12, "AlphaEarth", ha="center", va="bottom", fontsize=7, color=INK)
    ins.text(tx, ty - h - 0.12, "TESSERA", ha="center", va="top", fontsize=7, color=INK)
    ins.set_xlim(xc - side / 2, xc + side / 2)
    ins.set_ylim(yc - side / 2, yc + side / 2)
    ins.set_aspect("equal")
    ins.set_xticks([])
    ins.set_yticks([])
    ins.set_facecolor(SURFACE)
    for spine in ins.spines.values():
        spine.set_edgecolor(BASELINE)
    ins.set_xlabel(f"{worst['tile_id']}: {worst['offset_m']:,.0f} m apart", fontsize=7, color=INK_2, labelpad=3)
    mark_inset(ax, ins, loc1=2, loc2=4, fc="none", ec=MUTED, lw=0.5)
    return (
        "(c) Dixie Fire: same tile_id, different ground",
        f"Median offset {pairs['offset_m'].median():,.0f} m, max {pairs['offset_m'].max():,.0f} m. "
        "The two grids start from different\ncorners, and the degree grid is rotated ~1.3° against UTM.",
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    fig, axes = plt.subplots(1, 3, figsize=(17, 6.6), gridspec_kw={"width_ratios": [1.05, 0.85, 1.15]})
    fig.patch.set_facecolor(SURFACE)
    titles = [panel_perimeter_to_grid(axes[0]), panel_one_tile(axes[1]), panel_grid_offset(axes[2])]
    fig.text(0.01, 0.008,
             "Sources: MTBS perimeters and dnbr6 (30 m); AlphaEarth and TESSERA tile parquets (2020). "
             "Generated by src/analysis/plot_tile_grid.py.",
             fontsize=7, color=MUTED)
    fig.subplots_adjust(left=0.04, right=0.99, top=0.80, bottom=0.19, wspace=0.18)
    panel_titles(fig, axes, titles)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PATH, dpi=180, facecolor=SURFACE)
    plt.close(fig)
    print(f"Saved → {OUT_PATH}")


if __name__ == "__main__":
    main()
