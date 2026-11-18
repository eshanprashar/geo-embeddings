"""
export_s2_clay.py — Sentinel-2 input imagery for Clay v1.5 (#24, decision 003).

Decision 003 (docs/decisions/003-clay-input.md) fixes the recipe, the
pre-registered choice rule, the mask and the export frame. In short:

  recipe A  one acquisition date (all granules of that date mosaicked) within
            ±30 days of the fire's target day (CLAY_TARGET_DATE), ≥ 95% of ring
            pixels clear, pre and post dates ≤ 30 days apart by day-of-year
  recipe B  1 Jun – 30 Sep per-pixel, per-band median of clear observations
            (decision 006), plus n_obs
  rule      A for every fire if A qualifies at all 5 fires, else B for every
            fire; Camp gets both

Frame (per fire, reused for every year and recipe): the fire's UTM zone, 10 m
pixels with the origin on a multiple of 20 m (the Sentinel-2 granule lattice,
so 20 m bands become exact 2 × 2 blocks, as in Clay's training), extent = ring
tiles + one chip (2,560 m), width and height rounded up to multiples of 256 px.
Chips are cut from the image origin.

Usage (from the project root):
    python src/data/export_s2_clay.py --frames                       # frame per fire
    python src/data/export_s2_clay.py --mask-report --fire dixie_fire --years 2020
    python src/data/export_s2_clay.py --inventory                    # clear-date inventory, 10 fire-years
    python src/data/export_s2_clay.py --export --fire camp_fire --recipe A B
    python src/data/export_s2_clay.py --status
    python src/data/export_s2_clay.py --manifest                     # bucket listing → manifest.csv
    python src/data/export_s2_clay.py --quicklooks
"""

import argparse
import json
import logging
import math
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

import ee
import geopandas as gpd
import pandas as pd
import shapely
from shapely.geometry import mapping

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (
    CLAY_BUCKET,
    CLAY_BUCKET_PREFIX,
    CLAY_CHIP_PX,
    CLAY_GSD_M,
    CLAY_S2_BANDS,
    CLAY_TARGET_DATE,
    DATA_ROOT,
    FIRE_YEAR_CONFIG,
    FIRES,
    GEE_PROJECT,
    GRID_CRS,
    PROCESSED_DIR,
    S2_CLOUD_SCORE,
    S2_SR,
)
from grid import grid_to_crs, load_grid
from utils import get_utm_epsg

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

NAMES = list(CLAY_S2_BANDS)            # Clay band names, in Clay's order
S2_BANDS = list(CLAY_S2_BANDS.values())

# Decision 003 rules
WINDOW_DAYS = 30           # recipe A: ±30 days around the target day
MAX_PAIR_GAP_DAYS = 30     # recipe A: pre and post dates within 30 days by day-of-year
MIN_CLEAR = 0.95           # recipe A: share of ring pixels clear
SEASON = ((6, 1), (10, 1))  # recipe B: 1 Jun – 30 Sep (end exclusive), decision 006

# Mask (decision 003, "Cloud and smoke mask")
SCL_BAD = [0, 1, 3, 8, 9, 10, 11]  # no data, saturated, cloud shadow, cloud medium/high, cirrus, snow
CS_BAND = "cs_cdf"
CS_MIN = 0.60
AOT_SCALE = 0.001
AOT_MAX = 0.30              # smoke: Sen2Cor aerosol optical thickness at 550 nm above this is masked

GROUP_SCALE_M = 20         # scale of the clear-fraction reductions (SCL's native 20 m)
QA_DIR = "results/clay_inputs"
OUT_DIR = PROCESSED_DIR / "clay_inputs"
TASK_LOG = DATA_ROOT / "raw" / "gee_tasks" / "s2_clay_tasks.jsonl"
FILE_DIM_PX = 20 * CLAY_CHIP_PX  # Earth Engine splits GeoTIFFs into 5,120 px parts on the chip lattice


# ---------------------------------------------------------------------------
# Frame and ring
# ---------------------------------------------------------------------------
def fire_epsg(fire_key: str, grid: gpd.GeoDataFrame | None = None) -> int:
    grid = load_grid(fire_key) if grid is None else grid
    return get_utm_epsg(grid.to_crs(4326))


def frame(fire_key: str) -> dict:
    """Export frame for a fire: CRS, 10 m transform, width, height (decision 003)."""
    grid = load_grid(fire_key)
    epsg = fire_epsg(fire_key, grid)
    minx, miny, maxx, maxy = grid_to_crs(grid, f"EPSG:{epsg}").total_bounds
    margin = CLAY_CHIP_PX * CLAY_GSD_M
    lattice = 2 * CLAY_GSD_M  # the 20 m Sentinel-2 granule lattice
    x0 = math.floor((minx - margin) / lattice) * lattice
    y1 = math.ceil((maxy + margin) / lattice) * lattice
    chip_m = CLAY_CHIP_PX * CLAY_GSD_M
    width = math.ceil((maxx + margin - x0) / chip_m) * CLAY_CHIP_PX
    height = math.ceil((y1 - (miny - margin)) / chip_m) * CLAY_CHIP_PX
    return {
        "fire": fire_key,
        "crs": f"EPSG:{epsg}",
        "transform": [CLAY_GSD_M, 0, x0, 0, -CLAY_GSD_M, y1],
        "width": width,
        "height": height,
        "bounds": [x0, y1 - height * CLAY_GSD_M, x0 + width * CLAY_GSD_M, y1],
    }


def frame_geometry(fr: dict) -> ee.Geometry:
    x0, y0, x1, y1 = fr["bounds"]
    return ee.Geometry.Rectangle([x0, y0, x1, y1], proj=fr["crs"], geodesic=False)


def ring_geometry(fire_key: str) -> ee.Geometry:
    """Union of the fire's grid tiles (the 2 km ring), planar in EPSG:5070."""
    ring = shapely.union_all(load_grid(fire_key).geometry.to_numpy())
    return ee.Geometry(mapping(ring), opt_proj=GRID_CRS, opt_geodesic=False)


# ---------------------------------------------------------------------------
# Collection and mask
# ---------------------------------------------------------------------------
def s2_collection(region: ee.Geometry, start: date, end: date) -> ee.ImageCollection:
    """S2 L2A harmonized scenes over the region, with Cloud Score+ bands linked."""
    s, e = start.isoformat(), end.isoformat()
    cs = ee.ImageCollection(S2_CLOUD_SCORE).filterDate(s, e).filterBounds(region)
    return (
        ee.ImageCollection(S2_SR)
        .filterDate(s, e)
        .filterBounds(region)
        .linkCollection(cs, [CS_BAND])
    )


def has_data(im: ee.Image) -> ee.Image:
    return im.select(S2_BANDS).mask().reduce(ee.Reducer.min()).gt(0)


def scl_ok(im: ee.Image) -> ee.Image:
    scl = im.select("SCL")
    return scl.remap(SCL_BAD, [0] * len(SCL_BAD), 1).eq(1)


def cs_ok(im: ee.Image) -> ee.Image:
    return im.select(CS_BAND).gte(CS_MIN)


def aot_ok(im: ee.Image) -> ee.Image:
    return im.select("AOT").multiply(AOT_SCALE).lte(AOT_MAX)


def clear(im: ee.Image) -> ee.Image:
    """Decision 003 clear pixel: data in all 10 bands, SCL not bad, Cloud Score+ cs_cdf ≥ CS_MIN, AOT ≤ AOT_MAX."""
    return has_data(im).And(scl_ok(im)).And(cs_ok(im).unmask(0)).And(aot_ok(im)).rename("clear")


def acquisition_dates(col: ee.ImageCollection) -> list[str]:
    """Distinct UTC acquisition dates (YYYY-MM-DD) in a collection."""
    ids = col.aggregate_array("system:index").getInfo()
    return sorted({f"{i[:4]}-{i[4:6]}-{i[6:8]}" for i in ids})


def date_mosaic(col: ee.ImageCollection, day: str) -> ee.Image:
    d = ee.Date(day)
    return col.filterDate(d, d.advance(1, "day")).mosaic()


# ---------------------------------------------------------------------------
# Mask report and inventory
# ---------------------------------------------------------------------------
def date_stats(col: ee.ImageCollection, days: list[str], ring: ee.Geometry, fr: dict, scale: int,
               extra: bool = False) -> pd.DataFrame:
    """
    Per acquisition date: share of ring pixels with data / clear (and, with
    ``extra``, SCL-clear, CS+-clear and AOT percentiles over SCL-clear pixels).
    One reduceRegion over a stack with one band per date and statistic: Earth
    Engine refuses many parallel aggregations ("Too many concurrent aggregations").
    """
    stack, aot = [], []
    for i, day in enumerate(days):
        im = date_mosaic(col, day)
        data = has_data(im).unmask(0)
        bands = [data.rename(f"data_{i}"), clear(im).unmask(0).rename(f"clear_{i}")]
        if extra:
            bands += [data.And(scl_ok(im)).unmask(0).rename(f"scl_clear_{i}"),
                      data.And(cs_ok(im).unmask(0)).rename(f"cs_clear_{i}"),
                      data.And(scl_ok(im)).And(cs_ok(im).unmask(0)).unmask(0).rename(f"cloud_clear_{i}")]
            # AOT (×0.001) over SCL-clear pixels, a smoke indicator
            aot.append(im.select("AOT").multiply(0.001).updateMask(data.And(scl_ok(im))).rename(f"aot_{i}"))
        stack += bands
    means = ee.Image.cat(stack).reduceRegion(
        ee.Reducer.mean(), ring, crs=fr["crs"], scale=scale, maxPixels=1e10, tileScale=8,
    ).getInfo()
    pct = {}
    if extra:
        pct = ee.Image.cat(aot).reduceRegion(
            ee.Reducer.percentile([50, 90]), ring, crs=fr["crs"], scale=max(scale, 60), maxPixels=1e10, tileScale=8,
        ).getInfo()
    rows = []
    for i, day in enumerate(days):
        r = {"date": day, "data": means.get(f"data_{i}"), "clear": means.get(f"clear_{i}")}
        if extra:
            r.update({"scl_clear": means.get(f"scl_clear_{i}"), "cs_clear": means.get(f"cs_clear_{i}"),
                      "cloud_clear": means.get(f"cloud_clear_{i}"),
                      "aot_p50": pct.get(f"aot_{i}_p50"), "aot_p90": pct.get(f"aot_{i}_p90")})
        rows.append(r)
    return pd.DataFrame(rows).sort_values("date")


def mask_report(fire_key: str, year: int, scale: int = 60) -> pd.DataFrame:
    """Every date in Jun 1 – Sep 30: which mask removes what, and AOT over SCL-clear pixels."""
    fr = frame(fire_key)
    ring = ring_geometry(fire_key)
    (m0, d0), (m1, d1) = SEASON
    col = s2_collection(ring, date(year, m0, d0), date(year, m1, d1))
    days = acquisition_dates(col)
    df = date_stats(col, days, ring, fr, scale, extra=True)
    df.insert(0, "year", year)
    df.insert(0, "fire", fire_key)
    os.makedirs(QA_DIR, exist_ok=True)
    df.to_csv(f"{QA_DIR}/mask_{fire_key}_{year}.csv", index=False)

    obs = df["data"].sum()
    print(f"\nMask report, {fire_key} {year}: {len(df)} dates, {scale} m sample over the ring")
    print(f"  observations with data (ring-pixel-dates / ring pixels): {obs:.2f}")
    print(f"  SCL-clear {df['scl_clear'].sum():.2f}, CS+-clear {df['cs_clear'].sum():.2f}, "
          f"SCL and CS+ {df['cloud_clear'].sum():.2f}, clear (with AOT) {df['clear'].sum():.2f}")
    print(f"  removed by Cloud Score+ beyond SCL: {1 - df['cloud_clear'].sum() / df['scl_clear'].sum():.1%} of SCL-clear")
    print(f"  removed by the smoke rule (AOT > {AOT_MAX}): {1 - df['clear'].sum() / df['cloud_clear'].sum():.1%} "
          f"of cloud-clear observations")
    print(df.round(3).to_string(index=False))
    return df


def candidate_dates(fire_key: str, year: int) -> tuple[date, date]:
    m, d = CLAY_TARGET_DATE[fire_key]
    target = date(year, m, d)
    return target - timedelta(days=WINDOW_DAYS), target + timedelta(days=WINDOW_DAYS + 1)  # end exclusive


def inventory(fires: list[str], scale: int = GROUP_SCALE_M) -> pd.DataFrame:
    """Clear fraction over the ring for every date within ±30 days of the target, per primary fire-year."""
    rows = []
    for fire_key in fires:
        fr = frame(fire_key)
        ring = ring_geometry(fire_key)
        m, d = CLAY_TARGET_DATE[fire_key]
        for role, year in zip(("pre", "post"), FIRE_YEAR_CONFIG[fire_key]["primary"]):
            start, end = candidate_dates(fire_key, year)
            col = s2_collection(ring, start, end)
            days = acquisition_dates(col)
            logger.info(f"{fire_key} {year} ({role}): {len(days)} dates {start} – {end - timedelta(days=1)}")
            df = date_stats(col, days, ring, fr, scale)
            df["fire"], df["year"], df["role"] = fire_key, year, role
            df["offset_days"] = [(date.fromisoformat(x) - date(year, m, d)).days for x in df["date"]]
            rows.append(df)
    inv = pd.concat(rows, ignore_index=True)[["fire", "year", "role", "date", "offset_days", "data", "clear"]]
    os.makedirs(QA_DIR, exist_ok=True)
    inv.to_csv(f"{QA_DIR}/inventory_dates.csv", index=False)
    return inv


def best_pairs(inv: pd.DataFrame) -> pd.DataFrame:
    """Decision 003: per fire, the best recipe-A pair and whether it qualifies."""
    out = []
    for fire_key, g in inv.groupby("fire", sort=False):
        pre, post = g[g["role"] == "pre"], g[g["role"] == "post"]
        pairs = []
        for _, a in pre.iterrows():
            for _, b in post.iterrows():
                gap = abs(a["offset_days"] - b["offset_days"])
                ok = a["clear"] >= MIN_CLEAR and b["clear"] >= MIN_CLEAR and gap <= MAX_PAIR_GAP_DAYS
                pairs.append({
                    "fire": fire_key, "pre_date": a["date"], "post_date": b["date"],
                    "pre_clear": a["clear"], "post_clear": b["clear"], "gap_days": gap,
                    "min_clear": min(a["clear"], b["clear"]), "qualifies": ok,
                    "_closeness": abs(a["offset_days"]) + abs(b["offset_days"]),
                })
        p = pd.DataFrame(pairs)
        # Qualifying pairs first; then highest lower clear fraction, smaller gap, closer to target.
        # Pairs with gap > 30 days are ranked after those within 30 days.
        p["_in_gap"] = p["gap_days"] <= MAX_PAIR_GAP_DAYS
        p = p.sort_values(["qualifies", "_in_gap", "min_clear", "gap_days", "_closeness"],
                          ascending=[False, False, False, True, True])
        out.append(p.iloc[0].drop(["_closeness", "_in_gap"]))
    return pd.DataFrame(out).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------
def spectral(im: ee.Image) -> ee.Image:
    """10 Clay bands, renamed; valid pixels clamped to ≥ 1 so 0 stays nodata."""
    return im.select(S2_BANDS, NAMES).max(1)


def recipe_a_image(fire_key: str, day: str) -> ee.Image:
    fr = frame(fire_key)
    d = date.fromisoformat(day)
    col = s2_collection(frame_geometry(fr), d, d + timedelta(days=1))
    im = col.mosaic()
    return spectral(im).addBands(clear(im)).unmask(0).toUint16()


def recipe_b_image(fire_key: str, year: int) -> ee.Image:
    fr = frame(fire_key)
    (m0, d0), (m1, d1) = SEASON
    col = s2_collection(frame_geometry(fr), date(year, m0, d0), date(year, m1, d1))
    # One observation per acquisition date: neighbouring MGRS granules overlap, and
    # taking granules one by one would count the overlap twice in the median and n_obs.
    days = ee.ImageCollection([date_mosaic(col, d) for d in acquisition_dates(col)])
    masked = days.map(lambda im: spectral(im).updateMask(clear(im)))
    n_obs = masked.select(NAMES[0]).count().rename("n_obs")
    return masked.median().addBands(n_obs).unmask(0).toUint16()


def task_name(fire_key: str, year: int, recipe: str) -> str:
    return f"{fire_key}_{year}_{recipe}"


def export(fire_key: str, year: int, recipe: str, dates: list[str], meta: dict, dry_run: bool) -> None:
    fr = frame(fire_key)
    name = task_name(fire_key, year, recipe)
    image = recipe_a_image(fire_key, dates[0]) if recipe == "A" else recipe_b_image(fire_key, year)
    prefix = f"{CLAY_BUCKET_PREFIX}/{name}/{name}"
    record = {
        "task": name, "fire": fire_key, "year": year, "recipe": recipe, "dates": dates,
        "crs": fr["crs"], "transform": fr["transform"], "width": fr["width"], "height": fr["height"],
        "bounds": fr["bounds"], "prefix": f"gs://{CLAY_BUCKET}/{prefix}", **meta,
    }
    if dry_run:
        logger.info(f"[dry run] {json.dumps(record)}")
        return
    task = ee.batch.Export.image.toCloudStorage(
        image=image,
        description=name,
        bucket=CLAY_BUCKET,
        fileNamePrefix=prefix,
        crs=fr["crs"],
        crsTransform=fr["transform"],
        dimensions=f"{fr['width']}x{fr['height']}",
        maxPixels=1e10,
        shardSize=CLAY_CHIP_PX,
        fileDimensions=FILE_DIM_PX,
        fileFormat="GeoTIFF",
        formatOptions={"cloudOptimized": True, "noData": 0},
    )
    task.start()
    record.update({"task_id": task.id, "launched": datetime.now(timezone.utc).isoformat()})
    TASK_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(TASK_LOG, "a") as f:
        f.write(json.dumps(record) + "\n")
    logger.info(f"launched {name} ({task.id})")


def task_records() -> dict[str, dict]:
    """Latest launch record per task name."""
    if not TASK_LOG.exists():
        return {}
    recs = {}
    for line in TASK_LOG.read_text().splitlines():
        r = json.loads(line)
        recs[r["task"]] = r
    return recs


def status() -> None:
    recs = task_records()
    states = {t["id"]: t for t in ee.data.getTaskList() if t.get("id")}
    for name, r in recs.items():
        t = states.get(r.get("task_id"), {})
        print(f"{name:28s} {t.get('state', '?'):10s} {t.get('error_message', '')}")


def manifest() -> pd.DataFrame:
    """Bucket listing + launch records → manifest.csv (local and in the bucket)."""
    rows = []
    for name, r in task_records().items():
        ls = subprocess.run(["gcloud", "storage", "ls", "-l", f"{r['prefix']}*"],
                            capture_output=True, text=True)
        files = [ln.split() for ln in ls.stdout.splitlines() if ln.strip().endswith(".tif")]
        rows.append({
            "fire": r["fire"], "year": r["year"], "recipe": r["recipe"], "dates": ";".join(r["dates"]),
            "paths": ";".join(f[-1] for f in files), "n_files": len(files),
            "size_mb": round(sum(int(f[0]) for f in files) / 1e6, 1),
            "crs": r["crs"], "transform": json.dumps(r["transform"]), "width": r["width"], "height": r["height"],
            "bounds": json.dumps(r["bounds"]), "clear_frac_ring": r.get("clear_frac_ring"),
            "mean_n_obs_ring": r.get("mean_n_obs_ring"),
        })
    df = pd.DataFrame(rows).sort_values(["fire", "year", "recipe"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / "manifest.csv"
    df.to_csv(path, index=False)
    subprocess.run(["gcloud", "storage", "cp", str(path), f"gs://{CLAY_BUCKET}/{CLAY_BUCKET_PREFIX}/manifest.csv"],
                   check=True)
    print(df.to_string(index=False))
    return df


def ring_summary(fire_key: str, image: ee.Image, band: str) -> float:
    """Mean of one QA band over the ring (clear fraction for A, n_obs for B)."""
    fr = frame(fire_key)
    v = image.select(band).reduceRegion(ee.Reducer.mean(), ring_geometry(fire_key), crs=fr["crs"],
                                        scale=GROUP_SCALE_M, maxPixels=1e10, tileScale=4)
    return v.get(band).getInfo()


def quicklook(rec: dict, out_dir: str = f"{QA_DIR}/quicklooks") -> str:
    """RGB thumbnail of an exported image (rendered by Earth Engine; nothing read from the bucket)."""
    fire_key, year, recipe = rec["fire"], rec["year"], rec["recipe"]
    image = recipe_a_image(fire_key, rec["dates"][0]) if recipe == "A" else recipe_b_image(fire_key, year)
    fr = frame(fire_key)
    rgb = image.select(["red", "green", "blue"]).visualize(min=0, max=2500, gamma=1.3)
    outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(ring_geometry(fire_key))]), 1, 3)
    vis = rgb.blend(outline.visualize(palette=["ffff00"]))
    url = vis.getThumbURL({"region": frame_geometry(fr), "dimensions": 1400, "crs": fr["crs"], "format": "png"})
    os.makedirs(out_dir, exist_ok=True)
    path = f"{out_dir}/{task_name(fire_key, year, recipe)}.png"
    urllib.request.urlretrieve(url, path)
    return path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser(description="Sentinel-2 imagery for Clay (decision 003).")
    p.add_argument("--fire", choices=[*FIRES, "all"], default="all")
    p.add_argument("--years", type=int, nargs="+", default=None)
    p.add_argument("--recipe", nargs="+", choices=["A", "B"], default=["B"])
    p.add_argument("--frames", action="store_true", help="Print the export frame per fire.")
    p.add_argument("--mask-report", action="store_true", help="Per-date mask shares and AOT, Jun–Sep.")
    p.add_argument("--inventory", action="store_true", help="Clear-date inventory + recipe A pairs.")
    p.add_argument("--export", action="store_true", help="Launch exports (A uses the inventory's pairs).")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--status", action="store_true")
    p.add_argument("--manifest", action="store_true")
    p.add_argument("--quicklooks", action="store_true")
    args = p.parse_args()

    fires = list(FIRES) if args.fire == "all" else [args.fire]
    if args.frames:
        for f in fires:
            fr = frame(f)
            print(f"{f:18s} {fr['crs']} {fr['width']}x{fr['height']} px  origin ({fr['transform'][2]}, "
                  f"{fr['transform'][5]})  {fr['width'] * fr['height'] * 11 * 2 / 1e9:.2f} GB uint16")
        return

    ee.Initialize(project=GEE_PROJECT)

    if args.status:
        status()
    elif args.manifest:
        manifest()
    elif args.quicklooks:
        for name, r in task_records().items():
            if r["fire"] in fires:
                logger.info(f"quick-look {name}: {quicklook(r)}")
    elif args.mask_report:
        for f in fires:
            for y in args.years or FIRE_YEAR_CONFIG[f]["primary"]:
                mask_report(f, y)
    elif args.inventory:
        inv = inventory(fires)
        pairs = best_pairs(inv)
        pairs.to_csv(f"{QA_DIR}/inventory_pairs.csv", index=False)
        for (fire, year), g in inv.groupby(["fire", "year"], sort=False):
            b = g.sort_values("clear", ascending=False).iloc[0]
            print(f"{fire:18s} {year}: {len(g):2d} dates, best {b['date']} ({b['offset_days']:+d} d) "
                  f"clear {b['clear']:.1%}")
        print(pairs.round(3).to_string(index=False))
        all_a = bool(pairs["qualifies"].all()) and len(pairs) == len(FIRES)
        print(f"\nRecipe A qualifies at all 5 fires: {all_a} → use recipe {'A' if all_a else 'B'}")
    elif args.export:
        pairs_path = f"{QA_DIR}/inventory_pairs.csv"
        pairs = pd.read_csv(pairs_path).set_index("fire") if os.path.exists(pairs_path) else None
        for f in fires:
            pre, post = FIRE_YEAR_CONFIG[f]["primary"]
            for year in args.years or [pre, post]:
                for recipe in args.recipe:
                    if recipe == "A":
                        if pairs is None or f not in pairs.index:
                            raise SystemExit(f"No recipe A pair for {f}: run --inventory first")
                        day = pairs.loc[f, "pre_date" if year == pre else "post_date"]
                        image = recipe_a_image(f, day)
                        meta = {"clear_frac_ring": ring_summary(f, image, "clear")}
                        export(f, year, "A", [day], meta, args.dry_run)
                    else:
                        image = recipe_b_image(f, year)
                        (m0, d0), (m1, d1) = SEASON
                        days = acquisition_dates(s2_collection(frame_geometry(frame(f)), date(year, m0, d0),
                                                               date(year, m1, d1)))
                        meta = {"mean_n_obs_ring": ring_summary(f, image, "n_obs"), "n_dates": len(days)}
                        export(f, year, "B", [days[0], days[-1]], meta, args.dry_run)


if __name__ == "__main__":
    main()
