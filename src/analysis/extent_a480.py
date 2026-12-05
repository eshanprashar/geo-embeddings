"""
extent_a480.py — burned vs unburned separability of embedding change on the a480 grid (#28).

Rules are decision 013 (docs/decisions/013-extent-metric-rules.md), on top of 001
(grid, clean control), 004 (extent groups, trained metric), 007 (labels) and 009
(tile sets, block bootstrap):

  Groups (block_cv.tile_table; MTBS labels pass n_valid >= 231, burned_frac not NaN)
    burned            burned_frac >= 0.5
    control           frac_in_perimeter == 0, dist_to_perimeter_m >= 480, not on another
                      MTBS fire that ignited in [pre, post]
    other_fire        would be a control but lies on another fire (reported, not scored)
    edge              everything else (reported, not scored)
  Tests (positives vs control; AUC only, decision 001)
    burned            burned vs control (the headline)
    burned_low        burned tiles whose dnbr6_mode is Low (class 2) vs control (harder test A)
    partial           tiles touching the perimeter with 0.1 <= burned_frac < 0.5 vs control (harder test B)
    burned_incl_other burned vs control + other_fire (shows what the other-fire rule does)
  Training-free score: primary-pair cosine distance, from #29's per-tile tables
    (data/interim/severity_a480/{fire}_primary.parquet). ΔNDVI loss (pre − post) is a
    reference row, on the shared tiles that NDVI also covers.
  Tile sets: "shared" (every headline product covers the tile in both years; headline)
    and "own" (each product on its own tiles; a check). Decision 009.
  Intervals: 95% spatial block bootstrap, 5.76 km blocks (severity_a480.block_ids /
    boot_weights), none below 10 blocks; AUC(product) − AUC(alphaearth) on the same resamples.
  Trained metric: not refitted. Read from block_cv.py's headline.csv per product
    (leave-one-fire-out headline, within-fire block CV second; k = all).

Outputs (results/extent_a480/, gitignored):
  counts.csv            tiles per fire × group, before and after each product's coverage filter
  auc.csv               training-free AUC per fire × test × tile set × product, 95% CI
  auc_delta.csv         AUC(product) − AUC(alphaearth), shared set, paired CI
  group_summary.csv     cosine distance by group (controls split by distance band), per product
  clay_cloud.csv        Clay controls with clear_frac < 0.9 in either year, and AUC without them
  sensitivity_auc.csv   clay_b and clay_event vs clay (Camp; decisions 003, 016): AUC and paired difference
  trained.csv           LOFO and block-CV extent AUC from results/block_cv/{product}/headline.csv
  headline.md           one table for the poster: training-free (shared) + trained
  figures/extent_auc.png, figures/group_distributions.png

Usage (from the project root):
  python src/analysis/extent_a480.py
  python src/analysis/extent_a480.py --block-cv-dir ../geo-embeddings/results/block_cv   # from a worktree
  python src/analysis/extent_a480.py --pair e0_e_plus1 --out-dir results/extent_a480_e0_e_plus1

--pair scores a fire-year pair (decision 002, #32) with the same rules, controls on that
pair's own window, no trained rows (block_cv.py is primary-pair only). The cross-pair
comparison is fire_year_a480.py.

Same-scene S2 reference (#133, talk only; decision 015's indices): `--reference s2a_nbr` or
`s2a_ndvi` makes the reference row S2 ΔNBR or ΔNDVI loss (pre − post) from Clay's recipe A
scenes (processed/s2a/), scored exactly as the ΔNDVI row. Such a run, or `--also-cover s2a`
with the Landsat reference, scores every row on 015's reduced set: the three embeddings,
Landsat NDVI and both s2a indices cover the tile in both years. So the embedding rows are the
same in all three runs. No trained or sensitivity rows; the out-dir must be extent_a480_s2a*:
  python src/analysis/extent_a480.py --reference s2a_nbr --out-dir results/extent_a480_s2a_nbr
  python src/analysis/extent_a480.py --reference s2a_ndvi --out-dir results/extent_a480_s2a_ndvi
  python src/analysis/extent_a480.py --also-cover s2a --out-dir results/extent_a480_s2a_landsat
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import EXPECTED_N_PIXELS, FIRE_YEAR_CONFIG, FIRES, GRID_COVERAGE_MIN, PROCESSED_DIR  # noqa: E402
from utils import PAIR_NAMES, fire_year_pairs  # noqa: E402

import block_cv  # noqa: E402
import severity_a480 as sev  # noqa: E402
from severity_a480 import (  # noqa: E402
    COLOURS, GRID_INK, INK, INK_2, LABELS, SURFACE, _fire_label, _resample_ranks, _style, block_ids, boot_weights, ci,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Rules (decision 013)
# ---------------------------------------------------------------------------
HEADLINE_PRODUCTS = sev.HEADLINE_PRODUCTS      # alphaearth, tessera, clay
REFERENCE = "ndvi"                             # ΔNDVI loss, a reference row (not a headline product)
LOW_CLASS = 2                                  # dnbr6 class "Low": harder test A
PARTIAL_RANGE = (0.1, 0.5)                     # burned_frac range of harder test B (lower inclusive)
TESTS = {
    "burned": "Burned (burned_frac ≥ 0.5)",
    "burned_low": "Low-severity burned (dnbr6 mode = Low)",
    "partial": "Partly burned (0.1 ≤ burned_frac < 0.5)",
    "burned_incl_other": "Burned, controls incl. other fires",
}
HEADLINE_TEST = "burned"
HARD_TEST = "burned_low"
MIN_GROUP_N = 10                  # no AUC when either side has fewer tiles
CONTROL_BANDS = [(480, 960), (960, 1440), (1440, np.inf)]   # control distance bands (m) for the floor check
CLEAR_MIN = 0.9                   # Clay clear_frac below this in either year: cloud-affected control (QA only)

OUT_DIR = Path("results/extent_a480")
BLOCK_CV_DIR = Path("results/block_cv")
TRAINED_PRODUCTS = HEADLINE_PRODUCTS + [REFERENCE]

# Same-scene S2 reference (#133; decision 015's indices). Set once in main() by use_reference().
S2A_INDICES = ("nbr", "ndvi")                  # s2a value columns
REFERENCES = {"ndvi": "ΔNDVI (reference)", "s2a_nbr": "S2 ΔNBR (same scene, reference)",
              "s2a_ndvi": "S2 ΔNDVI (same scene, reference)"}
S2A_COVER = False      # add s2a loss columns and require ndvi + s2a coverage in the shared set
EXTRA_COVER: list[str] = []   # products the shared set needs beyond the headline products


def use_reference(reference: str, also_cover_s2a: bool = False) -> None:
    """Switch the reference row to `reference`; an s2a reference (or also_cover_s2a) scores on 015's reduced set."""
    global REFERENCE, S2A_COVER, EXTRA_COVER
    REFERENCE = reference
    S2A_COVER = also_cover_s2a or reference.startswith("s2a_")
    EXTRA_COVER = ["ndvi", "s2a"] if S2A_COVER else []


def ref_label() -> str:
    return REFERENCES[REFERENCE]


# ---------------------------------------------------------------------------
# Per-tile table: #29's cosine distances + #30's extent groups + ΔNDVI
# ---------------------------------------------------------------------------
def index_loss(product: str, column: str, fire_key: str, pre: int, post: int,
               tile_ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """index(pre) − index(post) per tile (grid order), and whether both years pass the coverage filter."""
    vals, ok = [], np.ones(len(tile_ids), bool)
    for year in (pre, post):
        d = pd.read_parquet(sev.product_path(product, fire_key, year), columns=["tile_id", "n_pixels", column])
        if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
            raise ValueError(f"{product} {fire_key} {year}: tiles differ from the grid file")
        vals.append(d[column].to_numpy(float))
        ok &= (d["n_pixels"].to_numpy() >= GRID_COVERAGE_MIN * sev.EXPECTED[product]) & d[column].notna().to_numpy()
    return vals[0] - vals[1], ok


def ndvi_loss(fire_key: str, pre: int, post: int, tile_ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Landsat NDVI(pre) − NDVI(post) per tile (grid order), and whether both years pass the coverage filter."""
    loss, ok = index_loss("ndvi", "ndvi", fire_key, pre, post, tile_ids)
    if block_cv.NDVI_RANGE_SCREEN:  # #95 sensitivity check, opt in (--ndvi-range-screen)
        ok &= ~block_cv.ndvi_out_of_range(fire_key, pre, post)
    return loss, ok


def clay_clear(fire_key: str, pre: int, post: int, tile_ids: np.ndarray) -> np.ndarray | None:
    """min(clear_frac) over the two Clay scenes per tile (QA, decision 003), or None without Clay."""
    out = []
    for year in (pre, post):
        path = sev.product_path("clay", fire_key, year)
        if not path.exists():
            return None
        d = pd.read_parquet(path, columns=["tile_id", "clear_frac"])
        if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
            raise ValueError(f"clay {fire_key} {year}: tiles differ from the grid file")
        out.append(d["clear_frac"].to_numpy(float))
    return np.fmin(*out)


def load_tiles(fire_key: str, pair: tuple[int, int] | None = None) -> pd.DataFrame:
    """One row per grid tile: cos_/ok_ per product (#29), extent groups (#30), ΔNDVI, Clay clear_frac."""
    pre, post = pair if pair is not None else FIRE_YEAR_CONFIG[fire_key]["primary"]
    path = sev.tile_path(fire_key, (pre, post))
    if not path.exists():
        logger.info(f"{path} missing; building it with severity_a480.build_tiles")
        sev.build_tiles(fire_key, (pre, post))
    df = pd.read_parquet(path)
    if (df["pre_year"].iat[0], df["post_year"].iat[0]) != (pre, post):
        raise ValueError(f"{path} is for {df['pre_year'].iat[0]}→{df['post_year'].iat[0]}, not {pre}→{post}")
    return add_groups(df, fire_key)


def add_groups(df: pd.DataFrame, fire_key: str, window: tuple[int, int] | None = None) -> pd.DataFrame:
    """
    Add extent groups, test flags, ΔNDVI loss and Clay clear_frac to a severity_a480 per-tile table (in place).

    window: the [first, last] ignition years whose other MTBS fires disqualify a control
    (004); default the table's own pair. Decision 002 passes the union of the pairs' windows.
    """
    pre, post = int(df["pre_year"].iat[0]), int(df["post_year"].iat[0])
    t = block_cv.tile_table(fire_key, *(window or (pre, post)))
    if not np.array_equal(t["tile_id"].to_numpy(), df["tile_id"].to_numpy()):
        raise ValueError(f"{fire_key}: tile order differs between the per-tile table and tile_table()")
    for c in ("extent_y", "other_fire", "label_ok"):
        df[c] = t[c].to_numpy()
    df.attrs["other_fires"] = t.attrs["other_fires"]

    lab = df["label_ok"].to_numpy(bool)
    burned = df["extent_y"].to_numpy() == 1
    control = df["extent_y"].to_numpy() == 0
    clean_ring = ((df["frac_in_perimeter"] == 0) & (df["dist_to_perimeter_m"] >= block_cv.CONTROL_MIN_DIST_M)).to_numpy()
    other = lab & clean_ring & df["other_fire"].to_numpy(bool)
    df["group"] = np.select([burned, control, other, lab], ["burned", "control", "other_fire", "edge"], "no_label")
    bf = df["burned_frac"].to_numpy(float)
    df["burned_low"] = burned & (df["dnbr6_mode"].to_numpy() == LOW_CLASS)
    df["partial"] = (lab & (df["frac_in_perimeter"].to_numpy() > 0)
                     & (bf >= PARTIAL_RANGE[0]) & (bf < PARTIAL_RANGE[1]))

    tile_ids = df["tile_id"].to_numpy()
    df["cos_ndvi"], df["ok_ndvi"] = ndvi_loss(fire_key, pre, post, tile_ids)
    if S2A_COVER:  # #133: same-scene S2 indices (decision 015), loss = pre − post
        ok_s2a = np.ones(len(df), bool)
        for col in S2A_INDICES:
            df[f"cos_s2a_{col}"], df[f"ok_s2a_{col}"] = index_loss("s2a", col, fire_key, pre, post, tile_ids)
            ok_s2a = ok_s2a & df[f"ok_s2a_{col}"].to_numpy(bool)
        df["ok_s2a"] = ok_s2a
    clear = clay_clear(fire_key, pre, post, tile_ids)
    if clear is not None:
        df["clay_clear_min"] = clear
    return df


def test_masks(df: pd.DataFrame, test: str) -> tuple[np.ndarray, np.ndarray]:
    """(positives, negatives) of one test, before any product coverage filter."""
    g = df["group"].to_numpy()
    neg = g == "control"
    if test == "burned":
        pos = g == "burned"
    elif test == "burned_low":
        pos = df["burned_low"].to_numpy(bool)
    elif test == "partial":
        pos = df["partial"].to_numpy(bool)
    elif test == "burned_incl_other":
        pos, neg = g == "burned", neg | (g == "other_fire")
    else:
        raise ValueError(test)
    return pos, neg


def coverage(df: pd.DataFrame, products: list[str]) -> np.ndarray:
    m = np.ones(len(df), bool)
    for p in products:
        m &= df[f"ok_{p}"].to_numpy(bool)
    return m


def shared_set(df: pd.DataFrame) -> np.ndarray:
    """The shared tile set: every headline product (009), plus EXTRA_COVER (#133's reduced set; empty by default)."""
    return coverage(df, sev.headline_products(df) + EXTRA_COVER)


# ---------------------------------------------------------------------------
# AUC with a spatial block bootstrap
#
# Mann-Whitney AUC from mid-ranks: AUC = (Σ_pos R − n_pos (n_pos + 1) / 2) / (n_pos n_neg),
# ties count half. A resample is a set of copies of each tile (block multinomial counts),
# so the same formula with severity_a480._resample_ranks (exact mid-ranks of the copies)
# gives each resample's AUC without materialising it. Unit weights reproduce
# sklearn.roc_auc_score (checked in check_auc()).
# ---------------------------------------------------------------------------
def boot_auc(scores: dict[str, np.ndarray], y: np.ndarray, blocks: np.ndarray, weights: np.ndarray,
             chunk: int = 100) -> dict[str, np.ndarray]:
    """Bootstrap AUC for each product's scores against y (1 = positive), all on the same resampled blocks."""
    out = {p: [] for p in scores}
    pos = y == 1
    for i in range(0, len(weights), chunk):
        w = weights[i:i + chunk][:, blocks]
        n_pos = (w * pos).sum(1)
        n_neg = (w * ~pos).sum(1)
        with np.errstate(invalid="ignore", divide="ignore"):
            for p, s in scores.items():
                r = _resample_ranks(s, w)
                out[p].append(((w * r * pos).sum(1) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))
    return {p: np.concatenate(v) for p, v in out.items()}


def check_auc(seed: int = 28) -> None:
    """boot_auc with unit weights must equal sklearn's AUC, ties included."""
    rng = np.random.default_rng(seed)
    s = np.round(rng.normal(size=500), 1)  # rounded: plenty of ties
    y = (rng.random(500) < 0.3 + 0.2 * (s > 0)).astype(int)
    got = boot_auc({"x": s}, y, np.arange(500), np.ones((1, 500)))["x"][0]
    want = roc_auc_score(y, s)
    if abs(got - want) > 1e-12:
        raise AssertionError(f"boot_auc {got} != roc_auc_score {want}")


def extent_auc(tiles: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """AUC per fire × test × tile set × product (+ ΔNDVI reference), and AUC(p) − AUC(alphaearth) on shared tiles."""
    rows, delta_rows = [], []
    for fire_key, df in tiles.items():
        products = sev.headline_products(df)
        pair = f"{df['pre_year'].iat[0]}→{df['post_year'].iat[0]}"
        shared = shared_set(df)
        for test in TESTS:
            pos, neg = test_masks(df, test)
            sets = {("shared", tuple(products)): (shared, products),
                    ("shared+ndvi", (REFERENCE,)): (shared & coverage(df, [REFERENCE]), [REFERENCE])}
            sets.update({("own", (p,)): (coverage(df, [p]), [p]) for p in products})
            for (tile_set, _), (cov, group) in sets.items():
                m = (pos | neg) & cov
                d = df[m]
                y = pos[m].astype(int)
                n_pos, n_neg = int(y.sum()), int((1 - y).sum())
                blocks = block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
                n_blocks = int(blocks.max()) + 1 if len(blocks) else 0
                enough = min(n_pos, n_neg) >= MIN_GROUP_N
                x = {p: d[f"cos_{p}"].to_numpy(float) for p in group}
                est = {p: roc_auc_score(y, v) if enough else np.nan for p, v in x.items()}
                boots = (boot_auc(x, y, blocks, boot_weights(n_blocks))
                         if enough and n_blocks >= sev.MIN_BLOCKS else None)
                base = {"fire": fire_key, "pair": pair, "test": test, "tile_set": tile_set, "n_pos": n_pos,
                        "n_neg": n_neg, "n_blocks": n_blocks}
                for p in group:
                    lo, hi = ci(boots[p]) if boots else (np.nan, np.nan)
                    rows.append({**base, "product": p, "auc": est[p], "auc_lo": lo, "auc_hi": hi})
                if tile_set == "shared" and "alphaearth" in group:
                    for p in group:
                        if p == "alphaearth":
                            continue
                        lo, hi = ci(boots[p] - boots["alphaearth"]) if boots else (np.nan, np.nan)
                        delta_rows.append({**base, "product": p, "minus": "alphaearth",
                                           "auc_delta": est[p] - est["alphaearth"], "delta_lo": lo, "delta_hi": hi})
    auc = pd.DataFrame(rows)
    auc["tile_set"] = auc["tile_set"].replace({"shared+ndvi": "shared"})  # ΔNDVI: shared tiles NDVI also covers
    return auc, pd.DataFrame(delta_rows)


def sensitivity_auc(tiles: dict[str, pd.DataFrame], tests: tuple[str, ...] = (HEADLINE_TEST, HARD_TEST),
                    keep: dict[str, np.ndarray] | None = None) -> pd.DataFrame:
    """
    Each sensitivity product against its headline product (severity_a480.SENSITIVITY_PRODUCTS:
    clay_b and clay_event vs clay), on the headline shared tiles that the sensitivity product
    also covers (as severity_a480.sensitivity_r). Rows per fire × test × product (base,
    sensitivity, and sensitivity − base on the same resampled blocks). `keep` optionally
    restricts each fire's tiles further (e.g. a cloud filter).
    """
    rows = []
    for fire_key, df in tiles.items():
        for sens, base in sev.SENSITIVITY_PRODUCTS.items():
            if f"cos_{sens}" not in df.columns or f"cos_{base}" not in df.columns:
                continue
            cov = coverage(df, sev.headline_products(df) + [sens])
            if keep is not None:
                cov = cov & keep[fire_key]
            for test in tests:
                pos, neg = test_masks(df, test)
                m = (pos | neg) & cov
                d = df[m]
                y = pos[m].astype(int)
                n_pos, n_neg = int(y.sum()), int((1 - y).sum())
                blocks = block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
                n_blocks = int(blocks.max()) + 1 if len(blocks) else 0
                enough = min(n_pos, n_neg) >= MIN_GROUP_N
                x = {p: d[f"cos_{p}"].to_numpy(float) for p in (base, sens)}
                est = {p: roc_auc_score(y, v) if enough else np.nan for p, v in x.items()}
                boots = (boot_auc(x, y, blocks, boot_weights(n_blocks))
                         if enough and n_blocks >= sev.MIN_BLOCKS else None)
                b0 = {"fire": fire_key, "sensitivity": sens, "test": test, "n_pos": n_pos, "n_neg": n_neg, "n_blocks": n_blocks}
                for p in (base, sens):
                    lo, hi = ci(boots[p]) if boots else (np.nan, np.nan)
                    rows.append({**b0, "product": p, "auc": est[p], "auc_lo": lo, "auc_hi": hi})
                lo, hi = ci(boots[sens] - boots[base]) if boots else (np.nan, np.nan)
                rows.append({**b0, "product": f"{sens}-{base}", "auc": est[sens] - est[base], "auc_lo": lo,
                             "auc_hi": hi})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Descriptive tables
# ---------------------------------------------------------------------------
def counts(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for fire_key, df in tiles.items():
        products = sev.headline_products(df)
        sets = {"labels only": np.ones(len(df), bool), "shared": shared_set(df),
                **{p: coverage(df, [p]) for p in products + [REFERENCE]}}
        for name, cov in sets.items():
            g = df.loc[cov, "group"]
            rows.append({"fire": fire_key, "coverage": name, "tiles": int(cov.sum()),
                         **{k: int((g == k).sum()) for k in ("burned", "control", "other_fire", "edge", "no_label")},
                         "burned_low": int(df.loc[cov, "burned_low"].sum()), "partial": int(df.loc[cov, "partial"].sum()),
                         "burned_share": float((g == "burned").sum() / max(1, ((g == "burned") | (g == "control")).sum())),
                         "other_fires": "; ".join(df.attrs["other_fires"])})
    return pd.DataFrame(rows)


def _summary_groups(df: pd.DataFrame) -> dict[str, np.ndarray]:
    g = df["group"].to_numpy()
    dist = df["dist_to_perimeter_m"].to_numpy(float)
    out = {"burned": g == "burned", "burned_low": df["burned_low"].to_numpy(bool),
           "partial": df["partial"].to_numpy(bool), "edge": g == "edge", "other_fire": g == "other_fire",
           "control": g == "control"}
    for lo, hi in CONTROL_BANDS:
        name = f"control_{lo}-{'' if np.isinf(hi) else int(hi)}m"
        out[name] = (g == "control") & (dist >= lo) & (dist < hi)
    return out


def group_summary(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Score quartiles per group on the shared tiles (controls also by distance band: the Creek floor check)."""
    rows = []
    for fire_key, df in tiles.items():
        products = sev.headline_products(df)
        shared = shared_set(df)
        for p in products + [REFERENCE]:
            cov = shared & (coverage(df, [p]) if p == REFERENCE else True)
            v = df[f"cos_{p}"].to_numpy(float)
            for name, m in _summary_groups(df).items():
                vv = v[m & cov]
                if not len(vv):
                    continue
                q25, q50, q75 = np.percentile(vv, [25, 50, 75])
                rows.append({"fire": fire_key, "product": p, "group": name, "n": len(vv),
                             "median": q50, "q25": q25, "q75": q75, "q95": np.percentile(vv, 95)})
    return pd.DataFrame(rows)


def clay_cloud(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Clay headline AUC as is, and without controls whose clear_frac < CLEAR_MIN in either scene (QA only)."""
    rows = []
    for fire_key, df in tiles.items():
        if "clay_clear_min" not in df.columns:
            continue
        shared = shared_set(df)
        pos, neg = test_masks(df, HEADLINE_TEST)
        cloudy = df["clay_clear_min"].to_numpy(float) < CLEAR_MIN
        for name, keep in (("as is", np.ones(len(df), bool)), ("cloudy controls dropped", ~(neg & cloudy))):
            m = (pos | neg) & shared & keep
            y = pos[m].astype(int)
            v = df.loc[m, "cos_clay"].to_numpy(float)
            rows.append({"fire": fire_key, "controls": name, "n_pos": int(y.sum()), "n_neg": int((1 - y).sum()),
                         "cloudy_controls": int((neg & cloudy & shared).sum()),
                         "cloudy_control_median_cos": float(np.median(df.loc[neg & cloudy & shared, "cos_clay"]))
                         if (neg & cloudy & shared).any() else np.nan,
                         "auc_clay": roc_auc_score(y, v)})
    return pd.DataFrame(rows)


def trained(block_cv_dir: Path, fires: list[str]) -> pd.DataFrame:
    """Extent AUC from block_cv.py (k = all; LOFO headline, within-fire block CV second). Missing products: logged."""
    rows = []
    for p in TRAINED_PRODUCTS:
        path = block_cv_dir / p / "headline.csv"
        if not path.exists():
            logger.warning(f"no trained extent results for {p} ({path}); run block_cv.py --product {p}")
            continue
        h = pd.read_csv(path)
        for _, r in h[h["fire"].isin(fires + ["median_over_fires"])].iterrows():
            rows.append({"fire": r["fire"], "product": p, "auc_lofo": r["ext_auc_lofo_kall"],
                         "auc_block": r["ext_auc_block_kall"], "source": str(path)})
    return pd.DataFrame(rows)


def headline_md(auc: pd.DataFrame, tr: pd.DataFrame, path: Path) -> None:
    """Poster table: training-free AUC [95% CI] (shared tiles), burned and low-severity, beside trained LOFO AUC."""
    def cell(row) -> str:
        if row is None or pd.isna(row["auc"]):
            return "–"
        txt = f"{row['auc']:.3f}"
        return txt + (f" [{row['auc_lo']:.3f}, {row['auc_hi']:.3f}]" if not pd.isna(row["auc_lo"]) else "")

    products = [p for p in HEADLINE_PRODUCTS + [REFERENCE] if p in set(auc["product"])]
    lines = ["| Fire | Product | Burned vs control | Low-severity burned vs control | Trained, LOFO | Trained, block CV |",
             "|---|---|---|---|---|---|"]
    for fire_key in dict.fromkeys(auc["fire"]):
        for p in products:
            got = {}
            for test in (HEADLINE_TEST, HARD_TEST):
                r = auc[(auc["fire"] == fire_key) & (auc["product"] == p) & (auc["test"] == test)
                        & (auc["tile_set"] == "shared")]
                got[test] = r.iloc[0] if len(r) else None
            t = tr[(tr["fire"] == fire_key) & (tr["product"] == p)] if len(tr) else tr
            lofo = f"{t['auc_lofo'].iat[0]:.3f}" if len(t) else "–"
            blk = f"{t['auc_block'].iat[0]:.3f}" if len(t) else "–"
            n = got[HEADLINE_TEST]
            label = LABELS.get(p, ref_label())
            lines.append(f"| {FIRE_YEAR_CONFIG[fire_key]['label']} | {label} | {cell(got[HEADLINE_TEST])}"
                         f"{'' if n is None else f' (n = {n.n_pos:,} / {n.n_neg:,})'} | {cell(got[HARD_TEST])} "
                         f"| {lofo} | {blk} |")
    lines += ["",
              "Training-free: ROC AUC of primary-pair cosine distance (ΔNDVI: NDVI loss), shared tile set, 95% spatial",
              "block bootstrap (5.76 km blocks; none below 10 blocks). n = burned / control tiles. Trained: logistic",
              "on the difference vector (k = all), mean of per-fold AUCs, from block_cv.py (decision 004)."]
    if S2A_COVER:
        lines += ["",
                  f"#133 (talk only): reference row = {ref_label()}, loss = pre − post. Every row on decision 015's",
                  "reduced set: the three embeddings, Landsat NDVI and both s2a indices (S2 NBR, NDVI on Clay's",
                  "recipe A scenes) cover the tile in both years. No trained rows in this run."]
    path.write_text("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
REF_COLOUR = INK_2   # ΔNDVI reference: neutral ink, hollow marker, never a categorical slot


def fig_auc(auc: pd.DataFrame, tr: pd.DataFrame, path: Path) -> None:
    """AUC per fire × product: training-free burned, training-free low-severity, trained LOFO (three panels)."""
    import matplotlib.pyplot as plt

    fires = list(dict.fromkeys(auc["fire"]))
    products = [p for p in HEADLINE_PRODUCTS if p in set(auc["product"])] + [REFERENCE]
    panels = [("Training-free: burned vs control", HEADLINE_TEST), ("Training-free: low-severity burned vs control",
              HARD_TEST), ("Trained (logistic, leave-one-fire-out)", None)]
    shared = auc[auc["tile_set"] == "shared"]
    lows = [shared[shared["test"].isin([HEADLINE_TEST, HARD_TEST])][["auc", "auc_lo"]].min().min()]
    if len(tr):
        lows.append(tr["auc_lofo"].min())
    xmin = max(0.5, np.floor((np.nanmin(lows) - 0.01) * 50) / 50)

    fig, axes = plt.subplots(1, 3, figsize=(12, 0.9 + 0.85 * len(fires)), sharey=True, facecolor=SURFACE)
    step = 0.18
    for ax, (title, test) in zip(axes, panels):
        _style(ax)
        ax.grid(axis="y", visible=False)
        for k, p in enumerate(products):
            off = ((len(products) - 1) / 2 - k) * step
            colour = COLOURS.get(p, REF_COLOUR)
            for i, fire_key in enumerate(fires):
                yy = len(fires) - 1 - i + off
                if test is None:
                    t = tr[(tr["fire"] == fire_key) & (tr["product"] == p)] if len(tr) else tr
                    if not len(t):
                        continue
                    val, lo, hi = t["auc_lofo"].iat[0], np.nan, np.nan
                else:
                    r = shared[(shared["fire"] == fire_key) & (shared["product"] == p) & (shared["test"] == test)]
                    if not len(r) or pd.isna(r["auc"].iat[0]):
                        continue
                    val, lo, hi = r[["auc", "auc_lo", "auc_hi"]].iloc[0]
                if not pd.isna(lo):
                    ax.plot([lo, hi], [yy, yy], color=colour, linewidth=2, solid_capstyle="round")
                ref = p == REFERENCE
                ax.scatter([val], [yy], s=38, zorder=3, linewidths=1.6 if ref else 2,
                           color=SURFACE if ref else colour, edgecolors=colour if ref else SURFACE,
                           label=(LABELS.get(p, ref_label()) if i == 0 else None))
        ax.set_xlim(xmin, 1.0)
        ax.set_title(title, fontsize=9, color=INK, loc="left")
        ax.set_xlabel("ROC AUC", fontsize=8, color=INK_2)
    head = shared[(shared["test"] == HEADLINE_TEST) & (shared["product"] == "alphaearth")].set_index("fire")
    axes[0].set_yticks(range(len(fires)))
    axes[0].set_yticklabels([f"{_fire_label(f)}\n{int(head.loc[f, 'n_pos']):,} / {int(head.loc[f, 'n_neg']):,}"
                             for f in reversed(fires)], fontsize=8, color=INK)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, fontsize=8, frameon=False, loc="upper right", ncol=len(products))
    fig.suptitle("Burned vs unburned separability of primary-pair change (n = burned / control tiles, shared set)\n"
                 "95% spatial block bootstrap, 5.76 km blocks; no interval below 10 blocks (Marshall); "
                 "trained: mean of per-fold AUCs", fontsize=9, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


GROUP_ORDER = [("burned", "Burned"), ("burned_low", "Low\nburned"), ("partial", "Partly\nburned"),
               ("edge", "Edge"), ("other_fire", "Other\nfire"), ("control_480-960m", "Ctrl\n< 1 km"),
               ("control_960-1440m", "Ctrl\n1–1.4"), ("control_1440-m", "Ctrl\n> 1.4")]


def fig_groups(tiles: dict[str, pd.DataFrame], path: Path) -> None:
    """Cosine distance by group (shared tiles): product (rows) × fire (columns), boxes = quartiles."""
    import matplotlib.pyplot as plt

    fires = list(tiles)
    products = [p for p in HEADLINE_PRODUCTS if all(f"cos_{p}" in df.columns for df in tiles.values())]
    fig, axes = plt.subplots(len(products), len(fires), figsize=(3.8 * len(fires), 2.9 * len(products)),
                             squeeze=False, facecolor=SURFACE)
    for j, fire_key in enumerate(fires):
        df = tiles[fire_key]
        shared = shared_set(df)
        groups = _summary_groups(df)
        shown = [(k, name) for k, name in GROUP_ORDER if int((groups[k] & shared).sum()) >= MIN_GROUP_N]
        for i, p in enumerate(products):
            ax = axes[i][j]
            _style(ax)
            ax.grid(axis="x", visible=False)
            data = [df.loc[groups[k] & shared, f"cos_{p}"].to_numpy() for k, _ in shown]
            bp = ax.boxplot(data, widths=0.55, showfliers=False, patch_artist=True,
                            medianprops=dict(color=INK, linewidth=1.5),
                            whiskerprops=dict(color=INK_2, linewidth=0.8), capprops=dict(color=INK_2, linewidth=0.8))
            for box, (k, _) in zip(bp["boxes"], shown):
                burnedish = k in ("burned", "burned_low", "partial")
                box.set(facecolor=COLOURS[p] if burnedish else GRID_INK, alpha=0.8, edgecolor=SURFACE)
            ax.set_xticks(range(1, len(shown) + 1))
            ax.set_xticklabels([f"{name}\n{int((groups[k] & shared).sum()):,}" for k, name in shown], fontsize=6)
            if i == 0:
                ax.set_title(_fire_label(fire_key), fontsize=10, color=INK, loc="left", fontweight="bold")
            if j == 0:
                ax.set_ylabel(f"{LABELS[p]}\ncosine distance", fontsize=9, color=INK)
    fig.suptitle("Cosine distance by extent group, shared tiles (n below each box; boxes = quartiles, whiskers = "
                 f"1.5 IQR; groups with ≥ {MIN_GROUP_N} tiles). Ctrl = clean controls by distance to the perimeter (km)",
                 fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Burned vs unburned extent metrics on the a480 grid (#28).")
    parser.add_argument("--fire", nargs="+", choices=list(FIRES), default=list(FIRES))
    parser.add_argument("--pair", choices=list(PAIR_NAMES), default="primary",
                        help="year pair (decision 002); a fire-year pair needs its own --out-dir")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--block-cv-dir", type=Path, default=BLOCK_CV_DIR,
                        help="block_cv.py results (trained metric); from a worktree, point at the main checkout's")
    parser.add_argument("--no-figures", action="store_true")
    parser.add_argument("--ndvi-range-screen", action="store_true",
                        help="#95 sensitivity check: drop tiles whose NDVI tile mean is outside [−1, 1] in either "
                             "year from the ΔNDVI reference; needs its own --out-dir")
    parser.add_argument("--reference", choices=list(REFERENCES), default=REFERENCE,
                        help="#133: the reference row's index; s2a_nbr / s2a_ndvi = same-scene S2 (decision 015), "
                             "scored on 015's reduced set; needs --out-dir extent_a480_s2a*")
    parser.add_argument("--also-cover", nargs="+", choices=["s2a"], default=[],
                        help="#133: score every row on 015's reduced set (embeddings + Landsat NDVI + s2a) with "
                             "the Landsat reference; needs --out-dir extent_a480_s2a*")
    args = parser.parse_args()
    primary = args.pair == "primary"
    if not primary and args.out_dir.resolve() == OUT_DIR.resolve():
        parser.error(f"--pair {args.pair}: {OUT_DIR} holds the primary-pair headline; pass another --out-dir")
    use_reference(args.reference, "s2a" in args.also_cover)
    if S2A_COVER:  # #133: talk only, never a headline folder
        if not args.out_dir.name.startswith("extent_a480_s2a"):
            parser.error("--reference s2a_* / --also-cover s2a: --out-dir must be a folder named extent_a480_s2a* (#133)")
        if not primary or args.ndvi_range_screen:
            parser.error("--reference s2a_* / --also-cover s2a: primary pair only, without --ndvi-range-screen (#133)")
    if args.ndvi_range_screen:
        if "ndvi_screen" not in args.out_dir.name:  # never a headline folder
            parser.error("--ndvi-range-screen: --out-dir must be a folder named *ndvi_screen* (#95)")
        block_cv.use_ndvi_screen()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    check_auc()
    fires = [f for f in args.fire if args.pair in fire_year_pairs(FIRE_YEAR_CONFIG[f])]
    if skipped := sorted(set(args.fire) - set(fires)):
        logger.info(f"{args.pair} equals the primary pair at {skipped}; skipped")
    tiles = {f: load_tiles(f, fire_year_pairs(FIRE_YEAR_CONFIG[f])[args.pair]) for f in fires}
    auc, delta = extent_auc(tiles)
    cnt = counts(tiles)
    groups = group_summary(tiles)
    cloud = clay_cloud(tiles)
    full = primary and not S2A_COVER  # #133 runs: training-free rows on the reduced set only
    sens = sensitivity_auc(tiles) if full else pd.DataFrame()  # sensitivity products: primary pair only
    tr = trained(args.block_cv_dir, fires) if full else pd.DataFrame()  # block_cv.py: primary pairs only

    auc.to_csv(args.out_dir / "auc.csv", index=False)
    delta.to_csv(args.out_dir / "auc_delta.csv", index=False)
    cnt.to_csv(args.out_dir / "counts.csv", index=False)
    groups.to_csv(args.out_dir / "group_summary.csv", index=False)
    if len(cloud):
        cloud.to_csv(args.out_dir / "clay_cloud.csv", index=False)
    if len(sens):
        sens.to_csv(args.out_dir / "sensitivity_auc.csv", index=False)
    tr.to_csv(args.out_dir / "trained.csv", index=False)
    headline_md(auc, tr, args.out_dir / "headline.md")

    pd.set_option("display.width", 220)
    print("\nTiles per group (labels only, then the shared set):")
    print(cnt[cnt["coverage"].isin(["labels only", "shared"])].drop(columns="other_fires").round(3).to_string(index=False))
    print("\nTraining-free AUC, shared tiles:")
    s = auc[auc["tile_set"] == "shared"]
    print(s.pivot_table(index=["fire", "test"], columns="product", values="auc", sort=False).round(4).to_string())
    print("\nAUC(product) − AUC(alphaearth), shared tiles, 95% CI:")
    print(delta[["fire", "test", "product", "auc_delta", "delta_lo", "delta_hi"]].round(4).to_string(index=False))
    print("\nOwn tiles minus shared tiles, max |ΔAUC|:")
    own = auc[auc["tile_set"] == "own"].merge(s, on=["fire", "test", "product"], suffixes=("_own", "_shared"))
    print(f"{(own['auc_own'] - own['auc_shared']).abs().max():.4f}")
    if len(cloud):
        print("\nClay, cloud-affected controls:")
        print(cloud.round(4).to_string(index=False))
    print("\n" + (args.out_dir / "headline.md").read_text())

    if not args.no_figures:
        import matplotlib

        matplotlib.use("Agg")
        fig_dir = args.out_dir / "figures"
        fig_dir.mkdir(parents=True, exist_ok=True)
        fig_auc(auc, tr, fig_dir / "extent_auc.png")
        fig_groups(tiles, fig_dir / "group_distributions.png")
    logger.info(f"Wrote {args.out_dir}/")


if __name__ == "__main__":
    main()
