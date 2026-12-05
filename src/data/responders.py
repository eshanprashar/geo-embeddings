"""
responders.py — responders' burn severity maps on the a480 grid (#120, decision 020).

Two rapid post-fire labels for Camp (`RESPONDER_LABELS` in constants):

  sbs   BAER soil burn severity: 20 m, EPSG:26910, classes 1–4 (BARC from Sentinel-2
        dNBR, field-adjusted; published 2018-11-21). Exported from the USFS image service
        (`exportImage` with the catalog item locked, native grid, nearest neighbour) into
        data/raw/responders/{fire}/sbs.tif.
  ravg  RAVG initial assessment (Landsat 8, 2017-12-07 → 2018-12-10), the per-fire bundle
        from the Burn Severity Portal, downloaded by hand into
        data/raw/responders/{fire}/ravg_bundle/: continuous CBI (from RdNBR), dNBR and the
        bundle's CBI-4 classes, 30 m, EPSG:5070 on the MTBS lattice.

Gridding follows decision 001's centre-in rule: valid pixel centres are transformed into
EPSG:5070 and assigned to tile (floor((x − 15)/480), floor((y − 15)/480)). One row per grid
tile in data/processed/responders/{fire}_{label}_a480.parquet:

  sbs   fire_key, tile_id, n_pixels, class_mean, share_mod_high (classes 3–4),
        share_burned (classes 2–4), n_c1 … n_c4. Valid = classes 1–4.
  ravg  the same, plus cbi_mean, dnbr_mean, n_dnbr. Valid = CBI not nodata; n_pixels counts
        them (inside and outside RAVG's perimeter); shares are of n_pixels (class 0 outside
        the perimeter and 9 unmappable count as not burned); class_mean is over classes 1–4.

`--check-tile` recomputes one tile by a different route (the tile polygon from the grid
file, a raster window, and a point-in-polygon test on the pixel centres) and asserts the
counts and means match.

Usage (from the project root):
  python src/data/responders.py --download            # export SBS (RAVG's bundle is by hand), then grid both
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
CONTINUOUS = ["cbi", "dnbr"]   # RAVG bundle layers averaged per tile


def raw_paths(fire: str, label: str) -> dict[str, Path]:
    """Layer → file. SBS: one class raster; RAVG: the bundle's class, CBI and dNBR rasters."""
    cfg = RESPONDER_LABELS[label]
    if "bundle" not in cfg:
        return {"cls": RESPONDERS_RAW_DIR / fire / f"{label}.tif"}
    d, pre = cfg["bundle"][fire], cfg["prefix"][fire]
    return {k: d / f"{pre}_{v}.tif" for k, v in cfg["layers"].items()}


def out_path(fire: str, label: str) -> Path:
    return RESPONDERS_DIR / f"{fire}_{label}_a480.parquet"


# ---------------------------------------------------------------------------
# Download (SBS only; RAVG's bundle is downloaded by hand)
# ---------------------------------------------------------------------------
def item_info(label: str, fire: str) -> dict:
    cfg = RESPONDER_LABELS[label]
    r = requests.get(f"{cfg['service']}/{cfg['raster_id'][fire]}/info", params={"f": "json"}, timeout=60)
    r.raise_for_status()
    return r.json()


def download(fire: str, label: str, force: bool = False) -> None:
    cfg = RESPONDER_LABELS[label]
    path = raw_paths(fire, label)["cls"]
    if "service" not in cfg:
        logger.info(f"{label}: no service; the bundle is downloaded by hand ({path.parent})")
        return
    if path.exists() and not force:
        logger.info(f"{label}: {path} exists (use --force to re-export)")
        return
    info = item_info(label, fire)
    if info["pixelSizeX"] != cfg["pixel_m"]:
        raise ValueError(f"{label}: service pixel {info['pixelSizeX']} m, expected {cfg['pixel_m']} m")
    wkid = info["extent"]["spatialReference"]["wkid"]
    ext = info["extent"]  # the item's whole extent (it covers the fire)
    x0, y0, x1, y1 = ext["xmin"], ext["ymin"], ext["xmax"], ext["ymax"]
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
    with rasterio.open(path) as src:
        if abs(src.transform.c - x0) > 1e-3 or abs(src.transform.f - y1) > 1e-3:
            raise ValueError(f"{label}: origin ({src.transform.c}, {src.transform.f}) differs from the requested box")


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------
def raster_crs(label: str, src) -> str:
    """The configured CRS; the file's own CRS must agree when it has one (ESRI exports may carry WKT only)."""
    cfg = RESPONDER_LABELS[label]
    if src.crs is not None:
        epsg = src.crs.to_epsg()
        if epsg is None and "Albers" in src.crs.to_wkt() and cfg["crs"] == "EPSG:5070":
            epsg = 5070  # ESRI:102039 is parameter-identical to EPSG:5070 (decision 001)
        if epsg is not None and f"EPSG:{epsg}" != cfg["crs"]:
            raise ValueError(f"{label}: file CRS EPSG:{epsg}, expected {cfg['crs']}")
    return cfg["crs"]


def read_layers(fire: str, label: str, window=None) -> tuple[dict[str, np.ndarray], np.ndarray, object, str]:
    """
    Layers (cls, and cbi / dnbr for RAVG), the valid mask, transform and CRS. Checks the native
    pixel size, north-up, the MTBS lattice for EPSG:5070 rasters, and that a bundle's layers
    share one grid. RAVG: valid = CBI not nodata; dNBR is NaN where it is nodata (3 such pixels
    have a valid CBI).
    """
    cfg = RESPONDER_LABELS[label]
    paths = raw_paths(fire, label)
    missing = [str(p) for p in paths.values() if not p.exists()]
    if missing:
        raise SystemExit(f"{label}: missing {missing}" + ("" if "bundle" in cfg else ": run with --download"))
    layers, grid0 = {}, None
    for k, p in paths.items():
        with rasterio.open(p) as src:
            t, crs = src.transform, raster_crs(label, src)
            if abs(t.a - cfg["pixel_m"]) > 1e-6 or abs(t.e + cfg["pixel_m"]) > 1e-6 or t.b or t.d:
                raise ValueError(f"{label}/{k}: transform {t} is not {cfg['pixel_m']} m north-up")
            if crs == GRID_CRS and ((t.c - GRID_ORIGIN_M) % 30 or (t.f - GRID_ORIGIN_M) % 30):
                raise ValueError(f"{label}/{k}: corners not at 15 m mod 30 (MTBS lattice): {t.c}, {t.f}")
            if grid0 is None:
                grid0 = (t, src.shape)
            elif (t, src.shape) != grid0:
                raise ValueError(f"{label}/{k}: grid {t} {src.shape} differs from {grid0}")
            if window is not None and (window.col_off < 0 or window.row_off < 0
                                       or window.col_off + window.width > src.width
                                       or window.row_off + window.height > src.height):
                raise ValueError(f"{label}/{k}: window {window} leaves the raster")
            # No fill_value and not boundless: with fill_value, rasterio (1.5) replaces pixels equal to
            # the file's nodata tag, and RAVG's dNBR tag (0) is wrong (real 0s inside the fire).
            layers[k] = src.read(1, window=window)
            out_t = src.window_transform(window) if window is not None else t
    if "nodata" in cfg:
        nd = cfg["nodata"]
        valid = layers["cbi"] != nd
        layers["dnbr"] = np.where(valid & (layers["dnbr"] != nd), layers["dnbr"], np.nan).astype(float)
        layers["cbi"] = np.where(valid, layers["cbi"], np.nan).astype(float)
    else:
        valid = np.isin(layers["cls"], CLASSES)
    return layers, valid, out_t, crs


# ---------------------------------------------------------------------------
# Grid
# ---------------------------------------------------------------------------
def add_shares(df: pd.DataFrame) -> pd.DataFrame:
    """class_mean over classes 1–4; shares of n_pixels (NaN when there are no pixels)."""
    c = df[[f"n_c{k}" for k in CLASSES]].to_numpy(float)
    n = df["n_pixels"].to_numpy(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        df["class_mean"] = (c * np.array(CLASSES)).sum(axis=1) / c.sum(axis=1)
        df["share_mod_high"] = c[:, 2:].sum(axis=1) / n
        df["share_burned"] = c[:, 1:].sum(axis=1) / n
    return df


def grid_label(fire: str, label: str) -> pd.DataFrame:
    grid = load_grid(fire)
    layers, valid, t, crs = read_layers(fire, label)
    rows, cols = np.nonzero(valid)
    x = t.c + (cols + 0.5) * t.a
    y = t.f + (rows + 0.5) * t.e
    if crs != GRID_CRS:
        x, y = Transformer.from_crs(crs, GRID_CRS, always_xy=True).transform(x, y)
    px = pd.DataFrame({"ix": np.floor((np.asarray(x) - GRID_ORIGIN_M) / GRID_TILE_SIZE_M).astype(np.int64),
                       "iy": np.floor((np.asarray(y) - GRID_ORIGIN_M) / GRID_TILE_SIZE_M).astype(np.int64),
                       "cls": layers["cls"][rows, cols]})
    cont = [k for k in CONTINUOUS if k in layers]
    for k in cont:
        px[k] = layers[k][rows, cols]
    g = px.groupby(["ix", "iy"])
    agg = pd.DataFrame({"n_pixels": g.size()})
    cls_counts = (px[px["cls"].isin(CLASSES)].groupby(["ix", "iy", "cls"]).size()
                  .unstack("cls", fill_value=0).reindex(columns=CLASSES, fill_value=0))
    cls_counts.columns = [f"n_c{k}" for k in CLASSES]
    agg = agg.join(cls_counts)
    for k in cont:
        agg[f"{k}_mean"] = g[k].mean()
    if "dnbr" in cont:
        agg["n_dnbr"] = g["dnbr"].count()
    out = grid[["tile_id", "ix", "iy"]].merge(agg.reset_index(), on=["ix", "iy"], how="left")
    count_cols = ["n_pixels"] + [f"n_c{k}" for k in CLASSES] + (["n_dnbr"] if "dnbr" in cont else [])
    out[count_cols] = out[count_cols].fillna(0).astype(int)
    out = add_shares(out)
    out.insert(0, "fire_key", fire)
    cols = (["fire_key", "tile_id", "n_pixels", "class_mean", "share_mod_high", "share_burned"]
            + [f"{k}_mean" for k in cont] + (["n_dnbr"] if "dnbr" in cont else []) + [f"n_c{k}" for k in CLASSES])
    out = out[cols]
    n_in, exp = int(out["n_pixels"].sum()), RESPONDER_LABELS[label]["expected"]
    logger.info(f"{label}: {len(px):,} valid pixels, {n_in:,} in the grid ({len(px) - n_in:,} outside the ring); "
                f"{(out['n_pixels'] > 0).sum():,} tiles with any, "
                f"{(out['n_pixels'] >= GRID_COVERAGE_MIN * exp).sum():,} covered (>= {GRID_COVERAGE_MIN:.0%} of {exp})")
    return out


def write(df: pd.DataFrame, fire: str, label: str) -> Path:
    cfg = RESPONDER_LABELS[label]
    source = (f"{cfg['service']} item {cfg['raster_id'][fire]}" if "service" in cfg
              else f"RAVG bundle {cfg['prefix'][fire]} ({', '.join(cfg['layers'].values())})")
    table = pa.Table.from_pandas(df, preserve_index=False)
    meta = {**(table.schema.metadata or {}),
            b"label": label.encode(), b"source": source.encode(), b"dates": cfg["dates"][fire].encode(),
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
    raster's CRS), every pixel centre in it transformed to EPSG:5070, point-in-polygon on the
    tile geometry. Counts per class and the continuous means must equal the gridded row.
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
    with rasterio.open(raw_paths(fire, label)["cls"]) as src:
        crs = raster_crs(label, src)
        bx, by = Transformer.from_crs(GRID_CRS, crs, always_xy=True).transform(*np.array(poly.exterior.coords).T)
        p = cfg["pixel_m"]
        win = from_bounds(min(bx) - p, min(by) - p, max(bx) + p, max(by) + p, src.transform).round_offsets().round_lengths()
    layers, valid, t, _ = read_layers(fire, label, window=win)
    rr, cc = np.mgrid[0:valid.shape[0], 0:valid.shape[1]]
    x, y = t * (cc + 0.5, rr + 0.5)
    x, y = Transformer.from_crs(crs, GRID_CRS, always_xy=True).transform(x.ravel(), y.ravel())
    keep = shapely.contains_xy(poly, x, y) & valid.ravel()
    cls = layers["cls"].ravel()[keep]
    by_hand = {"n_pixels": int(keep.sum()), **{f"n_c{k}": int((cls == k).sum()) for k in CLASSES}}
    for k in CONTINUOUS:
        if k in layers:
            v = layers[k].ravel()[keep]
            by_hand[f"{k}_mean"] = float(np.nanmean(v))
            if k == "dnbr":
                by_hand["n_dnbr"] = int(np.isfinite(v).sum())
    row = df.set_index("tile_id").loc[tile]
    bad = [k for k, v in by_hand.items() if not np.isclose(v, row[k], rtol=0, atol=1e-6)]
    vals, cnt = np.unique(layers["cls"].ravel()[shapely.contains_xy(poly, x, y)], return_counts=True)
    logger.info(f"{label} check {tile}: class codes in the polygon {dict(zip(vals.tolist(), cnt.tolist()))}; by hand "
                + ", ".join(f"{k} {v:.6g}" for k, v in by_hand.items()))
    if bad:
        raise AssertionError(f"{label} {tile}: {bad} differ: by hand {by_hand} vs gridded {row[bad].to_dict()}")
    logger.info(f"  {label} {tile}: OK (counts and means match the gridded row)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Responders' burn severity maps on the a480 grid (#120, decision 020).")
    parser.add_argument("--fire", nargs="+", default=FIRES, choices=FIRES)
    parser.add_argument("--labels", nargs="+", default=list(RESPONDER_LABELS), choices=list(RESPONDER_LABELS))
    parser.add_argument("--download", action="store_true", help="export SBS from the image service")
    parser.add_argument("--force", action="store_true", help="re-export a raster that exists")
    parser.add_argument("--check-tile", default=None, help="tile_id or 'auto': recompute one tile by a second route")
    args = parser.parse_args()

    for fire in args.fire:
        for label in args.labels:
            if args.download:
                download(fire, label, force=args.force)
            df = grid_label(fire, label)
            write(df, fire, label)
            if args.check_tile:
                check_tile(fire, label, df, args.check_tile)


if __name__ == "__main__":
    main()
