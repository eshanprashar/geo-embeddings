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

Stress-test fires (decision 019, #113): `--fire-set stress`
  Woolsey and Shovel Creek, training-free only, no model is fitted. The test is D(p) = AUC(p) − AUC(ΔNDVI)
  for AlphaEarth, TESSERA and Clay on the headline extent test (burned vs clean control, 013), on 019's
  shared set (every available product and NDVI cover the tile), after the water rule (WorldCover water
  share ≥ 0.5 leaves every extent group), with paired block-bootstrap CIs, read with 017's rule against
  "above 0". Each fire is placed in a band by its ΔNDVI headline AUC (the gate: ≤ 0.60 a test of the
  claim, ≤ 0.90 a partial test, above that "did not test the claim"). Reported, not read: every AUC,
  tests A and B, the other-fire check, own tiles, the Clay cloud check, severity r, Woolsey's label-date
  S2 ΔNDVI, the NDVI mechanism table, and Marshall as a reference row from results/extent_a480/.
  Outputs go to results/stress_fires/ only; the talk figure also to assets/talk/stress_fires_auc.png.
  Talk only: never in medians, results_table.py, held-out tables or the poster.

ΔNDVI severity r (decision 023, #124): `--fire-set ndvi_severity`
  Pearson r (Spearman beside) of Landsat NDVI loss vs dnbr_mean inside the perimeter on each held-out fire's
  009 shared set ∩ NDVI-covered tiles, 009's block bootstrap. The five fires' values are 011's Q1 row, which
  --check reproduces. Refuses before 023 is Accepted; runs once; writes only results/ndvi_severity/.

Predictions-only refit (#130): `--predictions`
  An exception to 014's "test once", approved by the user on 2026-12-04. Refits the 004 severity models of the
  23 Nov run (same code path, tiles, k and penalty search) and checks that every severity row of
  results/held_out/trained.csv is reproduced to 1e-9 before writing anything else. Then writes per-tile
  observed and predicted dNBR (k = all, shared tiles; ΔNDVI on shared ∩ NDVI), the OLS slope of predicted on
  observed per fire × product, and a quick-look PNG per fire (ΔNDVI | Clay). Writes only
  results/held_out_predictions/ (check.csv, predictions.csv, slope.csv, quicklook_{fire}.png, run_log.csv).

Usage (from the project root):
  python src/analysis/held_out.py --check     # five-fire self-check (~5 min); reads no held-out data
  python src/analysis/held_out.py --dry-run   # load every held-out input; tile and class counts only, no metric
  python src/analysis/held_out.py             # the held-out run: once (014 rule 3, 017)
  python src/analysis/held_out.py --rerun-reason "<bug and the #86 comment that records it>"
  python src/analysis/held_out.py --predictions   # #130: refit, reproduce trained.csv, then per-tile predictions
  python src/analysis/held_out.py --fire-set stress --check     # Marshall + Hermits Peak check and rehearsal; no stress data
  python src/analysis/held_out.py --fire-set stress --dry-run   # stress inputs: counts with and without the water rule
  python src/analysis/held_out.py --fire-set stress             # THE stress run (019): once, after every product or 5 Dec
  python src/analysis/held_out.py --fire-set ndvi_severity --check     # 023: reproduce 011's Q1 ΔNDVI r at the five fires
  python src/analysis/held_out.py --fire-set ndvi_severity --dry-run   # 023: shared / ΔNDVI tile counts, no metric
  python src/analysis/held_out.py --fire-set ndvi_severity             # THE 023 run: held-out ΔNDVI severity r, once, after `accept 023`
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
import matplotlib.ticker
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import r2_score, roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import (  # noqa: E402
    EXPECTED_N_PIXELS, FIRE_YEAR_CONFIG, FIRES, GRID_COVERAGE_MIN, HELD_OUT_FIRES, PROCESSED_DIR, S2_LABEL_DATES,
    STRESS_FIRES, fire_group,
)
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
def check_out_dir(out_dir: Path, root_dir: Path = OUT_DIR, rule: str = "014 rule 4") -> None:
    root = root_dir.resolve()
    o = out_dir.resolve()
    if o != root and root not in o.parents:
        raise SystemExit(f"these results go under {root_dir} only ({rule}); got {out_dir}")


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
                        products: list[str], tasks=bcv.TASKS) -> tuple[dict, dict]:
    """
    004 models fitted on the training fires, applied to each test fire with the product.
    `tasks` defaults to both; the predictions-only refit (#130) passes ("severity",).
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
        for task in tasks:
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
def trained_inputs(tiles: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, np.ndarray]]:
    """The trained path's per-fire tile tables (block_cv.tile_table) and shared-set masks (009), from tf_tiles()."""
    tables = {f: bcv.tile_table(f, *bcv.primary_pair(f)) for f in tiles}
    shared = {}
    for f in tiles:
        if not np.array_equal(tables[f]["tile_id"].to_numpy(), tiles[f]["tile_id"].to_numpy()):
            raise ValueError(f"{f}: tile order differs between tile_table() and build_tiles()")
        shared[f] = ext.coverage(tiles[f], sev.headline_products(tiles[f]))
    return tables, shared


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
    tables, shared = trained_inputs(tiles)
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


# ---------------------------------------------------------------------------
# Stress-test fires (decision 019, #113): training-free extent against ΔNDVI, run once
#
# The test: D(p) = AUC(p) − AUC(ΔNDVI) per fire for p in AlphaEarth, TESSERA, Clay, on the headline
# extent test (013), on 019's shared set (every available product AND NDVI cover the tile), after
# the water rule, on the same block-bootstrap resamples. Read with 017's rule against "above 0",
# labelled by the fire's ΔNDVI band (the gate). Everything else is reported, not read. No training.
# ---------------------------------------------------------------------------
STRESS_OUT_DIR = Path("results/stress_fires")
STRESS_FIG = Path("assets/talk/stress_fires_auc.png")
STRESS_CUTOFF = dt.date(2026, 12, 5)   # 019: the run waits for every product or this cut-off (Sat 5 Dec)
WATER_MAX = 0.5                        # 019 water rule: WorldCover water share ≥ this leaves every extent group
LABEL_DATE = "s2_label"                # Woolsey's label-date S2 ΔNDVI: reference row, no expectation (019)
MARSHALL = "marshall_fire"             # the claim's fire: reference rows, never part of the test
MARSHALL_NDVI = {"burned_pre": 0.37, "burned_post": 0.37, "control_pre": 0.37, "control_post": 0.40}  # 019 context
STRESS_CHECK_FIRES = [MARSHALL, "hermits_peak_fire"]   # --check: Marshall (no CI) and a fire with CIs
GATE = [(0.60, "Marshall-like", "a test of the claim"), (0.90, "Partial", "a partial test"),
        (np.inf, "Forest-like", "did not test the claim")]
SCORED_GROUPS = ("burned", "control", "other_fire", "edge")
STRESS_LABEL = {**sev.LABELS, REFERENCE: "Landsat ΔNDVI", LABEL_DATE: "Label-date S2 ΔNDVI"}
LABEL_DATE_SET = "shared ∩ label-date"
STRESS_NOTES = [
    "**Woolsey's label** is an initial assessment from two December Sentinel-2 scenes (15 Dec 2017 / 15 Dec 2018), "
    "the post scene a month after the fire. Severity r there measures agreement with immediate winter effects; our "
    "inputs compare summer 2018 with summer 2019 (or whole years).",
    "**Shovel Creek's label** post scene is 7 weeks after ignition (30 Aug 2021); our post year is 2022. Severity r "
    "measures how much of the immediate effect survives a year of regrowth.",
    "At either fire a low severity r is not evidence that a product misses severity (019).",
]


def water_frac(fire_key: str, tile_ids: np.ndarray) -> np.ndarray:
    d = pd.read_parquet(PROCESSED_DIR / "water" / f"{fire_key}_a480.parquet", columns=["tile_id", "water_frac"])
    if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
        raise ValueError(f"water {fire_key}: tiles differ from the grid file")
    return d["water_frac"].to_numpy(float)


def add_label_date(df: pd.DataFrame, fire_key: str) -> None:
    """Label-date S2 NDVI(pre scene) − NDVI(post scene) as cos_/ok_s2_label (015's coverage rule), if on disk."""
    years = sorted(S2_LABEL_DATES.get(fire_key, {}))
    paths = [sev.product_path(LABEL_DATE, fire_key, y) for y in years]
    if not paths or not all(p.exists() for p in paths):
        return
    vals, ok = [], np.ones(len(df), bool)
    for path in paths:
        d = pd.read_parquet(path, columns=["tile_id", "n_pixels", "ndvi"])
        if not np.array_equal(d["tile_id"].to_numpy(), df["tile_id"].to_numpy()):
            raise ValueError(f"{path}: tiles differ from the grid file")
        vals.append(d["ndvi"].to_numpy(float))
        ok &= d["n_pixels"].to_numpy() >= GRID_COVERAGE_MIN * EXPECTED_N_PIXELS[LABEL_DATE]
    df[f"cos_{LABEL_DATE}"] = vals[0] - vals[1]
    df[f"ok_{LABEL_DATE}"] = ok & np.isfinite(vals[0] - vals[1])
    df.attrs["label_date_pair"] = "→".join(map(str, years))


def apply_water(df: pd.DataFrame, fire_key: str) -> pd.DataFrame:
    """019 water rule on a copy: tiles with water share ≥ WATER_MAX leave every extent group (and tests A, B)."""
    out = df.copy()
    out.attrs = dict(df.attrs)
    w = water_frac(fire_key, out["tile_id"].to_numpy())
    out["water_frac"] = w
    if np.isnan(w).any():
        logger.warning("%s: %d tiles have no water share; they are kept", fire_key, int(np.isnan(w).sum()))
    wet = (w >= WATER_MAX) & out["group"].isin(SCORED_GROUPS).to_numpy()
    out.loc[wet, "group"] = "water"
    out.loc[wet, ["burned_low", "partial"]] = False
    logger.info("%s water rule: %d labelled tiles leave their group", fire_key, int(wet.sum()))
    return out


def stress_tiles(fires: list[str], avail: dict[str, list[str]]) -> tuple[dict, dict]:
    """({fire: table without the water rule}, {fire: with it}). The rule applies to stress fires only (019)."""
    raw, ruled = {}, {}
    for f in fires:
        t = tf_tiles(f, avail[f])
        add_label_date(t, f)
        raw[f] = t
        ruled[f] = apply_water(t, f) if fire_group(f) == "stress" else t
    return raw, ruled


def shared019(df: pd.DataFrame) -> np.ndarray:
    """019's shared set: every headline product present AND Landsat NDVI cover the tile in both years."""
    return ext.coverage(df, sev.headline_products(df) + [REFERENCE])


def stress_counts(by_rule: dict[str, dict[str, pd.DataFrame]]) -> pd.DataFrame:
    rows = []
    for rule, tiles in by_rule.items():
        for f, df in tiles.items():
            prods = sev.headline_products(df)
            shared = shared019(df)
            sets = {"labels only": np.ones(len(df), bool), "shared (019)": shared,
                    **{p: ext.coverage(df, [p]) for p in prods + [REFERENCE]}}
            if f"ok_{LABEL_DATE}" in df:
                sets[LABEL_DATE_SET] = shared & df[f"ok_{LABEL_DATE}"].to_numpy(bool)
            for name, cov in sets.items():
                g = df.loc[cov, "group"]
                rows.append({"fire": f, "water_rule": rule, "coverage": name, "tiles": int(cov.sum()),
                             **{k: int((g == k).sum()) for k in SCORED_GROUPS + ("water", "no_label")},
                             "burned_low": int(df.loc[cov, "burned_low"].sum()),
                             "partial": int(df.loc[cov, "partial"].sum())})
    return pd.DataFrame(rows)


def _auc_rows(base: dict, df: pd.DataFrame, m: np.ndarray, pos: np.ndarray, scores: list[str],
              minus: str | None = None) -> tuple[list, list]:
    """AUC per score on the tiles m (013: mid-rank block bootstrap), and score − `minus` on the same resamples."""
    d = df[m]
    y = pos[m].astype(int)
    n_pos, n_neg = int(y.sum()), int((1 - y).sum())
    blocks = sev.block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
    n_blocks = int(blocks.max()) + 1 if len(blocks) else 0
    enough = min(n_pos, n_neg) >= ext.MIN_GROUP_N
    x = {p: d[f"cos_{p}"].to_numpy(float) for p in scores}
    est = {p: roc_auc_score(y, v) if enough else np.nan for p, v in x.items()}
    boots = (ext.boot_auc(x, y, blocks, sev.boot_weights(n_blocks))
             if enough and n_blocks >= sev.MIN_BLOCKS else None)
    base = {**base, "n_pos": n_pos, "n_neg": n_neg, "n_blocks": n_blocks}
    rows = []
    for p in scores:
        lo, hi = sev.ci(boots[p]) if boots else (np.nan, np.nan)
        rows.append({**base, "product": p, "auc": est[p], "auc_lo": lo, "auc_hi": hi})
    deltas = []
    for p in scores if minus else []:
        if p == minus:
            continue
        lo, hi = sev.ci(boots[p] - boots[minus]) if boots else (np.nan, np.nan)
        deltas.append({**base, "product": p, "minus": minus, "auc_delta": est[p] - est[minus],
                       "delta_lo": lo, "delta_hi": hi})
    return rows, deltas


def stress_auc(tiles: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    AUC per fire × test × tile set × score, and D(p) = AUC(p) − AUC(ΔNDVI) on the 019 shared set (every test;
    only the headline is read). Own tiles are a check; the label-date row is scored on the shared tiles it covers.
    """
    rows, deltas = [], []
    for f, df in tiles.items():
        prods = sev.headline_products(df)
        shared = shared019(df)
        pair = f"{df['pre_year'].iat[0]}→{df['post_year'].iat[0]}"
        for test in ext.TESTS:
            pos, neg = ext.test_masks(df, test)
            base = {"fire": f, "pair": pair, "test": test}
            r, d = _auc_rows({**base, "tile_set": "shared"}, df, (pos | neg) & shared, pos, prods + [REFERENCE],
                             minus=REFERENCE)
            rows += r
            deltas += d
            for p in prods + [REFERENCE]:
                rows += _auc_rows({**base, "tile_set": "own"}, df, (pos | neg) & ext.coverage(df, [p]), pos, [p])[0]
            if f"ok_{LABEL_DATE}" in df:
                m = (pos | neg) & shared & df[f"ok_{LABEL_DATE}"].to_numpy(bool)
                r, _ = _auc_rows({**base, "tile_set": LABEL_DATE_SET}, df, m, pos, [LABEL_DATE, REFERENCE])
                for x in r:
                    if x["product"] == LABEL_DATE:
                        x["pair"] = df.attrs["label_date_pair"] + " (scenes)"
                rows += r
    return pd.DataFrame(rows), pd.DataFrame(deltas)


def gate(ndvi_auc: float) -> tuple[str, str]:
    """019's band from the fire's ΔNDVI headline AUC (point estimate)."""
    if not np.isfinite(ndvi_auc):
        return "no ΔNDVI AUC", "did not test the claim"
    for top, band, reported_as in GATE:
        if ndvi_auc <= top:
            return band, reported_as


def stress_reading(d: float, lo: float, hi: float, n_pos: int, n_neg: int) -> str:
    if min(n_pos, n_neg) < ext.MIN_GROUP_N:
        return f"no AUC (a group has fewer than {ext.MIN_GROUP_N} tiles)"
    if not np.isfinite(lo):
        side = "above" if d > 0 else "below" if d < 0 else "at"
        return f"no CI (fewer than {sev.MIN_BLOCKS} blocks); D {side} 0"
    return reading(d, lo, hi, "+")


def _headline(t: pd.DataFrame, f: str, p: str, tile_set: str = "shared") -> pd.DataFrame:
    if not len(t):
        return t
    return t[(t["fire"] == f) & (t["product"] == p) & (t["test"] == ext.HEADLINE_TEST) & (t["tile_set"] == tile_set)]


def stress_readout(fires: list[str], avail: dict[str, list[str]], auc: pd.DataFrame, dauc: pd.DataFrame) -> pd.DataFrame:
    """019's six rows (3 products × 2 fires): D(p) with CI, 017 reading, and the fire's band."""
    rows = []
    for f in fires:
        h = _headline(auc, f, REFERENCE)
        nd = float(h["auc"].iat[0]) if len(h) else np.nan
        band, reported_as = gate(nd)
        for p in PRODUCTS:
            row = {"fire": f, "product": p, "ndvi_auc": nd, "band": band, "reported_as": reported_as,
                   "expected": "D > 0"}
            hit = _headline(dauc, f, p)
            if p not in avail[f] or hit.empty:
                rows.append({**row, "reading": "not available"})
                continue
            x, a = hit.iloc[0], _headline(auc, f, p).iloc[0]
            rows.append({**row, "auc": a["auc"], "auc_lo": a["auc_lo"], "auc_hi": a["auc_hi"], "d": x["auc_delta"],
                         "lo": x["delta_lo"], "hi": x["delta_hi"], "n_pos": x["n_pos"], "n_neg": x["n_neg"],
                         "n_blocks": x["n_blocks"],
                         "reading": stress_reading(x["auc_delta"], x["delta_lo"], x["delta_hi"], x["n_pos"], x["n_neg"])})
    return pd.DataFrame(rows)


def stress_severity(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Pearson and Spearman r of each score with dnbr_mean inside the perimeter (009), reported, not read."""
    rows = []
    target, subset = sev.HEADLINE_TARGET, sev.HEADLINE_SUBSET
    for f, df in tiles.items():
        prods = sev.headline_products(df)
        sets = [("shared", prods + [REFERENCE], prods + [REFERENCE])] + [("own", [p], [p]) for p in prods + [REFERENCE]]
        if f"ok_{LABEL_DATE}" in df:
            sets.append((LABEL_DATE_SET, prods + [REFERENCE, LABEL_DATE], [LABEL_DATE, REFERENCE]))
        for tile_set, cover, scores in sets:
            m = sev.tile_mask(df, cover, subset, target)
            d = df[m]
            y = d[target].to_numpy(float)
            x = {p: d[f"cos_{p}"].to_numpy(float) for p in scores}
            blocks, w = sev._boot_setup(d)
            base = {"fire": f, "subset": subset, "target": target, "tile_set": tile_set, "n": int(m.sum()),
                    "n_blocks": int(blocks.max()) + 1 if len(blocks) else 0}
            out = {p: {**base, "product": p} for p in scores}
            for kind, fn in (("pearson", stats.pearsonr), ("spearman", stats.spearmanr)):
                boots = sev.boot_r(x, y, blocks, w, kind == "spearman") if w is not None else None
                for p in scores:
                    out[p][f"{kind}_r"] = float(fn(x[p], y)[0]) if len(y) > 2 else np.nan
                    out[p][f"{kind}_lo"], out[p][f"{kind}_hi"] = sev.ci(boots[p]) if boots else (np.nan, np.nan)
            rows += out.values()
    return pd.DataFrame(rows)


def stress_clay_cloud(tiles: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """013's Clay cloud check on the 019 shared set: Clay AUC and D(Clay) without controls whose clear_frac < 0.9."""
    rows = []
    for f, df in tiles.items():
        if "clay" not in sev.headline_products(df) or "clay_clear_min" not in df:
            continue
        shared = shared019(df)
        pos, neg = ext.test_masks(df, ext.HEADLINE_TEST)
        cloudy = df["clay_clear_min"].to_numpy(float) < ext.CLEAR_MIN
        for name, keep in (("as is", np.ones(len(df), bool)), ("cloudy controls dropped", ~(neg & cloudy))):
            r, d = _auc_rows({"fire": f, "controls": name, "cloudy_controls": int((neg & cloudy & shared).sum())},
                             df, (pos | neg) & shared & keep, pos, ["clay", REFERENCE], minus=REFERENCE)
            c = r[0]
            rows.append({**{k: v for k, v in c.items() if k != "product"}, "auc_clay": c["auc"],
                         "auc_clay_lo": c["auc_lo"], "auc_clay_hi": c["auc_hi"], "d_clay": d[0]["auc_delta"],
                         "d_clay_lo": d[0]["delta_lo"], "d_clay_hi": d[0]["delta_hi"]})
    return pd.DataFrame(rows)


MECH_TEST = "test tiles"          # burned group vs control on the 019 shared set: the tiles the test scores
MECH_CONTEXT = "019 context"      # inside-perimeter tiles vs control, NDVI coverage: how Marshall's 0.37 → 0.37 was made


def ndvi_mechanism(tiles: dict[str, pd.DataFrame], role: dict[str, str]) -> pd.DataFrame:
    """
    Median summer NDVI pre → post of burned tiles and clean controls; drop = pre − post, gap = burned − control drop.
    Two definitions: MECH_TEST (the test's own tiles) and MECH_CONTEXT (019's context table, which reproduces
    Marshall's 0.37 → 0.37 / 0.37 → 0.40; #113).
    """
    rows = []
    for f, df in tiles.items():
        pre, post = int(df["pre_year"].iat[0]), int(df["post_year"].iat[0])
        ndvi = []
        for year in (pre, post):
            d = pd.read_parquet(sev.product_path(REFERENCE, f, year), columns=["tile_id", "ndvi"])
            if not np.array_equal(d["tile_id"].to_numpy(), df["tile_id"].to_numpy()):
                raise ValueError(f"ndvi {f} {year}: tiles differ from the grid file")
            ndvi.append(d["ndvi"].to_numpy(float))
        g = df["group"].to_numpy()
        shared, ok_ndvi = shared019(df), df[f"ok_{REFERENCE}"].to_numpy(bool)
        defs = {MECH_TEST: ((g == "burned") & shared, (g == "control") & shared),
                MECH_CONTEXT: (df["inside_perimeter"].to_numpy(bool) & ok_ndvi, (g == "control") & ok_ndvi)}
        for name, masks in defs.items():
            row = {"fire": f, "role": role[f], "pair": f"{pre}→{post}", "definition": name}
            for grp, m in zip(("burned", "control"), masks):
                row[f"n_{grp}"] = int(m.sum())
                row[f"{grp}_pre"] = float(np.median(ndvi[0][m])) if m.any() else np.nan
                row[f"{grp}_post"] = float(np.median(ndvi[1][m])) if m.any() else np.nan
                row[f"{grp}_drop"] = row[f"{grp}_pre"] - row[f"{grp}_post"]
            row["gap"] = row["burned_drop"] - row["control_drop"]
            rows.append(row)
    return pd.DataFrame(rows)


def marshall_reference() -> pd.DataFrame:
    """Marshall's headline extent AUCs from 013's results (shared tiles; ΔNDVI on shared ∩ NDVI). Not part of the test."""
    t = _read_five("auc")
    if t is None:
        return pd.DataFrame()
    h = _headline(t, MARSHALL, REFERENCE)
    nd = float(h["auc"].iat[0]) if len(h) else np.nan
    rows = []
    for p in PRODUCTS + [REFERENCE]:
        h = _headline(t, MARSHALL, p)
        if h.empty:
            continue
        x = h.iloc[0]
        rows.append({"fire": MARSHALL, "role": "reference (013; not part of the test)", "product": p,
                     "auc": x["auc"], "auc_lo": x["auc_lo"], "auc_hi": x["auc_hi"], "n_pos": x["n_pos"],
                     "n_neg": x["n_neg"], "n_blocks": x["n_blocks"],
                     "d": x["auc"] - nd if p != REFERENCE else np.nan, "band": gate(nd)[0],
                     "source": str(FIVE_FIRE["auc"])})
    return pd.DataFrame(rows)


# --- tables ---------------------------------------------------------------
def _n(v) -> str:
    return "–" if pd.isna(v) else f"{int(v):,}"


def stress_headline_md(fires: list[str], prod: pd.DataFrame, ro: pd.DataFrame, auc: pd.DataFrame, dauc: pd.DataFrame,
                       sr: pd.DataFrame, cc: pd.DataFrame, mech: pd.DataFrame, mref: pd.DataFrame,
                       counts: pd.DataFrame, run: dict) -> str:
    L = ["# Stress-test fires: the Marshall extent claim (decision 019)", "",
         f"Run {run['time']} · commit {run['commit']}" + (f" · rerun: {run['rerun_reason']}" if run["rerun_reason"] else "")
         + (f" · **{run['rehearsal']}, not a stress-test result**" if run.get("rehearsal") else ""), "",
         "Talk only (10 Dec). Never in five-fire medians, `results_table.py`, the held-out tables or the poster. "
         "Training-free only.", "",
         "**The claim:** where summer greenness misses a fire, embedding change still separates burned from unburned "
         "ground better than ΔNDVI. **The test:** D(p) = AUC(p) − AUC(Landsat ΔNDVI), burned (`burned_frac` ≥ 0.5) vs "
         "clean control, cosine distance vs NDVI(pre) − NDVI(post), on the same tiles and the same block-bootstrap "
         "resamples (5.76 km blocks, 2,000 resamples, seed 29). Expected above 0. Shared tiles: every available "
         "product and NDVI cover the tile; water tiles (WorldCover share ≥ 0.5) excluded.", "",
         "## Products", "", "| Fire | Pair | " + " | ".join(prod.columns[2:]) + " |",
         "|---|---|" + "---|" * (len(prod.columns) - 2)]
    for _, row in prod.iterrows():
        L.append(f"| {_fire(row['fire'])} | {row['pair']} | " + " | ".join(map(str, row.iloc[2:])) + " |")

    L += ["", "## Did the fire test the claim? (019 gate)", "",
          "Band from the fire's ΔNDVI headline AUC (point estimate, shared tiles): ≤ 0.60 Marshall-like (a test), "
          "≤ 0.90 Partial (a partial test), above 0.90 Forest-like (did not test the claim). The NDVI mechanism "
          "columns are reported beside the band; they are not the gate.", "",
          "| Fire | ΔNDVI AUC [95% CI] | Band | Rows reported as | Burned NDVI pre → post | Control NDVI pre → post "
          "| Burned drop | Control drop | Gap |", "|---|---|---|---|---|---|---|---|---|"]

    def mech_cells(f: str, definition: str = MECH_TEST) -> str:
        m = mech[(mech["fire"] == f) & (mech["definition"] == definition)]
        if m.empty:
            return "– | – | – | – | –"
        m = m.iloc[0]
        return (f"{m['burned_pre']:.2f} → {m['burned_post']:.2f} (n = {_n(m['n_burned'])}) | "
                f"{m['control_pre']:.2f} → {m['control_post']:.2f} (n = {_n(m['n_control'])}) | "
                f"{m['burned_drop']:+.2f} | {m['control_drop']:+.2f} | {m['gap']:+.2f}")

    for f in fires:
        h = _headline(auc, f, REFERENCE)
        x = ro[ro["fire"] == f].iloc[0]
        nd = _ci(*h[["auc", "auc_lo", "auc_hi"]].iloc[0]) if len(h) else "–"
        L.append(f"| {_fire(f)} | {nd} | {x['band']} | {x['reported_as']} | {mech_cells(f)} |")
    if len(mref) and MARSHALL not in fires:
        nd = mref[mref["product"] == REFERENCE].iloc[0]
        L.append(f"| *Marshall (reference, 013; not part of the test)* | {nd['auc']:.3f} (no CI, {_n(nd['n_blocks'])} "
                 f"blocks) | {nd['band']} | – | {mech_cells(MARSHALL)} |")
    L += ["", "NDVI mechanism, both definitions. *Test tiles*: the burned group (`burned_frac` ≥ 0.5) and clean controls "
          "on the shared set, the tiles the test scores (used above). *019 context*: tiles inside the perimeter and "
          "clean controls with NDVI coverage, the definition behind 019's Marshall row (0.37 → 0.37 / 0.37 → 0.40).", "",
          "| Fire | Definition | Burned NDVI pre → post | Control NDVI pre → post | Burned drop | Control drop | Gap |",
          "|---|---|---|---|---|---|---|"]
    for f in dict.fromkeys(mech["fire"]):
        for definition in (MECH_TEST, MECH_CONTEXT):
            name = _fire(f) + (" (reference)" if f == MARSHALL and MARSHALL not in fires else "")
            L.append(f"| {name} | {definition} | {mech_cells(f, definition)} |")

    L += ["", "## Readout (019): D(p) = AUC(p) − AUC(ΔNDVI), headline test", "",
          "Read with 017's rule: CI above 0 **agrees**, spans 0 **not shown**, below 0 **disagrees**. Per fire and row; "
          "no count across fires. A row at a Forest-like fire is reported but is not evidence about the claim.", "",
          "| Fire | Band | Product | AUC(p) [95% CI] | AUC(ΔNDVI) | D(p) [95% CI] | n burned / control (blocks) | Reading |",
          "|---|---|---|---|---|---|---|---|"]
    for _, x in ro.iterrows():
        if x["reading"] == "not available":
            L.append(f"| {_fire(x['fire'])} | {x['band']} | {STRESS_LABEL[x['product']]} | not available | | | | – |")
            continue
        L.append(f"| {_fire(x['fire'])} | {x['band']} | {STRESS_LABEL[x['product']]} | "
                 f"{_ci(x['auc'], x['auc_lo'], x['auc_hi'])} | {x['ndvi_auc']:.3f} | "
                 f"{_ci(x['d'], x['lo'], x['hi'], signed=True)} | {_n(x['n_pos'])} / {_n(x['n_neg'])} "
                 f"({_n(x['n_blocks'])}) | {x['reading']} · *{x['reported_as']}* |")
    if len(mref) and MARSHALL not in fires:
        L += ["", "*Marshall, for reference (013's shared set; ΔNDVI on shared ∩ NDVI; 8 blocks, so no CI). "
              "The result this test was built around, not part of it:*", "",
              "| Product | AUC | D vs ΔNDVI (point) | n burned / control |", "|---|---|---|---|"]
        for _, x in mref.iterrows():
            d_txt = "–" if pd.isna(x["d"]) else f"{x['d']:+.3f}"
            L.append(f"| {STRESS_LABEL[x['product']]} | {x['auc']:.3f} | {d_txt} | {_n(x['n_pos'])} / {_n(x['n_neg'])} |")

    L += ["", "## Reported, not read", "", "### AUC by test (shared tiles)", "",
          "Tests: burned (headline), A = low-severity burned, B = partly burned, other-fire check = controls plus "
          "tiles on other MTBS fires. D = AUC − AUC(ΔNDVI) on the same resamples.", "",
          "| Fire | Test | Product | AUC [95% CI] | D [95% CI] | n pos / neg (blocks) |", "|---|---|---|---|---|---|"]
    shared = auc[auc["tile_set"] == "shared"]
    for f in fires:
        for test in ext.TESTS:
            for _, x in shared[(shared["fire"] == f) & (shared["test"] == test)].iterrows():
                dd = dauc[(dauc["fire"] == f) & (dauc["test"] == test) & (dauc["product"] == x["product"])]
                dtxt = _ci(*dd[["auc_delta", "delta_lo", "delta_hi"]].iloc[0], signed=True) if len(dd) else "–"
                L.append(f"| {_fire(f)} | {test} | {STRESS_LABEL[x['product']]} | {_ci(x['auc'], x['auc_lo'], x['auc_hi'])} "
                         f"| {dtxt} | {_n(x['n_pos'])} / {_n(x['n_neg'])} ({_n(x['n_blocks'])}) |")

    L += ["", "### Own tiles (check), headline test", "", "| Fire | Product | AUC [95% CI] | n pos / neg |", "|---|---|---|---|"]
    own = auc[(auc["tile_set"] == "own") & (auc["test"] == ext.HEADLINE_TEST)]
    for _, x in own.iterrows():
        L.append(f"| {_fire(x['fire'])} | {STRESS_LABEL[x['product']]} | {_ci(x['auc'], x['auc_lo'], x['auc_hi'])} "
                 f"| {_n(x['n_pos'])} / {_n(x['n_neg'])} |")

    lab = auc[auc["tile_set"] == LABEL_DATE_SET]
    if len(lab):
        L += ["", "### Label-date S2 ΔNDVI (Woolsey; no expectation, not the gate, never the test)", "",
              "NDVI on MTBS's own two Sentinel-2 scenes (15 Dec 2017 / 15 Dec 2018), pre − post, on the shared tiles it "
              "covers, beside Landsat ΔNDVI on the same tiles.", "",
              "| Fire | Test | Score | AUC [95% CI] | n pos / neg (blocks) |", "|---|---|---|---|---|"]
        for _, x in lab.iterrows():
            L.append(f"| {_fire(x['fire'])} | {x['test']} | {STRESS_LABEL[x['product']]} | "
                     f"{_ci(x['auc'], x['auc_lo'], x['auc_hi'])} | {_n(x['n_pos'])} / {_n(x['n_neg'])} ({_n(x['n_blocks'])}) |")

    L += ["", "### Clay cloud check (013)", ""]
    if len(cc):
        L += ["| Fire | Controls | Cloudy controls | Clay AUC [95% CI] | D(Clay) [95% CI] | n pos / neg |",
              "|---|---|---|---|---|---|"]
        for _, x in cc.iterrows():
            L.append(f"| {_fire(x['fire'])} | {x['controls']} | {x['cloudy_controls']} | "
                     f"{_ci(x['auc_clay'], x['auc_clay_lo'], x['auc_clay_hi'])} | "
                     f"{_ci(x['d_clay'], x['d_clay_lo'], x['d_clay_hi'], signed=True)} | {_n(x['n_pos'])} / {_n(x['n_neg'])} |")
    else:
        L.append("Clay not available.")

    L += ["", "### Severity r (009): cosine distance (ΔNDVI: NDVI loss) vs `dnbr_mean` inside the perimeter", "",
          "| Fire | Tile set | Score | Pearson r [95% CI] | Spearman [95% CI] | n (blocks) |", "|---|---|---|---|---|---|"]
    for _, x in sr.iterrows():
        L.append(f"| {_fire(x['fire'])} | {x['tile_set']} | {STRESS_LABEL[x['product']]} | "
                 f"{_ci(x['pearson_r'], x['pearson_lo'], x['pearson_hi'])} | "
                 f"{_ci(x['spearman_r'], x['spearman_lo'], x['spearman_hi'])} | {_n(x['n'])} ({_n(x['n_blocks'])}) |")
    L += [""] + [f"- {n}" for n in STRESS_NOTES]

    L += ["", "## Tile counts with and without the water rule", "",
          "| Fire | Water rule | Coverage | Tiles | Burned | Control | Other fire | Water | Low burned | Partly burned |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for _, x in counts[counts["coverage"].isin(["labels only", "shared (019)", LABEL_DATE_SET])].iterrows():
        L.append(f"| {_fire(x['fire'])} | {x['water_rule']} | {x['coverage']} | {x['tiles']:,} | {x['burned']:,} | "
                 f"{x['control']:,} | {x['other_fire']:,} | {x['water']:,} | {x['burned_low']:,} | {x['partial']:,} |")
    return "\n".join(L) + "\n"


# --- figure ---------------------------------------------------------------
def stress_figure(fires: list[str], ro: pd.DataFrame, auc: pd.DataFrame, dauc: pd.DataFrame, mref: pd.DataFrame,
                  path: Path) -> None:
    """Left: headline AUC per fire and score, ΔNDVI hollow with a rule through its fire. Right: D(p) with 95% CI."""
    scores = PRODUCTS + [REFERENCE]
    blocks = []   # (label, is_reference, {score: (auc, lo, hi)}, {product: (d, lo, hi)}, note per product)
    for f in fires:
        x = ro[ro["fire"] == f].iloc[0]
        a = {p: tuple(_headline(auc, f, p)[["auc", "auc_lo", "auc_hi"]].iloc[0]) for p in scores
             if len(_headline(auc, f, p))}
        d = {p: tuple(_headline(dauc, f, p)[["auc_delta", "delta_lo", "delta_hi"]].iloc[0]) for p in PRODUCTS
             if len(_headline(dauc, f, p))}
        blocks.append((f"{_fire(f)}\n{x['band']}: {x['reported_as']}", False, a, d))
    if len(mref) and MARSHALL not in fires:
        a = {r.product: (r.auc, r.auc_lo, r.auc_hi) for r in mref.itertuples()}
        d = {r.product: (r.d, np.nan, np.nan) for r in mref.itertuples() if r.product != REFERENCE}
        blocks.append(("Marshall (reference, 013)\nnot part of the test", True, a, d))

    per = len(scores) + 1
    height = 1.7 + 0.3 * per * len(blocks)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, height), sharey=True,
                                   gridspec_kw={"width_ratios": (3, 2)}, facecolor=sev.SURFACE)
    yt, yl = [], []
    vals = [v for _, _, a, _ in blocks for t in a.values() for v in t if np.isfinite(v)]
    xmin = max(0.0, np.floor((min(vals + [0.5]) - 0.02) * 20) / 20)
    for i, (label, is_ref, a, d) in enumerate(blocks):
        top = -i * per
        amount = 0.45 if is_ref else 1.0
        if REFERENCE in a and np.isfinite(a[REFERENCE][0]):   # ΔNDVI: the rule every embedding is read against
            ax1.plot([a[REFERENCE][0]] * 2, [top + 0.4, top - len(scores) + 0.6], color=sev.INK_2, lw=1, zorder=1)
        for j, p in enumerate(scores):
            yy = top - j
            ref = p == REFERENCE
            colour = sev._tint(sev.COLOURS.get(p, sev.INK_2), amount)
            for ax, src in ((ax1, a), (ax2, d)):
                if ax is ax2 and ref:
                    continue
                v = src.get(p)
                if v is None or not np.isfinite(v[0]):
                    ax.annotate(f"{STRESS_LABEL[p]}: not available", (0.01, yy), xycoords=("axes fraction", "data"),
                                va="center", fontsize=7, color=sev.INK_2)
                    continue
                if np.isfinite(v[1]):
                    ax.plot(v[1:], [yy, yy], color=colour, lw=2, solid_capstyle="round", zorder=2)
                ax.scatter([v[0]], [yy], s=46, zorder=3, linewidths=1.6 if ref else 1.5,
                           color=sev.SURFACE if ref else colour, edgecolors=colour if ref else sev.SURFACE)
                if ref:   # beside the marker and its CI, clear of the ΔNDVI rule; left of it near AUC 1
                    right = np.nanmax([v[0], v[2]])
                    left_side = right > 0.9
                    ax.annotate(f"ΔNDVI {v[0]:.3f}", (np.nanmin([v[0], v[1]]) if left_side else right, yy),
                                xytext=(-7 if left_side else 7, 0), textcoords="offset points",
                                ha="right" if left_side else "left", va="center", fontsize=7, color=sev.INK)
                elif ax is ax2:
                    ax.annotate(f"{v[0]:+.3f}".replace("-", "−"), (v[0], yy), xytext=(0, 6),
                                textcoords="offset points", ha="center", fontsize=7, color=sev.INK_2)
        yt.append(top - (len(scores) - 1) / 2)
        yl.append(label)
    ax2.axvline(0, color=sev.INK_2, lw=0.8)
    ax2.margins(x=0.12)
    ax2.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
    ax1.set_xlim(xmin, 1.0)
    ax1.set_xlabel("Burned vs control ROC AUC (training-free)", fontsize=8, color=sev.INK_2)
    ax2.set_xlabel("D = AUC(embedding) − AUC(ΔNDVI); expected > 0", fontsize=8, color=sev.INK_2)
    ax1.set_yticks(yt, yl, fontsize=8, color=sev.INK)
    for ax in (ax1, ax2):
        sev._style(ax)
        ax.grid(axis="y", visible=False)
    ax1.set_ylim(-(len(blocks) - 1) * per - len(scores) + 0.4, 0.9)
    for ax in (ax1, ax2):
        ax.tick_params(axis="y", length=0)
    handles = [matplotlib.lines.Line2D([], [], ls="", marker="o", ms=7, mew=1.6,
                                       color=sev.SURFACE if p == REFERENCE else sev.COLOURS[p],
                                       mec=sev.INK_2 if p == REFERENCE else sev.SURFACE) for p in scores]
    labels = [STRESS_LABEL[p] for p in scores]
    fig.suptitle("Stress-test fires (019): does embedding change beat ΔNDVI where greenness misses the fire?\n"
                 "95% spatial block bootstrap (5.76 km blocks), paired with ΔNDVI on the same tiles; "
                 "no interval below 10 blocks", fontsize=9, color=sev.INK, x=0.01, y=1 - 0.08 / height, ha="left",
                 va="top")
    fig.legend(handles, labels, fontsize=8, frameon=False, loc="upper left", ncol=len(labels),
               bbox_to_anchor=(0.005, 1 - 0.5 / height))
    fig.subplots_adjust(left=0.19, right=0.98, top=1 - 0.8 / height, bottom=0.6 / height, wspace=0.12)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor=sev.SURFACE)
    plt.close(fig)


# --- run, check, dry run ------------------------------------------------------
def stress_products(fires: list[str], avail: dict[str, list[str]]) -> pd.DataFrame:
    return pd.DataFrame([{"fire": f, "pair": "→".join(map(str, bcv.primary_pair(f))),
                          **{STRESS_LABEL[p]: "yes" if p in avail[f] else "not available" for p in PRODUCTS},
                          "Landsat ΔNDVI": "yes" if has_files(REFERENCE, f) else "not available",
                          "Label-date S2 ΔNDVI": ("yes" if f in S2_LABEL_DATES and all(
                              sev.product_path(LABEL_DATE, f, y).exists() for y in S2_LABEL_DATES[f])
                              else "not available" if f in S2_LABEL_DATES else "–"),
                          "Water rule": "yes" if fire_group(f) == "stress" else "not applied (five fire)"}
                         for f in fires])


def stress_evaluate(fires: list[str], products: list[str], out_dir: Path, run: dict, fig_paths: list[Path]) -> None:
    avail = {f: products_at(f, products) for f in fires}
    out_dir.mkdir(parents=True, exist_ok=True)
    run |= {f"products_{f}": " ".join(avail[f]) for f in fires}
    prod = stress_products(fires, avail)
    prod.to_csv(out_dir / "products.csv", index=False)

    raw, ruled = stress_tiles(fires, avail)
    counts = stress_counts({"without": raw, "with (019)": ruled})
    counts.to_csv(out_dir / "counts.csv", index=False)
    class_counts(ruled).to_csv(out_dir / "class_counts.csv", index=False)
    auc, dauc = stress_auc(ruled)
    auc.to_csv(out_dir / "auc.csv", index=False)
    dauc.to_csv(out_dir / "auc_delta_vs_ndvi.csv", index=False)
    ro = stress_readout(fires, avail, auc, dauc)
    ro.to_csv(out_dir / "readout.csv", index=False)
    sr = stress_severity(ruled)
    sr.to_csv(out_dir / "severity_r.csv", index=False)
    cc = stress_clay_cloud(ruled)
    cc.to_csv(out_dir / "clay_cloud.csv", index=False)

    mech_tiles = dict(ruled)
    if MARSHALL not in mech_tiles:
        mech_tiles[MARSHALL] = tf_tiles(MARSHALL, products_at(MARSHALL, PRODUCTS))
    role = {f: ("test" if fire_group(f) == "stress" else "reference (not part of the test)" if f == MARSHALL
                else "rehearsal") for f in mech_tiles}
    mech = ndvi_mechanism(mech_tiles, role)
    mech.to_csv(out_dir / "ndvi_mechanism.csv", index=False)
    mref = marshall_reference()
    mref.to_csv(out_dir / "marshall_reference.csv", index=False)

    (out_dir / "headline.md").write_text(stress_headline_md(fires, prod, ro, auc, dauc, sr, cc, mech, mref, counts, run))
    for path in fig_paths:
        stress_figure(fires, ro, auc, dauc, mref, path)
    log = out_dir / "run_log.csv"
    pd.DataFrame([run]).to_csv(log, mode="a", header=not log.exists(), index=False)
    logger.info("Wrote %s", out_dir)


def _same(rows: list, what: str, got: float, want: float, tol: float = CHECK_TOL) -> None:
    """_compare, where both NaN (no CI on both sides) also counts as a match."""
    if pd.isna(got) and pd.isna(want):
        rows.append({"check": what, "got": got, "want": want, "abs_diff": 0.0, "ok": True})
        return
    _compare(rows, what, float(got), float(want), tol)


def stress_check(out_dir: Path) -> None:
    """
    Run the stress code path on Marshall and Hermits Peak (five fires; no water file, so no water rule) and
    compare with 013's saved AUCs: products on their own tiles, ΔNDVI on the shared tiles (013's shared ∩ NDVI is
    019's shared set), products on shared tiles where the two shared sets have the same tiles. Also checks that
    Marshall's NDVI medians reproduce 019's 0.37 → 0.37 / 0.37 → 0.40. Reads no stress-fire data.
    """
    fires = STRESS_CHECK_FIRES
    avail = {f: products_at(f, PRODUCTS) for f in fires}
    _, tiles = stress_tiles(fires, avail)
    auc, dauc = stress_auc(tiles)
    want = _read_five("auc")
    rows = []
    for f in fires:
        df = tiles[f]
        same_shared = np.array_equal(ext.coverage(df, sev.headline_products(df)), shared019(df))
        logger.info("%s: 013 and 019 shared sets %s", f, "identical" if same_shared else "differ (NDVI gaps)")
        for test in ext.TESTS:
            checks = [(p, "own") for p in avail[f]] + [(REFERENCE, "shared")]
            checks += [(p, "shared") for p in avail[f]] if same_shared else []
            for p, tile_set in checks:
                g = auc[(auc["fire"] == f) & (auc["test"] == test) & (auc["product"] == p) & (auc["tile_set"] == tile_set)]
                w = want[(want["fire"] == f) & (want["test"] == test) & (want["product"] == p)
                         & (want["tile_set"] == tile_set)]
                if g.empty or w.empty:
                    rows.append({"check": f"{f} {test} {p} {tile_set}: row missing", "ok": False})
                    continue
                g, w = g.iloc[0], w.iloc[0]
                for col in ("auc", "auc_lo", "auc_hi", "n_pos", "n_neg"):
                    _same(rows, f"{f} {test} {tile_set} {p} {col}", g[col], w[col])
            # D(p) = AUC(p) − AUC(ΔNDVI) must equal the difference of the two point estimates on the shared set
            for p in avail[f]:
                d = dauc[(dauc["fire"] == f) & (dauc["test"] == test) & (dauc["product"] == p)]
                s = auc[(auc["fire"] == f) & (auc["test"] == test) & (auc["tile_set"] == "shared")].set_index("product")
                if len(d) and np.isfinite(d["auc_delta"].iat[0]):
                    _same(rows, f"{f} {test} D({p}) = AUC difference", d["auc_delta"].iat[0],
                          s.loc[p, "auc"] - s.loc[REFERENCE, "auc"], 1e-12)
    mech = ndvi_mechanism({MARSHALL: tiles[MARSHALL]}, {MARSHALL: "check"}).set_index("definition").loc[MECH_CONTEXT]
    for col, v in MARSHALL_NDVI.items():
        _same(rows, f"Marshall NDVI median {col} (2 dp)", round(mech[col], 2), v, 1e-9)
    out = pd.DataFrame(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_dir / "check.csv", index=False)
    if not out["ok"].all():
        raise SystemExit(f"stress self-check failed on {int((~out['ok']).sum())} of {len(out)} numbers; "
                         f"see {out_dir / 'check.csv'}")
    logger.info("Stress self-check passed: %d numbers (%s)", len(out), out_dir / "check.csv")


def stress_dry_run(fires: list[str], avail: dict[str, list[str]]) -> None:
    """Inputs, coverage, extent groups with and without the water rule, class counts. No metric; nothing written."""
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    logger.info("Products:\n%s", stress_products(fires, avail).to_string(index=False))
    raw, ruled = stress_tiles(fires, avail)
    logger.info("Extent groups by coverage, without and with the water rule:\n%s",
                stress_counts({"without": raw, "with (019)": ruled}).to_string(index=False))
    logger.info("Severity classes after coverage (water rule does not apply inside the perimeter):\n%s",
                class_counts(ruled).to_string(index=False))
    for f in fires:
        t = ruled[f]
        logger.info("%s: other MTBS fires in the window: %s", f, "; ".join(t.attrs["other_fires"]) or "none")
        if "clay_clear_min" in t:
            logger.info("%s: Clay controls with clear_frac < %.1f in either scene: %d", f, ext.CLEAR_MIN,
                        int(((t["group"] == "control") & (t["clay_clear_min"] < ext.CLEAR_MIN)).sum()))
    logger.info("Dry run done; nothing written")


def stress_main(args) -> None:
    fires = args.fires or list(STRESS_FIRES)
    if bad := [f for f in fires if f not in STRESS_FIRES]:
        raise SystemExit(f"--fire-set stress takes stress fires only (019); got {bad}")
    out_dir = args.out_dir or STRESS_OUT_DIR
    check_out_dir(out_dir, STRESS_OUT_DIR, "019")
    stamp = {"time": dt.datetime.now().isoformat(timespec="seconds"), "commit": _git()}
    if args.check:
        stress_check(out_dir)
        rehearsal = out_dir / "check_run"
        stress_evaluate(STRESS_CHECK_FIRES, args.products, rehearsal,
                        stamp | {"rerun_reason": "", "rehearsal": "five-fire rehearsal (Marshall, Hermits Peak)"},
                        [rehearsal / STRESS_FIG.name])
        return
    for f in fires:
        if not (has_files("alphaearth", f) and has_files(REFERENCE, f)):
            raise SystemExit(f"{f}: AlphaEarth or NDVI missing; under 019's drop rule the fire is dropped, not run")
    avail = {f: products_at(f, args.products) for f in fires}
    if args.dry_run:
        stress_dry_run(fires, avail)
        return
    if (out_dir / "headline.md").exists() and not args.rerun_reason:
        raise SystemExit(f"{out_dir / 'headline.md'} exists: the stress run happens once (019). A rerun is allowed "
                         "only to fix a bug; pass --rerun-reason and record it on #113.")
    missing = {f: sorted(set(args.products) - set(avail[f])) for f in fires}
    if any(missing.values()) and dt.date.today() < STRESS_CUTOFF:
        raise SystemExit(f"products missing {missing}: 019 runs once every product is in or after the "
                         f"{STRESS_CUTOFF:%a %d %b} cut-off, so a late product cannot shrink the shared set after "
                         "numbers are seen")
    for p in args.products:
        bcv.reference_check(p)
    stress_evaluate(fires, args.products, out_dir, stamp | {"rerun_reason": args.rerun_reason or ""},
                    [out_dir / STRESS_FIG.name, STRESS_FIG])


# ---------------------------------------------------------------------------
# ΔNDVI severity r (decision 023, #124): training-free, the held-out fires, run once
#
# Pearson r (Spearman beside it) of Landsat NDVI loss against dnbr_mean inside the perimeter, primary
# pair, on each fire's 009 shared set (the tiles its embedding severity r uses) ∩ NDVI-covered tiles,
# with 009's block bootstrap. At the five fires this is 011's Q1 row, which --check must reproduce.
# Amends 014 rule 3 for this one metric; nothing else on the held-out fires changes.
# ---------------------------------------------------------------------------
NDVI_SEV_DIR = Path("results/ndvi_severity")
DECISION_023 = Path(__file__).resolve().parents[2] / "docs" / "decisions" / "023-seven-fire-medians.md"
Q1_PATH = Path("results/beyond_ndvi/q1.csv")
NDVI_SEV_SET = "shared ∩ ndvi"


def status_023() -> str:
    import re
    m = re.search(r"^\*\*Status:\*\*\s*(.+)$", DECISION_023.read_text(), re.M)
    return m.group(1).strip() if m else "unknown"


def ndvi_severity_tiles(fire_key: str) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, list[str]]:
    """Per-tile table, the 009 shared inside mask, and that mask ∩ NDVI coverage (023). No metric."""
    prods = products_at(fire_key, PRODUCTS)
    df = tf_tiles(fire_key, prods)
    shared = sev.tile_mask(df, sev.headline_products(df), sev.HEADLINE_SUBSET, sev.HEADLINE_TARGET)
    return df, shared, shared & df[f"ok_{REFERENCE}"].to_numpy(bool), sev.headline_products(df)


def ndvi_severity(fire_key: str) -> list[dict]:
    df, shared, m, prods = ndvi_severity_tiles(fire_key)
    d = df[m]
    y = d[sev.HEADLINE_TARGET].to_numpy(float)
    x = {REFERENCE: d[f"cos_{REFERENCE}"].to_numpy(float)}   # NDVI loss, pre − post (013)
    blocks, w = sev._boot_setup(d)
    row = {"fire": fire_key, "pair": "→".join(map(str, FIRE_YEAR_CONFIG[fire_key]["primary"])),
           "subset": sev.HEADLINE_SUBSET, "target": sev.HEADLINE_TARGET, "tile_set": NDVI_SEV_SET,
           "shared_products": "+".join(prods), "n_shared": int(shared.sum()), "n": int(m.sum()),
           "n_dropped_no_ndvi": int((shared & ~m).sum()),
           "n_blocks": int(blocks.max()) + 1 if len(blocks) else 0, "product": REFERENCE}
    for kind, fn in (("pearson", stats.pearsonr), ("spearman", stats.spearmanr)):
        boots = sev.boot_r(x, y, blocks, w, kind == "spearman") if w is not None else None
        row[f"{kind}_r"] = float(fn(x[REFERENCE], y)[0])
        row[f"{kind}_lo"], row[f"{kind}_hi"] = sev.ci(boots[REFERENCE]) if boots else (np.nan, np.nan)
    return [row]


def ndvi_severity_check(out_dir: Path) -> pd.DataFrame:
    """023's check: the same code at the five fires reproduces 011's Q1 r(NDVI loss, dnbr_mean). Public numbers only."""
    q1 = pd.read_csv(Q1_PATH)
    q1 = q1[(q1["x"] == "ndvi_loss") & (q1["y"] == "dnbr_mean") & (q1["subset"] == sev.HEADLINE_SUBSET)]
    rows = []
    for f in TRAIN_FIRES:
        got = ndvi_severity(f)[0]
        for kind in ("pearson", "spearman"):
            ref = q1[(q1["fire"] == f) & (q1["method"] == kind)].iloc[0]
            for col, want in [("r", ref["r"]), ("lo", ref["lo"]), ("hi", ref["hi"]), ("n", ref["n"])]:
                g = got["n"] if col == "n" else got[f"{kind}_{col}"]
                ok = (pd.isna(g) and pd.isna(want)) or (not pd.isna(g) and not pd.isna(want)
                                                         and abs(float(g) - float(want)) <= 1e-12)
                rows.append({"fire": f, "method": kind, "what": col, "got": g, "q1": want, "ok": bool(ok)})
    chk = pd.DataFrame(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    chk.to_csv(out_dir / "check.csv", index=False)
    bad = chk[~chk["ok"]]
    if len(bad):
        raise SystemExit(f"023 check FAILED: {len(bad)} of {len(chk)} cells differ from 011's Q1\n{bad.to_string()}")
    logger.info("023 check passed: %d cells at the five fires equal 011's Q1 (r, CI, n; Pearson and Spearman)",
                len(chk))
    return chk


def ndvi_severity_main(args) -> None:
    out_dir = args.out_dir or NDVI_SEV_DIR
    check_out_dir(out_dir, NDVI_SEV_DIR, "023")
    fires = args.fires or list(HELD_OUT_FIRES)
    if bad := [f for f in fires if f not in HELD_OUT_FIRES]:
        raise SystemExit(f"--fire-set ndvi_severity computes the held-out fires only (023; the five are 011's Q1); "
                         f"got {bad}")
    if args.check:
        ndvi_severity_check(out_dir / "check")
        return
    if args.dry_run:   # coverage only: tile counts, no feature compared with a label
        for f in fires:
            _, shared, m, prods = ndvi_severity_tiles(f)
            logger.info("%s: shared inside %d (%s), with ΔNDVI %d, dropped %d", f, shared.sum(), "+".join(prods),
                        m.sum(), (shared & ~m).sum())
        return
    if not status_023().startswith("Accepted"):
        raise SystemExit(f"023 is '{status_023()}': no ΔNDVI severity r on a held-out fire until `accept 023`.")
    log = out_dir / "run_log.csv"
    if log.exists() and not args.rerun_reason:
        raise SystemExit(f"{log} exists: the 023 run happens once. A rerun is allowed only to fix a bug; pass "
                         "--rerun-reason and record it on #124.")
    for f in fires:
        if not has_files(REFERENCE, f):
            raise SystemExit(f"{f}: NDVI missing")
    out_dir.mkdir(parents=True, exist_ok=True)
    r = pd.DataFrame([row for f in fires for row in ndvi_severity(f)])
    r.to_csv(out_dir / "severity_r.csv", index=False)
    run = {"time": dt.datetime.now().isoformat(timespec="seconds"), "commit": _git(), "fires": "+".join(fires),
           "decision": "023", "rerun_reason": args.rerun_reason or ""}
    pd.DataFrame([run]).to_csv(log, mode="a", header=not log.exists(), index=False)
    logger.info("Wrote %s\n%s", out_dir, r[["fire", "n", "n_dropped_no_ndvi", "pearson_r", "pearson_lo",
                                             "pearson_hi"]].to_string(index=False))


# ---------------------------------------------------------------------------
# Predictions-only refit (#130): an exception to 014's "test once", approved by the user on 2026-12-04
#
# Refits the 004 severity models exactly as the 23 Nov run did (same fires, products, tiles, features,
# k values and penalty search, through trained_inputs / trained_predictions / trained_scores) and keeps
# the per-tile predictions. Valid only if the refit reproduces every severity row of
# results/held_out/trained.csv to PRED_TOL; otherwise check.csv is written and nothing else.
# Writes only results/held_out_predictions/. New numbers: per-tile predictions and the slope of each fit.
# ---------------------------------------------------------------------------
PRED_OUT_DIR = Path("results/held_out_predictions")
PRED_TOL = 1e-9
PRED_CHECK_COLS = ("n", "n_blocks", "penalty", "penalty_binding", "r2", "r2_lo", "r2_hi", "r", "r_lo", "r_hi", "rmse")
PRED_PRODUCTS = PRODUCTS + [REFERENCE]
PRED_FIG_PRODUCTS = (REFERENCE, "clay")   # the slide's contrast (#130): ΔNDVI squeezed to the middle, Clay near 1 : 1
PRED_COLORS = {"points": "#257de0", "fit": "#f47230", "one_to_one": "#666666", "text": "#191919"}


def _check_row(rows: list, what: str, got: float, want: float, tol: float = PRED_TOL) -> None:
    both_nan = not np.isfinite(got) and not np.isfinite(want)
    ok = bool(both_nan or (np.isfinite(got) and np.isfinite(want) and abs(got - want) <= tol))
    rows.append({"check": what, "got": got, "want": want, "abs_diff": abs(got - want) if not both_nan else 0.0,
                 "ok": ok})
    if not ok:
        logger.error("check %-70s got %r want %r MISMATCH", what, got, want)


def reproduce_check(tr: pd.DataFrame, saved: pd.DataFrame) -> list[dict]:
    """Every severity row of the saved trained.csv against the refit, column by column (and no row extra or missing)."""
    key = ["fire", "task", "k", "tile_set", "product"]
    want = saved[saved["task"] == "severity"].set_index(key)
    got = tr[tr["task"] == "severity"].set_index(key)
    rows = []
    for idx in want.index.union(got.index):
        name = " ".join(map(str, idx))
        if idx not in got.index or idx not in want.index:
            rows.append({"check": f"{name}: row", "got": float(idx in got.index), "want": float(idx in want.index),
                         "abs_diff": 1.0, "ok": False})
            logger.error("check %s: row in only one of refit / trained.csv", name)
            continue
        for col in PRED_CHECK_COLS:
            _check_row(rows, f"{name} {col}", float(got.at[idx, col]), float(want.at[idx, col]))
    return rows


def prediction_table(preds: dict, ok: dict, tables: dict[str, pd.DataFrame],
                     shared: dict[str, np.ndarray]) -> pd.DataFrame:
    """k = all predictions on each fire's shared set (ΔNDVI: shared ∩ NDVI), the tiles trained.csv's headline rows use."""
    parts = []
    for f, t in tables.items():
        valid, y = task_valid(t, "severity")
        for p in PRED_PRODUCTS:
            k = (f, p, "severity", str(bcv.HEADLINE_K))
            if k not in preds:
                continue
            m = valid & shared[f] & (ok[(f, p)] if p == REFERENCE else True)
            parts.append(pd.DataFrame({"fire": f, "tile_id": t["tile_id"].to_numpy()[m], "product": p,
                                       "k": str(bcv.HEADLINE_K), "tile_set": "shared",
                                       "observed_dnbr": y[m], "predicted_dnbr": preds[k][0][m]}))
    return pd.concat(parts, ignore_index=True)


def check_table(pred: pd.DataFrame, saved: pd.DataFrame) -> list[dict]:
    """The written predictions themselves give back trained.csv's headline n, R², r and RMSE."""
    rows = []
    for (f, p), g in pred.groupby(["fire", "product"], sort=False):
        s = saved[(saved["fire"] == f) & (saved["product"] == p) & (saved["task"] == "severity")
                  & (saved["k"] == str(bcv.HEADLINE_K)) & (saved["tile_set"] == "shared")].iloc[0]
        y, v = g["observed_dnbr"].to_numpy(), g["predicted_dnbr"].to_numpy()
        name = f"predictions.csv {f} {p}"
        _check_row(rows, f"{name} n", float(len(g)), float(s["n"]))
        _check_row(rows, f"{name} r2", r2_score(y, v), float(s["r2"]))
        _check_row(rows, f"{name} r", float(stats.pearsonr(y, v)[0]), float(s["r"]))
        _check_row(rows, f"{name} rmse", float(np.sqrt(np.mean((y - v) ** 2))), float(s["rmse"]))
    return rows


def slope_table(pred: pd.DataFrame) -> pd.DataFrame:
    """OLS of predicted on observed per fire × product. slope = r × SD(pred) / SD(obs): below 1 means squeezed."""
    rows = []
    for (f, p), g in pred.groupby(["fire", "product"], sort=False):
        y, v = g["observed_dnbr"].to_numpy(), g["predicted_dnbr"].to_numpy()
        slope, intercept = np.polyfit(y, v, 1)
        rows.append({"fire": f, "product": p, "n": len(g), "slope": slope, "intercept": intercept,
                     "r": float(stats.pearsonr(y, v)[0]), "r2": r2_score(y, v),
                     "sd_ratio": float(np.std(v) / np.std(y)),
                     "mean_observed": float(y.mean()), "mean_predicted": float(v.mean())})
    return pd.DataFrame(rows)


def prediction_figure(pred: pd.DataFrame, slopes: pd.DataFrame, fire_key: str, path: Path) -> None:
    """Quick look for the slide: ΔNDVI and Clay side by side, 1 : 1 line and fitted line, one fire."""
    fig, axes = plt.subplots(1, len(PRED_FIG_PRODUCTS), figsize=(9, 4.4), sharex=True, sharey=True)
    g_all = pred[pred["fire"] == fire_key]
    lo = min(g_all["observed_dnbr"].min(), g_all["predicted_dnbr"].min())
    hi = max(g_all["observed_dnbr"].max(), g_all["predicted_dnbr"].max())
    pad = 0.03 * (hi - lo)
    lim = (lo - pad, hi + pad)
    for ax, p in zip(axes, PRED_FIG_PRODUCTS):
        g = g_all[g_all["product"] == p]
        s = slopes[(slopes["fire"] == fire_key) & (slopes["product"] == p)].iloc[0]
        ax.scatter(g["observed_dnbr"], g["predicted_dnbr"], s=8, alpha=0.35, color=PRED_COLORS["points"],
                   linewidths=0, rasterized=True)
        ax.plot(lim, lim, color=PRED_COLORS["one_to_one"], lw=1.5, ls=(0, (4, 3)))
        xs = np.array(lim)
        ax.plot(xs, s["intercept"] + s["slope"] * xs, color=PRED_COLORS["fit"], lw=2)
        ax.annotate("1 : 1", xy=(lim[1], lim[1]), xytext=(-4, -14), textcoords="offset points", ha="right",
                    color=PRED_COLORS["one_to_one"], fontsize=9)
        ax.text(0.03, 0.97, f"fit: slope {s['slope']:.2f}\nR² {s['r2']:.2f} · r {s['r']:.2f} · n {int(s['n']):,}",
                transform=ax.transAxes, va="top", fontsize=9, color=PRED_COLORS["text"])
        ax.set_title(LABEL[p] if p != REFERENCE else "Landsat ΔNDVI", fontsize=11, color=PRED_COLORS["text"])
        ax.set_xlim(lim)
        ax.set_ylim(lim)
        ax.set_aspect("equal")
        ax.set_xlabel("Observed MTBS dNBR (tile mean)")
        ax.grid(color="#e6e6e6", lw=0.6)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("Predicted dNBR (trained on the five fires)")
    fig.suptitle(f"{_fire(fire_key)} (held out): predicted vs observed severity, k = all, shared tiles",
                 fontsize=11, color=PRED_COLORS["text"])
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def predictions_main(args) -> None:
    out_dir = args.out_dir or PRED_OUT_DIR
    check_out_dir(out_dir, PRED_OUT_DIR, "#130: predictions-only refit")
    if args.check or args.dry_run:
        raise SystemExit("--predictions takes neither --check nor --dry-run")
    if (args.fires and sorted(args.fires) != sorted(HELD_OUT_FIRES)) or sorted(args.products) != sorted(PRODUCTS):
        raise SystemExit("--predictions refits the 23 Nov run as it was: every held-out fire and every product")
    if (out_dir / "predictions.csv").exists() and not args.rerun_reason:
        raise SystemExit(f"{out_dir / 'predictions.csv'} exists: the refit runs once (#130). Pass --rerun-reason "
                         "for a bug fix and record it on #130.")
    fires = list(HELD_OUT_FIRES)
    saved = pd.read_csv(OUT_DIR / "trained.csv", dtype={"k": str})
    source = pd.read_csv(OUT_DIR / "run_log.csv").iloc[-1]
    avail = {f: products_at(f, PRODUCTS) for f in fires}
    for f in fires:
        if " ".join(avail[f]) != source[f"products_{f}"]:
            raise SystemExit(f"{f}: products now {avail[f]}, the run had {source[f'products_{f}']!r}")
    for p in PRODUCTS:
        bcv.reference_check(p)

    tiles = {f: tf_tiles(f, avail[f]) for f in fires}
    tables, shared = trained_inputs(tiles)
    preds, ok = trained_predictions({f: avail[f] + [REFERENCE] for f in fires}, TRAIN_FIRES, tables, PRED_PRODUCTS,
                                    tasks=("severity",))
    tr, _ = trained_scores(preds, ok, tables, shared)
    pred = prediction_table(preds, ok, tables, shared)
    check = pd.DataFrame(reproduce_check(tr, saved) + check_table(pred, saved))
    out_dir.mkdir(parents=True, exist_ok=True)
    check.to_csv(out_dir / "check.csv", index=False)
    n_bad = int((~check["ok"]).sum())
    logger.info("reproduce check: %d of %d values match trained.csv to %g", len(check) - n_bad, len(check), PRED_TOL)
    if n_bad:
        raise SystemExit(f"refit does not reproduce trained.csv ({n_bad} mismatches, {out_dir / 'check.csv'}): "
                         "no predictions written. Report on #130.")

    pred.to_csv(out_dir / "predictions.csv", index=False)
    slopes = slope_table(pred)
    slopes.to_csv(out_dir / "slope.csv", index=False)
    for f in fires:
        prediction_figure(pred, slopes, f, out_dir / f"quicklook_{f}.png")
    run = {"time": dt.datetime.now().isoformat(timespec="seconds"), "commit": _git(),
           "rerun_reason": args.rerun_reason or "", "source_run": f"{source['time']} {source['commit']}",
           "n_checked": len(check), "max_abs_diff": float(check["abs_diff"].max())}
    log = out_dir / "run_log.csv"
    pd.DataFrame([run]).to_csv(log, mode="a", header=not log.exists(), index=False)
    logger.info("Wrote %s", out_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Held-out fires (decision 014): train on the five, test once.")
    parser.add_argument("--fire-set", choices=["held_out", "stress", "ndvi_severity"], default="held_out",
                        help="held_out: decision 014/017 (default). stress: decision 019, training-free only, "
                             "results/stress_fires/. ndvi_severity: decision 023, training-free ΔNDVI severity r "
                             "on the held-out fires, results/ndvi_severity/.")
    parser.add_argument("--fires", nargs="+", choices=list(HELD_OUT_FIRES) + list(STRESS_FIRES), default=None)
    parser.add_argument("--products", nargs="+", choices=PRODUCTS, default=PRODUCTS)
    parser.add_argument("--out-dir", type=Path, default=None)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="Five-fire self-check, then a rehearsal of the whole run (held_out: Camp, trained on the "
                           "other four; stress: Marshall and Hermits Peak) into <out-dir>/check_run/. Reads no "
                           "held-out or stress data.")
    mode.add_argument("--dry-run", action="store_true", help="Load the inputs; counts only, no metric, no output.")
    mode.add_argument("--rerun-reason", help="Allow a rerun over existing results: the bug it fixes and the issue "
                                             "comment that records it (#86 for held_out, 014 rule 3; #113 for stress).")
    parser.add_argument("--predictions", action="store_true",
                        help="#130: refit the 004 severity models of the held-out run, check they reproduce "
                             "results/held_out/trained.csv, then write per-tile predictions and slopes to "
                             "results/held_out_predictions/ only.")
    args = parser.parse_args()
    if args.predictions:
        if args.fire_set != "held_out":
            raise SystemExit("--predictions is for --fire-set held_out only")
        predictions_main(args)
        return
    if args.fire_set == "stress":
        stress_main(args)
        return
    if args.fire_set == "ndvi_severity":
        ndvi_severity_main(args)
        return
    args.fires = args.fires or list(HELD_OUT_FIRES)
    if bad := [f for f in args.fires if f not in HELD_OUT_FIRES]:
        raise SystemExit(f"--fire-set held_out takes held-out fires only (014); got {bad}")
    args.out_dir = args.out_dir or OUT_DIR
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
