"""
block_cv.py — difference vector → PCA(k) → linear model, under spatial block CV (#30, decision 004).

For one product (any per-tile parquet in the a480 contract, decision 001) and each
fire's primary year pair:

  features   d = x_post − x_pre per tile, where x is the tile mean ("mean", the
             `embedding` column) or the mean plus decision 005's per-dimension
             std, min and max ("mean+stats", 4× the dimensions).
  model      StandardScaler → PCA(k) → Ridge (severity) or LogisticRegression (extent),
             all fitted inside each training fold. The penalty is chosen by an
             inner CV of the same kind on the training fold only.
  severity   target dnbr_mean on inside-perimeter tiles; R², RMSE and Pearson r.
  extent     burned (burned_frac >= 0.5) vs clean control (outside the perimeter,
             >= 480 m from it, not on another MTBS fire in the pre-to-post window); AUC.
  schemes    block   GroupKFold over square blocks of b × b tiles, block = (ix // b, iy // b)
                     on the global lattice (stratified by class for extent)
             random  plain (stratified) KFold over tiles, the inflated reference
             lofo    train on four fires, test on the fifth (inner CV leaves one
                     training fire out)

Tiles enter only if the product passes the coverage filter in both years
(n_pixels >= 0.9 × expected) and the labels do (n_valid >= 231; burned_frac not NaN).

The block size b = 12 tiles (5.76 km) covers the range of the severity model's
residual autocorrelation at four of five fires (decision 004); `--variogram`
redraws the raw dNBR variograms.

Outputs (results/block_cv/{product}/, gitignored):
  scores.csv        one row per task × features × scheme × fire × k × repeat
  folds.csv         tiles (and burned / control) per outer fold, block scheme
  summary.csv       scores averaged over repeats
  k_sweep.png       score vs k, per fire and leave-one-fire-out
  cv_gap.png        random CV vs block CV vs leave-one-fire-out, the same models
  headline.csv      per fire: headline k (all) beside k = 10; severity R² and r, extent AUC
  k_comparison.csv  every k, summarised over fires (LOFO median / mean R², r; within-fire median R²)
  block_size.{csv,png}  score vs block side b (mean features; k = all and k = 10)
  variogram.csv, variogram_fit.csv, variogram.png (with --variogram)
  parts/            checkpoints: {fire}_{scores,folds,curve}.parquet and lofo_scores.parquet,
                    each saved as soon as it is done (#69)

The headline is leave-one-fire-out (summary.csv, fire = mean_over_fires); within-fire
block CV is secondary.

Usage (from the project root):
  python src/analysis/block_cv.py --product alphaearth              # full sweep
  python src/analysis/block_cv.py --product alphaearth --variogram  # also re-derive block size
  python src/analysis/block_cv.py --product alphaearth --fires camp_fire --repeats 1
  python src/analysis/block_cv.py --product clay --resume           # after a crash: reuse saved parts

Splitting a slow product (Clay: ~10 h in one process) over processes gives the same files:
  python src/analysis/block_cv.py --product clay --stage within --fires dixie_fire &
  python src/analysis/block_cv.py --product clay --stage within --fires creek_fire hermits_peak_fire marshall_fire camp_fire &
  python src/analysis/block_cv.py --product clay --stage lofo &
  wait; python src/analysis/block_cv.py --product clay --resume     # joins the parts, writes every output
"""
import argparse
import logging
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyogrio
import shapely
from scipy.optimize import curve_fit
from scipy.stats import pearsonr
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import mean_squared_error, r2_score, roc_auc_score
from sklearn.model_selection import GroupKFold, KFold, StratifiedGroupKFold, StratifiedKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import (  # noqa: E402
    EXPECTED_N_PIXELS,
    FIRE_EVENT_IDS,
    FIRE_YEAR_CONFIG,
    FIRES,
    GRID_COVERAGE_MIN,
    GRID_CRS,
    GRID_TILE_SIZE_M,
    INTERIM_DIR,
    MTBS_PERIMETERS,
    PROCESSED_DIR,
)
from grid import block_tiles as level_block_tiles, coverage_ok, label_min_valid, load_grid  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

OUT_ROOT = Path("results/block_cv")

# Label rules (decisions 001 and 007, #22 handoff)
LABEL_MIN_VALID = 231          # 0.9 × 256 MTBS pixels
BURNED_FRAC_MIN = 0.5          # extent: burned
CONTROL_MIN_DIST_M = 480       # extent: clean control, at least one tile from the perimeter
MTBS_PERIMETERS_CRS = "EPSG:4269"  # the MTBS perimeter shapefile's CRS (NAD83 geographic)

# Model sweep (decision 004)
BLOCK_TILES = 12               # b: block side 480·b = 5.76 km, from the severity residual variogram (decision 004)
BLOCK_SIZE_CURVE = (1, 2, 4, 8, 12, 16, 25)   # b values for the score-vs-block-size curve
HEADLINE_K = "all"             # headline: ridge / logistic on every dimension (decision 004)
COMPARE_K = 10                 # reported beside the headline in headline.csv and the block-size curve
K_VALUES = (3, 5, 10, 20, "all")   # "all" = every component (no reduction), a reference
N_FOLDS = 5
N_INNER = 3
RIDGE_ALPHAS = np.logspace(-2, 6, 9)  # LOFO picks up to 1e5 (a 1e8 probe found no larger optimum)
EDGE_WARN_SHARE = 0.5              # warn when the penalty grid binds in more folds than this
EDGE_GAIN_TOL = 1e-3               # "binds": the edge value beats its neighbour by more than this (R² or AUC)
LOGIT_CS = np.logspace(-5, 2, 8)   # TESSERA Camp extent picks down to 1e-4 (a 1e-6 probe found no smaller optimum)
TASKS = ("severity", "extent")
FEATURE_SETS = ("mean", "mean+stats")


LEVEL = GRID_TILE_SIZE_M  # grid level in m; use_level() switches it (decision 018, #104)


def use_level(level: int) -> None:
    """Point product and label files, the label filter, coverage and the block size at another
    grid level. use_level(480) restores the defaults exactly."""
    global LEVEL, LABEL_MIN_VALID, BLOCK_TILES
    LEVEL = level
    LABEL_MIN_VALID = 231 if level == GRID_TILE_SIZE_M else label_min_valid(level)
    BLOCK_TILES = 12 if level == GRID_TILE_SIZE_M else level_block_tiles(level)


NDVI_RANGE_SCREEN = False  # #95 sensitivity check, opt in with use_ndvi_screen(); off = every accepted rule


def use_ndvi_screen(on: bool = True) -> None:
    """
    Treat a tile as not covered by Landsat NDVI when its NDVI tile mean lies outside [−1, 1] in
    either year of the pair (#95; gotcha "a480 NDVI has values outside [−1, 1]"). A sensitivity
    check only: no accepted rule uses it. use_ndvi_screen(False) restores the default.
    """
    global NDVI_RANGE_SCREEN
    NDVI_RANGE_SCREEN = on


def ndvi_out_of_range(fire_key: str, pre: int, post: int) -> np.ndarray:
    """Per tile (grid order): the NDVI tile mean is outside [−1, 1] in `pre` or `post`. NaN is in range."""
    out = None
    for year in (pre, post):
        v = pd.read_parquet(product_path("ndvi", fire_key, year), columns=["ndvi"])["ndvi"].to_numpy(float)
        bad = np.abs(v) > 1
        out = bad if out is None else out | bad
    return out


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def product_path(product: str, fire_key: str, year: int) -> Path:
    return PROCESSED_DIR / product / f"{fire_key}_{year}_a{LEVEL}.parquet"


def base_column(columns) -> str:
    """The value column of a product file: `embedding` for embeddings, else the scalar (e.g. `ndvi`)."""
    if "embedding" in columns:
        return "embedding"
    stats = [c for c in columns if c.endswith("_std")]
    if len(stats) != 1:
        raise ValueError(f"cannot find the value column among {list(columns)}")
    return stats[0].removesuffix("_std")


def _as_matrix(series: pd.Series) -> np.ndarray:
    """A list column (or scalar column) as a float64 matrix; null rows become NaN rows."""
    if series.dtype != object:
        return series.to_numpy(dtype=float)[:, None]
    ok = series.notna().to_numpy()
    d = len(series[ok].iloc[0])
    out = np.full((len(series), d), np.nan)
    out[ok] = np.stack(series[ok].to_numpy()).astype(float)
    return out


def load_product(product: str, fire_key: str, year: int, feature_set: str,
                 column: str | None = None) -> tuple[pd.DataFrame, np.ndarray]:
    """
    (tile_id + n_pixels frame, feature matrix) for one product file, rows in grid order.
    `column` picks the value column of a file with several (s2a: `nbr` or `ndvi`, decision 015).
    """
    path = product_path(product, fire_key, year)
    if not path.exists():
        raise FileNotFoundError(path)
    df = pd.read_parquet(path)
    base = column or base_column(df.columns)
    cols = [base] if feature_set == "mean" else [base, f"{base}_std", f"{base}_min", f"{base}_max"]
    X = np.hstack([_as_matrix(df[c]) for c in cols])
    keep = ["tile_id", "n_pixels"] + (["n_nan_patches"] if LEVEL != GRID_TILE_SIZE_M and "n_nan_patches" in df else [])
    return df[keep].reset_index(drop=True), X


def other_fire_tiles(fire_key: str, pre: int, post: int, grid) -> tuple[np.ndarray, list[str]]:
    """
    Tiles that overlap another MTBS perimeter whose ignition year is in [pre, post].
    Embeddings see that fire's change, so these cannot be clean controls (#22 handoff).
    """
    bounds = shapely.box(*grid.to_crs(MTBS_PERIMETERS_CRS).total_bounds)
    perims = pyogrio.read_dataframe(MTBS_PERIMETERS, bbox=bounds.bounds,
                                    columns=["Event_ID", "Incid_Name", "Ig_Date"])
    year = pd.to_datetime(perims["Ig_Date"]).dt.year
    own = perims["Event_ID"].str.lower() == FIRE_EVENT_IDS[fire_key].lower()
    perims = perims[year.between(pre, post) & ~own].to_crs(GRID_CRS)
    if perims.empty:
        return np.zeros(len(grid), bool), []
    hit = np.zeros(len(grid), bool)
    names = []
    tree = shapely.STRtree(grid.geometry.to_numpy())
    for _, p in perims.iterrows():
        idx = tree.query(p.geometry, predicate="intersects")
        idx = idx[shapely.area(shapely.intersection(grid.geometry.to_numpy()[idx], p.geometry)) > 0]
        if len(idx):
            hit[idx] = True
            names.append(f"{p['Incid_Name']} {pd.Timestamp(p['Ig_Date']).year} ({len(idx)})")
    return hit, names



def tile_table(fire_key: str, pre: int, post: int) -> pd.DataFrame:
    """Grid + MTBS labels + extent / severity groups for one fire and year pair (no product yet)."""
    grid = load_grid(fire_key, LEVEL)
    labels = pd.read_parquet(INTERIM_DIR / "mtbs" / f"{fire_key}_severity_a{LEVEL}.parquet")
    t = grid.drop(columns="geometry").merge(labels, on="tile_id", how="left", validate="1:1")
    t["fire_key"] = fire_key
    other, names = other_fire_tiles(fire_key, pre, post, grid)
    t["other_fire"] = other
    t.attrs["other_fires"] = names

    label_ok = (t["in_raster"].fillna(False).astype(bool) & (t["n_valid"] >= LABEL_MIN_VALID)
                & t["burned_frac"].notna())
    t["label_ok"] = label_ok
    t["severity_ok"] = label_ok & t["inside_perimeter"]
    burned = label_ok & (t["burned_frac"] >= BURNED_FRAC_MIN)
    control = (label_ok & (t["frac_in_perimeter"] == 0) & (t["dist_to_perimeter_m"] >= CONTROL_MIN_DIST_M)
               & ~t["other_fire"])
    t["extent_y"] = np.where(burned, 1.0, np.where(control, 0.0, np.nan))
    return t


def change_data(product: str, fire_key: str, pre: int, post: int, feature_set: str, t: pd.DataFrame | None = None,
                column: str | None = None):
    """
    Tile table with `product_ok` (covered in both years), and the difference matrix post − pre.
    Pass a `tile_table()` result as `t` to reuse it across products (a copy is returned), and
    `column` to pick one value column of a multi-column product (see `load_product`).
    """
    t = tile_table(fire_key, pre, post) if t is None else t.copy()
    a, Xa = load_product(product, fire_key, pre, feature_set, column)
    b, Xb = load_product(product, fire_key, post, feature_set, column)
    if not (a["tile_id"].equals(t["tile_id"]) and b["tile_id"].equals(t["tile_id"])):
        raise ValueError(f"{product} {fire_key}: product rows are not in grid order")
    if LEVEL == GRID_TILE_SIZE_M:
        need = GRID_COVERAGE_MIN * EXPECTED_N_PIXELS[product]
        cov = (a["n_pixels"].to_numpy() >= need) & (b["n_pixels"].to_numpy() >= need)
    else:  # decision 018 (Clay: 90% of each tile's own patch count)
        nan = lambda d: d["n_nan_patches"].to_numpy() if "n_nan_patches" in d else None
        cov = (coverage_ok(product, a["n_pixels"].to_numpy(), nan(a), LEVEL)
               & coverage_ok(product, b["n_pixels"].to_numpy(), nan(b), LEVEL))
    D = Xb - Xa
    cov &= np.isfinite(D).all(axis=1)
    if product == "ndvi" and NDVI_RANGE_SCREEN:  # #95, opt in
        cov &= ~ndvi_out_of_range(fire_key, pre, post)
    t["product_ok"] = cov
    return t, D


def primary_pair(fire_key: str) -> tuple[int, int]:
    return FIRE_YEAR_CONFIG[fire_key]["primary"]


# ---------------------------------------------------------------------------
# Block size: variogram of dNBR
# ---------------------------------------------------------------------------
def lattice_variogram(ix: np.ndarray, iy: np.ndarray, v: np.ndarray, max_lag: int) -> pd.DataFrame:
    """
    Empirical semivariogram on the tile lattice: every pair of tiles, binned by
    centre distance in whole tiles (bin h covers [h − 0.5, h + 0.5) tiles).
    Uses array shifts over all offsets up to max_lag, so it is exact and fast.
    """
    x0, y0 = ix.min(), iy.min()
    W, H = ix.max() - x0 + 1, iy.max() - y0 + 1
    A = np.full((H + max_lag, W + 2 * max_lag), np.nan)
    A[iy - y0, ix - x0 + max_lag] = v
    core = A[:H, max_lag:max_lag + W]
    nb = max_lag + 1
    sq, cnt = np.zeros(nb), np.zeros(nb)
    for dy in range(0, max_lag + 1):
        for dx in range(-max_lag, max_lag + 1):
            if dy == 0 and dx <= 0:  # count each pair once
                continue
            h = int(round(np.hypot(dx, dy)))
            if h > max_lag:
                continue
            shifted = A[dy:dy + H, max_lag + dx:max_lag + dx + W]
            d = core - shifted
            ok = np.isfinite(d)
            sq[h] += (d[ok] ** 2).sum()
            cnt[h] += ok.sum()
    lag = np.arange(nb)
    keep = cnt > 0
    return pd.DataFrame({"lag_tiles": lag[keep], "lag_m": lag[keep] * GRID_TILE_SIZE_M,
                         "gamma": sq[keep] / (2 * cnt[keep]), "pairs": cnt[keep].astype(int)})


def _exponential(h, nugget, psill, a):
    return nugget + psill * (1 - np.exp(-3 * h / a))  # a = practical range (95% of sill)


def fit_range(vg: pd.DataFrame) -> dict:
    h, g, w = vg["lag_m"].to_numpy(float), vg["gamma"].to_numpy(), vg["pairs"].to_numpy(float)
    p0 = [g[0] * 0.5, g.max() - g[0] * 0.5, h[len(h) // 3]]
    (nug, psill, a), _ = curve_fit(_exponential, h, g, p0=p0, sigma=1 / np.sqrt(w),
                                   bounds=([0, 0, 1], [np.inf, np.inf, 10 * h.max()]), maxfev=20000)
    return {"nugget": nug, "psill": psill, "range_m": a, "sill": nug + psill}


def variogram(fires: list[str], out_dir: Path, max_lag: int = 60) -> pd.DataFrame:
    """dNBR variogram per fire, for the extent set (ring) and the severity set (inside)."""
    rows, curves = [], []
    for fire_key in fires:
        pre, post = primary_pair(fire_key)
        t = tile_table(fire_key, pre, post)
        for subset, mask in [("ring", t["label_ok"]), ("inside", t["severity_ok"])]:
            s = t[mask]
            vg = lattice_variogram(s["ix"].to_numpy(), s["iy"].to_numpy(), s["dnbr_mean"].to_numpy(), max_lag)
            vg = vg[vg["lag_tiles"] >= 1]
            fit = fit_range(vg)
            rows.append({"fire": fire_key, "subset": subset, "n_tiles": int(mask.sum()), **fit,
                         "range_tiles": fit["range_m"] / GRID_TILE_SIZE_M})
            curves.append(vg.assign(fire=fire_key, subset=subset))
    res = pd.DataFrame(rows)
    curves = pd.concat(curves)
    curves.to_csv(out_dir / "variogram.csv", index=False)
    res.to_csv(out_dir / "variogram_fit.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharex=True)
    for ax, subset in zip(axes, ["inside", "ring"]):
        for fire_key in fires:
            c = curves[(curves["fire"] == fire_key) & (curves["subset"] == subset)]
            f = res[(res["fire"] == fire_key) & (res["subset"] == subset)].iloc[0]
            line, = ax.plot(c["lag_m"] / 1000, c["gamma"] / f["sill"], ".", ms=3)
            hh = np.linspace(0, c["lag_m"].max(), 200)
            ax.plot(hh / 1000, _exponential(hh, f["nugget"], f["psill"], f["range_m"]) / f["sill"],
                    color=line.get_color(), lw=1,
                    label=f"{FIRE_YEAR_CONFIG[fire_key]['label']}: range {f['range_m'] / 1000:.1f} km")
        ax.set_title(f"dNBR semivariogram, {subset} tiles (normalised by fitted sill)", fontsize=9, loc="left")
        ax.set_xlabel("lag (km)")
        ax.legend(fontsize=7, frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("γ / sill")
    fig.tight_layout()
    fig.savefig(out_dir / "variogram.png", dpi=150)
    plt.close(fig)
    return res


# ---------------------------------------------------------------------------
# Folds and models
# ---------------------------------------------------------------------------
def assign_blocks(ix: np.ndarray, iy: np.ndarray, b: int) -> np.ndarray:
    """Block id from the global lattice, block = (ix // b, iy // b); stable across products and runs."""
    bx, by = np.floor_divide(ix, b), np.floor_divide(iy, b)
    return bx.astype(np.int64) * 1_000_003 + by.astype(np.int64)


def block_splits(task: str, n: int, y, groups, seed: int):
    """
    Up to n grouped folds, never more than there are blocks. For extent, also no
    more than the blocks holding each class, and every test fold must hold both
    burned and control tiles (decision 001); reshuffle until it does.
    Marshall is the binding case: 8 extent blocks, only 4 with burned tiles.
    """
    blocks = pd.DataFrame({"g": groups, "y": y})
    n = min(n, blocks["g"].nunique())
    if task == "severity":
        return list(GroupKFold(max(2, n), shuffle=True, random_state=seed).split(np.zeros(len(y)), y, groups))
    per_block = blocks.groupby("g")["y"].agg(["min", "max"])
    n = max(2, min(n, int((per_block["max"] == 1).sum()), int((per_block["min"] == 0).sum())))
    for attempt in range(50):
        cv = StratifiedGroupKFold(n, shuffle=True, random_state=seed + 1000 * attempt)
        splits = list(cv.split(np.zeros(len(y)), y, groups))
        if all(len(np.unique(y[te])) == 2 and len(np.unique(y[tr])) == 2 for tr, te in splits):
            return splits
    raise RuntimeError(f"no {n}-fold block split with both classes in every fold")


def outer_splits(task: str, scheme: str, y, groups, seed: int):
    if scheme == "block":
        return block_splits(task, N_FOLDS, y, groups, seed)
    if scheme == "random":
        cv = (StratifiedKFold(N_FOLDS, shuffle=True, random_state=seed) if task == "extent"
              else KFold(N_FOLDS, shuffle=True, random_state=seed))
        return list(cv.split(np.zeros(len(y)), y))
    raise ValueError(scheme)


def inner_splits(task: str, scheme: str, y, groups, seed: int):
    """Inner CV of the same kind as the outer one (lofo: leave one training fire out)."""
    if scheme == "lofo":
        n = len(np.unique(groups))
        return list(GroupKFold(n).split(np.zeros(len(y)), y, groups))
    if scheme == "block":
        return block_splits(task, N_INNER, y, groups, seed)
    cv = (StratifiedKFold(N_INNER, shuffle=True, random_state=seed) if task == "extent"
          else KFold(N_INNER, shuffle=True, random_state=seed))
    return list(cv.split(np.zeros(len(y)), y))


class Reducer:
    """
    StandardScaler → PCA, fitted once at the largest k; smaller k are the leading columns (PCA nests).
    The first `keep` columns are standardised but left out of the PCA and come first in the output,
    so a model on [kept columns, PC1…PCk] keeps them whole at any k (#31: ΔNDVI + embedding PCs).
    """

    def __init__(self, X: np.ndarray, keep: int = 0):
        self.keep = keep
        self.scaler = StandardScaler().fit(X)
        self.pca = PCA(svd_solver="full").fit(self.scaler.transform(X)[:, keep:])

    def transform(self, X: np.ndarray) -> np.ndarray:
        Z = self.scaler.transform(X)
        return np.hstack([Z[:, :self.keep], self.pca.transform(Z[:, self.keep:])])


def _fit_predict(task: str, penalty: float, Ztr, ytr, Zte) -> np.ndarray:
    if task == "severity":
        return Ridge(alpha=penalty).fit(Ztr, ytr).predict(Zte)
    m = LogisticRegression(C=penalty, max_iter=2000).fit(Ztr, ytr)
    return m.decision_function(Zte)


def best_penalty(task: str, scores: np.ndarray) -> int:
    """
    Index of the best inner-CV score. Ties go to the least regularisation: the smallest
    ridge alpha, the largest logistic C. AUC is often identical at every C (always, for a
    1-d feature such as ΔNDVI); taking the most regularised value then shrinks the scores
    to fold-specific intercepts, and the pooled out-of-fold AUC breaks (Camp ΔNDVI 0.99 → 0.78).
    """
    if not np.isfinite(scores).any():
        logger.info("%s: no inner fold gives a score; using the middle of the penalty grid", task)
        return len(scores) // 2
    ties = np.flatnonzero(scores >= np.nanmax(scores) - 1e-9)
    return int(ties[0] if task == "severity" else ties[-1])


def edge_share(task: str, chosen) -> float:
    """Share of folds whose chosen penalty is the smallest or largest value in the grid."""
    grid = RIDGE_ALPHAS if task == "severity" else LOGIT_CS
    return float(np.isin(np.asarray(chosen), [grid[0], grid[-1]]).mean())


def warn_edge(task: str, chosen, gains, what: str) -> tuple[float, float]:
    """
    (share of folds on a grid edge, share where the edge also beats its neighbour by > EDGE_GAIN_TOL).
    Only the second means the optimum may lie outside the grid; an edge that ties its neighbour
    (e.g. AUC saturated at every C, or ridge alpha 0.01 ≈ 0 with thousands of tiles) does not.
    """
    share = edge_share(task, chosen)
    binding = float(np.mean([g > EDGE_GAIN_TOL for g in gains]))
    if binding > EDGE_WARN_SHARE:
        logger.warning("%s: penalty grid binds in %.0f%% of folds (%s; gains %s); the optimum may lie outside "
                       "the grid", what, 100 * binding, ", ".join(f"{c:g}" for c in chosen),
                       ", ".join(f"{g:.4f}" for g in gains))
    return share, binding


def _score(task: str, y, pred) -> float:
    return r2_score(y, pred) if task == "severity" else roc_auc_score(y, pred)


def _k_list(d: int) -> list:
    return [k for k in K_VALUES if k == "all" or k < d]


def curve_ks(d: int) -> list:
    """k values for the block-size curve: the headline and COMPARE_K (if the product has more dimensions)."""
    return list(dict.fromkeys([HEADLINE_K] + ([COMPARE_K] if COMPARE_K < d else [])))


def cv_predict(task: str, X, y, groups, scheme: str, seed: int, splits=None, ks=None, keep: int = 0):
    """
    Out-of-fold predictions for every k. PCA and the scaler are fitted on each
    training fold only; the penalty is picked per fold and per k by inner CV.
    The first `keep` columns bypass the PCA and enter every model (k counts PCs only).
    Returns {k: (oof predictions, chosen penalties, edge gains)} and the outer splits. The edge
    gain is how much the chosen penalty beat its neighbour in the inner CV when it sits on a grid
    edge (0 otherwise); a gain of 0 at an edge is a tie (argmax takes the first value).
    """
    penalties = RIDGE_ALPHAS if task == "severity" else LOGIT_CS
    if splits is None:
        splits = outer_splits(task, scheme, y, groups, seed)
    ks = [k for k in (ks or K_VALUES) if k in _k_list(X.shape[1] - keep)]
    oof = {k: np.full(len(y), np.nan) for k in ks}
    chosen = {k: [] for k in ks}
    gains = {k: [] for k in ks}
    for tr, te in splits:
        # inner CV: one reducer per inner split, every k and penalty on top
        inner = inner_splits(task, scheme, y[tr], groups[tr], seed)
        inner_sum = {k: np.zeros(len(penalties)) for k in ks}
        inner_n = {k: np.zeros(len(penalties)) for k in ks}
        for itr, ite in inner:
            red = Reducer(X[tr][itr], keep)
            Ztr, Zte = red.transform(X[tr][itr]), red.transform(X[tr][ite])
            for k in ks:
                kk = Ztr.shape[1] if k == "all" else keep + k
                for j, p in enumerate(penalties):
                    pred = _fit_predict(task, p, Ztr[:, :kk], y[tr][itr], Zte[:, :kk])
                    sc = _score(task, y[tr][ite], pred)
                    if np.isfinite(sc):  # R² is undefined on a 1-tile inner test fold (Marshall, big blocks)
                        inner_sum[k][j] += sc
                        inner_n[k][j] += 1
        red = Reducer(X[tr], keep)
        Ztr, Zte = red.transform(X[tr]), red.transform(X[te])
        for k in ks:
            kk = Ztr.shape[1] if k == "all" else keep + k
            with np.errstate(invalid="ignore", divide="ignore"):
                sc = inner_sum[k] / inner_n[k]
            j = best_penalty(task, sc)
            oof[k][te] = _fit_predict(task, penalties[j], Ztr[:, :kk], y[tr], Zte[:, :kk])
            chosen[k].append(penalties[j])
            gain = (sc[0] - sc[1]) if j == 0 else (sc[-1] - sc[-2]) if j == len(sc) - 1 else 0.0
            gains[k].append(float(gain) if np.isfinite(gain) else 0.0)
    return {k: (oof[k], chosen[k], gains[k]) for k in ks}, splits


def metrics(task: str, y, pred, splits) -> dict:
    """
    Severity: R², RMSE and r on the pooled out-of-fold predictions. Extent: `auc` is the
    mean of the per-fold AUCs, because each fold's logistic model has its own intercept and
    scale, and pooling their scores before ranking understates discrimination (Forman and
    Scholz 2010); `auc_pooled` is kept for reference. Under LOFO each test fire is one
    model, so the two are equal. `fold_sd` is the spread of the per-fold score.
    """
    per_fold = [_score(task, y[te], pred[te]) for _, te in splits if task == "severity" or len(np.unique(y[te])) == 2]
    out = {"fold_sd": float(np.std(per_fold)) if len(per_fold) > 1 else np.nan}
    if task == "severity":
        out |= {"r2": r2_score(y, pred), "rmse": float(np.sqrt(mean_squared_error(y, pred))),
                "r": pearsonr(y, pred).statistic}
    else:
        out |= {"auc": float(np.mean(per_fold)), "auc_pooled": roc_auc_score(y, pred)}
    return out


def task_rows(t: pd.DataFrame, task: str) -> tuple[np.ndarray, np.ndarray]:
    """Row mask and target for a task, on tiles that pass both coverage filters."""
    if task == "severity":
        m = (t["product_ok"] & t["severity_ok"]).to_numpy()
        return m, t["dnbr_mean"].to_numpy(float)
    y = t["extent_y"].to_numpy()
    m = t["product_ok"].to_numpy() & np.isfinite(y)
    return m, y


def fold_report(task, y, blocks, splits, fire, feature_set, seed) -> list[dict]:
    rows = []
    for i, (_, te) in enumerate(splits):
        r = {"task": task, "fire": fire, "features": feature_set, "repeat": seed, "fold": i,
             "test_tiles": len(te), "test_blocks": len(np.unique(blocks[te]))}
        if task == "extent":
            r |= {"test_burned": int((y[te] == 1).sum()), "test_control": int((y[te] == 0).sum())}
        rows.append(r)
    return rows


# ---------------------------------------------------------------------------
# Sweep
# ---------------------------------------------------------------------------
# Camp 2018→2019 median cosine distance, clean burned (frac_in_perimeter == 1) vs clean control,
# from the #20 (AlphaEarth) and #21 (TESSERA v1.1) handoffs
REFERENCE_COSINE = {"alphaearth": (0.145, 0.020), "tessera": (0.173, 0.032)}


def reference_check(product: str) -> None:
    """Reproduce a product's handoff reference number, which checks the join and pair logic."""
    if product not in REFERENCE_COSINE:
        logger.info("No reference number for %s; skipping the reference check", product)
        return
    want_b, want_c = REFERENCE_COSINE[product]
    t = tile_table("camp_fire", 2018, 2019)
    _, Xa = load_product(product, "camp_fire", 2018, "mean")
    _, Xb = load_product(product, "camp_fire", 2019, "mean")
    cos = 1 - (Xa * Xb).sum(1) / (np.linalg.norm(Xa, axis=1) * np.linalg.norm(Xb, axis=1))
    burned = (t["frac_in_perimeter"] >= 1 - 1e-9).to_numpy()
    control = ((t["frac_in_perimeter"] == 0) & (t["dist_to_perimeter_m"] >= 480)).to_numpy()
    mb, mc = np.nanmedian(cos[burned]), np.nanmedian(cos[control])
    logger.info("Reference check, %s Camp 2018→2019 cosine distance: burned %.3f (n=%d), control %.3f (n=%d); "
                "expected %.3f / %.3f", product, mb, burned.sum(), mc, control.sum(), want_b, want_c)
    if abs(mb - want_b) > 0.001 or abs(mc - want_c) > 0.001:
        raise RuntimeError("Reference check failed: the join or pair logic is off")


def fire_tasks(product: str, fire_key: str, b: int, feature_sets=FEATURE_SETS):
    """Yield (task, feature_set, X, y, ix, iy, tile_ids, info) for one fire, in the sweep's order."""
    pre, post = primary_pair(fire_key)
    for feature_set in feature_sets:
        t, D = change_data(product, fire_key, pre, post, feature_set)
        if feature_set == FEATURE_SETS[0]:
            logger.info("%s %d→%d: other MTBS fires in the window: %s", fire_key, pre, post,
                        ", ".join(t.attrs["other_fires"]) or "none")
        for task in TASKS:
            m, y = task_rows(t, task)
            X, y = D[m], y[m]
            ix, iy = t["ix"].to_numpy()[m], t["iy"].to_numpy()[m]
            info = {"product": product, "task": task, "features": feature_set, "fire": fire_key,
                    "pre": pre, "post": post, "n_tiles": len(y), "n_blocks": len(np.unique(assign_blocks(ix, iy, b))),
                    "block_tiles": b, "n_dims": X.shape[1]}
            if task == "extent":
                info |= {"n_burned": int((y == 1).sum()), "n_control": int((y == 0).sum())}
            yield task, feature_set, X, y, ix, iy, t["tile_id"].to_numpy()[m], info


def within_fire(product: str, fire_key: str, b: int, repeats: int) -> tuple[list, list, list]:
    """Block and random CV on one fire, and the score-vs-block-size curve: (score rows, fold rows, curve rows)."""
    rows, folds, curve = [], [], []
    for task, feature_set, X, y, ix, iy, _tiles, info in fire_tasks(product, fire_key, b):
        blocks = assign_blocks(ix, iy, b)
        for scheme in ("block", "random"):
            for seed in range(repeats):
                res, splits = cv_predict(task, X, y, blocks, scheme, seed)
                if scheme == "block":
                    folds += fold_report(task, y, blocks, splits, fire_key, feature_set, seed)
                for k, (pred, chosen, gains) in res.items():
                    edge, binding = warn_edge(task, chosen, gains,
                                              f"{fire_key} {task} {feature_set} {scheme} k={k} rep {seed}")
                    rows.append(info | {"scheme": scheme, "k": str(k), "repeat": seed, "n_folds": len(splits),
                                        "penalty_median": float(np.median(chosen)), "penalty_at_edge": edge,
                                        "penalty_binding": binding,
                                        **metrics(task, y, pred, splits)})
        if feature_set == "mean":  # score vs block size, one k
            for bb in BLOCK_SIZE_CURVE:
                g = assign_blocks(ix, iy, bb)
                for seed in range(repeats):
                    res, splits = cv_predict(task, X, y, g, "block", seed, ks=curve_ks(X.shape[1]))
                    for kc, (pred, *_) in res.items():
                        curve.append(info | {"block_tiles": bb, "n_blocks": len(np.unique(g)),
                                             "n_folds": len(splits), "k": str(kc), "repeat": seed,
                                             **metrics(task, y, pred, splits)})
        logger.info("%s %s %s: n=%d, %d blocks done", fire_key, task, feature_set, len(y), info["n_blocks"])
    return rows, folds, curve


def lofo_scores(product: str, fires: list[str], b: int) -> list:
    """
    Leave one fire out: each fire is the test set once; scores are on that fire. Training drops
    every tile on the test fire's grid (Camp and Dixie share 127 tiles). One feature set at a time,
    so only one set of pooled matrices is in memory (4,096 columns for Clay mean + stats).
    """
    rows = []
    for feature_set in FEATURE_SETS:
        pooled = {}  # task → list of per-fire (fire, X, y, tile_ids)
        for fire_key in fires:
            for task, _fs, X, y, _ix, _iy, tiles, _info in fire_tasks(product, fire_key, b, [feature_set]):
                pooled.setdefault(task, []).append((fire_key, X, y, tiles))
        for task in TASKS:
            parts = pooled.pop(task)
            X = np.vstack([p[1] for p in parts])
            y = np.concatenate([p[2] for p in parts])
            tiles = np.concatenate([p[3] for p in parts])
            fire_ids = np.concatenate([[i] * len(p[2]) for i, p in enumerate(parts)])
            del parts
            splits = []
            for i, fire_key in enumerate(fires):
                on_test_grid = np.isin(tiles, load_grid(fire_key, LEVEL)["tile_id"].to_numpy())
                tr = np.flatnonzero((fire_ids != i) & ~on_test_grid)
                if (fire_ids != i).sum() != len(tr):
                    logger.info("lofo %s %s, test %s: %d training tiles on the test grid dropped",
                                task, feature_set, fire_key, (fire_ids != i).sum() - len(tr))
                splits.append((tr, np.flatnonzero(fire_ids == i)))
            res, _ = cv_predict(task, X, y, fire_ids, "lofo", 0, splits=splits)
            edge = {k: warn_edge(task, chosen, gains, f"lofo {task} {feature_set} k={k}")
                    for k, (_, chosen, gains) in res.items()}
            for i, fire_key in enumerate(fires):
                te = splits[i][1]
                for k, (pred, chosen, _) in res.items():
                    m = metrics(task, y[te], pred[te], [(None, np.arange(len(te)))])
                    rows.append({"product": product, "task": task, "features": feature_set, "fire": fire_key,
                                 "n_tiles": len(te), "n_dims": X.shape[1], "scheme": "lofo", "k": str(k),
                                 "repeat": 0, "penalty_median": chosen[i], "penalty_at_edge": edge[k][0],
                                 "penalty_binding": edge[k][1], **m})
            logger.info("lofo %s %s done", task, feature_set)
    return rows


def fit_apply(task: str, X_train: np.ndarray, y_train: np.ndarray, fire_ids_train: np.ndarray, X_test: np.ndarray,
              ks=None, keep: int = 0) -> dict:
    """
    Train on a list of fires and predict on another (decision 014: train on the five, test once on each
    held-out fire). The model is the leave-one-fire-out model of `lofo_scores`: one outer split whose
    training side is every row of X_train and whose test side is X_test, so the scaler, PCA and the
    final fit see the training fires only and the inner CV leaves one training fire out at a time
    (`fire_ids_train`). Test targets are never read. The caller drops training tiles that lie on the
    test fire's grid, as `lofo_scores` does.
    Returns {k: (predictions for X_test, chosen penalty, edge gain)}.
    """
    n_tr = len(y_train)
    X = np.vstack([X_train, X_test])
    y = np.concatenate([np.asarray(y_train, float), np.full(len(X_test), np.nan)])
    groups = np.concatenate([fire_ids_train, np.full(len(X_test), -1)])
    tr, te = np.arange(n_tr), np.arange(n_tr, len(y))
    res, _ = cv_predict(task, X, y, groups, "lofo", 0, splits=[(tr, te)], ks=ks, keep=keep)
    return {k: (pred[te], chosen[0], gains[0]) for k, (pred, chosen, gains) in res.items()}


# ---------------------------------------------------------------------------
# Checkpoints (#69): each fire's within-fire results and the LOFO results are saved
# under out_dir/parts/ as soon as they are done, so a crash loses one piece, not the run.
# --stage within / lofo computes pieces only (several processes can share the work);
# --resume reuses pieces already saved; the default stage then writes every output.
# ---------------------------------------------------------------------------
PART_KINDS = ("scores", "folds", "curve")


def part_path(out_dir: Path, piece: str, kind: str = "scores") -> Path:
    return out_dir / "parts" / f"{piece}_{kind}.parquet"


def _save_part(df: pd.DataFrame, path: Path) -> None:
    """Write to a temporary name, then rename: a crash mid-write never leaves a file that looks done."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)


def _load_part(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    if "k" in df:
        df["k"] = df["k"].astype(str)
    return df


def compute_parts(product: str, fires: list[str], b: int, repeats: int, out_dir: Path, stage: str,
                  resume: bool) -> None:
    if stage in ("all", "within"):
        for fire_key in fires:
            paths = [part_path(out_dir, fire_key, kind) for kind in PART_KINDS]
            if resume and all(p.exists() for p in paths):
                logger.info("%s: within-fire part saved earlier; reused (--resume)", fire_key)
                continue
            for data, p in zip(within_fire(product, fire_key, b, repeats), paths):
                _save_part(pd.DataFrame(data), p)
            logger.info("%s: within-fire part saved (%s)", fire_key, paths[0].parent)
    if stage in ("all", "lofo") and len(fires) > 2:
        p = part_path(out_dir, "lofo")
        if resume and p.exists():
            logger.info("lofo: part saved earlier; reused (--resume)")
        else:
            _save_part(pd.DataFrame(lofo_scores(product, fires, b)), p)
            logger.info("lofo: part saved (%s)", p)


def assemble(product: str, fires: list[str], b: int, repeats: int, out_dir: Path) -> pd.DataFrame:
    """Join the saved parts in fire order (within-fire, then LOFO) into scores.csv, folds.csv, block_size.csv."""
    got = {kind: [] for kind in PART_KINDS}
    for fire_key in fires:
        for kind in PART_KINDS:
            p = part_path(out_dir, fire_key, kind)
            if not p.exists():
                raise SystemExit(f"Missing part {p}: run --stage within for {fire_key} first")
            got[kind].append(_load_part(p))
        s = got["scores"][-1]
        if (set(s["product"]) != {product} or set(s["block_tiles"]) != {b}
                or set(s["repeat"]) != set(range(repeats))):
            raise SystemExit(f"Part {fire_key} was run with other settings (product, --block-tiles or --repeats)")
    if len(fires) > 2:
        p = part_path(out_dir, "lofo")
        if not p.exists():
            raise SystemExit(f"Missing part {p}: run --stage lofo first")
        lofo = _load_part(p)
        if list(dict.fromkeys(lofo["fire"])) != list(fires) or set(lofo["product"]) != {product}:
            raise SystemExit(f"LOFO part was run on other fires or another product: {sorted(set(lofo['fire']))}")
        got["scores"].append(lofo)

    scores = pd.concat(got["scores"], ignore_index=True)
    scores.to_csv(out_dir / "scores.csv", index=False)
    bad = scores[scores["penalty_binding"] > EDGE_WARN_SHARE]
    if len(bad):
        logger.warning("Penalty grid binds in > %.0f%% of folds for %d of %d score rows:\n%s", 100 * EDGE_WARN_SHARE,
                       len(bad), len(scores),
                       bad.groupby(["task", "scheme"]).size().rename("rows").to_string())
    else:
        logger.info("Penalty grid: binds in > %.0f%% of folds for no score row (edge ties are not counted)",
                    100 * EDGE_WARN_SHARE)
    pd.concat(got["folds"], ignore_index=True).to_csv(out_dir / "folds.csv", index=False)
    pd.concat(got["curve"], ignore_index=True).to_csv(out_dir / "block_size.csv", index=False)
    return scores


def sweep(product: str, fires: list[str], b: int, repeats: int, out_dir: Path, resume: bool = False) -> pd.DataFrame:
    """Every within-fire and LOFO score for one product (saved piece by piece), then scores/folds/block_size.csv."""
    compute_parts(product, fires, b, repeats, out_dir, "all", resume)
    return assemble(product, fires, b, repeats, out_dir)


def summarise(scores: pd.DataFrame, out_dir: Path) -> pd.DataFrame:
    keys = ["task", "features", "scheme", "fire", "k"]
    num = [c for c in ["n_tiles", "n_blocks", "n_folds", "r2", "rmse", "r", "auc", "auc_pooled", "fold_sd"]
           if c in scores]
    s = scores.groupby(keys, sort=False)[num].mean().reset_index()
    # across fires, unweighted (Marshall counts as one fire like the others). The median is
    # reported beside the mean because one small fire can dominate a mean of R².
    per_fire = s.copy()
    for how in ("mean", "median"):
        over = per_fire.groupby(["task", "features", "scheme", "k"], sort=False)[num].agg(how).reset_index()
        over["fire"] = f"{how}_over_fires"
        s = pd.concat([s, over[s.columns]], ignore_index=True)
    s.to_csv(out_dir / "summary.csv", index=False)
    headline_tables(s, out_dir)
    return s


def headline_tables(s: pd.DataFrame, out_dir: Path) -> None:
    """
    headline.csv: per fire, mean features, the headline k beside COMPARE_K: severity R² and r
    (leave-one-fire-out, block, random) and extent AUC. R² and r are both reported because dNBR's
    scale differs between ecosystems: r measures transfer, R² transfer plus recalibration.
    k_comparison.csv: every k, summarised over fires.
    """
    m = s[s["features"] == "mean"].copy()
    ks = [k for k in dict.fromkeys([str(HEADLINE_K), str(COMPARE_K)]) if k in set(m["k"])]
    cols = {}
    for k in ks:
        for scheme in ("lofo", "block", "random"):
            sev = m[(m["task"] == "severity") & (m["scheme"] == scheme) & (m["k"] == k)].set_index("fire")
            ext = m[(m["task"] == "extent") & (m["scheme"] == scheme) & (m["k"] == k)].set_index("fire")
            cols[f"sev_r2_{scheme}_k{k}"] = sev["r2"]
            cols[f"sev_r_{scheme}_k{k}"] = sev["r"]
            cols[f"ext_auc_{scheme}_k{k}"] = ext["auc"]
    pd.DataFrame(cols).to_csv(out_dir / "headline.csv")

    rows = []
    for k in dict.fromkeys(m["k"]):
        d = m[m["k"] == k].set_index(["task", "scheme", "fire"])
        get = lambda task, scheme, fire, col: d.loc[(task, scheme, fire), col] if (task, scheme, fire) in d.index else np.nan
        rows.append({"k": k,
                     "lofo_sev_r2_median": get("severity", "lofo", "median_over_fires", "r2"),
                     "lofo_sev_r2_mean": get("severity", "lofo", "mean_over_fires", "r2"),
                     "lofo_sev_r_median": get("severity", "lofo", "median_over_fires", "r"),
                     "block_sev_r2_median": get("severity", "block", "median_over_fires", "r2"),
                     "lofo_ext_auc_median": get("extent", "lofo", "median_over_fires", "auc"),
                     **{f"lofo_sev_r2_{f}": get("severity", "lofo", f, "r2")
                        for f in dict.fromkeys(m["fire"]) if f in FIRE_YEAR_CONFIG}})
    pd.DataFrame(rows).to_csv(out_dir / "k_comparison.csv", index=False)


def plot_block_size(out_dir: Path) -> None:
    c = pd.read_csv(out_dir / "block_size.csv")
    rnd = pd.read_csv(out_dir / "scores.csv")
    kc = str(HEADLINE_K) if str(HEADLINE_K) in set(c["k"].astype(str)) else str(c["k"].iloc[0])
    c = c[c["k"].astype(str) == kc]
    rnd = rnd[(rnd["scheme"] == "random") & (rnd["features"] == "mean") & (rnd["k"].astype(str) == kc)]
    fires = list(dict.fromkeys(c["fire"]))
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
    for ax, (task, metric) in zip(axes, [("severity", "r2"), ("extent", "auc")]):
        for i, fire in enumerate(fires):
            d = c[(c["task"] == task) & (c["fire"] == fire)].groupby("block_tiles")[metric].mean()
            ax.plot(d.index * GRID_TILE_SIZE_M / 1000, d.values, "-o", ms=3, color=f"C{i}",
                    label=FIRE_YEAR_CONFIG[fire]["label"])
            r = rnd[(rnd["task"] == task) & (rnd["fire"] == fire)][metric].mean()
            ax.plot([0], [r], "s", ms=4, color=f"C{i}", mfc="none")
        ax.axvline(BLOCK_TILES * GRID_TILE_SIZE_M / 1000, color="#888", lw=0.8, ls="--")
        ax.set_xlabel("block side (km); open square at 0 = random CV; dashed = chosen b")
        ax.set_title(f"{task}: {'AUC' if metric == 'auc' else 'R²'} vs block size (mean features, k = {kc})",
                     fontsize=9, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(out_dir / "block_size.png", dpi=150)
    plt.close(fig)


def plot_k_sweep(s: pd.DataFrame, out_dir: Path) -> None:
    fires = [f for f in dict.fromkeys(s["fire"]) if f in FIRE_YEAR_CONFIG]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharex=True)
    for row, (task, metric) in enumerate([("severity", "r2"), ("extent", "auc")]):
        for col, scheme in enumerate(["block", "lofo"]):
            ax = axes[row, col]
            for fire in fires:
                for fs, ls in zip(FEATURE_SETS, ["-", "--"]):
                    d = s[(s["task"] == task) & (s["scheme"] == scheme) & (s["fire"] == fire) & (s["features"] == fs)]
                    if d.empty:
                        continue
                    ax.plot(d["k"], d[metric], ls, marker="o", ms=3,
                            color=f"C{fires.index(fire)}",
                            label=FIRE_YEAR_CONFIG[fire]["label"] if fs == "mean" else None)
            ax.set_title(f"{task}: {metric.upper() if metric == 'auc' else 'R²'}, "
                         f"{'block CV within fire' if scheme == 'block' else 'leave-one-fire-out'}",
                         fontsize=9, loc="left")
            ax.spines[["top", "right"]].set_visible(False)
            ax.set_xlabel("PCA components k (solid = mean, dashed = mean + stats)")
    axes[0, 0].legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(out_dir / "k_sweep.png", dpi=150)
    plt.close(fig)


def plot_cv_gap(s: pd.DataFrame, out_dir: Path, k: str = str(HEADLINE_K)) -> None:
    fires = [f for f in dict.fromkeys(s["fire"]) if f in FIRE_YEAR_CONFIG]
    fig, axes = plt.subplots(1, 3, figsize=(15, 3.8))
    for ax, (task, metric) in zip(axes, [("severity", "r2"), ("severity", "r"), ("extent", "auc")]):
        d = s[(s["task"] == task) & (s["features"] == "mean") & (s["k"] == k)]
        x = np.arange(len(fires))
        for j, (scheme, colour) in enumerate([("random", "#bbbbbb"), ("block", "#3a6ea5"), ("lofo", "#c4553a")]):
            v = [d[(d["fire"] == f) & (d["scheme"] == scheme)][metric].mean() for f in fires]
            bars = ax.bar(x + (j - 1) * 0.27, v, 0.27, color=colour,
                          label={"random": "random CV", "block": "block CV", "lofo": "other fires"}[scheme])
            ax.bar_label(bars, fmt="%.2f", fontsize=6)
        ax.set_xticks(x, [FIRE_YEAR_CONFIG[f]["label"].replace(" Fire", "") for f in fires], fontsize=8)
        name = {"auc": "AUC", "r2": "R²", "r": "Pearson r"}[metric]
        ax.set_title(f"{task}: {name} (mean features, k = {k})", fontsize=9, loc="left")
        if metric == "auc":
            ax.set_ylim(0.5, 1.0)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(out_dir / "cv_gap.png", dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Difference vector → PCA → linear model under spatial block CV.")
    parser.add_argument("--product", default="alphaearth", help="Folder under data/processed/ (a480 contract).")
    parser.add_argument("--fires", nargs="+", choices=list(FIRES), default=list(FIRES))
    parser.add_argument("--block-tiles", type=int, default=BLOCK_TILES, help="Block side b in tiles.")
    parser.add_argument("--repeats", type=int, default=3, help="Fold shuffles per CV scheme.")
    parser.add_argument("--variogram", action="store_true", help="Recompute the dNBR variogram (block size).")
    parser.add_argument("--variogram-only", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--stage", choices=["all", "within", "lofo"], default="all",
                        help="within / lofo: compute and save only those parts (for parallel processes); "
                             "all: every part, then every output.")
    parser.add_argument("--resume", action="store_true", help="Reuse parts already saved in OUT_DIR/parts/.")
    args = parser.parse_args()

    out_dir = args.out_dir or OUT_ROOT / args.product
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.variogram or args.variogram_only:
        res = variogram(args.fires, out_dir)
        logger.info("dNBR variogram ranges:\n%s", res.round(2).to_string(index=False))
        if args.variogram_only:
            return
    if args.block_tiles is None:
        raise SystemExit("No block size: set BLOCK_TILES or pass --block-tiles")
    reference_check(args.product)
    if args.stage != "all":
        if args.stage == "lofo" and len(args.fires) <= 2:
            raise SystemExit("--stage lofo needs at least three fires")
        compute_parts(args.product, args.fires, args.block_tiles, args.repeats, out_dir, args.stage, args.resume)
        return
    scores = sweep(args.product, args.fires, args.block_tiles, args.repeats, out_dir, args.resume)
    s = summarise(scores, out_dir)
    plot_k_sweep(s, out_dir)
    k = str(HEADLINE_K) if str(HEADLINE_K) in set(s["k"]) else s["k"].iloc[0]
    plot_cv_gap(s, out_dir, k=k)
    plot_block_size(out_dir)
    logger.info("Wrote %s", out_dir)


if __name__ == "__main__":
    main()
