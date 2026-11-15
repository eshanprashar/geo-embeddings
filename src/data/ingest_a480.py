"""
ingest_a480.py — Earth Engine CSVs from export_a480.py → per-tile parquet (#20).

Input:  data/raw/{product}_a480/{fire}_{product}_{year}_a480_chunk{NNN}.csv
        (--download copies them from the Drive folder {product}_a480/)
Output: data/processed/{product}/{fire}_{year}_a480.parquet, the decision 001
        contract plus the std columns of decision 005 (#38); one row per grid
        tile, in grid order
          fire_key       str
          year           int
          tile_id        str
          n_pixels       int                 native pixels averaged (0 if none)
          embedding      list<float32>[64]   alphaearth; null if n_pixels == 0
          embedding_std  list<float32>[64]   alphaearth; population std; null if n_pixels < 2
          ndvi           float               ndvi; null if n_pixels == 0
          ndvi_std       float               ndvi; population std; null if n_pixels < 2
          ndvi_n_obs     float               ndvi; mean over the tile's pixels of the number of
                                             clear Jun–Sep observations (0 for pixels with none)

A fire-year is ingested only when every chunk is present. Existing outputs are
kept unless --force. The 500 m files ({fire}_alphaearth_{year}_500.parquet,
{fire}_{year}.parquet) are never touched.

Usage (from the project root):
    python src/data/ingest_a480.py --download     # Drive → data/raw/{product}_a480/, then ingest
    python src/data/ingest_a480.py --product ndvi --fire camp_fire --years 2018 2019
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

from constants import DATA_ROOT, FIRES, PROCESSED_DIR
from grid import load_grid
from export_a480 import EXTRA_BANDS, PRODUCTS, YEARS, n_chunks, output_names, task_description

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def raw_dir(product: str) -> Path:
    return DATA_ROOT / "raw" / f"{product}_a480"


def output_path(product: str, fire_key: str, year: int) -> Path:
    return PROCESSED_DIR / product / f"{fire_key}_{year}_a480.parquet"


def download(products: list[str]) -> None:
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

    for product in products:
        name = f"{product}_a480"
        folders = list_all(f"name = '{name}' and mimeType = 'application/vnd.google-apps.folder' "
                           "and trashed = false", "id")
        newest: dict[str, dict] = {}
        for folder in folders:
            for f in list_all(f"'{folder['id']}' in parents and trashed = false", "id, name, size, modifiedTime"):
                if f["name"].endswith(".csv") and f["modifiedTime"] > newest.get(f["name"], {}).get("modifiedTime", ""):
                    newest[f["name"]] = f
        dest = raw_dir(product)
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
    mean_cols, std_cols, count_cols = names["mean"], names["stdDev"], names["count"]
    extra_cols = {f"{band}_mean": out for band, out in EXTRA_BANDS.get(product, {}).items()}
    absent = [c for c in ["tile_id", *mean_cols, *std_cols, *count_cols, *extra_cols] if c not in raw.columns]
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

    counts = df[count_cols].fillna(0).to_numpy()
    if not (counts == counts[:, :1]).all():
        n_bad = int((~(counts == counts[:, :1]).all(axis=1)).sum())
        logger.warning(f"  {n_bad} tile(s) have different pixel counts across bands; n_pixels = minimum")
    n_pixels = counts.min(axis=1).astype("int64")

    values = df[mean_cols].to_numpy(dtype="float64")
    has = n_pixels > 0
    bad = has & np.isnan(values).any(axis=1)
    if bad.any():
        raise ValueError(f"{bad.sum()} tiles have n_pixels > 0 but a null mean")
    stds = df[std_cols].to_numpy(dtype="float64")
    has_std = n_pixels >= 2  # decision 005: null when n_pixels < 2
    bad = has_std & np.isnan(stds).any(axis=1)
    if bad.any():
        raise ValueError(f"{bad.sum()} tiles have n_pixels >= 2 but a null std")

    columns = {
        "fire_key": pa.array([fire_key] * len(df), pa.string()),
        "year": pa.array(np.full(len(df), year, dtype="int64")),
        "tile_id": pa.array(df["tile_id"], pa.string()),
        "n_pixels": pa.array(n_pixels),
    }
    if product == "alphaearth":
        list_f32 = pa.list_(pa.float32())
        columns["embedding"] = pa.array(
            [r if ok else None for r, ok in zip(values.astype("float32"), has)], type=list_f32
        )
        columns["embedding_std"] = pa.array(
            [r if ok else None for r, ok in zip(stds.astype("float32"), has_std)], type=list_f32
        )
    else:
        columns["ndvi"] = pa.array(np.where(has, values[:, 0], np.nan), from_pandas=True)
        columns["ndvi_std"] = pa.array(np.where(has_std, stds[:, 0], np.nan), from_pandas=True)
    for src, out in extra_cols.items():
        columns[out] = pa.array(df[src].to_numpy(dtype="float64"), from_pandas=True)
    return pa.table(columns)


def ingest(products: list[str], fires: list[str], years: list[int], force: bool) -> None:
    done, skipped, waiting, failed = 0, 0, [], []
    for fire_key in fires:
        grid_ids = load_grid(fire_key)["tile_id"]
        for product in products:
            expected = PRODUCTS[product]["expected_pixels"]
            for year in years:
                out = output_path(product, fire_key, year)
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
    parser.add_argument("--fire", choices=[*FIRES, "all"], default="all")
    parser.add_argument("--years", type=int, nargs="+", default=YEARS)
    parser.add_argument("--force", action="store_true", help="Overwrite existing a480 parquet files.")
    parser.add_argument("--download", action="store_true", help="First copy the CSVs from Drive into data/raw/.")
    args = parser.parse_args()

    products = list(PRODUCTS) if args.product == "all" else [args.product]
    fires = list(FIRES) if args.fire == "all" else [args.fire]
    if args.download:
        download(products)
    ingest(products, fires, args.years, args.force)


if __name__ == "__main__":
    main()
