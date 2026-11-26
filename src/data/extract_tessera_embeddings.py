"""
extract_tessera_embeddings.py — TESSERA embeddings on the canonical a480 grid (#21).

Streams the pinned TESSERA Zarr store (geotessera >= 0.11, anonymous HTTPS, no
tile downloads) over each fire's grid ring and pools the native 10 m pixels into
grid tiles, following decisions 001 (centre-in, unweighted) and 005 (mean, std,
min, max).

How
---
For each (fire, year):
  1. Load the grid (`grid.load_grid`) and its tile footprints in the zone's UTM.
     A grid that spans two UTM zones (Moose, 11/12; #83) is read from each
     zone's array in turn, into the same accumulators. The arrays overlap by
     kilometres at the zone line, so each pixel is taken only from the zone its
     centre lies in (by longitude); single-zone grids take every pixel, as before.
  2. Read the store in strips of rows; each strip covers only the columns that
     hold grid tiles in that band of rows. Strips are fetched ahead on threads.
  3. Per strip: transform pixel centres to EPSG:5070, take
     ix = floor((x - 15) / 480), iy = floor((y - 15) / 480), drop pixels outside
     the grid and invalid pixels (non-finite scale = water / no data, or an
     all-zero vector), and add the rest into per-tile accumulators
     (n, Σx, Σx² in float64; running min / max). Order-independent, so strips
     are just source units to merge.
  4. mean = Σx/n, std = sqrt(max(Σx²/n − mean², 0)) (population), cast to float32.

Output (decision 001 contract + decision 005 statistics), one row per grid tile
in grid order, at data/processed/tessera/{fire}_{year}_a480.parquet
(or data/interim/a480_staging/tessera/... with --staging):
    fire_key       str
    year           int
    tile_id        str
    n_pixels       int                  valid native pixels (0 if none)
    embedding      list<float32>[128]   mean; null if n_pixels == 0
    embedding_std  list<float32>[128]   population std; null if n_pixels < 2
    embedding_min  list<float32>[128]   null if n_pixels == 0
    embedding_max  list<float32>[128]   null if n_pixels == 0
The parquet schema metadata records the dataset (version, variant, store URL,
model, build) and the geotessera version. A summary line per fire-year is
appended to _extract_log.jsonl next to the outputs.

The legacy 500 m files ({fire}_tessera_{year}_500.parquet, TESSERA v1.0 on a
per-fire UTM grid) are never touched.

Usage (from the project root):
    python src/data/extract_tessera_embeddings.py --fire camp_fire --years 2018 --staging --check-tile auto
    python src/data/extract_tessera_embeddings.py --staging                 # every fire, every year
    python src/data/extract_tessera_embeddings.py --fire dixie_fire --years 2020 2022 --force
"""

import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import zarr
from pyproj import Transformer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (
    A480_STAGING_DIR,
    ALL_FIRES,
    FIRES,
    FIRE_YEAR_CONFIG,
    GRID_CRS,
    GRID_ORIGIN_M,
    GRID_TILE_SIZE_M,
    PROCESSED_DIR,
    TESSERA_EXPECTED_PIXELS,
    TESSERA_NUM_BANDS,
    TESSERA_PRODUCTS,
)
from grid import grid_to_crs, load_grid, tile_bounds

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger(__name__)

PRODUCT = "tessera"  # the pinned headline dataset; see TESSERA_PRODUCTS
FULL = 0.9  # coverage report: share of tiles with n_pixels >= FULL × expected
ZARR_CONCURRENCY = 32  # chunk fetches in flight per strip (geotessera uses the same)


# ---------------------------------------------------------------------------
# Store access
# ---------------------------------------------------------------------------
def store_url(product: str = PRODUCT) -> str:
    from geotessera.registry import zarr_store_url

    return zarr_store_url(*TESSERA_PRODUCTS[product])


def utm_zone(lon):
    """UTM zone number of a longitude (scalar or array)."""
    z = np.floor((np.asarray(lon) + 180) / 6).astype(np.int64) + 1
    return int(z) if z.ndim == 0 else z


def tile_lon_ranges(grid) -> np.ndarray:
    """(T, 2) min and max longitude of each tile's footprint."""
    b = grid.to_crs("EPSG:4326").geometry.bounds.to_numpy()
    return b[:, [0, 2]]


def grid_zones(grid) -> list[int]:
    """UTM zones any tile of the grid reaches into, west to east."""
    lon = tile_lon_ranges(grid)
    return list(range(utm_zone(lon[:, 0].min()), utm_zone(lon[:, 1].max()) + 1))


class ZoneReader:
    """The embeddings, scales and coordinates of one UTM zone of the store."""

    def __init__(self, product: str, zone: int):
        from geotessera import __version__ as geotessera_version
        from geotessera.store import zarr_store

        url = store_url(product)
        root = zarr.open_group(zarr_store(url), mode="r")
        grp = root[f"utm{zone:02d}"]
        self.url, self.zone = url, zone
        self.emb = grp["embeddings"]  # int8 [time, band, y, x]
        self.scales = grp["scales"]  # float32 [time, y, x]; NaN / inf = no embedding
        self.xs = grp["x"][:]  # pixel-centre eastings, ascending
        self.ys = grp["y"][:]  # pixel-centre northings, descending
        self.years = [int(t) for t in grp["time"][:]]
        self.crs = grp.attrs["proj:code"]
        self.px = float(grp.attrs["spatial:transform"][0])
        self.chunk = int(self.emb.chunks[-1])
        if self.emb.shape[1] != TESSERA_NUM_BANDS:
            raise ValueError(f"store has {self.emb.shape[1]} bands, expected {TESSERA_NUM_BANDS}")
        attrs = dict(root.attrs)
        self.metadata = {
            "tessera_dataset_version": TESSERA_PRODUCTS[product][0],
            "tessera_dataset_variant": TESSERA_PRODUCTS[product][1],
            "tessera_store_url": url,
            "tessera_model": str(attrs.get("geoemb:model", "")),
            "tessera_build_version": str(attrs.get("geoemb:build_version", "")),
            "tessera_checkpoint": str(attrs.get("checkpoint_id", "")),
            "tessera_zone_crs": self.crs,
            "geotessera_version": geotessera_version,
        }

    def time_index(self, year: int) -> int:
        if year not in self.years:
            raise ValueError(f"year {year} not in store (has {self.years})")
        return self.years.index(year)

    def read(self, ti: int, r0: int, r1: int, c0: int, c1: int) -> tuple[np.ndarray, np.ndarray]:
        with zarr.config.set({"async.concurrency": ZARR_CONCURRENCY}):
            emb = self.emb[ti, :, r0:r1, c0:c1]
            scales = self.scales[ti, r0:r1, c0:c1]
        return emb, scales


# ---------------------------------------------------------------------------
# Accumulators (decision 005)
# ---------------------------------------------------------------------------
@dataclass
class Accumulator:
    n_tiles: int
    n_bands: int = TESSERA_NUM_BANDS
    n: np.ndarray = field(init=False)
    s1: np.ndarray = field(init=False)
    s2: np.ndarray = field(init=False)
    lo: np.ndarray = field(init=False)
    hi: np.ndarray = field(init=False)
    n_strips: np.ndarray = field(init=False)  # strips that contributed to each tile (diagnostic)

    def __post_init__(self):
        shape = (self.n_tiles, self.n_bands)
        self.n = np.zeros(self.n_tiles, np.int64)
        self.s1 = np.zeros(shape, np.float64)
        self.s2 = np.zeros(shape, np.float64)
        self.lo = np.full(shape, np.inf, np.float32)
        self.hi = np.full(shape, -np.inf, np.float32)
        self.n_strips = np.zeros(self.n_tiles, np.int32)

    def add(self, tiles: np.ndarray, values: np.ndarray) -> None:
        """Add pixels: ``tiles`` (N,) grid row indices, ``values`` (N, B) float32."""
        if not len(tiles):
            return
        order = np.argsort(tiles, kind="stable")
        t, v = tiles[order], values[order]
        starts = np.flatnonzero(np.r_[True, t[1:] != t[:-1]])
        u = t[starts]
        v64 = v.astype(np.float64)
        self.n[u] += np.diff(np.r_[starts, len(t)])
        self.s1[u] += np.add.reduceat(v64, starts, axis=0)
        self.s2[u] += np.add.reduceat(v64 * v64, starts, axis=0)
        self.lo[u] = np.minimum(self.lo[u], np.minimum.reduceat(v, starts, axis=0))
        self.hi[u] = np.maximum(self.hi[u], np.maximum.reduceat(v, starts, axis=0))
        self.n_strips[u] += 1

    def finalize(self) -> dict[str, np.ndarray]:
        """mean, std, min, max as float32 (NaN rows where undefined) and n."""
        n = self.n
        has = n > 0
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = self.s1 / n[:, None]
            var = np.maximum(self.s2 / n[:, None] - mean * mean, 0.0)
        std = np.sqrt(var)
        std[n < 2] = np.nan
        lo, hi = self.lo.astype(np.float64), self.hi.astype(np.float64)
        mean[~has], lo[~has], hi[~has] = np.nan, np.nan, np.nan
        return {"n": n, "mean": mean, "std": std, "min": lo, "max": hi}


# ---------------------------------------------------------------------------
# Grid lookup and strip plan
# ---------------------------------------------------------------------------
class TileLookup:
    """(ix, iy) → row index in the grid, -1 outside it."""

    def __init__(self, ix: np.ndarray, iy: np.ndarray):
        self.ix0, self.iy0 = int(ix.min()), int(iy.min())
        self.lut = np.full((int(iy.max()) - self.iy0 + 1, int(ix.max()) - self.ix0 + 1), -1, np.int64)
        self.lut[iy - self.iy0, ix - self.ix0] = np.arange(len(ix))

    def __call__(self, ix: np.ndarray, iy: np.ndarray) -> np.ndarray:
        r, c = iy - self.iy0, ix - self.ix0
        inside = (r >= 0) & (r < self.lut.shape[0]) & (c >= 0) & (c < self.lut.shape[1])
        out = np.full(ix.shape, -1, np.int64)
        out[inside] = self.lut[r[inside], c[inside]]
        return out


@dataclass(frozen=True)
class Strip:
    r0: int
    r1: int
    c0: int
    c1: int


def plan_strips(utm_bounds: np.ndarray, reader: ZoneReader, strip_rows: int) -> list[Strip]:
    """Row strips over the grid's UTM footprint, each limited to the columns it needs.

    ``utm_bounds`` is (T, 4) minx, miny, maxx, maxy of each tile in the zone CRS.
    Strip edges sit at absolute multiples of ``strip_rows`` and columns are
    widened to whole chunks, so no chunk is fetched twice by one strip and
    strips line up across runs.
    """
    if strip_rows % reader.chunk:
        raise ValueError(f"strip_rows must be a multiple of the chunk size {reader.chunk}")
    px, xs, ys, ch = reader.px, reader.xs, reader.ys, reader.chunk
    minx, miny, maxx, maxy = utm_bounds.T
    r_first = int(np.searchsorted(-ys, -(maxy.max() + px), "left"))
    r_last = int(np.searchsorted(-ys, -(miny.min() - px), "right"))
    if r_last <= r_first:
        raise ValueError("grid footprint does not intersect the zone's rows")
    strips = []
    for top in range(r_first - r_first % strip_rows, r_last, strip_rows):
        end = min(top + strip_rows, len(ys))
        y_hi, y_lo = ys[top] + px, ys[end - 1] - px
        sel = (maxy >= y_lo) & (miny <= y_hi)
        if not sel.any():
            continue
        c0 = int(np.searchsorted(xs, minx[sel].min() - px, "left"))
        c1 = int(np.searchsorted(xs, maxx[sel].max() + px, "right"))
        c0, c1 = c0 - c0 % ch, min(len(xs), -(-c1 // ch) * ch)
        strips.append(Strip(top, end, c0, c1))
    return strips


# ---------------------------------------------------------------------------
# Pooling one strip
# ---------------------------------------------------------------------------
@dataclass
class PixelCounts:
    in_grid: int = 0  # pixel centres in a grid tile (and in the zone they are read from)
    other_zone: int = 0  # pixel centres in a grid tile but in another zone (multi-zone grids)
    nonfinite: int = 0  # ... with a NaN / inf scale (water, no data)
    zero: int = 0  # ... finite scale but an all-zero vector
    bytes_read: int = 0  # decoded int8 + float32 bytes


def pool_strip(
    emb: np.ndarray,
    scales: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    to_grid: Transformer,
    lookup: TileLookup,
    acc: Accumulator,
    counts: PixelCounts,
    zone_filter: tuple[Transformer, int] | None = None,
    level: int = GRID_TILE_SIZE_M,
) -> None:
    """Assign one strip's pixels to grid tiles and add the valid ones.

    ``zone_filter`` (to-lon/lat transformer, zone) keeps only pixels whose centre
    lies in that UTM zone; used when a grid spans two zones.
    """
    b, h, w = emb.shape
    X, Y = np.meshgrid(xs, ys)
    gx, gy = to_grid.transform(X.ravel(), Y.ravel())
    ix = np.floor((gx - GRID_ORIGIN_M) / level).astype(np.int64)
    iy = np.floor((gy - GRID_ORIGIN_M) / level).astype(np.int64)
    tiles = lookup(ix, iy)
    in_grid = tiles >= 0
    if zone_filter is not None:
        to_lonlat, zone = zone_filter
        lon, _ = to_lonlat.transform(X.ravel(), Y.ravel())
        here = utm_zone(lon) == zone
        counts.other_zone += int((in_grid & ~here).sum())
        in_grid &= here
    flat = emb.reshape(b, h * w)
    sc = scales.ravel()
    finite = np.isfinite(sc)
    zero = ~flat.any(axis=0) | (sc == 0)
    valid = in_grid & finite & ~zero
    counts.in_grid += int(in_grid.sum())
    counts.nonfinite += int((in_grid & ~finite).sum())
    counts.zero += int((in_grid & finite & zero).sum())
    counts.bytes_read += emb.nbytes + scales.nbytes
    idx = np.flatnonzero(valid)
    values = flat[:, idx].T.astype(np.float32) * sc[idx, None]  # same dequantisation as geotessera
    acc.add(tiles[idx], values)


def extract_fire_year(
    fire_key: str, year: int, readers: list[ZoneReader], grid, strip_rows: int, prefetch: int,
    level: int = GRID_TILE_SIZE_M,
) -> tuple[Accumulator, PixelCounts, dict]:
    """Pool one fire-year from one zone, or from each of several zones into the same accumulators."""
    lookup = TileLookup(grid["ix"].to_numpy(), grid["iy"].to_numpy())
    acc, counts = Accumulator(len(grid)), PixelCounts()
    multi = len(readers) > 1
    lon_ranges = tile_lon_ranges(grid) if multi else None
    started = last = time.monotonic()
    n_strips = 0
    for reader in readers:
        utm_bounds = grid_to_crs(grid, reader.crs).geometry.bounds.to_numpy()
        zone_filter = None
        if multi:  # read only over the tiles that reach into this zone; keep only its pixels
            w, e = -180 + 6 * (reader.zone - 1), -180 + 6 * reader.zone
            utm_bounds = utm_bounds[(lon_ranges[:, 1] >= w) & (lon_ranges[:, 0] < e)]
            zone_filter = (Transformer.from_crs(reader.crs, "EPSG:4326", always_xy=True), reader.zone)
        strips = plan_strips(utm_bounds, reader, strip_rows)
        n_strips += len(strips)
        to_grid = Transformer.from_crs(reader.crs, GRID_CRS, always_xy=True)
        ti = reader.time_index(year)
        n_px = sum((s.r1 - s.r0) * (s.c1 - s.c0) for s in strips)
        logger.info(
            f"[{fire_key} {year}] {len(strips)} strips of ≤{strip_rows} rows, {n_px / 1e6:.1f} M pixels "
            f"(~{n_px * (TESSERA_NUM_BANDS + 4) / 1e9:.1f} GB decoded) in {reader.crs}"
        )
        with ThreadPoolExecutor(max_workers=prefetch) as pool:
            futures = [pool.submit(reader.read, ti, s.r0, s.r1, s.c0, s.c1) for s in strips[:prefetch]]
            for i, s in enumerate(strips):
                emb, scales = futures[i].result()
                futures[i] = None
                if i + prefetch < len(strips):
                    n = strips[i + prefetch]
                    futures.append(pool.submit(reader.read, ti, n.r0, n.r1, n.c0, n.c1))
                pool_strip(emb, scales, reader.xs[s.c0:s.c1], reader.ys[s.r0:s.r1], to_grid, lookup, acc, counts,
                           zone_filter, level)
                now = time.monotonic()
                if now - last > 30 or i + 1 == len(strips):
                    last = now
                    rate = counts.bytes_read / (now - started) / 1e6
                    logger.info(f"  strip {i + 1}/{len(strips)}, {counts.bytes_read / 1e9:.2f} GB decoded, {rate:.0f} MB/s")
    run = {
        "strips": n_strips,
        "strip_rows": strip_rows,
        "seconds": round(time.monotonic() - started, 1),
        "gb_decoded": round(counts.bytes_read / 1e9, 3),
    }
    return acc, counts, run


# ---------------------------------------------------------------------------
# Output contract
# ---------------------------------------------------------------------------
def to_table(fire_key: str, year: int, tile_ids, stats: dict, metadata: dict) -> pa.Table:
    """Shape finalised statistics into the decision 001/005 contract, with checks."""
    n = stats["n"]
    has, has_std = n > 0, n >= 2
    for stat, need in (("mean", has), ("std", has_std), ("min", has), ("max", has)):
        v = stats[stat]
        if np.isnan(v[need]).any():
            raise ValueError(f"{stat}: NaN in a tile that should have a value")
        if not np.isnan(v[~need]).all():
            raise ValueError(f"{stat}: value in a tile that should be null")
    mu, lo, hi = stats["mean"][has], stats["min"][has], stats["max"][has]
    tol = 1e-6 * np.maximum(np.abs(mu), 1.0)
    if not ((lo <= mu + tol) & (mu <= hi + tol)).all():
        raise ValueError("min <= mean <= max violated")
    if (has & ~np.isfinite(stats["min"]).all(axis=1)).any():
        raise ValueError("non-finite min in a tile with pixels")

    def lists(v: np.ndarray, need: np.ndarray) -> pa.Array:
        return pa.array([r if ok else None for r, ok in zip(v.astype(np.float32), need)], type=pa.list_(pa.float32()))

    table = pa.table({
        "fire_key": pa.array([fire_key] * len(n), pa.string()),
        "year": pa.array(np.full(len(n), year, dtype=np.int64)),
        "tile_id": pa.array(list(tile_ids), pa.string()),
        "n_pixels": pa.array(n.astype(np.int64)),
        "embedding": lists(stats["mean"], has),
        "embedding_std": lists(stats["std"], has_std),
        "embedding_min": lists(stats["min"], has),
        "embedding_max": lists(stats["max"], has),
    })
    return table.replace_schema_metadata({k: str(v) for k, v in metadata.items()})


def output_path(fire_key: str, year: int, root: Path = PROCESSED_DIR, product: str = PRODUCT,
                level: int = GRID_TILE_SIZE_M) -> Path:
    return root / product / f"{fire_key}_{year}_a{level}.parquet"


def expected_pixels(level: int = GRID_TILE_SIZE_M) -> float:
    """10 m pixels in a full tile: 2,304 at 480 m, 576 at 240 m."""
    return TESSERA_EXPECTED_PIXELS * (level / GRID_TILE_SIZE_M) ** 2


# ---------------------------------------------------------------------------
# One-tile check against numpy (decision 005)
# ---------------------------------------------------------------------------
def pick_check_tile(grid, acc: Accumulator, level: int = GRID_TILE_SIZE_M) -> int:
    """A full tile, preferably one merged from several strips and crossing a 0.1° line;
    on a multi-zone grid, first a full tile the zone line cuts."""
    full = acc.n >= 0.98 * expected_pixels(level)
    multi = full & (acc.n_strips >= 2)
    half = 0.0035 * level / GRID_TILE_SIZE_M  # ~ half a tile in degrees
    lon, lat = grid["centroid_lon"].to_numpy(), grid["centroid_lat"].to_numpy()
    crosses = (np.floor((lon - half) * 10) != np.floor((lon + half) * 10)) | (
        np.floor((lat - half) * 10) != np.floor((lat + half) * 10)
    )
    lon_ranges = tile_lon_ranges(grid)
    zone_cut = utm_zone(lon_ranges[:, 0]) != utm_zone(lon_ranges[:, 1])
    for cand in (full & zone_cut, multi & crosses, multi, full):
        if cand.any():
            return int(np.flatnonzero(cand)[0])
    raise ValueError("no full tile to check")


def check_tile(fire_key: str, year: int, row: int, grid, table: pa.Table, readers: list[ZoneReader],
               n_strips: int, level: int = GRID_TILE_SIZE_M) -> dict:
    """Recompute one tile's statistics with numpy from geotessera's own region read
    (per zone, keeping each zone's own pixels, when the grid spans several)."""
    from geotessera.store import GeoTesseraZarr

    tile = grid.iloc[row]
    x0, y0, x1, y1 = tile_bounds(int(tile["ix"]), int(tile["iy"]), level)
    lon_lo, lon_hi = tile_lon_ranges(grid.iloc[[row]])[0]
    parts, zones_used = [], []
    for reader in readers:
        if len(readers) > 1 and not (utm_zone(lon_lo) <= reader.zone <= utm_zone(lon_hi)):
            continue
        utm = grid_to_crs(grid.iloc[[row]], reader.crs).geometry.iloc[0].bounds
        pad = 2 * reader.px
        ds = GeoTesseraZarr(reader.url).open_zone(zone=reader.zone)
        mosaic, transform = ds.tessera.read_region((utm[0] - pad, utm[1] - pad, utm[2] + pad, utm[3] + pad), year)
        h, w, b = mosaic.shape
        cols, rows = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
        ux, uy = transform * (cols.ravel(), rows.ravel())
        gx, gy = Transformer.from_crs(reader.crs, GRID_CRS, always_xy=True).transform(ux, uy)
        inside = (gx >= x0) & (gx < x1) & (gy >= y0) & (gy < y1)
        if len(readers) > 1:
            lon, _ = Transformer.from_crs(reader.crs, "EPSG:4326", always_xy=True).transform(ux, uy)
            inside &= utm_zone(lon) == reader.zone
        parts.append(mosaic.reshape(-1, b)[inside])
        zones_used.append(reader.zone)
    px = np.concatenate(parts)
    finite = np.isfinite(px).all(axis=1)
    zero = finite & (px == 0).all(axis=1)
    valid = px[finite & ~zero]
    assert not (valid == 0).all(axis=1).any(), "an all-zero vector among the valid pixels"
    ref = {
        "embedding": valid.astype(np.float64).mean(axis=0),
        "embedding_std": valid.astype(np.float64).std(axis=0, ddof=0),
        "embedding_min": valid.min(axis=0),
        "embedding_max": valid.max(axis=0),
    }
    out = {
        "fire_key": fire_key, "year": year, "tile_id": tile["tile_id"],
        "n_extractor": int(table["n_pixels"][row].as_py()), "n_numpy": int(len(valid)),
        "excluded_nonfinite": int((~finite).sum()), "excluded_zero": int(zero.sum()),
        "strips_merged": n_strips, "zones": zones_used,
    }
    ok = out["n_extractor"] == out["n_numpy"]
    for col, r in ref.items():
        got = np.asarray(table[col][row].as_py(), dtype=np.float64)
        r32 = r.astype(np.float32).astype(np.float64)
        rel = float(np.max(np.abs(got - r32) / np.maximum(np.abs(r32), 1e-6)))
        out[f"max_rel_{col}"] = rel
        ok &= rel <= 1e-6
    out["pass"] = bool(ok)
    logger.info(f"  check {json.dumps(out)}")
    if not ok:
        raise AssertionError(f"one-tile check failed: {out}")
    return out


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def run(fires: list[str], years: list[int] | None, root: Path, force: bool, strip_rows: int, prefetch: int,
        check: str | None, product: str = PRODUCT, level: int = GRID_TILE_SIZE_M) -> None:
    version, variant = TESSERA_PRODUCTS[product]
    logger.info(f"TESSERA store: {store_url(product)} ({version} {variant}) → {product}/ at {level} m")
    log_path = root / product / ("_extract_log.jsonl" if level == GRID_TILE_SIZE_M else f"_extract_log_a{level}.jsonl")
    for fire_key in fires:
        grid = load_grid(fire_key, level)
        zones = grid_zones(grid)
        if len(zones) > 1:
            logger.info(f"[{fire_key}] grid spans UTM zones {zones}: each pixel is read from its own zone")
        readers = [ZoneReader(product, z) for z in zones]
        zone_meta = {"tessera_zone_crs": ",".join(r.crs for r in readers)}
        default_years = ALL_FIRES[fire_key]["all_years"] if level == GRID_TILE_SIZE_M \
            else list(FIRE_YEAR_CONFIG[fire_key]["primary"])  # finer levels (#104): primary pair only
        for year in years or default_years:
            out = output_path(fire_key, year, root, product, level)
            if out.exists() and not force:
                logger.info(f"[{fire_key} {year}] exists, skipping (--force to redo): {out}")
                continue
            acc, counts, run_info = extract_fire_year(fire_key, year, readers, grid, strip_rows, prefetch, level)
            meta = {**readers[0].metadata, **zone_meta,
                    "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            table = to_table(fire_key, year, grid["tile_id"], acc.finalize(), meta)
            check_info = None
            if check:
                row = (pick_check_tile(grid, acc, level) if check == "auto"
                       else int(np.flatnonzero(grid["tile_id"] == check)[0]))
                check_info = check_tile(fire_key, year, row, grid, table, readers, int(acc.n_strips[row]), level)
            out.parent.mkdir(parents=True, exist_ok=True)
            pq.write_table(table, out)
            n = acc.n
            summary = {
                "fire_key": fire_key, "year": year, "tiles": len(n), "empty": int((n == 0).sum()),
                "full_90": int((n >= FULL * expected_pixels(level)).sum()), "median_n_pixels": int(np.median(n)),
                "min_n_pixels": int(n.min()), "pixels_in_grid": counts.in_grid,
                "excluded_nonfinite": counts.nonfinite, "excluded_zero": counts.zero,
                "zones": zones, "other_zone_pixels": counts.other_zone,
                **run_info, "dataset": f"{version}-{variant}",
                "file": out.name, "check": check_info,
            }
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a") as f:
                f.write(json.dumps(summary) + "\n")
            logger.info(
                f"[{fire_key} {year}] {len(n):,} tiles, {summary['empty']} empty, {summary['full_90']:,} ≥90% full, "
                f"median n_pixels {summary['median_n_pixels']}; excluded {counts.nonfinite:,} non-finite and "
                f"{counts.zero:,} all-zero pixels; {run_info['seconds']:.0f} s → {out}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--product", choices=list(TESSERA_PRODUCTS), default=PRODUCT,
                        help="Dataset to read; 'tessera' is the pinned headline (default).")
    parser.add_argument("--fire", choices=[*ALL_FIRES, "all"], default="all")
    parser.add_argument("--years", type=int, nargs="+", default=None, help="Default: the fire's all_years.")
    parser.add_argument("--staging", action="store_true", help=f"Write to {A480_STAGING_DIR} instead of data/processed.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing outputs.")
    parser.add_argument("--strip-rows", type=int, default=256, help="Rows per read (multiple of 32).")
    parser.add_argument("--prefetch", type=int, default=6, help="Strips read ahead on threads.")
    parser.add_argument("--check-tile", default=None, metavar="TILE_ID|auto",
                        help="Run the decision 005 numpy check on one tile per fire-year.")
    parser.add_argument("--level", type=int, default=GRID_TILE_SIZE_M,
                        help="Grid level in m (default 480); 240 writes {fire}_{year}_a240.parquet for the primary "
                             "years unless --years is given (#104).")
    args = parser.parse_args()
    fires = list(FIRES) if args.fire == "all" else [args.fire]
    root = A480_STAGING_DIR if args.staging else PROCESSED_DIR
    run(fires, args.years, root, args.force, args.strip_rows, args.prefetch, args.check_tile, args.product,
        args.level)


if __name__ == "__main__":
    main()
