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

Usage (from the project root):
  python src/analysis/fire_year_a480.py                 # every table and figure (~5 min)
  python src/analysis/fire_year_a480.py --fire marshall_fire --no-figures
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import FIRE_YEAR_CONFIG, FIRES  # noqa: E402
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


# ---------------------------------------------------------------------------
# Per-tile tables
# ---------------------------------------------------------------------------
def fire_tables(fire_key: str) -> dict:
    """
    Per pair: the severity_a480 per-tile table with extent groups on the union window
    ("union") and on the pair's own window ("own"); plus the cross-pair coverage masks.
    """
    pairs = fire_year_pairs(FIRE_YEAR_CONFIG[fire_key])
    years = sorted({y for p in pairs.values() for y in p})
    window = (years[0], years[-1])
    union, own = {}, {}
    for name, pair in pairs.items():
        # the primary table is built in memory: {fire}_primary.parquet belongs to #29 and stays untouched
        df = sev.build_tiles(fire_key, pair, products=PRODUCTS, write=name != "primary")
        union[name] = ext.add_groups(df.copy(), fire_key, window)
        own[name] = ext.add_groups(df.copy(), fire_key)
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
def comparisons(pairs: list[str], products: list[str]) -> list[tuple[str, str, str, dict]]:
    """(comparison, pair, product, {(pair, product): coefficient}) for differences (a), (b), (c) of decision 002."""
    out = []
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
             products: list[str] = PRODUCTS) -> tuple[list[dict], list[dict]]:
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
            for comp, pair, p, coef in comparisons(list(tabs), products):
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
           tile_set: str) -> tuple[list[dict], list[dict]]:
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
            for comp, pair, p, coef in comparisons(list(tabs), products):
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
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Fire-year (E0) pairs vs primary pairs (#32, decision 002).")
    parser.add_argument("--fire", nargs="+", choices=list(FIRES), default=list(FIRES))
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    ext.check_auc()

    ft_all, sr, sd, ea, ed, cnt = {}, [], [], [], [], []
    for f in args.fire:
        ft = ft_all[f] = fire_tables(f)
        r, d = severity(f, ft["union"], ft["cross"], CROSS)
        sr += r
        sd += d
        r, d = extent(f, ft["union"], ft["cross"], ft["cross_ref"], CROSS)
        ea += r
        ed += d
        for pair, df in ft["own"].items():
            sr += severity(f, {pair: df}, own_cov(df, PRODUCTS), OWN)[0]
            ea += extent(f, {pair: df}, own_cov(df, PRODUCTS), own_cov(df, PRODUCTS + [REFERENCE]), OWN)[0]
        cnt += counts(f, ft)
        logger.info(f"{f}: done")
    sr, sd, ea, ed, cnt = map(pd.DataFrame, (sr, sd, ea, ed, cnt))
    verdict = verdicts(sd, args.fire)

    sr.to_csv(args.out_dir / "severity_r.csv", index=False)
    sd.to_csv(args.out_dir / "severity_delta.csv", index=False)
    ea.to_csv(args.out_dir / "extent_auc.csv", index=False)
    ed.to_csv(args.out_dir / "extent_delta.csv", index=False)
    cnt.to_csv(args.out_dir / "counts.csv", index=False)
    verdict.to_csv(args.out_dir / "verdict.csv", index=False)
    headline_md(sr, sd, ea, ed, cnt, verdict, ft_all, args.out_dir / "headline.md")
    print((args.out_dir / "headline.md").read_text())

    if not args.no_figures:
        import matplotlib

        matplotlib.use("Agg")
        fig_dir = args.out_dir / "figures"
        fig_dir.mkdir(parents=True, exist_ok=True)
        fig_delta(sd, ed, args.fire, fig_dir / "fire_year_delta.png")
    logger.info(f"Wrote {args.out_dir}/")


if __name__ == "__main__":
    main()
