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
    Medians over the five fires and over the four large fires (Marshall out), computed from the rows.

  Held-out block (HELD_OUT_FIRES; 014 rule 4: never in five-fire rows or medians):
    014  training-free severity r and extent AUC; trained on the five: R², r, AUC; Δr over
         Landsat ΔNDVI and S2 ΔNBR                      held_out/{severity_r,auc,trained,beyond_ndvi}.csv
    017  replication readout with its reading           held_out/readout.csv

Self-check (runs after every write, or alone with --check): every value, lo, hi, n and note is
re-read from its source cell; the medians match the medians the source scripts saved; the
plan's five-fire LOFO numbers reproduce to 3 decimals; no held-out fire is in the five-fire block.

Usage (from the project root, with the shared results/ in place):
  python src/analysis/results_table.py            # → results/poster_table/results_long.csv, results_wide.md
  python src/analysis/results_table.py --check    # re-check an existing results_long.csv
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
from constants import FIRES, HELD_OUT_FIRES  # noqa: E402

OUT_DIR = Path("results/poster_table")
FIVE, HELD = "five-fire", "held-out"
LARGE_FIRES = [f for f in FIRES if f != "marshall_fire"]   # 009 keeps Marshall out of averages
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
    fires = FIRES if spec.block == FIVE else HELD_OUT_FIRES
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
            "n": int(sum(r[c] for c in spec.n)) if spec.n else pd.NA,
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
    return out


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
        if n and int(sum(s[c] for c in n.split("+"))) != int(r["n"]):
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

def fire_label(key: str) -> str:
    if key in ("median_5_fires", "median_4_large"):
        return {"median_5_fires": "Median, 5 fires", "median_4_large": "Median, 4 large"}[key]
    return key.removesuffix("_fire").replace("_", " ").title()


PRODUCT_LABEL = {"alphaearth": "AlphaEarth", "tessera": "TESSERA v1.1", "clay": "Clay", "ndvi": "Landsat ΔNDVI",
                 "s2_dnbr": "S2 ΔNBR", "clay_event": "Clay event pair", "clay_event-clay": "event − summer"}


def product_label(p: str) -> str:
    return " − ".join(PRODUCT_LABEL.get(s, s) for s in p.split(" − "))


def cell(r: pd.Series, signed: bool) -> str:
    if pd.isna(r["value"]):
        return r["note"]
    fmt = "{:+.3f}" if signed else "{:.3f}"
    s = fmt.format(r["value"])
    if not pd.isna(r["lo"]):
        s += " [" + fmt.format(r["lo"]) + ", " + fmt.format(r["hi"]) + "]"
    if r["block"] == HELD and r["metric"].startswith("readout_"):
        s += f" {r['note'].split(' (expected')[0]}"
    return s


def wide_md(t: pd.DataFrame) -> str:
    lines = ["# Poster results table", "",
             "Written by `python src/analysis/results_table.py` from the result files under `results/`; "
             "every number is in `results_long.csv` with its source file and decision. "
             "95% spatial block-bootstrap CIs in brackets. Marshall: 4 blocks, no CI (009). "
             "Held-out fires are a separate block and never enter five-fire medians (014 rule 4).", ""]
    fire_order = list(FIRES) + ["median_5_fires", "median_4_large"] + list(HELD_OUT_FIRES)
    for (block, metric), g in t.groupby(["block", "metric"], sort=False):
        metric_signed = any(s in metric for s in ("minus", "_dr", "readout_"))
        dec = g["decision"].iloc[0]
        lines += [f"## {block}: {metric} ({dec})", ""]
        prods = list(dict.fromkeys(g["product"]))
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
