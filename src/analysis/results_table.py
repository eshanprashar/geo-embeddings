"""
results_table.py — one table for every poster number (#101, epic #27).

Reads the result CSVs that the analysis scripts already wrote under results/ and stacks the
numbers the poster states into one long table. It computes nothing new except the medians over
fires, and it changes no result file.

  Five-fire block (headline fires, FIRES):
    009  training-free severity r (shared tiles, dnbr_mean, inside the perimeter) and
         product − AlphaEarth                           severity_a480/severity_r.csv, severity_delta_r.csv
    013  training-free extent AUC, burned and low-severity burned (harder test A), and
         product − AlphaEarth                           extent_a480/auc.csv, auc_delta.csv
    004  LOFO severity R² and r, extent AUC, k = all    block_cv/{product}/summary.csv
    011  Q1: r(cosine distance, NDVI loss), r(NDVI loss, dNBR)          beyond_ndvi/q1.csv
         Q2: Δr and ΔR² over Landsat ΔNDVI (LOFO), ΔR² within fire     beyond_ndvi/q2_gain.csv
    015  Δr over same-scene S2 ΔNBR and S2 ΔNDVI (LOFO), S2 ΔNBR alone  beyond_ndvi_s2a_{nbr,ndvi}/q2_gain.csv
    002  fire-year pairs: severity r, r − primary, extent AUC, verdict  fire_year_a480/*.csv
    016  Clay event pair at Camp: severity r, extent AUC, by cover, unscored share   clay_event/*.csv
    009/023 training-free severity Spearman ρ; ΔNDVI severity r and ρ = 011's Q1 cells (023)
    Medians over the five fires and over the four large fires (Marshall out), computed from the rows.

  Held-out block (HELD_OUT_FIRES; 014 rule 4: never in five-fire rows or medians):
    014  training-free severity r and extent AUC; trained on the five: R², r, AUC; Δr over
         Landsat ΔNDVI and S2 ΔNBR                      held_out/{severity_r,auc,trained,beyond_ndvi}.csv
    017  replication readout with its reading           held_out/readout.csv
    023  training-free ΔNDVI severity r and ρ          ndvi_severity/severity_r.csv (once 023's run exists)

  Seven-fire block (decision 023, amends 014 rule 4): median over the 7 extended-assessment forest fires
    (Camp, Creek, Dixie, Hermits Peak + the three held out) of the training-free metrics only: severity r
    and ρ, extent AUC burned and test A, per product and ΔNDVI. Built only once 023 is Accepted and its
    ΔNDVI run has a run log. Never Marshall or a stress fire; no medians of differences or trained metrics.

  Stress block (019, as amended by 023): per fire only, no medians. AUC, severity r (reported, not read),
    D(p) = AUC(p) − AUC(ΔNDVI) with its band and reading.  stress_fires/{auc,severity_r,readout}.csv
  Fire-year-new block (021, as amended by 023): per fire only, no medians. (a)–(c) with 021's readings.
                                                        fire_year_new/readout.csv

Self-check (runs after every write, or alone with --check): every value, lo, hi, n and note is
re-read from its source cell; the medians match the medians the source scripts saved; the
plan's five-fire LOFO numbers reproduce to 3 decimals; no held-out fire is in the five-fire block;
every median recomputes from its own fire list (no Marshall in a 4- or 7-fire median, no stress fire in
any); the seven-fire block has exactly 023's 16 medians; with --baseline, every row of an earlier table
is still present, byte for byte.

Usage (from the project root, with the shared results/ in place):
  python src/analysis/results_table.py            # → results/poster_table/results_long.csv, results_wide.md
  python src/analysis/results_table.py --check    # re-check an existing results_long.csv
  python src/analysis/results_table.py --baseline old/results_long.csv   # also: every earlier row unchanged
"""

import argparse
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from constants import FIRES, HELD_OUT_FIRES, STRESS_FIRES  # noqa: E402

OUT_DIR = Path("results/poster_table")
FIVE, HELD, STRESS, FYNEW, SEVEN = "five-fire", "held-out", "stress", "fire-year-new", "seven-fire"
LARGE_FIRES = [f for f in FIRES if f != "marshall_fire"]   # 009 keeps Marshall out of averages
BLOCK_FIRES = {FIVE: list(FIRES), HELD: list(HELD_OUT_FIRES), STRESS: list(STRESS_FIRES),
               FYNEW: list(HELD_OUT_FIRES) + list(STRESS_FIRES)}
# Decision 023: the seven extended-assessment forest fires and the training-free metrics that get their median
SEVEN_FIRES = LARGE_FIRES + list(HELD_OUT_FIRES)
SEVEN_METRICS = ["severity_r", "severity_spearman", "extent_auc_burned", "extent_auc_low_severity_test_A"]
SEVEN_PRODUCTS = ["alphaearth", "tessera", "clay", "ndvi"]
MEDIAN_FIRES = {"median_5_fires": list(FIRES), "median_4_large": LARGE_FIRES, "median_7_large": SEVEN_FIRES}
DECISION_023 = Path(__file__).resolve().parents[2] / "docs" / "decisions" / "023-seven-fire-medians.md"
NDVI_SEV = "results/ndvi_severity/severity_r.csv"          # held_out.py --fire-set ndvi_severity (023)
NDVI_SEV_LOG = Path("results/ndvi_severity/run_log.csv")
NDVI_SEV_SET = "shared ∩ ndvi"
PRODUCTS = ["alphaearth", "tessera", "clay"]
COLUMNS = ["block", "fire", "product", "metric", "value", "lo", "hi", "n", "pair", "note",
           "source", "source_key", "source_cols", "decision"]
MARSHALL_NOTE = "Marshall: 4 blocks, no CI; MTBS initial assessment (009)"

# The plan's five-fire medians (docs/plans/2026-12-conference.md, scope table): LOFO severity R², r at k = all.
PLAN_LOFO = {"clay": (0.948, 0.987), "tessera": (0.888, 0.965),
             "alphaearth": (0.775, 0.952), "ndvi": (0.745, 0.968)}


@dataclass
class Spec:
    """One block of rows taken from one source CSV."""
    source: str
    decision: str
    metric: str | Callable[[pd.Series], str]
    value: str
    filters: dict = field(default_factory=dict)
    lo: str | None = None
    hi: str | None = None
    n: tuple[str, ...] = ()
    product: str | Callable[[pd.Series], str] = "product"   # column name, or a function of the row
    id_cols: tuple[str, ...] = ("fire", "product")           # with filters, identify one source row
    pair: str | None = None
    note: Callable[[pd.Series], str] | None = None
    block: str = FIVE
    median: bool = True
    fire: str | None = None                                  # fixed fire when the source has no fire column


def _get(row: pd.Series, how) -> str:
    return how(row) if callable(how) else str(row[how])


def read_source(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


def select(df: pd.DataFrame, key: dict) -> pd.DataFrame:
    def text(x) -> str:
        return "nan" if pd.isna(x) else str(x)

    mask = np.ones(len(df), dtype=bool)
    for col, val in key.items():
        mask &= df[col].map(text).to_numpy() == text(val)
    return df[mask]


def num(row: pd.Series, col: str | None) -> float:
    return float(row[col]) if col else np.nan


def take(spec: Spec, cache: dict) -> list[dict]:
    df = cache.setdefault(spec.source, read_source(spec.source))
    sub = select(df, spec.filters)
    fires = BLOCK_FIRES[spec.block]
    if spec.fire is None:
        sub = sub[sub["fire"].isin(fires)]
    if sub.empty:
        raise SystemExit(f"{spec.source}: no rows for {spec.filters}")
    rows = []
    for _, r in sub.iterrows():
        key = {**spec.filters, **{c: r[c] for c in spec.id_cols}}
        if len(select(df, key)) != 1:
            raise SystemExit(f"{spec.source}: key {key} does not pick one row")
        fire = spec.fire or r["fire"]
        rows.append({
            "block": spec.block, "fire": fire, "product": _get(r, spec.product),
            "metric": spec.metric(r) if callable(spec.metric) else spec.metric, "value": num(r, spec.value),
            "lo": num(r, spec.lo), "hi": num(r, spec.hi),
            "n": int(sum(r[c] for c in spec.n)) if spec.n and not any(pd.isna(r[c]) for c in spec.n) else pd.NA,
            "pair": str(r[spec.pair]) if spec.pair else "",
            "note": spec.note(r) if spec.note else (MARSHALL_NOTE if fire == "marshall_fire" else ""),
            "source": spec.source,
            "source_key": ";".join(f"{k}={v}" for k, v in key.items()),
            "source_cols": "|".join([spec.value, spec.lo or "", spec.hi or "", "+".join(spec.n)]),
            "decision": spec.decision, "_median": spec.median,
        })
    return rows


def specs() -> list[Spec]:
    R = "results/"
    inside = {"subset": "inside_perimeter", "target": "dnbr_mean"}
    pearson = dict(value="pearson_r", lo="pearson_lo", hi="pearson_hi", n=("n",), pair="pair")
    delta = dict(value="pearson_delta", lo="pearson_lo", hi="pearson_hi", n=("n",), pair="pair",
                 product=lambda r: f"{r['product']} − {r['minus']}")
    auc = dict(value="auc", lo="auc_lo", hi="auc_hi", n=("n_pos", "n_neg"), pair="pair")
    tests = {"burned": "extent_auc_burned", "burned_low": "extent_auc_low_severity_test_A"}
    out: list[Spec] = []

    # 009 severity, 013 extent: training-free, shared tiles
    out.append(Spec(R + "severity_a480/severity_r.csv", "009", "severity_r",
                    filters={**inside, "tile_set": "shared"}, **pearson))
    out.append(Spec(R + "severity_a480/severity_delta_r.csv", "009", "severity_r_minus_alphaearth",
                    filters=inside, **delta))
    spearman = dict(value="spearman_r", lo="spearman_lo", hi="spearman_hi", n=("n",), pair="pair")
    out.append(Spec(R + "severity_a480/severity_r.csv", "009", "severity_spearman",
                    filters={**inside, "tile_set": "shared"}, **spearman))
    # 023: training-free ΔNDVI severity r and ρ at the five fires = 011's Q1 cells (shared ∩ NDVI tiles)
    for method, metric in [("pearson", "severity_r"), ("spearman", "severity_spearman")]:
        out.append(Spec(R + "beyond_ndvi/q1.csv", "023", metric,
                        filters={"subset": "inside_perimeter", "x": "ndvi_loss", "y": "dnbr_mean", "method": method},
                        value="r", lo="lo", hi="hi", n=("n",), product=lambda r: "ndvi", id_cols=("fire",),
                        note=lambda r: MARSHALL_NOTE if r["fire"] == "marshall_fire"
                        else "ΔNDVI: 011 Q1 cell, shared ∩ NDVI tiles (023)"))
    for test, metric in tests.items():
        out.append(Spec(R + "extent_a480/auc.csv", "013", metric,
                        filters={"test": test, "tile_set": "shared"}, **auc))
        out.append(Spec(R + "extent_a480/auc_delta.csv", "013", metric + "_minus_alphaearth",
                        filters={"test": test, "tile_set": "shared"}, value="auc_delta", lo="delta_lo",
                        hi="delta_hi", n=("n_pos", "n_neg"), pair="pair",
                        product=lambda r: f"{r['product']} − {r['minus']}"))

    # 004 trained, leave-one-fire-out, k = all, mean features
    for p in PRODUCTS + ["ndvi"]:
        src = R + f"block_cv/{p}/summary.csv"
        lofo = {"features": "mean", "scheme": "lofo", "k": "all"}
        for task, col, metric in [("severity", "r2", "lofo_severity_r2"), ("severity", "r", "lofo_severity_r"),
                                  ("extent", "auc", "lofo_extent_auc")]:
            out.append(Spec(src, "004", metric, filters={**lofo, "task": task}, value=col, n=("n_tiles",),
                            product=lambda r, p=p: p, id_cols=("fire",)))

    # 011 Q1 (Pearson, inside the perimeter)
    q1 = {"subset": "inside_perimeter", "method": "pearson"}
    for p in PRODUCTS:
        out.append(Spec(R + "beyond_ndvi/q1.csv", "011", "q1_r_cos_vs_ndvi_loss",
                        filters={**q1, "x": f"cos_{p}", "y": "ndvi_loss"}, value="r", lo="lo", hi="hi",
                        n=("n",), product=lambda r, p=p: p, id_cols=("fire",)))
    out.append(Spec(R + "beyond_ndvi/q1.csv", "011", "q1_r_ndvi_loss_vs_dnbr",
                    filters={**q1, "x": "ndvi_loss", "y": "dnbr_mean"}, value="r", lo="lo", hi="hi",
                    n=("n",), product=lambda r: "ndvi", id_cols=("fire",)))

    # 011 Q2 over Landsat ΔNDVI; 015 over same-scene S2 ΔNBR / ΔNDVI (mean features, k = all)
    gain = dict(n=("n_tiles",), id_cols=("fire", "product"))
    for src, base, dec, schemes in [
        ("beyond_ndvi/q2_gain.csv", "ndvi", "011", ["lofo", "block"]),
        ("beyond_ndvi_s2a_nbr/q2_gain.csv", "s2a_nbr", "015", ["lofo", "block"]),
        ("beyond_ndvi_s2a_ndvi/q2_gain.csv", "s2a_ndvi", "015", ["lofo"]),
    ]:
        name = {"ndvi": "landsat_dndvi", "s2a_nbr": "s2_dnbr", "s2a_ndvi": "s2_dndvi"}[base]
        for p in PRODUCTS:
            for scheme in schemes:
                f = {"scheme": scheme, "k": "all", "model_b": f"{base}+{p}"}
                tag = "lofo" if scheme == "lofo" else "within_fire"
                out.append(Spec(R + src, dec, f"{tag}_dr_over_{name}", filters=f, value="d_r",
                                lo="d_r_lo", hi="d_r_hi", **gain))
                out.append(Spec(R + src, dec, f"{tag}_dr2_over_{name}", filters=f, value="d_r2",
                                lo="d_r2_lo", hi="d_r2_hi", **gain))
        if base == "s2a_nbr":     # the baseline alone (same in every product's row; read from Clay's)
            out.append(Spec(R + src, "015", "lofo_r_s2_dnbr_alone",
                            filters={"scheme": "lofo", "k": "all", "model_b": "s2a_nbr+clay"},
                            value="r_ndvi", n=("n_tiles",), product=lambda r: "s2_dnbr",
                            note=lambda r: "S2 ΔNBR alone (model A), from the Clay row"))

    # 002 fire-year pairs (cross-pair tile set, inside the perimeter, dnbr_mean)
    fy = {**inside, "tile_set": "cross_pair"}
    for pair in ["primary", "e_minus1_e0", "e0_e_plus1"]:
        out.append(Spec(R + "fire_year_a480/severity_r.csv", "002", f"fire_year_severity_r[{pair}]",
                        filters={**fy, "pair": pair}, value="pearson_r", lo="pearson_lo", hi="pearson_hi",
                        n=("n",), pair="years", median=False))
        out.append(Spec(R + "fire_year_a480/extent_auc.csv", "002", f"fire_year_extent_auc_burned[{pair}]",
                        filters={"tile_set": "cross_pair", "test": "burned", "pair": pair}, value="auc",
                        lo="auc_lo", hi="auc_hi", n=("n_pos", "n_neg"), pair="years", median=False))
        if pair != "primary":
            out.append(Spec(R + "fire_year_a480/severity_delta.csv", "002",
                            f"fire_year_severity_r_minus_primary[{pair}]",
                            filters={**fy, "pair": pair, "comparison": "pair − primary"},
                            value="pearson_delta", lo="pearson_lo", hi="pearson_hi", n=("n",),
                            pair="years", median=False))
            out.append(Spec(R + "fire_year_a480/verdict.csv", "002", f"fire_year_verdict[{pair}]",
                            filters={"pair": pair}, value="", product=lambda r: "tessera", id_cols=("fire",),
                            median=False,
                            note=lambda r: f"TESSERA {r['tessera']}; expected {r['expected']}; holds {r['holds']}"))

    # 016 Clay event pair at Camp (tiles = all, as headline in 016)
    ev = dict(id_cols=("product",), fire="camp_fire", median=False, pair="pair")
    out.append(Spec(R + "clay_event/severity.csv", "016", "clay_event_severity_r",
                    filters={"tiles": "all", "target": "dnbr_mean"}, value="pearson_r", lo="pearson_lo",
                    hi="pearson_hi", n=("n",), **ev))
    for test, metric in tests.items():
        out.append(Spec(R + "clay_event/extent.csv", "016", "clay_event_" + metric,
                        filters={"tiles": "all", "test": test}, value="auc", lo="auc_lo", hi="auc_hi",
                        n=("n_pos", "n_neg"), **{**ev, "pair": None}))
    for prod, col in [("clay", "r_clay"), ("clay_event", "r_clay_event")]:
        out.append(Spec(R + "clay_event/by_cover.csv", "016",
                        lambda r: f"clay_event_severity_r_by_cover[{r['cover']}]", value=col,
                        lo=col + "_lo", hi=col + "_hi", n=("n_inside",), product=lambda r, p=prod: p,
                        id_cols=("cover",), fire="camp_fire", median=False,
                        note=lambda r: "post hoc (016 Results)"))
    out.append(Spec(R + "clay_event/coverage_loss.csv", "016", "clay_event_share_inside_unscored",
                    value="share_unscored", n=("n_shared_inside",), product=lambda r: "clay_event",
                    id_cols=(), fire="camp_fire", median=False))

    # 014 / 017 held-out fires
    h = dict(block=HELD, median=False)
    out.append(Spec(R + "held_out/severity_r.csv", "014", "severity_r",
                    filters={**inside, "tile_set": "shared"}, **pearson, **h))
    out.append(Spec(R + "held_out/severity_r.csv", "014", "severity_spearman",
                    filters={**inside, "tile_set": "shared"}, **spearman, **h))
    if Path(NDVI_SEV).exists():      # 023's one run
        for kind, metric in [("pearson", "severity_r"), ("spearman", "severity_spearman")]:
            out.append(Spec(NDVI_SEV, "023", metric, filters={**inside, "tile_set": NDVI_SEV_SET},
                            value=f"{kind}_r", lo=f"{kind}_lo", hi=f"{kind}_hi", n=("n",), pair="pair",
                            note=lambda r: f"ΔNDVI: shared ∩ NDVI tiles; {r['n_dropped_no_ndvi']} of "
                                           f"{r['n_shared']} shared tiles without ΔNDVI (023)", **h))
    for test, metric in tests.items():
        out.append(Spec(R + "held_out/auc.csv", "014", metric,
                        filters={"test": test, "tile_set": "shared"}, **auc, **h))
    for task, col, metric, n in [("severity", "r2", "trained_on_five_severity_r2", ("n",)),
                                 ("severity", "r", "trained_on_five_severity_r", ("n",)),
                                 ("extent", "auc", "trained_on_five_extent_auc", ("n_pos", "n_neg"))]:
        out.append(Spec(R + "held_out/trained.csv", "014", metric,
                        filters={"task": task, "k": "all", "tile_set": "shared"}, value=col,
                        lo=col + "_lo", hi=col + "_hi", n=n, **h))
    for base, name in [("ndvi", "landsat_dndvi"), ("s2a_nbr", "s2_dnbr")]:
        out.append(Spec(R + "held_out/beyond_ndvi.csv", "014", f"trained_on_five_dr_over_{name}",
                        filters={"baseline": base, "k": "all"}, value="d_r", lo="d_r_lo", hi="d_r_hi",
                        n=("n_tiles",), **h))
    out.append(Spec(R + "held_out/readout.csv", "017",
                    lambda r: f"readout_{r['readout']}: {r['comparison']}", value="d", lo="lo", hi="hi",
                    id_cols=("fire", "readout", "product", "baseline"),
                    note=lambda r: f"{r['reading']} (expected {r['expected']})", **h))

    # 019 stress fires, per fire only (023: on the poster fire by fire; never in a median)
    st = dict(block=STRESS, median=False)
    st_note = "reported, not read (019); 019's shared set includes NDVI"
    out.append(Spec(R + "stress_fires/severity_r.csv", "019", "severity_r",
                    filters={**inside, "tile_set": "shared"}, value="pearson_r", lo="pearson_lo", hi="pearson_hi",
                    n=("n",), note=lambda r: st_note, **st))
    for test, metric in tests.items():
        out.append(Spec(R + "stress_fires/auc.csv", "019", metric, filters={"test": test, "tile_set": "shared"},
                        **auc, note=lambda r: "019's shared set, after the water rule", **st))
    out.append(Spec(R + "stress_fires/readout.csv", "019", "stress_readout_auc_minus_ndvi_auc",
                    value="d", lo="lo", hi="hi", n=("n_pos", "n_neg"), id_cols=("fire", "product"),
                    note=lambda r: f"{r['reading']}; band {r['band']}: {r['reported_as']} (expected {r['expected']})",
                    **st))

    # 021 fire-year pairs on the new fires, per fire only (023: on the poster fire by fire; never in a median)
    out.append(Spec(R + "fire_year_new/readout.csv", "021", lambda r: f"fire_year_readout_{r['row']}",
                    value="delta", lo="lo", hi="hi", n=("n",), id_cols=("fire", "row"),
                    product=lambda r: "tessera − alphaearth" if r["row"] == "c" else "tessera",
                    note=lambda r: f"{r['reading']} (expected {r['expected']}: {r['expectation']})",
                    block=FYNEW, median=False))
    return out


def status_023() -> str:
    import re
    m = re.search(r"^\*\*Status:\*\*\s*(.+)$", DECISION_023.read_text(), re.M)
    return m.group(1).strip() if m else "unknown"


def seven_allowed() -> tuple[bool, str]:
    if not status_023().startswith("Accepted"):
        return False, f"023 is '{status_023()}': no seven-fire median until `accept 023`"
    if not NDVI_SEV_LOG.exists():
        return False, f"{NDVI_SEV_LOG} missing: 023's ΔNDVI severity run comes first"
    return True, ""


def median_row(block: str, name: str, metric: str, product: str, vals: np.ndarray, decision: str,
               note: str) -> dict:
    return {"block": block, "fire": name, "product": product, "metric": metric,
            "value": float(np.median(vals)), "lo": np.nan, "hi": np.nan, "n": pd.NA, "pair": "", "note": note,
            "source": "computed from this table", "source_key": "", "source_cols": "", "decision": decision,
            "_median": False}


def add_seven(t: pd.DataFrame) -> pd.DataFrame:
    """023: median over the seven extended-assessment forest fires, training-free metrics only."""
    ok, why = seven_allowed()
    if not ok:
        print(f"seven-fire block not built: {why}")
        return t
    rows = []
    per_fire = t[((t["block"] == FIVE) & t["fire"].isin(LARGE_FIRES)) | ((t["block"] == HELD) & t["fire"].isin(HELD_OUT_FIRES))]
    for metric in SEVEN_METRICS:
        for product in SEVEN_PRODUCTS:
            g = per_fire[(per_fire["metric"] == metric) & (per_fire["product"] == product)]
            vals = g.set_index("fire").reindex(SEVEN_FIRES)["value"]
            if vals.isna().any():
                raise SystemExit(f"023: {metric} {product} lacks {list(vals[vals.isna()].index)}; no median is formed "
                                 "without all seven fires")
            rows.append(median_row(SEVEN, "median_7_large", metric, product, vals.to_numpy(), "023",
                                   "median of 7 large forest fires (4 development + 3 held out), 023"))
    return pd.concat([t, pd.DataFrame(rows)], ignore_index=True)


def add_medians(t: pd.DataFrame) -> pd.DataFrame:
    """Median over the five fires and over the four large fires, per metric and product."""
    rows = []
    five = t[(t["block"] == FIVE) & t["_median"]]
    for (metric, product), g in five.groupby(["metric", "product"], sort=False):
        for name, fires in [("median_5_fires", list(FIRES)), ("median_4_large", LARGE_FIRES)]:
            vals = g.set_index("fire").reindex(fires)["value"]
            if vals.isna().any():
                continue
            rows.append({"block": FIVE, "fire": name, "product": product, "metric": metric,
                         "value": float(np.median(vals.to_numpy())), "lo": np.nan, "hi": np.nan,
                         "n": pd.NA, "pair": "", "note": f"median of the {len(fires)} fire rows",
                         "source": "computed from this table", "source_key": "", "source_cols": "",
                         "decision": g["decision"].iloc[0], "_median": False})
    return pd.concat([t, pd.DataFrame(rows)], ignore_index=True)


def build() -> pd.DataFrame:
    cache: dict = {}
    t = pd.DataFrame([row for s in specs() for row in take(s, cache)])
    t = add_medians(t)
    t = add_seven(t)
    dup = t.duplicated(["block", "fire", "product", "metric"], keep=False)
    if dup.any():
        raise SystemExit(f"duplicate rows:\n{t[dup][['fire', 'product', 'metric']]}")
    return t[COLUMNS]


# ---------------------------------------------------------------- self-check

def same(a, b) -> bool:
    if pd.isna(a) and pd.isna(b):
        return True
    return not (pd.isna(a) or pd.isna(b)) and float(a) == float(b)


def self_check(t: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    cache: dict = {}
    src_rows = t[t["source"].str.startswith("results/")]
    for _, r in src_rows.iterrows():
        df = cache.setdefault(r["source"], read_source(r["source"]))
        key = dict(kv.split("=", 1) for kv in r["source_key"].split(";")) if r["source_key"] else {}
        hit = select(df, key)
        if len(hit) != 1:
            errors.append(f"{r['source']} [{r['source_key']}]: {len(hit)} source rows")
            continue
        s = hit.iloc[0]
        v, lo, hi, n = r["source_cols"].split("|")
        for col, got in [(v, r["value"]), (lo, r["lo"]), (hi, r["hi"])]:
            if col and not same(s[col], got):
                errors.append(f"{r['source']} [{r['source_key']}] {col}: {got} != {s[col]}")
        if n and any(pd.isna(s[c]) for c in n.split("+")):
            if not pd.isna(r["n"]):
                errors.append(f"{r['source']} [{r['source_key']}] n: {r['n']} for an empty source cell")
        elif n and int(sum(s[c] for c in n.split("+"))) != int(r["n"]):
            errors.append(f"{r['source']} [{r['source_key']}] n: {r['n']}")
        # text read from the source: the 017 reading and the 002 verdict
        if r["metric"].startswith("readout_") and not r["note"].startswith(f"{s['reading']} (expected {s['expected']})"):
            errors.append(f"{r['source']} [{r['source_key']}] reading: {r['note']!r} != {s['reading']!r}")
        if r["metric"].startswith("fire_year_verdict") and r["note"] != (
                f"TESSERA {s['tessera']}; expected {s['expected']}; holds {s['holds']}"):
            errors.append(f"{r['source']} [{r['source_key']}] verdict: {r['note']!r}")

    # fire blocks (014 rule 4)
    five = t[t["block"] == FIVE]
    held = t[t["block"] == HELD]
    if five["fire"].isin(HELD_OUT_FIRES).any():
        errors.append("a held-out fire is in the five-fire block")
    if not held["fire"].isin(HELD_OUT_FIRES).all():
        errors.append("a five-fire key is in the held-out block")
    if set(held["fire"]) != set(HELD_OUT_FIRES):
        errors.append(f"held-out block fires {sorted(set(held['fire']))} != {sorted(HELD_OUT_FIRES)}")

    for block in (STRESS, FYNEW):
        b = t[t["block"] == block]
        if not b["fire"].isin(BLOCK_FIRES[block]).all():
            errors.append(f"{block} block has fires outside {BLOCK_FIRES[block]}")
    for _, r in t[t["metric"].str.startswith("fire_year_readout_")].iterrows():
        s = select(cache.setdefault(r["source"], read_source(r["source"])),
                   dict(kv.split("=", 1) for kv in r["source_key"].split(";"))).iloc[0]
        if not r["note"].startswith(f"{s['reading']} (expected {s['expected']}"):
            errors.append(f"{r['source']} [{r['source_key']}] reading: {r['note']!r} != {s['reading']!r}")

    # every median recomputes from exactly its own fires (023: no Marshall in 4 or 7, no stress fire in any)
    meds = t[t["fire"].isin(MEDIAN_FIRES)]
    if not meds["block"].isin([FIVE, SEVEN]).all():
        errors.append("a median row outside the five-fire and seven-fire blocks")
    for _, m in meds.iterrows():
        fires = MEDIAN_FIRES[m["fire"]]
        if any(f in STRESS_FIRES for f in fires) or (m["fire"] != "median_5_fires" and "marshall_fire" in fires):
            errors.append(f"{m['fire']}: fire list breaks 023")
        rows_ = t[t["fire"].isin(fires) & t["block"].isin([FIVE, HELD]) & (t["metric"] == m["metric"])
                  & (t["product"] == m["product"])]
        if len(rows_) != len(fires) or rows_["fire"].nunique() != len(fires):
            errors.append(f"{m['fire']} {m['metric']} {m['product']}: {len(rows_)} fire rows for {len(fires)} fires")
        elif not np.isclose(float(np.median(rows_["value"].to_numpy(float))), float(m["value"]), rtol=0, atol=1e-12):
            errors.append(f"{m['fire']} {m['metric']} {m['product']}: median does not recompute")
    seven = t[t["block"] == SEVEN]
    want = {(m, p) for m in SEVEN_METRICS for p in SEVEN_PRODUCTS}
    if len(seven) and (set(zip(seven["metric"], seven["product"])) != want or len(seven) != len(want)
                       or set(seven["fire"]) != {"median_7_large"}):
        errors.append(f"seven-fire block is not exactly 023's {len(want)} medians")
    if seven_allowed()[0] and seven.empty:
        errors.append("023 is Accepted and its run exists, but the seven-fire block is missing")

    def med(metric: str, product: str, over: str) -> float:
        m = t[(t["fire"] == over) & (t["metric"] == metric) & (t["product"] == product)]
        return float(m["value"].iloc[0]) if len(m) == 1 else np.nan

    # medians against the medians the source scripts saved
    for p in PRODUCTS + ["ndvi"]:
        s = read_source(f"results/block_cv/{p}/summary.csv")
        for task, col, metric in [("severity", "r2", "lofo_severity_r2"), ("severity", "r", "lofo_severity_r"),
                                  ("extent", "auc", "lofo_extent_auc")]:
            ref = select(s, {"task": task, "features": "mean", "scheme": "lofo", "k": "all",
                             "fire": "median_over_fires"})[col].iloc[0]
            if not np.isclose(med(metric, p, "median_5_fires"), ref, rtol=0, atol=1e-12):
                errors.append(f"block_cv {p} {metric} median {med(metric, p, 'median_5_fires')} != {ref}")
        for p_plan, (r2, r) in PLAN_LOFO.items():
            if p_plan != p:
                continue
            for metric, want in [("lofo_severity_r2", r2), ("lofo_severity_r", r)]:
                if round(med(metric, p, "median_5_fires"), 3) != want:
                    errors.append(f"plan: {p} {metric} median {med(metric, p, 'median_5_fires'):.4f} != {want}")
    summ = read_source("results/beyond_ndvi/q2_summary.csv")
    for p in PRODUCTS:
        for over, name in [("median_5_fires", "median_5_fires"), ("median_4_large", "median_4_large")]:
            ref = select(summ, {"scheme": "lofo", "k": "all", "model_b": f"ndvi+{p}", "over": over})
            for col, metric in [("d_r", "lofo_dr_over_landsat_dndvi"), ("d_r2", "lofo_dr2_over_landsat_dndvi")]:
                if len(ref) != 1 or not np.isclose(med(metric, p, name), ref[col].iloc[0], rtol=0, atol=1e-12):
                    errors.append(f"q2_summary {p} {metric} {over} does not reproduce")
    return errors


# ---------------------------------------------------------------- wide markdown

MEDIAN_LABEL = {"median_5_fires": "Median, 5 fires", "median_4_large": "Median, 4 large",
                "median_7_large": "**Median, 7 large forest fires (4 development + 3 held out)**"}
METRIC_NOTE = {"severity_r": "Landsat ΔNDVI column: training-free r of NDVI loss vs dNBR on the shared set ∩ "
                             "NDVI-covered tiles (five fires: 011 Q1; held out: 023's run; stress fires: #113's run, 019)",
               "severity_spearman": "Landsat ΔNDVI column as for severity_r",
               "lofo_severity_r": "trained, leave-one-fire-out; the Landsat ΔNDVI column is the one-predictor "
                                  "model dNBR ~ ΔNDVI, not the training-free ΔNDVI r (`severity_r`, 023)"}


def fire_label(key: str) -> str:
    if key in MEDIAN_LABEL:
        return MEDIAN_LABEL[key]
    name = key.removesuffix("_fire").replace("_", " ").title()
    return name + (" (held out)" if key in HELD_OUT_FIRES else "")


PRODUCT_LABEL = {"alphaearth": "AlphaEarth", "tessera": "TESSERA v1.1", "clay": "Clay", "ndvi": "Landsat ΔNDVI",
                 "s2_dnbr": "S2 ΔNBR", "clay_event": "Clay event pair", "clay_event-clay": "event − summer"}


def product_label(p: str) -> str:
    return " − ".join(PRODUCT_LABEL.get(s, s) for s in p.split(" − "))


def cell(r: pd.Series, signed: bool) -> str:
    if pd.isna(r["value"]):
        return r["note"].split(" (expected")[0]
    fmt = "{:+.3f}" if signed else "{:.3f}"
    s = fmt.format(r["value"])
    if not pd.isna(r["lo"]):
        s += " [" + fmt.format(r["lo"]) + ", " + fmt.format(r["hi"]) + "]"
    if r["metric"].startswith(("readout_", "fire_year_readout_", "stress_readout_")):
        s += f" {r['note'].split(' (expected')[0]}"
    return s


def wide_md(t: pd.DataFrame) -> str:
    lines = ["# Poster results table", "",
             "Written by `python src/analysis/results_table.py` from the result files under `results/`; "
             "every number is in `results_long.csv` with its source file and decision. "
             "95% spatial block-bootstrap CIs in brackets. Marshall: 4 blocks, no CI (009). "
             "Held-out fires are a separate block and never enter five-fire medians (014 rule 4). "
             "The seven-fire block (023) is the median over the 7 extended-assessment forest fires "
             "(Camp, Creek, Dixie, Hermits Peak + Cameron Peak, Moose, Schneider Springs) of training-free metrics "
             "only, shown with the per-fire values and the four-fire median; product ranking is read per fire "
             "(017), never from a median. Stress fires (019) and fire-year pairs on the new fires (021) are per "
             "fire only. Cameron Peak's ΔNDVI rests on 2–3 clear Landsat observations per pixel.", ""]
    fire_order = (list(FIRES) + ["median_5_fires", "median_4_large"] + list(HELD_OUT_FIRES) + ["median_7_large"]
                  + list(STRESS_FIRES))
    for (block, metric), g in t.groupby(["block", "metric"], sort=False):
        metric_signed = any(s in metric for s in ("minus", "_dr", "readout_"))
        dec = g["decision"].iloc[0]
        if block == SEVEN:   # the seven per-fire values, the seven-fire median and the four-fire median
            g = pd.concat([t[(t["block"] == FIVE) & t["fire"].isin(LARGE_FIRES + ["median_4_large"])
                             & (t["metric"] == metric) & t["product"].isin(SEVEN_PRODUCTS)],
                           t[(t["block"] == HELD) & (t["metric"] == metric) & t["product"].isin(SEVEN_PRODUCTS)], g])
        note = f" — {METRIC_NOTE[metric]}" if metric in METRIC_NOTE else ""
        lines += [f"## {block}: {metric} ({dec}){note}", ""]
        prods = list(dict.fromkeys(g["product"]))
        if block == SEVEN:
            prods = [p for p in SEVEN_PRODUCTS if p in prods]
        lines.append("| Fire | " + " | ".join(product_label(p) for p in prods) + " |")
        lines.append("|---" * (len(prods) + 1) + "|")
        for f in [f for f in fire_order if f in set(g["fire"])]:
            row = g[g["fire"] == f].set_index("product")
            cells = [cell(row.loc[p], metric_signed or "−" in p or "-" in p) if p in row.index else ""
                     for p in prods]
            lines.append(f"| {fire_label(f)} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--check", action="store_true", help="only re-check an existing results_long.csv")
    ap.add_argument("--baseline", type=Path, help="an earlier results_long.csv: every one of its rows must be "
                                                  "present in the new table, byte for byte (023)")
    args = ap.parse_args()
    long_path = args.out_dir / "results_long.csv"

    if not args.check:
        t = build()
        args.out_dir.mkdir(parents=True, exist_ok=True)
        t.to_csv(long_path, index=False)
        (args.out_dir / "results_wide.md").write_text(wide_md(t))
        print(f"wrote {long_path} ({len(t)} rows) and results_wide.md")

    t = pd.read_csv(long_path, keep_default_na=False, na_values=[""])
    t["note"] = t["note"].fillna("")
    t["source_key"] = t["source_key"].fillna("")
    t["source_cols"] = t["source_cols"].fillna("")
    errors = self_check(t)
    if args.baseline:
        old = pd.read_csv(args.baseline, dtype=str, keep_default_na=False)
        new = pd.read_csv(long_path, dtype=str, keep_default_na=False)
        missing = old.merge(new.drop_duplicates(), how="left", indicator=True)
        missing = missing[missing["_merge"] == "left_only"]
        if len(missing):
            errors.append(f"{len(missing)} of {len(old)} rows of {args.baseline} changed or missing, e.g. "
                          f"{missing.iloc[0][['block', 'fire', 'product', 'metric']].to_dict()}")
        else:
            print(f"baseline: all {len(old)} rows of {args.baseline} unchanged "
                  f"({int(old['fire'].str.startswith('median_').sum())} of them medians)")
    if errors:
        print(f"self-check FAILED ({len(errors)}):")
        for e in errors[:50]:
            print("  " + e)
        raise SystemExit(1)
    n_src = t["source"].str.startswith("results/").sum()
    print(f"self-check passed: {n_src} rows match their source cells; medians reproduce "
          "(block_cv, q2_summary, the plan's LOFO numbers); held-out fires only in their own block")


if __name__ == "__main__":
    main()
