"""
clay_event_camp.py — event-timed vs summer Clay pair at Camp (#45, decision 016).

Scores the event-timed Clay pair (`clay_event`: 2018-11-06, two days before ignition →
2018-12-31, after containment) against the summer pair (`clay`, recipe A:
2018-07-24 → 2019-07-24) with the rules of decisions 009 (severity) and 013 (extent),
on one tile set: Camp's headline shared tiles that clay_event also covers. Distances
are never compared across the two pairs' embeddings; each pair is read against its
own unburned controls.

  severity   severity_a480.sensitivity_r: Pearson / Spearman r of cosine distance vs
             dnbr_mean and rdnbr_mean, inside_perimeter, 5.76 km block bootstrap,
             paired difference event − summer
  extent     extent_a480.sensitivity_auc: AUC burned vs control and low-severity
             burned vs control (013 test A), paired difference
  contrast   per pair, on 013's groups: median distance on controls (season-only
             change), on burned tiles, their difference, and the difference in units
             of the controls' robust spread (1.4826 × MAD)
  cloud      clear_frac of both event images; severity and extent again without
             tiles whose clear_frac < 0.9 in either event image (decision 016)

Outputs:
  results/clay_event/severity.csv, extent.csv, contrast.csv, cloud.csv, table.md,
  by_cover.csv (post hoc: r per pre-fire cover class, NDVI 2018 < 0.4 / 0.4–0.6 / > 0.6),
  coverage_loss.csv (inside tiles the clay_event filter removes, their dNBR, r without the filter)
  assets/poster/clay_event_camp_fire.png   MTBS dNBR | summer change | event change + table

Usage (from the project root; needs data/processed/clay_event/, see ingest_clay.py):
  python src/analysis/clay_event_camp.py
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import CLAY_EVENT_PRODUCT, FIRE_PERIMETERS_DIR, FIRE_YEAR_CONFIG, GRID_CRS, PROCESSED_DIR  # noqa: E402
from grid import load_grid  # noqa: E402

import extent_a480 as ext  # noqa: E402
import severity_a480 as sev  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

FIRE = "camp_fire"
BASE, EVENT = "clay", CLAY_EVENT_PRODUCT
DIFF = f"{EVENT}-{BASE}"
TARGETS = ["dnbr_mean", "rdnbr_mean"]
TESTS = (ext.HEADLINE_TEST, ext.HARD_TEST)
CLEAR_MIN = 0.9                     # decision 016: the cloud row drops tiles below this in either event image
MAD_SCALE = 1.4826                  # MAD → σ for a normal distribution
COVER_BINS = [-1, 0.4, 0.6, 1]      # post hoc cover classes from pre-fire summer NDVI (by_cover)
COVER_LABELS = ["grass/open", "mixed", "forest"]
OUT_DIR = Path("results/clay_event")
FIG_PATH = Path("assets/poster/clay_event_camp_fire.png")

# Light-mode poster tokens (dataviz reference palette): one blue ramp for both change maps
# (one shared scale), a separate one-hue orange ramp for the label.
INK, INK_2, SURFACE, MISSING = "#0b0b0b", "#52514e", "#fcfcfb", "#e4e3df"
BLUES = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
ORANGES = ["#fbe3d6", "#f6b896", "#f08c5c", "#eb6834", "#c24e1f", "#8a3412"]


# ---------------------------------------------------------------------------
# Per-tile table
# ---------------------------------------------------------------------------
def run_dates(product: str) -> list[str]:
    """Acquisition date of each image of the pair, from the tile tables' metadata."""
    pre, post = FIRE_YEAR_CONFIG[FIRE]["primary"]
    return [pq.read_schema(sev.product_path(product, FIRE, k)).metadata[b"dates"].decode()
            for k in sev.pair_keys(product, pre, post)]


def event_clear(tile_ids: np.ndarray) -> np.ndarray:
    """min(clear_frac) over the two event images per tile (grid order)."""
    pre, post = FIRE_YEAR_CONFIG[FIRE]["primary"]
    out = []
    for k in sev.pair_keys(EVENT, pre, post):
        d = pd.read_parquet(sev.product_path(EVENT, FIRE, k), columns=["tile_id", "clear_frac"])
        if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
            raise ValueError(f"{EVENT} {k}: tiles differ from the grid file")
        out.append(d["clear_frac"].to_numpy(float))
    return np.fmin(*out)


def load() -> pd.DataFrame:
    """#29's per-tile table rebuilt with clay_event, #28's extent groups, and the event clear fraction."""
    pre, post = FIRE_YEAR_CONFIG[FIRE]["primary"]
    if EVENT not in sev.available([EVENT], FIRE, pre, post):
        raise SystemExit(f"data/processed/{EVENT}/{FIRE}_{{pre,post}}_a480.parquet missing: run ingest_clay.py first")
    sev.build_tiles(FIRE)  # adds cos_clay_event to data/interim/severity_a480/camp_fire_primary.parquet
    df = ext.load_tiles(FIRE)
    df["event_clear_min"] = event_clear(df["tile_id"].to_numpy())
    return df


def scored(df: pd.DataFrame) -> np.ndarray:
    """The tile set of decision 016: headline shared tiles that clay_event also covers."""
    return ext.coverage(df, sev.headline_products(df) + [EVENT])


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def severity(df: pd.DataFrame, label: str) -> pd.DataFrame:
    r = sev.sensitivity_r({FIRE: df})
    r = r[(r["sensitivity"] == EVENT) & r["target"].isin(TARGETS)
          & (r["subset"] == sev.HEADLINE_SUBSET)].copy()
    r.insert(0, "tiles", label)
    return r


def extent(df: pd.DataFrame, label: str, keep: np.ndarray | None = None) -> pd.DataFrame:
    a = ext.sensitivity_auc({FIRE: df}, TESTS, keep=None if keep is None else {FIRE: keep})
    a = a[a["sensitivity"] == EVENT].copy()
    a.insert(0, "tiles", label)
    return a


def contrast(df: pd.DataFrame) -> pd.DataFrame:
    """Season-only change on controls vs change on burned tiles, per pair, on the scored tiles."""
    m = scored(df)
    g = df["group"].to_numpy()
    rows = []
    for p in (BASE, EVENT):
        cos = df[f"cos_{p}"].to_numpy(float)
        c, b = cos[m & (g == "control")], cos[m & (g == "burned")]
        mc = float(np.median(c))
        spread = MAD_SCALE * float(np.median(np.abs(c - mc)))
        rows.append({"product": p, "n_control": len(c), "n_burned": len(b), "control_median": mc,
                     "control_p90": float(np.percentile(c, 90)), "control_spread": spread,
                     "burned_median": float(np.median(b)), "difference": float(np.median(b)) - mc,
                     "separation": (float(np.median(b)) - mc) / spread})
    return pd.DataFrame(rows)


def standardised(df: pd.DataFrame, p: str) -> np.ndarray:
    """Cosine distance in units of the pair's controls: (cos − control median) / (1.4826 × MAD)."""
    m = scored(df) & (df["group"].to_numpy() == "control")
    c = df.loc[m, f"cos_{p}"].to_numpy(float)
    mc = np.median(c)
    return (df[f"cos_{p}"].to_numpy(float) - mc) / (MAD_SCALE * np.median(np.abs(c - mc)))


def coverage_loss(df: pd.DataFrame) -> dict:
    """
    What the clay_event coverage filter removes inside the perimeter: of the headline shared tiles
    with labels, the share clay_event does not cover (winter blue = 0 voids patches, see gotchas),
    their median dNBR vs the scored tiles', and the event pair's r vs dNBR without the filter.
    """
    from scipy import stats

    inside = df["inside_perimeter"].to_numpy(bool) & df["labels_ok"].to_numpy(bool)
    base = inside & ext.coverage(df, sev.headline_products(df))
    lost = base & ~df[f"ok_{EVENT}"].to_numpy(bool)
    kept = base & ~lost
    d = df[inside & df[f"cos_{EVENT}"].notna().to_numpy() & df[f"cos_{BASE}"].notna().to_numpy()]
    return {"n_shared_inside": int(base.sum()), "n_unscored": int(lost.sum()), "share_unscored": lost.sum() / base.sum(),
            "dnbr_median_unscored": float(df.loc[lost, "dnbr_mean"].median()),
            "dnbr_median_scored": float(df.loc[kept, "dnbr_mean"].median()),
            "n_no_filter": len(d), f"r_{EVENT}_no_filter": float(stats.pearsonr(d[f"cos_{EVENT}"], d["dnbr_mean"])[0]),
            f"r_{BASE}_no_filter": float(stats.pearsonr(d[f"cos_{BASE}"], d["dnbr_mean"])[0])}


def cover_class(df: pd.DataFrame) -> np.ndarray:
    """Pre-fire cover per tile (grid order) from summer 2018 Landsat NDVI: grass/open, mixed, forest (by_cover)."""
    pre, _ = FIRE_YEAR_CONFIG[FIRE]["primary"]
    nd = pd.read_parquet(PROCESSED_DIR / ext.REFERENCE / f"{FIRE}_{pre}_a480.parquet", columns=["tile_id", "ndvi"])
    if not np.array_equal(nd["tile_id"].to_numpy(), df["tile_id"].to_numpy()):
        raise ValueError("ndvi: tiles differ from the per-tile table")
    return pd.cut(nd["ndvi"], COVER_BINS, labels=COVER_LABELS).to_numpy()


def by_cover(df: pd.DataFrame) -> pd.DataFrame:
    """
    Post hoc (not in decision 016): severity r and control change per pre-fire cover class.
    Class = summer 2018 Landsat NDVI of the tile (the reference product's pre year): < 0.4
    grass and open, 0.4–0.6 mixed, > 0.6 forest. Explains the event pair: annual grass
    greens up after the late-November rains, a change that is not fire.
    """
    from scipy import stats

    cover = cover_class(df)
    m = scored(df)
    rows = []
    for c in COVER_LABELS:
        inside = m & (cover == c) & df["inside_perimeter"].to_numpy(bool) & df["dnbr_mean"].notna().to_numpy()
        ctrl = m & (cover == c) & (df["group"].to_numpy() == "control")
        d = df[inside]
        y = d["dnbr_mean"].to_numpy(float)
        x = {p: d[f"cos_{p}"].to_numpy(float) for p in (BASE, EVENT)}
        blocks, w = sev._boot_setup(d)
        boots = sev.boot_r(x, y, blocks, w, spearman=False) if w is not None else None
        row = {"cover": c, "n_inside": len(d), "n_blocks": int(blocks.max()) + 1 if len(blocks) else 0,
               "dnbr_median": float(np.median(y)), "n_control": int(ctrl.sum())}
        for p in (BASE, EVENT):
            row[f"r_{p}"] = float(stats.pearsonr(x[p], y)[0])
            row[f"r_{p}_lo"], row[f"r_{p}_hi"] = sev.ci(boots[p]) if boots else (np.nan, np.nan)
        row["r_diff"] = row[f"r_{EVENT}"] - row[f"r_{BASE}"]
        row["r_diff_lo"], row["r_diff_hi"] = sev.ci(boots[EVENT] - boots[BASE]) if boots else (np.nan, np.nan)
        for p in (BASE, EVENT):
            row[f"inside_median_{p}"] = float(np.median(x[p]))
            row[f"control_median_{p}"] = float(df.loc[ctrl, f"cos_{p}"].median())
        rows.append(row)
    return pd.DataFrame(rows)


def cloud(df: pd.DataFrame) -> pd.DataFrame:
    cl = df["event_clear_min"].to_numpy(float)
    m = scored(df)
    g = df["group"].to_numpy()
    rows = []
    for name, sel in (("scored", m), ("scored, inside perimeter", m & df["inside_perimeter"].to_numpy(bool)),
                      ("scored, burned", m & (g == "burned")), ("scored, control", m & (g == "control"))):
        v = cl[sel]
        rows.append({"tiles": name, "n": int(sel.sum()), "clear_min": float(np.nanmin(v)),
                     "clear_median": float(np.nanmedian(v)), "n_lt_1": int((v < 1).sum()),
                     f"n_lt_{CLEAR_MIN}": int((v < CLEAR_MIN).sum())})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Table and figure
# ---------------------------------------------------------------------------
def _ci(est: float, lo: float, hi: float, signed: bool = False) -> str:
    f = "{:+.3f}" if signed else "{:.3f}"
    return f"{f.format(est)} [{f.format(lo)}, {f.format(hi)}]" if np.isfinite(lo) else f.format(est)


def table_rows(sv: pd.DataFrame, ex: pd.DataFrame, ct: pd.DataFrame) -> list[list[str]]:
    """Metric | summer pair | event-timed pair | event − summer (95% block-bootstrap CI)."""
    rows = []
    s = sv[sv["tiles"] == "all"]
    for target, name in (("dnbr_mean", "Severity r vs dNBR"), ("rdnbr_mean", "Severity r vs RdNBR")):
        t = s[s["target"] == target].set_index("product")
        r = {p: (t.loc[p, "pearson_r"], t.loc[p, "pearson_lo"], t.loc[p, "pearson_hi"]) for p in (BASE, EVENT, DIFF)}
        rows.append([f"{name} (n = {int(t.loc[BASE, 'n'])})", _ci(*r[BASE]), _ci(*r[EVENT]),
                     _ci(*r[DIFF], signed=True)])
    e = ex[ex["tiles"] == "all"]
    for test, name in ((ext.HEADLINE_TEST, "Extent AUC, burned vs control"),
                       (ext.HARD_TEST, "Extent AUC, low-severity burned vs control")):
        t = e[e["test"] == test].set_index("product")
        a = {p: (t.loc[p, "auc"], t.loc[p, "auc_lo"], t.loc[p, "auc_hi"]) for p in (BASE, EVENT, DIFF)}
        rows.append([name, _ci(*a[BASE]), _ci(*a[EVENT]), _ci(*a[DIFF], signed=True)])
    c = ct.set_index("product")
    rows.append(["Median distance, controls (dates only)", f"{c.loc[BASE, 'control_median']:.3f}",
                 f"{c.loc[EVENT, 'control_median']:.3f}", ""])
    rows.append(["Median distance, burned tiles", f"{c.loc[BASE, 'burned_median']:.3f}",
                 f"{c.loc[EVENT, 'burned_median']:.3f}", ""])
    rows.append(["Burned − control, in control spreads", f"{c.loc[BASE, 'separation']:.1f}",
                 f"{c.loc[EVENT, 'separation']:.1f}", ""])
    return rows


def write_md(rows: list[list[str]], dates: dict[str, list[str]], path: Path) -> None:
    head = ["Metric", f"Summer pair ({' → '.join(dates[BASE])})", f"Event-timed pair ({' → '.join(dates[EVENT])})",
            "Event − summer [95% CI]"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    path.write_text("\n".join(lines) + "\n")


def figure(df: pd.DataFrame, rows: list[list[str]], dates: dict[str, list[str]], loss: dict, path: Path) -> None:
    import geopandas as gpd
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    grid = load_grid(FIRE)
    if not np.array_equal(grid["tile_id"].to_numpy(), df["tile_id"].to_numpy()):
        raise ValueError("tile order differs between the grid and the per-tile table")
    perim = gpd.read_file(FIRE_PERIMETERS_DIR / f"{FIRE}_perimeter.geojson").to_crs(GRID_CRS)
    m = scored(df)
    dnbr = np.where(m & df["labels_ok"].to_numpy(bool), df["dnbr_mean"].to_numpy(float), np.nan)
    z = {p: np.where(m, standardised(df, p), np.nan) for p in (BASE, EVENT)}
    zmax = float(np.nanpercentile(np.concatenate(list(z.values())), 99))
    blues = LinearSegmentedColormap.from_list("blues", BLUES)
    oranges = LinearSegmentedColormap.from_list("oranges", ORANGES)

    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "axes.labelcolor": INK_2,
                         "xtick.color": INK_2, "ytick.color": INK_2})
    fig = plt.figure(figsize=(13, 8.7), facecolor=SURFACE)
    gs = fig.add_gridspec(2, 3, height_ratios=[1, 0.42], hspace=0.02, wspace=0.04,
                          left=0.02, right=0.98, top=0.9, bottom=0.095)
    panels = [
        ("MTBS dNBR (the label)\nLandsat, Jul 2018 → Jul 2019", dnbr, oranges, np.nanpercentile(dnbr, 1),
         np.nanpercentile(dnbr, 99), "dNBR (tile mean)"),
        (f"Clay change, summer pair\n{dates[BASE][0]} → {dates[BASE][1]}", z[BASE], blues, 0, zmax,
         "cosine distance, in control spreads"),
        (f"Clay change, event-timed pair\n{dates[EVENT][0]} → {dates[EVENT][1]}", z[EVENT], blues, 0, zmax,
         "cosine distance, in control spreads"),
    ]
    for i, (title, v, cmap, lo, hi, cbar_label) in enumerate(panels):
        ax = fig.add_subplot(gs[0, i])
        ax.set_facecolor(SURFACE)
        g = grid.assign(v=v)
        g.plot(column="v", ax=ax, cmap=cmap, vmin=lo, vmax=hi, edgecolor="none",
               missing_kwds={"color": MISSING}, legend=True,
               legend_kwds={"orientation": "horizontal", "shrink": 0.7, "pad": 0.02, "label": cbar_label})
        perim.boundary.plot(ax=ax, color=INK, linewidth=0.7)
        ax.set_title(title, fontsize=11, loc="left", color=INK)
        ax.set_axis_off()
        cbar = ax.get_figure().axes[-1]
        cbar.tick_params(labelsize=8, colors=INK_2)
        cbar.xaxis.label.set_size(8)
        cbar.xaxis.label.set_color(INK_2)

    tax = fig.add_subplot(gs[1, :])
    tax.set_axis_off()
    head = ["", "Summer pair", "Event-timed pair", "Event − summer [95% CI]"]
    tbl = tax.table(cellText=rows, colLabels=head, loc="upper center", cellLoc="left", colLoc="left",
                    colWidths=[0.34, 0.2, 0.2, 0.26])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(9)
    tbl.scale(1, 1.35)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor(MISSING)
        cell.set_linewidth(0.6)
        cell.set_facecolor(SURFACE)
        cell.get_text().set_color(INK if r == 0 or c == 0 else INK_2)
        if r == 0:
            cell.get_text().set_fontweight("bold")
    fig.text(0.02, 0.965, "Camp Fire: what timing the Clay input buys", fontsize=14, fontweight="bold", color=INK)
    fig.text(0.02, 0.935,
             "Same tiles, same model; each pair scaled by its own unburned controls (0 = typical control change). "
             "Outline: MTBS perimeter; grey: not scored. Ignition 8 Nov, containment 25 Nov 2018.",
             fontsize=9, color=INK_2)
    fig.text(0.02, 0.014,
             "How to read (decision 016): the label is one-year severity (extended assessment). A lower r for the "
             "event-timed pair measures what delayed mortality and season add, not a failure of the pair.\n"
             f"Unscored: {loss['share_unscored']:.0%} of inside-perimeter tiles (winter blue = 0 voids patches), "
             f"mostly high severity (median dNBR {loss['dnbr_median_unscored']:.0f} vs {loss['dnbr_median_scored']:.0f}); "
             "the summer r is on the same reduced set. "
             f"Without this filter, event r = {loss[f'r_{EVENT}_no_filter']:.2f}.\n"
             "Post hoc: annual grass greens up after the late-Nov storms (largest event change is in barely burned "
             "grassland, SW). Low winter sun (zenith 65° vs 57°). 95% CIs: 5.76 km spatial block bootstrap. #45.",
             fontsize=8, color=INK_2)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Event-timed vs summer Clay pair at Camp (#45, decision 016).")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--figure", type=Path, default=FIG_PATH)
    parser.add_argument("--no-figure", action="store_true")
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    df = load()
    dates = {p: run_dates(p) for p in (BASE, EVENT)}
    clear = df["event_clear_min"].to_numpy(float) >= CLEAR_MIN
    df_clear = df.copy()
    df_clear[f"ok_{EVENT}"] = df_clear[f"ok_{EVENT}"].to_numpy(bool) & clear

    sv = pd.concat([severity(df, "all"), severity(df_clear, f"clear_frac >= {CLEAR_MIN}")], ignore_index=True)
    ex = pd.concat([extent(df, "all"), extent(df, f"clear_frac >= {CLEAR_MIN}", keep=clear)], ignore_index=True)
    ct = contrast(df)
    cl = cloud(df)
    bc = by_cover(df)
    loss = coverage_loss(df)
    rows = table_rows(sv, ex, ct)

    sv.to_csv(args.out_dir / "severity.csv", index=False)
    ex.to_csv(args.out_dir / "extent.csv", index=False)
    ct.to_csv(args.out_dir / "contrast.csv", index=False)
    cl.to_csv(args.out_dir / "cloud.csv", index=False)
    bc.to_csv(args.out_dir / "by_cover.csv", index=False)
    pd.DataFrame([loss]).to_csv(args.out_dir / "coverage_loss.csv", index=False)
    write_md(rows, dates, args.out_dir / "table.md")

    pd.set_option("display.width", 220)
    print(f"Dates: summer {dates[BASE]}, event {dates[EVENT]}")
    print("\nSeverity (inside perimeter):")
    print(sv.drop(columns=["fire", "subset"]).round(4).to_string(index=False))
    print("\nExtent:")
    print(ex.drop(columns="fire").round(4).to_string(index=False))
    print("\nContrast (scored tiles):")
    print(ct.round(4).to_string(index=False))
    print("\nEvent images, min clear_frac per tile:")
    print(cl.round(4).to_string(index=False))
    print("\nCoverage loss inside the perimeter (clay_event filter):")
    print(pd.Series(loss).round(3).to_string())
    print("\nPost hoc, by pre-fire cover (NDVI 2018), inside perimeter r vs dNBR:")
    print(bc.round(3).to_string(index=False))
    print("\n" + (args.out_dir / "table.md").read_text())
    if not args.no_figure:
        figure(df, rows, dates, loss, args.figure)
        logger.info(f"Wrote {args.figure}")
    logger.info(f"Wrote {args.out_dir}/")


if __name__ == "__main__":
    main()
