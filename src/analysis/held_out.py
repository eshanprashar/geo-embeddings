"""
held_out.py — the held-out fires (decision 014, #86): train on the five, test once on each.

Rules: 014 (evaluation) and 017 (run plan, tile sets, how agreement is read), on top of 004
(trained models), 009 (severity metrics), 011 (beyond NDVI), 013 (extent metrics) and 015
(same-scene S2 ΔNBR baseline). This script sets no rule, k, penalty grid, feature set, mask or
tile filter of its own: each comes from the five-fire script whose functions it calls.

  Training-free  severity_a480.build_tiles(write=False) + extent_a480.add_groups for each held-out
                 fire, then severity_a480.severity_r and extent_a480.extent_auc: cosine-distance r
                 and AUC (burned, harder tests A and B) on shared and own tiles, with paired
                 differences against AlphaEarth.
  Trained (004)  Difference vector → StandardScaler → PCA → Ridge (severity) / logistic (extent),
                 fitted once on the five fires (block_cv.fit_apply: the inner CV leaves one training
                 fire out, as in LOFO) and applied to each held-out fire. Training tiles are each
                 product's own tiles at the five, as in block_cv.py's LOFO. Scored on the held-out
                 fire's shared set (headline, with paired differences) and on its own tiles (a check).
                 ΔNDVI is a reference row on the shared tiles NDVI also covers (013). Mean features;
                 k = all is the headline, with k = 10 beside it.
  Beyond NDVI    beyond_ndvi.py's models A (baseline alone), E (embedding alone) and B (baseline +
  (011, 015)     embedding), fitted on the five fires' shared set for that baseline and applied to
                 the held-out fire's shared set. Δr = r(B) − r(A) is the transfer gain; ΔR² is
                 reported beside it. Both come with paired block-bootstrap CIs. Baselines: Landsat
                 ΔNDVI (011) and, where `s2a` exists, the same-scene S2 ΔNBR (015).
  Readout (017)  For each fire, compared with the five-fire results:
                 (a) severity r, TESSERA and Clay minus AlphaEarth;
                 (b) extent AUC minus AlphaEarth;
                 (c) the sign of Δr over each baseline.

A product with no files at a held-out fire is reported there as "not available" (014 drop rule).
Training drops any tile on the held-out fire's grid, as LOFO does.

Outputs (results/held_out/ only; the script refuses any other directory):
  products.csv               which products and baselines each held-out fire has
  counts.csv                 extent groups per fire before and after each coverage filter (013)
  class_counts.csv           inside-perimeter tiles per MTBS dnbr6 class after each coverage filter (#84)
  severity_r.csv / severity_delta_r.csv     training-free r, and r(p) − r(AlphaEarth) (009)
  auc.csv / auc_delta.csv                   training-free AUC, and AUC(p) − AUC(AlphaEarth) (013)
  trained.csv / trained_delta.csv           trained R², r, RMSE and AUC, and paired differences (004)
  beyond_ndvi.csv            A, E and B per baseline, Δr and ΔR² with paired CIs, NDVI observation counts (011, 015)
  readout.csv                the replication readout (014 rule 6, 017)
  headline.md                every table above that the poster and decision 014's Results section need
  held_out.png               severity r, extent AUC and Δr per held-out fire against the five-fire range
  run_log.csv                one row per held-out run: time, commit, products, rerun reason
  check.csv                  --check only: five-fire numbers recomputed by this script vs the saved results

Usage (from the project root):
  python src/analysis/held_out.py --check     # five-fire self-check (~5 min); reads no held-out data
  python src/analysis/held_out.py --dry-run   # load every held-out input; tile and class counts only, no metric
  python src/analysis/held_out.py             # the held-out run: once (014 rule 3, 017)
  python src/analysis/held_out.py --rerun-reason "<bug and the #86 comment that records it>"
"""
import argparse
import datetime as dt
import functools
import logging
import os
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.lines
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import r2_score, roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import FIRE_YEAR_CONFIG, FIRES, HELD_OUT_FIRES  # noqa: E402
from grid import load_grid  # noqa: E402

import beyond_ndvi as bn  # noqa: E402
import block_cv as bcv  # noqa: E402
import extent_a480 as ext  # noqa: E402
import severity_a480 as sev  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

OUT_DIR = Path("results/held_out")
TRAIN_FIRES = list(FIRES)                  # the five (014)
PRODUCTS = sev.HEADLINE_PRODUCTS           # alphaearth, tessera, clay
REFERENCE = ext.REFERENCE                  # ΔNDVI: a trained reference row, as in 013
FEATURES = "mean"                          # 014 rule 1
KS = (str(bcv.HEADLINE_K), str(bcv.COMPARE_K))   # as strings: output keys and the `k` column
FIT_KS = [bcv.HEADLINE_K, bcv.COMPARE_K]          # as block_cv.cv_predict takes them
BASELINES = ("ndvi", "s2a_nbr")            # Landsat ΔNDVI (011) and same-scene S2 ΔNBR (015, #78 handoff)
LARGE_FIRES = bn.LARGE_FIRES               # five-fire comparisons: the four large fires (009 keeps Marshall out)
CHECK_FIRE = "camp_fire"                   # --check test fire: small, and Dixie's grid overlaps it (exercises the drop)
CHECK_TOL = 1e-6
FIVE_FIRE = {                              # read-only five-fire results, for the readout and the figure
    "severity_r": Path("results/severity_a480/severity_r.csv"),
    "severity_delta_r": Path("results/severity_a480/severity_delta_r.csv"),
    "auc": Path("results/extent_a480/auc.csv"),
    "auc_delta": Path("results/extent_a480/auc_delta.csv"),
    "gain_ndvi": Path("results/beyond_ndvi/q2_gain.csv"),
    "gain_s2a_nbr": Path("results/beyond_ndvi_s2a_nbr/q2_gain.csv"),
    "block_cv": Path("results/block_cv"),
}
LABEL = {**sev.LABELS, "ndvi": "ΔNDVI (reference)"}
BASE_LABEL = {"ndvi": "Landsat ΔNDVI", "s2a_nbr": "S2 ΔNBR (same scene)"}
CAMERON_NOTE = ("Cameron Peak's ΔNDVI rests on 2–3 clear Landsat observations per pixel, so its baseline is weaker "
                "than at any other fire and its Δr is an upper bound.")
LANDSAT9_NOTE = ("Landsat 9 is in the NDVI composites of the post years of Moose (2023) and Schneider Springs (2022) "
                 "only; Cameron Peak's pair (2019→2021) is Landsat 8 alone.")
MOOSE_NOTE = "Moose's grid spans UTM zones 11 and 12; TESSERA reads each pixel from its own zone (#83)."

# Replication readout (017): what each held-out fire is compared against.
#   expect "+": the difference should be above 0; "-": below 0; "none": no gain (CI not above 0).
EXPECTATIONS = [
    ("a", "severity r − AlphaEarth", "tessera", None, "+"),
    ("a", "severity r − AlphaEarth", "clay", None, "+"),
    ("b", "extent AUC − AlphaEarth", "tessera", None, "-"),
    ("b", "extent AUC − AlphaEarth", "clay", None, "-"),
    ("c", "Δr over Landsat ΔNDVI", "alphaearth", "ndvi", "none"),
    ("c", "Δr over Landsat ΔNDVI", "tessera", "ndvi", "none"),
    ("c", "Δr over Landsat ΔNDVI", "clay", "ndvi", "+"),
    ("c", "Δr over S2 ΔNBR", "alphaearth", "s2a_nbr", "none"),
    ("c", "Δr over S2 ΔNBR", "tessera", "s2a_nbr", "none"),
    ("c", "Δr over S2 ΔNBR", "clay", "s2a_nbr", "none"),
]
EXPECT_TEXT = {"+": "> 0", "-": "< 0", "none": "no gain (CI not above 0)"}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def check_out_dir(out_dir: Path) -> None:
    root = OUT_DIR.resolve()
    o = out_dir.resolve()
    if o != root and root not in o.parents:
        raise SystemExit(f"held-out results go under {OUT_DIR} only (014 rule 4); got {out_dir}")


def has_files(product: str, fire_key: str) -> bool:
    return all(bcv.product_path(product, fire_key, y).exists() for y in bcv.primary_pair(fire_key))


def products_at(fire_key: str, products: list[str]) -> list[str]:
    return [p for p in products if has_files(p, fire_key)]


@functools.cache
def grid_ids(fire_key: str) -> np.ndarray:
    return load_grid(fire_key)["tile_id"].to_numpy()


def tf_tiles(fire_key: str, products: list[str]) -> pd.DataFrame:
    """severity_a480's per-tile table (cosine distance, labels, ok_ flags) + extent_a480's groups. Writes nothing."""
    t = sev.build_tiles(fire_key, products=products, write=False)
    return ext.add_groups(t, fire_key)


def class_counts(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Inside-perimeter severity tiles per dnbr6_mode class: labels only, each product's own tiles, shared (#84)."""
    rows = []
    for fire_key, df in tiles.items():
        products = sev.headline_products(df)
        sets = {"labels only": [], **{p: [p] for p in products}, "shared": products}
        for name, group in sets.items():
            m = sev.tile_mask(df, group, sev.HEADLINE_SUBSET, sev.HEADLINE_TARGET)
            cls = df.loc[m, "dnbr6_mode"].astype("Int64")
            row = {"fire": fire_key, "tile_set": name, "n": int(m.sum())}
            for c, label in sev.CLASS_NAMES.items():
                if c in (0, 6):
                    continue
                row[label] = int((cls == c).sum())
            row["Unclassified / other"] = int(m.sum()) - sum(v for k, v in row.items() if k not in ("fire", "tile_set", "n"))
            rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Train on some fires, apply to others
# ---------------------------------------------------------------------------
def fit_many(task: str, train: tuple, X_test: dict[str, np.ndarray], ks, keep: int = 0) -> dict:
    """
    train = (X, y, fire_ids, tile_ids) stacked over the training fires. For each test fire, training
    drops tiles on that fire's grid (as LOFO does); test fires with the same training rows share one
    fit. Returns {test fire: {k: (predictions, chosen penalty, edge gain)}}.
    """
    X, y, fid, tiles = train
    masks = {}
    for f in X_test:
        on = np.isin(tiles, grid_ids(f))
        if on.any():
            logger.info("%s, test %s: %d training tiles on the test grid dropped", task, f, int(on.sum()))
        masks[f] = ~on
    out = {}
    for key in dict.fromkeys(m.tobytes() for m in masks.values()):
        fs = [f for f in X_test if masks[f].tobytes() == key]
        rows = masks[fs[0]]
        res = bcv.fit_apply(task, X[rows], y[rows], fid[rows], np.vstack([X_test[f] for f in fs]), ks=ks, keep=keep)
        off = 0
        for f in fs:
            n = len(X_test[f])
            out[f] = {str(k): (pred[off:off + n], pen, gain) for k, (pred, pen, gain) in res.items()}
            off += n
    return out


def stack_train(product: str, fires: list[str]) -> dict:
    """{task: (X, y, fire_ids, tile_ids)} on each training fire's own tiles (block_cv.lofo_scores' rows)."""
    parts = {task: [] for task in bcv.TASKS}
    for i, f in enumerate(fires):
        t, D = bcv.change_data(product, f, *bcv.primary_pair(f), FEATURES)
        for task in bcv.TASKS:
            m, y = bcv.task_rows(t, task)
            parts[task].append((D[m], y[m], np.full(int(m.sum()), i), t["tile_id"].to_numpy()[m]))
    return {task: tuple(np.concatenate([p[j] for p in ps]) if j else np.vstack([p[0] for p in ps]) for j in range(4))
            for task, ps in parts.items()}


def task_valid(t: pd.DataFrame, task: str) -> tuple[np.ndarray, np.ndarray]:
    """Rows that have a label for the task (before any product coverage), and the target."""
    if task == "severity":
        return t["severity_ok"].to_numpy(bool), t["dnbr_mean"].to_numpy(float)
    y = t["extent_y"].to_numpy(float)
    return np.isfinite(y), y


def trained_predictions(avail: dict[str, list[str]], train_fires: list[str], tables: dict[str, pd.DataFrame],
                        products: list[str]) -> tuple[dict, dict]:
    """
    004 models fitted on the training fires, applied to each test fire with the product.
    Returns ({(fire, product, task, k): (full-length predictions, penalty, edge gain)}, {(fire, product): product_ok}).
    """
    preds, ok = {}, {}
    for p in products:
        fires_p = [f for f in tables if p in avail[f]]
        if not fires_p:
            continue
        train = stack_train(p, train_fires)
        test = {}
        for f in fires_p:
            t, D = bcv.change_data(p, f, *bcv.primary_pair(f), FEATURES, t=tables[f])
            ok[(f, p)] = t["product_ok"].to_numpy(bool)
            test[f] = (t, D)
        for task in bcv.TASKS:
            rows = {f: bcv.task_rows(test[f][0], task)[0] for f in fires_p}
            res = fit_many(task, train[task], {f: test[f][1][rows[f]] for f in fires_p}, FIT_KS)
            for f, byk in res.items():
                for k, (pred, pen, gain) in byk.items():
                    full = np.full(len(rows[f]), np.nan)
                    full[rows[f]] = pred
                    preds[(f, p, task, k)] = (full, pen, gain)
        del train, test
        logger.info("trained %s: fitted on %s, applied to %s", p, ", ".join(train_fires), ", ".join(fires_p))
    return preds, ok


# ---------------------------------------------------------------------------
# Scores with block-bootstrap CIs
# ---------------------------------------------------------------------------
def score(task: str, y: np.ndarray, P: dict[str, np.ndarray], ix: np.ndarray, iy: np.ndarray):
    """(base info, {product: {metric: estimate}}, {metric: {product: bootstrap samples}} or None)."""
    if any(np.isnan(v).any() for v in P.values()):
        raise ValueError("a prediction is missing on the scored tiles")
    blocks = sev.block_ids(ix, iy)
    nb = int(blocks.max()) + 1 if len(blocks) else 0
    w = sev.boot_weights(nb) if nb >= sev.MIN_BLOCKS else None
    base = {"n": len(y), "n_blocks": nb}
    if task == "severity":
        est = {p: {"r2": r2_score(y, v), "r": float(stats.pearsonr(y, v)[0]),
                   "rmse": float(np.sqrt(np.mean((y - v) ** 2)))} for p, v in P.items()}
        boots = None if w is None else {"r2": bn.boot_r2(P, y, blocks, w), "r": sev.boot_r(P, y, blocks, w, False)}
        return base, est, boots
    yi = (y == 1).astype(int)
    n_pos, n_neg = int(yi.sum()), int((1 - yi).sum())
    base |= {"n_pos": n_pos, "n_neg": n_neg}
    enough = min(n_pos, n_neg) >= ext.MIN_GROUP_N
    est = {p: {"auc": roc_auc_score(yi, v) if enough else np.nan} for p, v in P.items()}
    boots = {"auc": ext.boot_auc(P, yi, blocks, w)} if enough and w is not None else None
    return base, est, boots


def trained_scores(preds: dict, ok: dict, tables: dict[str, pd.DataFrame],
                   shared: dict[str, np.ndarray]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Trained R², r, RMSE, AUC per fire × task × k × tile set × product, and p − AlphaEarth on the shared set."""
    rows, deltas = [], []
    for f, t in tables.items():
        ix, iy = t["ix"].to_numpy(), t["iy"].to_numpy()
        for task in bcv.TASKS:
            valid, y = task_valid(t, task)
            for k in KS:
                avail = [p for p in PRODUCTS + [REFERENCE] if (f, p, task, k) in preds]
                heads = [p for p in avail if p in PRODUCTS]
                sets = [("shared", heads, valid & shared[f])]
                if REFERENCE in avail:
                    sets.append(("shared", [REFERENCE], valid & shared[f] & ok[(f, REFERENCE)]))
                sets += [("own", [p], valid & ok[(f, p)]) for p in avail]
                for tile_set, group, m in sets:
                    if not group:
                        continue
                    P = {p: preds[(f, p, task, k)][0][m] for p in group}
                    base, est, boots = score(task, y[m], P, ix[m], iy[m])
                    for p in group:
                        _, pen, gain = preds[(f, p, task, k)]
                        _, binding = bcv.warn_edge(task, [pen], [gain], f"held-out {f} {p} {task} k={k}")
                        row = {"fire": f, "task": task, "k": k, "tile_set": tile_set, "product": p, **base,
                               "penalty": pen, "penalty_binding": binding}
                        for metric, v in est[p].items():
                            row[metric] = v
                            if metric in ("r2", "r", "auc"):
                                row[f"{metric}_lo"], row[f"{metric}_hi"] = (sev.ci(boots[metric][p]) if boots
                                                                          else (np.nan, np.nan))
                        rows.append(row)
                    if tile_set == "shared" and "alphaearth" in group:
                        for p in group:
                            if p == "alphaearth":
                                continue
                            row = {"fire": f, "task": task, "k": k, "product": p, "minus": "alphaearth", **base}
                            for metric in est[p]:
                                if metric not in ("r2", "r", "auc"):
                                    continue
                                row[f"d_{metric}"] = est[p][metric] - est["alphaearth"][metric]
                                row[f"d_{metric}_lo"], row[f"d_{metric}_hi"] = (
                                    sev.ci(boots[metric][p] - boots[metric]["alphaearth"]) if boots else (np.nan, np.nan))
                            deltas.append(row)
    return pd.DataFrame(rows), pd.DataFrame(deltas)


# ---------------------------------------------------------------------------
# Beyond NDVI (011, 015)
# ---------------------------------------------------------------------------
def beyond(baseline: str, train_fires: list[str], test_fires: list[str], avail: dict[str, list[str]],
           fit_products: list[str] | None = None) -> pd.DataFrame:
    """Models A, E, B fitted on the training fires' shared set for `baseline`, scored on each test fire."""
    bn.BASELINE, bn.FEATURE_SETS = baseline, (FEATURES,)
    folder = bn.BASELINES[baseline][0]
    cover = [] if baseline == "ndvi" else [folder]
    train_products = bn.products_available(PRODUCTS, train_fires)   # the five-fire shared set's products
    fit_products = fit_products or train_products
    rows, usable = [], []
    for f in test_fires:
        if not (has_files(folder, f) and has_files("ndvi", f)):
            rows.append({"fire": f, "baseline": baseline, "status": f"{folder} not available"})
        elif not all(has_files(folder, g) for g in train_fires):
            rows.append({"fire": f, "baseline": baseline, "status": f"{folder} missing at a training fire"})
        else:
            usable.append(f)
    if not usable:
        return pd.DataFrame(rows)

    parts = []
    for i, f in enumerate(train_fires):
        fd = bn.fire_data(f, train_products, cover)
        m = (fd["t"]["shared_ok"] & fd["t"]["severity_ok"]).to_numpy()
        parts.append((bn.models(fd, m, fit_products), fd["t"]["dnbr_mean"].to_numpy(float)[m],
                      np.full(int(m.sum()), i), fd["t"]["tile_id"].to_numpy()[m]))
        del fd
    y_tr = np.concatenate([p[1] for p in parts])
    fid = np.concatenate([p[2] for p in parts])
    tiles_tr = np.concatenate([p[3] for p in parts])

    test = {}
    for f in usable:
        pf = [p for p in fit_products if p in avail[f]]
        fd = bn.fire_data(f, [p for p in train_products if p in avail[f]], cover)   # shared set: every product there
        m = (fd["t"]["shared_ok"] & fd["t"]["severity_ok"]).to_numpy()
        test[f] = (fd["t"][m].reset_index(drop=True), bn.models(fd, m, pf), pf)
        del fd

    preds = {}
    for name in parts[0][0]:
        X_te = {f: test[f][1][name][0] for f in usable if name in test[f][1]}
        if not X_te:
            continue
        keep = parts[0][0][name][1]
        X_tr = np.vstack([p[0][name][0] for p in parts])
        res = fit_many("severity", (X_tr, y_tr, fid, tiles_tr), X_te, bn.ks_for(name), keep=keep)
        for f, byk in res.items():
            for k, v in byk.items():
                preds[(f, name, k)] = v
        del X_tr
        logger.info("beyond NDVI (%s): %s done", baseline, name)

    for f in usable:
        d, _, pf = test[f]
        y = d["dnbr_mean"].to_numpy(float)
        blocks = sev.block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
        nb = int(blocks.max()) + 1 if len(blocks) else 0
        w = sev.boot_weights(nb) if nb >= sev.MIN_BLOCKS else None
        pa = preds[(f, baseline, str(bcv.HEADLINE_K))][0]
        info = {"fire": f, "baseline": baseline, "status": "ok", "n_tiles": len(y), "n_blocks": nb,
                "ndvi_n_obs_pre_median": float(d["n_obs_pre"].median()),
                "ndvi_n_obs_post_median": float(d["n_obs_post"].median()),
                "r2_baseline": r2_score(y, pa), "r_baseline": float(stats.pearsonr(y, pa)[0])}
        for p in fit_products:
            if p not in pf:
                rows.append({"fire": f, "baseline": baseline, "product": p, "status": f"{p} not available"})
                continue
            for k in KS:
                pe = preds[(f, p, k)][0]
                pb, pen, gain = preds[(f, f"{baseline}+{p}", k)]
                row = {**info, "product": p, "k": k,
                       "r2_embedding": r2_score(y, pe), "r_embedding": float(stats.pearsonr(y, pe)[0]),
                       "r2_joint": r2_score(y, pb), "r_joint": float(stats.pearsonr(y, pb)[0]),
                       "penalty_joint": pen, "penalty_binding_joint": bcv.warn_edge(
                           "severity", [pen], [gain], f"held-out {f} {baseline}+{p} k={k}")[1]}
                row["d_r2"] = row["r2_joint"] - row["r2_baseline"]
                row["d_r"] = row["r_joint"] - row["r_baseline"]
                if w is not None:
                    b2 = bn.boot_r2({"a": pa, "b": pb}, y, blocks, w)
                    b1 = sev.boot_r({"a": pa, "b": pb}, y, blocks, w, False)
                    row["d_r2_lo"], row["d_r2_hi"] = sev.ci(b2["b"] - b2["a"])
                    row["d_r_lo"], row["d_r_hi"] = sev.ci(b1["b"] - b1["a"])
                else:
                    row["d_r2_lo"] = row["d_r2_hi"] = row["d_r_lo"] = row["d_r_hi"] = np.nan
                rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Replication readout (017)
# ---------------------------------------------------------------------------
def reading(d: float, lo: float, hi: float, expect: str) -> str:
    """017: agrees / not shown / disagrees, from the existing 95% CI."""
    if not np.isfinite(d):
        return "not available"
    if not np.isfinite(lo):
        return f"no CI (fewer than {sev.MIN_BLOCKS} blocks)"
    if expect == "none":
        return "disagrees (gain shown)" if lo > 0 else "agrees"
    s = 1 if expect == "+" else -1
    if s * lo > 0 and s * hi > 0:
        return "agrees"
    if s * lo < 0 and s * hi < 0:
        return "disagrees"
    return "not shown (CI spans 0)"


def _read_five(name: str) -> pd.DataFrame | None:
    path = FIVE_FIRE[name]
    if not path.exists():
        logger.warning("five-fire results %s missing; the readout's five-fire column will be blank", path)
        return None
    return pd.read_csv(path)


def five_fire_values(readout: str, product: str, baseline: str | None) -> pd.DataFrame:
    """The five-fire difference per large fire (columns fire, d, lo, hi) behind one readout row."""
    if readout == "a":
        t = _read_five("severity_delta_r")
        if t is None:
            return pd.DataFrame(columns=["fire", "d", "lo", "hi"])
        t = t[(t["subset"] == sev.HEADLINE_SUBSET) & (t["target"] == sev.HEADLINE_TARGET) & (t["product"] == product)]
        t = t.rename(columns={"pearson_delta": "d", "pearson_lo": "lo", "pearson_hi": "hi"})
    elif readout == "b":
        t = _read_five("auc_delta")
        if t is None:
            return pd.DataFrame(columns=["fire", "d", "lo", "hi"])
        t = t[(t["test"] == ext.HEADLINE_TEST) & (t["product"] == product)]
        t = t.rename(columns={"auc_delta": "d", "delta_lo": "lo", "delta_hi": "hi"})
    else:
        t = _read_five(f"gain_{baseline}")
        if t is None:
            return pd.DataFrame(columns=["fire", "d", "lo", "hi"])
        t = t[(t["scheme"] == "lofo") & (t["k"].astype(str) == str(bcv.HEADLINE_K))
              & (t["model_b"] == f"{baseline}+{product}")]
        t = t.rename(columns={"d_r": "d", "d_r_lo": "lo", "d_r_hi": "hi"})
    return t[t["fire"].isin(LARGE_FIRES)][["fire", "d", "lo", "hi"]]


def five_fire_record(readout: str, product: str, baseline: str | None, expect: str) -> str:
    t = five_fire_values(readout, product, baseline)
    if t.empty:
        return "–"
    read = [reading(r.d, r.lo, r.hi, expect) for r in t.itertuples()]
    return f"agrees at {sum(x == 'agrees' for x in read)} of {len(t)} large fires"


def readout(fires: list[str], dr: pd.DataFrame, dauc: pd.DataFrame, gains: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for f in fires:
        for item, what, p, baseline, expect in EXPECTATIONS:
            d = lo = hi = np.nan
            if item == "a" and len(dr):
                hit = dr[(dr["fire"] == f) & (dr["product"] == p) & (dr["subset"] == sev.HEADLINE_SUBSET)
                         & (dr["target"] == sev.HEADLINE_TARGET)]
                if len(hit):
                    d, lo, hi = hit[["pearson_delta", "pearson_lo", "pearson_hi"]].iloc[0]
            elif item == "b" and len(dauc):
                hit = dauc[(dauc["fire"] == f) & (dauc["product"] == p) & (dauc["test"] == ext.HEADLINE_TEST)]
                if len(hit):
                    d, lo, hi = hit[["auc_delta", "delta_lo", "delta_hi"]].iloc[0]
            elif item == "c" and len(gains) and "k" in gains:
                hit = gains[(gains["fire"] == f) & (gains["product"] == p) & (gains["baseline"] == baseline)
                            & (gains["k"] == str(bcv.HEADLINE_K))]
                if len(hit):
                    d, lo, hi = hit[["d_r", "d_r_lo", "d_r_hi"]].iloc[0]
            rows.append({"fire": f, "readout": item, "comparison": what, "product": p, "baseline": baseline or "",
                         "expected": EXPECT_TEXT[expect], "five_fire": five_fire_record(item, p, baseline, expect),
                         "d": d, "lo": lo, "hi": hi, "reading": reading(d, lo, hi, expect)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Tables and figure
# ---------------------------------------------------------------------------
def _fire(f: str) -> str:
    return FIRE_YEAR_CONFIG[f]["label"].replace(" Fire", "")


def _ci(v, lo, hi, signed=False) -> str:
    if not np.isfinite(v):
        return "–"
    return bn._ci(v, lo, hi, signed=signed)


def _git() -> str:
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "src"], capture_output=True, text=True).stdout.strip()
        return head + (" (src modified)" if dirty else "")
    except OSError:
        return "unknown"


def headline_md(prod: pd.DataFrame, ro: pd.DataFrame, r: pd.DataFrame, dr: pd.DataFrame, auc: pd.DataFrame,
                dauc: pd.DataFrame, tr: pd.DataFrame, trd: pd.DataFrame, gains: pd.DataFrame, cc: pd.DataFrame,
                run: dict) -> str:
    fires = list(dict.fromkeys(prod["fire"]))
    L = [f"# Held-out fires: train on five, test once (decision 014)", "",
         f"Run {run['time']} · commit {run['commit']}" + (f" · rerun: {run['rerun_reason']}" if run["rerun_reason"] else "")
         + (f" · **{run['rehearsal']}, not a held-out result**" if run.get("rehearsal") else ""),
         "", "Reported separately and in full (014 rule 4). These numbers never enter the five-fire medians or the "
         "headline LOFO.", "", "## Products", "",
         "| Fire | Pair | " + " | ".join(prod.columns[2:]) + " |", "|---|---|" + "---|" * (len(prod.columns) - 2)]
    for _, row in prod.iterrows():
        L.append(f"| {_fire(row['fire'])} | {row['pair']} | " + " | ".join(row.iloc[2:]) + " |")

    L += ["", "## Replication readout (014 rule 6, 017)", "",
          "Each row compares one held-out fire with the five-fire results, using the same 95% block-bootstrap CI. "
          "The readings are: **agrees** (the CI excludes 0 in the five-fire direction), **not shown** (the CI spans 0), "
          "and **disagrees** (the CI excludes 0 in the other direction). For a \"no gain\" row, a CI above 0 disagrees "
          "and anything else agrees.", "",
          "| Fire | | Comparison | Product | Expected | Five-fire record | Held-out Δ [95% CI] | Reading |",
          "|---|---|---|---|---|---|---|---|"]
    for _, x in ro.iterrows():
        L.append(f"| {_fire(x['fire'])} | ({x['readout']}) | {x['comparison']} | {LABEL[x['product']]} | {x['expected']} "
                 f"| {x['five_fire']} | {_ci(x['d'], x['lo'], x['hi'], signed=True)} | {x['reading']} |")

    L += ["", "## Training-free (009, 013)", "",
          "Shared tile set. Severity: Pearson r of cosine distance with `dnbr_mean` inside the perimeter. "
          "Extent: ROC AUC of cosine distance, burned and low-severity burned (harder test A) against control. "
          "ΔNDVI is a reference row on the shared tiles that NDVI also covers.", "",
          "| Fire | Product | Severity r | Spearman | Burned AUC | Low-severity AUC (n_pos, blocks) |",
          "|---|---|---|---|---|---|"]
    for f in fires:
        for p in PRODUCTS + [REFERENCE]:
            s = r[(r["fire"] == f) & (r["product"] == p) & (r["subset"] == sev.HEADLINE_SUBSET)
                  & (r["target"] == sev.HEADLINE_TARGET) & (r["tile_set"] == "shared")] if len(r) else r
            a = {test: auc[(auc["fire"] == f) & (auc["product"] == p) & (auc["test"] == test)
                           & (auc["tile_set"] == "shared")] for test in (ext.HEADLINE_TEST, ext.HARD_TEST)}
            if s.empty and a[ext.HEADLINE_TEST].empty:
                if p != REFERENCE:
                    L.append(f"| {_fire(f)} | {LABEL[p]} | not available | | | |")
                continue
            sev_txt = _ci(*s[["pearson_r", "pearson_lo", "pearson_hi"]].iloc[0]) + f" (n = {s['n'].iat[0]:,})" if len(s) else "–"
            sp_txt = _ci(*s[["spearman_r", "spearman_lo", "spearman_hi"]].iloc[0]) if len(s) else "–"
            b = a[ext.HEADLINE_TEST].iloc[0]
            lo_ = a[ext.HARD_TEST].iloc[0]
            L.append(f"| {_fire(f)} | {LABEL[p]} | {sev_txt} | {sp_txt} | {_ci(b['auc'], b['auc_lo'], b['auc_hi'])} "
                     f"(n = {b['n_pos']:,} / {b['n_neg']:,}) | {_ci(lo_['auc'], lo_['auc_lo'], lo_['auc_hi'])} "
                     f"({lo_['n_pos']:,}, {lo_['n_blocks']} blocks) |")
    L += ["", "Paired differences against AlphaEarth (shared tiles):", "",
          "| Fire | Product | Δ severity r | Δ burned AUC | Δ low-severity AUC |", "|---|---|---|---|---|"]
    for f in fires:
        for p in PRODUCTS[1:]:
            s = dr[(dr["fire"] == f) & (dr["product"] == p) & (dr["subset"] == sev.HEADLINE_SUBSET)
                   & (dr["target"] == sev.HEADLINE_TARGET)] if len(dr) else dr
            if s.empty:
                continue
            a = {test: dauc[(dauc["fire"] == f) & (dauc["product"] == p) & (dauc["test"] == test)].iloc[0]
                 for test in (ext.HEADLINE_TEST, ext.HARD_TEST)}
            L.append(f"| {_fire(f)} | {LABEL[p]} − AlphaEarth | {_ci(*s[['pearson_delta', 'pearson_lo', 'pearson_hi']].iloc[0], signed=True)} | "
                     + " | ".join(_ci(a[t]["auc_delta"], a[t]["delta_lo"], a[t]["delta_hi"], signed=True)
                                  for t in (ext.HEADLINE_TEST, ext.HARD_TEST)) + " |")

    L += ["", "## Trained (004): fitted on the five, applied once", "",
          "Difference vector → StandardScaler → PCA → Ridge / logistic; the penalty is picked by inner CV leaving "
          "one training fire out. Shared tile set (ΔNDVI: shared ∩ NDVI). k = all, with k = 10 in brackets after it.", "",
          "| Fire | Product | Severity R² | Severity r | Extent AUC | k = 10: R² / r / AUC |", "|---|---|---|---|---|---|"]
    for f in fires:
        for p in PRODUCTS + [REFERENCE]:
            def get(task, k, col):
                h = tr[(tr["fire"] == f) & (tr["product"] == p) & (tr["task"] == task) & (tr["k"] == k)
                       & (tr["tile_set"] == "shared")] if len(tr) else tr
                return h.iloc[0] if len(h) else None
            sv, ex = get("severity", KS[0], "r2"), get("extent", KS[0], "auc")
            if sv is None:
                if p != REFERENCE:
                    L.append(f"| {_fire(f)} | {LABEL[p]} | not available | | | |")
                continue
            s10, e10 = get("severity", KS[1], "r2"), get("extent", KS[1], "auc")
            k10 = (f"{s10['r2']:.3f} / {s10['r']:.3f} / {e10['auc']:.3f}" if s10 is not None and e10 is not None else "–")
            L.append(f"| {_fire(f)} | {LABEL[p]} | {_ci(sv['r2'], sv['r2_lo'], sv['r2_hi'])} "
                     f"| {_ci(sv['r'], sv['r_lo'], sv['r_hi'])} | {_ci(ex['auc'], ex['auc_lo'], ex['auc_hi'])} | {k10} |")
    if len(trd):
        L += ["", "Paired differences against AlphaEarth (shared tiles, k = all):", "",
              "| Fire | Product | Δ R² | Δ r | Δ AUC |", "|---|---|---|---|---|"]
        for f in fires:
            for p in PRODUCTS[1:]:
                s = trd[(trd["fire"] == f) & (trd["product"] == p) & (trd["k"] == KS[0]) & (trd["task"] == "severity")]
                e = trd[(trd["fire"] == f) & (trd["product"] == p) & (trd["k"] == KS[0]) & (trd["task"] == "extent")]
                if s.empty:
                    continue
                s, e = s.iloc[0], e.iloc[0]
                L.append(f"| {_fire(f)} | {LABEL[p]} − AlphaEarth | {_ci(s['d_r2'], s['d_r2_lo'], s['d_r2_hi'], True)} "
                         f"| {_ci(s['d_r'], s['d_r_lo'], s['d_r_hi'], True)} | {_ci(e['d_auc'], e['d_auc_lo'], e['d_auc_hi'], True)} |")

    L += ["", "## Beyond NDVI (011, 015): the transfer gain", "",
          "A = baseline alone, B = baseline + embedding PCs (the baseline bypasses the PCA), fitted on the five fires' "
          "shared set and applied once. Δr = r(B) − r(A) and ΔR² come with 95% paired block-bootstrap CIs, at k = all. "
          "r(A) is the ceiling the embedding has to beat. The NDVI observation counts are medians over the scored tiles.", ""]
    for baseline in BASELINES:
        g = gains[gains["baseline"] == baseline] if len(gains) else gains
        L += [f"**Over {BASE_LABEL[baseline]}**", "",
              "| Fire | Product | r(A) | r(E) | r(B) | Δr | ΔR² | n (blocks) | ndvi_n_obs pre / post |",
              "|---|---|---|---|---|---|---|---|---|"]
        for f in fires:
            gf = g[g["fire"] == f] if len(g) else g
            if gf.empty or "product" not in gf or gf["product"].isna().all():
                why = gf["status"].iat[0] if len(gf) else "not run"
                L.append(f"| {_fire(f)} | – | {why} | | | | | | |")
                continue
            for p in PRODUCTS:
                x = gf[(gf["product"] == p) & ((gf["k"] == KS[0]) | (gf["status"] != "ok"))]
                if x.empty:
                    continue
                x = x.iloc[0]
                if x["status"] != "ok":
                    L.append(f"| {_fire(f)} | {LABEL[p]} | {x['status']} | | | | | | |")
                    continue
                L.append(f"| {_fire(f)} | {LABEL[p]} | {x['r_baseline']:.3f} | {x['r_embedding']:.3f} | {x['r_joint']:.3f} "
                         f"| {_ci(x['d_r'], x['d_r_lo'], x['d_r_hi'], True)} | {_ci(x['d_r2'], x['d_r2_lo'], x['d_r2_hi'], True)} "
                         f"| {int(x['n_tiles']):,} ({int(x['n_blocks'])}) "
                         f"| {x['ndvi_n_obs_pre_median']:.0f} / {x['ndvi_n_obs_post_median']:.0f} |")
        L.append("")
    if "cameron_peak_fire" in fires:
        L += [CAMERON_NOTE, ""]
    L += [LANDSAT9_NOTE, MOOSE_NOTE, "",
          "## Severity classes after coverage (#84)", "",
          "Inside-perimeter tiles with labels, per MTBS dnbr6 class (mode).", "",
          "| Fire | Tile set | n | " + " | ".join(cc.columns[3:]) + " |", "|---|---|---|" + "---|" * (len(cc.columns) - 3)]
    for _, x in cc.iterrows():
        L.append(f"| {_fire(x['fire'])} | {LABEL.get(x['tile_set'], x['tile_set'])} | {x['n']:,} | "
                 + " | ".join(f"{v:,}" for v in x.iloc[3:]) + " |")
    return "\n".join(L) + "\n"


def _five_fire_range(panel: str, product: str) -> tuple[float, float] | None:
    if panel == "severity":
        t = _read_five("severity_r")
        if t is None:
            return None
        t = t[(t["subset"] == sev.HEADLINE_SUBSET) & (t["target"] == sev.HEADLINE_TARGET)
              & (t["tile_set"] == "shared") & (t["product"] == product)]
        v = t.loc[t["fire"].isin(LARGE_FIRES), "pearson_r"]
    elif panel == "extent":
        t = _read_five("auc")
        if t is None:
            return None
        t = t[(t["test"] == ext.HEADLINE_TEST) & (t["tile_set"] == "shared") & (t["product"] == product)]
        v = t.loc[t["fire"].isin(LARGE_FIRES), "auc"]
    else:
        v = five_fire_values("c", product, "ndvi")["d"]
    return (float(v.min()), float(v.max())) if len(v) else None


def figure(fires: list[str], r: pd.DataFrame, auc: pd.DataFrame, gains: pd.DataFrame, path: Path) -> None:
    """Dots with 95% CIs per held-out fire and product; the tinted bar is the range over the four large training fires."""
    panels = [("severity", "Severity r (training-free, Pearson)"), ("extent", "Burned vs control AUC (training-free)"),
              ("gain", "Δr over Landsat ΔNDVI (trained, k = all)")]
    n_rows = len(fires) * (len(PRODUCTS) + 1)
    fig, axes = plt.subplots(1, 3, figsize=(13, 1.2 + 0.32 * n_rows), sharey=True)
    for ax, (panel, title) in zip(axes, panels):
        yt, yl = [], []
        for i, f in enumerate(fires):
            for j, p in enumerate(PRODUCTS):
                yy = -(i * (len(PRODUCTS) + 1) + j)
                rng = _five_fire_range(panel, p)
                if rng:
                    ax.plot(rng, [yy, yy], color=sev._tint(sev.COLOURS[p], 0.3), lw=7, solid_capstyle="butt",
                            zorder=1)
                if panel == "severity":
                    h = r[(r["fire"] == f) & (r["product"] == p) & (r["subset"] == sev.HEADLINE_SUBSET)
                          & (r["target"] == sev.HEADLINE_TARGET) & (r["tile_set"] == "shared")] if len(r) else r
                    v = h[["pearson_r", "pearson_lo", "pearson_hi"]].iloc[0].to_numpy() if len(h) else None
                elif panel == "extent":
                    h = auc[(auc["fire"] == f) & (auc["product"] == p) & (auc["test"] == ext.HEADLINE_TEST)
                            & (auc["tile_set"] == "shared")] if len(auc) else auc
                    v = h[["auc", "auc_lo", "auc_hi"]].iloc[0].to_numpy() if len(h) else None
                else:
                    h = gains[(gains["fire"] == f) & (gains["product"] == p) & (gains["baseline"] == "ndvi")
                              & (gains["k"] == KS[0])] if len(gains) and "k" in gains else pd.DataFrame()
                    v = h[["d_r", "d_r_lo", "d_r_hi"]].iloc[0].to_numpy(float) if len(h) else None
                if v is None or not np.isfinite(v[0]):
                    ax.annotate("not available", (0.02, yy), xycoords=("axes fraction", "data"), va="center",
                                fontsize=7, color=sev.INK_2)
                    continue
                if np.isfinite(v[1]):
                    ax.plot(v[1:], [yy, yy], color=sev.COLOURS[p], lw=2, solid_capstyle="round", zorder=2)
                ax.plot(v[0], yy, "o", ms=8, color=sev.COLOURS[p], mec=sev.SURFACE, mew=1.5, zorder=3,
                        label=sev.LABELS[p] if i == 0 else None)
                ax.annotate(f"{v[0]:+.3f}" if panel == "gain" else f"{v[0]:.3f}", (v[0], yy), xytext=(0, 6),
                            textcoords="offset points", ha="center", fontsize=7, color=sev.INK_2)
            yt.append(-(i * (len(PRODUCTS) + 1) + (len(PRODUCTS) - 1) / 2))
            yl.append(_fire(f))
        if panel == "gain":
            ax.axvline(0, color=sev.INK_2, lw=0.8)
        ax.set_ylim(-((len(fires) - 1) * (len(PRODUCTS) + 1) + len(PRODUCTS) - 1) - 0.6, 0.8)   # headroom for labels
        ax.set_yticks(yt, yl, fontsize=8)
        ax.set_title(title, fontsize=9, loc="left", color=sev.INK)
        sev._style(ax)
        ax.grid(axis="y", visible=False)
    handles, labels = axes[0].get_legend_handles_labels()
    handles.append(matplotlib.lines.Line2D([], [], color=sev._tint(sev.INK_2, 0.3), lw=7, solid_capstyle="butt"))
    labels.append("Five-fire range (4 large fires; tint = product)")
    fig.legend(handles, labels, fontsize=8, frameon=False, loc="upper right", ncol=len(labels))
    fig.suptitle("Held-out fires: trained on the five, tested once (95% block-bootstrap CIs)", fontsize=10,
                 x=0.01, ha="left", color=sev.INK)
    fig.patch.set_facecolor(sev.SURFACE)
    fig.tight_layout(rect=(0, 0, 1, 0.94), w_pad=3)
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Self-check on the five fires, and the dry run
# ---------------------------------------------------------------------------
def _compare(rows: list, what: str, got: float, want: float, tol: float = CHECK_TOL) -> None:
    ok = bool(np.isfinite(got) and np.isfinite(want) and abs(got - want) <= tol)
    rows.append({"check": what, "got": got, "want": want, "abs_diff": abs(got - want), "ok": ok})
    logger.info("check %-55s got %.6f want %.6f %s", what, got, want, "ok" if ok else "MISMATCH")


def self_check(out_dir: Path) -> None:
    """
    Recompute five-fire numbers with this script's code path (test fire CHECK_FIRE, trained on the
    other four) and compare them with the saved five-fire results. Reads no held-out data.
    """
    test, train = CHECK_FIRE, [f for f in TRAIN_FIRES if f != CHECK_FIRE]
    rows = []
    prods = products_at(test, PRODUCTS)
    tiles = {test: tf_tiles(test, prods)}

    r, _ = sev.severity_r(tiles)
    want = _read_five("severity_r")
    for p in prods:
        g = r[(r["product"] == p) & (r["subset"] == sev.HEADLINE_SUBSET) & (r["target"] == sev.HEADLINE_TARGET)
              & (r["tile_set"] == "shared")].iloc[0]
        w = want[(want["fire"] == test) & (want["product"] == p) & (want["subset"] == sev.HEADLINE_SUBSET)
                 & (want["target"] == sev.HEADLINE_TARGET) & (want["tile_set"] == "shared")].iloc[0]
        _compare(rows, f"training-free severity r, {p}", g["pearson_r"], w["pearson_r"])
        _compare(rows, f"training-free severity r CI low, {p}", g["pearson_lo"], w["pearson_lo"])
    auc, _ = ext.extent_auc(tiles)
    want = _read_five("auc")
    for p in prods:
        for test_name in (ext.HEADLINE_TEST, ext.HARD_TEST):
            g = auc[(auc["product"] == p) & (auc["test"] == test_name) & (auc["tile_set"] == "shared")].iloc[0]
            w = want[(want["fire"] == test) & (want["product"] == p) & (want["test"] == test_name)
                     & (want["tile_set"] == "shared")].iloc[0]
            _compare(rows, f"training-free AUC {test_name}, {p}", g["auc"], w["auc"])

    table = {test: bcv.tile_table(test, *bcv.primary_pair(test))}
    preds, ok = trained_predictions({test: ["alphaearth"]}, train, table, ["alphaearth"])
    want = pd.read_csv(FIVE_FIRE["block_cv"] / "alphaearth" / "scores.csv")
    want = want[(want["scheme"] == "lofo") & (want["features"] == FEATURES) & (want["fire"] == test)]
    for task, metric in (("severity", "r2"), ("severity", "r"), ("extent", "auc")):
        valid, y = task_valid(table[test], task)
        m = valid & ok[(test, "alphaearth")]
        for k in KS:
            pred = preds[(test, "alphaearth", task, k)][0][m]
            got = (r2_score(y[m], pred) if metric == "r2" else stats.pearsonr(y[m], pred)[0] if metric == "r"
                   else roc_auc_score(y[m], pred))
            w = want[(want["task"] == task) & (want["k"].astype(str) == k)].iloc[0]
            _compare(rows, f"trained LOFO {task} {metric}, alphaearth, k={k}", got, w[metric])
            if metric != "r":
                _compare(rows, f"trained LOFO {task} n tiles, k={k}", float(m.sum()), float(w["n_tiles"]), 0)

    g = beyond("ndvi", train, [test], {test: prods}, fit_products=["alphaearth"])
    want = _read_five("gain_ndvi")
    want = want[(want["scheme"] == "lofo") & (want["fire"] == test) & (want["model_b"] == "ndvi+alphaearth")]
    for k in KS:
        x = g[(g["product"] == "alphaearth") & (g["k"] == k)].iloc[0]
        w = want[want["k"].astype(str) == k].iloc[0]
        for got_col, want_col in (("r_baseline", "r_ndvi"), ("r_joint", "r_joint"), ("d_r", "d_r"),
                                  ("d_r2", "d_r2"), ("d_r_lo", "d_r_lo"), ("n_tiles", "n_tiles")):
            _compare(rows, f"beyond NDVI LOFO {want_col}, alphaearth, k={k}", float(x[got_col]), float(w[want_col]))
    out = pd.DataFrame(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_dir / "check.csv", index=False)
    if not out["ok"].all():
        raise SystemExit(f"self-check failed on {int((~out['ok']).sum())} of {len(out)} numbers; see {out_dir / 'check.csv'}")
    logger.info("Self-check passed: %d numbers reproduced (%s)", len(out), out_dir / "check.csv")


def dry_run(fires: list[str], avail: dict[str, list[str]]) -> None:
    """Load every held-out input the run needs and report tile and class counts. No feature is compared with a label."""
    tiles = {f: tf_tiles(f, avail[f]) for f in fires}
    pd.set_option("display.width", 200)
    logger.info("Extent groups after coverage:\n%s", ext.counts(tiles).drop(columns="other_fires").to_string(index=False))
    logger.info("Severity classes after coverage:\n%s", class_counts(tiles).to_string(index=False))
    for f in fires:
        t = bcv.tile_table(f, *bcv.primary_pair(f))
        for p in avail[f] + [REFERENCE]:
            _, D = bcv.change_data(p, f, *bcv.primary_pair(f), FEATURES, t=t)
            logger.info("%s %s: difference matrix %s", f, p, D.shape)
        for baseline in BASELINES:
            folder = bn.BASELINES[baseline][0]
            if not has_files(folder, f):
                logger.info("%s: %s not available", f, folder)
                continue
            bn.BASELINE, bn.FEATURE_SETS = baseline, (FEATURES,)
            fd = bn.fire_data(f, avail[f], [] if baseline == "ndvi" else [folder])
            m = (fd["t"]["shared_ok"] & fd["t"]["severity_ok"]).to_numpy()
            logger.info("%s beyond NDVI (%s): %d shared inside tiles, median ndvi_n_obs %.0f / %.0f", f, baseline,
                        int(m.sum()), fd["t"].loc[m, "n_obs_pre"].median(), fd["t"].loc[m, "n_obs_post"].median())
    logger.info("Dry run done; nothing written")


# ---------------------------------------------------------------------------
def evaluate(test_fires: list[str], train_fires: list[str], products: list[str], out_dir: Path, run: dict) -> None:
    """Every table and the figure for `test_fires`, models trained on `train_fires`, into out_dir."""
    avail = {f: products_at(f, products) for f in test_fires}
    out_dir.mkdir(parents=True, exist_ok=True)
    run |= {**{f"products_{f}": " ".join(avail[f]) for f in test_fires},
            **{f"s2a_{f}": has_files("s2a", f) for f in test_fires}}
    prod = pd.DataFrame([{"fire": f, "pair": "→".join(map(str, bcv.primary_pair(f))),
                          **{LABEL[p]: "yes" if p in avail[f] else "not available" for p in PRODUCTS},
                          "Landsat ΔNDVI": "yes" if has_files("ndvi", f) else "not available",
                          "S2 ΔNBR (s2a)": "yes" if has_files("s2a", f) else "not available"} for f in test_fires])
    prod.to_csv(out_dir / "products.csv", index=False)

    # training-free (009, 013)
    tiles = {f: tf_tiles(f, avail[f]) for f in test_fires}
    ext.counts(tiles).to_csv(out_dir / "counts.csv", index=False)
    cc = class_counts(tiles)
    cc.to_csv(out_dir / "class_counts.csv", index=False)
    r, dr = sev.severity_r(tiles)
    r.to_csv(out_dir / "severity_r.csv", index=False)
    dr.to_csv(out_dir / "severity_delta_r.csv", index=False)
    auc, dauc = ext.extent_auc(tiles)
    auc.to_csv(out_dir / "auc.csv", index=False)
    dauc.to_csv(out_dir / "auc_delta.csv", index=False)
    logger.info("training-free done")

    # trained (004)
    tables = {f: bcv.tile_table(f, *bcv.primary_pair(f)) for f in test_fires}
    shared = {}
    for f in test_fires:
        if not np.array_equal(tables[f]["tile_id"].to_numpy(), tiles[f]["tile_id"].to_numpy()):
            raise ValueError(f"{f}: tile order differs between tile_table() and build_tiles()")
        shared[f] = ext.coverage(tiles[f], sev.headline_products(tiles[f]))
    avail_tr = {f: avail[f] + [REFERENCE] for f in test_fires}
    preds, ok = trained_predictions(avail_tr, train_fires, tables, products + [REFERENCE])
    tr, trd = trained_scores(preds, ok, tables, shared)
    tr.to_csv(out_dir / "trained.csv", index=False)
    trd.to_csv(out_dir / "trained_delta.csv", index=False)
    del preds
    logger.info("trained done")

    # beyond NDVI (011, 015)
    gains = pd.concat([beyond(b, train_fires, test_fires, avail) for b in BASELINES], ignore_index=True)
    gains.to_csv(out_dir / "beyond_ndvi.csv", index=False)

    ro = readout(test_fires, dr, dauc, gains)
    ro.to_csv(out_dir / "readout.csv", index=False)
    (out_dir / "headline.md").write_text(headline_md(prod, ro, r, dr, auc, dauc, tr, trd, gains, cc, run))
    figure(test_fires, r, auc, gains, out_dir / "held_out.png")
    log = out_dir / "run_log.csv"
    pd.DataFrame([run]).to_csv(log, mode="a", header=not log.exists(), index=False)
    logger.info("Wrote %s", out_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Held-out fires (decision 014): train on the five, test once.")
    parser.add_argument("--fires", nargs="+", choices=list(HELD_OUT_FIRES), default=list(HELD_OUT_FIRES))
    parser.add_argument("--products", nargs="+", choices=PRODUCTS, default=PRODUCTS)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="Five-fire self-check, then a rehearsal of the whole run on Camp (trained on the other "
                           "four) into <out-dir>/check_run/. Reads no held-out data.")
    mode.add_argument("--dry-run", action="store_true", help="Load held-out inputs; counts only, no metric, no output.")
    mode.add_argument("--rerun-reason", help="Allow a rerun over existing results: the bug it fixes and the #86 "
                                             "comment that records it (014 rule 3).")
    args = parser.parse_args()
    check_out_dir(args.out_dir)
    stamp = {"time": dt.datetime.now().isoformat(timespec="seconds"), "commit": _git()}

    if args.check:
        self_check(args.out_dir)
        evaluate([CHECK_FIRE], [f for f in TRAIN_FIRES if f != CHECK_FIRE], args.products,
                 args.out_dir / "check_run", stamp | {"rerun_reason": "", "rehearsal": f"five-fire rehearsal: "
                                                      f"{CHECK_FIRE} tested, trained on the other four"})
        return
    for f in args.fires:
        if not (has_files("alphaearth", f) and has_files("ndvi", f)):
            raise SystemExit(f"{f}: AlphaEarth or NDVI missing; under 014's drop rule the fire is dropped, not run")
    if args.dry_run:
        dry_run(args.fires, {f: products_at(f, args.products) for f in args.fires})
        return
    if (args.out_dir / "headline.md").exists() and not args.rerun_reason:
        raise SystemExit(f"{args.out_dir / 'headline.md'} exists: the held-out run happens once (014 rule 3). A rerun "
                         "is allowed only to fix a bug; pass --rerun-reason and record it on #86.")
    for p in args.products:
        bcv.reference_check(p)
    evaluate(args.fires, TRAIN_FIRES, args.products, args.out_dir, stamp | {"rerun_reason": args.rerun_reason or ""})


if __name__ == "__main__":
    main()
