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
  Epre/Epost  event-timed Camp pair (decision 016, #45): the clearest date (ties →
            nearer the event) in 1 Oct – 7 Nov 2018 and in 26 Nov – 31 Dec 2018,
            built like recipe A; a sensitivity product, chosen by --event-inventory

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
    python src/data/export_s2_clay.py --inventory --fire held_out    # held-out fires (014) → inventory_*_held_out.csv
    python src/data/export_s2_clay.py --export --fire held_out --recipe A   # only where A qualifies
    python src/data/export_s2_clay.py --inventory --fire stress      # stress-test fires (019) → inventory_*_stress.csv
    python src/data/export_s2_clay.py --export --fire stress --recipe A     # only where A qualifies
    python src/data/export_s2_clay.py --event-inventory              # decision 016 dates (Camp)
    python src/data/export_s2_clay.py --export --fire camp_fire --recipe Epre Epost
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
    CLAY_EVENT_WINDOWS,
    CLAY_EVENT_YEAR,
    CLAY_GSD_M,
    CLAY_S2_BANDS,
    CLAY_TARGET_DATE,
    DATA_ROOT,
    FIRE_YEAR_CONFIG,
    ALL_FIRES,
    FIRES,
    GEE_PROJECT,
    FIRE_GROUPS,
    GRID_CRS,
    PROCESSED_DIR,
    S2_CLOUD_SCORE,
    S2_SR,
    fire_group,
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
QUICKLOOK_PX = 1400
FILE_DIM_PX = 20 * CLAY_CHIP_PX  # Earth Engine splits GeoTIFFs into 5,120 px parts on the chip lattice

# Decision 016 (event-timed Camp pair)
EVENT_TIE_DECIMALS = 3      # clear fractions equal at 0.1% are a tie → the date nearer the event
EVENT_STOP_CLEAR = 0.80     # stop and ask if the chosen date's ring clear fraction is below this
EVENT_STOP_GAP = 0.05       # ... or if clean burned tiles are this much less clear than clean controls
EVENT_DATES = f"{QA_DIR}/event_dates.csv"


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


def group_geometries(fire_key: str) -> dict[str, ee.Geometry]:
    """Clean burned (frac_in_perimeter == 1) and clean control (outside, ≥ 480 m) tiles, as in 003's mask check."""
    g = load_grid(fire_key)
    sel = {"burned": g["frac_in_perimeter"] == 1,
           "control": (g["frac_in_perimeter"] == 0) & (g["dist_to_perimeter_m"] >= 480)}
    return {k: ee.Geometry(mapping(shapely.union_all(g.loc[m].geometry.to_numpy())), opt_proj=GRID_CRS,
                           opt_geodesic=False) for k, m in sel.items()}


def event_date_stats(fire_key: str, recipe: str, scale: int = GROUP_SCALE_M) -> pd.DataFrame:
    """
    Decision 016 inventory for one window: per acquisition date, the ring clear fraction
    (the rule), data share, clear fraction on clean burned tiles and clean controls,
    SCL 2 (dark area / terrain shadow), 3 (cloud shadow) and 11 (snow) shares of the
    ring, AOT p90 over SCL-clear ring pixels, mean solar zenith and the orbit(s).
    One stacked reduceRegion per region (gotcha: concurrent aggregations).
    """
    fr = frame(fire_key)
    ring = ring_geometry(fire_key)
    start, end = (date.fromisoformat(d) for d in CLAY_EVENT_WINDOWS[fire_key][recipe])
    col = s2_collection(ring, start, end + timedelta(days=1))  # end exclusive
    days = acquisition_dates(col)
    logger.info(f"{fire_key} {recipe}: {len(days)} dates {start} – {end}")
    stack, aot = [], []
    for i, day in enumerate(days):
        im = date_mosaic(col, day)
        data = has_data(im).unmask(0)
        scl = im.select("SCL")
        stack += [data.rename(f"data_{i}"), clear(im).unmask(0).rename(f"clear_{i}"),
                  scl.eq(2).unmask(0).rename(f"scl2_{i}"), scl.eq(3).unmask(0).rename(f"scl3_{i}"),
                  scl.eq(11).unmask(0).rename(f"scl11_{i}")]
        aot.append(im.select("AOT").multiply(AOT_SCALE).updateMask(data.And(scl_ok(im))).rename(f"aot_{i}"))
    img = ee.Image.cat(stack)
    kw = dict(crs=fr["crs"], scale=scale, maxPixels=1e10, tileScale=8)
    ring_means = img.reduceRegion(ee.Reducer.mean(), ring, **kw).getInfo()
    clear_img = img.select([f"clear_{i}" for i in range(len(days))])
    groups = {k: clear_img.reduceRegion(ee.Reducer.mean(), geom, **kw).getInfo()
              for k, geom in group_geometries(fire_key).items()}
    pct = ee.Image.cat(aot).reduceRegion(ee.Reducer.percentile([90]), ring, crs=fr["crs"], scale=60,
                                         maxPixels=1e10, tileScale=8).getInfo()
    props = {k: col.aggregate_array(k).getInfo()
             for k in ("system:index", "MEAN_SOLAR_ZENITH_ANGLE", "SENSING_ORBIT_NUMBER", "SPACECRAFT_NAME")}
    meta = pd.DataFrame(props)
    meta["date"] = [f"{i[:4]}-{i[4:6]}-{i[6:8]}" for i in meta["system:index"]]
    rows = []
    for i, day in enumerate(days):
        m = meta[meta["date"] == day]
        rows.append({
            "fire": fire_key, "recipe": recipe, "date": day,
            "data": ring_means[f"data_{i}"], "clear": ring_means[f"clear_{i}"],
            "clear_burned": groups["burned"][f"clear_{i}"], "clear_control": groups["control"][f"clear_{i}"],
            "scl2_dark": ring_means[f"scl2_{i}"], "scl3_shadow": ring_means[f"scl3_{i}"],
            "scl11_snow": ring_means[f"scl11_{i}"], "aot_p90": pct.get(f"aot_{i}"),
            "sun_zenith": float(m["MEAN_SOLAR_ZENITH_ANGLE"].mean()), "granules": len(m),
            "orbits": ";".join(str(o) for o in sorted(set(m["SENSING_ORBIT_NUMBER"]))),
            "spacecraft": ";".join(sorted(set(m["SPACECRAFT_NAME"]))),
        })
    return pd.DataFrame(rows)


def event_choice(inv: pd.DataFrame) -> pd.DataFrame:
    """
    Decision 016: per window, the highest ring clear fraction; a tie (equal at 0.1%) goes
    to the date nearer the event (latest pre, earliest post). Flags the stop-and-ask checks.
    """
    out = []
    for recipe, g in inv.groupby("recipe", sort=False):
        g = g.assign(_clear=g["clear"].round(EVENT_TIE_DECIMALS))
        g = g.sort_values(["_clear", "date"], ascending=[False, recipe == "Epost"])
        best = g.iloc[0].drop("_clear").copy()
        best["burned_minus_control"] = best["clear_burned"] - best["clear_control"]
        best["below_95"] = best["clear"] < 0.95
        best["stop_low_clear"] = best["clear"] < EVENT_STOP_CLEAR
        best["stop_mask_gap"] = best["burned_minus_control"] < -EVENT_STOP_GAP
        out.append(best)
    return pd.DataFrame(out).reset_index(drop=True)


def candidate_dates(fire_key: str, year: int) -> tuple[date, date]:
    m, d = CLAY_TARGET_DATE[fire_key]
    target = date(year, m, d)
    return target - timedelta(days=WINDOW_DAYS), target + timedelta(days=WINDOW_DAYS + 1)  # end exclusive


def inventory_paths(fires: list[str]) -> tuple[str, str]:
    """
    (dates, pairs) inventory CSVs. The held-out fires (decision 014) and the stress-test
    fires (019) get their own files (`_held_out`, `_stress`), so their runs never overwrite
    the five fires' inventory; mixing groups in one run is refused.
    """
    groups = {fire_group(f) for f in fires}
    if len(groups) > 1:
        raise SystemExit(f"Run the inventory for one group at a time (five, held_out, stress); got {sorted(groups)}")
    group = groups.pop()
    suffix = "" if group == "five" else f"_{group}"
    return f"{QA_DIR}/inventory_dates{suffix}.csv", f"{QA_DIR}/inventory_pairs{suffix}.csv"


def inventory(fires: list[str], scale: int = GROUP_SCALE_M) -> pd.DataFrame:
    """Clear fraction over the ring for every date within ±30 days of the target, per primary fire-year."""
    inventory_paths(fires)  # refuse a mixed-group run before any Earth Engine work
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
    inv.to_csv(inventory_paths(fires)[0], index=False)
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
    image = recipe_b_image(fire_key, year) if recipe == "B" else recipe_a_image(fire_key, dates[0])  # A, Epre, Epost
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
        files = [(size, path) for size, path in bucket_files(r)]
        rows.append({
            "fire": r["fire"], "year": r["year"], "recipe": r["recipe"], "dates": ";".join(r["dates"]),
            "paths": ";".join(p for _, p in files), "n_files": len(files),
            "size_mb": round(sum(size for size, _ in files) / 1e6, 1),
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


def bucket_files(rec: dict) -> list[tuple[int, str]]:
    """(size in bytes, gs:// path) of an export's GeoTIFF parts."""
    ls = subprocess.run(["gcloud", "storage", "ls", "-l", f"{rec['prefix']}*"], capture_output=True, text=True)
    return [(int(f[0]), f[-1]) for f in (ln.split() for ln in ls.stdout.splitlines()) if f and f[-1].endswith(".tif")]


def open_parts(rec: dict) -> list:
    """Open the exported parts over HTTPS with the gcloud user token (only headers and the overviews read are fetched)."""
    import rasterio

    token = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True,
                           check=True).stdout.strip()
    os.environ["GDAL_HTTP_HEADERS"] = f"Authorization: Bearer {token}"
    os.environ["GDAL_DISABLE_READDIR_ON_OPEN"] = "EMPTY_DIR"
    urls = [p.replace("gs://", "/vsicurl/https://storage.googleapis.com/") for _, p in bucket_files(rec)]
    return [rasterio.open(u) for u in urls]


def quicklook(rec: dict, out_dir: str = f"{QA_DIR}/quicklooks") -> str:
    """
    RGB quick-look read from the exported COGs' overviews (a few MB from the bucket,
    never the full image), with the ring outlined. Also checks the files' CRS,
    pixel size and combined extent against the frame.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from rasterio.merge import merge

    fr = frame(rec["fire"])
    parts = open_parts(rec)
    if not parts:
        raise RuntimeError(f"no files under {rec['prefix']}")
    for ds in parts:
        assert ds.crs.to_string() == fr["crs"], (ds.crs, fr["crs"])
        assert (ds.transform.a, ds.transform.e) == (CLAY_GSD_M, -CLAY_GSD_M), ds.transform
        assert ds.count == len(NAMES) + 1 and ds.dtypes[0] == "uint16", (ds.count, ds.dtypes)
    left = min(d.bounds.left for d in parts); top = max(d.bounds.top for d in parts)
    right = max(d.bounds.right for d in parts); bottom = min(d.bounds.bottom for d in parts)
    assert [left, bottom, right, top] == fr["bounds"], ([left, bottom, right, top], fr["bounds"])

    scale = max(fr["width"] * CLAY_GSD_M / QUICKLOOK_PX, 2 * CLAY_GSD_M)
    red, green, blue = (NAMES.index(b) + 1 for b in ("red", "green", "blue"))
    arr, tr = merge(parts, res=scale, indexes=[red, green, blue], nodata=0)
    rgb = np.clip(arr.transpose(1, 2, 0) / 2500, 0, 1) ** (1 / 1.3)

    ring = grid_to_crs(load_grid(rec["fire"]), fr["crs"]).geometry.union_all()
    x0, y0, x1, y1 = fr["bounds"]
    fig, ax = plt.subplots(figsize=(10, 10 * fr["height"] / fr["width"]))
    ax.imshow(rgb, extent=(x0, x1, y0, y1))
    gpd.GeoSeries([ring.boundary], crs=fr["crs"]).plot(ax=ax, color="yellow", linewidth=0.8)
    ax.set_title(f"{rec['fire']} {rec['year']} recipe {rec['recipe']} ({' – '.join(rec['dates'])})", fontsize=10)
    ax.set_axis_off()
    os.makedirs(out_dir, exist_ok=True)
    path = f"{out_dir}/{task_name(rec['fire'], rec['year'], rec['recipe'])}.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    for ds in parts:
        ds.close()
    return path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser(description="Sentinel-2 imagery for Clay (decision 003).")
    p.add_argument("--fire", choices=[*ALL_FIRES, "all", *FIRE_GROUPS], default="all",
                   help="One fire, 'all' (the five), 'held_out' (the held-out fires, 014) or 'stress' (019).")
    p.add_argument("--years", type=int, nargs="+", default=None)
    p.add_argument("--recipe", nargs="+", choices=["A", "B", "Epre", "Epost"], default=["B"])
    p.add_argument("--frames", action="store_true", help="Print the export frame per fire.")
    p.add_argument("--mask-report", action="store_true", help="Per-date mask shares and AOT, Jun–Sep.")
    p.add_argument("--inventory", action="store_true", help="Clear-date inventory + recipe A pairs.")
    p.add_argument("--event-inventory", action="store_true",
                   help="Decision 016: every date in the event windows + the chosen pre/post dates (Camp).")
    p.add_argument("--export", action="store_true", help="Launch exports (A uses the inventory's pairs).")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--status", action="store_true")
    p.add_argument("--manifest", action="store_true")
    p.add_argument("--quicklooks", action="store_true")
    args = p.parse_args()

    fires = {"all": list(FIRES), **{g: list(d) for g, d in FIRE_GROUPS.items()}}.get(args.fire, [args.fire])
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
                try:
                    logger.info(f"quick-look {name}: {quicklook(r)}")
                except Exception as e:  # keep going; report the failure
                    logger.error(f"quick-look {name} failed: {e}")
    elif args.mask_report:
        for f in fires:
            for y in args.years or FIRE_YEAR_CONFIG[f]["primary"]:
                mask_report(f, y)
    elif args.inventory:
        inv = inventory(fires)
        pairs = best_pairs(inv)
        pairs.to_csv(inventory_paths(fires)[1], index=False)
        for (fire, year), g in inv.groupby(["fire", "year"], sort=False):
            b = g.sort_values("clear", ascending=False).iloc[0]
            print(f"{fire:18s} {year}: {len(g):2d} dates, best {b['date']} ({b['offset_days']:+d} d) "
                  f"clear {b['clear']:.1%}")
        print(pairs.round(3).to_string(index=False))
        if fire_group(fires[0]) != "five":
            # 014 / 019: each held-out or stress fire qualifies for A on its own or is out for Clay;
            # B is never substituted
            for r in pairs.itertuples():
                print(f"{r.fire:24s} recipe A qualifies: {r.qualifies} → "
                      f"{'Clay recipe A' if r.qualifies else 'Clay left out for this fire (014)'}")
        else:
            all_a = bool(pairs["qualifies"].all()) and len(pairs) == len(FIRES)
            print(f"\nRecipe A qualifies at all 5 fires: {all_a} → use recipe {'A' if all_a else 'B'}")
    elif args.event_inventory:
        pd.set_option("display.width", 250)
        for f in [f for f in fires if f in CLAY_EVENT_WINDOWS]:
            inv = pd.concat([event_date_stats(f, r) for r in CLAY_EVENT_WINDOWS[f]], ignore_index=True)
            os.makedirs(QA_DIR, exist_ok=True)
            inv.to_csv(f"{QA_DIR}/event_inventory_dates.csv", index=False)
            choice = event_choice(inv)
            choice.to_csv(EVENT_DATES, index=False)
            print(inv.round(4).to_string(index=False))
            print("\nChosen (decision 016):")
            print(choice.round(4).to_string(index=False))
            if (choice["stop_low_clear"] | choice["stop_mask_gap"]).any():
                print("\nSTOP: a decision 016 stop-and-ask check fired; discuss with the user before --export.")
    elif args.export and set(args.recipe) & {"Epre", "Epost"}:
        if not os.path.exists(EVENT_DATES):
            raise SystemExit("No event dates: run --event-inventory first")
        choice = pd.read_csv(EVENT_DATES).set_index("recipe")
        if (choice["stop_low_clear"] | choice["stop_mask_gap"]).any():
            raise SystemExit("A decision 016 stop-and-ask check fired (see event_dates.csv); not exporting")
        for f in [f for f in fires if f in CLAY_EVENT_WINDOWS]:
            for recipe in [r for r in args.recipe if r in ("Epre", "Epost")]:
                day = choice.loc[recipe, "date"]
                image = recipe_a_image(f, day)
                meta = {"clear_frac_ring": ring_summary(f, image, "clear")}
                export(f, CLAY_EVENT_YEAR[f], recipe, [day], meta, args.dry_run)
    elif args.export:
        if any(fire_group(f) != "five" for f in fires) and set(args.recipe) != {"A"}:
            raise SystemExit("Held-out (014) and stress (019) fires use recipe A only: pass --recipe A")
        pairs_path = inventory_paths(fires)[1]
        pairs = pd.read_csv(pairs_path).set_index("fire") if os.path.exists(pairs_path) else None
        for f in fires:
            if fire_group(f) != "five" and pairs is not None and f in pairs.index and not pairs.loc[f, "qualifies"]:
                logger.warning(f"{f}: recipe A does not qualify, so Clay is left out for this fire (014/019); "
                               "not exporting")
                continue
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
