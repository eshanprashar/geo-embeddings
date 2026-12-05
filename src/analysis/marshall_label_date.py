"""
marshall_label_date.py — Marshall label-date ΔNDVI / ΔNBR as a reference row for the talk (#118).

MTBS mapped Marshall (Dec 2021, grass and shrub) with an *initial* assessment: two Sentinel-2A
scenes, 10 Mar 2019 and 14 Mar 2022 (tile 13TDE). Our primary ΔNDVI is a Landsat Jun–Sep median,
2020 → 2022 (decision 006). Does an index given the label's own dates see the burn?

Every score is computed on ONE tile set (the "full" set): 019's shared set (AlphaEarth, TESSERA,
Clay and Landsat NDVI cover the tile) ∩ label-date coverage ∩ s2a coverage. The issue's own set
(without s2a) is reported too. Rows, primary first (concepts' reporting convention):

  ndvi        Landsat Jun–Sep ΔNDVI, primary pair 2020 → 2022 (006): the reference
  s2a_ndvi    S2 ΔNDVI on Clay's recipe A July scenes, 2020 → 2022 (015)
  s2a_nbr     S2 ΔNBR, same scenes (015)
  label_ndvi  S2 ΔNDVI on MTBS's scenes, 10 Mar 2019 → 14 Mar 2022 (s2_label)
  label_nbr   S2 ΔNBR, same scenes. Near-circular: MTBS's dNBR and perimeter are this index on
              these scenes (at 30 m), so it is a ceiling, not a competitor.
  alphaearth, tessera, clay   cosine distance, primary pair

Index rows are losses (pre − post). Metrics, training-free only: extent AUC (013's headline
"burned" and harder test A "burned_low") and Pearson / Spearman r with dnbr_mean inside the
perimeter (009). Marshall has 8 blocks (< MIN_BLOCKS), so no CI (013's and 009's rule).
Also: the mechanism table (burned / control medians of each index on each date) and the
label-date coverage. A self-check reproduces 013's Marshall AUCs and #134's s2a AUCs first.

Talk only. Writes only results/marshall_label_date/; no headline, median or poster number.

Usage (from the project root):
    python src/analysis/marshall_label_date.py
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import EXPECTED_N_PIXELS, FIRE_YEAR_CONFIG, GRID_COVERAGE_MIN, PROCESSED_DIR, S2_LABEL_DATES  # noqa: E402

import extent_a480 as ext  # noqa: E402
import severity_a480 as sev  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

FIRE = "marshall_fire"
OUT_DIR = Path("results/marshall_label_date")
EMBEDDINGS = sev.HEADLINE_PRODUCTS                       # alphaearth, tessera, clay
LANDSAT = ext.REFERENCE                                  # "ndvi": Landsat Jun–Sep ΔNDVI (006)
S2_SCORES = {"s2a_ndvi": ("s2a", "ndvi"), "s2a_nbr": ("s2a", "nbr"),
             "label_ndvi": ("s2_label", "ndvi"), "label_nbr": ("s2_label", "nbr")}
ROWS = [LANDSAT, "s2a_ndvi", "s2a_nbr", "label_ndvi", "label_nbr", *EMBEDDINGS]
TESTS = (ext.HEADLINE_TEST, ext.HARD_TEST)

# Expected values for the self-check: 013's results/extent_a480/auc.csv (Marshall, burned, shared)
# and #134's results/extent_a480_s2a_{nbr,ndvi}/auc.csv (015's reduced set), read from disk.
CHECK_SOURCES = {"013": Path("results/extent_a480/auc.csv"),
                 "s2a_nbr": Path("results/extent_a480_s2a_nbr/auc.csv"),
                 "s2a_ndvi": Path("results/extent_a480_s2a_ndvi/auc.csv")}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def years_of(product: str) -> tuple[int, int]:
    if product == "s2_label":
        y = sorted(S2_LABEL_DATES[FIRE])
        return y[0], y[1]
    return tuple(FIRE_YEAR_CONFIG[FIRE]["primary"])


def s2_dates() -> dict[str, tuple[str, str]]:
    """Scene dates per S2 product: recipe A manifest (s2a) and S2_LABEL_DATES (s2_label)."""
    m = pd.read_csv(PROCESSED_DIR / "clay_inputs" / "manifest.csv")
    m = m[(m["fire"] == FIRE) & (m["recipe"] == "A")].set_index("year")["dates"]
    pre, post = years_of("s2a")
    lab = S2_LABEL_DATES[FIRE]
    return {"s2a": (m.loc[pre], m.loc[post]), "s2_label": tuple(lab[y] for y in years_of("s2_label"))}


def read_index(product: str, band: str, year: int, tile_ids: np.ndarray) -> pd.DataFrame:
    cols = ["tile_id", "n_pixels", band] + (["clear_frac"] if product in ("s2a", "s2_label") else [])
    d = pd.read_parquet(sev.product_path(product, FIRE, year), columns=cols)
    if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
        raise ValueError(f"{product} {FIRE} {year}: tiles differ from the grid file")
    return d


def index_loss(product: str, band: str, tile_ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """band(pre) − band(post) per tile, and both years ≥ 90% covered with a value (015's coverage rule)."""
    vals, ok = [], np.ones(len(tile_ids), bool)
    for year in years_of(product):
        d = read_index(product, band, year, tile_ids)
        vals.append(d[band].to_numpy(float))
        ok &= (d["n_pixels"].to_numpy() >= GRID_COVERAGE_MIN * EXPECTED_N_PIXELS[product]) & d[band].notna().to_numpy()
    return vals[0] - vals[1], ok


def build() -> pd.DataFrame:
    """013's per-tile table (labels, groups, Landsat ΔNDVI, embeddings), plus the four S2 losses. Writes nothing."""
    df = ext.add_groups(sev.build_tiles(FIRE, products=EMBEDDINGS, write=False), FIRE)
    tile_ids = df["tile_id"].to_numpy()
    for name, (product, band) in S2_SCORES.items():
        df[f"cos_{name}"], df[f"ok_{name}"] = index_loss(product, band, tile_ids)
    return df


def tile_sets(df: pd.DataFrame) -> dict[str, np.ndarray]:
    shared = ext.coverage(df, EMBEDDINGS + [LANDSAT])              # 019's shared set
    label = ext.coverage(df, ["label_ndvi", "label_nbr"])
    s2a = ext.coverage(df, ["s2a_ndvi", "s2a_nbr"])
    return {"full": shared & label & s2a, "issue": shared & label}


SET_ROWS = {"full": ROWS, "issue": [r for r in ROWS if not r.startswith("s2a")]}


# ---------------------------------------------------------------------------
# Metrics (no bootstrap: 8 blocks)
# ---------------------------------------------------------------------------
def n_blocks(d: pd.DataFrame) -> int:
    b = sev.block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
    return int(b.max()) + 1 if len(b) else 0


def auc_table(df: pd.DataFrame, sets: dict[str, np.ndarray]) -> pd.DataFrame:
    rows = []
    for set_name, cover in sets.items():
        for test in TESTS:
            pos, neg = ext.test_masks(df, test)
            m = (pos | neg) & cover
            y = pos[m].astype(int)
            enough = min(int(y.sum()), int((1 - y).sum())) >= ext.MIN_GROUP_N
            for p in SET_ROWS[set_name]:
                x = df.loc[m, f"cos_{p}"].to_numpy(float)
                rows.append({"tile_set": set_name, "test": test, "product": p,
                             "auc": roc_auc_score(y, x) if enough else np.nan,
                             "n_pos": int(y.sum()), "n_neg": int((1 - y).sum()), "n_blocks": n_blocks(df[m])})
    return pd.DataFrame(rows)


def severity_table(df: pd.DataFrame, sets: dict[str, np.ndarray]) -> pd.DataFrame:
    rows = []
    target, subset = sev.HEADLINE_TARGET, sev.HEADLINE_SUBSET
    base = sev.tile_mask(df, [], subset, target)
    for set_name, cover in sets.items():
        m = base & cover
        d = df[m]
        y = d[target].to_numpy(float)
        for p in SET_ROWS[set_name]:
            x = d[f"cos_{p}"].to_numpy(float)
            rows.append({"tile_set": set_name, "product": p, "subset": subset, "target": target,
                         "pearson_r": float(stats.pearsonr(x, y)[0]), "spearman_r": float(stats.spearmanr(x, y)[0]),
                         "n": int(m.sum()), "n_blocks": n_blocks(d)})
    return pd.DataFrame(rows)


def mechanism(df: pd.DataFrame, cover: np.ndarray, dates: dict) -> pd.DataFrame:
    """Median index value of burned (and low-severity burned) tiles vs clean controls on each date; drop = pre − post."""
    tile_ids = df["tile_id"].to_numpy()
    sources = [(LANDSAT, "ndvi", "Landsat NDVI, Jun–Sep median", years_of(LANDSAT), None),
               ("s2a", "ndvi", "S2 NDVI, Clay's July scenes", years_of("s2a"), dates["s2a"]),
               ("s2a", "nbr", "S2 NBR, Clay's July scenes", years_of("s2a"), dates["s2a"]),
               ("s2_label", "ndvi", "S2 NDVI, MTBS's March scenes", years_of("s2_label"), dates["s2_label"]),
               ("s2_label", "nbr", "S2 NBR, MTBS's March scenes", years_of("s2_label"), dates["s2_label"])]
    groups = {"burned": (df["group"].to_numpy() == "burned") & cover,
              "control": (df["group"].to_numpy() == "control") & cover}
    rows = []
    for product, band, label, years, when in sources:
        v = [read_index(product, band, y, tile_ids)[band].to_numpy(float) for y in years]
        row = {"index": label, "pre": when[0] if when else f"{years[0]} Jun–Sep",
               "post": when[1] if when else f"{years[1]} Jun–Sep"}
        for g, m in groups.items():
            row[f"n_{g}"] = int(m.sum())
            row[f"{g}_pre"], row[f"{g}_post"] = float(np.median(v[0][m])), float(np.median(v[1][m]))
            row[f"{g}_drop"] = row[f"{g}_pre"] - row[f"{g}_post"]
        row["gap"] = row["burned_drop"] - row["control_drop"]
        rows.append(row)
    return pd.DataFrame(rows)


def coverage_table(df: pd.DataFrame) -> pd.DataFrame:
    """Label-date scenes: tiles covered, clear share of pixels, clear_frac of burned / control tiles."""
    tile_ids = df["tile_id"].to_numpy()
    g = df["group"].to_numpy()
    rows = []
    for year in years_of("s2_label"):
        d = read_index("s2_label", "ndvi", year, tile_ids)
        n_px = d["n_pixels"].to_numpy()
        cf = d["clear_frac"].to_numpy(float)
        ok = n_px >= GRID_COVERAGE_MIN * EXPECTED_N_PIXELS["s2_label"]
        rows.append({"scene": S2_LABEL_DATES[FIRE][year], "year": year, "grid_tiles": len(d),
                     "tiles_covered_90pct": int(ok.sum()), "tiles_no_pixels": int((n_px == 0).sum()),
                     "clear_share_of_pixels": float(n_px.sum() / (len(d) * EXPECTED_N_PIXELS["s2_label"])),
                     "clear_frac_median": float(np.nanmedian(cf)), "clear_frac_min": float(np.nanmin(cf)),
                     "burned_clear_frac_min": float(np.nanmin(cf[g == "burned"])),
                     "control_clear_frac_min": float(np.nanmin(cf[g == "control"])),
                     "burned_covered": int((ok & (g == "burned")).sum()), "burned_total": int((g == "burned").sum()),
                     "control_covered": int((ok & (g == "control")).sum()),
                     "control_total": int((g == "control").sum())})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Self-check: 013's Marshall AUCs and #134's s2a AUCs on their own tile sets
# ---------------------------------------------------------------------------
def self_check(df: pd.DataFrame) -> pd.DataFrame:
    rows = []

    def expect(name: str, got: float, want: float) -> None:
        rows.append({"check": name, "got": got, "want": want, "ok": bool(np.isclose(got, want, rtol=0, atol=1e-9))})

    def auc_on(cover: np.ndarray, p: str, test: str = ext.HEADLINE_TEST) -> float:
        pos, neg = ext.test_masks(df, test)
        m = (pos | neg) & cover
        return roc_auc_score(pos[m].astype(int), df.loc[m, f"cos_{p}"].to_numpy(float))

    emb = ext.coverage(df, EMBEDDINGS)
    for name, path in CHECK_SOURCES.items():
        if not path.exists():
            raise SystemExit(f"self-check source missing: {path}")
        t = pd.read_csv(path)
        t = t[(t["fire"] == FIRE) & (t["tile_set"] == "shared")]
        for test in TESTS:
            w = t[t["test"] == test].set_index("product")["auc"]
            if name == "013":  # embeddings on 013's shared set; Landsat ΔNDVI on shared ∩ NDVI
                for p in EMBEDDINGS:
                    expect(f"013 {test} {p}", auc_on(emb, p, test), w[p])
                expect(f"013 {test} ndvi", auc_on(emb & ext.coverage(df, [LANDSAT]), LANDSAT, test), w[LANDSAT])
            else:              # #134: 015's reduced set (embeddings + Landsat NDVI + both s2a indices)
                red = ext.coverage(df, EMBEDDINGS + [LANDSAT, "s2a_ndvi", "s2a_nbr"])
                expect(f"#134 {test} {name}", auc_on(red, name, test), w[name])
    out = pd.DataFrame(rows)
    if not out["ok"].all():
        raise SystemExit(f"self-check failed:\n{out[~out['ok']].to_string()}")
    logger.info("Self-check passed: %d AUCs reproduce 013 and #134", len(out))
    return out


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def _f(v: float) -> str:
    return "–" if pd.isna(v) else f"{v:.3f}"


def _d(v: float) -> str:
    return "–" if pd.isna(v) else f"{v:+.3f}"


def _day(iso: str) -> str:
    return pd.Timestamp(iso).strftime("%-d %b %Y")


def table_md(auc: pd.DataFrame, sr: pd.DataFrame, mech: pd.DataFrame, cov: pd.DataFrame, dates: dict,
             n_sets: dict) -> str:
    pre, post = years_of(LANDSAT)
    (ap, aq), (lp, lq) = dates["s2a"], dates["s2_label"]
    label = {LANDSAT: f"Landsat ΔNDVI, Jun–Sep {pre} → {post} (primary, 006)",
             "s2a_ndvi": f"S2 ΔNDVI, Clay's scenes {_day(ap)} → {_day(aq)} (015)",
             "s2a_nbr": "S2 ΔNBR, same scenes (015)",
             "label_ndvi": f"**Label-date S2 ΔNDVI**, MTBS's scenes {_day(lp)} → {_day(lq)}",
             "label_nbr": "**Label-date S2 ΔNBR**, same scenes (ceiling: the label's own index)",
             "alphaearth": f"AlphaEarth, {pre} → {post}", "tessera": f"TESSERA v1.1, {pre} → {post}",
             "clay": f"Clay recipe A, {_day(ap)} → {_day(aq)}"}

    def get(t: pd.DataFrame, s: str, p: str, col: str, test: str | None = None) -> float:
        m = (t["tile_set"] == s) & (t["product"] == p)
        if test:
            m &= t["test"] == test
        return float(t.loc[m, col].iat[0])

    a = lambda p, test=ext.HEADLINE_TEST: get(auc, "full", p, "auc", test)  # noqa: E731
    h = auc[(auc["tile_set"] == "full") & (auc["test"] == ext.HEADLINE_TEST)].iloc[0]
    lo = auc[(auc["tile_set"] == "full") & (auc["test"] == ext.HARD_TEST)].iloc[0]
    s = sr[sr["tile_set"] == "full"].iloc[0]
    L = []
    L.append("# Marshall: label-date ΔNDVI and ΔNBR (#118, talk only)\n")
    L.append(f"MTBS mapped Marshall (ignition 30 Dec 2021, grass and shrub) with an **initial assessment** on two "
             f"Sentinel-2A scenes, {_day(lp)} and {_day(lq)} (tile 13TDE). Our reference ΔNDVI is the Landsat "
             f"Jun–Sep median of the primary pair, {pre} → {post} (006). This table asks whether an index given "
             f"the label's own dates also sees the burn. Training-free; no CI (Marshall has {int(h['n_blocks'])} "
             f"blocks, fewer than {sev.MIN_BLOCKS}: 009 / 013).\n")
    L.append(f"**One tile set for every row:** 019's shared set (AlphaEarth, TESSERA, Clay, Landsat NDVI) ∩ "
             f"label-date coverage ∩ s2a coverage, {n_sets['full']:,} tiles. Extent: {int(h['n_pos'])} burned vs "
             f"{int(h['n_neg'])} clean controls ({int(h['n_blocks'])} blocks). Test A (low-severity burned): "
             f"{int(lo['n_pos'])} vs {int(lo['n_neg'])}. Severity: {int(s['n'])} inside-perimeter tiles "
             f"({int(s['n_blocks'])} blocks). Index rows are losses (pre − post); embeddings are cosine distance.\n")
    same_a = np.allclose(auc.loc[(auc.tile_set == "full") & (auc.test == ext.HEADLINE_TEST), "auc"].to_numpy(),
                         auc.loc[(auc.tile_set == "full") & (auc.test == ext.HARD_TEST), "auc"].to_numpy())
    L.append("| Score | Extent AUC (burned) | Test A AUC | Severity r (Pearson) | Severity ρ (Spearman) |")
    L.append("|---|---|---|---|---|")
    for p in ROWS:
        L.append(f"| {label[p]} | {_f(a(p))} | {_f(a(p, ext.HARD_TEST))} | {_f(get(sr, 'full', p, 'pearson_r'))} | "
                 f"{_f(get(sr, 'full', p, 'spearman_r'))} |")
    if same_a:
        L.append(f"\nAt Marshall every burned tile's dnbr6 mode is Low, so test A has the same tiles as the "
                 f"headline test and the same AUC.")
    L.append(f"On 013's own tiles (75 burned vs 224–225 controls) the published values are Landsat ΔNDVI 0.584, "
             f"AlphaEarth 0.865, TESSERA 0.853, Clay 0.774 (reproduced by the self-check, `check.csv`); the "
             f"label-date and s2a coverage drop {75 - int(h['n_pos'])} burned tiles here.")

    L.append("\n## What moved (extent AUC, burned vs control)\n")
    L.append("| Contrast | Rows | Δ AUC |")
    L.append("|---|---|---|")
    L.append(f"| Image date, NDVI (same sensor, same index) | label-date ΔNDVI − July S2 ΔNDVI | "
             f"{_d(a('label_ndvi') - a('s2a_ndvi'))} |")
    L.append(f"| Image date, NBR | label-date ΔNBR − July S2 ΔNBR | {_d(a('label_nbr') - a('s2a_nbr'))} |")
    L.append(f"| Shortwave infrared, July scenes | July ΔNBR − July ΔNDVI | {_d(a('s2a_nbr') - a('s2a_ndvi'))} |")
    L.append(f"| Shortwave infrared, label dates | label-date ΔNBR − label-date ΔNDVI | "
             f"{_d(a('label_nbr') - a('label_ndvi'))} |")
    L.append(f"| Sensor and compositing (one July scene vs Jun–Sep median) | July S2 ΔNDVI − Landsat ΔNDVI | {_d(a('s2a_ndvi') - a(LANDSAT))} |")
    best = max(EMBEDDINGS, key=a)
    L.append(f"| Best embedding vs label-date ΔNDVI | {sev.LABELS[best]} − label-date ΔNDVI | "
             f"{_d(a(best) - a('label_ndvi'))} |")

    L.append("\n## Mechanism: median index value on each date (the extent test's tiles)\n")
    L.append("| Index | Pre → post | Burned pre → post (drop) | Control pre → post (drop) | Burned − control drop |")
    L.append("|---|---|---|---|---|")
    for _, r in mech.iterrows():
        when = f"{r['pre']} → {r['post']}"
        if "Jun–Sep" not in when:
            when = f"{_day(r['pre'])} → {_day(r['post'])}"
        L.append(f"| {r['index']} | {when} | {r['burned_pre']:.3f} → {r['burned_post']:.3f} ({r['burned_drop']:+.3f}) "
                 f"| {r['control_pre']:.3f} → {r['control_post']:.3f} ({r['control_drop']:+.3f}) | {r['gap']:+.3f} |")
    L.append(f"\nn = {int(mech['n_burned'].iat[0])} burned, {int(mech['n_control'].iat[0])} control tiles.")

    L.append("\n## Label-date scenes: coverage\n")
    L.append("| Scene | Tiles ≥ 90% clear pixels | Clear share of all pixels | Burned covered | Controls covered |")
    L.append("|---|---|---|---|---|")
    for _, r in cov.iterrows():
        L.append(f"| {_day(r['scene'])} | {r['tiles_covered_90pct']:,} / {r['grid_tiles']:,} | "
                 f"{r['clear_share_of_pixels']:.1%} | {r['burned_covered']} / {r['burned_total']} | "
                 f"{r['control_covered']} / {r['control_total']} |")
    L.append(f"\nThe issue's own tile set (shared ∩ label-date, without s2a): {n_sets['issue']:,} tiles "
             f"({'the same tiles' if n_sets['issue'] == n_sets['full'] else 'see metrics.csv, tile_set = issue'}).")

    L.append("\n## Caveats\n")
    L.append("- **Label-date ΔNBR is near-circular.** MTBS's Marshall dNBR, its classes and the perimeter come from "
             "this index on these two scenes (resampled to 30 m), so its AUC and r measure agreement with the label's "
             "own input. Read it as a ceiling, not as a competitor. Label-date ΔNDVI is a different index but the same "
             "scenes, so it is partly favoured too.")
    L.append(f"- The pre scene is March {lp[:4]}, almost three years before the fire, MTBS's choice; the embeddings "
             f"and Landsat use {pre}.")
    L.append("- Reference only, no expectation: the pre-registered index stays the Landsat Jun–Sep ΔNDVI (006). "
             "No number here enters a median, the poster or `results_table.py`.")
    return "\n".join(L) + "\n"


def main() -> None:
    df = build()
    checks = self_check(df)
    sets = tile_sets(df)
    n_sets = {k: int(v.sum()) for k, v in sets.items()}
    logger.info("tile sets: %s", n_sets)
    dates = s2_dates()
    auc = auc_table(df, sets)
    sr = severity_table(df, sets)
    mech = mechanism(df, sets["full"], dates)
    cov = coverage_table(df)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    metrics = auc.merge(sr.drop(columns=["n_blocks"]), on=["tile_set", "product"], how="left")
    metrics.insert(2, "row", metrics["product"].map({p: i for i, p in enumerate(ROWS)}))
    metrics.sort_values(["tile_set", "test", "row"]).to_csv(OUT_DIR / "metrics.csv", index=False)
    auc.to_csv(OUT_DIR / "auc.csv", index=False)
    sr.to_csv(OUT_DIR / "severity_r.csv", index=False)
    mech.to_csv(OUT_DIR / "mechanism.csv", index=False)
    cov.to_csv(OUT_DIR / "coverage.csv", index=False)
    checks.to_csv(OUT_DIR / "check.csv", index=False)
    (OUT_DIR / "table.md").write_text(table_md(auc, sr, mech, cov, dates, n_sets))
    (OUT_DIR / "run_log.json").write_text(json.dumps({
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "fire": FIRE,
        "tile_sets": n_sets, "scene_dates": dates, "checks_passed": len(checks)}, indent=2))
    logger.info("Wrote %s", OUT_DIR)
    print((OUT_DIR / "table.md").read_text())


if __name__ == "__main__":
    main()
