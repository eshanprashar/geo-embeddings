"""
clay_event_responders.py — Camp's event-timed Clay pair against responders' maps (#120, decision 020).

Decision 016 scored the event-timed pair (clay_event: 2018-11-06 → 2018-12-31) against MTBS's
extended assessment (Landsat, Jul 2018 → Jul 2019). This script scores the same two Clay pairs
(clay_event, and the summer pair clay recipe A) against three labels on one tile set:

  sbs   BAER soil burn severity, tile mean class (main row; Sentinel-2, post scene ≤ 21 Nov 2018)
  ravg  RAVG initial assessment, CBI-4 tile mean class (Landsat 8, 7 Dec 2017 → 10 Dec 2018)
  mtbs  MTBS extended assessment, dnbr_mean (decision 007)

Tile set (020): 016's scored tiles (Camp's headline shared tiles that clay_event covers),
inside the perimeter, with all three labels covered. Spearman ρ is the main measure, Pearson r
beside it, overall and per pre-fire cover class (016's NDVI classes). One set of resampled
5.76 km blocks per tile set serves every label and both pairs, so event − summer and
label − label differences are paired. Extent: AUC burned (per label) vs 013's clean controls.

Expectation (020), read with 017's words on Spearman ρ:
  (a) event pair  ρ(SBS) − ρ(MTBS)            above 0
  (b) summer pair ρ(MTBS) − ρ(SBS)            at least 0
  (c) event pair  ρ(SBS) on grass/open tiles  above 0

Outputs (results/clay_event_responders/):
  table.md, severity.csv, extent.csv, readout.csv, label_agreement.csv, counts.csv

Scoring is refused until decision 020 is Accepted. `--labels-only` (label vs label agreement
and tile counts, no distances) is allowed before.

Usage (from the project root; needs src/data/responders.py outputs):
  python src/analysis/clay_event_responders.py --labels-only
  python src/analysis/clay_event_responders.py
"""

import argparse
import logging
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import FIRE_YEAR_CONFIG, GRID_COVERAGE_MIN, RESPONDER_LABELS, RESPONDERS_DIR  # noqa: E402

import clay_event_camp as ce  # noqa: E402
import extent_a480 as ext  # noqa: E402
import severity_a480 as sev  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

FIRE = ce.FIRE
BASE, EVENT = ce.BASE, ce.EVENT
DIFF = "event-summer"
PAIR_NAME = {EVENT: "event", BASE: "summer", DIFF: "event − summer"}
LABELS = ["sbs", "ravg", "mtbs"]
LABEL_NAME = {"sbs": "BAER SBS", "ravg": "RAVG CBI-4", "mtbs": "MTBS dNBR"}
LABEL_Y = {"sbs": "sbs_class_mean", "ravg": "ravg_class_mean", "mtbs": "dnbr_mean"}
MTBS_DATES = "Landsat, 2018-07-19 → 2019-07-22"
BURNED_SHARE = 0.5                 # 020: burned = share of classes 2–4 >= 0.5 (MTBS: 013's burned_frac rule)
COVERS = ["all"] + ce.COVER_LABELS
METHODS = ["spearman", "pearson"]
MAIN = "spearman"
OUT_DIR = Path("results/clay_event_responders")
DECISION = Path(__file__).resolve().parents[2] / "docs" / "decisions" / "020-event-pair-vs-responder-maps.md"

# Expectation rows of decision 020: (id, pair, plus label, minus label or None, cover, expected direction)
EXPECTATION = [
    ("a", EVENT, "sbs", "mtbs", "all", "above"),
    ("b", BASE, "mtbs", "sbs", "all", "at_least"),
    ("c", EVENT, "sbs", None, "grass/open", "above"),
]


def decision_accepted() -> bool:
    m = re.search(r"\*\*Status:\*\*\s*([^\n·]+)", DECISION.read_text())
    return bool(m and m.group(1).strip().startswith("Accepted"))


# ---------------------------------------------------------------------------
# Per-tile table
# ---------------------------------------------------------------------------
def responder_labels(tile_ids: np.ndarray) -> pd.DataFrame:
    """SBS and RAVG tile columns (grid order): {label}_class_mean, _share_burned, _n, _ok."""
    out = {}
    for label in ("sbs", "ravg"):
        path = RESPONDERS_DIR / f"{FIRE}_{label}_a480.parquet"
        if not path.exists():
            raise SystemExit(f"{path} missing: run src/data/responders.py --download first")
        d = pd.read_parquet(path)
        if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
            raise ValueError(f"{label}: tiles differ from the per-tile table")
        out[f"{label}_class_mean"] = d["class_mean"].to_numpy(float)
        out[f"{label}_share_burned"] = d["share_burned"].to_numpy(float)
        out[f"{label}_share_mod_high"] = d["share_mod_high"].to_numpy(float)
        out[f"{label}_n"] = d["n_pixels"].to_numpy(int)
        out[f"{label}_ok"] = d["n_pixels"].to_numpy() >= GRID_COVERAGE_MIN * RESPONDER_LABELS[label]["expected"]
    return pd.DataFrame(out)


def load(with_distances: bool) -> pd.DataFrame:
    """
    Camp's per-tile table in memory (severity_a480.build_tiles(write=False): nothing shared is
    rewritten), with 013's groups, the event clear fraction, cover class and both responder labels.
    Without distances, the cos_ columns are dropped (the --labels-only path never sees them).
    """
    pre, post = FIRE_YEAR_CONFIG[FIRE]["primary"]
    df = sev.build_tiles(FIRE, (pre, post), write=False)
    df = ext.add_groups(df, FIRE)
    df["event_clear_min"] = ce.event_clear(df["tile_id"].to_numpy())
    df["cover"] = ce.cover_class(df)
    df = pd.concat([df, responder_labels(df["tile_id"].to_numpy())], axis=1)
    df["mtbs_ok"] = df["labels_ok"].to_numpy(bool) & df["dnbr_mean"].notna().to_numpy()
    df["scored_016"] = ce.scored(df)
    if not with_distances:
        df = df.drop(columns=[c for c in df.columns if c.startswith("cos_")])
    return df


def severity_set(df: pd.DataFrame) -> np.ndarray:
    """020's severity tile set: 016's scored tiles, inside the perimeter, all three labels covered."""
    return (df["scored_016"].to_numpy(bool) & df["inside_perimeter"].to_numpy(bool)
            & df["mtbs_ok"].to_numpy(bool) & df["sbs_ok"].to_numpy(bool) & df["ravg_ok"].to_numpy(bool))


def tile_sets(df: pd.DataFrame) -> dict[str, np.ndarray]:
    s = severity_set(df)
    return {"all": s, f"clear_frac >= {ce.CLEAR_MIN}": s & (df["event_clear_min"].to_numpy(float) >= ce.CLEAR_MIN)}


def counts(df: pd.DataFrame) -> pd.DataFrame:
    """How 016's inside tiles shrink to 020's severity set, per cover class."""
    inside016 = df["scored_016"].to_numpy(bool) & df["inside_perimeter"].to_numpy(bool) & df["mtbs_ok"].to_numpy(bool)
    steps = [("016 scored, inside, MTBS ok", inside016),
             ("+ SBS covered", inside016 & df["sbs_ok"].to_numpy(bool)),
             ("+ RAVG covered (020 severity set)", severity_set(df)),
             (f"+ event clear_frac >= {ce.CLEAR_MIN}", tile_sets(df)[f"clear_frac >= {ce.CLEAR_MIN}"])]
    rows = []
    for name, m in steps:
        row = {"tiles": name, "all": int(m.sum())}
        row.update({c: int((m & (df["cover"].to_numpy() == c)).sum()) for c in ce.COVER_LABELS})
        rows.append(row)
    return pd.DataFrame(rows)


def label_agreement(df: pd.DataFrame) -> pd.DataFrame:
    """Spearman ρ between the labels on 020's severity set (no distances), overall and per cover."""
    from scipy import stats

    s = severity_set(df)
    rows = []
    for cover in COVERS:
        m = s if cover == "all" else s & (df["cover"].to_numpy() == cover)
        d = df[m]
        row = {"cover": cover, "n": int(m.sum())}
        for i, a in enumerate(LABELS):
            for b in LABELS[i + 1:]:
                row[f"rho_{a}_{b}"] = float(stats.spearmanr(d[LABEL_Y[a]], d[LABEL_Y[b]])[0])
        for lab in LABELS:
            row[f"median_{lab}"] = float(d[LABEL_Y[lab]].median())
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Severity: one bootstrap per tile set × cover, shared by every label, pair and method
# ---------------------------------------------------------------------------
def severity(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    from scipy import stats

    rows, boots_all = [], {}
    for tiles, mask in tile_sets(df).items():
        for cover in COVERS:
            m = mask if cover == "all" else mask & (df["cover"].to_numpy() == cover)
            d = df[m]
            x = {p: d[f"cos_{p}"].to_numpy(float) for p in (BASE, EVENT)}
            blocks, w = sev._boot_setup(d)
            n_blocks = int(blocks.max()) + 1 if len(blocks) else 0
            enough = len(d) >= ext.MIN_GROUP_N
            for method in METHODS:
                f = stats.spearmanr if method == "spearman" else stats.pearsonr
                for label in LABELS:
                    y = d[LABEL_Y[label]].to_numpy(float)
                    est = {p: float(f(x[p], y)[0]) if enough else np.nan for p in x}
                    est[DIFF] = est[EVENT] - est[BASE]
                    b = sev.boot_r(x, y, blocks, w, spearman=method == "spearman") if (w is not None and enough) else None
                    if b is not None:
                        b[DIFF] = b[EVENT] - b[BASE]
                        boots_all[(tiles, cover, method, label)] = b
                    for p in (EVENT, BASE, DIFF):
                        lo, hi = sev.ci(b[p]) if b is not None else (np.nan, np.nan)
                        rows.append({"tiles": tiles, "cover": cover, "method": method, "label": label,
                                     "pair": PAIR_NAME[p], "r": est[p], "lo": lo, "hi": hi,
                                     "n": len(d), "n_blocks": n_blocks})
    return pd.DataFrame(rows), boots_all


def reading(lo: float, hi: float, expected: str) -> str:
    """017's words from a 95% CI."""
    if not np.isfinite(lo):
        return "no CI"
    if expected == "above":
        return "agrees" if lo > 0 else "disagrees" if hi < 0 else "not shown"
    if expected == "at_least":
        return "disagrees" if hi < 0 else "agrees"
    raise ValueError(expected)


def readout(sv: pd.DataFrame, boots: dict) -> pd.DataFrame:
    rows = []
    for tiles in tile_sets_names(sv):
        for method in METHODS:
            for rid, pair, plus, minus, cover, expected in EXPECTATION:
                key = (tiles, cover, method)
                pick = lambda lab: sv[(sv["tiles"] == tiles) & (sv["cover"] == cover) & (sv["method"] == method)  # noqa: E731
                                      & (sv["label"] == lab) & (sv["pair"] == PAIR_NAME[pair])].iloc[0]
                est = pick(plus)["r"] - (pick(minus)["r"] if minus else 0.0)
                b = boots.get((*key, plus))
                if b is not None and minus:
                    samples = b[pair] - boots[(*key, minus)][pair]
                else:
                    samples = b[pair] if b is not None else None
                lo, hi = sev.ci(samples) if samples is not None else (np.nan, np.nan)
                what = f"{PAIR_NAME[pair]} pair: ρ({LABEL_NAME[plus]})" + (f" − ρ({LABEL_NAME[minus]})" if minus else "")
                rows.append({"tiles": tiles, "method": method, "row": rid, "comparison": what, "cover": cover,
                             "expected": {"above": "above 0", "at_least": "at least 0"}[expected],
                             "estimate": est, "lo": lo, "hi": hi, "n": int(pick(plus)["n"]),
                             "reading": reading(lo, hi, expected),
                             "read": tiles == "all" and method == MAIN})
    return pd.DataFrame(rows)


def tile_sets_names(sv: pd.DataFrame) -> list[str]:
    return list(dict.fromkeys(sv["tiles"]))


# ---------------------------------------------------------------------------
# Extent: burned per label vs 013's clean controls, on 016's scored tiles
# ---------------------------------------------------------------------------
def extent(df: pd.DataFrame) -> pd.DataFrame:
    from sklearn.metrics import roc_auc_score

    scored = df["scored_016"].to_numpy(bool)
    control = df["group"].to_numpy() == "control"
    rows = []
    for tiles, keep in (("all", np.ones(len(df), bool)),
                        (f"clear_frac >= {ce.CLEAR_MIN}", df["event_clear_min"].to_numpy(float) >= ce.CLEAR_MIN)):
        for label in LABELS:
            if label == "mtbs":
                pos = df["group"].to_numpy() == "burned"
            else:
                pos = (df[f"{label}_ok"].to_numpy(bool) & (df[f"{label}_share_burned"].to_numpy(float) >= BURNED_SHARE)
                       & ~control)
            m = scored & keep & (pos | control)
            d = df[m]
            y = pos[m].astype(int)
            n_pos, n_neg = int(y.sum()), int((1 - y).sum())
            blocks = sev.block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
            n_blocks = int(blocks.max()) + 1 if len(blocks) else 0
            enough = min(n_pos, n_neg) >= ext.MIN_GROUP_N
            x = {p: d[f"cos_{p}"].to_numpy(float) for p in (BASE, EVENT)}
            est = {p: roc_auc_score(y, v) if enough else np.nan for p, v in x.items()}
            est[DIFF] = est[EVENT] - est[BASE]
            b = (ext.boot_auc(x, y, blocks, sev.boot_weights(n_blocks))
                 if enough and n_blocks >= sev.MIN_BLOCKS else None)
            if b is not None:
                b[DIFF] = b[EVENT] - b[BASE]
            for p in (EVENT, BASE, DIFF):
                lo, hi = sev.ci(b[p]) if b is not None else (np.nan, np.nan)
                rows.append({"tiles": tiles, "label": label, "pair": PAIR_NAME[p], "auc": est[p], "lo": lo, "hi": hi,
                             "n_burned": n_pos, "n_control": n_neg, "n_blocks": n_blocks})
    return pd.DataFrame(rows)


def self_check(df: pd.DataFrame) -> None:
    """016's Pearson r vs dnbr_mean on its own tiles must be reproduced by this table (results/clay_event/severity.csv)."""
    from scipy import stats

    m = df["scored_016"].to_numpy(bool) & df["inside_perimeter"].to_numpy(bool) & df["labels_ok"].to_numpy(bool)
    d = df[m]
    ref = pd.read_csv(ce.OUT_DIR / "severity.csv")
    ref = ref[(ref["tiles"] == "all") & (ref["target"] == "dnbr_mean")].set_index("product")
    for p in (BASE, EVENT):
        r = float(stats.pearsonr(d[f"cos_{p}"], d["dnbr_mean"])[0])
        if len(d) != int(ref.loc[p, "n"]) or abs(r - ref.loc[p, "pearson_r"]) > 1e-6:
            raise AssertionError(f"{p}: n {len(d)} r {r:.6f} vs 016's n {int(ref.loc[p, 'n'])} r {ref.loc[p, 'pearson_r']:.6f}")
        logger.info(f"Self-check: {p} r vs dnbr_mean on 016's tiles = {r:.4f} (n = {len(d)}), matches 016")


# ---------------------------------------------------------------------------
# Table
# ---------------------------------------------------------------------------
def _ci(est: float, lo: float, hi: float, signed: bool = False) -> str:
    f = "{:+.3f}" if signed else "{:.3f}"
    return f"{f.format(est)} [{f.format(lo)}, {f.format(hi)}]" if np.isfinite(lo) else f.format(est)


def label_dates() -> dict[str, str]:
    return {"sbs": RESPONDER_LABELS["sbs"]["dates"][FIRE], "ravg": RESPONDER_LABELS["ravg"]["dates"][FIRE],
            "mtbs": MTBS_DATES}


def severity_md(sv: pd.DataFrame, tiles: str, method: str, covers: list[str]) -> list[str]:
    head = ["Label (scene dates)", "Cover", "n", "Event pair", "Summer pair", "Event − summer"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    dates = label_dates()
    for label in LABELS:
        for cover in covers:
            t = sv[(sv["tiles"] == tiles) & (sv["method"] == method) & (sv["label"] == label)
                   & (sv["cover"] == cover)].set_index("pair")
            e, s, dd = (t.loc[PAIR_NAME[p]] for p in (EVENT, BASE, DIFF))
            lines.append(f"| {LABEL_NAME[label]} ({dates[label]}) | {cover} | {int(e['n'])} ({int(e['n_blocks'])} blocks) | "
                         f"{_ci(e['r'], e['lo'], e['hi'])} | {_ci(s['r'], s['lo'], s['hi'])} | "
                         f"{_ci(dd['r'], dd['lo'], dd['hi'], signed=True)} |")
    return lines


def write_md(sv: pd.DataFrame, ex: pd.DataFrame, ro: pd.DataFrame, la: pd.DataFrame, ct: pd.DataFrame,
             dates: dict[str, list[str]], path: Path) -> None:
    clear = f"clear_frac >= {ce.CLEAR_MIN}"
    L = ["# Camp: event-timed Clay pair vs responders' maps (decision 020, #120)", "",
         f"Event pair {' → '.join(dates[EVENT])}; summer pair {' → '.join(dates[BASE])}. "
         "Tiles: 016's scored tiles inside the perimeter with SBS, RAVG and MTBS all covered. "
         "95% CIs: 5.76 km spatial block bootstrap, 2,000 resamples, seed 29, one set of resampled blocks per "
         "tile set shared by every label and pair (differences are paired). Talk only; 016's numbers are unchanged.", "",
         "## Readout (decision 020, Spearman ρ, all tiles; 017's words)", "",
         "| Row | Comparison | Cover | n | Expected | Estimate [95% CI] | Reading |", "|---|---|---|---|---|---|---|"]
    for _, r in ro[ro["read"]].iterrows():
        L.append(f"| ({r['row']}) | {r['comparison']} | {r['cover']} | {r['n']} | {r['expected']} | "
                 f"{_ci(r['estimate'], r['lo'], r['hi'], signed=True)} | **{r['reading']}** |")
    other = ro[~ro["read"]]
    L += ["", "Same rows, reported and not read:", "",
          "| Tiles | Measure | Row | Estimate [95% CI] | Reading |", "|---|---|---|---|---|"]
    for _, r in other.iterrows():
        L.append(f"| {r['tiles']} | {r['method']} | ({r['row']}) | {_ci(r['estimate'], r['lo'], r['hi'], signed=True)} | "
                 f"{r['reading']} |")
    L += ["", "## Severity, Spearman ρ of cosine distance with each label (main)", ""]
    L += severity_md(sv, "all", "spearman", COVERS)
    L += ["", "## Severity, Pearson r (reported)", ""]
    L += severity_md(sv, "all", "pearson", COVERS)
    L += ["", f"## Severity, Spearman ρ without tiles whose event {clear.replace('>=', '<').replace(' < ', ' below ')} (reported)", ""]
    L += severity_md(sv, clear, "spearman", ["all"])
    L += ["", "## Extent AUC, burned (per label) vs 013's clean controls, 016's scored tiles", "",
          "Burned: SBS / RAVG share of classes 2–4 ≥ 0.5; MTBS 013's `burned_frac >= 0.5`.", "",
          "| Label | Tiles | n burned / control | Event pair | Summer pair | Event − summer |", "|---|---|---|---|---|---|"]
    for (tiles, label), t in ex.groupby(["tiles", "label"], sort=False):
        t = t.set_index("pair")
        e, s, dd = (t.loc[PAIR_NAME[p]] for p in (EVENT, BASE, DIFF))
        L.append(f"| {LABEL_NAME[label]} | {tiles} | {int(e['n_burned'])} / {int(e['n_control'])} | "
                 f"{_ci(e['auc'], e['lo'], e['hi'])} | {_ci(s['auc'], s['lo'], s['hi'])} | "
                 f"{_ci(dd['auc'], dd['lo'], dd['hi'], signed=True)} |")
    L += ["", "## Labels against each other (Spearman ρ, same tiles, no distances)", "",
          "| Cover | n | SBS–RAVG | SBS–MTBS | RAVG–MTBS | median SBS class | median RAVG class | median MTBS dNBR |",
          "|---|---|---|---|---|---|---|---|"]
    for _, r in la.iterrows():
        L.append(f"| {r['cover']} | {r['n']} | {r['rho_sbs_ravg']:.3f} | {r['rho_sbs_mtbs']:.3f} | {r['rho_ravg_mtbs']:.3f} | "
                 f"{r['median_sbs']:.2f} | {r['median_ravg']:.2f} | {r['median_mtbs']:.0f} |")
    L += ["", "## Tiles", "", "| Step | All | " + " | ".join(ce.COVER_LABELS) + " |",
          "|---|---|" + "---|" * len(ce.COVER_LABELS)]
    for _, r in ct.iterrows():
        L.append(f"| {r['tiles']} | {r['all']} | " + " | ".join(str(r[c]) for c in ce.COVER_LABELS) + " |")
    L += ["", "Cover: summer 2018 Landsat NDVI < 0.4 grass/open, 0.4–0.6 mixed, > 0.6 forest (016's post hoc classes). "
          "SBS is a soil burn severity map: a BAER team may class burned grass as low whatever the surface change "
          "(020, Consequences)."]
    path.write_text("\n".join(L) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Camp event-timed Clay pair vs responders' maps (#120, decision 020).")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--labels-only", action="store_true",
                        help="label agreement and tile counts only (no distances); allowed before `accept 020`")
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 220)

    if args.labels_only:
        df = load(with_distances=False)
        ct, la = counts(df), label_agreement(df)
        ct.to_csv(args.out_dir / "counts.csv", index=False)
        la.to_csv(args.out_dir / "label_agreement.csv", index=False)
        print(ct.to_string(index=False))
        print()
        print(la.round(3).to_string(index=False))
        logger.info(f"Wrote {args.out_dir}/counts.csv, label_agreement.csv")
        return
    if not decision_accepted():
        raise SystemExit(f"{DECISION.name} is not Accepted: scoring waits for `accept 020` (use --labels-only).")

    df = load(with_distances=True)
    self_check(df)
    dates = {p: ce.run_dates(p) for p in (BASE, EVENT)}
    ct, la = counts(df), label_agreement(df)
    sv, boots = severity(df)
    ro = readout(sv, boots)
    ex = extent(df)

    ct.to_csv(args.out_dir / "counts.csv", index=False)
    la.to_csv(args.out_dir / "label_agreement.csv", index=False)
    sv.to_csv(args.out_dir / "severity.csv", index=False)
    ro.to_csv(args.out_dir / "readout.csv", index=False)
    ex.to_csv(args.out_dir / "extent.csv", index=False)
    write_md(sv, ex, ro, la, ct, dates, args.out_dir / "table.md")
    print((args.out_dir / "table.md").read_text())
    logger.info(f"Wrote {args.out_dir}/")


if __name__ == "__main__":
    main()
