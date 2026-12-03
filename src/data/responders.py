"""
responders.py — responders' burn severity maps on the a480 grid (#120, decision 020).

Two rapid post-fire labels for Camp, exported from USFS image services
(`RESPONDER_LABELS` in constants):

  sbs   BAER soil burn severity: 20 m, EPSG:26910, classes 1–4 (BARC from Sentinel-2
        dNBR, field-adjusted; published 2018-11-21)
  ravg  RAVG initial assessment, 2018 national CBI-4 mosaic: 30 m, EPSG:5070 on the
        MTBS lattice, classes 1–4 (0 outside perimeter, 9 unmappable)

Each raster is exported at its native grid with nearest neighbour (`exportImage`
with the catalog item locked) into data/raw/responders/{fire}/{label}.tif. The export's
pixel size and lattice are checked against the service's own item info.

Gridding follows decision 001's centre-in rule: valid pixel centres (classes 1–4) are
transformed into EPSG:5070 and assigned to tile (floor((x − 15)/480), floor((y − 15)/480)).
One row per grid tile in data/processed/responders/{fire}_{label}_a480.parquet:

  fire_key, tile_id, n_pixels, n_c1 … n_c4, class_mean, share_mod_high (classes 3–4),
  share_burned (classes 2–4)

`--check-tile` recomputes one tile by a different route (the tile polygon from the grid
file, a raster window, and a point-in-polygon test on the pixel centres) and asserts the
counts match.

Usage (from the project root):
  python src/data/responders.py --download            # export both rasters, then grid them
  python src/data/responders.py --check-tile auto     # grid + hand check of one full tile per label
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import rasterio
import requests
import shapely
from pyproj import Transformer
from rasterio.windows import from_bounds

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (  # noqa: E402
    GRID_CRS, GRID_ORIGIN_M, GRID_TILE_SIZE_M, GRID_COVERAGE_MIN,
    RESPONDER_LABELS, RESPONDER_VALID_CLASSES, RESPONDERS_DIR, RESPONDERS_RAW_DIR,
)
from grid import load_grid  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

FIRES = ["camp_fire"]          # decision 020: Camp only
CLASSES = list(RESPONDER_VALID_CLASSES)
MARGIN_M = 960                 # export margin around the grid (two tiles)


def raw_path(fire: str, label: str) -> Path:
    return RESPONDERS_RAW_DIR / fire / f"{label}.tif"


def out_path(fire: str, label: str) -> Path:
    return RESPONDERS_DIR / f"{fire}_{label}_a480.parquet"


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
def item_info(label: str, fire: str) -> dict:
    cfg = RESPONDER_LABELS[label]
    r = requests.get(f"{cfg['service']}/{cfg['raster_id'][fire]}/info", params={"f": "json"}, timeout=60)
    r.raise_for_status()
    return r.json()


def export_bounds(label: str, fire: str, info: dict) -> tuple[float, float, float, float]:
    """
    Export box on the item's own pixel lattice. SBS: the item's whole extent (it covers
    the fire). RAVG (a national mosaic): Camp's grid bounds plus a margin, snapped outwards.
    """
    cfg = RESPONDER_LABELS[label]
    ext, p = info["extent"], cfg["pixel_m"]
    if label == "sbs":
        return ext["xmin"], ext["ymin"], ext["xmax"], ext["ymax"]
    ox, oy = info["origin"]["x"], info["origin"]["y"]
    xmin, ymin, xmax, ymax = load_grid(fire).total_bounds
    snap = lambda v, o, up: o + p * (np.ceil if up else np.floor)((v - o) / p)  # noqa: E731
    return (snap(xmin - MARGIN_M, ox, False), snap(ymin - MARGIN_M, oy, False),
            snap(xmax + MARGIN_M, ox, True), snap(ymax + MARGIN_M, oy, True))


def download(fire: str, label: str, force: bool = False) -> Path:
    path = raw_path(fire, label)
    if path.exists() and not force:
        logger.info(f"{label}: {path} exists (use --force to re-export)")
        check_raster(fire, label)
        return path
    cfg = RESPONDER_LABELS[label]
    info = item_info(label, fire)
    if info["pixelSizeX"] != cfg["pixel_m"]:
        raise ValueError(f"{label}: service pixel {info['pixelSizeX']} m, expected {cfg['pixel_m']} m")
    wkid = info["extent"]["spatialReference"]["wkid"]
    x0, y0, x1, y1 = export_bounds(label, fire, info)
    w, h = round((x1 - x0) / cfg["pixel_m"]), round((y1 - y0) / cfg["pixel_m"])
    params = {
        "bbox": f"{x0},{y0},{x1},{y1}", "bboxSR": wkid, "imageSR": wkid, "size": f"{w},{h}",
        "format": "tiff", "pixelType": "U8", "interpolation": "RSP_NearestNeighbor",
        "mosaicRule": json.dumps({"mosaicMethod": "esriMosaicLockRaster",
                                  "lockRasterIds": [cfg["raster_id"][fire]]}),
        "f": "image",
    }
    logger.info(f"{label}: exportImage {w} × {h} px at {cfg['pixel_m']} m (wkid {wkid})")
    r = requests.get(f"{cfg['service']}/exportImage", params=params, timeout=600)
    r.raise_for_status()
    if not r.content.startswith((b"II*\x00", b"MM\x00*")):
        raise RuntimeError(f"{label}: exportImage did not return a GeoTIFF: {r.content[:300]!r}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    check_raster(fire, label, (x0, y0, x1, y1))
    return path


def check_raster(fire: str, label: str, bounds: tuple[float, float, float, float] | None = None) -> None:
    """The export keeps the native pixel size, lattice and CRS (no resampling)."""
    cfg = RESPONDER_LABELS[label]
    with rasterio.open(raw_path(fire, label)) as src:
        t = src.transform
        if (abs(t.a - cfg["pixel_m"]) > 1e-6 or abs(t.e + cfg["pixel_m"]) > 1e-6 or t.b or t.d):
            raise ValueError(f"{label}: transform {t} is not {cfg['pixel_m']} m north-up")
        if bounds is not None and (abs(t.c - bounds[0]) > 1e-3 or abs(t.f - bounds[3]) > 1e-3):
            raise ValueError(f"{label}: origin ({t.c}, {t.f}) differs from the requested box {bounds}")
        if label == "ravg" and ((t.c - GRID_ORIGIN_M) % 30 or (t.f - GRID_ORIGIN_M) % 30):
            raise ValueError(f"ravg: corners not at 15 m mod 30 (MTBS lattice): {t.c}, {t.f}")
        vals, counts = np.unique(src.read(1), return_counts=True)
        logger.info(f"{label}: {src.width} × {src.height} px, CRS {src.crs.to_string() if src.crs else None}, "
                    f"values {dict(zip(vals.tolist(), counts.tolist()))}")


# ---------------------------------------------------------------------------
# Grid
# ---------------------------------------------------------------------------
def raster_crs(fire: str, label: str, src) -> str:
    """The configured CRS; the file's own CRS must agree when it has one (ESRI exports may carry WKT only)."""
    cfg = RESPONDER_LABELS[label]
    if src.crs is not None:
        epsg = src.crs.to_epsg()
        if label == "ravg" and epsg is None and "Albers" in src.crs.to_wkt():
            epsg = 5070  # ESRI:102039 is parameter-identical to EPSG:5070 (decision 001)
        if epsg is not None and f"EPSG:{epsg}" != cfg["crs"]:
            raise ValueError(f"{label}: file CRS EPSG:{epsg}, expected {cfg['crs']}")
    return cfg["crs"]


def pixel_centres(fire: str, label: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """EPSG:5070 centres and classes of the valid pixels."""
    with rasterio.open(raw_path(fire, label)) as src:
        a, t, crs = src.read(1), src.transform, raster_crs(fire, label, src)
    rows, cols = np.nonzero(np.isin(a, CLASSES))
    x = t.c + (cols + 0.5) * t.a
    y = t.f + (rows + 0.5) * t.e
    if crs != GRID_CRS:
        x, y = Transformer.from_crs(crs, GRID_CRS, always_xy=True).transform(x, y)
    return np.asarray(x), np.asarray(y), a[rows, cols]


def summarise(counts: pd.DataFrame) -> pd.DataFrame:
    """counts: n_c1 … n_c4 per tile → n_pixels, class_mean and shares (NaN when n_pixels = 0)."""
    c = counts[[f"n_c{k}" for k in CLASSES]].to_numpy(float)
    n = c.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = pd.DataFrame({
            "n_pixels": n.astype(int),
            "class_mean": (c * np.array(CLASSES)).sum(axis=1) / n,
            "share_mod_high": c[:, 2:].sum(axis=1) / n,
            "share_burned": c[:, 1:].sum(axis=1) / n,
        }, index=counts.index)
    return out


def grid_label(fire: str, label: str) -> pd.DataFrame:
    grid = load_grid(fire)
    x, y, cls = pixel_centres(fire, label)
    ix = np.floor((x - GRID_ORIGIN_M) / GRID_TILE_SIZE_M).astype(np.int64)
    iy = np.floor((y - GRID_ORIGIN_M) / GRID_TILE_SIZE_M).astype(np.int64)
    px = pd.DataFrame({"ix": ix, "iy": iy, "cls": cls})
    counts = (px.groupby(["ix", "iy", "cls"]).size().unstack("cls", fill_value=0)
              .reindex(columns=CLASSES, fill_value=0))
    counts.columns = [f"n_c{k}" for k in CLASSES]
    g = grid[["tile_id", "ix", "iy"]].merge(counts.reset_index(), on=["ix", "iy"], how="left")
    g[counts.columns] = g[counts.columns].fillna(0).astype(int)
    out = pd.concat([g[["tile_id"]], summarise(g[counts.columns]), g[counts.columns]], axis=1)
    out.insert(0, "fire_key", fire)
    n_in = int(out["n_pixels"].sum())
    logger.info(f"{label}: {len(cls):,} valid pixels, {n_in:,} in the grid "
                f"({len(cls) - n_in:,} outside the ring); "
                f"{(out['n_pixels'] > 0).sum():,} tiles with any, "
                f"{(out['n_pixels'] >= GRID_COVERAGE_MIN * RESPONDER_LABELS[label]['expected']).sum():,} covered "
                f"(>= {GRID_COVERAGE_MIN:.0%} of {RESPONDER_LABELS[label]['expected']})")
    return out


def write(df: pd.DataFrame, fire: str, label: str) -> Path:
    cfg = RESPONDER_LABELS[label]
    table = pa.Table.from_pandas(df, preserve_index=False)
    meta = {**(table.schema.metadata or {}),
            b"label": label.encode(), b"service": cfg["service"].encode(),
            b"raster_id": str(cfg["raster_id"][fire]).encode(), b"dates": cfg["dates"][fire].encode(),
            b"expected_n": str(cfg["expected"]).encode(), b"decision": b"020"}
    path = out_path(fire, label)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table.replace_schema_metadata(meta), path)
    logger.info(f"Wrote {path}")
    return path


# ---------------------------------------------------------------------------
# One-tile check by a second route
# ---------------------------------------------------------------------------
def check_tile(fire: str, label: str, df: pd.DataFrame, tile: str) -> None:
    """
    Recompute one tile from the grid polygon: window of the raster around the tile (in the
    raster's CRS), every pixel centre in it transformed to EPSG:5070, point-in-polygon on
    the tile geometry. Counts per class must equal the gridded row.
    """
    cfg = RESPONDER_LABELS[label]
    grid = load_grid(fire)
    if tile == "auto":  # a full tile inside the perimeter with the most mixed classes
        full = df["n_pixels"] >= GRID_COVERAGE_MIN * cfg["expected"]
        inside = grid["inside_perimeter"].to_numpy(bool)
        mix = (df[[f"n_c{k}" for k in CLASSES]] > 0).sum(axis=1)
        cand = df[full & inside].assign(mix=mix).sort_values(["mix", "tile_id"], ascending=[False, True])
        tile = cand["tile_id"].iloc[0]
    poly = grid.loc[grid["tile_id"] == tile, "geometry"].iloc[0]
    with rasterio.open(raw_path(fire, label)) as src:
        crs = raster_crs(fire, label, src)
        to_r = Transformer.from_crs(GRID_CRS, crs, always_xy=True)
        bx, by = to_r.transform(*np.array(poly.exterior.coords).T)
        p = cfg["pixel_m"]
        win = from_bounds(min(bx) - p, min(by) - p, max(bx) + p, max(by) + p, src.transform).round_offsets().round_lengths()
        a = src.read(1, window=win, boundless=True, fill_value=0)
        t = src.window_transform(win)
    rr, cc = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    x, y = t * (cc + 0.5, rr + 0.5)
    x, y = Transformer.from_crs(crs, GRID_CRS, always_xy=True).transform(x.ravel(), y.ravel())
    inside = shapely.contains_xy(poly, x, y)
    v = a.ravel()[inside]
    by_hand = {f"n_c{k}": int((v == k).sum()) for k in CLASSES}
    row = df.set_index("tile_id").loc[tile]
    gridded = {k: int(row[k]) for k in by_hand}
    vals, cnt = np.unique(v, return_counts=True)
    logger.info(f"{label} check {tile}: {inside.sum()} pixel centres in the polygon, "
                f"values {dict(zip(vals.tolist(), cnt.tolist()))}")
    logger.info(f"  by hand {by_hand}  gridded {gridded}  class_mean {row['class_mean']:.4f}  "
                f"share_burned {row['share_burned']:.4f}")
    if by_hand != gridded:
        raise AssertionError(f"{label} {tile}: by hand {by_hand} != gridded {gridded}")
    logger.info(f"  {label} {tile}: OK")


def main() -> None:
    parser = argparse.ArgumentParser(description="Responders' burn severity maps on the a480 grid (#120, decision 020).")
    parser.add_argument("--fire", nargs="+", default=FIRES, choices=FIRES)
    parser.add_argument("--labels", nargs="+", default=list(RESPONDER_LABELS), choices=list(RESPONDER_LABELS))
    parser.add_argument("--download", action="store_true", help="export the rasters from the image services")
    parser.add_argument("--force", action="store_true", help="re-export rasters that exist")
    parser.add_argument("--check-tile", default=None, help="tile_id or 'auto': recompute one tile by a second route")
    args = parser.parse_args()

    for fire in args.fire:
        for label in args.labels:
            if args.download:
                download(fire, label, force=args.force)
            elif not raw_path(fire, label).exists():
                raise SystemExit(f"{raw_path(fire, label)} missing: run with --download")
            else:
                check_raster(fire, label)
            df = grid_label(fire, label)
            write(df, fire, label)
            if args.check_tile:
                check_tile(fire, label, df, args.check_tile)


if __name__ == "__main__":
    main()
