"""
severity_a480.py — cosine distance vs MTBS severity on the canonical a480 grid (#29).

Replaces the legacy 500 m pipeline (cosine_distance.py → correlate.py → visualize.py)
for the poster. Rules are decision 009 (docs/decisions/009-severity-metric-rules.md):

  - Pair: each fire's primary year pair (FIRE_YEAR_CONFIG). --pair scores a fire-year
    pair (E−1→E0, E0→E+1; decision 002, #32) with the same rules, into its own --out-dir;
    the cross-pair comparison itself is fire_year_a480.py.
  - Products: alphaearth, tessera (v1.1, decision 008) and clay once #26 writes it.
    tessera_v1 (legacy model) is used only in the old-vs-new table. clay_b (Camp,
    Clay recipe B; decision 003) is a sensitivity product: scored against clay (A)
    on the shared tiles plus its own coverage, never a headline product. So is
    clay_event (Camp, event-timed pair 2018-11-06 → 2018-12-31; decision 016),
    whose files are named pre/post instead of by year (PAIR_KEYS).
  - Tiles: headline subset inside_perimeter (decision 001). A tile counts when every
    compared product has n_pixels >= 0.9 x expected in both years and the labels have
    n_valid >= 231 (decision 007; n_valid_rdnbr >= 231 as well for RdNBR targets).
  - Tile sets: "shared" (every headline product covers the tile; the headline) and
    "own" (each product on every tile it covers; a check on the shared set).
  - Targets: dnbr_mean (headline), rdnbr_mean, dnbr_median, rdnbr_median.
  - Uncertainty: 95% spatial block bootstrap on r, and on r(product) - r(alphaearth)
    with the same resampled blocks.
  - Classes: dnbr6_mode per tile; distance distributions per class and the AUC
    between neighbouring classes.

Outputs:
  data/interim/severity_a480/{fire}_primary.parquet   per-tile cosine distance, labels, coverage flags
                                                      (rebuilt every run; about a second for all fires)
  data/interim/severity_a480/{fire}_{pre}_{post}.parquet   the same for a fire-year pair (--pair)
  results/severity_a480/
    severity_r.csv        Pearson + Spearman with block-bootstrap CIs
    severity_delta_r.csv  r(product) - r(alphaearth), paired bootstrap CI
    sensitivity_r.csv     clay_b and clay_event vs clay (Camp), r and paired difference, when they exist
    class_summary.csv     distance by dnbr6_mode class
    class_auc.csv         AUC between neighbouring classes
    old_vs_new.csv / .md  500 m results → a480 (grid + reducer + labels, then model)
    figures/*.png
    cloud_check.csv / .md with --cloud-check only (#69): headline r on the headline set, minus Clay-cloudy
                          tiles (plain), and minus tiles within 2.56 km of them (neighbourhood)

Usage (from the project root):
  python src/analysis/severity_a480.py                        # every table and figure
  python src/analysis/severity_a480.py --fire camp_fire --no-figures
  python src/analysis/severity_a480.py --cloud-check          # only the Clay cloud check (#69)
  python src/analysis/severity_a480.py --pair e0_e_plus1 --out-dir results/severity_a480_e0_e_plus1
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (  # noqa: E402
    CLAY_CHIP_PX,
    CLAY_EVENT_PRODUCT,
    CLAY_EVENT_ROLE,
    CLAY_GSD_M,
    DATA_ROOT,
    DNBR6_CLASSES,
    FIRE_YEAR_CONFIG,
    EXPECTED_N_PIXELS,
    FIRES,
    GRID_COVERAGE_MIN,
    GRID_TILE_SIZE_M,
    INTERIM_DIR,
    PROCESSED_DIR,
)
from grid import block_tiles as level_block_tiles, coverage_ok, expected_n, label_min_valid, load_grid  # noqa: E402
from utils import PAIR_NAMES, fire_year_pairs  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Rules (decision 009)
# ---------------------------------------------------------------------------
HEADLINE_PRODUCTS = ["alphaearth", "tessera", "clay"]  # used when their files exist
COMPARISON_PRODUCT = "tessera_v1"                      # old-vs-new table only (decision 008)
# sensitivity product → headline product it is set against (decisions 003, 016)
SENSITIVITY_PRODUCTS = {"clay_b": "clay", CLAY_EVENT_PRODUCT: "clay"}
# Products whose pair is not the fire's primary years: file keys (pre, post) instead of years (decision 016)
PAIR_KEYS = {CLAY_EVENT_PRODUCT: tuple(CLAY_EVENT_ROLE.values())}
EXPECTED = EXPECTED_N_PIXELS   # n_pixels of a full tile per product (decision 001; src/constants.py)
COVERAGE = GRID_COVERAGE_MIN   # decision 001
LABEL_MIN_VALID = 0.9 * 256    # decision 007: 231 pixels
TARGETS = ["dnbr_mean", "rdnbr_mean", "dnbr_median", "rdnbr_median"]
HEADLINE_TARGET = "dnbr_mean"
SUBSETS = ["inside_perimeter", "touches_perimeter", "ring"]
HEADLINE_SUBSET = "inside_perimeter"
CLASS_NAMES = {0: "Unclassified", **DNBR6_CLASSES}
NEIGHBOUR_CLASSES = [(1, 2), (2, 3), (3, 4)]  # Unburned-Low | Low | Moderate | High
MIN_CLASS_N = 10                               # smallest class reported in AUC

TILE_DIR = INTERIM_DIR / "severity_a480"
OUT_DIR = Path("results/severity_a480")
LEVEL = GRID_TILE_SIZE_M  # grid level in m; use_level() switches it (decision 018, #104)


def use_level(level: int) -> None:
    """
    Point this module at another grid level: product and label files, coverage and label
    thresholds, block size and the per-tile cache. use_level(480) restores the defaults exactly.
    """
    global LEVEL, EXPECTED, LABEL_MIN_VALID, BLOCK_TILES, TILE_DIR
    LEVEL = level
    if level == GRID_TILE_SIZE_M:
        EXPECTED, LABEL_MIN_VALID, BLOCK_TILES = EXPECTED_N_PIXELS, 0.9 * 256, 12
        TILE_DIR = INTERIM_DIR / "severity_a480"
    else:
        EXPECTED = {p: expected_n(p, level) for p in EXPECTED_N_PIXELS}
        LABEL_MIN_VALID, BLOCK_TILES = label_min_valid(level), level_block_tiles(level)
        TILE_DIR = INTERIM_DIR / f"severity_a{level}"


def product_path(product: str, fire_key: str, year: int | str) -> Path:
    return PROCESSED_DIR / product / f"{fire_key}_{year}_a{LEVEL}.parquet"


def pair_keys(product: str, pre: int, post: int) -> tuple[int | str, int | str]:
    """File keys of a product's pre and post images: the primary years, or PAIR_KEYS (e.g. clay_event pre/post)."""
    return PAIR_KEYS.get(product, (pre, post))

def tile_path(fire_key: str, pair: tuple[int, int] | None = None) -> Path:
    """Per-tile table of a year pair: {fire}_primary.parquet for the primary pair, else {fire}_{pre}_{post}.parquet."""
    if pair is None or tuple(pair) == tuple(FIRE_YEAR_CONFIG[fire_key]["primary"]):
        return TILE_DIR / f"{fire_key}_primary.parquet"
    return TILE_DIR / f"{fire_key}_{pair[0]}_{pair[1]}.parquet"


def available(products: list[str], fire_key: str, pre: int, post: int) -> list[str]:
    """Products with both images of the pair. A PAIR_KEYS product (clay_event) belongs to the primary pair
    only: its pre/post files exist whatever pair is asked for, so it is never offered for a fire-year pair."""
    primary = (pre, post) == tuple(FIRE_YEAR_CONFIG[fire_key]["primary"])
    return [p for p in products if (primary or p not in PAIR_KEYS)
            and all(product_path(p, fire_key, k).exists() for k in pair_keys(p, pre, post))]


# ---------------------------------------------------------------------------
# Per-tile table: cosine distance per product, labels, coverage flags
# ---------------------------------------------------------------------------
def tile_cosine(product: str, fire_key: str, pre: int, post: int, tile_ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Cosine distance of the tile-mean embeddings (grid order) and min n_pixels over the two years."""
    out = []
    for year in pair_keys(product, pre, post):
        df = pd.read_parquet(product_path(product, fire_key, year), columns=["tile_id", "n_pixels", "embedding"])
        if not np.array_equal(df["tile_id"].to_numpy(), tile_ids):
            raise ValueError(f"{product} {fire_key} {year}: tiles differ from the grid file")
        out.append(df)
    a, b = out
    ok = a["embedding"].notna().to_numpy() & b["embedding"].notna().to_numpy()
    ea = np.stack(a.loc[ok, "embedding"].to_numpy()).astype(np.float64)
    eb = np.stack(b.loc[ok, "embedding"].to_numpy()).astype(np.float64)
    cos = np.full(len(a), np.nan)
    cos[ok] = 1 - (ea * eb).sum(1) / (np.linalg.norm(ea, axis=1) * np.linalg.norm(eb, axis=1))
    n_min = np.minimum(a["n_pixels"].to_numpy(), b["n_pixels"].to_numpy())
    return cos, n_min


def tile_covered(product: str, fire_key: str, pre: int, post: int) -> np.ndarray:
    """Decision 018 coverage at a finer level, both images (grid order): grid.coverage_ok per image."""
    import pyarrow.parquet as pq
    ok = None
    for key in pair_keys(product, pre, post):
        path = product_path(product, fire_key, key)
        cols = ["n_pixels"] + (["n_nan_patches"] if "n_nan_patches" in pq.read_schema(path).names else [])
        d = pd.read_parquet(path, columns=cols)
        nan = d["n_nan_patches"].to_numpy() if "n_nan_patches" in d else None
        this = coverage_ok(product, d["n_pixels"].to_numpy(), nan, LEVEL)
        ok = this if ok is None else ok & this
    return ok


def build_tiles(fire_key: str, pair: tuple[int, int] | None = None, products: list[str] | None = None,
                write: bool = True) -> pd.DataFrame:
    """
    One row per grid tile: grid flags, MTBS labels, and per product cos_/n_min_/ok_ columns.

    pair: (pre, post); default the primary pair. products: default every product with both
    years on disk; a given list must all be on disk. write=False leaves tile_path() untouched.
    """
    pre, post = pair if pair is not None else FIRE_YEAR_CONFIG[fire_key]["primary"]
    if products is None:
        products = available(HEADLINE_PRODUCTS + [COMPARISON_PRODUCT] + list(SENSITIVITY_PRODUCTS), fire_key, pre, post)
    elif missing := sorted(set(products) - set(available(products, fire_key, pre, post))):
        raise FileNotFoundError(f"{fire_key} {pre}→{post}: no a{LEVEL} files for {missing}")
    grid = load_grid(fire_key, LEVEL)
    df = pd.DataFrame(grid.drop(columns="geometry"))
    df["fire_key"], df["pre_year"], df["post_year"] = fire_key, pre, post
    df["touches_perimeter"] = df["frac_in_perimeter"] > 0
    df["ring"] = True

    sev = pd.read_parquet(INTERIM_DIR / "mtbs" / f"{fire_key}_severity_a{LEVEL}.parquet")
    sev = sev.drop(columns="fire_key")
    df = df.merge(sev, on="tile_id", how="left", validate="1:1")
    df["labels_ok"] = df["n_valid"].fillna(0) >= LABEL_MIN_VALID
    df["labels_ok_rdnbr"] = df["labels_ok"] & (df["n_valid_rdnbr"].fillna(0) >= LABEL_MIN_VALID)

    tile_ids = grid["tile_id"].to_numpy()
    for p in products:
        cos, n_min = tile_cosine(p, fire_key, pre, post, tile_ids)
        df[f"cos_{p}"] = cos
        df[f"n_min_{p}"] = n_min
        covered = (n_min >= COVERAGE * EXPECTED[p]) if LEVEL == GRID_TILE_SIZE_M \
            else tile_covered(p, fire_key, pre, post)
        df[f"ok_{p}"] = covered & ~np.isnan(cos)
        logger.info(f"{fire_key} {p} {pre}→{post}: {int(df[f'ok_{p}'].sum()):,}/{len(df):,} tiles ≥ 90% covered")

    if write:
        TILE_DIR.mkdir(parents=True, exist_ok=True)
        df.to_parquet(tile_path(fire_key, (pre, post)), index=False)
    return df


def headline_products(df: pd.DataFrame) -> list[str]:
    return [p for p in HEADLINE_PRODUCTS if f"cos_{p}" in df.columns]


def tile_mask(df: pd.DataFrame, products: list[str], subset: str, target: str) -> np.ndarray:
    """Tiles in `subset` that every product in `products` covers and whose labels pass for `target`."""
    labels = df["labels_ok_rdnbr"] if target.startswith("rdnbr") else df["labels_ok"]
    m = df[subset].to_numpy(bool) & labels.to_numpy(bool) & df[target].notna().to_numpy()
    for p in products:
        m &= df[f"ok_{p}"].to_numpy(bool)
    return m


# ---------------------------------------------------------------------------
# Spatial block bootstrap
#
# Neighbouring tiles are not independent (residuals stay correlated for 4-10 km),
# so tiles are resampled in square blocks of BLOCK_TILES x BLOCK_TILES grid tiles
# on the global lattice. Pearson r is a function of six sums, so each block is
# reduced to its sums once and a resample is a weighted sum of blocks (multinomial
# counts). Spearman re-ranks every resample: a tile drawn c times gets the mid-rank
# of its c copies, i.e. the running total of resampled counts in sorted order.
# Both match resampling tiles explicitly to rounding error (checked in #29).
# ---------------------------------------------------------------------------
BLOCK_TILES = 12      # 5.76 km blocks (decision 009); same blocks as #30 (block_cv.assign_blocks)
N_BOOT = 2000
SEED = 29
MIN_BLOCKS = 10       # fewer blocks than this: no CI (Marshall inside the perimeter has 4)


def block_ids(ix: np.ndarray, iy: np.ndarray, block_tiles: int | None = None) -> np.ndarray:
    block_tiles = block_tiles or BLOCK_TILES  # BLOCK_TILES follows use_level()
    _, ids = np.unique(np.stack([ix // block_tiles, iy // block_tiles], 1), axis=0, return_inverse=True)
    return ids.ravel()


def boot_weights(n_blocks: int, n_boot: int = N_BOOT, seed: int = SEED) -> np.ndarray:
    """(n_boot, n_blocks) multinomial counts: each resample draws n_blocks blocks with replacement."""
    rng = np.random.default_rng(seed)
    return rng.multinomial(n_blocks, np.full(n_blocks, 1 / n_blocks), size=n_boot).astype(np.float64)


def _block_sums(x: np.ndarray, y: np.ndarray, blocks: np.ndarray, n_blocks: int) -> np.ndarray:
    x = x - x.mean()
    y = y - y.mean()
    cols = [np.ones_like(x), x, y, x * x, y * y, x * y]
    return np.stack([np.bincount(blocks, c, minlength=n_blocks) for c in cols], 1)  # (n_blocks, 6)


def _r_from_sums(s: np.ndarray) -> np.ndarray:
    n, sx, sy, sxx, syy, sxy = s.T
    return (n * sxy - sx * sy) / np.sqrt((n * sxx - sx ** 2) * (n * syy - sy ** 2))


def _resample_ranks(v: np.ndarray, w: np.ndarray) -> np.ndarray:
    """(n_boot, n) mid-ranks of v within each resample; w = (n_boot, n) copies of each tile.

    Tied values share one rank, as in scipy: every copy of a tie group gets the
    group's running-total start plus (copies in the group + 1) / 2.
    """
    order = np.argsort(v, kind="stable")
    ws = w[:, order]
    before = np.cumsum(ws, 1) - ws  # copies strictly before each position (ties broken by order)
    vs = v[order]
    start = np.r_[True, vs[1:] != vs[:-1]]
    group = np.cumsum(start) - 1
    first = np.flatnonzero(start)
    group_before = before[:, first]                       # copies before each tie group
    group_size = np.add.reduceat(ws, first, axis=1)      # copies in each tie group
    ranks = np.empty_like(w)
    ranks[:, order] = (group_before + (group_size + 1) / 2)[:, group]
    return ranks


def _weighted_r(a: np.ndarray, b: np.ndarray, w: np.ndarray) -> np.ndarray:
    n = w.sum(1, keepdims=True)
    da = a - (w * a).sum(1, keepdims=True) / n
    db = b - (w * b).sum(1, keepdims=True) / n
    return (w * da * db).sum(1) / np.sqrt((w * da * da).sum(1) * (w * db * db).sum(1))


def boot_r(x: dict[str, np.ndarray], y: np.ndarray, blocks: np.ndarray, weights: np.ndarray, spearman: bool,
           chunk: int = 100) -> dict[str, np.ndarray]:
    """Bootstrap r for each product's x against y, all on the same resampled blocks."""
    n_blocks = weights.shape[1]
    if not spearman:
        return {p: _r_from_sums(weights @ _block_sums(v, y, blocks, n_blocks)) for p, v in x.items()}
    out = {p: [] for p in x}
    for i in range(0, len(weights), chunk):
        w = weights[i:i + chunk][:, blocks]  # copies of each tile in each resample
        ry = _resample_ranks(y, w)
        for p, v in x.items():
            out[p].append(_weighted_r(_resample_ranks(v, w), ry, w))
    return {p: np.concatenate(v) for p, v in out.items()}


def ci(samples: np.ndarray) -> tuple[float, float]:
    lo, hi = np.nanpercentile(samples, [2.5, 97.5])
    return float(lo), float(hi)



# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def _boot_setup(d: pd.DataFrame) -> tuple[np.ndarray, np.ndarray | None]:
    blocks = block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
    n_blocks = int(blocks.max()) + 1 if len(blocks) else 0
    return blocks, boot_weights(n_blocks) if n_blocks >= MIN_BLOCKS else None


def severity_r(tiles: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """r per fire × subset × tile set × product × target, and r(product) − r(alphaearth) on the shared set."""
    from scipy import stats

    rows, delta_rows = [], []
    for fire_key, df in tiles.items():
        products = headline_products(df)
        pair = f"{df['pre_year'].iat[0]}→{df['post_year'].iat[0]}"
        for subset in SUBSETS:
            for target in TARGETS:
                sets = {"shared": {tuple(products): products}, "own": {(p,): [p] for p in products}}
                for tile_set, groups in sets.items():
                    for group in groups.values():
                        m = tile_mask(df, group, subset, target)
                        d = df[m]
                        y = d[target].to_numpy(float)
                        x = {p: d[f"cos_{p}"].to_numpy() for p in group}
                        blocks, w = _boot_setup(d)
                        fns = {"pearson": stats.pearsonr, "spearman": stats.spearmanr}
                        est = {k: {p: float(fn(x[p], y)[0]) if len(y) > 2 else np.nan for p in group}
                               for k, fn in fns.items()}
                        boots = {k: boot_r(x, y, blocks, w, k == "spearman") if w is not None else None for k in fns}
                        base = {"fire": fire_key, "pair": pair, "subset": subset, "target": target, "n": int(m.sum()),
                                "n_blocks": int(blocks.max()) + 1 if len(blocks) else 0}
                        for p in group:
                            row = {**base, "tile_set": tile_set, "product": p}
                            for k in fns:
                                row[f"{k}_r"] = est[k][p]
                                row[f"{k}_lo"], row[f"{k}_hi"] = ci(boots[k][p]) if boots[k] else (np.nan, np.nan)
                            rows.append(row)
                        if tile_set != "shared" or "alphaearth" not in group:
                            continue
                        for p in group:
                            if p == "alphaearth":
                                continue
                            row = {**base, "product": p, "minus": "alphaearth"}
                            for k in fns:
                                row[f"{k}_delta"] = est[k][p] - est[k]["alphaearth"]
                                row[f"{k}_lo"], row[f"{k}_hi"] = (ci(boots[k][p] - boots[k]["alphaearth"])
                                                                  if boots[k] else (np.nan, np.nan))
                            delta_rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(delta_rows)


def sensitivity_r(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Each sensitivity product against its headline product (clay_b vs clay), on the
    headline shared tiles that the sensitivity product also covers. Rows per fire ×
    subset × target: r with CI for both, and the paired difference (sensitivity − base)
    on the same resampled blocks.
    """
    from scipy import stats

    rows = []
    for fire_key, df in tiles.items():
        pair = f"{df['pre_year'].iat[0]}→{df['post_year'].iat[0]}"
        for sens, base in SENSITIVITY_PRODUCTS.items():
            if f"cos_{sens}" not in df.columns or f"cos_{base}" not in df.columns:
                continue
            group = headline_products(df) + [sens]
            for subset in SUBSETS:
                for target in TARGETS:
                    m = tile_mask(df, group, subset, target)
                    d = df[m]
                    y = d[target].to_numpy(float)
                    x = {p: d[f"cos_{p}"].to_numpy() for p in (base, sens)}
                    blocks, w = _boot_setup(d)
                    base_row = {"fire": fire_key, "pair": pair, "sensitivity": sens, "subset": subset, "target": target, "n": int(m.sum()),
                                "n_blocks": int(blocks.max()) + 1 if len(blocks) else 0}
                    fns = {"pearson": stats.pearsonr, "spearman": stats.spearmanr}
                    est = {k: {p: float(fn(x[p], y)[0]) if len(y) > 2 else np.nan for p in x} for k, fn in fns.items()}
                    boots = {k: boot_r(x, y, blocks, w, k == "spearman") if w is not None else None for k in fns}
                    for p in (base, sens, f"{sens}-{base}"):
                        row = {**base_row, "product": p}
                        for k in fns:
                            if p in x:
                                row[f"{k}_r"] = est[k][p]
                                b = boots[k][p] if boots[k] else None
                            else:
                                row[f"{k}_r"] = est[k][sens] - est[k][base]
                                b = boots[k][sens] - boots[k][base] if boots[k] else None
                            row[f"{k}_lo"], row[f"{k}_hi"] = ci(b) if b is not None else (np.nan, np.nan)
                        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Cloud check (#69, a sensitivity result, never the headline)
#
# Clay recipe A embeds one Sentinel-2 scene per year, and cloud is QA only (decision
# 003): cloudy pixels enter the encoder as they are. `clear_frac` (tile mean of the
# patch clear fraction) flags a tile's own cloud. Within a 2.56 km chip every patch
# attends to every other (decision 010), so a cloud can also move the embedding of a
# clear tile up to about one chip width away. Two variants, reported separately:
#   plain          drop tiles with clear_frac < 0.9 in either pair year
#   neighbourhood  also drop tiles whose centre is within 2.56 km of such a tile's centre
# Every product is scored on the same reduced tiles, so the change is like-for-like.
# Only cloud on grid tiles is seen: a cloud just outside the 2 km ring is not.
# ---------------------------------------------------------------------------
CLOUD_PRODUCT = "clay"
CLOUD_CLEAR_MIN = 0.9                          # cloudy: clear_frac below this in either year (#69)
CLOUD_NEIGHBOUR_M = CLAY_CHIP_PX * CLAY_GSD_M  # 2,560 m: one Clay chip side
CLOUD_VARIANTS = ["headline", "plain", "neighbourhood"]
CLOUD_DIFFS = [("clay", "alphaearth"), ("clay", "tessera"), ("tessera", "alphaearth")]


def cloud_flags(df: pd.DataFrame, fire_key: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(min clear_frac over the pair years, cloudy, near a cloudy tile incl. itself), in grid order."""
    from scipy.spatial import cKDTree

    pre, post = int(df["pre_year"].iat[0]), int(df["post_year"].iat[0])
    clear = []
    for year in (pre, post):
        q = pd.read_parquet(product_path(CLOUD_PRODUCT, fire_key, year), columns=["tile_id", "clear_frac"])
        if not np.array_equal(q["tile_id"].to_numpy(), df["tile_id"].to_numpy()):
            raise ValueError(f"{CLOUD_PRODUCT} {fire_key} {year}: tiles differ from the grid file")
        clear.append(q["clear_frac"].to_numpy(float))
    clear_min = np.fmin(*clear)  # NaN only where n_pixels == 0, which fails coverage anyway
    cloudy = clear_min < CLOUD_CLEAR_MIN
    near = cloudy.copy()
    if cloudy.any():
        xy = np.c_[df["ix"].to_numpy(), df["iy"].to_numpy()].astype(float) * GRID_TILE_SIZE_M
        dist, _ = cKDTree(xy[cloudy]).query(xy, distance_upper_bound=CLOUD_NEIGHBOUR_M * 1.001)
        near = dist <= CLOUD_NEIGHBOUR_M
    return clear_min, cloudy, near


def cloud_check(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Headline r (inside the perimeter, shared tiles, dnbr_mean) per fire on the headline set and on the
    two cloud-reduced sets, with block-bootstrap CIs, and paired differences between products.
    """
    from scipy import stats

    rows = []
    for fire_key, df in tiles.items():
        products = headline_products(df)
        if CLOUD_PRODUCT not in products:
            continue
        _, cloudy, near = cloud_flags(df, fire_key)
        base = tile_mask(df, products, HEADLINE_SUBSET, HEADLINE_TARGET)
        drops = {"headline": np.zeros(len(df), bool), "plain": cloudy, "neighbourhood": near}
        for variant in CLOUD_VARIANTS:
            m = base & ~drops[variant]
            d = df[m]
            y = d[HEADLINE_TARGET].to_numpy(float)
            x = {p: d[f"cos_{p}"].to_numpy() for p in products}
            blocks, w = _boot_setup(d)
            fns = {"pearson": stats.pearsonr, "spearman": stats.spearmanr}
            est = {k: {p: float(fn(x[p], y)[0]) for p in products} for k, fn in fns.items()}
            boots = {k: boot_r(x, y, blocks, w, k == "spearman") if w is not None else None for k in fns}
            info = {"fire": fire_key, "variant": variant, "n": int(m.sum()), "n_dropped": int((base & ~m).sum()),
                    "n_cloudy_grid": int(cloudy.sum()), "n_near_grid": int(near.sum()),
                    "n_blocks": int(blocks.max()) + 1 if len(blocks) else 0}
            pairs = [(p, None) for p in products] + [(a, b) for a, b in CLOUD_DIFFS if a in products and b in products]
            for a, b in pairs:
                row = {**info, "product": a if b is None else f"{a}-{b}"}
                for k in fns:
                    row[f"{k}_r"] = est[k][a] - (est[k][b] if b else 0.0)
                    bb = None if boots[k] is None else boots[k][a] - (boots[k][b] if b else 0.0)
                    row[f"{k}_lo"], row[f"{k}_hi"] = ci(bb) if bb is not None else (np.nan, np.nan)
                rows.append(row)
    out = pd.DataFrame(rows)
    # change of each row against the headline set (point estimates; the tile sets are nested, not paired)
    head = out[out["variant"] == "headline"].set_index(["fire", "product"])["pearson_r"]
    out["pearson_change_vs_headline"] = out["pearson_r"].to_numpy() - head.reindex(
        pd.MultiIndex.from_frame(out[["fire", "product"]])).to_numpy()
    return out


def write_cloud_check_md(cc: pd.DataFrame, path: Path) -> None:
    def cell(r: pd.Series, signed: bool = False) -> str:
        f = (lambda v: f"{v:+.3f}") if signed else (lambda v: f"{v:.3f}")
        return f(r["pearson_r"]) + ("" if pd.isna(r["pearson_lo"]) else f" [{f(r['pearson_lo'])}, {f(r['pearson_hi'])}]")

    cols = [("alphaearth", False), ("tessera", False), ("clay", False), ("clay-alphaearth", True),
            ("clay-tessera", True)]
    lines = ["| Fire | Tile set | n (dropped) | AlphaEarth | TESSERA v1.1 | Clay | Clay − AlphaEarth | Clay − TESSERA | "
             "Clay − AlphaEarth, change vs headline |", "|---|---|---|---|---|---|---|---|---|"]
    for (fire_key, variant), s in cc.groupby(["fire", "variant"], sort=False):
        s = s.set_index("product")
        cells = [cell(s.loc[p], signed) if p in s.index else "" for p, signed in cols]
        gap = s.loc["clay-alphaearth", "pearson_change_vs_headline"] if "clay-alphaearth" in s.index else np.nan
        lines.append(f"| {FIRE_YEAR_CONFIG[fire_key]['label']} | {variant} | {int(s['n'].iat[0]):,} "
                     f"({int(s['n_dropped'].iat[0]):,}) | " + " | ".join(cells) +
                     f" | {'' if variant == 'headline' or pd.isna(gap) else f'{gap:+.3f}'} |")
    lines += [
        "",
        f"Pearson r of primary-pair cosine distance vs `{HEADLINE_TARGET}`, `{HEADLINE_SUBSET}`, decision 009 rules "
        "(shared tiles, 95% spatial block bootstrap, 5.76 km blocks; differences on the same resampled blocks; no CI "
        "below 10 blocks). **headline:** the decision 009 set. **plain:** minus tiles whose Clay `clear_frac` is "
        f"< {CLOUD_CLEAR_MIN} in either pair year. **neighbourhood:** also minus tiles whose centre is within "
        f"{CLOUD_NEIGHBOUR_M:,} m (one Clay chip) of such a tile. Every product is scored on the same tiles in each "
        "row. A sensitivity result (#69), not the headline. Spearman is in `cloud_check.csv`.",
    ]
    path.write_text("\n".join(lines) + "\n")


def _auc(lo: np.ndarray, hi: np.ndarray) -> float:
    """P(a tile of the higher class has the larger value); ties count half."""
    from scipy import stats

    return float(stats.mannwhitneyu(hi, lo).statistic / (len(lo) * len(hi)))


def class_tables(tiles: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Distance by dnbr6_mode class, and AUC between neighbouring classes (headline subset, shared set)."""
    summary, auc = [], []
    for fire_key, df in tiles.items():
        products = headline_products(df)
        d = df[tile_mask(df, products, HEADLINE_SUBSET, HEADLINE_TARGET)]
        cls = d["dnbr6_mode"].astype("Int64")
        values = {p: d[f"cos_{p}"].to_numpy() for p in products}
        values[f"{HEADLINE_TARGET} (reference)"] = d[HEADLINE_TARGET].to_numpy(float)
        for name, v in values.items():
            for c in sorted(cls.dropna().unique()):
                vc = v[(cls == c).to_numpy(bool)]
                q25, q50, q75 = np.percentile(vc, [25, 50, 75])
                summary.append({"fire": fire_key, "product": name, "dnbr6_mode": int(c), "class": CLASS_NAMES[int(c)],
                                "n": len(vc), "median": q50, "q25": q25, "q75": q75, "mean": vc.mean()})
            for a, b in NEIGHBOUR_CLASSES:
                va, vb = v[(cls == a).to_numpy(bool)], v[(cls == b).to_numpy(bool)]
                ok = len(va) >= MIN_CLASS_N and len(vb) >= MIN_CLASS_N
                auc.append({"fire": fire_key, "product": name, "classes": f"{CLASS_NAMES[a]} | {CLASS_NAMES[b]}",
                            "n_lower": len(va), "n_higher": len(vb), "auc": _auc(va, vb) if ok else np.nan})
    return pd.DataFrame(summary), pd.DataFrame(auc)


# ---------------------------------------------------------------------------
# Old (500 m) vs new (a480)
# ---------------------------------------------------------------------------
def legacy_r(fire_key: str, model: str) -> tuple[float, int]:  # model: legacy interim/{model}/ dir
    """Pearson r of the legacy 500 m pipeline (correlate.py): cos_dist vs dnbr_median, perimeter-clipped grid."""
    from scipy import stats

    path = DATA_ROOT / "interim" / model / f"{fire_key}_merged.parquet"
    if not path.exists():
        return np.nan, 0
    d = pd.read_parquet(path, columns=["cos_dist", "dnbr_median"]).dropna()
    return float(stats.pearsonr(d["cos_dist"], d["dnbr_median"])[0]), len(d)


def old_vs_new(tiles: dict[str, pd.DataFrame], r: pd.DataFrame) -> pd.DataFrame:
    """
    One row per fire × product family. Columns, left to right, change one thing at a time where possible:
      old_500m      legacy grid, median reducer, old label rules, v1.0 TESSERA (dnbr_median)
      a480_v1       a480 grid, mean reducer, decision 007 labels, same v1.0 model (TESSERA only)
      a480          the a480 headline product, same tiles and target as a480_v1
                    (tiles touching the perimeter, every product incl. tessera_v1 ≥ 90%, dnbr_median)
      headline      inside_perimeter, shared set, dnbr_mean, with its block-bootstrap CI
    """
    from scipy import stats

    rows = []
    for fire_key, df in tiles.items():
        products = headline_products(df)
        like = products + ([COMPARISON_PRODUCT] if f"cos_{COMPARISON_PRODUCT}" in df.columns else [])
        m = tile_mask(df, like, "touches_perimeter", "dnbr_median")
        y = df.loc[m, "dnbr_median"].to_numpy(float)
        for p in ("alphaearth", "tessera"):
            if p not in products:
                continue
            old, n_old = legacy_r(fire_key, p)
            head = r[(r["fire"] == fire_key) & (r["product"] == p) & (r["subset"] == HEADLINE_SUBSET)
                     & (r["tile_set"] == "shared") & (r["target"] == HEADLINE_TARGET)].iloc[0]
            rows.append({
                "fire": fire_key, "product": p,
                "old_500m": old, "n_old": n_old,
                "a480_v1": float(stats.pearsonr(df.loc[m, f"cos_{COMPARISON_PRODUCT}"], y)[0])
                if p == "tessera" and COMPARISON_PRODUCT in like else np.nan,
                "a480": float(stats.pearsonr(df.loc[m, f"cos_{p}"], y)[0]), "n_a480": int(m.sum()),
                "headline": head["pearson_r"], "headline_lo": head["pearson_lo"], "headline_hi": head["pearson_hi"],
                "n_headline": int(head["n"]),
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Figures (results/severity_a480/figures/)
#
# Colour follows the product (validated categorical slots 1-3, all pairs: blue,
# orange, aqua); text stays in ink colours; every panel names its product, so
# colour never carries identity alone.
# ---------------------------------------------------------------------------
COLOURS = {"alphaearth": "#2a78d6", "tessera": "#eb6834", "clay": "#1baf7a"}
LABELS = {"alphaearth": "AlphaEarth", "tessera": "TESSERA v1.1", "clay": "Clay", "tessera_v1": "TESSERA v1.0",
          "clay_b": "Clay (recipe B)", CLAY_EVENT_PRODUCT: "Clay (event-timed)"}
INK, INK_2, GRID_INK, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
TARGET_LABELS = {"dnbr_mean": "dNBR (tile mean)", "rdnbr_mean": "RdNBR (tile mean)",
                 "dnbr_median": "dNBR (tile median)", "rdnbr_median": "RdNBR (tile median)"}


SHORT_CLASS = {0: "Uncl.", 1: "Unb./low", 2: "Low", 3: "Mod.", 4: "High", 5: "Greener"}


def _tint(hex_colour: str, amount: float) -> tuple[float, float, float]:
    """Mix a colour with the surface: amount 0 = surface, 1 = the colour."""
    from matplotlib.colors import to_rgb

    c, s = np.array(to_rgb(hex_colour)), np.array(to_rgb(SURFACE))
    return tuple(s + (c - s) * amount)


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(GRID_INK)
    ax.tick_params(colors=INK_2, labelsize=8)
    ax.grid(color=GRID_INK, linewidth=0.6)
    ax.set_axisbelow(True)


def _fire_label(fire_key: str) -> str:
    return FIRE_YEAR_CONFIG[fire_key]["label"].replace(" Fire", "")


def _r_text(row: pd.Series, k: str = "pearson") -> str:
    txt = f"r = {row[f'{k}_r']:.2f}"
    if not pd.isna(row[f"{k}_lo"]):
        txt += f" [{row[f'{k}_lo']:.2f}, {row[f'{k}_hi']:.2f}]"
    return txt + f"\nn = {int(row['n']):,}"


def _headline_rows(r: pd.DataFrame, target: str = HEADLINE_TARGET) -> pd.DataFrame:
    return r[(r["subset"] == HEADLINE_SUBSET) & (r["tile_set"] == "shared") & (r["target"] == target)]


def fig_scatter(tiles: dict[str, pd.DataFrame], r: pd.DataFrame, target: str, path: Path) -> None:
    """Cosine distance vs severity: hexbin density per product (rows) × fire (columns)."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, LogNorm
    from matplotlib.ticker import MaxNLocator

    head = _headline_rows(r, target)
    products = [p for p in HEADLINE_PRODUCTS if p in set(head["product"])]
    fires = list(tiles)
    fig, axes = plt.subplots(len(products), len(fires), figsize=(3.1 * len(fires), 2.9 * len(products)),
                             squeeze=False, facecolor=SURFACE)
    for i, p in enumerate(products):
        cmap = LinearSegmentedColormap.from_list(p, [_tint(COLOURS[p], 0.35), COLOURS[p], "#2a2a2a"])
        for j, fire_key in enumerate(fires):
            ax = axes[i][j]
            _style(ax)
            df = tiles[fire_key]
            m = tile_mask(df, products, HEADLINE_SUBSET, target)
            x, y = df.loc[m, target].to_numpy(float), df.loc[m, f"cos_{p}"].to_numpy()
            ax.xaxis.set_major_locator(MaxNLocator(5))
            ax.hexbin(x, y, gridsize=35, cmap=cmap, norm=LogNorm(), mincnt=1, linewidths=0.2, edgecolors=SURFACE)
            row = head[(head["fire"] == fire_key) & (head["product"] == p)].iloc[0]
            ax.text(0.03, 0.97, _r_text(row), transform=ax.transAxes, va="top", fontsize=8, color=INK,
                    bbox=dict(boxstyle="round,pad=0.3", facecolor=SURFACE, edgecolor="none", alpha=0.85))
            if i == 0:
                ax.set_title(_fire_label(fire_key), fontsize=10, color=INK, loc="left", fontweight="bold")
            if j == 0:
                ax.set_ylabel(f"{LABELS[p]}\ncosine distance", fontsize=9, color=INK)
            if i == len(products) - 1:
                ax.set_xlabel(f"MTBS {TARGET_LABELS[target]}", fontsize=8, color=INK_2)
    fig.suptitle(f"Primary-pair cosine distance vs MTBS {TARGET_LABELS[target]}, tiles inside the perimeter "
                 "(colour = tile count, log; r with 95% block-bootstrap CI)", fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_classes(tiles: dict[str, pd.DataFrame], summary: pd.DataFrame, path: Path) -> None:
    """Cosine distance by dnbr6_mode class: one box per class, product (rows) × fire (columns)."""
    import matplotlib.pyplot as plt

    fires = list(tiles)
    products = [p for p in HEADLINE_PRODUCTS if p in set(summary["product"])]
    fig, axes = plt.subplots(len(products), len(fires), figsize=(3.1 * len(fires), 2.9 * len(products)),
                             squeeze=False, facecolor=SURFACE)
    for j, fire_key in enumerate(fires):
        df = tiles[fire_key]
        d = df[tile_mask(df, products, HEADLINE_SUBSET, HEADLINE_TARGET)]
        cls = d["dnbr6_mode"].astype("Int64")
        shown = [c for c in range(1, 6) if int((cls == c).sum()) >= MIN_CLASS_N]
        for i, p in enumerate(products):
            ax = axes[i][j]
            _style(ax)
            ax.grid(axis="x", visible=False)
            data = [d.loc[(cls == c).to_numpy(bool), f"cos_{p}"].to_numpy() for c in shown]
            bp = ax.boxplot(data, widths=0.55, showfliers=False, patch_artist=True,
                            medianprops=dict(color=INK, linewidth=1.5),
                            whiskerprops=dict(color=INK_2, linewidth=0.8), capprops=dict(color=INK_2, linewidth=0.8))
            for box in bp["boxes"]:
                box.set(facecolor=COLOURS[p], alpha=0.75, edgecolor=SURFACE)
            ax.set_xticks(range(1, len(shown) + 1))
            ax.set_xticklabels([f"{SHORT_CLASS[c]}\n{int((cls == c).sum()):,}" for c in shown], fontsize=7)
            if i == 0:
                ax.set_title(_fire_label(fire_key), fontsize=10, color=INK, loc="left", fontweight="bold")
            if j == 0:
                ax.set_ylabel(f"{LABELS[p]}\ncosine distance", fontsize=9, color=INK)
    fig.suptitle("Cosine distance by tile severity class (dnbr6 mode, n tiles below; boxes = quartiles, "
                 f"whiskers = 1.5 IQR; classes with ≥ {MIN_CLASS_N} tiles). Unb./low = unburned to low, "
                 "Greener = increased greenness", fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_r(r: pd.DataFrame, path: Path) -> None:
    """Headline Pearson r per fire and product, with 95% block-bootstrap CIs (dot and whisker)."""
    import matplotlib.pyplot as plt

    head = _headline_rows(r)
    fires = list(dict.fromkeys(head["fire"]))
    products = [p for p in HEADLINE_PRODUCTS if p in set(head["product"])]
    fig, ax = plt.subplots(figsize=(7, 0.6 + 0.75 * len(fires)), facecolor=SURFACE)
    _style(ax)
    ax.grid(axis="y", visible=False)
    step = 0.22
    for k, p in enumerate(products):
        off = (k - (len(products) - 1) / 2) * step
        for i, fire_key in enumerate(fires):
            row = head[(head["fire"] == fire_key) & (head["product"] == p)].iloc[0]
            yy = len(fires) - 1 - i + off
            if not pd.isna(row["pearson_lo"]):
                ax.plot([row["pearson_lo"], row["pearson_hi"]], [yy, yy], color=COLOURS[p], linewidth=2,
                        solid_capstyle="round")
            ax.scatter([row["pearson_r"]], [yy], s=42, color=COLOURS[p], edgecolors=SURFACE, linewidths=2, zorder=3,
                       label=LABELS[p] if i == 0 else None)
            ax.text(1.005, yy, f"{row['pearson_r']:.2f}", va="center", fontsize=7, color=INK_2,
                    transform=ax.get_yaxis_transform())
    ax.set_yticks(range(len(fires)))
    ax.set_yticklabels([f"{_fire_label(f)}\nn = {int(head[head['fire'] == f]['n'].iat[0]):,}" for f in reversed(fires)],
                       fontsize=8, color=INK)
    ax.set_xlim(min(-0.1, head["pearson_r"].min() - 0.05), 1)
    ax.axvline(0, color=INK_2, linewidth=0.8)
    ax.set_xlabel(f"Pearson r, cosine distance vs MTBS {TARGET_LABELS[HEADLINE_TARGET]}", fontsize=8, color=INK_2)
    ax.legend(fontsize=8, frameon=False, loc="upper left", ncol=len(products))
    ax.set_title("Severity tracking inside the perimeter\n95% spatial block bootstrap; "
                 "no interval below 10 blocks (Marshall)", fontsize=9, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_old_vs_new(ovn: pd.DataFrame, path: Path) -> None:
    """Slope chart per fire: 500 m → a480 with the old model → a480 (like-for-like subset and target)."""
    import matplotlib.pyplot as plt

    fires = list(dict.fromkeys(ovn["fire"]))
    stages = ["old_500m", "a480_v1", "a480"]
    names = ["500 m\n(old)", "a480,\nv1.0 model", "a480"]
    fig, axes = plt.subplots(1, len(fires), figsize=(2.6 * len(fires), 3.2), sharey=True, squeeze=False,
                             facecolor=SURFACE)
    for ax, fire_key in zip(axes[0], fires):
        _style(ax)
        rows = ovn[ovn["fire"] == fire_key]
        ends = rows["a480"].to_numpy()
        close = len(ends) == 2 and abs(ends[0] - ends[1]) < 0.04
        for k, (_, row) in enumerate(rows.iterrows()):
            xs = [i for i, s in enumerate(stages) if not pd.isna(row[s])]
            ys = [row[stages[i]] for i in xs]
            ax.plot(xs, ys, color=COLOURS[row["product"]], linewidth=2, solid_capstyle="round",
                    label=LABELS[row["product"]])
            ax.scatter(xs, ys, s=36, color=COLOURS[row["product"]], edgecolors=SURFACE, linewidths=2, zorder=3)
            nudge = (5 if ys[-1] >= ends.max() else -5) * (k * 2 - 1 if ends[0] == ends[1] else 1) if close else 0
            ax.annotate(f"{ys[-1]:.2f}", (xs[-1], ys[-1]), xytext=(6, nudge), textcoords="offset points",
                        va="center", fontsize=7, color=INK_2)
        ax.set_xticks(range(len(stages)))
        ax.set_xticklabels(names, fontsize=7)
        ax.set_xlim(-0.3, len(stages) - 0.4)
        ax.set_title(_fire_label(fire_key), fontsize=10, color=INK, loc="left", fontweight="bold")
    axes[0][0].set_ylabel("Pearson r vs dNBR (tile median)", fontsize=8, color=INK_2)
    axes[0][0].legend(fontsize=7, frameon=False, loc="lower left")
    fig.suptitle("Old 500 m results vs the a480 grid: tiles touching the perimeter, dNBR median "
                 "(TESSERA: grid + reducer + labels, then model)", fontsize=9, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def figures(tiles, r, summary, ovn, fig_dir: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    fig_dir.mkdir(parents=True, exist_ok=True)
    for target in ("dnbr_mean", "rdnbr_mean"):
        fig_scatter(tiles, r, target, fig_dir / f"scatter_{target}.png")
    fig_classes(tiles, summary, fig_dir / "class_distributions.png")
    fig_r(r, fig_dir / "r_by_fire.png")
    if len(ovn):
        fig_old_vs_new(ovn, fig_dir / "old_vs_new.png")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def write_old_vs_new_md(ovn: pd.DataFrame, path: Path) -> None:
    lines = [
        "| Fire | Product | 500 m (old) | a480, v1.0 model | a480 | Headline r [95% CI] | n headline |",
        "|---|---|---|---|---|---|---|",
    ]
    for _, row in ovn.iterrows():
        f = lambda v: "" if pd.isna(v) else f"{v:.3f}"  # noqa: E731
        ci_txt = "" if pd.isna(row["headline_lo"]) else f" [{row['headline_lo']:.2f}, {row['headline_hi']:.2f}]"
        lines.append(f"| {FIRE_YEAR_CONFIG[row['fire']]['label']} | {row['product']} | {f(row['old_500m'])} | {f(row['a480_v1'])} "
                     f"| {f(row['a480'])} | {f(row['headline'])}{ci_txt} | {row['n_headline']:,} |")
    lines += [
        "",
        "Pearson r of primary-pair cosine distance. **500 m (old):** legacy grid, per-dimension median, old label",
        "rules, TESSERA v1.0, against `dnbr_median`. **a480, v1.0 model / a480:** tiles touching the perimeter that every",
        "product (incl. `tessera_v1`) and MTBS cover ≥ 90%, against `dnbr_median`; for TESSERA the step from 500 m to",
        "v1.0 is the grid + reducer + labels, and from v1.0 to a480 the model. **Headline:** `inside_perimeter`,",
        "shared tile set, against `dnbr_mean`, 95% spatial block bootstrap (5.76 km blocks; none below 10 blocks).",
    ]
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cosine distance vs MTBS severity on the a480 grid (#29).")
    parser.add_argument("--fire", nargs="+", choices=list(FIRES), default=list(FIRES))
    parser.add_argument("--pair", choices=list(PAIR_NAMES), default="primary",
                        help="year pair (decision 002); a fire-year pair needs its own --out-dir")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--no-figures", action="store_true")
    parser.add_argument("--cloud-check", action="store_true",
                        help="Only the Clay cloud check (#69): cloud_check.csv / .md; no other table or figure.")
    args = parser.parse_args()
    primary = args.pair == "primary"
    if args.cloud_check and not primary:
        parser.error(f"--cloud-check is primary-pair only: {CLOUD_PRODUCT} has no fire-year files (decision 002)")
    if not primary and args.out_dir.resolve() == OUT_DIR.resolve():
        parser.error(f"--pair {args.pair}: {OUT_DIR} holds the primary-pair headline; pass another --out-dir")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    fires = [f for f in args.fire if args.pair in fire_year_pairs(FIRE_YEAR_CONFIG[f])]
    if skipped := sorted(set(args.fire) - set(fires)):
        logger.info(f"{args.pair} equals the primary pair at {skipped}; skipped")
    tiles = {f: build_tiles(f, fire_year_pairs(FIRE_YEAR_CONFIG[f])[args.pair]) for f in fires}
    if args.cloud_check:
        cc = cloud_check(tiles)
        if cc.empty:
            raise SystemExit(f"No {CLOUD_PRODUCT} files for the chosen fires")
        cc.to_csv(args.out_dir / "cloud_check.csv", index=False)
        write_cloud_check_md(cc, args.out_dir / "cloud_check.md")
        print((args.out_dir / "cloud_check.md").read_text())
        logger.info(f"Wrote {args.out_dir}/cloud_check.csv, cloud_check.md")
        return
    r, delta = severity_r(tiles)
    summary, auc = class_tables(tiles)
    ovn = old_vs_new(tiles, r) if primary else pd.DataFrame()  # legacy and v1.0 results exist for primary pairs only
    r.to_csv(args.out_dir / "severity_r.csv", index=False)
    delta.to_csv(args.out_dir / "severity_delta_r.csv", index=False)
    summary.to_csv(args.out_dir / "class_summary.csv", index=False)
    auc.to_csv(args.out_dir / "class_auc.csv", index=False)
    if primary:
        ovn.to_csv(args.out_dir / "old_vs_new.csv", index=False)
        write_old_vs_new_md(ovn, args.out_dir / "old_vs_new.md")
    sens = sensitivity_r(tiles) if primary else pd.DataFrame()  # sensitivity products: primary pair only
    if len(sens):
        sens.to_csv(args.out_dir / "sensitivity_r.csv", index=False)

    head = r[(r["subset"] == HEADLINE_SUBSET) & (r["target"] == HEADLINE_TARGET)]
    pd.set_option("display.width", 200)
    print(f"\nHeadline: Pearson r vs {HEADLINE_TARGET}, {HEADLINE_SUBSET}, with 95% block-bootstrap CI")
    print(head[["fire", "tile_set", "product", "n", "n_blocks", "pearson_r", "pearson_lo", "pearson_hi",
                "spearman_r"]].round(3).to_string(index=False))
    d = delta[(delta["subset"] == HEADLINE_SUBSET) & (delta["target"] == HEADLINE_TARGET)]
    print("\nr(product) − r(alphaearth), shared tiles:")
    print(d[["fire", "product", "n", "pearson_delta", "pearson_lo", "pearson_hi"]].round(3).to_string(index=False))
    if len(sens):
        s = sens[(sens["subset"] == HEADLINE_SUBSET) & (sens["target"] == HEADLINE_TARGET)]
        print("\nSensitivity products vs their headline product, shared tiles + the sensitivity product's coverage:")
        print(s[["fire", "sensitivity", "product", "n", "pearson_r", "pearson_lo", "pearson_hi", "spearman_r"]].round(3)
              .to_string(index=False))
    print("\nAUC between neighbouring dnbr6 classes:")
    print(auc.pivot_table(index=["fire", "classes"], columns="product", values="auc", sort=False).round(3).to_string())
    if primary:
        print("\nOld vs new:")
        print((args.out_dir / "old_vs_new.md").read_text())

    if not args.no_figures:
        figures(tiles, r, summary, ovn, args.out_dir / "figures")
    logger.info(f"Wrote {args.out_dir}/")


if __name__ == "__main__":
    main()
