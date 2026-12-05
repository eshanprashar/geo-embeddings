"""
fire_year_a480.py — fire-year condition: E−1→E0 and E0→E+1 pairs beside the primary pairs (#32).

Rules are decision 002 (docs/decisions/002-fire-year-condition.md), on top of 009
(severity) and 013 (extent):

  Pairs        primary, E−1→E0, E0→E+1 (utils.fire_year_pairs; Camp's E0→E+1 is its primary)
  Products     alphaearth, tessera (v1.1). No Clay: it has primary-pair years only.
  Comparison   cross-pair tile set: labels pass and both products cover the tile (≥ 90%) in
  set          every year of every pair. Extent controls: not on another MTBS fire that
               ignited in the union of the pairs' windows. Same tiles and controls for every pair.
  Check set    each pair on its own tiles (both products, its two years) and its own control window.
  Severity     r of cosine distance vs dnbr_mean, inside_perimeter (009; other targets and subsets in the CSV).
  Extent       AUC burned vs control, low-severity burned vs control, partly burned vs control (013);
               ΔNDVI loss as a reference row on the cross-pair tiles NDVI also covers in every year.
  Intervals    95% spatial block bootstrap, 5.76 km blocks, 2,000 resamples, seed 29, none below 10 blocks.
  Differences  on the same resampled blocks: (a) pair − primary per product, (b) TESSERA − AlphaEarth
               per pair, (c) (TESSERA pair − primary) − (AlphaEarth pair − primary).
  Verdict      TESSERA Δr (a), inside_perimeter, dnbr_mean, Pearson: gains / loses / no clear change /
               not testable; the expectation (gain at Creek, Dixie, Hermits Peak; not at Camp) per pair.

Outputs:
  data/interim/severity_a480/{fire}_{pre}_{post}.parquet   per-tile tables of the fire-year pairs
                                                          ({fire}_primary.parquet is read-only here)
  results/fire_year_a480/
    counts.csv, severity_r.csv, severity_delta.csv, extent_auc.csv, extent_delta.csv, verdict.csv,
    headline.md, figures/fire_year_delta.png

New fires (decision 021, #123): `--fire-set new`
  The same pairs, tile set, controls, intervals and differences on the held-out fires (014) and the
  stress fires (019), AlphaEarth + TESSERA v1.1, run ONCE after 021 is Accepted and after #113's
  stress run. Adds difference (iv), r(E0→E+1) − r(E−1→E0), and reads 021's expectations per fire:
  017's rule at the held-out fires, one-way at the stress fires (label timing). 019's water rule on
  every extent group at the stress fires. Nothing is written to data/interim/; outputs go only to
  results/fire_year_new/ and the talk figure to assets/talk/.
  --dry-run   coverage and tile / group counts per pair; reads n_pixels only (no cosine distance,
              no NDVI difference, no metric), writes nothing
  --check     the five fires with difference (iv), compared with results/fire_year_a480/
              → results/fire_year_new/check/ (gives 021's five-fire record for expectation (b))

Usage (from the project root):
  python src/analysis/fire_year_a480.py                 # every table and figure (~5 min)
  python src/analysis/fire_year_a480.py --fire marshall_fire --no-figures
  python src/analysis/fire_year_a480.py --check                      # five-fire check for 021 (~6 min)
  python src/analysis/fire_year_a480.py --fire-set new --dry-run     # 021 inputs: counts only
  python src/analysis/fire_year_a480.py --fire-set new               # THE 021 run: once
  python src/analysis/fire_year_a480.py --fire-set new --figures-only  # redraw figures from the saved CSVs
  python src/analysis/fire_year_a480.py --fire-set new --buckets     # 021 addendum: bucket medians, Spearman ρ
"""

import argparse
import datetime as dt
import logging
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import (  # noqa: E402
    FIRE_EVENT_IDS,
    FIRE_YEAR_CONFIG,
    FIRES,
    GRID_COVERAGE_MIN,
    HELD_OUT_FIRES,
    PROCESSED_DIR,
    STRESS_FIRES,
)
from utils import PAIR_NAMES, fire_year_pairs  # noqa: E402

import extent_a480 as ext  # noqa: E402
import severity_a480 as sev  # noqa: E402
from severity_a480 import COLOURS, INK, INK_2, LABELS, SURFACE, _fire_label, _style, ci  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Rules (decision 002)
# ---------------------------------------------------------------------------
PRODUCTS = ["alphaearth", "tessera"]
REFERENCE = ext.REFERENCE                       # ΔNDVI loss, extent reference row
EXTENT_TESTS = ["burned", "burned_low", "partial"]
CROSS, OWN = "cross_pair", "pair_own"           # tile sets: the comparison set and the check
EXPECT_GAIN = ["creek_fire", "dixie_fire", "hermits_peak_fire"]
EXPECT_NO_GAIN = ["camp_fire"]                  # Marshall: reported, cannot decide (< 10 blocks)
OUT_DIR = Path("results/fire_year_a480")

# Decision 021 (#123): the new fires, run once
REPO = Path(__file__).resolve().parents[2]
DECISION_021 = REPO / "docs" / "decisions" / "021-fire-year-new-fires.md"
NEW_FIRES = ["woolsey_fire", "cameron_peak_fire", "schneider_springs_fire", "moose_fire", "shovel_creek_fire"]
NEW_OUT_DIR = Path("results/fire_year_new")
STRESS_RUN_LOG = Path("results/stress_fires/run_log.csv")   # #113's one run must come first (019, 021)
TALK_FIG = REPO / "assets" / "talk" / "fire_year_e0_share.png"
DROP_DATE = dt.date(2026, 12, 7)          # 021 drop rule: run with what exists from Mon 7 Dec
LARGE_FIRES = ["camp_fire", "creek_fire", "dixie_fire", "hermits_peak_fire"]   # the five-fire points (002)
PRE_POST = "E0 pre − E0 post"             # 021 difference (iv): r(E0→E+1) − r(E−1→E0) = Δr(E0→E+1) − Δr(E−1→E0)
B_MAX_SHARE = 0.50                        # 021 (b): fires with ≤ 50% of E0 after ignition
C_SHARE = (0.30, 0.50)                    # 021 (c): mid-season fires
WATER_MAX = 0.5                           # 019 water rule (as #113): water share ≥ this leaves every extent group
SCORED_GROUPS = ("burned", "control", "other_fire", "edge")
CHECK_TOL = 1e-9


# ---------------------------------------------------------------------------
# 019 water rule (stress fires; mirrors held_out.apply_water on #113)
# ---------------------------------------------------------------------------
def apply_water(df: pd.DataFrame, fire_key: str) -> pd.DataFrame:
    """A copy with tiles of water share ≥ WATER_MAX out of every extent group (and tests A, B)."""
    w = pd.read_parquet(PROCESSED_DIR / "water" / f"{fire_key}_a480.parquet", columns=["tile_id", "water_frac"])
    if not np.array_equal(w["tile_id"].to_numpy(), df["tile_id"].to_numpy()):
        raise ValueError(f"water {fire_key}: tiles differ from the grid file")
    out = df.copy()
    out.attrs = dict(df.attrs)
    out["water_frac"] = w["water_frac"].to_numpy(float)
    out["group_pre_water"] = out["group"]
    wet = (out["water_frac"].to_numpy() >= WATER_MAX) & out["group"].isin(SCORED_GROUPS).to_numpy()
    out.loc[wet, "group"] = "water"
    out.loc[wet, ["burned_low", "partial"]] = False
    return out


# ---------------------------------------------------------------------------
# Inputs without features: coverage from n_pixels only (021 dry run; NDVI missing after the drop date)
# ---------------------------------------------------------------------------
def _n_pixels(product: str, fire_key: str, year: int, tile_ids: np.ndarray, cols=()) -> pd.DataFrame:
    d = pd.read_parquet(sev.product_path(product, fire_key, year), columns=["tile_id", "n_pixels", *cols])
    if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
        raise ValueError(f"{product} {fire_key} {year}: tiles differ from the grid file")
    return d


@contextmanager
def coverage_only():
    """
    Swap severity_a480.tile_cosine and extent_a480.ndvi_loss for loaders that read n_pixels (and whether NDVI is
    present) but compute no distance or difference. The ok_ flags come out as in a real run; cos_ columns hold a
    placeholder 0 and must not be read.
    """
    real = sev.tile_cosine, ext.ndvi_loss

    def cos_stub(product, fire_key, pre, post, tile_ids):
        n = [_n_pixels(product, fire_key, y, tile_ids)["n_pixels"].to_numpy() for y in sev.pair_keys(product, pre, post)]
        n_min = np.minimum(*n)
        return np.where(n_min > 0, 0.0, np.nan), n_min

    def ndvi_stub(fire_key, pre, post, tile_ids):
        ok = np.ones(len(tile_ids), bool)
        for y in (pre, post):
            d = _n_pixels(REFERENCE, fire_key, y, tile_ids, ["ndvi"])
            ok &= (d["n_pixels"].to_numpy() >= GRID_COVERAGE_MIN * sev.EXPECTED[REFERENCE]) & d["ndvi"].notna().to_numpy()
        return np.zeros(len(tile_ids)), ok

    sev.tile_cosine, ext.ndvi_loss = cos_stub, ndvi_stub
    try:
        yield
    finally:
        sev.tile_cosine, ext.ndvi_loss = real


@contextmanager
def without_ndvi():
    """021 drop rule: NDVI missing after the drop date leaves only the extent reference row out."""
    real = ext.ndvi_loss
    ext.ndvi_loss = lambda fire_key, pre, post, tile_ids: (np.full(len(tile_ids), np.nan), np.zeros(len(tile_ids), bool))
    try:
        yield
    finally:
        ext.ndvi_loss = real


# ---------------------------------------------------------------------------
# Per-tile tables
# ---------------------------------------------------------------------------
def fire_tables(fire_key: str, write: bool = True, water: bool = False) -> dict:
    """
    Per pair: the severity_a480 per-tile table with extent groups on the union window
    ("union") and on the pair's own window ("own"); plus the cross-pair coverage masks.
    write=False builds every pair in memory (021, --check). water: 019's water rule on the extent groups.
    """
    pairs = fire_year_pairs(FIRE_YEAR_CONFIG[fire_key])
    years = sorted({y for p in pairs.values() for y in p})
    window = (years[0], years[-1])
    union, own = {}, {}
    for name, pair in pairs.items():
        # the primary table is built in memory: {fire}_primary.parquet belongs to #29 and stays untouched
        df = sev.build_tiles(fire_key, pair, products=PRODUCTS, write=write and name != "primary")
        union[name] = ext.add_groups(df.copy(), fire_key, window)
        own[name] = ext.add_groups(df.copy(), fire_key)
        if water:
            union[name], own[name] = apply_water(union[name], fire_key), apply_water(own[name], fire_key)
    first = union["primary"]
    for name, d in union.items():
        if not d["tile_id"].equals(first["tile_id"]):
            raise ValueError(f"{fire_key} {name}: tile order differs between pairs")
        for c in ("group", "burned_low", "partial", "labels_ok", "inside_perimeter"):
            if not d[c].equals(first[c]):
                raise ValueError(f"{fire_key} {name}: '{c}' differs between pairs under the union window")
    cross = np.logical_and.reduce([d[f"ok_{p}"].to_numpy(bool) for d in union.values() for p in PRODUCTS])
    cross_ref = cross & np.logical_and.reduce([d[f"ok_{REFERENCE}"].to_numpy(bool) for d in union.values()])
    logger.info(f"{fire_key}: pairs {pairs}, union window {window[0]}–{window[1]}, "
                f"cross-pair set {int(cross.sum()):,} of {len(first):,} tiles")
    return {"pairs": pairs, "window": window, "union": union, "own": own, "cross": cross, "cross_ref": cross_ref,
            "other_fires": first.attrs["other_fires"]}


def own_cov(df: pd.DataFrame, products: list[str]) -> np.ndarray:
    return np.logical_and.reduce([df[f"ok_{p}"].to_numpy(bool) for p in products])


# ---------------------------------------------------------------------------
# Comparisons: linear combinations of (pair, product) scores, evaluated on the
# point estimates and on every bootstrap resample alike, so each difference has
# a paired interval.
# ---------------------------------------------------------------------------
def comparisons(pairs: list[str], products: list[str], pre_post: bool = False) -> list[tuple[str, str, str, dict]]:
    """(comparison, pair, product, {(pair, product): coefficient}) for differences (a), (b), (c) of decision 002;
    pre_post adds 021's difference (iv), E0 as "pre" − E0 as "post", per product (filed under pair e0_e_plus1)."""
    out = []
    if pre_post and {"e_minus1_e0", "e0_e_plus1"} <= set(pairs):
        for p in products:
            out.append((PRE_POST, "e0_e_plus1", p, {("e0_e_plus1", p): 1, ("e_minus1_e0", p): -1}))
    for pair in pairs:
        if pair != "primary":
            for p in products:
                out.append(("pair − primary", pair, p, {(pair, p): 1, ("primary", p): -1}))
    if set(PRODUCTS) <= set(products):
        for pair in pairs:
            out.append(("tessera − alphaearth", pair, "tessera − alphaearth",
                        {(pair, "tessera"): 1, (pair, "alphaearth"): -1}))
        for pair in pairs:
            if pair != "primary":
                out.append(("difference in differences", pair, "tessera − alphaearth",
                            {(pair, "tessera"): 1, ("primary", "tessera"): -1,
                             (pair, "alphaearth"): -1, ("primary", "alphaearth"): 1}))
    return out


def _combine(values: dict, coef: dict):
    return sum(c * values[k] for k, c in coef.items())


def _n_blocks(blocks: np.ndarray) -> int:
    return int(blocks.max()) + 1 if len(blocks) else 0


# ---------------------------------------------------------------------------
# Severity (009 rules)
# ---------------------------------------------------------------------------
def severity(fire_key: str, tabs: dict[str, pd.DataFrame], cov: np.ndarray, tile_set: str,
             products: list[str] = PRODUCTS, pre_post: bool = False) -> tuple[list[dict], list[dict]]:
    """r per pair × product × subset × target on the tiles `cov`; differences when more than one pair is given."""
    rows, drows = [], []
    base = tabs[next(iter(tabs))]
    fns = {"pearson": stats.pearsonr, "spearman": stats.spearmanr}
    for subset in sev.SUBSETS:
        for target in sev.TARGETS:
            m = cov & sev.tile_mask(base, [], subset, target)
            y = base.loc[m, target].to_numpy(float)
            blocks, w = sev._boot_setup(base[m])
            x = {(pair, p): d.loc[m, f"cos_{p}"].to_numpy(float) for pair, d in tabs.items() for p in products}
            est = {k: {key: float(fn(v, y)[0]) if len(y) > 2 else np.nan for key, v in x.items()}
                   for k, fn in fns.items()}
            boots = {k: sev.boot_r(x, y, blocks, w, k == "spearman") if w is not None else None for k in fns}
            head = {"fire": fire_key, "tile_set": tile_set, "subset": subset, "target": target, "n": int(m.sum()),
                    "n_blocks": _n_blocks(blocks)}
            for (pair, p) in x:
                row = {**head, "pair": pair, "years": _years(tabs, pair), "product": p}
                for k in fns:
                    row[f"{k}_r"] = est[k][(pair, p)]
                    row[f"{k}_lo"], row[f"{k}_hi"] = ci(boots[k][(pair, p)]) if boots[k] else (np.nan, np.nan)
                rows.append(row)
            if len(tabs) < 2:
                continue
            for comp, pair, p, coef in comparisons(list(tabs), products, pre_post):
                row = {**head, "comparison": comp, "pair": pair, "years": _years(tabs, pair), "product": p}
                for k in fns:
                    row[f"{k}_delta"] = _combine(est[k], coef)
                    row[f"{k}_lo"], row[f"{k}_hi"] = ci(_combine(boots[k], coef)) if boots[k] else (np.nan, np.nan)
                drows.append(row)
    return rows, drows


def _years(tabs: dict[str, pd.DataFrame], pair: str) -> str:
    d = tabs[pair]
    return f"{d['pre_year'].iat[0]}→{d['post_year'].iat[0]}"


# ---------------------------------------------------------------------------
# Extent (013 rules)
# ---------------------------------------------------------------------------
def extent(fire_key: str, tabs: dict[str, pd.DataFrame], cov: np.ndarray, cov_ref: np.ndarray,
           tile_set: str, pre_post: bool = False) -> tuple[list[dict], list[dict]]:
    """AUC per pair × product (+ ΔNDVI) × test; differences when more than one pair is given."""
    rows, drows = [], []
    base = tabs[next(iter(tabs))]
    for test in EXTENT_TESTS:
        pos, neg = ext.test_masks(base, test)
        for products, c in ((PRODUCTS, cov), ([REFERENCE], cov_ref)):
            m = (pos | neg) & c
            y = pos[m].astype(int)
            n_pos, n_neg = int(y.sum()), int((1 - y).sum())
            blocks = sev.block_ids(base.loc[m, "ix"].to_numpy(), base.loc[m, "iy"].to_numpy())
            enough = min(n_pos, n_neg) >= ext.MIN_GROUP_N
            x = {(pair, p): d.loc[m, f"cos_{p}"].to_numpy(float) for pair, d in tabs.items() for p in products}
            est = {key: roc_auc_score(y, v) if enough else np.nan for key, v in x.items()}
            boots = (ext.boot_auc(x, y, blocks, sev.boot_weights(_n_blocks(blocks)))
                     if enough and _n_blocks(blocks) >= sev.MIN_BLOCKS else None)
            head = {"fire": fire_key, "tile_set": tile_set, "test": test, "n_pos": n_pos, "n_neg": n_neg,
                    "n_blocks": _n_blocks(blocks)}
            for (pair, p) in x:
                lo, hi = ci(boots[(pair, p)]) if boots else (np.nan, np.nan)
                rows.append({**head, "pair": pair, "years": _years(tabs, pair), "product": p,
                             "auc": est[(pair, p)], "auc_lo": lo, "auc_hi": hi})
            if len(tabs) < 2:
                continue
            for comp, pair, p, coef in comparisons(list(tabs), products, pre_post):
                lo, hi = ci(_combine(boots, coef)) if boots else (np.nan, np.nan)
                drows.append({**head, "comparison": comp, "pair": pair, "years": _years(tabs, pair),
                              "product": p, "auc_delta": _combine(est, coef), "delta_lo": lo, "delta_hi": hi})
    return rows, drows


# ---------------------------------------------------------------------------
# Counts
# ---------------------------------------------------------------------------
def counts(fire_key: str, ft: dict) -> list[dict]:
    rows = []
    for pair in ft["pairs"]:
        for tile_set, d, cov in ((CROSS, ft["union"][pair], ft["cross"]),
                                 (OWN, ft["own"][pair], own_cov(ft["own"][pair], PRODUCTS))):
            g = d["group"].to_numpy()
            sev_n = cov & sev.tile_mask(d, [], sev.HEADLINE_SUBSET, sev.HEADLINE_TARGET)
            rows.append({"fire": fire_key, "pair": pair, "years": f"{ft['pairs'][pair][0]}→{ft['pairs'][pair][1]}",
                         "tile_set": tile_set,
                         "control_window": (f"{ft['window'][0]}–{ft['window'][1]}" if tile_set == CROSS
                                            else f"{ft['pairs'][pair][0]}–{ft['pairs'][pair][1]}"),
                         "tiles": int(cov.sum()), "inside_perimeter": int(sev_n.sum()),
                         "burned": int((cov & (g == "burned")).sum()),
                         "burned_low": int((cov & d["burned_low"].to_numpy(bool)).sum()),
                         "partial": int((cov & d["partial"].to_numpy(bool)).sum()),
                         "control": int((cov & (g == "control")).sum()),
                         "other_fire": int((cov & (g == "other_fire")).sum()),
                         "other_fires": "; ".join(d.attrs["other_fires"])})
            if "group_pre_water" in d:  # 019 water rule (stress fires): counts without it too
                g0 = d["group_pre_water"].to_numpy()
                rows[-1].update({"water_removed": int((cov & (g == "water")).sum()),
                                 "burned_no_water_rule": int((cov & (g0 == "burned")).sum()),
                                 "control_no_water_rule": int((cov & (g0 == "control")).sum())})
    return rows


# ---------------------------------------------------------------------------
# Verdict (decision 002, fixed before running)
# ---------------------------------------------------------------------------
def label(delta: float, lo: float, hi: float) -> str:
    if pd.isna(delta):
        return "–"
    if pd.isna(lo):
        return "not testable"
    return "gains" if lo > 0 else "loses" if hi < 0 else "no clear change"


def verdicts(sd: pd.DataFrame, fires: list[str]) -> pd.DataFrame:
    """Per fire-year pair and fire: TESSERA's label; per pair: met / partly met / not met."""
    head = sd[(sd["tile_set"] == CROSS) & (sd["subset"] == sev.HEADLINE_SUBSET)
              & (sd["target"] == sev.HEADLINE_TARGET) & (sd["comparison"] == "pair − primary")
              & (sd["product"] == "tessera")]
    rows = []
    for pair in ("e_minus1_e0", "e0_e_plus1"):
        held, checked, holding = 0, 0, []
        for fire_key in fires:
            r = head[(head["fire"] == fire_key) & (head["pair"] == pair)]
            if len(r):
                lab = label(r["pearson_delta"].iat[0], r["pearson_lo"].iat[0], r["pearson_hi"].iat[0])
            elif pair not in fire_year_pairs(FIRE_YEAR_CONFIG[fire_key]):
                lab = "= primary"
            else:
                continue
            expected = "gain" if fire_key in EXPECT_GAIN else "no gain" if fire_key in EXPECT_NO_GAIN else "–"
            holds = (lab == "gains") if expected == "gain" else (lab != "gains") if expected == "no gain" else None
            if holds is not None:
                checked += 1
                held += int(holds)
                if holds:
                    holding.append(_fire_label(fire_key))
            rows.append({"pair": pair, "fire": fire_key, "tessera": lab, "expected": expected,
                         "holds": "–" if holds is None else ("yes" if holds else "no")})
        complete = checked == len(EXPECT_GAIN) + len(EXPECT_NO_GAIN)
        overall = ("met" if held == checked else "not met" if held == 0 else "partly met") if complete else \
            f"incomplete ({checked} of {len(EXPECT_GAIN) + len(EXPECT_NO_GAIN)} fires run)"
        rows.append({"pair": pair, "fire": "all",
                     "tessera": f"{held} of {checked} hold" + (f": {', '.join(holding)}" if holding else ""),
                     "expected": "", "holds": overall})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# headline.md
# ---------------------------------------------------------------------------
def _cell(v, lo, hi, signed: bool = False) -> str:
    if pd.isna(v):
        return "–"
    f = "{:+.3f}" if signed else "{:.3f}"
    return f.format(v) + ("" if pd.isna(lo) else f" [{f.format(lo)}, {f.format(hi)}]")


def headline_md(sr, sd, ea, ed, cnt, verdict, ft_all, path: Path) -> None:
    fires = list(ft_all)
    pair_order = list(PAIR_NAMES)
    S = sr[(sr["tile_set"] == CROSS) & (sr["subset"] == sev.HEADLINE_SUBSET) & (sr["target"] == sev.HEADLINE_TARGET)]
    SD = sd[(sd["tile_set"] == CROSS) & (sd["subset"] == sev.HEADLINE_SUBSET) & (sd["target"] == sev.HEADLINE_TARGET)]
    E = ea[ea["tile_set"] == CROSS]
    ED = ed[ed["tile_set"] == CROSS]

    def pair_years(fire_key, pair):
        pairs = ft_all[fire_key]["pairs"]
        return f"{pairs[pair][0]}→{pairs[pair][1]}" if pair in pairs else "= primary"

    def get(df, **kw):
        m = np.ones(len(df), bool)
        for k, v in kw.items():
            m &= (df[k] == v).to_numpy()
        return df[m].iloc[0] if m.any() else None

    L = ["# Fire-year condition: primary vs E−1→E0 and E0→E+1 pairs (decision 002)", "",
         "AlphaEarth and TESSERA v1.1 only: **Clay has only the primary-pair years**, so it has no fire-year pairs.",
         "All numbers on the **cross-pair tile set** (both products ≥ 90% covered in every year of all three pairs;",
         "extent controls exclude other MTBS fires in the union of the pairs' windows), so every pair is scored on the",
         "same tiles. 95% spatial block bootstrap (5.76 km blocks, 2,000 resamples); differences on the same resamples;",
         "no interval below 10 blocks (Marshall). The primary pairs stay the headline (009, 013); these are sensitivity",
         "results.", "", "## Severity: Pearson r of cosine distance vs dNBR (tile mean), inside the perimeter", "",
         "| Fire | Years (primary / E−1→E0 / E0→E+1) | n | Product | Primary | E−1→E0 | E0→E+1 |",
         "|---|---|---|---|---|---|---|"]
    for f in fires:
        yrs = " / ".join(pair_years(f, p) for p in pair_order)
        for p in PRODUCTS:
            cells = []
            for pair in pair_order:
                r = get(S, fire=f, pair=pair, product=p)
                cells.append("= primary" if r is None else _cell(r["pearson_r"], r["pearson_lo"], r["pearson_hi"]))
            n = get(S, fire=f, pair="primary", product=p)["n"]
            L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {yrs} | {n:,} | {LABELS[p]} | " + " | ".join(cells) + " |")

    L += ["", "## Severity: change against the primary pair (Δr, paired CI)", "",
          "| Fire | Pair | AlphaEarth Δr | TESSERA Δr | TESSERA gain − AlphaEarth gain | TESSERA |",
          "|---|---|---|---|---|---|"]
    for f in fires:
        for pair in ("e_minus1_e0", "e0_e_plus1"):
            if pair not in ft_all[f]["pairs"]:
                L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {PAIR_NAMES[pair]} | = primary | = primary | – | = primary |")
                continue
            a = get(SD, fire=f, pair=pair, comparison="pair − primary", product="alphaearth")
            t = get(SD, fire=f, pair=pair, comparison="pair − primary", product="tessera")
            dd = get(SD, fire=f, pair=pair, comparison="difference in differences")
            L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {PAIR_NAMES[pair]} ({pair_years(f, pair)}) "
                     f"| {_cell(a['pearson_delta'], a['pearson_lo'], a['pearson_hi'], True)} "
                     f"| {_cell(t['pearson_delta'], t['pearson_lo'], t['pearson_hi'], True)} "
                     f"| {_cell(dd['pearson_delta'], dd['pearson_lo'], dd['pearson_hi'], True)} "
                     f"| {label(t['pearson_delta'], t['pearson_lo'], t['pearson_hi'])} |")

    L += ["", "## Expectation (fixed before running): TESSERA gains at Creek, Dixie, Hermits Peak; not at Camp", "",
          "Deciding readout: TESSERA Δr above. Gains = CI above 0. Read per pair, never for the better pair.", "",
          "| Pair | Camp | Creek | Dixie | Hermits Peak | Marshall (not deciding) | Verdict |",
          "|---|---|---|---|---|---|---|"]
    order = ["camp_fire", "creek_fire", "dixie_fire", "hermits_peak_fire", "marshall_fire"]
    for pair in ("e_minus1_e0", "e0_e_plus1"):
        v = verdict[verdict["pair"] == pair].set_index("fire")
        cells = [v.loc[f, "tessera"] if f in v.index else "–" for f in order]
        overall = v.loc["all"]
        L.append(f"| {PAIR_NAMES[pair]} | " + " | ".join(cells) + f" | **{overall['holds']}** ({overall['tessera']}) |")

    for test, title in (("burned", "burned vs control"), ("burned_low", "low-severity burned vs control")):
        L += ["", f"## Extent: AUC, {title}", "",
              "| Fire | n (burned / control) | Product | Primary | E−1→E0 | E0→E+1 | Δ E−1→E0 | Δ E0→E+1 |",
              "|---|---|---|---|---|---|---|---|"]
        for f in fires:
            for p in PRODUCTS + [REFERENCE]:
                cells, deltas = [], []
                for pair in pair_order:
                    r = get(E, fire=f, pair=pair, product=p, test=test)
                    cells.append("= primary" if r is None else _cell(r["auc"], r["auc_lo"], r["auc_hi"]))
                for pair in ("e_minus1_e0", "e0_e_plus1"):
                    d = get(ED, fire=f, pair=pair, product=p, test=test, comparison="pair − primary")
                    deltas.append("= primary" if d is None else _cell(d["auc_delta"], d["delta_lo"], d["delta_hi"], True))
                r0 = get(E, fire=f, pair="primary", product=p, test=test)
                n = f"{r0['n_pos']:,} / {r0['n_neg']:,}"
                L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {n} | {LABELS.get(p, 'ΔNDVI (reference)')} | "
                         + " | ".join(cells + deltas) + " |")
        L += ["", "Δ = AUC(pair) − AUC(primary), paired CI. TESSERA gain − AlphaEarth gain: `extent_delta.csv`."]

    # check: cross-pair set vs each pair's own set
    L += ["", "## Check: cross-pair set vs each pair's own tiles and control window", ""]
    m = sr[(sr["subset"] == sev.HEADLINE_SUBSET) & (sr["target"] == sev.HEADLINE_TARGET)]
    j = m[m["tile_set"] == CROSS].merge(m[m["tile_set"] == OWN], on=["fire", "pair", "product"], suffixes=("", "_own"))
    jj = ea[ea["tile_set"] == CROSS].merge(ea[ea["tile_set"] == OWN], on=["fire", "pair", "product", "test"],
                                            suffixes=("", "_own"))
    jj = jj[jj["test"] == "burned"]
    L += ["| Fire | Pair | Severity n (cross / own) | max abs Δr | Extent n burned / control (cross / own) "
          "| max abs ΔAUC |", "|---|---|---|---|---|---|"]
    for f in fires:
        for pair in ft_all[f]["pairs"]:
            a = j[(j["fire"] == f) & (j["pair"] == pair)]
            b = jj[(jj["fire"] == f) & (jj["pair"] == pair)]
            b_p = b[b["product"].isin(PRODUCTS)]
            L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {PAIR_NAMES[pair]} | {a['n'].iat[0]:,} / {a['n_own'].iat[0]:,} "
                     f"| {(a['pearson_r'] - a['pearson_r_own']).abs().max():.3f} "
                     f"| {b_p['n_pos'].iat[0]:,} / {b_p['n_neg'].iat[0]:,} vs {b_p['n_pos_own'].iat[0]:,} / "
                     f"{b_p['n_neg_own'].iat[0]:,} | {(b_p['auc'] - b_p['auc_own']).abs().max():.3f} |")
    L += ["", "Own set: both products covered in the pair's two years; controls on the pair's own window (004/013 as",
          "written). Tile counts per pair and set: `counts.csv`."]
    path.write_text("\n".join(L) + "\n")


# ---------------------------------------------------------------------------
# Figure: change against the primary pair, per fire × fire-year pair
# ---------------------------------------------------------------------------
PAIR_MARKERS = {"e_minus1_e0": "o", "e0_e_plus1": "s"}


def fig_delta(sd: pd.DataFrame, ed: pd.DataFrame, fires: list[str], path: Path) -> None:
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    S = sd[(sd["tile_set"] == CROSS) & (sd["subset"] == sev.HEADLINE_SUBSET) & (sd["target"] == sev.HEADLINE_TARGET)
           & (sd["comparison"] == "pair − primary")].rename(columns={"pearson_delta": "v", "pearson_lo": "lo",
                                                                     "pearson_hi": "hi"})
    E = ed[(ed["tile_set"] == CROSS) & (ed["test"] == "burned") & (ed["comparison"] == "pair − primary")
           ].rename(columns={"auc_delta": "v", "delta_lo": "lo", "delta_hi": "hi"})
    rows = [(f, pair) for f in fires for pair in PAIR_MARKERS]
    fig, axes = plt.subplots(1, 2, figsize=(11, 0.9 + 0.42 * len(rows)), sharey=True, facecolor=SURFACE)
    panels = [(S, "Severity: Δr vs primary (Pearson, dNBR mean, inside perimeter)"),
              (E, "Extent: ΔAUC vs primary (burned vs control)")]
    step = 0.17
    for ax, (D, title) in zip(axes, panels):
        _style(ax)
        ax.grid(axis="y", visible=False)
        ax.axvline(0, color=INK_2, linewidth=1)
        for i, (f, pair) in enumerate(rows):
            y0 = len(rows) - 1 - i
            for k, p in enumerate(PRODUCTS):
                r = D[(D["fire"] == f) & (D["pair"] == pair) & (D["product"] == p)]
                if not len(r):
                    continue
                yy = y0 + (0.5 - k) * step * 2
                v, lo, hi = r[["v", "lo", "hi"]].iloc[0]
                if not pd.isna(lo):
                    ax.plot([lo, hi], [yy, yy], color=COLOURS[p], linewidth=2, solid_capstyle="round")
                ax.scatter([v], [yy], s=40, marker=PAIR_MARKERS[pair], color=COLOURS[p], edgecolors=SURFACE,
                           linewidths=1.5, zorder=3)
        for i, (f, pair) in enumerate(rows):
            if pair not in fire_year_pairs(FIRE_YEAR_CONFIG[f]):
                ax.text(0, len(rows) - 1 - i, "  = primary", va="center", fontsize=7, color=INK_2)
        for b in range(1, len(fires)):  # hairline between fires
            ax.axhline(len(rows) - 2 * b - 0.5, color=INK_2, linewidth=0.3, alpha=0.4)
        ax.set_title(title, fontsize=9, color=INK, loc="left")
    def ylabel(f, pair):
        pairs = fire_year_pairs(FIRE_YEAR_CONFIG[f])
        yrs = f"{pairs[pair][0]}→{pairs[pair][1]}" if pair in pairs else "= primary"
        return f"{_fire_label(f)}  {PAIR_NAMES[pair]}  ({yrs})"
    axes[0].set_yticks(range(len(rows)))
    axes[0].set_yticklabels([ylabel(f, pair) for f, pair in reversed(rows)], fontsize=8, color=INK)
    handles = [Line2D([], [], color=COLOURS[p], marker="o", linestyle="-", linewidth=2, label=LABELS[p])
               for p in PRODUCTS]
    handles += [Line2D([], [], color=INK_2, marker=m, linestyle="", label=PAIR_NAMES[pair])
                for pair, m in PAIR_MARKERS.items()]
    fig.legend(handles=handles, fontsize=8, frameon=False, loc="upper right", ncol=4)
    fig.suptitle("Fire-year pairs against the primary pair, same tiles and resampled blocks (decision 002)\n"
                 "95% paired spatial block bootstrap; no interval below 10 blocks (Marshall). Clay: primary years only",
                 fontsize=9, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


# ---------------------------------------------------------------------------
# One pass over fires: every table (shared by the five-fire run, --check and 021)
# ---------------------------------------------------------------------------
def compute(fires: list[str], write: bool = True, pre_post: bool = False, no_ndvi: tuple = ()) -> tuple:
    """(ft_all, severity_r, severity_delta, extent_auc, extent_delta, counts) for the given fires."""
    ft_all, sr, sd, ea, ed, cnt = {}, [], [], [], [], []
    for f in fires:
        with without_ndvi() if f in no_ndvi else _nothing():
            ft = ft_all[f] = fire_tables(f, write=write, water=f in STRESS_FIRES)
        r, d = severity(f, ft["union"], ft["cross"], CROSS, pre_post=pre_post)
        sr += r
        sd += d
        r, d = extent(f, ft["union"], ft["cross"], ft["cross_ref"], CROSS, pre_post=pre_post)
        ea += r
        ed += d
        for pair, df in ft["own"].items():
            sr += severity(f, {pair: df}, own_cov(df, PRODUCTS), OWN)[0]
            ea += extent(f, {pair: df}, own_cov(df, PRODUCTS), own_cov(df, PRODUCTS + [REFERENCE]), OWN)[0]
        cnt += counts(f, ft)
        logger.info(f"{f}: done")
    return (ft_all, *map(pd.DataFrame, (sr, sd, ea, ed, cnt)))


@contextmanager
def _nothing():
    yield


def write_tables(out_dir: Path, sr, sd, ea, ed, cnt) -> None:
    sr.to_csv(out_dir / "severity_r.csv", index=False)
    sd.to_csv(out_dir / "severity_delta.csv", index=False)
    ea.to_csv(out_dir / "extent_auc.csv", index=False)
    ed.to_csv(out_dir / "extent_delta.csv", index=False)
    cnt.to_csv(out_dir / "counts.csv", index=False)


# ---------------------------------------------------------------------------
# Decision 021: fires, shares, expectations and reading
# ---------------------------------------------------------------------------
def share_after_ignition(fire_key: str) -> float:
    """Share of the fire year from the MTBS ignition date to 31 Dec, inclusive (002's method)."""
    d = dt.datetime.strptime(FIRE_EVENT_IDS[fire_key][-8:], "%Y%m%d").date()
    if d.year != FIRE_YEAR_CONFIG[fire_key]["fire_year"]:
        raise ValueError(f"{fire_key}: ignition {d} is not in fire_year {FIRE_YEAR_CONFIG[fire_key]['fire_year']}")
    days = (dt.date(d.year, 12, 31) - dt.date(d.year, 1, 1)).days + 1
    return ((dt.date(d.year, 12, 31) - d).days + 1) / days


def group_of(fire_key: str) -> str:
    return "stress" if fire_key in STRESS_FIRES else "held out" if fire_key in HELD_OUT_FIRES else "five"


# row → (what it says, comparison, pair, product, expected sign)
EXPECT_021 = {
    "a": ("E0 as \"post\" costs TESSERA: Δr(E−1→E0)", "pair − primary", "e_minus1_e0", "tessera", "-"),
    "b": ("E0 as \"pre\" costs TESSERA less than as \"post\": r(E0→E+1) − r(E−1→E0)", PRE_POST, "e0_e_plus1",
          "tessera", "+"),
    "c": ("E0 as \"post\" hurts TESSERA more than AlphaEarth: difference in differences, E−1→E0",
          "difference in differences", "e_minus1_e0", "tessera − alphaearth", "-"),
}


def applies(fire_key: str, row: str) -> bool:
    s, pairs = share_after_ignition(fire_key), fire_year_pairs(FIRE_YEAR_CONFIG[fire_key])
    if row == "a":
        return "e_minus1_e0" in pairs
    if row == "b":
        return {"e_minus1_e0", "e0_e_plus1"} <= set(pairs) and s <= B_MAX_SHARE
    return "e_minus1_e0" in pairs and C_SHARE[0] <= s <= C_SHARE[1]


def reading_021(fire_key: str, row: str, v: float, lo: float, hi: float) -> str:
    """017's rule at the held-out (and five) fires; one-way at the stress fires; (c) not read at a stress fire."""
    if pd.isna(v):
        return "–"
    stress = fire_key in STRESS_FIRES
    if stress and row == "c":
        return "reported, not read"
    if pd.isna(lo):
        return "no CI"
    below = EXPECT_021[row][4] == "-"
    on, off = (hi < 0, lo > 0) if below else (lo > 0, hi < 0)
    if stress:
        return "agrees" if on else "did not test (label timing, 021)"
    return "agrees" if on else "disagrees" if off else "not shown"


def _head(sd: pd.DataFrame) -> pd.DataFrame:
    return sd[(sd["tile_set"] == CROSS) & (sd["subset"] == sev.HEADLINE_SUBSET) & (sd["target"] == sev.HEADLINE_TARGET)]


def readout_021(sd: pd.DataFrame, fires: list[str]) -> pd.DataFrame:
    """One row per fire × expectation (a), (b), (c), with the 021 reading."""
    H, rows = _head(sd), []
    for f in fires:
        for row, (text, comp, pair, product, sign) in EXPECT_021.items():
            base = {"fire": f, "group": group_of(f), "share_after_ignition": share_after_ignition(f), "row": row,
                    "expectation": text, "expected": "below 0" if sign == "-" else "above 0"}
            if not applies(f, row):
                rows.append({**base, "reading": "does not apply"})
                continue
            r = H[(H["fire"] == f) & (H["comparison"] == comp) & (H["pair"] == pair) & (H["product"] == product)]
            if not len(r):
                rows.append({**base, "reading": "–"})
                continue
            r = r.iloc[0]
            rows.append({**base, "delta": r["pearson_delta"], "lo": r["pearson_lo"], "hi": r["pearson_hi"],
                         "n": int(r["n"]), "n_blocks": int(r["n_blocks"]),
                         "reading": reading_021(f, row, r["pearson_delta"], r["pearson_lo"], r["pearson_hi"])})
    return pd.DataFrame(rows)


def five_fire_deltas() -> pd.DataFrame:
    """The four large fires' severity deltas, read (not recomputed) from results/fire_year_a480/, plus difference
    (iv) from the five-fire check (results/fire_year_new/check/) when it exists."""
    sd = pd.read_csv(OUT_DIR / "severity_delta.csv")
    chk = NEW_OUT_DIR / "check" / "severity_delta.csv"
    if chk.exists():
        c = pd.read_csv(chk)
        sd = pd.concat([sd, c[c["comparison"] == PRE_POST]], ignore_index=True)
    return sd[sd["fire"].isin(LARGE_FIRES)]


# ---------------------------------------------------------------------------
# Decision 021: run guards, run log, data availability
# ---------------------------------------------------------------------------
def status_021() -> str:
    m = re.search(r"^\*\*Status:\*\*\s*(.+)$", DECISION_021.read_text(), re.M)
    return m.group(1).strip() if m else "unknown"


def _git() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=REPO).stdout.strip()
    except OSError:
        return ""


def missing_inputs(fire_key: str) -> dict[str, list[int]]:
    """Product → years missing on disk for the fire's pairs (AlphaEarth, TESSERA, NDVI)."""
    years = sorted({y for p in fire_year_pairs(FIRE_YEAR_CONFIG[fire_key]).values() for y in p})
    out = {}
    for p in PRODUCTS + [REFERENCE]:
        miss = [y for y in years if not sev.product_path(p, fire_key, y).exists()]
        if miss:
            out[p] = miss
    return out


def plan_new_run(today: dt.date) -> tuple[list[str], tuple, dict[str, str]]:
    """(fires to run, fires run without NDVI, {dropped fire: reason}) under 021's drop rule."""
    missing = {f: missing_inputs(f) for f in NEW_FIRES}
    gaps = {f: m for f, m in missing.items() if m}
    if gaps and today < DROP_DATE:
        raise SystemExit(f"021: inputs missing {gaps}. The run waits for every fire's data or {DROP_DATE} (drop rule).")
    dropped = {f: f"missing {', '.join(f'{p} {ys}' for p, ys in m.items() if p != REFERENCE)}"
               for f, m in gaps.items() if set(m) - {REFERENCE}}
    no_ndvi = tuple(f for f, m in gaps.items() if f not in dropped and REFERENCE in m)
    return [f for f in NEW_FIRES if f not in dropped], no_ndvi, dropped


# ---------------------------------------------------------------------------
# Decision 021: dry run and five-fire check
# ---------------------------------------------------------------------------
def dry_run_new() -> None:
    """Coverage and tile / group counts per pair for the new fires. n_pixels only: no feature, nothing written."""
    pd.set_option("display.width", 220)
    for f in NEW_FIRES:
        logger.info(f"{f}: group {group_of(f)}, share of E0 after ignition {share_after_ignition(f):.1%}, "
                    f"pairs {fire_year_pairs(FIRE_YEAR_CONFIG[f])}, missing {missing_inputs(f) or 'nothing'}")
    rows = []
    with coverage_only():
        for f in NEW_FIRES:
            if set(missing_inputs(f)) - {REFERENCE}:
                logger.info(f"{f}: skipped (inputs missing)")
                continue
            with without_ndvi() if REFERENCE in missing_inputs(f) else _nothing():
                rows += counts(f, fire_tables(f, write=False, water=f in STRESS_FIRES))
    if rows:
        logger.info("Tiles per pair (cross_pair = the 021 comparison set):\n%s",
                    pd.DataFrame(rows).drop(columns="other_fires").to_string(index=False))
    logger.info("Dry run done; nothing written, no cosine distance or NDVI difference computed")


def check_five(out_dir: Path) -> None:
    """The five fires with 021's difference (iv), in memory (write=False); every shared number compared with
    results/fire_year_a480/. Gives 021's five-fire record for expectation (b)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    _, sr, sd, ea, ed, cnt = compute(list(FIRES), write=False, pre_post=True)
    write_tables(out_dir, sr, sd, ea, ed, cnt)
    keys = {"severity_r.csv": ["fire", "tile_set", "subset", "target", "pair", "product"],
            "severity_delta.csv": ["fire", "tile_set", "subset", "target", "comparison", "pair", "product"],
            "extent_auc.csv": ["fire", "tile_set", "test", "pair", "product"],
            "extent_delta.csv": ["fire", "tile_set", "test", "comparison", "pair", "product"]}
    rows, ok = [], True
    for name, key in keys.items():
        old, new = pd.read_csv(OUT_DIR / name), pd.read_csv(out_dir / name)
        if "comparison" in new:
            new = new[new["comparison"] != PRE_POST]
        j = old.merge(new, on=key, how="outer", suffixes=("_old", "_new"), indicator=True)
        num = [c[:-4] for c in j.columns if c.endswith("_old") and pd.api.types.is_numeric_dtype(j[c])]
        diff = max((j[f"{c}_old"] - j[f"{c}_new"]).abs().max() for c in num)
        unmatched = int((j["_merge"] != "both").sum())
        ok &= unmatched == 0 and not diff > CHECK_TOL
        rows.append({"file": name, "rows": len(old), "unmatched": unmatched, "max_abs_diff": diff})
    report = pd.DataFrame(rows)
    report.to_csv(out_dir / "compare.csv", index=False)
    logger.info("Five-fire check against %s:\n%s", OUT_DIR, report.to_string(index=False))
    H = _head(sd)
    rec = H[(H["comparison"] == PRE_POST) & (H["product"] == "tessera")]
    logger.info("Difference (iv), TESSERA, five fires:\n%s",
                rec[["fire", "pearson_delta", "pearson_lo", "pearson_hi", "n", "n_blocks"]].to_string(index=False))
    if not ok:
        raise SystemExit("Five-fire check FAILED: see compare.csv")
    logger.info("Five-fire check passed")


# ---------------------------------------------------------------------------
# Decision 021: headline.md
# ---------------------------------------------------------------------------
STRESS_NOTE = ("Stress fires (Woolsey, Shovel Creek) are read **one-way** (021): their initial MTBS labels sit close "
               "to the fire year, which is expected to favour E0 as \"post\", so (a) and (b) read *agrees* or *did not "
               "test (label timing)*, never *disagrees*; (c) is reported, not read. They can confirm the pattern but "
               "cannot refute it.")
CAVEATS_021 = [
    "Ignition share is a proxy for when the fire burned: Cameron Peak burned into December 2020, much of it in "
    "September and October.",
    "The early-season side rests on Hermits Peak alone (74%); every new fire is at 15–49%.",
    "Woolsey and Shovel Creek have initial MTBS assessments; Shovel Creek is 78% grass; Woolsey is urban-edge "
    "chaparral and coastal sage (~1,600 structures lost).",
    "Cameron Peak's NDVI rests on 2–3 clear Landsat observations per pixel (extent reference row only).",
    "Moose's grid spans UTM zones 11 and 12; both products read each pixel from its own zone (#83).",
    "No line is fitted across fires and no count across fires is read (014 rule 4, 019, 021): per-fire points only.",
]


def _pair_years(ft: dict, pair: str) -> str:
    p = ft["pairs"].get(pair)
    return f"{p[0]}→{p[1]}" if p else "= primary"


def headline_021(ro, rec, sr, sd, ea, ed, cnt, ft_all, run: dict, dropped: dict, path: Path) -> None:
    fires = list(ft_all)
    S = sr[(sr["tile_set"] == CROSS) & (sr["subset"] == sev.HEADLINE_SUBSET) & (sr["target"] == sev.HEADLINE_TARGET)]
    SD, E = _head(sd), ea[ea["tile_set"] == CROSS]
    ED = ed[ed["tile_set"] == CROSS]

    def get(df, **kw):
        m = np.ones(len(df), bool)
        for k, v in kw.items():
            m &= (df[k] == v).to_numpy()
        return df[m].iloc[0] if m.any() else None

    def cell(r):
        if r is None or r.get("reading") in ("does not apply",):
            return "–"
        if pd.isna(r.get("delta", np.nan)):
            return r["reading"]
        return f"{_cell(r['delta'], r['lo'], r['hi'], True)} **{r['reading']}**"

    L = ["# Fire-year (E0) pairs on the held-out and stress fires (decision 021)", "",
         f"Run {run['time']} · commit {run['commit']}" + (f" · rerun: {run['rerun_reason']}" if run["rerun_reason"]
                                                          else " · first and only run"), "",
         "AlphaEarth and TESSERA v1.1 (no Clay: it has primary-pair years only). Every number is on 002's **cross-pair",
         "tile set** per fire (both products ≥ 90% covered in every year of all the fire's pairs), with extent controls",
         "on the union of the pairs' windows; 019's water rule on every extent group at the stress fires. 95% spatial",
         "block bootstrap (5.76 km blocks, 2,000 resamples, seed 29); differences on the same resamples. Pearson r of",
         "cosine distance vs dNBR (tile mean), inside the perimeter.", ""]
    if dropped:
        L += ["**Dropped (021 drop rule):** " + "; ".join(f"{_fire_label(f)}: {why}" for f, why in dropped.items()), ""]

    L += ["## Readout (021, fixed before running)", "", STRESS_NOTE, "",
          "| Fire | Group | Share of E0 after ignition | (a) E0 as \"post\" costs TESSERA: Δr(E−1→E0), below 0 "
          "| (b) E0 as \"pre\" costs less: r(E0→E+1) − r(E−1→E0), above 0 "
          "| (c) TESSERA hurt more than AlphaEarth (E−1→E0), below 0 |", "|---|---|---|---|---|---|"]
    for f in fires:
        cells = [cell(get(ro, fire=f, row=k)) for k in EXPECT_021]
        L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {group_of(f)} | {share_after_ignition(f):.0%} | "
                 + " | ".join(cells) + " |")
    L += ["", "(b) applies where ≤ 50% of E0 lies after ignition and both shifted pairs exist (Woolsey's E0→E+1 is "
          "its primary); (c) at 30–50%. 017's rule: CI on the expected side **agrees**, spanning 0 **not shown**, on "
          "the other side **disagrees**.", "",
          "**Record at the four large five-fire fires** (where the expectations came from; read from "
          "`results/fire_year_a480/` and the five-fire check, not part of the test):", "",
          "| Fire | Share | (a) | (b) | (c) |", "|---|---|---|---|---|"]
    for f in LARGE_FIRES:
        cells = [cell(get(rec, fire=f, row=k)) for k in EXPECT_021]
        L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {share_after_ignition(f):.0%} | " + " | ".join(cells) + " |")

    L += ["", "## Severity r per pair (cross-pair set)", "",
          "| Fire | Years (primary / E−1→E0 / E0→E+1) | n | Product | Primary | E−1→E0 | E0→E+1 |",
          "|---|---|---|---|---|---|---|"]
    for f in fires:
        yrs = " / ".join(_pair_years(ft_all[f], p) for p in PAIR_NAMES)
        for p in PRODUCTS:
            cells = []
            for pair in PAIR_NAMES:
                r = get(S, fire=f, pair=pair, product=p)
                cells.append("= primary" if r is None else _cell(r["pearson_r"], r["pearson_lo"], r["pearson_hi"]))
            n = get(S, fire=f, pair="primary", product=p)["n"]
            L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {yrs} | {n:,} | {LABELS[p]} | " + " | ".join(cells) + " |")

    L += ["", "## Change against the primary pair (reported beside the readout)", "",
          "| Fire | Pair | AlphaEarth Δr | TESSERA Δr | TESSERA − AlphaEarth (difference in differences) |",
          "|---|---|---|---|---|"]
    for f in fires:
        for pair in ("e_minus1_e0", "e0_e_plus1"):
            if pair not in ft_all[f]["pairs"]:
                L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {PAIR_NAMES[pair]} | = primary | = primary | – |")
                continue
            a = get(SD, fire=f, pair=pair, comparison="pair − primary", product="alphaearth")
            t = get(SD, fire=f, pair=pair, comparison="pair − primary", product="tessera")
            dd = get(SD, fire=f, pair=pair, comparison="difference in differences")
            L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {PAIR_NAMES[pair]} ({_pair_years(ft_all[f], pair)}) "
                     f"| {_cell(a['pearson_delta'], a['pearson_lo'], a['pearson_hi'], True)} "
                     f"| {_cell(t['pearson_delta'], t['pearson_lo'], t['pearson_hi'], True)} "
                     f"| {_cell(dd['pearson_delta'], dd['pearson_lo'], dd['pearson_hi'], True)} |")

    L += ["", "## Extent: AUC, burned vs control (reported, not read)", "",
          "ΔNDVI: Landsat Jun–Sep, NDVI(pre) − NDVI(post). The primary pair's ΔNDVI is the reference; on a shifted pair",
          "it is labelled with its years and is not a fair test of the index (002, concepts).", "",
          "| Fire | n (burned / control) | Product | Primary | E−1→E0 | E0→E+1 |", "|---|---|---|---|---|---|"]
    for f in fires:
        for p in PRODUCTS + [REFERENCE]:
            cells = []
            for pair in PAIR_NAMES:
                r = get(E, fire=f, pair=pair, product=p, test="burned")
                if r is None:
                    cells.append("= primary" if pair not in ft_all[f]["pairs"] else "–")
                else:
                    cells.append(_cell(r["auc"], r["auc_lo"], r["auc_hi"])
                                 + ("" if pair == "primary" or p != REFERENCE else f" ({_pair_years(ft_all[f], pair)})"))
            r0 = get(E, fire=f, pair="primary", product=p, test="burned")
            n = f"{r0['n_pos']:,} / {r0['n_neg']:,}" if r0 is not None else "–"
            L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {n} | {LABELS.get(p, 'Landsat ΔNDVI (reference)')} | "
                     + " | ".join(cells) + " |")
    L += ["", "Tests A and B, and every ΔAUC with its paired CI: `extent_auc.csv`, `extent_delta.csv`."]

    L += ["", "## Tiles (cross-pair set)", "",
          "| Fire | Inside perimeter (severity n) | Burned | Control | Water removed (019) | Burned / control without "
          "the water rule | Other MTBS fires (union window) |", "|---|---|---|---|---|---|---|"]
    C = cnt[(cnt["tile_set"] == CROSS) & (cnt["pair"] == "primary")]
    for f in fires:
        c = C[C["fire"] == f].iloc[0]
        wet = "–" if pd.isna(c.get("water_removed", np.nan)) else f"{int(c['water_removed']):,}"
        nowr = ("–" if pd.isna(c.get("burned_no_water_rule", np.nan))
                else f"{int(c['burned_no_water_rule']):,} / {int(c['control_no_water_rule']):,}")
        L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {c['inside_perimeter']:,} | {c['burned']:,} | {c['control']:,} "
                 f"| {wet} | {nowr} | {c['other_fires'] or '–'} |")

    L += ["", "## Check: cross-pair set vs each pair's own tiles and control window", "",
          "| Fire | Pair | Severity n (cross / own) | max abs Δr |", "|---|---|---|---|"]
    m = sr[(sr["subset"] == sev.HEADLINE_SUBSET) & (sr["target"] == sev.HEADLINE_TARGET)]
    j = m[m["tile_set"] == CROSS].merge(m[m["tile_set"] == OWN], on=["fire", "pair", "product"], suffixes=("", "_own"))
    for f in fires:
        for pair in ft_all[f]["pairs"]:
            a = j[(j["fire"] == f) & (j["pair"] == pair)]
            L.append(f"| {FIRE_YEAR_CONFIG[f]['label']} | {PAIR_NAMES[pair]} | {a['n'].iat[0]:,} / {a['n_own'].iat[0]:,} "
                     f"| {(a['pearson_r'] - a['pearson_r_own']).abs().max():.3f} |")

    L += ["", "## Caveats", ""] + [f"- {c}" for c in CAVEATS_021]
    path.write_text("\n".join(L) + "\n")


# ---------------------------------------------------------------------------
# Decision 021: talk figure, Δr against the share of E0 after ignition
# ---------------------------------------------------------------------------
GROUP_MARKERS = {"five": "o", "held out": "s", "stress": "D"}
GROUP_LABELS = {"five": "Five-fire set (002)", "held out": "Held-out fire (014)",
                "stress": "Stress fire (019): one-way reading"}


def fig_share(sd_new: pd.DataFrame, sd_five: pd.DataFrame, path: Path) -> None:
    """Two panels (E0 as "post", E0 as "pre"): Δr vs primary against the share of E0 after ignition, per fire and
    product, 95% paired CIs. Five-fire points from results/fire_year_a480/. No line fitted (021). Fire names sit in a
    strip under each panel, with a leader line back to the fire's share, so the y-range fits the data."""
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    D = pd.concat([_head(sd_five), _head(sd_new)], ignore_index=True)
    D = D[D["comparison"] == "pair − primary"]
    fires = [f for f in LARGE_FIRES + NEW_FIRES if f in set(D["fire"])]
    vals = D.loc[D["fire"].isin(fires), ["pearson_delta", "pearson_lo", "pearson_hi"]].to_numpy(float)
    y_lo, y_hi = min(np.nanmin(vals), 0), max(np.nanmax(vals), 0)
    pad = 0.05 * (y_hi - y_lo)
    fig, axes = plt.subplots(2, 2, figsize=(11, 5.9), sharex="col", facecolor=SURFACE,
                             gridspec_kw={"height_ratios": [4, 1.1], "hspace": 0.09})
    panels = [("e_minus1_e0", "E0 as \"post\": E−1 → E0"), ("e0_e_plus1", "E0 as \"pre\": E0 → E+1")]
    dx = {"alphaearth": -0.7, "tessera": 0.7}
    X_LIM, MIN_GAP = (5, 85), 2.6      # x range (%), label spacing in the strip (%)
    for col, (pair, title) in enumerate(panels):
        ax, strip = axes[0, col], axes[1, col]
        _style(ax)
        ax.grid(axis="x", visible=False)
        ax.axhline(0, color=INK_2, linewidth=1)
        absent, shown = [], []
        for f in fires:
            x0 = 100 * share_after_ignition(f)
            g = group_of(f)
            rows = D[(D["fire"] == f) & (D["pair"] == pair)]
            if not len(rows):
                absent.append(_fire_label(f))
                continue
            shown.append((x0, _fire_label(f)))
            for p in PRODUCTS:
                r = rows[rows["product"] == p]
                if not len(r):
                    continue
                v, lo, hi = r[["pearson_delta", "pearson_lo", "pearson_hi"]].iloc[0]
                x = x0 + dx[p]
                if not pd.isna(lo):
                    ax.plot([x, x], [lo, hi], color=COLOURS[p], linewidth=2, solid_capstyle="round", zorder=2)
                hollow = g == "stress"
                ax.scatter([x], [v], s=46, marker=GROUP_MARKERS[g], zorder=3, linewidths=1.6,
                           facecolors=SURFACE if hollow else COLOURS[p], edgecolors=COLOURS[p] if hollow else SURFACE)
        # name strip: names spread to MIN_GAP apart, a leader line back to the fire's share
        shown.sort()
        lab = [x for x, _ in shown]
        for _ in range(50):
            for i in range(1, len(lab)):
                if lab[i] - lab[i - 1] < MIN_GAP:
                    push = (MIN_GAP - (lab[i] - lab[i - 1])) / 2
                    lab[i - 1] -= push
                    lab[i] += push
        strip.set_axis_off()
        strip.set_ylim(0, 1)
        for (x0, name), xl in zip(shown, lab):
            strip.plot([x0, xl], [1.0, 0.84], color=INK_2, linewidth=0.6, clip_on=False)
            strip.text(xl, 0.80, name, rotation=90, ha="center", va="top", fontsize=7, color=INK_2)
        if absent:
            ax.text(0.99, 0.97, "= primary pair, not shown: " + ", ".join(absent), transform=ax.transAxes,
                    ha="right", va="top", fontsize=7, color=INK_2)
        ax.set_xlim(*X_LIM)
        ax.set_ylim(y_lo - pad, y_hi + pad)
        ax.tick_params(labelbottom=True)
        ax.set_title(title, fontsize=9, color=INK, loc="left")
        if col:
            ax.sharey(axes[0, 0])
            ax.tick_params(labelleft=False)
    axes[0, 0].set_ylabel("Δr = r(pair) − r(primary)\n(Pearson, cosine distance vs dNBR, inside perimeter)",
                          fontsize=8, color=INK)
    handles = [Line2D([], [], color=COLOURS[p], marker="o", linestyle="-", linewidth=2, label=LABELS[p])
               for p in PRODUCTS]
    handles += [Line2D([], [], color=INK_2, marker=m, linestyle="", markerfacecolor=SURFACE if g == "stress" else INK_2,
                       label=GROUP_LABELS[g]) for g, m in GROUP_MARKERS.items()]
    fig.supxlabel("Share of the fire year (E0) after ignition (%)", fontsize=8, color=INK, y=0.055)
    fig.legend(handles=handles, fontsize=8, frameon=False, loc="lower center", ncol=5, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("Fire year in a change pair: severity r against the primary pair, by when in the year the fire "
                 "started\n95% paired spatial block bootstrap · one point per fire and product · no line fitted "
                 "(decisions 002, 021)", fontsize=9, color=INK, x=0.01, ha="left")
    fig.subplots_adjust(left=0.08, right=0.99, top=0.87, bottom=0.10, wspace=0.06)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Decision 021: the run
# ---------------------------------------------------------------------------
def run_new(out_dir: Path, rerun_reason: str | None, no_figures: bool) -> None:
    if not status_021().startswith("Accepted"):
        raise SystemExit(f"021 is '{status_021()}': no metric on the new fires until it is Accepted (`accept 021` "
                         "on the PR). Use --dry-run for counts.")
    if not STRESS_RUN_LOG.exists():
        raise SystemExit(f"{STRESS_RUN_LOG} missing: #113's stress run must be the first metric on Woolsey and "
                         "Shovel Creek (019, 021).")
    if (out_dir / "headline.md").exists() and not rerun_reason:
        raise SystemExit(f"{out_dir / 'headline.md'} exists: the 021 run happens once. A rerun is allowed only to fix "
                         "a bug; pass --rerun-reason and record it on #123.")
    fires, no_ndvi, dropped = plan_new_run(dt.date.today())
    run = {"time": dt.datetime.now().isoformat(timespec="seconds"), "commit": _git(),
           "rerun_reason": rerun_reason or "", "fires": " ".join(fires),
           "dropped": "; ".join(f"{f}: {w}" for f, w in dropped.items()), "no_ndvi": " ".join(no_ndvi)}
    out_dir.mkdir(parents=True, exist_ok=True)
    ext.check_auc()
    ft_all, sr, sd, ea, ed, cnt = compute(fires, write=False, pre_post=True, no_ndvi=no_ndvi)
    ro = readout_021(sd, fires)
    five = five_fire_deltas()
    rec = readout_021(five, LARGE_FIRES)
    write_tables(out_dir, sr, sd, ea, ed, cnt)
    ro.to_csv(out_dir / "readout.csv", index=False)
    rec.to_csv(out_dir / "five_fire_record.csv", index=False)
    headline_021(ro, rec, sr, sd, ea, ed, cnt, ft_all, run, dropped, out_dir / "headline.md")
    log = out_dir / "run_log.csv"
    pd.DataFrame([run]).to_csv(log, mode="a", header=not log.exists(), index=False)
    print((out_dir / "headline.md").read_text())
    if not no_figures:
        import matplotlib

        matplotlib.use("Agg")
        (out_dir / "figures").mkdir(exist_ok=True)
        fig_delta(sd, ed, fires, out_dir / "figures" / "fire_year_delta.png")
        fig_share(sd, five, out_dir / "figures" / "fire_year_e0_share.png")
        fig_share(sd, five, TALK_FIG)
    logger.info(f"Wrote {out_dir}/ and {TALK_FIG}")


def figures_new(out_dir: Path) -> None:
    """Redraw the 021 figures from the run's saved CSVs; recomputes nothing."""
    import matplotlib

    matplotlib.use("Agg")
    if not (out_dir / "run_log.csv").exists():
        raise SystemExit(f"No 021 run in {out_dir}: nothing to redraw")
    sd, ed = pd.read_csv(out_dir / "severity_delta.csv"), pd.read_csv(out_dir / "extent_delta.csv")
    fires = [f for f in NEW_FIRES if f in set(sd["fire"])]
    five = five_fire_deltas()
    fig_delta(sd, ed, fires, out_dir / "figures" / "fire_year_delta.png")
    fig_share(sd, five, out_dir / "figures" / "fire_year_e0_share.png")
    fig_share(sd, five, TALK_FIG)
    logger.info(f"Redrew {out_dir}/figures/ and {TALK_FIG} from saved CSVs")

# ---------------------------------------------------------------------------
# Decision 021 addendum (2026-12-04, after the run): bucket medians and Spearman ρ
# ---------------------------------------------------------------------------
# Cutoffs and fire lists from the orchestrator comment on #123 (posted 18:12 CST on 3 Dec, before the 18:44 run):
# thirds of the year by share after ignition, fixed from timing alone. Marshall stays out (002's table).
BUCKETS = [("late", 0.0, 100 / 3), ("mid", 100 / 3, 200 / 3), ("early", 200 / 3, 100.0)]


def buckets_021(out_dir: Path) -> None:
    """Median Δr (pair − primary) per bucket, pair and product with n, and Spearman ρ of Δr with the share after
    ignition (Fisher z CI, Bonett–Wright SE). Reads only the saved severity_delta.csv tables; recomputes no metric."""
    if not (out_dir / "run_log.csv").exists():
        raise SystemExit(f"No 021 run in {out_dir}: nothing to summarise")
    H = _head(pd.concat([five_fire_deltas(), pd.read_csv(out_dir / "severity_delta.csv")], ignore_index=True))
    H = H[(H["comparison"] == "pair − primary") & H["fire"].isin(LARGE_FIRES + NEW_FIRES)].copy()
    if H.duplicated(["fire", "pair", "product"]).any():
        raise SystemExit("duplicate fire × pair × product rows in the saved tables")
    H["share_pct"] = [100 * share_after_ignition(f) for f in H["fire"]]
    H["bucket"] = [next(b for b, lo, hi in BUCKETS if lo <= s < hi) for s in H["share_pct"]]
    rows, rhos = [], []
    for (pair, product), g in H.groupby(["pair", "product"]):
        for b, _, _ in BUCKETS:
            s = g[g["bucket"] == b].sort_values("share_pct")
            if len(s):
                rows.append({"bucket": b, "pair": pair, "product": product, "n": len(s),
                             "median_delta_r": s["pearson_delta"].median(), "min": s["pearson_delta"].min(),
                             "max": s["pearson_delta"].max(), "fires": " ".join(s["fire"])})
        n = len(g)
        rho = stats.spearmanr(g["share_pct"], g["pearson_delta"]).statistic
        se, z = np.sqrt((1 + rho ** 2 / 2) / (n - 3)), np.arctanh(rho)
        rhos.append({"pair": pair, "product": product, "n": n, "spearman_rho": rho,
                     "lo": np.tanh(z - 1.96 * se), "hi": np.tanh(z + 1.96 * se)})
    pd.DataFrame(rows).to_csv(out_dir / "addendum_buckets.csv", index=False)
    pd.DataFrame(rhos).to_csv(out_dir / "addendum_spearman.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    print(pd.DataFrame(rhos).round(3).to_string(index=False))
    logger.info(f"Wrote {out_dir}/addendum_buckets.csv and addendum_spearman.csv")



# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Fire-year (E0) pairs vs primary pairs (#32, decision 002; "
                                                 "new fires: #123, decision 021).")
    parser.add_argument("--fire-set", choices=["five", "new"], default="five",
                        help="five: decision 002 (default). new: the held-out and stress fires, run once (021).")
    parser.add_argument("--fire", nargs="+", choices=list(FIRES), default=list(FIRES))
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--no-figures", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="Five fires with 021's difference (iv), compared with results/fire_year_a480/.")
    mode.add_argument("--dry-run", action="store_true", help="--fire-set new: counts only, nothing written.")
    mode.add_argument("--rerun-reason", help="--fire-set new: allow a rerun (bug fix recorded on #123).")
    mode.add_argument("--figures-only", action="store_true",
                      help="--fire-set new: redraw the figures from the saved CSVs (no metric is recomputed).")
    mode.add_argument("--buckets", action="store_true",
                      help="--fire-set new: 021 addendum, bucket medians and Spearman rho from the saved CSVs.")
    args = parser.parse_args()

    if args.fire_set == "new" or args.dry_run or args.rerun_reason or args.figures_only or args.buckets:
        if args.fire_set != "new":
            parser.error("--dry-run, --rerun-reason, --figures-only and --buckets belong to --fire-set new")
        if args.check or args.fire != list(FIRES):
            parser.error("--fire-set new runs the five 021 fires; --fire and --check do not apply")
        if args.out_dir not in (None, NEW_OUT_DIR):
            parser.error(f"--fire-set new writes only {NEW_OUT_DIR} (021)")
        if args.dry_run:
            dry_run_new()
        elif args.figures_only:
            figures_new(NEW_OUT_DIR)
        elif args.buckets:
            buckets_021(NEW_OUT_DIR)
        else:
            run_new(NEW_OUT_DIR, args.rerun_reason, args.no_figures)
        return
    if args.check:
        check_five(NEW_OUT_DIR / "check")
        return

    out_dir = args.out_dir or OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    ext.check_auc()
    ft_all, sr, sd, ea, ed, cnt = compute(args.fire)
    verdict = verdicts(sd, args.fire)
    write_tables(out_dir, sr, sd, ea, ed, cnt)
    verdict.to_csv(out_dir / "verdict.csv", index=False)
    headline_md(sr, sd, ea, ed, cnt, verdict, ft_all, out_dir / "headline.md")
    print((out_dir / "headline.md").read_text())

    if not args.no_figures:
        import matplotlib

        matplotlib.use("Agg")
        fig_dir = out_dir / "figures"
        fig_dir.mkdir(parents=True, exist_ok=True)
        fig_delta(sd, ed, args.fire, fig_dir / "fire_year_delta.png")
    logger.info(f"Wrote {out_dir}/")


if __name__ == "__main__":
    main()
