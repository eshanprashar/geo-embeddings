"""
beyond_ndvi.py — the beyond-NDVI test (#31): Q1 and Q2 of the abstract, on the a480 grid.

  Q1  Does embedding change track ΔNDVI? If almost perfectly, an embedding is mostly a
      greenness index. Pearson and Spearman r of cosine distance and of ‖d‖ (d = x_post −
      x_pre) against NDVI loss (−ΔNDVI), with 95% spatial block-bootstrap CIs (decision 009).
      Reference rows on the same tiles: r(NDVI loss, dNBR) and r(cosine distance, dNBR).
  Q2  Do embeddings predict severity beyond ΔNDVI? On the same tiles and folds:
        A  ndvi        dnbr_mean ~ ΔNDVI
        E  {p}         dnbr_mean ~ PC1…PCk of d (embedding alone, the #30 model)
        B  ndvi+{p}    dnbr_mean ~ ΔNDVI + PC1…PCk of d (ΔNDVI bypasses the PCA)
      StandardScaler → PCA → Ridge with the penalty chosen by inner CV (decision 004,
      `block_cv.cv_predict`). Headline k = all, k = 10 beside it. Schemes: leave-one-fire-out
      (headline) and within-fire block CV (5.76 km blocks, 5 folds, 3 repeats). The gain B − A
      in R² and r gets (i) the spread of per-fold differences (within fire) and (ii) a 95%
      paired block bootstrap on the out-of-fold predictions (A and B on the same resampled
      blocks; per fire, no CI below 10 blocks).
      Also: RMSE of A, E and B per dnbr6_mode class, and one check row with the embedding's
      mean + std/min/max features (decision 005) at k = all.

Tiles (decisions 001, 007, 009): each fire's primary pair, inside the perimeter, labels
n_valid >= 231 and burned_frac not NaN, and the **shared** set: NDVI and every embedding
product n_pixels >= 0.9 × expected in both years. A product enters when its files exist
for every fire's primary pair (Clay is picked up when #26 writes `processed/clay/`).

Marshall (107 inside tiles, 4 blocks): no CI. Its MTBS label compares March scenes while
NDVI is a Jun–Sep median (decision 006). Summaries give the median over all five fires
(decision 004) and over the four large fires (decision 009 keeps Marshall out of averages).

Landsat 9 check (#20 handoff): mean ndvi_n_obs per year of each pair, and r(ΔNDVI,
Δndvi_n_obs) on clean control tiles, where ΔNDVI should not track the observation count.

Outputs (results/beyond_ndvi/, gitignored):
  q1.csv               r of each (x, y) pair per fire × subset, with CIs
  landsat9_check.csv   ndvi_n_obs per pair year; r(ΔNDVI, Δn_obs) on clean controls
  q2_scores.csv        one row per scheme × fire × model × k × repeat
  q2_gain.csv          per scheme × fire × product × k: A, E, B and the gain B − A with CIs
  q2_summary.csv       gain summarised over fires (median of 5, median of 4 large)
  q2_classes.csv       RMSE per dnbr6_mode class for A, E and B
  headline.md          the Q1 and Q2 tables in Markdown
  q1.png, q2_gain.png

Same-scene Sentinel-2 control (decision 015, #78): `--baseline s2a_nbr` or `s2a_ndvi` swaps
model A's feature for ΔNBR or ΔNDVI from the exact Clay recipe A scenes (`processed/s2a/`).
The tile set then also needs s2a coverage, and Q1 gets training-free reference rows for both S2
indices (S2 index loss = pre − post vs dNBR). `--also-cover s2a` keeps the Landsat baseline on
that same reduced set (the reference run). `--features mean` skips the mean + stats check.
Landsat NDVI is always loaded: its coverage, NDVI loss (Q1) and the Landsat 9 check do not
depend on the baseline. Output column names (`r2_ndvi`, `r_ndvi`, …) mean "baseline A"; the
`baseline` column names it.

Usage (from the project root; ~5 min for AlphaEarth + TESSERA):
  python src/analysis/beyond_ndvi.py
  python src/analysis/beyond_ndvi.py --products alphaearth --fires camp_fire creek_fire dixie_fire --repeats 1
  python src/analysis/beyond_ndvi.py --baseline s2a_nbr --features mean --out-dir results/beyond_ndvi_s2a_nbr
  python src/analysis/beyond_ndvi.py --baseline s2a_ndvi --features mean --out-dir results/beyond_ndvi_s2a_ndvi
  python src/analysis/beyond_ndvi.py --baseline ndvi --also-cover s2a --features mean --out-dir results/beyond_ndvi_s2a_landsat
"""
import argparse
import logging
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import r2_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import DNBR6_CLASSES, FIRE_YEAR_CONFIG, FIRES, GRID_COVERAGE_MIN, EXPECTED_N_PIXELS  # noqa: E402
from grid import load_grid  # noqa: E402

import block_cv as bcv  # noqa: E402
import severity_a480 as sev  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

OUT_DIR = Path("results/beyond_ndvi")
EMBEDDING_PRODUCTS = ["alphaearth", "tessera", "clay"]   # used when their files exist (decision 009)
# Model A's feature: name → (product folder, value column). Set once in main() (--baseline).
BASELINES = {"ndvi": ("ndvi", None), "s2a_nbr": ("s2a", "nbr"), "s2a_ndvi": ("s2a", "ndvi")}
BASELINE = "ndvi"
FEATURE_SETS = ("mean", "mean+stats")   # --features mean drops the mean + stats check
S2A_INDICES = ("nbr", "ndvi")
KS = (bcv.COMPARE_K, bcv.HEADLINE_K)                     # k = 10 beside the headline k = all
LARGE_FIRES = ["camp_fire", "creek_fire", "dixie_fire", "hermits_peak_fire"]
FLAG = {"marshall_fire": "MTBS initial assessment (March scenes) vs Jun–Sep NDVI; 4 blocks, no CI"}
SUBSETS = ["inside_perimeter", "ring"]                   # Q1: headline subset, and burned + unburned ground
LABEL = {"alphaearth": "AlphaEarth", "tessera": "TESSERA v1.1", "clay": "Clay", "ndvi": "ΔNDVI",
         "s2a_nbr": "S2 ΔNBR (same scene)", "s2a_ndvi": "S2 ΔNDVI (same scene)"}
COLOURS = sev.COLOURS                                    # one colour per product across the poster


# ---------------------------------------------------------------------------
# Inputs: one shared tile table per fire
# ---------------------------------------------------------------------------
def products_available(products: list[str], fires: list[str]) -> list[str]:
    keep = []
    for p in products:
        missing = [f for f in fires if not all(bcv.product_path(p, f, y).exists() for y in bcv.primary_pair(f))]
        if missing:
            logger.info("%s: no files for %s; left out", p, ", ".join(missing))
        else:
            keep.append(p)
    return keep


def fire_data(fire_key: str, products: list[str], cover: list[str]) -> dict:
    """
    Tile table (ring) with per-tile Landsat ΔNDVI, cosine distance and ‖d‖ per product, coverage
    flags, the baseline's change column (`dn`), and the difference matrices (mean, and mean + stats
    when FEATURE_SETS has it) per product. `cover` lists extra products the shared set needs
    (s2a). Rows in grid order.
    """
    pre, post = bcv.primary_pair(fire_key)
    t0 = bcv.tile_table(fire_key, pre, post)
    t, dn = bcv.change_data("ndvi", fire_key, pre, post, "mean", t=t0)
    t = t.rename(columns={"product_ok": "ok_ndvi"})
    t["d_ndvi"] = dn[:, 0]
    t["ndvi_loss"] = -dn[:, 0]
    nobs = {}
    for year in (pre, post):
        nobs[year] = pd.read_parquet(bcv.product_path("ndvi", fire_key, year), columns=["ndvi_n_obs"])["ndvi_n_obs"]
    t["n_obs_pre"], t["n_obs_post"] = nobs[pre].to_numpy(float), nobs[post].to_numpy(float)
    if "s2a" in cover:  # decision 015: same-scene S2 indices, loss = pre − post (the sign of dNBR)
        ok_s2a = np.ones(len(t), bool)
        for col in S2A_INDICES:
            ts, ds = bcv.change_data("s2a", fire_key, pre, post, "mean", t=t0, column=col)
            t[f"s2a_{col}_loss"] = -ds[:, 0]
            ok_s2a &= ts["product_ok"].to_numpy(bool)
            if BASELINE == f"s2a_{col}":
                dn = ds
        t["ok_s2a"] = ok_s2a
    D = {}
    for p in products:
        tp, d = bcv.change_data(p, fire_key, pre, post, "mean", t=t0)
        t[f"ok_{p}"] = tp["product_ok"].to_numpy()
        D[p] = {"mean": d}
        if "mean+stats" in FEATURE_SETS:
            D[p]["mean+stats"] = bcv.change_data(p, fire_key, pre, post, "mean+stats", t=t0)[1]
        _, xa = bcv.load_product(p, fire_key, pre, "mean")
        _, xb = bcv.load_product(p, fire_key, post, "mean")
        t[f"cos_{p}"] = 1 - (xa * xb).sum(1) / (np.linalg.norm(xa, axis=1) * np.linalg.norm(xb, axis=1))
        t[f"norm_{p}"] = np.linalg.norm(d, axis=1)
    covered = ["ndvi", *cover, *products]
    ok = t["ok_ndvi"].to_numpy(bool).copy()
    for p in covered[1:]:
        ok &= t[f"ok_{p}"].to_numpy(bool)
    t["shared_ok"] = ok
    t["ring"] = True
    t["pre_year"], t["post_year"] = pre, post
    base_set = t["ok_ndvi"].to_numpy(bool).copy()  # 011's shared set, before the extra coverage
    for p in products:
        base_set &= t[f"ok_{p}"].to_numpy(bool)
    lost = int((t["severity_ok"].to_numpy(bool) & base_set & ~ok).sum())
    logger.info("%s %d→%d: %d inside-perimeter tiles in the shared set (%s)%s", fire_key, pre, post,
                int((ok & t["severity_ok"]).sum()), ", ".join(covered),
                f"; {lost} lost to {', '.join(cover)} coverage" if cover else "")
    return {"t": t, "D": D, "dn": dn}


# ---------------------------------------------------------------------------
# Q1
# ---------------------------------------------------------------------------
def q1(data: dict, products: list[str]) -> pd.DataFrame:
    """r of embedding change vs NDVI loss, and reference rows vs dNBR, with block-bootstrap CIs."""
    rows = []
    for fire_key, fd in data.items():
        t = fd["t"]
        for subset in SUBSETS:
            m = t["shared_ok"].to_numpy(bool) & t["label_ok"].to_numpy(bool) & t[subset].to_numpy(bool)
            d = t[m]
            blocks, w = sev._boot_setup(d)
            n_blocks = int(blocks.max()) + 1 if len(blocks) else 0
            tests = {  # y → {x name: column}
                "ndvi_loss": {f"{kind}_{p}": f"{kind}_{p}" for p in products for kind in ("cos", "norm")},
                "dnbr_mean": {"ndvi_loss": "ndvi_loss",
                              **{f"s2a_{c}_loss": f"s2a_{c}_loss" for c in S2A_INDICES if f"s2a_{c}_loss" in t},
                              **{f"cos_{p}": f"cos_{p}" for p in products}},
            }
            for yname, xs in tests.items():
                y = d[yname].to_numpy(float)
                x = {k: d[c].to_numpy(float) for k, c in xs.items()}
                for method, fn in (("pearson", stats.pearsonr), ("spearman", stats.spearmanr)):
                    boots = sev.boot_r(x, y, blocks, w, method == "spearman") if w is not None else None
                    for k in x:
                        lo, hi = sev.ci(boots[k]) if boots else (np.nan, np.nan)
                        rows.append({"fire": fire_key, "subset": subset, "n": int(m.sum()), "n_blocks": n_blocks,
                                     "x": k, "y": yname, "method": method, "r": float(fn(x[k], y)[0]),
                                     "lo": lo, "hi": hi, "flag": FLAG.get(fire_key, "")})
    return pd.DataFrame(rows)


def landsat9_check(data: dict) -> pd.DataFrame:
    """ndvi_n_obs per pair year (inside the perimeter and clean controls), r(ΔNDVI, Δn_obs) on clean controls."""
    rows = []
    for fire_key, fd in data.items():
        t = fd["t"]
        ok = t["ok_ndvi"].to_numpy(bool) & t["label_ok"].to_numpy(bool)
        ctrl = ok & (t["extent_y"] == 0).to_numpy()
        inside = ok & t["inside_perimeter"].to_numpy(bool)
        d = t[ctrl]
        dobs = (d["n_obs_post"] - d["n_obs_pre"]).to_numpy(float)
        blocks, w = sev._boot_setup(d)
        r = float(stats.pearsonr(d["d_ndvi"], dobs)[0]) if dobs.std() > 0 else np.nan
        lo, hi = (sev.ci(sev.boot_r({"x": dobs}, d["d_ndvi"].to_numpy(float), blocks, w, False)["x"])
                  if w is not None and dobs.std() > 0 else (np.nan, np.nan))
        rows.append({"fire": fire_key, "pre": int(t["pre_year"].iat[0]), "post": int(t["post_year"].iat[0]),
                     "n_obs_pre_inside": t.loc[inside, "n_obs_pre"].mean(),
                     "n_obs_post_inside": t.loc[inside, "n_obs_post"].mean(),
                     "n_obs_pre_control": d["n_obs_pre"].mean(), "n_obs_post_control": d["n_obs_post"].mean(),
                     "n_control": int(ctrl.sum()), "d_ndvi_control_median": float(d["d_ndvi"].median()),
                     "r_dndvi_dnobs_control": r, "lo": lo, "hi": hi})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Q2
# ---------------------------------------------------------------------------
def boot_r2(preds: dict[str, np.ndarray], y: np.ndarray, blocks: np.ndarray, weights: np.ndarray) -> dict:
    """Block-bootstrap R² of each prediction against y, all on the same resampled blocks (block sums)."""
    nb = weights.shape[1]
    yc = y - y.mean()  # centring does not change R²; it keeps the sums well conditioned
    n = weights @ np.bincount(blocks, minlength=nb).astype(float)
    sy = weights @ np.bincount(blocks, yc, minlength=nb)
    syy = weights @ np.bincount(blocks, yc * yc, minlength=nb)
    sst = syy - sy ** 2 / n
    return {k: 1 - (weights @ np.bincount(blocks, (y - p) ** 2, minlength=nb)) / sst for k, p in preds.items()}


def models(fd: dict, m: np.ndarray, products: list[str]) -> dict:
    """{model name: (X, keep, feature set)} on rows m."""
    dn = fd["dn"][m]
    out = {BASELINE: (dn, 0, "mean")}
    for p in products:
        out[p] = (fd["D"][p]["mean"][m], 0, "mean")
        out[f"{BASELINE}+{p}"] = (np.hstack([dn, fd["D"][p]["mean"][m]]), 1, "mean")
        if "mean+stats" in fd["D"][p]:
            out[f"{BASELINE}+{p} (mean+stats)"] = (np.hstack([dn, fd["D"][p]["mean+stats"][m]]), 1, "mean+stats")
    return out


def ks_for(name: str) -> list:
    if name == BASELINE or name.endswith("(mean+stats)"):
        return [bcv.HEADLINE_K]   # ΔNDVI is 1-d; the stats check is reported once, at k = all
    return list(KS)


def score_row(y, pred, splits) -> dict:
    per_fold = [r2_score(y[te], pred[te]) for _, te in splits]
    return {"r2": r2_score(y, pred), "r": float(stats.pearsonr(y, pred)[0]),
            "rmse": float(np.sqrt(np.mean((y - pred) ** 2))), "fold_r2": per_fold}


def within_fire(data: dict, products: list[str], repeats: int):
    """Block CV per fire; every model on the same outer folds. Returns score rows and out-of-fold predictions."""
    rows, oof = [], {}
    for fire_key, fd in data.items():
        t = fd["t"]
        m = (t["shared_ok"] & t["severity_ok"]).to_numpy()
        y = t["dnbr_mean"].to_numpy(float)[m]
        groups = bcv.assign_blocks(t["ix"].to_numpy()[m], t["iy"].to_numpy()[m], bcv.BLOCK_TILES)
        mods = models(fd, m, products)
        for seed in range(repeats):
            splits = bcv.outer_splits("severity", "block", y, groups, seed)
            for name, (X, keep, fs) in mods.items():
                res, _ = bcv.cv_predict("severity", X, y, groups, "block", seed, splits=splits,
                                        ks=ks_for(name), keep=keep)
                for k, (pred, chosen, gains) in res.items():
                    edge, binding = bcv.warn_edge("severity", chosen, gains, f"{fire_key} {name} block k={k} rep {seed}")
                    oof[(fire_key, "block", name, str(k), seed)] = pred
                    rows.append({"scheme": "block", "fire": fire_key, "model": name, "k": str(k), "repeat": seed,
                                 "n_tiles": len(y), "n_blocks": len(np.unique(groups)), "n_folds": len(splits),
                                 "n_dims": X.shape[1], "penalty_median": float(np.median(chosen)),
                                 "penalty_at_edge": edge, "penalty_binding": binding,
                                 "splits": splits, **score_row(y, pred, splits)})
        logger.info("%s: within-fire block CV done (n=%d, %d blocks)", fire_key, len(y), len(np.unique(groups)))
    return rows, oof


def lofo(data: dict, products: list[str]):
    """Leave one fire out, the same splits for every model (training drops tiles on the test fire's grid)."""
    fires = list(data)
    parts = {}
    for fire_key, fd in data.items():
        t = fd["t"]
        m = (t["shared_ok"] & t["severity_ok"]).to_numpy()
        parts[fire_key] = (m, models(fd, m, products), t["dnbr_mean"].to_numpy(float)[m], t["tile_id"].to_numpy()[m])
    y = np.concatenate([parts[f][2] for f in fires])
    tiles = np.concatenate([parts[f][3] for f in fires])
    fire_ids = np.concatenate([[i] * len(parts[f][2]) for i, f in enumerate(fires)])
    splits = []
    for i, fire_key in enumerate(fires):
        on_test_grid = np.isin(tiles, load_grid(fire_key, bcv.LEVEL)["tile_id"].to_numpy())
        splits.append((np.flatnonzero((fire_ids != i) & ~on_test_grid), np.flatnonzero(fire_ids == i)))
    rows, oof = [], {}
    for name in parts[fires[0]][1]:
        X = np.vstack([parts[f][1][name][0] for f in fires])
        keep = parts[fires[0]][1][name][1]
        res, _ = bcv.cv_predict("severity", X, y, fire_ids, "lofo", 0, splits=splits, ks=ks_for(name), keep=keep)
        for k, (pred, chosen, gains) in res.items():
            edge, binding = bcv.warn_edge("severity", chosen, gains, f"lofo {name} k={k}")
            for i, fire_key in enumerate(fires):
                te = splits[i][1]
                oof[(fire_key, "lofo", name, str(k), 0)] = pred[te]
                rows.append({"scheme": "lofo", "fire": fire_key, "model": name, "k": str(k), "repeat": 0,
                             "n_tiles": len(te), "n_dims": X.shape[1], "penalty_median": chosen[i],
                             "penalty_at_edge": edge, "penalty_binding": binding,
                             "splits": [(None, np.arange(len(te)))],
                             **score_row(y[te], pred[te], [(None, np.arange(len(te)))])})
        logger.info("lofo %s done", name)
    return rows, oof


def gains(data: dict, products: list[str], scores: pd.DataFrame, oof: dict) -> pd.DataFrame:
    """Gain of B = ΔNDVI + embedding over A = ΔNDVI alone, per scheme × fire × product × k, with CIs."""
    rows = []
    for (scheme, fire_key), s in scores.groupby(["scheme", "fire"], sort=False):
        t = data[fire_key]["t"]
        m = (t["shared_ok"] & t["severity_ok"]).to_numpy()
        d = t[m]
        y = d["dnbr_mean"].to_numpy(float)
        blocks, w = sev._boot_setup(d)
        repeats = sorted(s["repeat"].unique())
        A = s[(s["model"] == BASELINE)].set_index("repeat")
        for p in products:
            for b_name in (f"{BASELINE}+{p}", f"{BASELINE}+{p} (mean+stats)"):
                if b_name not in set(s["model"]):  # --features mean
                    continue
                for k in ks_for(b_name):
                    B = s[(s["model"] == b_name) & (s["k"] == str(k))].set_index("repeat")
                    E = s[(s["model"] == p) & (s["k"] == str(k))].set_index("repeat")
                    fold_d = np.concatenate([np.subtract(B.at[r, "fold_r2"], A.at[r, "fold_r2"]) for r in repeats])
                    row = {"scheme": scheme, "fire": fire_key, "baseline": BASELINE, "product": p,
                           "model_b": b_name, "k": str(k),
                           "n_tiles": len(y), "n_blocks": int(blocks.max()) + 1 if len(blocks) else 0,
                           "r2_ndvi": A["r2"].mean(), "r2_embedding": E["r2"].mean() if len(E) else np.nan,
                           "r2_joint": B["r2"].mean(), "r_ndvi": A["r"].mean(),
                           "r_embedding": E["r"].mean() if len(E) else np.nan, "r_joint": B["r"].mean(),
                           "rmse_ndvi": A["rmse"].mean(), "rmse_joint": B["rmse"].mean()}
                    row["d_r2"] = row["r2_joint"] - row["r2_ndvi"]
                    row["d_r"] = row["r_joint"] - row["r_ndvi"]
                    if scheme == "block":
                        row["d_r2_fold_mean"], row["d_r2_fold_sd"] = float(fold_d.mean()), float(fold_d.std())
                        row["d_r2_fold_min"], row["d_r2_fold_max"] = float(fold_d.min()), float(fold_d.max())
                        row["d_r2_folds_positive"] = f"{int((fold_d > 0).sum())}/{len(fold_d)}"
                    if w is not None:
                        # paired bootstrap: A and B on the same resampled blocks, averaged over repeats
                        br2, br = [], []
                        for r in repeats:
                            pa = oof[(fire_key, scheme, BASELINE, str(bcv.HEADLINE_K), r)]
                            pb = oof[(fire_key, scheme, b_name, str(k), r)]
                            b2 = boot_r2({"a": pa, "b": pb}, y, blocks, w)
                            b1 = sev.boot_r({"a": pa, "b": pb}, y, blocks, w, False)
                            br2.append(b2["b"] - b2["a"])
                            br.append(b1["b"] - b1["a"])
                        row["d_r2_lo"], row["d_r2_hi"] = sev.ci(np.mean(br2, 0))
                        row["d_r_lo"], row["d_r_hi"] = sev.ci(np.mean(br, 0))
                    row["penalty_binding_joint"] = B["penalty_binding"].max()
                    row["flag"] = FLAG.get(fire_key, "")
                    rows.append(row)
    return pd.DataFrame(rows)


def summarise(g: pd.DataFrame) -> pd.DataFrame:
    rows = []
    cols = ["r2_ndvi", "r2_embedding", "r2_joint", "d_r2", "r_ndvi", "r_embedding", "r_joint", "d_r"]
    for keys, s in g.groupby(["scheme", "product", "model_b", "k"], sort=False):
        for name, fires in (("median_5_fires", list(s["fire"])), ("median_4_large", LARGE_FIRES)):
            ss = s[s["fire"].isin(fires)]
            rows.append(dict(zip(["scheme", "product", "model_b", "k"], keys)) | {"over": name, "n_fires": len(ss)}
                        | {c: ss[c].median() for c in cols}
                        | {"fires_d_r2_ci_above_0": int((ss.get("d_r2_lo", pd.Series(dtype=float)) > 0).sum()),
                           "fires_d_r_ci_above_0": int((ss.get("d_r_lo", pd.Series(dtype=float)) > 0).sum())})
    return pd.DataFrame(rows)


def class_rmse(data: dict, products: list[str], oof: dict) -> pd.DataFrame:
    """RMSE of A, E and B per dnbr6_mode class (block CV averaged over repeats, and LOFO), headline k."""
    rows = []
    k = str(bcv.HEADLINE_K)
    for fire_key, fd in data.items():
        t = fd["t"]
        m = (t["shared_ok"] & t["severity_ok"]).to_numpy()
        y = t["dnbr_mean"].to_numpy(float)[m]
        cls = t["dnbr6_mode"].to_numpy()[m]
        for scheme in [s for s in ("lofo", "block") if any(key[1] == s for key in oof)]:
            def pred(name):
                ps = [v for (f, s, n, kk, _), v in oof.items() if f == fire_key and s == scheme and n == name and kk == k]
                return np.mean(ps, 0)
            for p in products:
                pa, pe, pb = pred(BASELINE), pred(p), pred(f"{BASELINE}+{p}")
                for c in sorted(np.unique(cls[~pd.isna(cls)])):
                    sel = cls == c
                    rmse = lambda q: float(np.sqrt(np.mean((y[sel] - q[sel]) ** 2)))
                    rows.append({"scheme": scheme, "fire": fire_key, "product": p, "class": int(c),
                                 "class_name": sev.CLASS_NAMES.get(int(c), str(c)), "n": int(sel.sum()),
                                 "rmse_ndvi": rmse(pa), "rmse_embedding": rmse(pe), "rmse_joint": rmse(pb),
                                 "bias_ndvi": float(np.mean(pa[sel] - y[sel])),
                                 "bias_joint": float(np.mean(pb[sel] - y[sel]))})
    out = pd.DataFrame(rows)
    out["d_rmse"] = out["rmse_joint"] - out["rmse_ndvi"]
    return out


# ---------------------------------------------------------------------------
# Tables and figures
# ---------------------------------------------------------------------------
def _fire(f: str) -> str:
    return FIRE_YEAR_CONFIG[f]["label"].replace(" Fire", "")


def _ci(v, lo, hi, fmt="{:.3f}", signed=False) -> str:
    f = (lambda x: f"{x:+.3f}") if signed else (lambda x: fmt.format(x))
    return f(v) + (f" [{f(lo)}, {f(hi)}]" if np.isfinite(lo) else "")


def headline_md(q1t: pd.DataFrame, l9: pd.DataFrame, g: pd.DataFrame, summ: pd.DataFrame, products: list[str],
                cover: tuple = ()) -> str:
    control = BASELINE != "ndvi" or "s2a" in cover  # decision 015 runs
    lb = LABEL[BASELINE]
    out = ["# Beyond-NDVI test (#31)" + (f", baseline {lb} (decision 015, #78)" if control else ""), "",
           "Primary pairs, inside the perimeter, shared tiles (NDVI and every embedding product"
           + (" and the same-scene S2 indices (s2a)" if "s2a" in cover else "") + " ≥ 90% covered in "
           "both years; labels per decision 007). 95% spatial block bootstrap (5.76 km blocks); no CI below 10 "
           "blocks. Marshall: MTBS initial assessment (March scenes) vs Jun–Sep NDVI, 4 blocks.", ""]
    if control:
        out += verdict_md(g, products) + training_free_md(q1t, products)
    out += ["## Q1: does embedding change track NDVI loss? (Pearson r, inside the perimeter)", ""]
    p1 = q1t[(q1t["subset"] == "inside_perimeter") & (q1t["method"] == "pearson")]
    head = ["Fire", "n"] + [f"{LABEL[p]}: cos vs NDVI loss" for p in products] + \
           [f"{LABEL[p]}: ‖d‖ vs NDVI loss" for p in products] + ["NDVI loss vs dNBR"] + \
           [f"{LABEL[p]}: cos vs dNBR" for p in products]
    out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for fire, s in p1.groupby("fire", sort=False):
        get = lambda x, y: s[(s["x"] == x) & (s["y"] == y)].iloc[0]
        cells = [_fire(fire), f"{s['n'].iat[0]:,}"]
        for x, y in ([(f"cos_{p}", "ndvi_loss") for p in products] + [(f"norm_{p}", "ndvi_loss") for p in products]
                     + [("ndvi_loss", "dnbr_mean")] + [(f"cos_{p}", "dnbr_mean") for p in products]):
            r = get(x, y)
            cells.append(_ci(r["r"], r["lo"], r["hi"]))
        out.append("| " + " | ".join(cells) + " |")
    out += ["", "Spearman and the whole ring (burned + unburned ground) are in `q1.csv`.", "",
            "## Landsat 9 check: ndvi_n_obs and ΔNDVI on clean controls", "",
            "| Fire | Pair | n_obs pre → post (inside) | n_obs pre → post (controls) | median ΔNDVI, controls | "
            "r(ΔNDVI, Δn_obs), controls |", "|---|---|---|---|---|---|"]
    for _, r in l9.iterrows():
        out.append(f"| {_fire(r['fire'])} | {r['pre']}→{r['post']} | {r['n_obs_pre_inside']:.1f} → "
                   f"{r['n_obs_post_inside']:.1f} | {r['n_obs_pre_control']:.1f} → {r['n_obs_post_control']:.1f} | "
                   f"{r['d_ndvi_control_median']:+.3f} | {_ci(r['r_dndvi_dnobs_control'], r['lo'], r['hi'], signed=True)} |")
    for scheme, title in (("lofo", "leave-one-fire-out (headline)"), ("block", "within fire, block CV")):
        out += ["", f"## Q2: severity R² and the gain from adding the embedding, {title}", ""]
        for k in (str(bcv.HEADLINE_K), str(bcv.COMPARE_K)):
            out += [f"**k = {k}**", "",
                    f"| Fire | n | Product | {lb} alone R² (r) | Embedding alone R² (r) | {lb} + embedding R² (r) | "
                    "ΔR² [95% CI] | Δr [95% CI] |" + (" ΔR² per fold: mean ± SD (folds > 0) |" if scheme == "block" else ""),
                    "|---|---|---|---|---|---|---|---|" + ("---|" if scheme == "block" else "")]
            gs = g[(g["scheme"] == scheme) & (g["k"] == k) & (g["model_b"] == BASELINE + "+" + g["product"])]
            for _, r in gs.iterrows():
                line = (f"| {_fire(r['fire'])} | {r['n_tiles']:,} | {LABEL[r['product']]} | {r['r2_ndvi']:.3f} "
                        f"({r['r_ndvi']:.3f}) | {r['r2_embedding']:.3f} ({r['r_embedding']:.3f}) | {r['r2_joint']:.3f} "
                        f"({r['r_joint']:.3f}) | {_ci(r['d_r2'], r.get('d_r2_lo', np.nan), r.get('d_r2_hi', np.nan), signed=True)} | "
                        f"{_ci(r['d_r'], r.get('d_r_lo', np.nan), r.get('d_r_hi', np.nan), signed=True)} |")
                if scheme == "block":
                    line += f" {r['d_r2_fold_mean']:+.3f} ± {r['d_r2_fold_sd']:.3f} ({r['d_r2_folds_positive']}) |"
                out.append(line)
            ss = summ[(summ["scheme"] == scheme) & (summ["k"] == k) & (summ["model_b"] == BASELINE + "+" + summ["product"])]
            for _, r in ss.iterrows():
                out.append(f"| *{r['over'].replace('_', ' ')}* | | {LABEL[r['product']]} | {r['r2_ndvi']:.3f} "
                           f"({r['r_ndvi']:.3f}) | {r['r2_embedding']:.3f} ({r['r_embedding']:.3f}) | {r['r2_joint']:.3f} "
                           f"({r['r_joint']:.3f}) | {r['d_r2']:+.3f} | {r['d_r']:+.3f} |" + (" |" if scheme == "block" else ""))
            out.append("")
    chk = g[g["model_b"].str.endswith("(mean+stats)")]
    if chk.empty:
        return "\n".join(out) + "\n"
    out += ["## Check: embedding mean + std/min/max (decision 005), k = all", "",
            "| Scheme | Fire | Product | ΔNDVI + embedding mean R² | ΔNDVI + embedding mean+stats R² |", "|---|---|---|---|---|"]
    base = g[g["model_b"] == BASELINE + "+" + g["product"]].set_index(["scheme", "fire", "product", "k"])
    for _, r in chk.iterrows():
        b = base.loc[(r["scheme"], r["fire"], r["product"], r["k"]), "r2_joint"]
        out.append(f"| {r['scheme']} | {_fire(r['fire'])} | {LABEL[r['product']]} | {b:.3f} | {r['r2_joint']:.3f} |")
    return "\n".join(out) + "\n"


def verdict_md(g: pd.DataFrame, products: list[str]) -> list[str]:
    """Decision 015's count: large fires where the LOFO Δr (k = all, mean features) has a CI above 0."""
    lb = LABEL[BASELINE]
    d = g[(g["scheme"] == "lofo") & (g["k"] == str(bcv.HEADLINE_K)) & (g["model_b"] == BASELINE + "+" + g["product"])
          & g["fire"].isin(LARGE_FIRES)]
    out = [f"## Decision 015 count: LOFO Δr over {lb}, k = all, CI above 0 (of the 4 large fires)", "",
           "| Product | Fires with CI above 0 | Camp | Creek | Dixie | Hermits Peak |", "|---|---|---|---|---|---|"]
    for p in products:
        s = d[d["product"] == p].set_index("fire")
        if s.empty:
            continue
        above = [f for f in LARGE_FIRES if f in s.index and s.at[f, "d_r_lo"] > 0]
        cells = [_ci(s.at[f, "d_r"], s.at[f, "d_r_lo"], s.at[f, "d_r_hi"], signed=True) if f in s.index else ""
                 for f in LARGE_FIRES]
        out.append(f"| {LABEL[p]} | {len(above)} of {len(LARGE_FIRES)} | " + " | ".join(cells) + " |")
    return out + [""]


def training_free_md(q1t: pd.DataFrame, products: list[str]) -> list[str]:
    """Training-free r with dNBR (decision 015): S2 index loss, Landsat NDVI loss and cosine distance."""
    p1 = q1t[(q1t["subset"] == "inside_perimeter") & (q1t["method"] == "pearson") & (q1t["y"] == "dnbr_mean")]
    xs = [x for x in ("s2a_nbr_loss", "s2a_ndvi_loss", "ndvi_loss") if x in set(p1["x"])] + \
         [f"cos_{p}" for p in products]
    name = {"s2a_nbr_loss": "S2 ΔNBR", "s2a_ndvi_loss": "S2 ΔNDVI", "ndvi_loss": "Landsat NDVI loss",
            **{f"cos_{p}": f"{LABEL[p]} cos" for p in products}}
    out = ["## Training-free: Pearson r with dNBR, inside the perimeter (decision 015)", "",
           "| Fire | n | " + " | ".join(name[x] for x in xs) + " |", "|---|---|" + "---|" * len(xs)]
    for fire, s in p1.groupby("fire", sort=False):
        s = s.set_index("x")
        out.append(f"| {_fire(fire)} | {s['n'].iat[0]:,} | "
                   + " | ".join(_ci(s.at[x, "r"], s.at[x, "lo"], s.at[x, "hi"]) for x in xs) + " |")
    return out + ["", "Spearman is in `q1.csv`.", ""]


def _style(ax) -> None:
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#e4e3df", lw=0.6)
    ax.set_axisbelow(True)


def fig_q1(q1t: pd.DataFrame, products: list[str], path: Path) -> None:
    """Pearson r of cos and ‖d‖ with NDVI loss per fire and product (dots, 95% CI), NDVI loss vs dNBR as a gray tick."""
    d = q1t[(q1t["subset"] == "inside_perimeter") & (q1t["method"] == "pearson")]
    fires = list(dict.fromkeys(d["fire"]))
    fig, axes = plt.subplots(1, 2, figsize=(10, 0.6 + 0.55 * len(fires) * len(products)), sharey=True)
    for ax, kind, title in zip(axes, ("cos", "norm"), ("cosine distance", "‖difference vector‖")):
        yt, yl = [], []
        for i, fire in enumerate(fires):
            ref = d[(d["fire"] == fire) & (d["x"] == "ndvi_loss") & (d["y"] == "dnbr_mean")].iloc[0]
            for j, p in enumerate(products):
                yy = -(i * (len(products) + 1) + j)
                r = d[(d["fire"] == fire) & (d["x"] == f"{kind}_{p}") & (d["y"] == "ndvi_loss")].iloc[0]
                if np.isfinite(r["lo"]):
                    ax.plot([r["lo"], r["hi"]], [yy, yy], color=COLOURS[p], lw=2, solid_capstyle="round")
                ax.plot(r["r"], yy, "o", ms=8, color=COLOURS[p], mec="white", mew=1.5,
                        label=LABEL[p] if i == 0 else None)
                ax.annotate(f"{r['r']:.2f}", (r["r"], yy), xytext=(0, 7), textcoords="offset points",
                            ha="center", fontsize=7, color="#3d3d3a")
            mid = -(i * (len(products) + 1) + (len(products) - 1) / 2)
            ax.plot([ref["r"]] * 2, [mid - 0.6, mid + 0.6], color="#8a8a84", lw=1.5,
                    label="NDVI loss vs dNBR (reference)" if i == 0 else None)
            yt.append(mid)
            yl.append(f"{_fire(fire)}\n(n = {ref['n']:,})")
        ax.set_yticks(yt, yl, fontsize=8)
        ax.set_xlim(min(-0.1, d["r"].min() - 0.05), 1.0)
        ax.axvline(0, color="#b4b3ad", lw=0.8)
        ax.set_title(f"{title} vs NDVI loss (Pearson r, 95% CI)", fontsize=9, loc="left")
        _style(ax)
    axes[0].legend(fontsize=7, frameon=False, loc="lower left")
    fig.suptitle("Q1: does embedding change track NDVI loss? (inside the perimeter, primary pairs)",
                 fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def fig_q2(g: pd.DataFrame, products: list[str], path: Path) -> None:
    """
    Gain of ΔNDVI + embedding over ΔNDVI alone, k = all: ΔR² and Δr per fire, LOFO and within fire.
    Flagged fires (Marshall) are left out: ΔNDVI alone has R² −6.4 there under LOFO, so its gain
    (+4 to +6) would set the axis; it is in the tables.
    """
    k = str(bcv.HEADLINE_K)
    d = g[(g["k"].astype(str) == k) & (g["model_b"] == BASELINE + "+" + g["product"])]
    fires = [f for f in dict.fromkeys(d["fire"]) if f not in FLAG]
    panels = [("lofo", "d_r2", "ΔR², leave-one-fire-out"), ("lofo", "d_r", "Δr, leave-one-fire-out"),
              ("block", "d_r2", "ΔR², within fire (block CV)")]
    fig, axes = plt.subplots(1, 3, figsize=(13, 0.8 + 0.5 * len(fires) * len(products)), sharey=True)
    for ax, (scheme, col, title) in zip(axes, panels):
        yt, yl = [], []
        for i, fire in enumerate(fires):
            for j, p in enumerate(products):
                yy = -(i * (len(products) + 1) + j)
                hit = d[(d["scheme"] == scheme) & (d["fire"] == fire) & (d["product"] == p)]
                if hit.empty:  # e.g. no LOFO in a run on fewer than three fires
                    continue
                r = hit.iloc[0]
                lo, hi = r.get(f"{col}_lo", np.nan), r.get(f"{col}_hi", np.nan)
                if np.isfinite(lo):
                    ax.plot([lo, hi], [yy, yy], color=COLOURS[p], lw=2, solid_capstyle="round")
                ax.plot(r[col], yy, "o", ms=8, color=COLOURS[p], mec="white", mew=1.5,
                        label=LABEL[p] if i == 0 else None)
                ax.annotate(f"{r[col]:+.3f}", (r[col], yy), xytext=(0, 7), textcoords="offset points",
                            ha="center", fontsize=7, color="#3d3d3a")
            yt.append(-(i * (len(products) + 1) + (len(products) - 1) / 2))
            yl.append(_fire(fire))
        ax.axvline(0, color="#8a8a84", lw=1)
        ax.set_yticks(yt, yl, fontsize=8)
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
        ax.set_title(title, fontsize=9, loc="left")
        _style(ax)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, fontsize=8, frameon=False, loc="upper right", ncol=len(labels))
    fig.suptitle(f"Q2: severity gain from adding the embedding to {LABEL[BASELINE]} (k = all; 95% paired block bootstrap; "
                 "Marshall in the tables only)", fontsize=10, x=0.01, ha="left")
    fig.tight_layout(w_pad=3)
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Beyond-NDVI test: Q1 (embedding change vs ΔNDVI) and Q2 "
                                                 "(severity ~ ΔNDVI vs ΔNDVI + embedding PCs).")
    parser.add_argument("--products", nargs="+", default=EMBEDDING_PRODUCTS,
                        help="Embedding products (folders under data/processed/); missing ones are skipped.")
    parser.add_argument("--fires", nargs="+", choices=list(FIRES), default=list(FIRES))
    parser.add_argument("--repeats", type=int, default=3, help="Fold shuffles for within-fire block CV.")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--baseline", choices=list(BASELINES), default="ndvi",
                        help="Model A's feature: Landsat ΔNDVI (011) or a same-scene S2 index (decision 015).")
    parser.add_argument("--also-cover", nargs="+", choices=["s2a"], default=[],
                        help="Extra products the shared tile set must cover (s2a: the decision 015 reduced set).")
    parser.add_argument("--features", nargs="+", choices=["mean", "mean+stats"], default=["mean", "mean+stats"],
                        help="'mean' alone skips the mean + std/min/max check (hours with Clay).")
    parser.add_argument("--ndvi-range-screen", action="store_true",
                        help="#95 sensitivity check: tiles whose Landsat NDVI tile mean is outside [−1, 1] in either "
                             "year count as not covered by NDVI, so they leave the shared set; needs --out-dir")
    args = parser.parse_args()

    global BASELINE, FEATURE_SETS
    BASELINE, FEATURE_SETS = args.baseline, tuple(args.features)
    cover = sorted({*args.also_cover, *([BASELINES[BASELINE][0]] if BASELINE != "ndvi" else [])})
    if (cover or BASELINE != "ndvi" or args.ndvi_range_screen) and args.out_dir.resolve() == OUT_DIR.resolve():
        raise SystemExit(f"--baseline/--also-cover/--ndvi-range-screen runs must not write {OUT_DIR} "
                         "(decision 011's results): pass --out-dir")
    if args.ndvi_range_screen:
        if "ndvi_screen" not in args.out_dir.name:  # never a headline folder (011, 015)
            raise SystemExit("--ndvi-range-screen: --out-dir must be a folder named *ndvi_screen* (#95)")
        bcv.use_ndvi_screen()
    if "mean" not in FEATURE_SETS:
        raise SystemExit("--features must include 'mean' (the headline model)")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    products = products_available(args.products, args.fires)
    if not products:
        raise SystemExit("No embedding product has files for every fire")
    for p in products:
        bcv.reference_check(p)
    data = {f: fire_data(f, products, cover) for f in args.fires}

    q1t = q1(data, products)
    q1t.to_csv(args.out_dir / "q1.csv", index=False)
    l9 = landsat9_check(data)
    l9.to_csv(args.out_dir / "landsat9_check.csv", index=False)
    logger.info("Q1 done")

    rows, oof = within_fire(data, products, args.repeats)
    if len(args.fires) > 2:
        r2, o2 = lofo(data, products)
        rows += r2
        oof |= o2
    scores = pd.DataFrame(rows)
    scores.drop(columns=["splits", "fold_r2"]).to_csv(args.out_dir / "q2_scores.csv", index=False)
    bind = scores[scores["penalty_binding"] > bcv.EDGE_WARN_SHARE]
    logger.info("Penalty grid binds in > 50%% of folds for %d of %d score rows%s", len(bind), len(scores),
                (":\n" + bind[["scheme", "fire", "model", "k"]].drop_duplicates().to_string(index=False)) if len(bind) else "")
    g = gains(data, products, scores, oof)
    g.to_csv(args.out_dir / "q2_gain.csv", index=False)
    summ = summarise(g)
    summ.to_csv(args.out_dir / "q2_summary.csv", index=False)
    class_rmse(data, products, oof).to_csv(args.out_dir / "q2_classes.csv", index=False)
    (args.out_dir / "headline.md").write_text(headline_md(q1t, l9, g, summ, products, tuple(cover)))
    fig_q1(q1t, products, args.out_dir / "q1.png")
    fig_q2(g, products, args.out_dir / "q2_gain.png")
    logger.info("Wrote %s", args.out_dir)


if __name__ == "__main__":
    main()
