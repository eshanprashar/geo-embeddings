"""
export_a480.py — AlphaEarth embeddings, Landsat NDVI and same-scene Sentinel-2 indices on
the canonical a480 grid (#20, #78).

Decision 001 (docs/decisions/001-canonical-grid.md) fixes the grid and the
output contract. This script launches the Earth Engine exports;
ingest_a480.py turns the Drive CSVs into
data/processed/{product}/{fire}_{year}_a480.parquet.

For each (product, fire, year):
  1. Tiles come from grid.load_grid(fire) (EPSG:5070). Each tile becomes an
     ee.Geometry.Rectangle in EPSG:5070 with geodesic=False, so its edges stay
     straight lines in Albers. The Python list of features is sliced into
     chunks of GEE_CHUNK_SIZE before any FeatureCollection is built (see
     docs/gotchas.md, "GEE 10 MB request payload limit").
  2. The image is reduced with an unweighted mean, population std, min, max
     (decision 005) and count: only pixels whose centres fall in the tile are
     used, each with weight 1. The count is n_pixels.
  3. The reduction runs in the source pixels' own projection, passed
     explicitly as crs + crsTransform. A mosaic or median of an
     ImageCollection otherwise defaults to EPSG:4326 at 1 degree.
       alphaearth  GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL, 64 bands, 10 m UTM
       ndvi        Landsat 8/9 C2 L2, Jun 1 – Sep 30 (decision 006), 30 m UTM.
                   Pixels masked by the QA_PIXEL cloud/shadow/snow bits
                   (export_ndvi.compute_landsat_ndvi) and by high aerosol
                   (SR_QA_AEROSOL bits 6–7 == 3: smoke). Bands: NDVI (median of
                   the clear observations) and n_obs (number of clear
                   observations per pixel, 0 if none).
       s2a         Same-scene Sentinel-2 indices (decision 015): NBR (B8A, B12) and
                   NDVI (B8, B4) per pixel on the exact Clay recipe A image
                   (export_s2_clay.recipe_a_image, date from clay_inputs/manifest.csv),
                   clear pixels only (decision 003 mask), reduced at 10 m on the
                   recipe A frame lattice (the pixels Clay saw). Extra band `clear`
                   (unmasked) → clear_frac. Primary fire-years only.
       s2_label    The same (NBR and NDVI) on MTBS's own Sentinel-2 scene dates
                   (constants.S2_LABEL_DATES: Woolsey, decision 019; Marshall, #118):
                   a label-date reference row, keyed by the scene's year. Woolsey's
                   files predate NBR (NDVI only; its CSVs cannot be re-ingested).
  4. Each chunk is exported to Drive as CSV, without geometry:
       Drive folder {product}_a480/, file {fire}_{product}_{year}_a480_chunk{NNN}.csv
     Launched task IDs are appended to data/raw/gee_tasks/a480_tasks.jsonl.

Usage (from the project root):
    python src/data/export_a480.py --verify --product alphaearth --fire camp_fire --years 2019
    python src/data/export_a480.py --dry-run          # projections + chunk plan, nothing launched
    python src/data/export_a480.py                    # launch all products, fires, years
    python src/data/export_a480.py --status           # state of the a480 tasks
    python src/data/export_a480.py --smoke-report --fire dixie_fire --years 2020
    python src/data/export_a480.py --product s2a --verify --fire camp_fire --years 2019
    python src/data/export_a480.py --product s2a      # the 10 recipe A fire-years (decision 015)
    python src/data/export_a480.py --product s2_label --fire woolsey_fire   # MTBS scene dates (019)
    python src/data/export_a480.py --product s2_label --fire marshall_fire --years 2019 2022   # (#118)
    python src/data/export_a480.py --water --fire woolsey_fire   # WorldCover water share (019), interactive
    python src/data/export_a480.py --developed --fire camp_fire  # NLCD 2016 developed share (#102), interactive
    python src/data/export_a480.py --level 240 --verify        # finer level (#104): one tile per fire and product
    python src/data/export_a480.py --level 240 --check-level   # batched path vs the 480 m path, 40 tiles per fire
    python src/data/export_a480.py --level 240 --dry-run       # task plan; then without --dry-run to launch
    python src/data/export_a480.py --level 240 --status
"""

import argparse
import json
import logging
import math
import os
import sys
from collections import Counter
from pathlib import Path
from datetime import datetime, timezone

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (
    COLLECTION_ID,
    DATA_ROOT,
    EMBEDDING_BANDS,
    ALL_FIRES,
    FIRES,
    GEE_CHUNK_SIZE,
    GEE_PROJECT,
    GRID_CRS,
    GRID_ORIGIN_M,
    GRID_TILE_SIZE_M,
    LANDSAT_8,
    LANDSAT_9,
    S2_LABEL_DATES,
)
from grid import load_grid
from export_s2_clay import OUT_DIR as CLAY_INPUTS_DIR, frame, recipe_a_image, s2_collection, frame_geometry
from export_ndvi import SEASON_END_MONTH, SEASON_START_MONTH, compute_landsat_ndvi  # same QA mask as the 500 m run

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Issue #20 scope: 2017–2024 for every fire (FIRES' all_years runs to 2025 for four fires).
YEARS = list(range(2017, 2025))

# expected_pixels: native pixels in a full 480 m tile (decision 001).
PRODUCTS = {
    "alphaearth": {"scale": 10, "bands": EMBEDDING_BANDS, "proj_band": EMBEDDING_BANDS[0], "expected_pixels": 2304},
    "ndvi": {"scale": 30, "bands": ["NDVI"], "proj_band": "SR_B4", "expected_pixels": 256},
    # Decision 015: 10 m pixels of the recipe A frame; projection from export_s2_clay.frame()
    "s2a": {"scale": 10, "bands": ["nbr", "ndvi"], "proj_band": None, "expected_pixels": 2304},
    # Decision 019: s2a's image and lattice on MTBS's own scene dates (S2_LABEL_DATES); NBR added for #118
    "s2_label": {"scale": 10, "bands": ["nbr", "ndvi"], "proj_band": None, "expected_pixels": 2304},
}
S2_PRODUCTS = ("s2a", "s2_label")  # single-date Sentinel-2 index products on the recipe A frame
# Extra bands reduced with the product but not part of its value/std/count:
# their tile mean is written to the named column.
EXTRA_BANDS = {"ndvi": {"n_obs": "ndvi_n_obs"}, "s2a": {"clear": "clear_frac"}, "s2_label": {"clear": "clear_frac"}}

# SR_QA_AEROSOL bits 6–7 are the aerosol level: 0 climatology, 1 low, 2 medium,
# 3 high (Landsat 8/9 C2 L2; checked in the Earth Engine catalog 2026-11-15).
AEROSOL_LEVEL_SHIFT = 6
AEROSOL_HIGH = 3

# reduceRegions splits each chunk into smaller pieces when tileScale > 1, which
# avoids "Computed value is too large" for 64 bands x ~2,300 pixels x 5,000 tiles.
TILE_SCALE = 2

TASK_LOG = DATA_ROOT / "raw" / "gee_tasks" / "a480_tasks.jsonl"


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------
def drive_folder(product: str) -> str:
    return f"{product}_a480"


def task_description(product: str, fire_key: str, year: int, chunk: int) -> str:
    return f"{fire_key}_{product}_{year}_a480_chunk{chunk:03d}"


def n_chunks(n_tiles: int) -> int:
    return math.ceil(n_tiles / GEE_CHUNK_SIZE)


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------
def tile_rectangle(x0: float, y0: float, x1: float, y1: float) -> ee.Geometry:
    """A grid tile (or any box) in EPSG:5070 with planar edges."""
    return ee.Geometry.Rectangle([float(x0), float(y0), float(x1), float(y1)], proj=GRID_CRS, geodesic=False)


def tile_features(grid: gpd.GeoDataFrame) -> list[ee.Feature]:
    """One ee.Feature per grid tile, as a Python list (slice it before wrapping)."""
    bounds = grid.geometry.bounds.to_numpy()
    return [ee.Feature(tile_rectangle(*b), {"tile_id": t}) for t, b in zip(grid["tile_id"], bounds)]


def grid_region(grid: gpd.GeoDataFrame) -> ee.Geometry:
    """The grid's own envelope in EPSG:5070 (not {fire}_bbox.geojson), for filterBounds."""
    return tile_rectangle(*grid.total_bounds)


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------
def source(product: str, fire_key: str, year: int, region: ee.Geometry) -> tuple[ee.Image, dict]:
    """(image to reduce, projection to reduce in: {'crs', 'crsTransform', 'counts', 'n_images'})."""
    if product in S2_PRODUCTS:
        return s2a_image(fire_key, year, product), s2a_projection(fire_key, year, product)
    image, col = source_image(product, year, region)
    return image, native_projection(col, product)


def source_image(product: str, year: int, region: ee.Geometry) -> tuple[ee.Image, ee.ImageCollection]:
    """(image to reduce, source collection whose pixels define the native projection)."""
    if product == "alphaearth":
        col = (
            ee.ImageCollection(COLLECTION_ID)
            .filterDate(f"{year}-01-01", f"{year + 1}-01-01")
            .filterBounds(region)
        )
        return col.mosaic().select(EMBEDDING_BANDS), col
    if product == "ndvi":
        col = landsat_collection(year, region)
        clear = col.map(clear_ndvi)
        return ndvi_bands(clear), col
    raise ValueError(f"Unknown product '{product}'")


# ---------------------------------------------------------------------------
# s2a: same-scene Sentinel-2 indices on the Clay recipe A image (decision 015)
# ---------------------------------------------------------------------------
def recipe_a_dates() -> dict[tuple[str, int], str]:
    """(fire, year) → recipe A acquisition date, from data/processed/clay_inputs/manifest.csv (decision 003)."""
    m = pd.read_csv(CLAY_INPUTS_DIR / "manifest.csv")
    m = m[m["recipe"] == "A"]
    return {(r["fire"], int(r["year"])): r["dates"] for _, r in m.iterrows()}


def s2_dates(product: str) -> dict[tuple[str, int], str]:
    """(fire, year) → acquisition date: the recipe A manifest (s2a) or MTBS's scene dates (s2_label, 019)."""
    if product == "s2a":
        return recipe_a_dates()
    return {(f, y): d for f, by_year in S2_LABEL_DATES.items() for y, d in by_year.items()}


def product_years(product: str, fire_key: str, years: list[int]) -> list[int]:
    """Years to export / ingest: every requested year, except the S2 products, which exist only for their dates."""
    if product not in S2_PRODUCTS:
        return years
    dates = s2_dates(product)
    return [y for y in years if (fire_key, y) in dates]


def s2a_image(fire_key: str, year: int, product: str = "s2a") -> ee.Image:
    """
    Per-pixel NBR = (B8A − B12)/(B8A + B12) and NDVI = (B8 − B4)/(B8 + B4) on the exact
    recipe A image Clay embedded, masked to clear pixels (`clear` = 1, decision 003), plus
    the unmasked `clear` band (its tile mean is clear_frac). Decision 015. With
    product="s2_label" the date is MTBS's scene date (019, #118).
    """
    day = s2_dates(product)[(fire_key, year)]
    im = recipe_a_image(fire_key, day)
    clear = im.select("clear")
    spec = im.select(["nir08", "swir22", "nir", "red"]).toFloat()
    nbr = spec.normalizedDifference(["nir08", "swir22"]).rename("nbr")
    ndvi = spec.normalizedDifference(["nir", "red"]).rename("ndvi")
    index = nbr.addBands(ndvi).select(PRODUCTS[product]["bands"])
    return index.updateMask(clear.eq(1)).addBands(clear.toFloat().rename("clear"))


def s2a_projection(fire_key: str, year: int, product: str = "s2a") -> dict:
    """The recipe A frame's 10 m lattice (export_s2_clay.frame): the pixels Clay saw."""
    fr = frame(fire_key)
    day = s2_dates(product)[(fire_key, year)]
    d = pd.Timestamp(day).date()
    n = s2_collection(frame_geometry(fr), d, d + pd.Timedelta(days=1)).size().getInfo()
    return {"crs": fr["crs"], "crsTransform": fr["transform"], "counts": {f"{fr['crs']} recipe A frame": n},
            "n_images": n}


def landsat_collection(year: int, region: ee.Geometry) -> ee.ImageCollection:
    """Landsat 8/9 C2 L2 scenes over the region in the Jun 1 – Sep 30 window."""
    start = ee.Date.fromYMD(year, SEASON_START_MONTH, 1)
    end = ee.Date.fromYMD(year, SEASON_END_MONTH, 1).advance(1, "month")  # end is exclusive
    return (
        ee.ImageCollection(LANDSAT_8)
        .merge(ee.ImageCollection(LANDSAT_9))
        .filterDate(start, end)
        .filterBounds(region)
    )


def not_high_aerosol(image: ee.Image) -> ee.Image:
    level = image.select("SR_QA_AEROSOL").rightShift(AEROSOL_LEVEL_SHIFT).bitwiseAnd(3)
    return level.neq(AEROSOL_HIGH)


def clear_ndvi(image: ee.Image, smoke_mask: bool = True) -> ee.Image:
    """NDVI with the 500 m run's QA_PIXEL mask, plus the high-aerosol (smoke) mask."""
    ndvi = ee.Image(compute_landsat_ndvi(image))  # copyProperties returns an Element
    return ndvi.updateMask(not_high_aerosol(image)) if smoke_mask else ndvi


def ndvi_bands(clear: ee.ImageCollection) -> ee.Image:
    """NDVI median of the clear observations + n_obs (clear observations per pixel, 0 if none)."""
    return clear.median().addBands(clear.count().unmask(0).rename("n_obs"))


def native_projection(col: ee.ImageCollection, product: str) -> dict:
    """
    The source pixel lattice: {'crs', 'crsTransform', 'counts', 'n_images'}.

    Every source image is asked for its projection. The lattice used is the most
    common (CRS, offset mod scale) among them. Images on another lattice (e.g. a
    Landsat scene projected into the neighbouring UTM zone) are resampled
    (nearest neighbour) into it; the counts are logged and recorded with the task.
    """
    spec = PRODUCTS[product]
    scale, band = spec["scale"], spec["proj_band"]
    projs = col.toList(5000).map(lambda im: ee.Image(im).select(band).projection()).getInfo()
    if not projs:
        raise RuntimeError("No source images over the grid")

    counts: Counter = Counter()
    for p in projs:
        t = p["transform"]
        # AlphaEarth tiles are stored south-up (y scale +10); the lattice is the same either way.
        if not (math.isclose(t[0], scale) and math.isclose(abs(t[4]), scale) and t[1] == 0 and t[3] == 0):
            raise RuntimeError(f"Unexpected source pixel geometry {p}")
        counts[(p["crs"], round(t[2] % scale, 6), round(t[5] % scale, 6))] += 1

    (crs, xoff, yoff), _ = counts.most_common(1)[0]
    if len(counts) > 1:
        logger.warning(f"    source images on {len(counts)} lattices, using {crs}: {dict(counts)}")
    return {
        "crs": crs,
        "crsTransform": [scale, 0, xoff, 0, -scale, yoff],
        "counts": {f"{c} +({x},{y})": n for (c, x, y), n in counts.items()},
        "n_images": len(projs),
    }


STATS = ("mean", "stdDev", "min", "max", "count")  # Earth Engine output names (decision 005)


def tile_reducer() -> ee.Reducer:
    """
    Decision 005: unweighted mean, std, min, max and count over the pixels whose
    centres fall in the tile, weight 1 each (unweighted as a whole, so min and max
    see the same pixels as the mean). Earth Engine's stdDev is the population std
    (checked against numpy ddof=0 by --verify).
    """
    return (
        ee.Reducer.mean()
        .combine(ee.Reducer.stdDev(), sharedInputs=True)
        .combine(ee.Reducer.minMax(), sharedInputs=True)
        .combine(ee.Reducer.count(), sharedInputs=True)
        .unweighted()
    )


def reduce_tiles(image: ee.Image, features: list[ee.Feature], proj: dict) -> ee.FeatureCollection:
    reduced = image.reduceRegions(
        collection=ee.FeatureCollection(features),
        reducer=tile_reducer(),
        crs=proj["crs"],
        crsTransform=proj["crsTransform"],
        tileScale=TILE_SCALE,
    )
    # Drop geometry so the CSV holds only tile_id + reducer outputs.
    return reduced.map(lambda f: ee.Feature(None, f.toDictionary()))


def output_names(names, bands: list[str]) -> dict[str, list[str]]:
    """Reducer output names per statistic: '{band}_{stat}', or bare '{stat}' for one band."""
    if len(bands) == 1 and "mean" in names:
        return {s: [s] for s in STATS}
    return {s: [f"{b}_{s}" for b in bands] for s in STATS}


def split_outputs(props: dict, bands: list[str]) -> dict[str, np.ndarray]:
    """stat → per-band values from one reduceRegion result (missing stats are NaN)."""
    return {
        s: np.array([props.get(k) for k in keys], dtype=float)
        for s, keys in output_names(props, bands).items()
    }


# ---------------------------------------------------------------------------
# Launch
# ---------------------------------------------------------------------------
def active_tasks(pattern: str = "_a480_chunk") -> dict[str, dict]:
    """description → task for a480 tasks (or another level's, by ``pattern``) that are queued, running or completed."""
    keep = {"READY", "RUNNING", "COMPLETED"}
    tasks = {}
    for t in ee.data.getTaskList():  # newest first
        d = t.get("description", "")
        if pattern in d and t.get("state") in keep and d not in tasks:
            tasks[d] = t
    return tasks


def launch(products: list[str], fires: list[str], years: list[int], dry_run: bool, force: bool,
           chunks: list[int] | None = None) -> None:
    existing = {} if (force or dry_run) else active_tasks()
    TASK_LOG.parent.mkdir(parents=True, exist_ok=True)
    launched, skipped = [], 0

    for fire_key in fires:
        grid = load_grid(fire_key)
        features = tile_features(grid)
        region = grid_region(grid)
        k = n_chunks(len(features))
        logger.info(f"[{fire_key}] {len(features):,} tiles → {k} chunk(s) per year")

        for product in products:
            for year in product_years(product, fire_key, years):
                image, proj = source(product, fire_key, year, region)
                logger.info(
                    f"  {product} {year}: {proj['n_images']} source image(s), "
                    f"{proj['crs']} {proj['crsTransform']}"
                )
                for c in range(k):
                    if chunks is not None and c not in chunks:
                        continue
                    desc = task_description(product, fire_key, year, c)
                    if desc in existing:
                        logger.info(f"    skip {desc}: already {existing[desc]['state']} ({existing[desc]['id']})")
                        skipped += 1
                        continue
                    if dry_run:
                        continue
                    chunk = features[c * GEE_CHUNK_SIZE:(c + 1) * GEE_CHUNK_SIZE]
                    task = ee.batch.Export.table.toDrive(
                        collection=reduce_tiles(image, chunk, proj),
                        description=desc,
                        folder=drive_folder(product),
                        fileNamePrefix=desc,
                        fileFormat="CSV",
                    )
                    task.start()
                    record = {
                        "launched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "task_id": task.id,
                        "description": desc,
                        "product": product,
                        "fire_key": fire_key,
                        "year": year,
                        "chunk": c,
                        "n_chunks": k,
                        "n_tiles": len(chunk),
                        "crs": proj["crs"],
                        "crsTransform": proj["crsTransform"],
                        "source_lattices": proj["counts"],
                    }
                    with open(TASK_LOG, "a") as f:
                        f.write(json.dumps(record) + "\n")
                    launched.append(record)
                    logger.info(f"    started {desc}: {task.id}")

    if dry_run:
        logger.info("Dry run: nothing launched.")
    logger.info(f"Launched {len(launched)} task(s), skipped {skipped} already active. Log: {TASK_LOG}")


def status(pattern: str = "_a480_chunk", label: str = "a480") -> None:
    """Counts of a480 tasks (or another level's) by state (latest attempt per description), plus failures."""
    latest = {}
    for t in ee.data.getTaskList():  # newest first
        d = t.get("description", "")
        if pattern in d and d not in latest:
            latest[d] = t
    by_state = Counter(t["state"] for t in latest.values())
    print(f"{len(latest)} {label} task(s): {dict(by_state)}")
    for d, t in sorted(latest.items()):
        if t["state"] in ("FAILED", "CANCELLED"):
            print(f"  {t['state']:<9} {d} ({t['id']}): {t.get('error_message', '')}")


# ---------------------------------------------------------------------------
# Finer levels (#104): few, large tasks
# ---------------------------------------------------------------------------
# Earth Engine starts this account's batch tasks about 30–60 min apart, whatever
# their size (docs/gotchas.md), and 5,000-tile chunks would mean 168 tasks for the
# 240 m primary pairs. At a finer level each task therefore holds one part of a
# fire with BOTH products and BOTH primary years:
#   * tiles are built on the server from their (ix, iy), so the request carries
#     two integers per tile instead of a polygon (the 10 MB payload limit no
#     longer sets the task size);
#   * inside the task, every reduceRegions call is no bigger than a 480 m export
#     chunk: at most GEE_CHUNK_SIZE tiles, one product, one year. A first version
#     reduced 25,000 tiles x both years in one call and failed with "Computed value
#     is too large" (#104, 25 Nov);
#   * the calls' results are flattened into one table with `product` and `year` columns.
# Per tile the reducer, pixels, projection and tileScale are exactly those of the 480 m export.
LEVEL_PRODUCTS = ["alphaearth", "ndvi"]   # s2a is out of #104's scope
LEVEL_PART_TILES = 25_000                 # tiles per task (each task runs several calls of LEVEL_CALL_TILES)
LEVEL_CALL_TILES = GEE_CHUNK_SIZE         # tiles per reduceRegions call: the 480 m chunk size
# The 480 m export's tileScale. Another value moves pixels whose centres sit on a
# tile edge (docs/gotchas.md, "Edge ties"): at 4, 1 of 40 Camp tiles gained a pixel.
LEVEL_TILE_SCALE = TILE_SCALE


def level_tag(level: int) -> str:
    return f"a{level}"


def level_task_log(level: int):
    return DATA_ROOT / "raw" / "gee_tasks" / f"{level_tag(level)}_tasks.jsonl"


def part_description(fire_key: str, level: int, part: int, k: int) -> str:
    """Part c of k (k is in the name, so a relaunch with smaller parts never mixes with the first plan)."""
    return f"{fire_key}_{level_tag(level)}_part{part:03d}of{k:03d}"


def n_parts(n_tiles: int, part_tiles: int = LEVEL_PART_TILES) -> int:
    return math.ceil(n_tiles / part_tiles)


def primary_years(fire_key: str) -> list[int]:
    from constants import FIRE_YEAR_CONFIG
    return list(FIRE_YEAR_CONFIG[fire_key]["primary"])


def server_tiles(ix: np.ndarray, iy: np.ndarray, size_m: int) -> ee.FeatureCollection:
    """Tile rectangles (EPSG:5070, planar) built on the server from flat [ix0, iy0, ix1, iy1, …]."""
    flat = ee.List(np.column_stack([ix, iy]).ravel().astype(int).tolist())

    def make(i):
        i = ee.Number(i).multiply(2)
        tx, ty = ee.Number(flat.get(i)), ee.Number(flat.get(i.add(1)))
        x0, y0 = tx.multiply(size_m).add(GRID_ORIGIN_M), ty.multiply(size_m).add(GRID_ORIGIN_M)
        geom = ee.Geometry.Rectangle([x0, y0, x0.add(size_m), y0.add(size_m)], GRID_CRS, False)
        return ee.Feature(geom, {"ix": tx, "iy": ty})

    return ee.FeatureCollection(ee.List.sequence(0, len(ix) - 1).map(make))


def level_columns(products: list[str]) -> list[str]:
    """Every column of a level export, in order (passed as selectors, so a product's absent columns are empty)."""
    cols = ["product", "year", "ix", "iy"]
    for product in products:
        bands = PRODUCTS[product]["bands"] + list(EXTRA_BANDS.get(product, {}))
        cols += [f"{b}_{s}" for b in bands for s in STATS]
    return cols


def level_collection(fire_key: str, level: int, products: list[str], years: list[int],
                     ix: np.ndarray, iy: np.ndarray, region: ee.Geometry,
                     tile_scale: int = LEVEL_TILE_SCALE) -> tuple[ee.FeatureCollection, dict]:
    """One table for these tiles: a reduceRegions call per (product, year, ≤ LEVEL_CALL_TILES tiles), flattened."""
    pieces, projs = [], {}
    for product in products:
        for year in years:
            image, proj = source(product, fire_key, year, region)
            projs[f"{product} {year}"] = proj
            for c0 in range(0, len(ix), LEVEL_CALL_TILES):
                tiles = server_tiles(ix[c0:c0 + LEVEL_CALL_TILES], iy[c0:c0 + LEVEL_CALL_TILES], level)
                fc = image.reduceRegions(collection=tiles, reducer=tile_reducer(), crs=proj["crs"],
                                         crsTransform=proj["crsTransform"], tileScale=tile_scale)
                pieces.append(fc.map(lambda f, p=product, y=year:
                                     ee.Feature(None, f.toDictionary()).set({"product": p, "year": y})))
    return ee.FeatureCollection(pieces).flatten(), projs


def launch_level(level: int, fires: list[str], dry_run: bool, force: bool, parts: list[int] | None = None,
                 part_tiles: int = LEVEL_PART_TILES) -> None:
    """One task per (fire, part of ``part_tiles`` tiles): both products, both primary years."""
    pattern = f"_{level_tag(level)}_part"
    existing = {} if (force or dry_run) else {d: t for d, t in active_tasks(pattern).items()}
    log = level_task_log(level)
    log.parent.mkdir(parents=True, exist_ok=True)
    launched, skipped, plan = [], 0, []
    for fire_key in fires:
        grid = load_grid(fire_key, level)
        years = primary_years(fire_key)
        region = grid_region(grid)
        k = n_parts(len(grid), part_tiles)
        for c in range(k):
            sl = slice(c * part_tiles, (c + 1) * part_tiles)
            desc = part_description(fire_key, level, c, k)
            plan.append((desc, len(grid["ix"].iloc[sl])))
            if parts is not None and c not in parts:
                continue
            if desc in existing:
                logger.info(f"    skip {desc}: already {existing[desc]['state']} ({existing[desc]['id']})")
                skipped += 1
                continue
            fc, projs = level_collection(fire_key, level, LEVEL_PRODUCTS, years,
                                         grid["ix"].to_numpy()[sl], grid["iy"].to_numpy()[sl], region)
            for p, proj in projs.items():
                logger.info(f"  {desc} {p}: {proj['crs']} {proj['crsTransform']}")
            if dry_run:
                continue
            task = ee.batch.Export.table.toDrive(
                collection=fc, description=desc, folder=level_tag(level), fileNamePrefix=desc,
                fileFormat="CSV", selectors=level_columns(LEVEL_PRODUCTS),
            )
            task.start()
            record = {
                "launched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "task_id": task.id, "description": desc, "level": level, "fire_key": fire_key,
                "years": years, "products": LEVEL_PRODUCTS, "part": c, "n_parts": k,
                "n_tiles": int(len(grid["ix"].iloc[sl])), "call_tiles": LEVEL_CALL_TILES,
                "projections": {p: {"crs": pr["crs"], "crsTransform": pr["crsTransform"],
                                    "source_lattices": pr["counts"]} for p, pr in projs.items()},
            }
            with open(log, "a") as f:
                f.write(json.dumps(record) + "\n")
            launched.append(record)
            logger.info(f"    started {desc}: {task.id}")
    logger.info(f"Plan: {len(plan)} task(s): " + ", ".join(f"{d} ({n:,})" for d, n in plan))
    if dry_run:
        logger.info("Dry run: nothing launched.")
    logger.info(f"Launched {len(launched)} task(s), skipped {skipped} already active. Log: {log}")


def check_level(level: int, fire_key: str, n: int = 40) -> bool:
    """
    The batched path against the 480 m code path on the same tiles: n tiles of the
    level grid reduced (a) as one batched part (server-built tiles, calls of
    LEVEL_CALL_TILES, flattened) and (b) per product and year with client-built rectangles and
    reduce_tiles, exactly as the 480 m export does. Every statistic must agree
    (relative 1e-6; tileScale differs, so float sums may be ordered differently).
    """
    grid = load_grid(fire_key, level)
    years = primary_years(fire_key)
    region = grid_region(grid)
    rng = np.random.default_rng(104)
    inside = grid.index[grid["inside_perimeter"]].to_numpy()
    outside = grid.index[~grid["inside_perimeter"]].to_numpy()
    pick = np.concatenate([rng.choice(inside, n // 2, replace=False), rng.choice(outside, n - n // 2, replace=False)])
    sub = grid.loc[np.sort(pick)]

    global LEVEL_CALL_TILES
    saved, LEVEL_CALL_TILES = LEVEL_CALL_TILES, n // 3  # several calls even on a small sample
    try:
        fc, _ = level_collection(fire_key, level, LEVEL_PRODUCTS, years,
                                 sub["ix"].to_numpy(), sub["iy"].to_numpy(), region)
    finally:
        LEVEL_CALL_TILES = saved
    batched = pd.DataFrame([f["properties"] for f in fc.getInfo()["features"]])
    batched["tile_id"] = [f"{level_tag(level)}_{int(a)}_{int(b)}" for a, b in zip(batched["ix"], batched["iy"])]

    ok = True
    for product in LEVEL_PRODUCTS:
        bands = PRODUCTS[product]["bands"] + list(EXTRA_BANDS.get(product, {}))
        for y in years:
            got = batched[(batched["product"] == product) & (batched["year"] == y)].set_index("tile_id")
            image, proj = source(product, fire_key, y, region)
            ref = pd.DataFrame([f["properties"] for f in reduce_tiles(image, tile_features(sub), proj).getInfo()["features"]])
            ref = ref.set_index("tile_id").loc[sub["tile_id"]]
            cols = [f"{b}_{s}" for b in bands for s in STATS]
            a = got.loc[sub["tile_id"], cols].to_numpy(dtype=float)
            r = ref[cols].to_numpy(dtype=float)
            same_nan = np.array_equal(np.isnan(a), np.isnan(r))
            close = same_nan and np.allclose(a, r, rtol=1e-6, atol=1e-9, equal_nan=True)
            diff = np.nanmax(np.abs(a - r)) if same_nan else float("nan")
            counts_equal = np.array_equal(got.loc[sub["tile_id"], f"{bands[0]}_count"].to_numpy(dtype=float),
                                          ref[f"{bands[0]}_count"].to_numpy(dtype=float))
            logger.info(f"  {product} {y}: {len(sub)} tiles, counts equal {counts_equal}, "
                        f"max |diff| {diff:.2e}  {'ok' if close and counts_equal else 'MISMATCH'}")
            ok &= bool(close and counts_equal)
    print(f"\n  check-level {level} {fire_key}: {'PASS' if ok else 'FAIL'}\n")
    return ok


# ---------------------------------------------------------------------------
# Verify: one tile, Earth Engine reducer vs numpy on the same native pixels
# ---------------------------------------------------------------------------
def _native_window(bounds, proj: dict, scale: int, margin_px: int = 2):
    """Native-lattice window (x0, y1, width, height) covering an EPSG:5070 box plus a margin."""
    x0, y0, x1, y1 = bounds
    _, _, xoff, _, _, yoff = proj["crsTransform"]
    cx, cy = Transformer.from_crs(GRID_CRS, proj["crs"], always_xy=True).transform([x0, x1, x1, x0], [y0, y0, y1, y1])
    nx0 = math.floor((min(cx) - xoff) / scale - margin_px) * scale + xoff
    nx1 = math.ceil((max(cx) - xoff) / scale + margin_px) * scale + xoff
    ny0 = math.floor((min(cy) - yoff) / scale - margin_px) * scale + yoff
    ny1 = math.ceil((max(cy) - yoff) / scale + margin_px) * scale + yoff
    return nx0, ny1, round((nx1 - nx0) / scale), round((ny1 - ny0) / scale)


def _pixel_centres_in_grid(nx0: float, ny1: float, w: int, h: int, scale: int, crs: str):
    """EPSG:5070 coordinates of the native pixel centres of a window."""
    cols, rows = np.meshgrid(np.arange(w), np.arange(h))
    px = nx0 + (cols + 0.5) * scale
    py = ny1 - (rows + 0.5) * scale
    return Transformer.from_crs(crs, GRID_CRS, always_xy=True).transform(px, py)


def verify_tile(product: str, fire_key: str, year: int, tile_id: str | None = None,
                level: int = GRID_TILE_SIZE_M) -> bool:
    """
    Decision 005 check on one fully burned tile: reduce it on Earth Engine exactly
    as the export does, download the native pixels around it, and compare mean,
    std (ddof=0), min and max with numpy on the same pixels (relative 1e-6).

    "The same pixels" is the set Earth Engine used, listed with pixelCoordinates.
    Earth Engine's tile boundary in the native CRS differs from the exact Albers
    boundary by a few centimetres, so its set can differ from an exact centre-in
    test by 1–2 pixels whose centres sit within ~0.1 m of an edge (10 m only;
    docs/gotchas.md). Those pixels are reported with their distance to the edge.
    """
    spec = PRODUCTS[product]
    scale, bands = spec["scale"], spec["bands"]
    grid = load_grid(fire_key, level)
    if tile_id is None:
        inside = grid[grid["frac_in_perimeter"] >= 1 - 1e-9]
        tile_id = inside["tile_id"].iloc[len(inside) // 2]
    row = grid.set_index("tile_id").loc[tile_id]
    bounds = row.geometry.bounds
    logger.info(f"Verify {product} {fire_key} {year} tile {tile_id}")

    image, proj = source(product, fire_key, year, grid_region(grid))
    region = tile_rectangle(*bounds)
    ee_proj = dict(crs=proj["crs"], crsTransform=proj["crsTransform"], maxPixels=1e8)

    def server(reducer: ee.Reducer) -> dict[str, np.ndarray]:
        return split_outputs(image.reduceRegion(reducer=reducer, geometry=region, **ee_proj).getInfo(), bands)

    ee_out = server(tile_reducer())
    w_out = server(ee.Reducer.mean().combine(ee.Reducer.count(), sharedInputs=True))

    # The pixels Earth Engine used. pixelCoordinates is in the projection's pixel
    # units, i.e. (X - c) / a and (Y - f) / e for crsTransform [a, 0, c, 0, e, f].
    coords = ee.Image.pixelCoordinates(ee.Projection(proj["crs"], proj["crsTransform"])).updateMask(
        image.select(bands[0]).mask()
    )
    listed = coords.reduceRegion(ee.Reducer.toList(2), region, **ee_proj).getInfo()
    a, _, c, _, e, f = proj["crsTransform"]
    ee_set = {(round(a * x + c, 3), round(e * y + f, 3)) for x, y in next(iter(listed.values()))}

    nx0, ny1, w, h = _native_window(bounds, proj, scale)
    stack = image.select(bands).addBands(image.select(bands[0]).mask().rename("valid_mask"))
    arr = ee.data.computePixels({
        "expression": stack,
        "fileFormat": "NUMPY_NDARRAY",
        "grid": {
            "dimensions": {"width": w, "height": h},
            "affineTransform": {
                "scaleX": scale, "shearX": 0, "translateX": nx0,
                "shearY": 0, "scaleY": -scale, "translateY": ny1,
            },
            "crsCode": proj["crs"],
        },
    })
    cols, rows = np.meshgrid(np.arange(w), np.arange(h))
    px = np.round(nx0 + (cols + 0.5) * scale, 3)
    py = np.round(ny1 - (rows + 0.5) * scale, 3)
    gx, gy = _pixel_centres_in_grid(nx0, ny1, w, h, scale, proj["crs"])
    valid = arr["valid_mask"] > 0
    centre_in = (np.floor((gx - GRID_ORIGIN_M) / level) == row["ix"]) & (
        np.floor((gy - GRID_ORIGIN_M) / level) == row["iy"]) & valid
    used = np.array([(x, y) in ee_set for x, y in zip(px.ravel(), py.ravel())]).reshape(px.shape) & valid

    vals = np.stack([arr[b][used].astype("float64") for b in bands])  # bands x pixels
    local = {"mean": vals.mean(axis=1), "stdDev": vals.std(axis=1, ddof=0),
             "min": vals.min(axis=1), "max": vals.max(axis=1)}

    x0, y0, x1, y1 = bounds
    edge = np.minimum.reduce([gx - x0, x1 - gx, gy - y0, y1 - gy])  # signed: < 0 outside
    disputed = edge[used ^ centre_in]
    counts_equal = bool(np.all(ee_out["count"] == ee_out["count"][0]))

    print(f"\n  tile {tile_id} ({product} {fire_key} {year}), lattice {proj['crs']} {proj['crsTransform']}")
    print(f"  n_pixels: Earth Engine {int(ee_out['count'][0])} (listed {len(ee_set)}, found locally {int(used.sum())}) | "
          f"exact centre-in {int(centre_in.sum())} | default weighted {int(w_out['count'][0])}")
    print(f"  per-band counts equal: {counts_equal}; pixels differing from exact centre-in: {len(disputed)}"
          + (f", signed distance to edge {np.round(np.sort(disputed), 3).tolist()} m" if len(disputed) else ""))
    ok = counts_equal and int(used.sum()) == int(ee_out["count"][0]) == len(ee_set)
    for stat, ref in local.items():
        got = ee_out[stat]
        rel = np.max(np.abs(got - ref) / np.maximum(np.abs(ref), 1e-12))
        close = bool(np.allclose(got, ref, rtol=1e-6, atol=1e-9))
        ok &= close
        print(f"  {stat:<6} vs numpy on the same pixels: max |diff| {np.max(np.abs(got - ref)):.2e}, "
              f"max relative {rel:.2e}  {'ok' if close else 'MISMATCH'}")
    print(f"  (stdDev vs numpy ddof=1: max |diff| {np.max(np.abs(ee_out['stdDev'] - vals.std(axis=1, ddof=1))):.2e})")
    ok &= bool(len(disputed) <= 0.002 * centre_in.sum() and (np.abs(disputed) < 0.5).all())
    print(f"  {'PASS' if ok else 'FAIL'}\n")
    return ok


# ---------------------------------------------------------------------------
# Land-cover class share per tile: WorldCover water (decision 019, #112) and
# NLCD 2016 developed (Camp recovery, #102). One map each, so no year.
# ---------------------------------------------------------------------------
COVER_SHARES = {
    # ESA WorldCover v200 (2021), class 80: permanent water bodies (ocean included). 019's water rule.
    "water": {"collection": "ESA/WorldCover/v200", "image": None, "band": "Map", "classes": [80],
              "dir": DATA_ROOT / "processed" / "water", "column": "water_frac"},
    # NLCD 2016 (2019 release), classes 21–24: developed open space, low, medium, high intensity.
    # Pre-fire land cover for Camp (Paradise); on the MTBS lattice, so 256 pixels per a480 tile.
    "developed": {"collection": "USGS/NLCD_RELEASES/2019_REL/NLCD", "image": "2016", "band": "landcover",
                  "classes": [21, 22, 23, 24], "dir": DATA_ROOT / "processed" / "developed",
                  "column": "developed_frac"},
}
COVER_CHUNK = 1000           # tiles per interactive reduceRegions call


def cover_path(kind: str, fire_key: str) -> Path:
    return COVER_SHARES[kind]["dir"] / f"{fire_key}_a480.parquet"


def water_path(fire_key: str) -> Path:
    return cover_path("water", fire_key)


def cover_share(kind: str, fire_key: str, force: bool = False) -> pd.DataFrame:
    """
    Share of a tile's land-cover pixels in COVER_SHARES[kind]'s classes, by the centre-in rule
    (unweighted, as every a480 product), in the source's own lattice (read from the images;
    WorldCover EPSG:4326 at 1/12000°, NLCD 30 m Albers on the MTBS lattice).
    Interactive (getInfo per chunk), no batch task: one band and a few thousand tiles.
    Writes data/processed/{water,developed}/{fire}_a480.parquet: fire_key, tile_id, n_pixels,
    {water,developed}_frac. Applies no rule (019 and #102 set their own thresholds).
    """
    spec = COVER_SHARES[kind]
    path = cover_path(kind, fire_key)
    if path.exists() and not force:
        logger.info(f"[{fire_key}] {path} exists (--force to rebuild)")
        return pd.read_parquet(path)
    grid = load_grid(fire_key)
    features = tile_features(grid)
    col = ee.ImageCollection(spec["collection"]).filterBounds(grid_region(grid))
    if spec["image"] is not None:
        col = col.filter(ee.Filter.eq("system:index", spec["image"]))
    projs = col.toList(50).map(lambda im: ee.Image(im).select(spec["band"]).projection()).getInfo()
    if not projs:
        raise RuntimeError(f"{spec['collection']} {spec['image'] or ''}: no image over {fire_key}")
    lattices = {(p.get("crs", "wkt"), *(round(v, 12) for v in (p["transform"][0], p["transform"][4])),
                 round((p["transform"][2] / p["transform"][0]) % 1, 6), round((p["transform"][5] / p["transform"][4]) % 1, 6))
                for p in projs}
    if len(lattices) != 1:
        raise RuntimeError(f"{spec['collection']} images over {fire_key} are on {len(lattices)} lattices: {lattices}")
    t = projs[0]["transform"]
    # NLCD's projection is an ERDAS WKT (Albers, WGS84 datum) with no EPSG code: same parameters
    # as EPSG:5070 (gotchas), so it is reduced in GRID_CRS on its own transform.
    crs = projs[0].get("crs") or GRID_CRS
    image = col.mosaic().select(spec["band"]).remap(spec["classes"], [1] * len(spec["classes"]), 0).rename(kind)
    reducer = ee.Reducer.mean().combine(ee.Reducer.count(), sharedInputs=True).unweighted()
    rows = []
    for c in range(0, len(features), COVER_CHUNK):
        fc = image.reduceRegions(collection=ee.FeatureCollection(features[c:c + COVER_CHUNK]), reducer=reducer,
                                 crs=crs, crsTransform=t)
        rows += [f["properties"] for f in fc.getInfo()["features"]]
        logger.info(f"[{fire_key}] {kind} share: {len(rows):,}/{len(features):,} tiles")
    raw = pd.DataFrame(rows)
    df = grid[["tile_id"]].merge(raw, on="tile_id", how="left", validate="1:1")
    if df["count"].isna().any():
        raise ValueError(f"{int(df['count'].isna().sum())} grid tiles missing from the {kind} reduction")
    out = pd.DataFrame({"fire_key": fire_key, "tile_id": df["tile_id"],
                        "n_pixels": df["count"].astype("int64"), spec["column"]: df["mean"].astype("float64")})
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(path, index=False)
    logger.info(f"[{fire_key}] wrote {path} ({len(out):,} tiles; lattice {crs} {t})")
    return out


def water_share(fire_key: str, force: bool = False) -> pd.DataFrame:
    """WorldCover water share (decision 019). See cover_share."""
    return cover_share("water", fire_key, force)


# ---------------------------------------------------------------------------
# Smoke mask report (issue #20): effect of the high-aerosol mask on one fire-year
# ---------------------------------------------------------------------------
def smoke_report(fire_key: str, year: int, out_dir: str = "results/a480_checks") -> None:
    """
    Share of clear observations the high-aerosol mask removes, per scene and in
    total, and tile NDVI with vs without it. Interactive (getInfo), chunked.
    Writes {out_dir}/smoke_{fire}_{year}_tiles.csv and _scenes.csv.
    """
    import pandas as pd

    grid = load_grid(fire_key)
    region = grid_region(grid)
    col = landsat_collection(year, region)
    proj = native_projection(col, "ndvi")

    # Per scene: share of cloud-clear pixels over the grid envelope flagged high aerosol (300 m sample).
    def scene_stats(im):
        clear = ee.Image(compute_landsat_ndvi(im)).mask().gt(0)
        high = not_high_aerosol(im).Not().And(clear)
        stats = ee.Image.cat(clear.rename("clear"), high.rename("high")).reduceRegion(
            ee.Reducer.sum(), region, scale=300, crs=proj["crs"], maxPixels=1e9
        )
        return ee.Feature(None, stats).set({"date": im.date().format("YYYY-MM-dd"), "id": im.get("system:index")})

    scenes = pd.DataFrame([f["properties"] for f in col.map(scene_stats).getInfo()["features"]])
    scenes["high_share_of_clear"] = scenes["high"] / scenes["clear"].where(scenes["clear"] > 0)
    scenes = scenes.sort_values("date")

    without = col.map(lambda im: clear_ndvi(im, smoke_mask=False))
    with_mask = col.map(clear_ndvi)
    image = ndvi_bands(without).rename(["ndvi_nomask", "n_obs_nomask"]).addBands(
        ndvi_bands(with_mask).rename(["ndvi", "n_obs"])
    )
    feats = tile_features(grid)
    rows = []
    for c in range(n_chunks(len(feats))):
        fc = image.reduceRegions(
            collection=ee.FeatureCollection(feats[c * GEE_CHUNK_SIZE:(c + 1) * GEE_CHUNK_SIZE]),
            reducer=ee.Reducer.mean().unweighted(),
            crs=proj["crs"], crsTransform=proj["crsTransform"], tileScale=TILE_SCALE,
        ).map(lambda f: ee.Feature(None, f.toDictionary()))
        rows += [f["properties"] for f in fc.getInfo()["features"]]
        logger.info(f"  chunk {c}: {len(rows):,} tiles")
    tiles = pd.DataFrame(rows)
    for col_name in ("ndvi", "ndvi_nomask"):
        if col_name not in tiles:
            tiles[col_name] = np.nan
    tiles["d_ndvi"] = tiles["ndvi"] - tiles["ndvi_nomask"]

    os.makedirs(out_dir, exist_ok=True)
    scenes.to_csv(f"{out_dir}/smoke_{fire_key}_{year}_scenes.csv", index=False)
    tiles.to_csv(f"{out_dir}/smoke_{fire_key}_{year}_tiles.csv", index=False)

    removed = 1 - tiles["n_obs"].sum() / tiles["n_obs_nomask"].sum()
    d = tiles["d_ndvi"].dropna()
    lost = int((tiles["ndvi"].isna() & tiles["ndvi_nomask"].notna()).sum())
    print(f"\nSmoke mask, {fire_key} {year} ({len(scenes)} scenes, {len(tiles):,} tiles)")
    print(f"  clear observations removed: {removed:.1%} "
          f"(mean per pixel {tiles['n_obs_nomask'].mean():.2f} → {tiles['n_obs'].mean():.2f})")
    print(f"  tiles that lose every observation: {lost}")
    print(f"  tile ΔNDVI (with − without mask): mean {d.mean():+.4f}, median {d.median():+.4f}, "
          f"p5 {d.quantile(0.05):+.4f}, p95 {d.quantile(0.95):+.4f}")
    print(f"  tiles with |ΔNDVI| > 0.02: {(d.abs() > 0.02).mean():.1%}; > 0.05: {(d.abs() > 0.05).mean():.1%}")
    # Decision 006's table: the same numbers per tile group (clean burned / clean control, as in 001).
    g = grid[["tile_id", "frac_in_perimeter", "dist_to_perimeter_m"]].merge(tiles, on="tile_id", how="left")
    groups = {"clean burned": g["frac_in_perimeter"] >= 1 - 1e-9,
              "clean control": (g["frac_in_perimeter"] == 0) & (g["dist_to_perimeter_m"] >= 480)}
    print("  by group: observations removed | median tile ΔNDVI | tiles |ΔNDVI| > 0.02 | tiles left with no observation")
    for name, sel in groups.items():
        s = g[sel]
        print(f"    {name:<13} (n={len(s):,}): {1 - s['n_obs'].sum() / s['n_obs_nomask'].sum():.1%} | "
              f"{s['d_ndvi'].median():+.4f} | {(s['d_ndvi'].dropna().abs() > 0.02).mean():.1%} | "
              f"{int((s['ndvi'].isna() & s['ndvi_nomask'].notna()).sum())}")
    print("  scenes with high aerosol (share of cloud-clear pixels over the grid envelope, 300 m sample):")
    for _, r in scenes[scenes["high_share_of_clear"] > 0.01].iterrows():
        print(f"    {r['date']}  {r['id']:<28} {r['high_share_of_clear']:.1%}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Export AlphaEarth, NDVI and s2a on the a480 grid (decision 001).")
    parser.add_argument("--product", choices=[*PRODUCTS, "all"], default="all")
    parser.add_argument("--fire", choices=[*ALL_FIRES, "all"], default="all")
    parser.add_argument("--years", type=int, nargs="+", default=YEARS)
    parser.add_argument("--dry-run", action="store_true", help="Resolve projections and chunks; launch nothing.")
    parser.add_argument("--chunks", type=int, nargs="+", default=None, help="Launch only these chunk indices.")
    parser.add_argument("--force", action="store_true", help="Launch even if a task with the same name is active.")
    parser.add_argument("--status", action="store_true", help="Show a480 task states and exit.")
    parser.add_argument("--verify", action="store_true", help="Check one tile against a local calculation.")
    parser.add_argument("--tile", default=None, help="Tile for --verify (default: a fully burned tile).")
    parser.add_argument("--smoke-report", action="store_true", help="NDVI with vs without the aerosol mask.")
    parser.add_argument("--water", action="store_true",
                        help="WorldCover water share per tile (decision 019), interactive → data/processed/water/.")
    parser.add_argument("--developed", action="store_true",
                        help="NLCD 2016 developed share (classes 21–24) per tile (#102), interactive → data/processed/developed/.")
    parser.add_argument("--level", type=int, default=GRID_TILE_SIZE_M,
                        help="Grid level in m (default 480). A finer level (e.g. 240, #104) exports alphaearth + ndvi "
                             "for the primary years in a few large tasks (see 'Finer levels').")
    parser.add_argument("--parts", type=int, nargs="+", default=None, help="Finer level: launch only these parts.")
    parser.add_argument("--part-tiles", type=int, default=LEVEL_PART_TILES,
                        help="Finer level: tiles per task (smaller only to relaunch a part that ran out of memory).")
    parser.add_argument("--check-level", action="store_true",
                        help="Finer level: batched path vs the 480 m code path on 40 tiles per fire (interactive).")
    args = parser.parse_args()

    ee.Initialize(project=GEE_PROJECT)
    fine = args.level != GRID_TILE_SIZE_M

    if args.status:
        status(f"_{level_tag(args.level)}_part", level_tag(args.level)) if fine else status()
        return

    if fine:
        fires = list(FIRES) if args.fire == "all" else [args.fire]
        if args.verify:  # one tile per fire and product, first primary year unless --years is given
            years = lambda f: args.years if args.years != YEARS else primary_years(f)[:1]
            results = [verify_tile(p, f, years(f)[0], args.tile, level=args.level) for f in fires for p in LEVEL_PRODUCTS]
            sys.exit(0 if all(results) else 1)
        if args.check_level:
            sys.exit(0 if all([check_level(args.level, f) for f in fires]) else 1)
        launch_level(args.level, fires, dry_run=args.dry_run, force=args.force, parts=args.parts,
                     part_tiles=args.part_tiles)
        return

    products = list(PRODUCTS) if args.product == "all" else [args.product]
    fires = list(FIRES) if args.fire == "all" else [args.fire]

    if args.water:
        if args.fire == "all":
            raise SystemExit("--water: name a fire (decision 019 uses it at the stress fires only)")
        water_share(args.fire, force=args.force)
        return

    if args.developed:
        if args.fire == "all":
            raise SystemExit("--developed: name a fire (#102 uses it at Camp only)")
        cover_share("developed", args.fire, force=args.force)
        return

    if args.smoke_report:
        for f in fires:
            for y in args.years:
                smoke_report(f, y)
        return

    if args.verify:
        results = [verify_tile(p, f, args.years[0], args.tile) for f in fires for p in products]
        sys.exit(0 if all(results) else 1)

    launch(products, fires, args.years, dry_run=args.dry_run, force=args.force, chunks=args.chunks)


if __name__ == "__main__":
    main()
