"""
zonal_severity_a480.py — exact MTBS severity and extent labels on the canonical grid.

Every a480 tile is an exact 16 x 16 block of MTBS pixels (decision 001), so the
labels come from reshaping each raster into blocks: no resampling, no polygons.
Pixel rules are decision 007 (docs/decisions/007-mtbs-label-rules.md):

  - dNBR / RdNBR: -32768 is a fill value at every fire, declared or not. 0 is valid.
  - dnbr6 class 6 (non-processing: cloud, shadow, missing data) is excluded from
    dNBR / RdNBR statistics and from burned_frac. Class 0 counts as frac_c0.
  - burned_frac = pixels in classes 2-4 / (256 - class-6 pixels); NaN if all are class 6.

Output: data/interim/mtbs/{fire}_severity_a480.parquet, one row per grid tile.
The legacy data/interim/mtbs/{fire}_severity.parquet is not touched.

  fire_key, tile_id
  in_raster        tile's block lies wholly inside the raster footprint (else NaN labels)
  n_valid          dNBR pixels used (not fill, not class 6)
  n_valid_rdnbr    the same for RdNBR
  n_fill           dNBR fill pixels (-32768), e.g. water at Lake Almanor (Dixie)
  n_class6         dnbr6 class-6 pixels
  dnbr_mean, dnbr_median, rdnbr_mean, rdnbr_median
  frac_c0 ... frac_c6   share of the 256 pixels in each dnbr6 class (sums to 1)
  dnbr6_mode       most common class among 0-5, ties to the higher class
  burned_frac

Join to the grid (geometry, inside_perimeter, distances) on tile_id.

Usage (from the project root):
  python src/analysis/zonal_severity_a480.py                 # all fires
  python src/analysis/zonal_severity_a480.py --fire camp_fire --force
"""
import argparse
import logging
import os
import sys

import numpy as np
import pandas as pd
import rasterio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (  # noqa: E402
    DNBR6_BURNED_CLASSES,
    DNBR6_NON_PROCESSING,
    ALL_FIRES,
    FIRES,
    GRID_ORIGIN_M,
    GRID_PIXEL_M,
    GRID_TILE_SIZE_M,
    INTERIM_DIR,
    MTBS_FILL,
)
from grid import check_mtbs_alignment, load_grid, load_perimeter, mtbs_rasters  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

N = GRID_TILE_SIZE_M // GRID_PIXEL_M  # 16 pixels per tile side at 480 m (side(level) at another level)
N_PX = N * N                          # 256 pixels per tile at 480 m
N_CLASSES = 7                         # dnbr6 classes 0-6
COVERAGE_MIN = 0.9 * N_PX             # decision 001 coverage filter, for the summary only
PAD = -1                              # marks padding outside the raster footprint


def side(level: int = GRID_TILE_SIZE_M) -> int:
    """MTBS pixels per tile side: 16 at 480 m, 8 at 240 m."""
    if level % GRID_PIXEL_M:
        raise ValueError(f"level {level} is not a multiple of {GRID_PIXEL_M} m")
    return level // GRID_PIXEL_M


def out_path(fire_key: str, level: int = GRID_TILE_SIZE_M):
    return INTERIM_DIR / "mtbs" / f"{fire_key}_severity_a{level}.parquet"


# ---------------------------------------------------------------------------
# Raster → (n_tiles, 256) pixel blocks
# ---------------------------------------------------------------------------
def read_blocks(path, ix: np.ndarray, iy: np.ndarray, level: int = GRID_TILE_SIZE_M) -> tuple[np.ndarray, np.ndarray]:
    """
    Pixels of each tile (ix, iy) as an (n_tiles, 256) int32 array, by padding the
    raster onto the 480 m lattice and reshaping it into 16 x 16 blocks (``level``/30 per side at another level).

    Returns (blocks, in_raster). Padding pixels are PAD; in_raster is False
    for tiles whose block is not wholly inside the raster. PAD (-1) is also a valid
    dNBR value, so callers must mask with in_raster, never by comparing to PAD.
    """
    N = side(level)
    N_PX = N * N
    with rasterio.open(path) as src:
        a = src.read(1).astype(np.int32)
        t = src.transform

    # Lattice index of the tile holding the raster's top-left pixel, and pad widths
    # that put a tile corner at the padded array's origin.
    col_off = int(round((t.c - GRID_ORIGIN_M) / GRID_PIXEL_M))  # raster origin, in pixels from the lattice origin
    row_off = int(round((t.f - GRID_ORIGIN_M) / GRID_PIXEL_M))
    pad_left = col_off % N
    pad_top = (-row_off) % N
    ix0 = (col_off - pad_left) // N           # tile column of padded column 0
    iy_top = (row_off + pad_top) // N - 1     # tile row of padded row 0 (iy grows north)
    h, w = a.shape
    pad_bottom = (-(h + pad_top)) % N
    pad_right = (-(w + pad_left)) % N
    p = np.pad(a, ((pad_top, pad_bottom), (pad_left, pad_right)), constant_values=PAD)
    pad_mask = np.pad(np.zeros_like(a, bool), ((pad_top, pad_bottom), (pad_left, pad_right)), constant_values=True)

    nby, nbx = p.shape[0] // N, p.shape[1] // N
    blocks_all = p.reshape(nby, N, nbx, N).transpose(0, 2, 1, 3).reshape(nby, nbx, N_PX)
    padded_all = pad_mask.reshape(nby, N, nbx, N).transpose(0, 2, 1, 3).reshape(nby, nbx, N_PX).any(-1)

    bx = ix - ix0
    by = iy_top - iy
    inside = (bx >= 0) & (bx < nbx) & (by >= 0) & (by < nby)
    blocks = np.full((len(ix), N_PX), PAD, np.int32)
    blocks[inside] = blocks_all[by[inside], bx[inside]]
    in_raster = inside.copy()
    in_raster[inside] = ~padded_all[by[inside], bx[inside]]
    return blocks, in_raster


def footprint_sums(path, grid, in_raster: np.ndarray, level: int = GRID_TILE_SIZE_M) -> dict:
    """
    Independent totals for the block-sum check: paint every grid tile's window
    into a mask on the raw raster (plain slicing, no reshape) and sum under it.
    """
    N = side(level)
    with rasterio.open(path) as src:
        a = src.read(1).astype(np.int64)
        t = src.transform
    b = grid.geometry.bounds
    col0 = np.round((b.minx.to_numpy() - t.c) / GRID_PIXEL_M).astype(int)
    row0 = np.round((t.f - b.maxy.to_numpy()) / GRID_PIXEL_M).astype(int)
    mask = np.zeros(a.shape, bool)
    for c, r in zip(col0[in_raster], row0[in_raster]):
        mask[r:r + N, c:c + N] = True
    return {"values": a[mask], "raw": a, "col0": col0, "row0": row0}


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------
def tile_labels(fire_key: str, level: int = GRID_TILE_SIZE_M) -> pd.DataFrame:
    N_PX = side(level) ** 2
    grid = load_grid(fire_key, level)
    check_mtbs_alignment(grid, fire_key, level)  # asserts every tile is an exact 16 x 16 (8 x 8 at 240 m) block
    ix, iy = grid["ix"].to_numpy(), grid["iy"].to_numpy()
    paths = mtbs_rasters(fire_key)

    dnbr, in_raster = read_blocks(paths["dnbr"], ix, iy, level)
    rdnbr, in_r2 = read_blocks(paths["rdnbr"], ix, iy, level)
    cls, in_r3 = read_blocks(paths["dnbr6"], ix, iy, level)
    assert np.array_equal(in_raster, in_r2) and np.array_equal(in_raster, in_r3), \
        "dNBR, RdNBR and dnbr6 footprints differ"
    assert np.all((cls[in_raster] >= 0) & (cls[in_raster] < N_CLASSES)), "dnbr6 value outside 0-6"

    c6 = cls == DNBR6_NON_PROCESSING
    dnbr_ok = (dnbr != MTBS_FILL) & ~c6
    rdnbr_ok = (rdnbr != MTBS_FILL) & ~c6
    dnbr_ok &= in_raster[:, None]
    rdnbr_ok &= in_raster[:, None]

    def stats(values, ok):
        v = np.where(ok, values, np.nan).astype(np.float64)
        n = ok.sum(1)
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = np.nansum(v, 1) / n
        median = np.full(len(v), np.nan)
        has = n > 0
        median[has] = np.nanmedian(v[has], 1)
        return n, np.where(has, mean, np.nan), median

    n_valid, dnbr_mean, dnbr_median = stats(dnbr, dnbr_ok)
    n_valid_rdnbr, rdnbr_mean, rdnbr_median = stats(rdnbr, rdnbr_ok)

    counts = np.stack([(cls == k).sum(1) for k in range(N_CLASSES)], 1)  # (n_tiles, 7)
    n_class6 = counts[:, DNBR6_NON_PROCESSING]
    n_burned = counts[:, list(DNBR6_BURNED_CLASSES)].sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        burned_frac = n_burned / (N_PX - n_class6)
    burned_frac[n_class6 == N_PX] = np.nan

    # Mode over classes 0-5; reversing the class axis makes argmax break ties to the higher class.
    c05 = counts[:, :DNBR6_NON_PROCESSING]
    mode = (DNBR6_NON_PROCESSING - 1) - np.argmax(c05[:, ::-1], 1)
    mode = pd.array(mode, dtype="Int8")
    mode[c05.sum(1) == 0] = pd.NA

    df = pd.DataFrame({
        "fire_key": fire_key,
        "tile_id": grid["tile_id"].to_numpy(),
        "in_raster": in_raster,
        "n_valid": n_valid.astype(np.int32),
        "n_valid_rdnbr": n_valid_rdnbr.astype(np.int32),
        "n_fill": ((dnbr == MTBS_FILL) & in_raster[:, None]).sum(1).astype(np.int32),
        "n_class6": n_class6.astype(np.int32),
        "dnbr_mean": dnbr_mean,
        "dnbr_median": dnbr_median,
        "rdnbr_mean": rdnbr_mean,
        "rdnbr_median": rdnbr_median,
        **{f"frac_c{k}": counts[:, k] / N_PX for k in range(N_CLASSES)},
        "dnbr6_mode": mode,
        "burned_frac": burned_frac,
    })
    label_cols = [c for c in df.columns if c.startswith(("dnbr", "rdnbr", "frac_", "burned"))]
    df.loc[~in_raster, label_cols] = np.nan
    df.loc[~in_raster, ["n_valid", "n_valid_rdnbr", "n_fill", "n_class6"]] = 0

    check_block_sums(df, grid, paths, dnbr, rdnbr, cls, dnbr_ok, rdnbr_ok, level)
    return df


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def check_block_sums(df, grid, paths, dnbr, rdnbr, cls, dnbr_ok, rdnbr_ok, level: int = GRID_TILE_SIZE_M) -> None:
    """
    Block totals must equal raster totals inside the grid footprint, computed
    independently from the raw raster. Tiles do not overlap, so these are exact.
    """
    N = side(level)
    assert len(df) == len(grid) and df["tile_id"].is_unique, "not one row per grid tile"
    assert df["tile_id"].tolist() == grid["tile_id"].tolist()
    in_r = df["in_raster"].to_numpy()

    fp_d = footprint_sums(paths["dnbr"], grid, in_r, level)
    fp_r = footprint_sums(paths["rdnbr"], grid, in_r, level)
    fp_c = footprint_sums(paths["dnbr6"], grid, in_r, level)
    c6_px = fp_c["values"] == DNBR6_NON_PROCESSING

    ok_raw_d = (fp_d["values"] != MTBS_FILL) & ~c6_px
    ok_raw_r = (fp_r["values"] != MTBS_FILL) & ~c6_px
    assert dnbr_ok.sum() == ok_raw_d.sum(), "dNBR valid-pixel count differs"
    assert np.int64(dnbr[dnbr_ok].astype(np.int64).sum()) == fp_d["values"][ok_raw_d].sum(), "dNBR sum differs"
    assert rdnbr_ok.sum() == ok_raw_r.sum(), "RdNBR valid-pixel count differs"
    assert np.int64(rdnbr[rdnbr_ok].astype(np.int64).sum()) == fp_r["values"][ok_raw_r].sum(), "RdNBR sum differs"
    # Per tile: each block equals the raw raster sliced at that tile's own offsets
    # (totals alone would not catch blocks assigned to the wrong tile).
    for blocks, fp in ((dnbr, fp_d), (rdnbr, fp_r), (cls, fp_c)):
        for i in np.flatnonzero(in_r):
            r, c = fp["row0"][i], fp["col0"][i]
            assert np.array_equal(blocks[i], fp["raw"][r:r + N, c:c + N].ravel()), \
                f"block for {df['tile_id'].iat[i]} differs from the raster window"

    raw_counts = np.bincount(fp_c["values"], minlength=N_CLASSES)
    blk_counts = np.bincount(cls[in_r].ravel(), minlength=N_CLASSES)
    assert np.array_equal(raw_counts, blk_counts), f"dnbr6 class counts differ: {raw_counts} vs {blk_counts}"

    # Means reproduce the sums.
    v = df[in_r & (df["n_valid"] > 0)]
    assert np.isclose((v["dnbr_mean"] * v["n_valid"]).sum(), fp_d["values"][ok_raw_d].sum(), rtol=1e-9, atol=1e-3)
    fr = df.loc[in_r, [f"frac_c{k}" for k in range(N_CLASSES)]].sum(axis=1)
    assert np.allclose(fr, 1.0), "class fractions do not sum to 1"
    logger.info(
        f"  checks passed (per-tile windows, block sums): {ok_raw_d.sum():,} dNBR px, {ok_raw_r.sum():,} RdNBR px, "
        f"dnbr6 classes {raw_counts.tolist()}"
    )


def raster_margin_m(fire_key: str, path) -> float:
    """Smallest distance from the perimeter's bounds to the raster edge (how far MTBS reaches beyond the fire)."""
    with rasterio.open(path) as src:
        rb = src.bounds
    pb = load_perimeter(fire_key).total_bounds
    return float(min(pb[0] - rb.left, pb[1] - rb.bottom, rb.right - pb[2], rb.top - pb[3]))


def coverage_row(fire_key: str, df: pd.DataFrame, level: int = GRID_TILE_SIZE_M) -> dict:
    N_PX = side(level) ** 2
    g = load_grid(fire_key, level)[["tile_id", "inside_perimeter", "frac_in_perimeter", "dist_to_perimeter_m"]]
    m = df.merge(g, on="tile_id", validate="one_to_one")
    ins = m["inside_perimeter"]
    lab = m["in_raster"] & (m["n_valid"] > 0)
    low = m["n_valid"] < 0.9 * N_PX
    control = (m["frac_in_perimeter"] == 0) & (m["dist_to_perimeter_m"] >= GRID_TILE_SIZE_M)
    return {
        "fire": fire_key,
        "tiles": len(m),
        "labelled_in": int((lab & ins).sum()),
        "labelled_out": int((lab & ~ins).sum()),
        "not_in_raster": int((~m["in_raster"]).sum()),
        "low_cov_in": int((low & ins).sum()),
        "low_cov_out": int((low & ~ins).sum()),
        "all_class6": int((m["n_class6"] == N_PX).sum()),
        "burned_in": int((ins & (m["burned_frac"] >= 0.5)).sum()),
        "controls_burned_gt0": int((control & (m["burned_frac"] > 0)).sum()),
        "controls": int(control.sum()),
        "raster_margin_m": round(raster_margin_m(fire_key, mtbs_rasters(fire_key)["dnbr"])),
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="MTBS severity and extent labels on the a480 grid (decision 007).")
    parser.add_argument("--fire", choices=list(ALL_FIRES), default=None,
                        help="One fire, held-out and stress fires included (default: the five FIRES).")
    parser.add_argument("--force", action="store_true", help="Recompute even if the output exists.")
    parser.add_argument("--level", type=int, default=GRID_TILE_SIZE_M,
                        help="Grid level in m (default 480); 240 writes {fire}_severity_a240.parquet (#104).")
    args = parser.parse_args()
    lv = args.level

    rows = []
    for fire_key in [args.fire] if args.fire else list(FIRES):
        path = out_path(fire_key, lv)
        if path.exists() and not args.force:
            logger.info(f"[{fire_key}] exists → {path} (use --force to recompute)")
            df = pd.read_parquet(path)
        else:
            logger.info(f"[{fire_key}] computing labels")
            df = tile_labels(fire_key, lv)
            path.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(path, index=False)
            logger.info(f"  saved {len(df):,} tiles → {path}")
        rows.append(coverage_row(fire_key, df, lv))

    summary = pd.DataFrame(rows)
    print(f"\nCoverage summary (low_cov: n_valid < 0.9 x {side(lv) ** 2}; "
          "controls: frac_in_perimeter == 0 and dist >= 480 m)\n")
    cols = list(summary.columns)
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for row in summary.itertuples(index=False):
        print("| " + " | ".join(f"{v:,}" if isinstance(v, (int, np.integer)) else str(v) for v in row) + " |")


if __name__ == "__main__":
    main()
