"""
grid.py — the canonical tile grid shared by every product (decision 001).

The grid is the MTBS pixel lattice: CONUS Albers (EPSG:5070, identical to the
ESRI:102039 that MTBS rasters declare), 30 m pixels whose corners sit at
15 m mod 30. A tile of side ``size_m`` (a multiple of 30) has corners at
``GRID_ORIGIN_M + size_m * k`` on both axes, so every tile edge is an MTBS
pixel edge and a 480 m tile is exactly 16 x 16 MTBS pixels.

Tile indices come from that global lattice, not from a per-fire origin:

    tile (ix, iy) spans  x in [15 + s*ix, 15 + s*(ix+1)],
                         y in [15 + s*iy, 15 + s*(iy+1)]      (s = size_m)
    tile_id = f"a{s}_{ix}_{iy}"                               e.g. a480_-4513_4516

so the same ground has the same ID in every product, fire and run. iy grows
northward. Levels nest when one size divides the other (30 → 60 → 120 → 240
→ 480): the parent of child (jx, jy) at ratio r is (jx // r, jy // r).

Extent per fire: a ring. Every lattice tile within BBOX_BUFFER_KM of the MTBS
perimeter (distance 0 for tiles that touch or lie inside it) is kept, burned or
not, so unburned controls next to the fire come for free. ``dist_to_perimeter_m``
lets analyses pick clean controls (e.g. frac_in_perimeter == 0 and distance
>= 480 m). The ring is computed per level, so a 240 m ring is not exactly the
children of the 480 m ring; for a multi-scale panel, subdivide the 480 m grid
(``subdivide_grid``, ``--subdivide-from 480``).

Output: data/processed/grid/{fire}_a{size}.parquet (GeoParquet, EPSG:5070)

Usage (from the project root):
    python src/grid.py                    # all fires, 480 m, write + check
    python src/grid.py --fire camp_fire   # one fire
    python src/grid.py --size 240         # another lattice level (its own ring)
    python src/grid.py --size 240 --subdivide-from 480   # 2 x 2 children of the 480 m grid (#104)
    python src/grid.py --check-only       # re-run the MTBS alignment check

In an extractor:
    from grid import load_grid, grid_to_crs
    grid = load_grid("camp_fire")                 # Albers
    tiles_utm = grid_to_crs(grid, "EPSG:32610")   # e.g. for 10 m UTM rasters
"""

import argparse
import logging
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely

from constants import (
    BBOX_BUFFER_KM,
    DATA_ROOT,
    EXPECTED_N_PIXELS,
    GRID_COVERAGE_MIN,
    FIRE_EVENT_IDS,
    FIRE_PERIMETERS_DIR,
    ALL_FIRES,
    FIRES,
    GRID_CRS,
    GRID_DIR,
    GRID_ORIGIN_M,
    GRID_PIXEL_M,
    GRID_TILE_SIZE_M,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

GRID_COLUMNS = [
    "tile_id", "ix", "iy", "frac_in_perimeter", "inside_perimeter", "dist_to_perimeter_m",
    "centroid_lon", "centroid_lat", "geometry",
]


# ---------------------------------------------------------------------------
# Lattice arithmetic
# ---------------------------------------------------------------------------
def _check_size(size_m: int) -> None:
    if size_m <= 0 or size_m % GRID_PIXEL_M:
        raise ValueError(f"size_m must be a positive multiple of {GRID_PIXEL_M} m, got {size_m}")


def tile_id(ix: int, iy: int, size_m: int = GRID_TILE_SIZE_M) -> str:
    return f"a{size_m}_{ix}_{iy}"


def tile_bounds(ix: int, iy: int, size_m: int = GRID_TILE_SIZE_M) -> tuple[int, int, int, int]:
    """(minx, miny, maxx, maxy) of tile (ix, iy) in GRID_CRS metres."""
    x0 = GRID_ORIGIN_M + size_m * ix
    y0 = GRID_ORIGIN_M + size_m * iy
    return x0, y0, x0 + size_m, y0 + size_m


def snap_bounds(
    bounds: tuple[float, float, float, float], size_m: int = GRID_TILE_SIZE_M
) -> tuple[int, int, int, int]:
    """Index range (ix0, iy0, ix1, iy1), end-exclusive, of tiles covering ``bounds`` (snapped outward)."""
    minx, miny, maxx, maxy = bounds
    ix0 = math.floor((minx - GRID_ORIGIN_M) / size_m)
    iy0 = math.floor((miny - GRID_ORIGIN_M) / size_m)
    ix1 = math.ceil((maxx - GRID_ORIGIN_M) / size_m)
    iy1 = math.ceil((maxy - GRID_ORIGIN_M) / size_m)
    return ix0, iy0, ix1, iy1


def parent_index(ix, iy, child_size_m: int, parent_size_m: int):
    """Index of the parent tile at a coarser level. Works on ints or numpy arrays."""
    if parent_size_m % child_size_m:
        raise ValueError(f"{child_size_m} m tiles do not nest in {parent_size_m} m tiles")
    r = parent_size_m // child_size_m
    return np.floor_divide(ix, r), np.floor_divide(iy, r)


# ---------------------------------------------------------------------------
# Rules that depend on the level (decision 018). At GRID_TILE_SIZE_M they are 001/007/009's.
# ---------------------------------------------------------------------------
BLOCK_M = 5760  # spatial blocks for CV and the bootstrap (decisions 004, 009): 12 tiles at 480 m, 24 at 240 m


def expected_n(product: str, level: int = GRID_TILE_SIZE_M) -> float:
    """Native units in a full tile of this level: EXPECTED_N_PIXELS scaled by area (576 10 m pixels at 240 m)."""
    return EXPECTED_N_PIXELS[product] * (level / GRID_TILE_SIZE_M) ** 2


def label_min_valid(level: int = GRID_TILE_SIZE_M) -> float:
    """Decision 007's label filter at this level: 0.9 x the tile's MTBS pixels (230.4 at 480 m, 57.6 at 240 m)."""
    return GRID_COVERAGE_MIN * (level // GRID_PIXEL_M) ** 2


def block_tiles(level: int = GRID_TILE_SIZE_M) -> int:
    """Block side in tiles for BLOCK_M blocks: the same squares on the ground at every level that divides it."""
    if BLOCK_M % level:
        raise ValueError(f"{level} m tiles do not tile {BLOCK_M} m blocks")
    return BLOCK_M // level


def coverage_ok(product: str, n_pixels: np.ndarray, n_nan: np.ndarray | None = None,
                level: int = GRID_TILE_SIZE_M) -> np.ndarray:
    """
    001's coverage filter for one image. At a finer level, Clay's 80 m patches do not nest in
    the tile (7–10 per 240 m tile), so Clay needs 90% of the tile's own patch count:
    n_pixels / (n_pixels + n_nan_patches) >= 0.9 (decision 018). Everything else: n_pixels >= 0.9 x expected.
    """
    n = np.asarray(n_pixels, dtype=float)
    if level != GRID_TILE_SIZE_M and product.startswith("clay"):
        total = n + np.asarray(n_nan, dtype=float)
        with np.errstate(invalid="ignore", divide="ignore"):
            return (n >= 1) & (n / total >= GRID_COVERAGE_MIN)
    return n >= GRID_COVERAGE_MIN * expected_n(product, level)


# ---------------------------------------------------------------------------
# Grid construction
# ---------------------------------------------------------------------------
def load_perimeter(fire_key: str) -> gpd.GeoDataFrame:
    """Saved MTBS perimeter (from create_fire_geos.py), in GRID_CRS."""
    path = FIRE_PERIMETERS_DIR / f"{fire_key}_perimeter.geojson"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run src/data/create_fire_geos.py first.")
    return gpd.read_file(path).to_crs(GRID_CRS)


def make_grid(
    fire_key: str,
    size_m: int = GRID_TILE_SIZE_M,
    buffer_km: float = BBOX_BUFFER_KM,
) -> gpd.GeoDataFrame:
    """
    Canonical tile grid for one fire.

    Returns a GeoDataFrame in GRID_CRS with one row per lattice tile within
    ``buffer_km`` of the perimeter:
      tile_id              a{size}_{ix}_{iy}, global lattice indices
      ix, iy               lattice indices (iy grows northward)
      frac_in_perimeter    share of tile area inside the MTBS perimeter, 0–1
      inside_perimeter     frac_in_perimeter >= 0.5
      dist_to_perimeter_m  distance from the tile to the perimeter (0 if they touch)
      centroid_lon/lat   tile centre in EPSG:4326
      geometry           the square tile in GRID_CRS
    """
    _check_size(size_m)
    perimeter = load_perimeter(fire_key)
    shape = perimeter.geometry.union_all()

    minx, miny, maxx, maxy = shape.bounds
    buf = buffer_km * 1000
    ix0, iy0, ix1, iy1 = snap_bounds((minx - buf, miny - buf, maxx + buf, maxy + buf), size_m)

    ix, iy = np.meshgrid(np.arange(ix0, ix1), np.arange(iy0, iy1), indexing="xy")
    ix, iy = ix.ravel(), iy.ravel()
    x0 = GRID_ORIGIN_M + size_m * ix
    y0 = GRID_ORIGIN_M + size_m * iy
    geoms = shapely.box(x0, y0, x0 + size_m, y0 + size_m)

    shapely.prepare(shape)
    dist = shapely.distance(geoms, shape)
    keep = dist <= buf
    ix, iy, x0, y0, geoms, dist = ix[keep], iy[keep], x0[keep], y0[keep], geoms[keep], dist[keep]

    frac = shapely.area(shapely.intersection(geoms, shape)) / float(size_m * size_m)
    frac = np.clip(frac, 0.0, 1.0)

    centroids = gpd.GeoSeries(shapely.points(x0 + size_m / 2, y0 + size_m / 2), crs=GRID_CRS).to_crs(4326)

    grid = gpd.GeoDataFrame(
        {
            "tile_id": [tile_id(a, b, size_m) for a, b in zip(ix, iy)],
            "ix": ix.astype("int32"),
            "iy": iy.astype("int32"),
            "frac_in_perimeter": frac,
            "inside_perimeter": frac >= 0.5,
            "dist_to_perimeter_m": dist,
            "centroid_lon": centroids.x.to_numpy(),
            "centroid_lat": centroids.y.to_numpy(),
        },
        geometry=geoms,
        crs=GRID_CRS,
    )
    return grid[GRID_COLUMNS]


def subdivide_grid(
    fire_key: str,
    size_m: int,
    parent_size_m: int = GRID_TILE_SIZE_M,
) -> gpd.GeoDataFrame:
    """
    A finer level made by splitting every tile of the ``parent_size_m`` grid into
    its (parent/size)^2 children (decision 001: "subdivide the 480 m grid rather
    than building separate rings"), so the two levels cover the same ground and
    every parent has all its children. Columns as make_grid; each child's
    frac_in_perimeter, inside_perimeter and dist_to_perimeter_m are its own.
    """
    _check_size(size_m)
    if parent_size_m % size_m or parent_size_m == size_m:
        raise ValueError(f"{size_m} m tiles do not subdivide {parent_size_m} m tiles")
    r = parent_size_m // size_m
    parent = load_grid(fire_key, parent_size_m)
    shape = load_perimeter(fire_key).geometry.union_all()

    dx, dy = np.meshgrid(np.arange(r), np.arange(r), indexing="xy")
    ix = (parent["ix"].to_numpy()[:, None] * r + dx.ravel()[None, :]).ravel()
    iy = (parent["iy"].to_numpy()[:, None] * r + dy.ravel()[None, :]).ravel()
    x0 = GRID_ORIGIN_M + size_m * ix
    y0 = GRID_ORIGIN_M + size_m * iy
    geoms = shapely.box(x0, y0, x0 + size_m, y0 + size_m)

    shapely.prepare(shape)
    dist = shapely.distance(geoms, shape)
    frac = np.clip(shapely.area(shapely.intersection(geoms, shape)) / float(size_m * size_m), 0.0, 1.0)
    centroids = gpd.GeoSeries(shapely.points(x0 + size_m / 2, y0 + size_m / 2), crs=GRID_CRS).to_crs(4326)

    grid = gpd.GeoDataFrame(
        {
            "tile_id": [tile_id(a, b, size_m) for a, b in zip(ix, iy)],
            "ix": ix.astype("int32"),
            "iy": iy.astype("int32"),
            "frac_in_perimeter": frac,
            "inside_perimeter": frac >= 0.5,
            "dist_to_perimeter_m": dist,
            "centroid_lon": centroids.x.to_numpy(),
            "centroid_lat": centroids.y.to_numpy(),
        },
        geometry=geoms,
        crs=GRID_CRS,
    )
    grid = grid.sort_values(["iy", "ix"], kind="stable").reset_index(drop=True)[GRID_COLUMNS]
    check_nesting(grid, parent, size_m, parent_size_m)
    return grid


def check_nesting(child: gpd.GeoDataFrame, parent: gpd.GeoDataFrame, size_m: int, parent_size_m: int) -> None:
    """Every parent has exactly (parent/size)^2 children, every child has a parent, and they tile it exactly."""
    r = parent_size_m // size_m
    px, py = parent_index(child["ix"].to_numpy(), child["iy"].to_numpy(), size_m, parent_size_m)
    pid = pd.Series([tile_id(a, b, parent_size_m) for a, b in zip(px, py)])
    assert child["tile_id"].is_unique, "duplicate child tiles"
    counts = pid.value_counts()
    assert set(counts.index) == set(parent["tile_id"]), "children and parents do not cover the same tiles"
    assert (counts == r * r).all(), f"a parent has other than {r * r} children"
    # Area: the children's union is each parent exactly (sum of child areas = parent area, all inside it).
    pgeom = parent.set_index("tile_id").geometry.loc[pid].to_numpy()
    assert np.allclose(shapely.area(shapely.intersection(child.geometry.to_numpy(), pgeom)), size_m * size_m), \
        "a child is not wholly inside its parent"


def grid_to_crs(grid: gpd.GeoDataFrame, crs, max_segment_m: float | None = None) -> gpd.GeoDataFrame:
    """
    Tile polygons in another CRS (UTM for 10 m embeddings, 4326 for GEE).

    A square in Albers is a slightly rotated quadrilateral in UTM; reprojecting
    the four corners is exact to well under a millimetre at 480 m. Pass
    ``max_segment_m`` to densify edges first if a target CRS is strongly curved.
    Assign native pixels to tiles by pixel centre (see decision 001), not by
    clipping these polygons.
    """
    out = grid
    if max_segment_m:
        out = grid.copy()
        out["geometry"] = out.geometry.segmentize(max_segment_m)
    return out.to_crs(crs)


def grid_path(fire_key: str, size_m: int = GRID_TILE_SIZE_M) -> Path:
    return GRID_DIR / f"{fire_key}_a{size_m}.parquet"


def load_grid(fire_key: str, size_m: int = GRID_TILE_SIZE_M) -> gpd.GeoDataFrame:
    path = grid_path(fire_key, size_m)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run: python src/grid.py --fire {fire_key} --size {size_m}")
    return gpd.read_parquet(path)


# ---------------------------------------------------------------------------
# Check: tile edges fall on MTBS pixel edges
# ---------------------------------------------------------------------------
def mtbs_rasters(fire_key: str) -> dict[str, Path]:
    folder = DATA_ROOT / "raw" / "mtbs_fire_severity" / FIRE_EVENT_IDS[fire_key]
    return {s: next(folder.glob(f"*_{s}.tif")) for s in ("dnbr", "rdnbr", "dnbr6")}


def check_mtbs_alignment(grid: gpd.GeoDataFrame, fire_key: str, size_m: int = GRID_TILE_SIZE_M) -> dict:
    """
    Assert that every tile edge lies exactly on a pixel edge of each MTBS raster
    for the fire, in the same CRS. Returns raster coverage stats for the report.

    Checks, per raster: CRS equals GRID_CRS; pixels are square GRID_PIXEL_M,
    unrotated; and for every tile, the pixel offsets of its corners are integers
    and the window is exactly (size_m / GRID_PIXEL_M)^2 pixels.
    """
    from pyproj import CRS

    n = size_m // GRID_PIXEL_M
    xmin, ymin, xmax, ymax = (np.array(v) for v in zip(*grid.geometry.bounds.to_numpy()))
    for suffix, path in mtbs_rasters(fire_key).items():
        with rasterio.open(path) as src:
            t = src.transform
            assert CRS.from_wkt(src.crs.to_wkt()).equals(CRS(GRID_CRS), ignore_axis_order=True), \
                f"{path.name}: CRS is not {GRID_CRS}"
            assert (t.a, t.e, t.b, t.d) == (GRID_PIXEL_M, -GRID_PIXEL_M, 0, 0), \
                f"{path.name}: unexpected pixel geometry {t}"
            col0 = (xmin - t.c) / GRID_PIXEL_M
            col1 = (xmax - t.c) / GRID_PIXEL_M
            row0 = (t.f - ymax) / GRID_PIXEL_M
            row1 = (t.f - ymin) / GRID_PIXEL_M
            for name, v in (("col0", col0), ("col1", col1), ("row0", row0), ("row1", row1)):
                assert np.array_equal(v, np.round(v)), f"{path.name}: {name} offsets not integer"
            assert np.all(col1 - col0 == n) and np.all(row1 - row0 == n), \
                f"{path.name}: tile windows are not {n} x {n} pixels"

            if suffix == "dnbr":  # all three rasters share one extent; report it once
                covered = (col0 >= 0) & (row0 >= 0) & (col1 <= src.width) & (row1 <= src.height)

    return {"covered": int(covered.sum())}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Build the canonical tile grid (decision 001).")
    parser.add_argument("--fire", choices=list(ALL_FIRES), default=None,
                        help="One fire, held-out and stress fires included (default: the five FIRES).")
    parser.add_argument("--size", type=int, default=GRID_TILE_SIZE_M, help="Tile side in metres (multiple of 30).")
    parser.add_argument("--subdivide-from", type=int, default=None, metavar="SIZE",
                        help="Build --size by splitting the SIZE m grid (e.g. 480) instead of its own ring "
                             "(decision 001, multi-scale levels; #104).")
    parser.add_argument("--check-only", action="store_true", help="Load existing grid files and re-run the check.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing grid files.")
    args = parser.parse_args()

    fires = [args.fire] if args.fire else list(FIRES)
    GRID_DIR.mkdir(parents=True, exist_ok=True)

    rows = []
    for fire_key in fires:
        path = grid_path(fire_key, args.size)
        if args.check_only or (path.exists() and not args.force):
            grid = load_grid(fire_key, args.size)
            logger.info(f"[{fire_key}] loaded {path}")
        else:
            grid = (subdivide_grid(fire_key, args.size, args.subdivide_from) if args.subdivide_from
                    else make_grid(fire_key, args.size))
            grid.to_parquet(path, index=False)
            logger.info(f"[{fire_key}] wrote {path}")

        stats = check_mtbs_alignment(grid, fire_key, args.size)
        n_in = int(grid["inside_perimeter"].sum())
        nx = grid["ix"].nunique()
        ny = grid["iy"].nunique()
        frac, dist = grid["frac_in_perimeter"], grid["dist_to_perimeter_m"]
        rows.append({
            "fire": fire_key,
            "span (cols x rows)": f"{nx} x {ny}",
            "tiles": len(grid),
            "inside": n_in,
            "outside": len(grid) - n_in,
            "clean burned": int((frac >= 1 - 1e-9).sum()),
            "clean control": int(((frac == 0) & (dist >= GRID_TILE_SIZE_M)).sum()),  # 001: >= 480 m at any level
            "in MTBS raster": stats["covered"],
        })
        logger.info(f"[{fire_key}] alignment check passed for dnbr, rdnbr, dnbr6")

    print()
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
