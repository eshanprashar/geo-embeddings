"""
ingest_clay.py — Clay v1.5 patch embeddings pooled onto the canonical a480 grid (#26).

Reads the 80 m Clay patch maps written by clay_inference.py (decision 010: one
Zarr v3 group per fire-year-recipe in gs://geo-embeddings-clay-usw1/clay_embeddings/)
and pools the patches into grid tiles, following decisions 001 (centre-in,
unweighted) and 005 (mean, std, min, max).

How
---
For each run (fire, year, recipe) in the manifest:
  1. Optionally download the Zarr map to data/raw/clay_embeddings/ (--download).
  2. Patch (i, j) covers image pixels 8i…8i+7 (rows), 8j…8j+7 (cols); its centre is
     x = x0 + (j + 0.5)·80, y = y0 − (i + 0.5)·80 in the fire's UTM zone. Transform
     the centres to EPSG:5070 and assign ix = floor((x − 15)/480), iy = floor((y − 15)/480).
  3. Read the map in strips of rows. NaN patches (the image's outer ring, and every
     patch with a nodata pixel) are left out of every statistic and of n_pixels.
     Valid patches are cast to float64 and added to per-tile accumulators
     (n, Σx, Σx²; running min / max), shared with the TESSERA extractor.
  4. mean = Σx/n, std = sqrt(max(Σx²/n − mean², 0)) (population), cast to float32.

Output (decision 001 contract + decision 005 statistics), one row per grid tile in
grid order, at data/processed/{product}/{fire}_{year}_a480.parquet, where product
is `clay` for recipe A (headline) and `clay_b` for recipe B (Camp sensitivity).
The event-timed Camp pair (decision 016; recipes Epre, Epost, both 2018) goes to
data/processed/clay_event/{fire}_{pre,post}_a480.parquet, named by role, not year:
    fire_key       str
    year           int
    tile_id        str
    n_pixels       int                   valid patches whose centres fall in the tile
    embedding      list<float32>[1024]   mean; null if n_pixels == 0
    embedding_std  list<float32>[1024]   population std; null if n_pixels < 2
    embedding_min  list<float32>[1024]   null if n_pixels == 0
    embedding_max  list<float32>[1024]   null if n_pixels == 0
    clear_frac     float  (A, Epre, Epost) tile mean of the patch `clear` fraction; null if n_pixels == 0
    n_obs_mean     float  (recipe B)     tile mean of the patch mean `n_obs`; null if n_pixels == 0
    n_nan_patches  int                   NaN (nodata) patches whose centres fall in the tile
The QA column is not a filter (decision 003: analysis decides). The parquet schema
metadata records the run (recipe, dates, source Zarr, Clay commit, checkpoint).
A summary line per run is appended to _ingest_log.jsonl next to the outputs.

Usage (from the project root):
    python src/data/ingest_clay.py --fire camp_fire --download --check-tile
    python src/data/ingest_clay.py --download --prune      # every run; delete each local map after it passes
    python src/data/ingest_clay.py --report                # coverage table from the written files
    python src/data/ingest_clay.py --level 240 --recipe A --check-tile   # finer level (#104): {fire}_{year}_a240.parquet

At a finer level (--level 240) patches are assigned with the same centre-in rule at that
tile size; outputs go to {product}/{fire}_{year}_a{level}.parquet and _ingest_log_a{level}.jsonl.
--mean-only drops embedding_std/_min/_max (decision 018 when adopted); the 480 m default writes all four.
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import zarr
from pyproj import Transformer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import (  # noqa: E402
    CLAY_BUCKET,
    CLAY_DIM,
    CLAY_EMBED_LOCAL_DIR,
    CLAY_EMBED_MANIFEST,
    CLAY_EMBED_PREFIX,
    CLAY_EVENT_PRODUCT,
    CLAY_EVENT_ROLE,
    CLAY_EXPECTED_PATCHES,
    CLAY_PATCH_M,
    CLAY_PRODUCTS,
    CLAY_QA_COLUMN,
    ALL_FIRES,
    FIRES,
    GRID_COVERAGE_MIN,
    GRID_CRS,
    GRID_ORIGIN_M,
    GRID_TILE_SIZE_M,
    PROCESSED_DIR,
)
from extract_tessera_embeddings import Accumulator, TileLookup, to_table  # noqa: E402
from grid import load_grid, tile_bounds  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger(__name__)

STRIP_ROWS = 32  # patch rows per read: one Zarr chunk row (chunks are 32 × 32 × 1024)
RECIPE_PRODUCT = {recipe: product for product, recipe in CLAY_PRODUCTS.items()}
RECIPE_PRODUCT.update({recipe: CLAY_EVENT_PRODUCT for recipe in CLAY_EVENT_ROLE})  # decision 016
MIN_FULL = GRID_COVERAGE_MIN * CLAY_EXPECTED_PATCHES  # 32.4: the coverage filter (decision 001, 009)


def run_name(fire_key: str, year: int, recipe: str) -> str:
    return f"{fire_key}_{year}_{recipe}"


def zarr_path(name: str) -> Path:
    return CLAY_EMBED_LOCAL_DIR / f"{name}.zarr"


def output_path(fire_key: str, year: int, recipe: str, root: Path = PROCESSED_DIR,
                level: int = GRID_TILE_SIZE_M) -> Path:
    key = CLAY_EVENT_ROLE.get(recipe, year)  # event pair: both images are 2018, so the file is named by role
    return root / RECIPE_PRODUCT[recipe] / f"{fire_key}_{key}_a{level}.parquet"


def expected_patches(level: int = GRID_TILE_SIZE_M) -> float:
    """~80 m patches in a full tile: 36 at 480 m, 9 at 240 m (7–10 by geometry at 240 m; #104)."""
    return CLAY_EXPECTED_PATCHES * (level / GRID_TILE_SIZE_M) ** 2


def load_manifest() -> pd.DataFrame:
    m = pd.read_csv(CLAY_EMBED_MANIFEST)
    m["transform"] = m["transform"].map(json.loads)
    return m


def download(name: str) -> Path:
    """Copy one run's Zarr map (and its run record) from the bucket; skip if already complete."""
    dest = zarr_path(name)
    CLAY_EMBED_LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    src = f"gs://{CLAY_BUCKET}/{CLAY_EMBED_PREFIX}"
    if not (dest / "zarr.json").exists() or not (CLAY_EMBED_LOCAL_DIR / f"{name}.json").exists():
        logger.info(f"{name}: downloading {src}/{name}.zarr")
        subprocess.run(["gcloud", "storage", "rsync", "--recursive", f"{src}/{name}.zarr", str(dest)], check=True)
        subprocess.run(["gcloud", "storage", "cp", f"{src}/{name}.json", f"{src}/{name}_token_similarity.csv",
                        str(CLAY_EMBED_LOCAL_DIR)], check=True)
    else:  # rsync is cheap when complete, and finishes a partial copy
        subprocess.run(["gcloud", "storage", "rsync", "--recursive", "--quiet", f"{src}/{name}.zarr", str(dest)],
                       check=True)
    return dest


# ---------------------------------------------------------------------------
# Patch geometry
# ---------------------------------------------------------------------------
def patch_centres(transform: list[float], rows: np.ndarray, cols: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """UTM centres of patches (rows[k], cols[k]) for an 80 m north-up transform [a, 0, x0, 0, e, y0]."""
    a, b, x0, d, e, y0 = transform
    if b != 0 or d != 0 or a != CLAY_PATCH_M or e != -CLAY_PATCH_M:
        raise ValueError(f"unexpected patch transform {transform}")
    return x0 + (cols + 0.5) * a, y0 + (rows + 0.5) * e


def grid_index(x: np.ndarray, y: np.ndarray, level: int = GRID_TILE_SIZE_M) -> tuple[np.ndarray, np.ndarray]:
    """Decision 001's assignment rule in GRID_CRS metres."""
    ix = np.floor((x - GRID_ORIGIN_M) / level).astype(np.int64)
    iy = np.floor((y - GRID_ORIGIN_M) / level).astype(np.int64)
    return ix, iy


# ---------------------------------------------------------------------------
# One run
# ---------------------------------------------------------------------------
def pool_run(rec: pd.Series, grid, level: int = GRID_TILE_SIZE_M) -> tuple[Accumulator, dict]:
    """Pool one Zarr map into grid tiles. Returns the accumulator and per-tile QA arrays + counts."""
    name = run_name(rec["fire"], int(rec["year"]), rec["recipe"])
    root = zarr.open_group(str(zarr_path(name)), mode="r")
    attrs = dict(root.attrs)
    for key in ("crs", "transform"):
        if attrs[key] != rec[key]:
            raise ValueError(f"{name}: Zarr {key} {attrs[key]} differs from the manifest {rec[key]}")
    emb, qa_arr, views_arr = root["embedding"], root["qa"], root["n_views"]
    ph, pw, dim = emb.shape
    if dim != CLAY_DIM or (ph, pw) != (int(rec["height"]), int(rec["width"])):
        raise ValueError(f"{name}: embedding shape {emb.shape} vs manifest {rec['height']} × {rec['width']}")

    n_tiles = len(grid)
    lookup = TileLookup(grid["ix"].to_numpy(), grid["iy"].to_numpy())
    to_grid = Transformer.from_crs(attrs["crs"], GRID_CRS, always_xy=True)
    acc = Accumulator(n_tiles, CLAY_DIM)
    qa_sum = np.zeros(n_tiles)
    n_nan = np.zeros(n_tiles, np.int64)
    views_min = np.full(n_tiles, np.iinfo(np.int64).max)
    counts = {"patches": ph * pw, "valid": 0, "nan": 0, "valid_in_grid": 0, "nan_in_grid": 0, "partial_nan": 0}

    for r0 in range(0, ph, STRIP_ROWS):
        r1 = min(r0 + STRIP_ROWS, ph)
        block = np.asarray(emb[r0:r1]).reshape(-1, dim)  # float16
        isnan = np.isnan(block)
        nan_any, nan_all = isnan.any(axis=1), isnan.all(axis=1)
        counts["partial_nan"] += int((nan_any & ~nan_all).sum())
        rows, cols = np.divmod(np.arange(r0 * pw, r1 * pw), pw)
        ux, uy = patch_centres(attrs["transform"], rows, cols)
        gx, gy = to_grid.transform(ux, uy)
        tile = lookup(*grid_index(gx, gy, level))
        in_grid = tile >= 0
        valid = ~nan_any
        counts["valid"] += int(valid.sum())
        counts["nan"] += int(nan_any.sum())
        counts["nan_in_grid"] += int((in_grid & nan_any).sum())
        keep = in_grid & valid
        counts["valid_in_grid"] += int(keep.sum())
        n_nan += np.bincount(tile[in_grid & nan_any], minlength=n_tiles)
        if not keep.any():
            continue
        t = tile[keep]
        acc.add(t, block[keep].astype(np.float32))
        qa = np.asarray(qa_arr[r0:r1]).ravel()[keep].astype(np.float64)
        qa_sum += np.bincount(t, weights=qa, minlength=n_tiles)
        views = np.asarray(views_arr[r0:r1]).ravel()[keep].astype(np.int64)
        np.minimum.at(views_min, t, views)

    if counts["partial_nan"]:
        raise ValueError(f"{name}: {counts['partial_nan']} patches are only partly NaN (expected all-or-nothing)")
    has = acc.n > 0
    qa_mean = np.full(n_tiles, np.nan)
    qa_mean[has] = qa_sum[has] / acc.n[has]
    views_min = np.where(has, views_min, 0)
    return acc, {"qa_mean": qa_mean, "n_nan": n_nan, "views_min": views_min, "counts": counts, "attrs": attrs}


def check_tile(rec: pd.Series, grid, table: pa.Table, acc: Accumulator, level: int = GRID_TILE_SIZE_M) -> dict:
    """Recompute one full tile with numpy from its own window of the map (decision 005 check)."""
    name = run_name(rec["fire"], int(rec["year"]), rec["recipe"])
    full = (acc.n >= expected_patches(level)) & (acc.n_strips >= 2)  # prefer a tile merged across strips
    if not full.any():
        full = acc.n >= expected_patches(level)
    row = int(np.flatnonzero(full)[len(np.flatnonzero(full)) // 2])
    tile = grid.iloc[row]
    x0, y0, x1, y1 = tile_bounds(int(tile["ix"]), int(tile["iy"]), level)

    root = zarr.open_group(str(zarr_path(name)), mode="r")
    tf = root.attrs["transform"]
    to_utm = Transformer.from_crs(GRID_CRS, root.attrs["crs"], always_xy=True)
    cx, cy = to_utm.transform([x0, x1, x0, x1], [y0, y0, y1, y1])
    c0 = max(int(np.floor((min(cx) - tf[2]) / tf[0])) - 2, 0)
    c1 = int(np.ceil((max(cx) - tf[2]) / tf[0])) + 2
    r0 = max(int(np.floor((max(cy) - tf[5]) / tf[4])) - 2, 0)
    r1 = int(np.ceil((min(cy) - tf[5]) / tf[4])) + 2
    win = np.asarray(root["embedding"][r0:r1, c0:c1]).astype(np.float32)
    rr, cc = np.meshgrid(np.arange(r0, r0 + win.shape[0]), np.arange(c0, c0 + win.shape[1]), indexing="ij")
    ux, uy = patch_centres(tf, rr.ravel(), cc.ravel())
    gx, gy = Transformer.from_crs(root.attrs["crs"], GRID_CRS, always_xy=True).transform(ux, uy)
    inside = (gx >= x0) & (gx < x1) & (gy >= y0) & (gy < y1)  # half-open, as floor() assigns
    px = win.reshape(-1, CLAY_DIM)[inside]
    px = px[~np.isnan(px).any(axis=1)].astype(np.float64)
    ref = {
        "embedding": px.mean(axis=0),
        "embedding_std": px.std(axis=0, ddof=0),
        "embedding_min": px.min(axis=0),
        "embedding_max": px.max(axis=0),
    }
    out = {"run": name, "tile_id": tile["tile_id"], "n_ingest": int(table["n_pixels"][row].as_py()),
           "n_numpy": int(len(px)), "strips_merged": int(acc.n_strips[row])}
    ok = out["n_ingest"] == out["n_numpy"]
    for col, r in ref.items():
        if col not in table.column_names:  # --mean-only
            continue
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


def ingest_run(rec: pd.Series, root: Path, force: bool, do_check: bool, level: int = GRID_TILE_SIZE_M,
               mean_only: bool = False) -> dict | None:
    fire_key, year, recipe = rec["fire"], int(rec["year"]), rec["recipe"]
    name = run_name(fire_key, year, recipe)
    out_path = output_path(fire_key, year, recipe, root, level)
    if out_path.exists() and not force:
        logger.info(f"{name}: {out_path} exists, skipping (--force to redo)")
        return None
    if not zarr_path(name).exists():
        raise FileNotFoundError(f"{zarr_path(name)} missing; run with --download")
    grid = load_grid(fire_key, level)
    t0 = datetime.now(timezone.utc)
    acc, extra = pool_run(rec, grid, level)
    stats = acc.finalize()
    attrs = extra["attrs"]
    metadata = {
        "product": RECIPE_PRODUCT[recipe], "recipe": recipe, "dates": rec["dates"],
        "source_zarr": rec["zarr"], "patch_crs": attrs["crs"], "patch_transform": json.dumps(attrs["transform"]),
        "qa_column": CLAY_QA_COLUMN[recipe], "qa_source": attrs.get("qa", ""),
        "clay_commit": attrs.get("clay_commit", ""), "checkpoint_sha256": attrs.get("checkpoint_sha256", ""),
        "method": "decision 001 centre-in unweighted mean + decision 005 std/min/max over 80 m Clay patches "
                  "(decision 010); NaN patches excluded"
                  + (f"; {level} m tiles" if level != GRID_TILE_SIZE_M else "")
                  + ("; mean only (std/min/max dropped)" if mean_only else ""),
        "created": t0.isoformat(timespec="seconds"),
    }
    table = to_table(fire_key, year, grid["tile_id"].to_numpy(), stats, metadata)
    has = stats["n"] > 0
    qa = pa.array(np.where(has, extra["qa_mean"], np.nan), pa.float64(), mask=~has)
    table = table.append_column(CLAY_QA_COLUMN[recipe], qa)
    table = table.append_column("n_nan_patches", pa.array(extra["n_nan"].astype(np.int64)))
    table = table.replace_schema_metadata({k: str(v) for k, v in metadata.items()})

    if mean_only:
        table = table.drop_columns(["embedding_std", "embedding_min", "embedding_max"])
    check = check_tile(rec, grid, table, acc, level) if do_check else None
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp)
    tmp.replace(out_path)

    n = stats["n"]
    c = extra["counts"]
    clear_qa = CLAY_QA_COLUMN[recipe] == "clear_frac"
    min_full = GRID_COVERAGE_MIN * expected_patches(level)
    full = n >= min_full
    short = (n > 0) & ~full
    summary = {
        "run": name, "product": RECIPE_PRODUCT[recipe], "tiles": len(n),
        "tiles_full": int(full.sum()), "tiles_short": int(short.sum()), "tiles_empty": int((n == 0).sum()),
        "tiles_short_with_nan_patches": int(((n < min_full) & (extra["n_nan"] > 0)).sum()),
        "n_pixels_median": float(np.median(n)), "n_pixels_min": int(n.min()), "n_pixels_max": int(n.max()),
        "patches_valid_in_grid": c["valid_in_grid"], "patches_nan_in_grid": c["nan_in_grid"],
        "patches_valid": c["valid"], "patches_nan": c["nan"],
        "views_min_in_grid": int(extra["views_min"][has].min()) if has.any() else None,
        f"tiles_{CLAY_QA_COLUMN[recipe]}_lt1" if clear_qa else "n_obs_mean_min":
            int((extra["qa_mean"][has] < 1).sum()) if clear_qa else float(np.nanmin(extra["qa_mean"])),
        "size_mb": round(out_path.stat().st_size / 1e6, 1),
        "check": check, "created": metadata["created"],
    }
    if c["valid_in_grid"] != int(n.sum()):
        raise AssertionError(f"{name}: patches in grid {c['valid_in_grid']} != Σ n_pixels {int(n.sum())}")
    logger.info(f"{name}: {json.dumps({k: v for k, v in summary.items() if k != 'check'})}")
    log = "_ingest_log.jsonl" if level == GRID_TILE_SIZE_M else f"_ingest_log_a{level}.jsonl"
    with open(out_path.parent / log, "a") as f:
        f.write(json.dumps(summary) + "\n")
    return summary


# ---------------------------------------------------------------------------
# Coverage report from the written files
# ---------------------------------------------------------------------------
def report(root: Path = PROCESSED_DIR) -> pd.DataFrame:
    """Per fire-year: tiles by coverage, and how many fall short because of NaN (nodata) patches."""
    rows = []
    for rec in load_manifest().itertuples():
        path = output_path(rec.fire, int(rec.year), rec.recipe, root)
        if not path.exists():
            continue
        qa_col = CLAY_QA_COLUMN[rec.recipe]
        df = pd.read_parquet(path, columns=["n_pixels", "n_nan_patches", qa_col])
        n, nan = df["n_pixels"], df["n_nan_patches"]
        short = n < MIN_FULL
        rows.append({
            "fire": rec.fire, "year": int(rec.year), "recipe": rec.recipe, "tiles": len(df),
            "full": int((~short).sum()), "short": int(short.sum()),
            "short_with_nan": int((short & (nan > 0)).sum()),
            "short_by_nan": int((short & (n + nan >= MIN_FULL)).sum()),  # would pass without the NaN patches
            "n_median": float(n.median()), "n_min": int(n.min()), "n_max": int(n.max()),
            "qa": qa_col, "qa_min": float(df[qa_col].min()),
            "qa_lt1": int((df[qa_col] < 1).sum()) if qa_col == "clear_frac" else None,  # clear fraction < 1
        })
    out = pd.DataFrame(rows)
    if len(out):
        out["qa_lt1"] = out["qa_lt1"].astype("Int64")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Clay patch embeddings → a480 tile tables (#26).")
    parser.add_argument("--fire", nargs="+", choices=list(ALL_FIRES), default=list(FIRES))
    parser.add_argument("--recipe", nargs="+", choices=list(RECIPE_PRODUCT), default=list(RECIPE_PRODUCT))
    parser.add_argument("--years", nargs="+", type=int)
    parser.add_argument("--download", action="store_true", help="fetch missing Zarr maps from the bucket first")
    parser.add_argument("--prune", action="store_true",
                        help="delete each local Zarr map after its parquet is written and checked")
    parser.add_argument("--check-tile", action="store_true", help="numpy check on one full tile per run (005)")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--root", type=Path, default=PROCESSED_DIR, help="output root (default data/processed)")
    parser.add_argument("--report", action="store_true", help="only print the coverage table")
    parser.add_argument("--level", type=int, default=GRID_TILE_SIZE_M, help="Grid level in m (default 480; #104).")
    parser.add_argument("--mean-only", action="store_true", help="Drop embedding_std/_min/_max from the output.")
    args = parser.parse_args()

    if not args.report:
        m = load_manifest()
        m = m[m["fire"].isin(args.fire) & m["recipe"].isin(args.recipe)]
        if args.years:
            m = m[m["year"].isin(args.years)]
        logger.info(f"{len(m)} runs: {', '.join(run_name(r.fire, int(r.year), r.recipe) for r in m.itertuples())}")
        for _, rec in m.iterrows():
            name = run_name(rec["fire"], int(rec["year"]), rec["recipe"])
            if args.download:
                download(name)
            ingest_run(rec, args.root, args.force, args.check_tile, args.level, args.mean_only)
            if args.prune and output_path(rec["fire"], int(rec["year"]), rec["recipe"], args.root, args.level).exists():
                logger.info(f"{name}: pruning local map {zarr_path(name)}")
                shutil.rmtree(zarr_path(name))
    pd.set_option("display.width", 200)
    if args.level == GRID_TILE_SIZE_M:
        print(report(args.root).to_string(index=False))


if __name__ == "__main__":
    main()
