"""
recovery_a480.py — Camp recovery teaser on the a480 grid (#102, decision 022; Experiment 3).

For every tile and year 2019–2024, how far the tile is from its 2018 state:
  alphaearth, tessera   cosine distance between the 2018 and year-t tile-mean embeddings
  ndvi                  NDVI loss = NDVI(2018) − NDVI(t), Landsat Jun–Sep median (006)
on one fixed tile set (all three products cover the tile in every year 2018–2024, labels pass 007).

Groups (022): inside_perimeter tiles by dnbr6_mode 1–4, and 013's clean controls with the
other-fire window [2018, 2024]. Tiles inside or touching the perimeter that lie on another
MTBS fire of 2018–2024 (North Complex 2020, Dixie 2021) are reburned and leave every group.

Per group and year: median, with a 95% spatial block bootstrap (009: 5.76 km blocks, 2,000
resamples, seed 29). One set of resampled blocks over the whole tile set, so every
difference is paired. Headline: burned − control per class, and the remaining share
gap(t) / gap(2019). Everything is computed on all tiles and without NLCD 2016 developed
tiles (share ≥ 0.25; export_a480.py --developed). Descriptive: no product is ranked.

Outputs (results/recovery_a480/):
  tiles.parquet   per tile: group, developed share, reburn flag, distance / NDVI loss per year
  counts.csv      tiles per group and tile set; tiles dropped for coverage and reburn
  curves.csv      group median + CI per tile set × product × group × year
  contrast.csv    burned − control and remaining share + CI; remaining share embedding − NDVI + words
  summary.md      plain-language readout with the confounds
  assets/poster/recovery_camp_fire.png

Usage (from the project root; needs data/processed/developed/camp_fire_a480.parquet):
  python src/data/export_a480.py --developed --fire camp_fire
  python src/analysis/recovery_a480.py
"""

import argparse
import logging
import os
import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import DATA_ROOT, DNBR6_CLASSES, EXPECTED_N_PIXELS, FIRE_YEAR_CONFIG, PROCESSED_DIR  # noqa: E402
from grid import load_grid  # noqa: E402

import block_cv  # noqa: E402
import severity_a480 as sev  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

FIRE = "camp_fire"
BASELINE = 2018
YEARS = list(range(2019, 2025))
OTHER_FIRE_WINDOW = (2018, 2024)       # 022: 004's other-fire rule over the whole window
EMBEDDINGS = ["alphaearth", "tessera"]
PRODUCTS = EMBEDDINGS + ["ndvi"]
CLASSES = [1, 2, 3, 4]                 # dnbr6_mode shown; 0 and 5 are too few
GROUPS = [f"class_{c}" for c in CLASSES] + ["control"]
DEVELOPED_MIN = 0.25                   # NLCD 2016 classes 21–24 share; 022
DEVELOPED_PATH = DATA_ROOT / "processed" / "developed" / f"{FIRE}_a480.parquet"
TILE_SETS = {"all": "All tiles", "no_developed": f"Without developed tiles (NLCD 2016 ≥ {DEVELOPED_MIN:.0%})"}
OUT_DIR = Path("results/recovery_a480")
FIGURE = Path("assets/poster/recovery_camp_fire.png")

LABELS = {"alphaearth": "AlphaEarth", "tessera": "TESSERA v1.1", "ndvi": "Landsat NDVI"}
UNITS = {"alphaearth": "cosine distance from 2018", "tessera": "cosine distance from 2018",
         "ndvi": "NDVI loss from 2018"}
GROUP_LABELS = {**{f"class_{c}": DNBR6_CLASSES[c] for c in CLASSES}, "control": "Unburned control"}

CONFOUNDS = [
    "Paradise rebuilding: developed tiles change after 2019 for reasons other than regrowth "
    "(debris removal, new houses). Shown with and without developed tiles (NLCD 2016 ≥ 25%).",
    "Salvage logging: no data. Removing dead trees after 2019 moves a tile away from 2018 "
    "and looks like no recovery.",
    "Cosine distance has no direction: it cannot tell further loss (delayed mortality, logging) "
    "from regrowth into a different state.",
    "No independent recovery target: the curves are described, not validated.",
]


# ---------------------------------------------------------------------------
# Per-tile table
# ---------------------------------------------------------------------------
def covered(product: str, years: list[int], tile_ids: np.ndarray) -> np.ndarray:
    """n_pixels ≥ 0.9 × expected in every year (001), grid order."""
    ok = np.ones(len(tile_ids), bool)
    for y in years:
        d = pd.read_parquet(PROCESSED_DIR / product / f"{FIRE}_{y}_a480.parquet", columns=["tile_id", "n_pixels"])
        if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
            raise ValueError(f"{product} {y}: tiles differ from the grid file")
        ok &= d["n_pixels"].to_numpy() >= 0.9 * EXPECTED_N_PIXELS[product]
    return ok


def ndvi_values(year: int, tile_ids: np.ndarray) -> np.ndarray:
    d = pd.read_parquet(PROCESSED_DIR / "ndvi" / f"{FIRE}_{year}_a480.parquet", columns=["tile_id", "ndvi"])
    if not np.array_equal(d["tile_id"].to_numpy(), tile_ids):
        raise ValueError(f"ndvi {year}: tiles differ from the grid file")
    return d["ndvi"].to_numpy(float)


def build_tiles() -> pd.DataFrame:
    """Every grid tile with group, flags and the per-year values (NaN where a product is missing)."""
    t = block_cv.tile_table(FIRE, *OTHER_FIRE_WINDOW)
    tile_ids = t["tile_id"].to_numpy()
    if not np.array_equal(tile_ids, load_grid(FIRE)["tile_id"].to_numpy()):
        raise ValueError("tile_table order differs from the grid file")

    years = [BASELINE] + YEARS
    t["covered"] = np.logical_and.reduce([covered(p, years, tile_ids) for p in PRODUCTS])
    t["reburn"] = t["other_fire"].to_numpy(bool) & (t["frac_in_perimeter"].to_numpy() > 0)

    dev = pd.read_parquet(DEVELOPED_PATH)
    if not np.array_equal(dev["tile_id"].to_numpy(), tile_ids) or (dev["n_pixels"] != 256).any():
        raise ValueError(f"{DEVELOPED_PATH}: tiles differ from the grid or a tile is not 256 NLCD pixels")
    t["developed_frac"] = dev["developed_frac"].to_numpy()
    t["developed"] = t["developed_frac"] >= DEVELOPED_MIN

    mode = t["dnbr6_mode"].to_numpy()
    inside = t["inside_perimeter"].to_numpy(bool) & t["label_ok"].to_numpy(bool) & ~t["reburn"].to_numpy()
    control = t["extent_y"].to_numpy() == 0
    group = np.full(len(t), "", dtype=object)
    for c in CLASSES:
        group[inside & (mode == c)] = f"class_{c}"
    group[control] = "control"
    t["group"] = group

    for y in YEARS:
        for p in EMBEDDINGS:
            t[f"{p}_{y}"], _ = sev.tile_cosine(p, FIRE, BASELINE, y, tile_ids)
    base = ndvi_values(BASELINE, tile_ids)
    for y in YEARS:
        t[f"ndvi_{y}"] = base - ndvi_values(y, tile_ids)
    return t


def counts(t: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for g in GROUPS:
        before = t["group"] == g
        for name, keep in (("all", t["covered"]), ("no_developed", t["covered"] & ~t["developed"])):
            rows.append({"group": g, "tile_set": name, "n": int((before & keep).sum()),
                         "dropped_coverage": int((before & ~t["covered"]).sum())})
    inside_lab = t["inside_perimeter"] & t["label_ok"]
    rows.append({"group": "reburned (inside, excluded)", "tile_set": "all",
                 "n": int((inside_lab & t["reburn"] & t["covered"]).sum()), "dropped_coverage": 0})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Block bootstrap of medians
# ---------------------------------------------------------------------------
def weighted_medians(v: np.ndarray, w: np.ndarray) -> np.ndarray:
    """
    Median of v over each resample's copies: w = (n_boot, n) copies per tile.
    Matches np.median of the explicit copies (mean of the two middle copies when the count is even).
    """
    order = np.argsort(v, kind="stable")
    vs, cum = v[order], np.cumsum(w[:, order], 1)
    n = cum[:, -1]
    lo_k, hi_k = np.floor((n + 1) / 2), np.floor(n / 2) + 1          # 1-based positions of the middle copies
    lo = (cum < lo_k[:, None]).sum(1)
    hi = (cum < hi_k[:, None]).sum(1)
    out = (vs[np.minimum(lo, len(v) - 1)] + vs[np.minimum(hi, len(v) - 1)]) / 2
    out[n == 0] = np.nan
    return out


def check_weighted_median(seed: int = 102) -> None:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=37)
    w = rng.integers(0, 4, size=(50, 37)).astype(float)
    got = weighted_medians(v, w)
    want = np.array([np.median(np.repeat(v, row.astype(int))) if row.sum() else np.nan for row in w])
    if not np.allclose(got, want, equal_nan=True):
        raise AssertionError("weighted_medians differs from np.median of explicit copies")


def medians(t: pd.DataFrame) -> dict:
    """{(tile_set, product, group, year): (point, samples or None, n_tiles)} on one block resampling per tile set."""
    out = {}
    for ts in TILE_SETS:
        keep = t["covered"].to_numpy() & (t["group"].to_numpy() != "")
        if ts == "no_developed":
            keep &= ~t["developed"].to_numpy()
        d = t[keep]
        blocks = sev.block_ids(d["ix"].to_numpy(), d["iy"].to_numpy())
        weights = sev.boot_weights(int(blocks.max()) + 1)               # seed 29, one set per tile set
        for g in GROUPS:
            m = (d["group"] == g).to_numpy()
            w = weights[:, blocks[m]]
            enough = len(np.unique(blocks[m])) >= sev.MIN_BLOCKS
            for p in PRODUCTS:
                for y in YEARS:
                    v = d.loc[m, f"{p}_{y}"].to_numpy(float)
                    if np.isnan(v).any():
                        raise ValueError(f"{ts} {g} {p} {y}: NaN on a covered tile")
                    out[(ts, p, g, y)] = (float(np.median(v)), weighted_medians(v, w) if enough else None, int(m.sum()))
    return out


def _ci(s: np.ndarray | None) -> tuple[float, float]:
    return sev.ci(s) if s is not None else (np.nan, np.nan)


def curves_table(med: dict) -> pd.DataFrame:
    rows = []
    for (ts, p, g, y), (pt, s, n) in med.items():
        lo, hi = _ci(s)
        rows.append({"tile_set": ts, "product": p, "group": g, "year": y, "median": pt, "lo": lo, "hi": hi, "n": n})
    return pd.DataFrame(rows)


def words(lo: float, hi: float) -> str:
    if np.isnan(lo):
        return "no CI"
    if lo > 0:
        return "stays further from 2018 than NDVI"
    if hi < 0:
        return "returns towards 2018 sooner than NDVI"
    return "not distinguishable from NDVI"


def contrast_table(med: dict) -> pd.DataFrame:
    rows = []
    for ts in TILE_SETS:
        for c in CLASSES:
            g = f"class_{c}"
            gap, share = {}, {}
            for p in PRODUCTS:
                for y in YEARS:
                    bp, bs, n = med[(ts, p, g, y)]
                    cp, cs, nc = med[(ts, p, "control", y)]
                    gs = bs - cs if bs is not None and cs is not None else None
                    gap[(p, y)] = (bp - cp, gs)
            for p in PRODUCTS:
                g19p, g19s = gap[(p, 2019)]
                ok19 = g19s is not None and _ci(g19s)[0] > 0
                for y in YEARS:
                    gp, gs = gap[(p, y)]
                    share[(p, y)] = ((gp / g19p, gs / g19s) if ok19 else (np.nan, None))
                    glo, ghi = _ci(gs)
                    slo, shi = _ci(share[(p, y)][1])
                    rows.append({"tile_set": ts, "class": c, "class_name": DNBR6_CLASSES[c], "product": p, "year": y,
                                 "n_class": med[(ts, p, g, y)][2], "n_control": med[(ts, p, "control", y)][2],
                                 "gap": gp, "gap_lo": glo, "gap_hi": ghi,
                                 "remaining": share[(p, y)][0], "remaining_lo": slo, "remaining_hi": shi,
                                 "minus_ndvi": np.nan, "minus_ndvi_lo": np.nan, "minus_ndvi_hi": np.nan, "words": ""})
            for p in EMBEDDINGS:
                for y in YEARS:
                    (ep, es), (npt, ns) = share[(p, y)], share[("ndvi", y)]
                    row = next(r for r in rows if (r["tile_set"], r["class"], r["product"], r["year"]) == (ts, c, p, y))
                    if es is None or ns is None:
                        row["words"] = "no ratio (2019 gap CI not above 0)"
                        continue
                    lo, hi = _ci(es - ns)
                    row.update({"minus_ndvi": ep - npt, "minus_ndvi_lo": lo, "minus_ndvi_hi": hi,
                                "words": words(lo, hi)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def _fmt(v: float, lo: float, hi: float, d: int = 3) -> str:
    if np.isnan(v):
        return "–"
    return f"{v:.{d}f}" + ("" if np.isnan(lo) else f" [{lo:.{d}f}, {hi:.{d}f}]")


def write_summary(t: pd.DataFrame, cnt: pd.DataFrame, cur: pd.DataFrame, con: pd.DataFrame, path: Path) -> None:
    L = ["# Camp recovery teaser (#102, decision 022)", "",
         "Distance from the 2018 state, 2019–2024: cosine distance for AlphaEarth and TESSERA v1.1, "
         "NDVI loss (NDVI 2018 − NDVI year, Landsat Jun–Sep median) for NDVI. Medians per group with 95% "
         "5.76 km block-bootstrap CIs. Descriptive: there is no independent recovery target, so no product "
         "is ranked.", "",
         "## Confounds (shown beside the figure)", ""]
    L += [f"- {c}" for c in CONFOUNDS] + [""]
    L += ["## Tiles", "", f"Other MTBS fires in the ring, {OTHER_FIRE_WINDOW[0]}–{OTHER_FIRE_WINDOW[1]}: "
          + (", ".join(t.attrs.get("other_fires", [])) or "none")
          + ". Inside tiles on them are reburned and excluded; ring tiles on them are not controls.", "",
          "| Group | All tiles | Without developed | Dropped for coverage |", "|---|---|---|---|"]
    for g in GROUPS:
        a = cnt[(cnt.group == g) & (cnt.tile_set == "all")].iloc[0]
        b = cnt[(cnt.group == g) & (cnt.tile_set == "no_developed")].iloc[0]
        L.append(f"| {GROUP_LABELS[g]} | {a.n:,} | {b.n:,} | {a.dropped_coverage:,} |")
    rb = cnt[cnt.group.str.startswith("reburned")].iloc[0]
    L += [f"| Reburned inside (excluded) | {rb.n:,} | | |", ""]

    for ts, title in TILE_SETS.items():
        L += [f"## Remaining share of the 2019 gap: {title.lower()}", "",
              "Burned − control in year t ÷ burned − control in 2019. 1 = as far from 2018 as in 2019, "
              "0 = no further from 2018 than the controls. Landsat NDVI first, as the reference.", ""]
        for c in CLASSES:
            L += [f"**{DNBR6_CLASSES[c]}**", "", "| Product | " + " | ".join(str(y) for y in YEARS) + " |",
                  "|---|" + "---|" * len(YEARS)]
            for p in ["ndvi"] + EMBEDDINGS:
                r = con[(con.tile_set == ts) & (con["class"] == c) & (con["product"] == p)].set_index("year")
                L.append(f"| {LABELS[p]} | " + " | ".join(_fmt(r.loc[y, 'remaining'], r.loc[y, 'remaining_lo'],
                                                                   r.loc[y, 'remaining_hi'], 2) for y in YEARS) + " |")
            for p in EMBEDDINGS:
                r = con[(con.tile_set == ts) & (con["class"] == c) & (con["product"] == p)].set_index("year")
                L.append(f"| {LABELS[p]} − NDVI | " + " | ".join(
                    _fmt(r.loc[y, 'minus_ndvi'], r.loc[y, 'minus_ndvi_lo'], r.loc[y, 'minus_ndvi_hi'], 2) for y in YEARS) + " |")
            L.append("")
            for p in EMBEDDINGS:
                r = con[(con.tile_set == ts) & (con["class"] == c) & (con["product"] == p) & (con.year == YEARS[-1])].iloc[0]
                L.append(f"- {LABELS[p]}, {YEARS[-1]}: {r.words}.")
            L.append("")

    L += ["## Burned − control gap (own units)", "",
          "| Tile set | Class | Product | " + " | ".join(str(y) for y in YEARS) + " |",
          "|---|---|---|" + "---|" * len(YEARS)]
    for ts in TILE_SETS:
        for c in CLASSES:
            for p in ["ndvi"] + EMBEDDINGS:
                r = con[(con.tile_set == ts) & (con["class"] == c) & (con["product"] == p)].set_index("year")
                L.append(f"| {ts} | {DNBR6_CLASSES[c]} | {LABELS[p]} | " + " | ".join(
                    _fmt(r.loc[y, 'gap'], r.loc[y, 'gap_lo'], r.loc[y, 'gap_hi']) for y in YEARS) + " |")
    L += ["", "## Control medians (drift every tile shares)", "",
          "| Product | " + " | ".join(str(y) for y in YEARS) + " |", "|---|" + "---|" * len(YEARS)]
    for p in ["ndvi"] + EMBEDDINGS:
        r = cur[(cur.tile_set == "all") & (cur["product"] == p) & (cur.group == "control")].set_index("year")
        L.append(f"| {LABELS[p]} | " + " | ".join(_fmt(r.loc[y, 'median'], r.loc[y, 'lo'], r.loc[y, 'hi']) for y in YEARS) + " |")
    L += ["", "## Check: raw curves, last year ÷ 2019 (no control subtraction)", "",
          "Cosine distances do not add: a tile's distance from 2018 is not fire change + drift, so "
          "burned − control is an approximation, worst in the years when controls drift most (AlphaEarth "
          "2021–2022). The raw group median in the last year ÷ its 2019 value avoids the subtraction. "
          "It is a fair check only where the controls are back near their 2019 level.", "",
          "| Class | " + " | ".join(LABELS[p] for p in ["ndvi"] + EMBEDDINGS) + " |", "|---|---|---|---|"]
    for c in CLASSES[1:]:
        cells = []
        for p in ["ndvi"] + EMBEDDINGS:
            r = cur[(cur.tile_set == "all") & (cur["product"] == p) & (cur.group == f"class_{c}")].set_index("year")
            cells.append(f"{r.loc[YEARS[-1], 'median'] / r.loc[YEARS[0], 'median']:.2f}")
        L.append(f"| {DNBR6_CLASSES[c]} | " + " | ".join(cells) + " |")

    # Year effect: the 2021 → 2022/2023 rise in remaining share, per class and product (all tiles)
    def rs(c: int, p: str) -> pd.Series:
        return con[(con.tile_set == "all") & (con["class"] == c) & (con["product"] == p)].set_index("year").remaining

    late = [2022, 2023]
    L += ["", "## Check: year effect in the curves, 2021 → 2022–2023", "",
          "Remaining share in 2021, its highest value in 2022–2023 and the rise between them (all tiles). "
          "A rise of the same shape in every class is a year effect, not severity-dependent change.", "",
          "| Class | " + " | ".join(LABELS[p] for p in ["ndvi"] + EMBEDDINGS) + " |", "|---|---|---|---|"]
    for c in CLASSES[1:]:
        L.append(f"| {DNBR6_CLASSES[c]} | " + " | ".join(
            f"{rs(c, p)[2021]:.2f} → {rs(c, p)[late].max():.2f} ({rs(c, p)[late].max() - rs(c, p)[2021]:+.2f})"
            for p in ["ndvi"] + EMBEDDINGS) + " |")
    ctl = {p: cur[(cur.tile_set == "all") & (cur["product"] == p) & (cur.group == "control")].set_index("year")["median"]
           for p in EMBEDDINGS}
    hi = con[(con.tile_set == "all") & (con["class"] == 4) & (con["product"] == "alphaearth") & (con.year == YEARS[-1])].iloc[0]
    rise = rs(4, "alphaearth")[late].max() - rs(4, "alphaearth")[2021]
    L += ["", f"AlphaEarth's burned − control curve rises in 2022–2023 in every class, in step with its controls' "
          f"drift peak (2021 {ctl['alphaearth'][2021]:.3f} → 2022 {ctl['alphaearth'][2022]:.3f}). TESSERA's "
          f"controls peak in 2022 too ({ctl['tessera'][2021]:.3f} → {ctl['tessera'][2022]:.3f}), but its burned − "
          "control curves keep falling, so the subtraction removes TESSERA's year effect and not all of "
          "AlphaEarth's: part of AlphaEarth's year-to-year path is a product year effect.",
          "",
          f"The High-severity gap over NDVI in {YEARS[-1]} (AlphaEarth − NDVI {hi.minus_ndvi:+.2f} "
          f"[{hi.minus_ndvi_lo:+.2f}, {hi.minus_ndvi_hi:+.2f}]) is above 0, but its lower bound is about the "
          f"size of that wiggle (High {rise:+.2f} from 2021). Read it as suggestive. An annual reference "
          "(RAP tree cover) would test the path as well as the end point."]
    L += ["", "## Next step", "",
          "An independent structure reference (RAP tree cover, Annual NLCD land-cover change) to judge where "
          "embeddings and NDVI disagree. AlphaEarth was trained with NLCD land cover among its targets (arXiv 2507.22291), so tree cover is the "
          "cleaner reference.", ""]
    path.write_text("\n".join(L))


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def end_labels(ax, ends: list[tuple[float, str, str]], x: float, gap: float = 0.055) -> None:
    """Direct labels at the curves' right ends, pushed apart by at least `gap` of the y range."""
    lo, hi = ax.get_ylim()
    step = gap * (hi - lo)
    ends = sorted(ends)
    ys = [e[0] for e in ends]
    for k in range(1, len(ys)):
        ys[k] = max(ys[k], ys[k - 1] + step)
    for (y0, text, colour), y in zip(ends, ys):
        ax.annotate(text, (x, y0), xytext=(x + 0.12, y), textcoords="data", fontsize=7.5, color=colour, va="center")


def figure(cur: pd.DataFrame, con: pd.DataFrame, cnt: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colours = {**sev.COLOURS, "ndvi": sev.INK_2}
    shades = {1: 0.35, 2: 0.55, 3: 0.78, 4: 1.0}          # one hue per product, light → dark with severity
    fig = plt.figure(figsize=(15, 8.6), facecolor=sev.SURFACE)
    gs = fig.add_gridspec(2, 4, width_ratios=[1, 1, 1, 0.95], hspace=0.42, wspace=0.28,
                          left=0.05, right=0.985, top=0.86, bottom=0.08)
    fig.suptitle("Camp Fire (Nov 2018): how far tiles stay from their 2018 state", x=0.05, ha="left",
                 fontsize=15, color=sev.INK, fontweight="bold")
    fig.text(0.05, 0.915, "Median per MTBS severity class (inside the perimeter) and unburned controls; "
             "95% spatial block-bootstrap bands. Descriptive: no recovery target exists to validate against.",
             fontsize=9.5, color=sev.INK_2)

    for i, p in enumerate(["ndvi"] + EMBEDDINGS):
        ax = fig.add_subplot(gs[0, i])
        sev._style(ax)
        ends = []
        for c in CLASSES:
            r = cur[(cur.tile_set == "all") & (cur["product"] == p) & (cur.group == f"class_{c}")].sort_values("year")
            col = sev._tint(colours[p], shades[c])
            ax.fill_between(r.year, r.lo, r.hi, color=col, alpha=0.18, linewidth=0)
            ax.plot(r.year, r["median"], color=col, linewidth=2, marker="o", markersize=4)
            ends.append((r["median"].iat[-1], DNBR6_CLASSES[c], sev.INK_2))
        r = cur[(cur.tile_set == "all") & (cur["product"] == p) & (cur.group == "control")].sort_values("year")
        ax.fill_between(r.year, r.lo, r.hi, color=sev.GRID_INK, alpha=0.6, linewidth=0)
        ax.plot(r.year, r["median"], color=sev.INK, linewidth=1.6, linestyle="--")
        ends.append((r["median"].iat[-1], "Control", sev.INK))
        ax.axhline(0, color=sev.INK_2, linewidth=0.8)
        end_labels(ax, ends, YEARS[-1])
        ax.set_xlim(YEARS[0] - 0.3, YEARS[-1] + 1.3)
        ax.set_xticks(YEARS)
        ax.set_title(LABELS[p], loc="left", fontsize=11, color=sev.INK, fontweight="bold")
        ax.set_ylabel(UNITS[p], fontsize=8.5, color=sev.INK_2)

    for i, c in enumerate([2, 3, 4]):
        ax = fig.add_subplot(gs[1, i])
        sev._style(ax)
        for p in ["ndvi"] + EMBEDDINGS:
            r = con[(con.tile_set == "all") & (con["class"] == c) & (con["product"] == p)].sort_values("year")
            ax.fill_between(r.year, r.remaining_lo, r.remaining_hi, color=colours[p], alpha=0.15, linewidth=0)
            ax.plot(r.year, r.remaining, color=colours[p], linewidth=2, marker="o", markersize=4,
                    markerfacecolor=sev.SURFACE if p == "ndvi" else colours[p], label=LABELS[p])
            rr = con[(con.tile_set == "no_developed") & (con["class"] == c) & (con["product"] == p)].sort_values("year")
            ax.plot(rr.year, rr.remaining, color=colours[p], linewidth=1, linestyle=":")
        ax.axhline(1, color=sev.INK_2, linewidth=0.8)
        ax.axhline(0, color=sev.INK_2, linewidth=0.8)
        ax.set_xticks(YEARS)
        n = cnt[(cnt.group == f"class_{c}") & (cnt.tile_set == "all")].n.iat[0]
        ax.set_title(f"{DNBR6_CLASSES[c]} severity (n = {n:,})", loc="left", fontsize=11, color=sev.INK,
                     fontweight="bold")
        ax.set_ylabel("share of the 2019 gap remaining\n(burned − control) ÷ 2019", fontsize=8.5, color=sev.INK_2)
        if c == 4:  # the empty lower-left corner of the High panel
            ax.legend(frameon=False, fontsize=8.5, loc="lower left", bbox_to_anchor=(0.0, 0.05))

    tx = fig.add_subplot(gs[:, 3])
    tx.axis("off")
    nc = cnt[(cnt.group == "control") & (cnt.tile_set == "all")].n.iat[0]
    rb = cnt[cnt.group.str.startswith("reburned")].n.iat[0]
    lines = ["How to read", "",
             "Top: distance from 2018 per year. Bottom: the burned − control gap as a share of its 2019 value; "
             "solid = all tiles, dotted = without developed tiles. 1 = no closer to 2018 than in 2019; "
             "0 = no further from 2018 than unburned ground.", "",
             "Controls drift too (AlphaEarth's peak in 2022), so read the gap, not the raw curve. In 2024 every "
             "product's controls are back at their 2019 level.", "",
             f"Controls: {nc:,} clean controls (≥ 480 m outside). {rb:,} reburned inside tiles "
             "(North Complex 2020) excluded.", "", "Confounds"]
    y = 0.98
    for line in lines:
        bold = line in ("How to read", "Confounds")
        for w in (textwrap.wrap(line, 44) or [""]):
            tx.text(0, y, w, fontsize=9 if not bold else 10.5, color=sev.INK if bold else sev.INK_2,
                    fontweight="bold" if bold else "normal", va="top", transform=tx.transAxes)
            y -= 0.032
    for cf in CONFOUNDS:
        first = True
        for w in textwrap.wrap(cf, 42):
            tx.text(0, y, ("• " if first else "  ") + w, fontsize=9, color=sev.INK_2, va="top", transform=tx.transAxes)
            first = False
            y -= 0.032
        y -= 0.01
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor=sev.SURFACE)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Camp recovery teaser on a480 (#102, decision 022).")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--figure", type=Path, default=FIGURE)
    args = parser.parse_args()
    check_weighted_median()

    t = build_tiles()
    cnt = counts(t)
    med = medians(t)
    cur = curves_table(med)
    con = contrast_table(med)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    keep = ["tile_id", "ix", "iy", "frac_in_perimeter", "inside_perimeter", "dist_to_perimeter_m", "dnbr6_mode",
            "dnbr_mean", "group", "covered", "reburn", "other_fire", "developed_frac", "developed"]
    t[keep + [f"{p}_{y}" for p in PRODUCTS for y in YEARS]].to_parquet(args.out_dir / "tiles.parquet", index=False)
    cnt.to_csv(args.out_dir / "counts.csv", index=False)
    cur.to_csv(args.out_dir / "curves.csv", index=False)
    con.to_csv(args.out_dir / "contrast.csv", index=False)
    write_summary(t, cnt, cur, con, args.out_dir / "summary.md")
    figure(cur, con, cnt, args.figure)
    logger.info(f"wrote {args.out_dir}/ and {args.figure}")


if __name__ == "__main__":
    main()
