"""
ingest_a480.py — Earth Engine CSVs from export_a480.py → per-tile parquet (#20).

Input:  data/raw/{product}_a480/{fire}_{product}_{year}_a480_chunk{NNN}.csv
        (--download copies them from the Drive folder {product}_a480/)
Output: data/processed/{product}/{fire}_{year}_a480.parquet (or, with --staging,
        data/interim/a480_staging/{product}/...), the decision 001 contract plus
        the statistics of decision 005; one row per grid tile, in grid order
          fire_key       str
          year           int
          tile_id        str
          n_pixels       int                 native pixels used (0 if none)
          embedding      list<float32>[64]   alphaearth mean; null if n_pixels == 0
          embedding_std  list<float32>[64]   population std; null if n_pixels < 2
          embedding_min  list<float32>[64]   null if n_pixels == 0
          embedding_max  list<float32>[64]   null if n_pixels == 0
          ndvi           float               ndvi mean; null if n_pixels == 0
          ndvi_std       float               population std; null if n_pixels < 2
          ndvi_min       float               null if n_pixels == 0
          ndvi_max       float               null if n_pixels == 0
          ndvi_n_obs     float               mean over the tile's pixels of the number of clear
                                             Jun–Sep observations (decision 006; 0 for pixels with none)
        s2a (decision 015) has two scalar bands, each with mean/_std/_min/_max:
          nbr, nbr_std, nbr_min, nbr_max     same-scene Sentinel-2 NBR (B8A, B12), clear pixels
          ndvi, ndvi_std, ndvi_min, ndvi_max same-scene Sentinel-2 NDVI (B8, B4), clear pixels
          clear_frac     float               share of the tile's 10 m frame pixels that are clear

A fire-year is ingested only when every chunk is present. Existing outputs are
kept unless --force. The 500 m files ({fire}_alphaearth_{year}_500.parquet,
{fire}_{year}.parquet) are never touched.

Usage (from the project root):
    python src/data/ingest_a480.py --download --staging   # Drive → data/raw/{product}_a480/ → staging
    python src/analysis/check_a480.py --staging            # check the staged run
    python src/data/ingest_a480.py --force                 # then replace data/processed
    python src/data/ingest_a480.py --product ndvi --fire camp_fire --years 2018 2019
    python src/data/ingest_a480.py --product s2a --download     # decision 015, recipe A fire-years only
    python src/data/ingest_a480.py --level 240 --download       # finer level (#104): alphaearth + ndvi, primary years

A finer level (--level 240) reads the batched exports of export_a480.py --level 240
(data/raw/a240/{fire}_a240_part{c}of{k}.csv, both products and both primary years in
each file, one row per product, year and tile) and writes data/processed/{product}/{fire}_{year}_a240.parquet with the same
contract and checks. The default (480) path is unchanged.
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import A480_STAGING_DIR, ALL_FIRES, DATA_ROOT, FIRES, PROCESSED_DIR
from grid import load_grid
import re
from collections import defaultdict

from constants import GRID_TILE_SIZE_M
from export_a480 import (EXTRA_BANDS, LEVEL_PRODUCTS, PRODUCTS, YEARS, level_tag, n_chunks, output_names,
                         primary_years, product_years, task_description)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def raw_dir(product: str) -> Path:
    return DATA_ROOT / "raw" / f"{product}_a480"


STAGING_DIR = A480_STAGING_DIR


def output_path(product: str, fire_key: str, year: int, root: Path = PROCESSED_DIR,
                level: int = GRID_TILE_SIZE_M) -> Path:
    return root / product / f"{fire_key}_{year}_{level_tag(level)}.parquet"


def level_raw_dir(level: int) -> Path:
    return DATA_ROOT / "raw" / level_tag(level)


def download(products: list[str], folders: list[tuple[str, Path]] | None = None) -> None:
    """
    Copy the CSVs in Drive folder {product}_a480/ to data/raw/{product}_a480/.

    Uses the Earth Engine login (its token includes the Drive scope). Earth Engine
    may create several Drive folders with the same name when tasks start at once,
    and a re-run export adds a second file with the same name, so every matching
    folder is read and the newest file per name wins. Files already present
    locally with the same size are skipped.
    """
    import io

    from ee import oauth
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaIoBaseDownload

    drive = build("drive", "v3", credentials=Credentials(None, **oauth.get_credentials_arguments()))

    def list_all(q: str, fields: str) -> list[dict]:
        out, token = [], None
        while True:
            resp = drive.files().list(q=q, fields=f"nextPageToken, files({fields})", pageSize=1000,
                                      pageToken=token).execute()
            out += resp.get("files", [])
            token = resp.get("nextPageToken")
            if not token:
                return out

    targets = folders if folders is not None else [(f"{p}_a480", raw_dir(p)) for p in products]
    for name, dest in targets:
        folders = list_all(f"name = '{name}' and mimeType = 'application/vnd.google-apps.folder' "
                           "and trashed = false", "id")
        newest: dict[str, dict] = {}
        for folder in folders:
            for f in list_all(f"'{folder['id']}' in parents and trashed = false", "id, name, size, modifiedTime"):
                if f["name"].endswith(".csv") and f["modifiedTime"] > newest.get(f["name"], {}).get("modifiedTime", ""):
                    newest[f["name"]] = f
        dest.mkdir(parents=True, exist_ok=True)
        fetched = 0
        for fname, f in sorted(newest.items()):
            path = dest / fname
            if path.exists() and path.stat().st_size == int(f.get("size", -1)):
                continue
            buf = io.BytesIO()
            downloader = MediaIoBaseDownload(buf, drive.files().get_media(fileId=f["id"]))
            done = False
            while not done:
                _, done = downloader.next_chunk()
            path.write_bytes(buf.getvalue())
            fetched += 1
        logger.info(f"{name}: {len(folders)} Drive folder(s), {len(newest)} CSV(s), downloaded {fetched} → {dest}")


def read_chunks(product: str, fire_key: str, year: int, n_tiles: int, input_dir: Path) -> pd.DataFrame | None:
    paths = [input_dir / f"{task_description(product, fire_key, year, c)}.csv" for c in range(n_chunks(n_tiles))]
    missing = [p.name for p in paths if not p.exists()]
    if missing:
        logger.info(f"  {product} {fire_key} {year}: waiting for {len(missing)}/{len(paths)} chunk(s)")
        return None
    return pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)


def to_contract(raw: pd.DataFrame, grid_ids: pd.Series, product: str, fire_key: str, year: int) -> pa.Table:
    """Validate an export and shape it into one row per grid tile."""
    bands = PRODUCTS[product]["bands"]
    names = output_names(raw.columns, bands)
    extra_cols = {f"{band}_mean": out for band, out in EXTRA_BANDS.get(product, {}).items()}
    absent = [c for c in ["tile_id", *(c for cols in names.values() for c in cols), *extra_cols]
              if c not in raw.columns]
    if absent:
        raise ValueError(f"columns missing from export: {absent[:5]}…")

    dup = raw["tile_id"].duplicated()
    if dup.any():
        raise ValueError(f"{dup.sum()} duplicate tile_ids in export")
    unknown = ~raw["tile_id"].isin(grid_ids)
    if unknown.any():
        raise ValueError(f"{unknown.sum()} tile_ids not in the grid, e.g. {raw.loc[unknown, 'tile_id'].iloc[0]}")

    absent_tiles = ~grid_ids.isin(raw["tile_id"])
    if absent_tiles.any():
        raise ValueError(f"{absent_tiles.sum()} grid tiles absent from export")
    df = pd.DataFrame({"tile_id": grid_ids}).merge(raw, on="tile_id", how="left", validate="1:1")

    counts = df[names["count"]].fillna(0).to_numpy()
    if not (counts == counts[:, :1]).all():  # decision 005: every band's count must agree
        n_bad = int((~(counts == counts[:, :1]).all(axis=1)).sum())
        raise ValueError(f"{n_bad} tile(s) have different pixel counts across bands")
    n_pixels = counts[:, 0].astype("int64")

    has = n_pixels > 0
    has_std = n_pixels >= 2  # decision 005: std null when n_pixels < 2 (Earth Engine returns 0)
    stats = {}
    for stat, need in (("mean", has), ("stdDev", has_std), ("min", has), ("max", has)):
        v = df[names[stat]].to_numpy(dtype="float64")
        bad = need & np.isnan(v).any(axis=1)
        if bad.any():
            raise ValueError(f"{bad.sum()} tiles have n_pixels {'>= 2' if stat == 'stdDev' else '> 0'} but a null {stat}")
        stats[stat] = (v, need)
    lo, hi, mu = stats["min"][0][has], stats["max"][0][has], stats["mean"][0][has]
    if not ((lo <= mu + 1e-9) & (mu <= hi + 1e-9)).all():
        raise ValueError("min <= mean <= max violated")

    columns = {
        "fire_key": pa.array([fire_key] * len(df), pa.string()),
        "year": pa.array(np.full(len(df), year, dtype="int64")),
        "tile_id": pa.array(df["tile_id"], pa.string()),
        "n_pixels": pa.array(n_pixels),
    }
    suffix = {"mean": "", "stdDev": "_std", "min": "_min", "max": "_max"}
    if product == "alphaearth":
        for stat, (v, need) in stats.items():
            columns[f"embedding{suffix[stat]}"] = pa.array(
                [r if ok else None for r, ok in zip(v.astype("float32"), need)], type=pa.list_(pa.float32())
            )
    else:  # scalar bands (ndvi: NDVI; s2a: nbr, ndvi), one column per band and statistic
        for i, band in enumerate(bands):
            for stat, (v, need) in stats.items():
                columns[f"{band.lower()}{suffix[stat]}"] = pa.array(np.where(need, v[:, i], np.nan), from_pandas=True)
    for src, out in extra_cols.items():
        columns[out] = pa.array(df[src].to_numpy(dtype="float64"), from_pandas=True)
    return pa.table(columns)


PART_RE = re.compile(r"_part(\d{3})of(\d{3})\.csv$")


def read_level_parts(fire_key: str, level: int, input_dir: Path) -> pd.DataFrame | None:
    """Every part of one complete plan for the fire (the plan with the most parts, if a relaunch completed too)."""
    plans: dict[int, dict[int, Path]] = defaultdict(dict)
    for path in input_dir.glob(f"{fire_key}_{level_tag(level)}_part*of*.csv"):
        m = PART_RE.search(path.name)
        plans[int(m[2])][int(m[1])] = path
    complete = sorted(k for k, got in plans.items() if set(got) == set(range(k)))
    if not complete:
        have = {k: len(got) for k, got in plans.items()}
        logger.info(f"  {level_tag(level)} {fire_key}: waiting for parts (have {have or 'none'})")
        return None
    k = complete[-1]
    return pd.concat([pd.read_csv(plans[k][c]) for c in range(k)], ignore_index=True)


def split_level(raw: pd.DataFrame, product: str, year: int, level: int) -> pd.DataFrame:
    """One product-year of a batched export, shaped like a 480 m chunk (tile_id + '{band}_{stat}' columns)."""
    sub = raw[(raw["product"] == product) & (raw["year"] == year)].reset_index(drop=True)
    out = sub.drop(columns=["product", "year", "ix", "iy"])
    out.insert(0, "tile_id", [f"{level_tag(level)}_{int(a)}_{int(b)}" for a, b in zip(sub["ix"], sub["iy"])])
    return out


def ingest_level(level: int, fires: list[str], force: bool, root: Path = PROCESSED_DIR) -> None:
    done, skipped, waiting, failed = 0, 0, [], []
    for fire_key in fires:
        grid_ids = load_grid(fire_key, level)["tile_id"]
        todo = [(p, y) for p in LEVEL_PRODUCTS for y in primary_years(fire_key)
                if force or not output_path(p, fire_key, y, root, level).exists()]
        skipped += 2 * len(LEVEL_PRODUCTS) - len(todo)
        if not todo:
            continue
        raw = read_level_parts(fire_key, level, level_raw_dir(level))
        if raw is None:
            waiting.append(fire_key)
            continue
        for product, year in todo:
            expected = PRODUCTS[product]["expected_pixels"] * (level / GRID_TILE_SIZE_M) ** 2
            out = output_path(product, fire_key, year, root, level)
            try:
                table = to_contract(split_level(raw, product, year, level), grid_ids, product, fire_key, year)
            except ValueError as e:
                logger.error(f"  {product} {fire_key} {year}: {e}")
                failed.append(f"{product} {fire_key} {year}")
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            pq.write_table(table, out)
            n = table["n_pixels"].to_numpy()
            logger.info(f"  {product} {fire_key} {year}: {len(n):,} tiles, {int((n == 0).sum())} empty, "
                        f"{int((n >= 0.9 * expected).sum()):,} ≥90% of {expected:g}, median n_pixels "
                        f"{int(np.median(n))} → {out.name}")
            done += 1
    logger.info(f"Ingested {done}, kept {skipped} existing, waiting for {len(waiting)} fire(s), failed {len(failed)}.")
    for f in failed:
        logger.error(f"  failed: {f}")


def ingest(products: list[str], fires: list[str], years: list[int], force: bool, root: Path = PROCESSED_DIR) -> None:
    done, skipped, waiting, failed = 0, 0, [], []
    for fire_key in fires:
        grid_ids = load_grid(fire_key)["tile_id"]
        for product in products:
            expected = PRODUCTS[product]["expected_pixels"]
            for year in product_years(product, fire_key, years):
                out = output_path(product, fire_key, year, root)
                if out.exists() and not force:
                    skipped += 1
                    continue
                raw = read_chunks(product, fire_key, year, len(grid_ids), raw_dir(product))
                if raw is None:
                    waiting.append(f"{product} {fire_key} {year}")
                    continue
                try:
                    table = to_contract(raw, grid_ids, product, fire_key, year)
                except ValueError as e:
                    logger.error(f"  {product} {fire_key} {year}: {e}")
                    failed.append(f"{product} {fire_key} {year}")
                    continue
                out.parent.mkdir(parents=True, exist_ok=True)
                pq.write_table(table, out)
                n = table["n_pixels"].to_numpy()
                logger.info(
                    f"  {product} {fire_key} {year}: {len(n):,} tiles, {int((n == 0).sum())} empty, "
                    f"{int((n >= 0.9 * expected).sum()):,} ≥90% full, median n_pixels {int(np.median(n))} → {out.name}"
                )
                done += 1

    logger.info(f"Ingested {done}, kept {skipped} existing, waiting for chunks {len(waiting)}, failed {len(failed)}.")
    for f in failed:
        logger.error(f"  failed: {f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a480 Earth Engine exports (decision 001 contract).")
    parser.add_argument("--product", choices=[*PRODUCTS, "all"], default="all")
    parser.add_argument("--fire", choices=[*ALL_FIRES, "all"], default="all")
    parser.add_argument("--years", type=int, nargs="+", default=YEARS)
    parser.add_argument("--force", action="store_true", help="Overwrite existing a480 parquet files.")
    parser.add_argument("--download", action="store_true", help="First copy the CSVs from Drive into data/raw/.")
    parser.add_argument("--staging", action="store_true",
                        help=f"Write to {STAGING_DIR} instead of data/processed (check before replacing).")
    parser.add_argument("--level", type=int, default=GRID_TILE_SIZE_M,
                        help="Grid level in m (default 480); a finer level reads export_a480.py --level batches (#104).")
    args = parser.parse_args()

    products = list(PRODUCTS) if args.product == "all" else [args.product]
    fires = list(FIRES) if args.fire == "all" else [args.fire]
    if args.level != GRID_TILE_SIZE_M:
        if args.download:
            download([], folders=[(level_tag(args.level), level_raw_dir(args.level))])
        ingest_level(args.level, fires, args.force, root=STAGING_DIR if args.staging else PROCESSED_DIR)
        return
    if args.download:
        download(products)
    ingest(products, fires, args.years, args.force, root=STAGING_DIR if args.staging else PROCESSED_DIR)


if __name__ == "__main__":
    main()
