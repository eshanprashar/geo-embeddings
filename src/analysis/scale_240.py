"""
scale_240.py — does the product ranking change between 480 m and 240 m tiles? (#104, decision 018)

Tier 1 of decision 018 (docs/decisions/018-scale-240-comparison.md), training-free:
  - Per level L ∈ {480, 240}: cosine distance per product (severity_a480.build_tiles) and
    the extent groups (extent_a480.add_groups), each with that level's files, flags,
    labels and coverage rules (severity_a480.use_level / block_cv.use_level).
  - Comparison set: at 480 m, 009's shared set (labels pass; AlphaEarth, TESSERA and Clay
    covered). At 240 m, the children of those tiles that pass 240 m labels and coverage.
    Each test then takes its own subset at each level (inside_perimeter; burned / control /
    test A groups). ΔNDVI rows: that set ∩ NDVI covered, with AlphaEarth on the same tiles.
  - Blocks: the same 5.76 km squares at both levels (12 tiles at 480 m, 24 at 240 m), and
    ONE set of 2,000 block resamples (seed 29) per fire and test, used for every statistic at
    both levels. So D_L(p) = metric(p) − metric(alphaearth) and the readout
    C(p) = D_240(p) − D_480(p) get paired intervals.
  - Reading (017's rule, expected C > 0): agrees (CI > 0), not shown (CI spans 0),
    disagrees (CI < 0); fewer than 10 blocks at either level: sign only, "no CI".

Outputs (results/scale_240/, gitignored):
  counts.csv     tiles per fire × level × set × test (also with --counts-only)
  levels.csv     r / AUC per fire × test × level × product, with CI (reported, not read)
  readout.csv    D_480, D_240 and C per fire × test × product, CIs, reading
  own_set.csv    the same D_L point estimates on each level's own shared set (check, not read)
  headline.md    the tables above for the poster and 018's Results
  figures/scale_240.png

Metrics are refused until decision 018 is Accepted; --counts-only (coverage, no feature vs label) is not.

Usage (from the project root):
  python src/analysis/scale_240.py --counts-only     # coverage at both levels; allowed before `accept 018`
  python src/analysis/scale_240.py                   # Tier 1 readout (after `accept 018`)
  python src/analysis/scale_240.py --tier2 --models alphaearth tessera ndvi ndvi+alphaearth ndvi+tessera
  python src/analysis/scale_240.py --tier2 --models clay ndvi+clay     # Tier 2 parts; then CIs:
  python src/analysis/scale_240.py --tier2-assemble                    # → tier2_levels.csv, tier2_diffs.csv, tier2_headline.md
"""

import argparse
import logging
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import FIRE_YEAR_CONFIG, FIRES, GRID_TILE_SIZE_M  # noqa: E402
from grid import block_tiles as level_block_tiles, load_grid, parent_index  # noqa: E402
import block_cv as bcv  # noqa: E402
import extent_a480 as ext  # noqa: E402
import severity_a480 as sev  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

FINE = 240
LEVELS = (GRID_TILE_SIZE_M, FINE)
PRODUCTS = ["alphaearth", "tessera", "clay"]
REFERENCE = ext.REFERENCE                     # "ndvi": NDVI loss, a reference row
BASE = "alphaearth"
TESTS = {"severity": "severity r", "burned": "burned vs control AUC", "burned_low": "test A AUC"}
READ_ROWS = {("severity", "tessera"), ("severity", "clay"), ("burned", "tessera"), ("burned", "clay")}
LARGE_FIRES = [f for f in FIRES if f != "marshall_fire"]
OUT_DIR = Path("results/scale_240")
DECISION = Path(__file__).resolve().parents[2] / "docs" / "decisions" / "018-scale-240-comparison.md"


def decision_accepted() -> bool:
    m = re.search(r"\*\*Status:\*\*\s*([^\n·]+)", DECISION.read_text())
    return bool(m and m.group(1).strip().startswith("Accepted"))


# ---------------------------------------------------------------------------
# Tiles per level
# ---------------------------------------------------------------------------
def use(level: int) -> None:
    sev.use_level(level)
    bcv.use_level(level)


def level_tiles(fire_key: str, level: int) -> pd.DataFrame:
    """severity_a480's per-tile table + extent groups at one level (nothing written to data/interim)."""
    use(level)
    try:
        df = sev.build_tiles(fire_key, products=PRODUCTS, write=False)
        ext.add_groups(df, fire_key)
    finally:
        use(GRID_TILE_SIZE_M)
    df["labels_pass"] = df["labels_ok"].to_numpy(bool)
    df["covered"] = ext.coverage(df, PRODUCTS)
    df["shared"] = df["labels_pass"] & df["covered"]
    return df


def comparison_sets(t480: pd.DataFrame, t240: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(480 m set, 240 m set): 009's shared set, and its children that pass at 240 m (decision 018)."""
    s480 = t480["shared"].to_numpy(bool)
    keep = set(t480.loc[s480, "tile_id"])
    px, py = parent_index(t240["ix"].to_numpy(), t240["iy"].to_numpy(), FINE, GRID_TILE_SIZE_M)
    parent = np.array([f"a{GRID_TILE_SIZE_M}_{a}_{b}" for a, b in zip(px, py)])
    s240 = np.isin(parent, list(keep)) & t240["shared"].to_numpy(bool)
    return s480, s240


def test_subset(df: pd.DataFrame, base: np.ndarray, test: str) -> tuple[np.ndarray, np.ndarray]:
    """(mask, y): severity → inside_perimeter tiles with dnbr_mean; extent tests → positives (1) vs controls (0)."""
    if test == "severity":
        m = base & df["inside_perimeter"].to_numpy(bool) & df[sev.HEADLINE_TARGET].notna().to_numpy()
        return m, df[sev.HEADLINE_TARGET].to_numpy(float)[m]
    pos, neg = ext.test_masks(df, test)
    m = base & (pos | neg)
    return m, pos[m].astype(int)


# ---------------------------------------------------------------------------
# One fire and test: both levels on one set of block resamples
# ---------------------------------------------------------------------------
def block_keys(d: pd.DataFrame, level: int) -> np.ndarray:
    """5.76 km block of each tile, as one integer key comparable across levels (grid.block_tiles)."""
    b = level_block_tiles(level)
    return np.floor_divide(d["ix"].to_numpy(), b) * 1_000_003 + np.floor_divide(d["iy"].to_numpy(), b)


def score(test: str, x: np.ndarray, y: np.ndarray) -> float:
    if test == "severity":
        return float(stats.pearsonr(x, y)[0])
    return float(roc_auc_score(y, x)) if min(int(y.sum()), int((1 - y).sum())) >= ext.MIN_GROUP_N else np.nan


def paired(fire_key: str, test: str, frames: dict[int, pd.DataFrame], masks: dict[int, np.ndarray],
           products: list[str]) -> tuple[list[dict], dict]:
    """Point estimates and bootstrap draws per level × product on shared resamples of the union of blocks."""
    data = {}
    for L in LEVELS:
        m, y = test_subset(frames[L], masks[L], test)
        d = frames[L][m]
        data[L] = (d, y, block_keys(d, L))
    keys = np.unique(np.concatenate([data[L][2] for L in LEVELS]))
    n_blocks = {L: len(np.unique(data[L][2])) for L in LEVELS}
    with_ci = min(n_blocks.values()) >= sev.MIN_BLOCKS
    W = sev.boot_weights(len(keys)) if with_ci else None
    rows, draws = [], {}
    for L in LEVELS:
        d, y, k = data[L]
        x = {p: d[f"cos_{p}"].to_numpy(float) for p in products}
        est = {p: score(test, v, y) for p, v in x.items()}
        if with_ci:
            blocks = np.searchsorted(keys, k)
            if test == "severity":
                boots = sev.boot_r(x, y, blocks, W, spearman=False)
            elif min(int(y.sum()), int((1 - y).sum())) >= ext.MIN_GROUP_N:
                boots = ext.boot_auc(x, y, blocks, W)
            else:
                boots = None
        else:
            boots = None
        for p in products:
            lo, hi = sev.ci(boots[p]) if boots else (np.nan, np.nan)
            rows.append({"fire": fire_key, "test": test, "level": L, "product": p, "value": est[p],
                         "lo": lo, "hi": hi, "n": len(y), "n_pos": int(y.sum()) if test != "severity" else None,
                         "n_blocks": n_blocks[L]})
            draws[(L, p)] = (est[p], boots[p] if boots else None)
    return rows, draws


def reading(lo: float, hi: float, est: float) -> str:
    if np.isnan(lo):
        return f"no CI ({'+' if est > 0 else '−' if est < 0 else '0'})"
    return "agrees" if lo > 0 else "disagrees" if hi < 0 else "not shown"


def readout_rows(fire_key: str, test: str, draws: dict, others: list[str], set_name: str) -> list[dict]:
    rows = []
    for p in others:
        e = {L: draws[(L, p)][0] - draws[(L, BASE)][0] for L in LEVELS}
        has = all(draws[(L, q)][1] is not None for L in LEVELS for q in (p, BASE))
        b = {L: draws[(L, p)][1] - draws[(L, BASE)][1] for L in LEVELS} if has else None
        c = e[FINE] - e[GRID_TILE_SIZE_M]
        ci = {L: sev.ci(b[L]) if has else (np.nan, np.nan) for L in LEVELS}
        c_lo, c_hi = sev.ci(b[FINE] - b[GRID_TILE_SIZE_M]) if has else (np.nan, np.nan)
        rows.append({
            "fire": fire_key, "test": test, "product": p, "set": set_name,
            "kind": "read" if (test, p) in READ_ROWS else "secondary",
            "d480": e[GRID_TILE_SIZE_M], "d480_lo": ci[GRID_TILE_SIZE_M][0], "d480_hi": ci[GRID_TILE_SIZE_M][1],
            "d240": e[FINE], "d240_lo": ci[FINE][0], "d240_hi": ci[FINE][1],
            "change": c, "change_lo": c_lo, "change_hi": c_hi, "expected": "above 0",
            "reading": reading(c_lo, c_hi, c),
        })
    return rows


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------
def counts(fire_key: str, frames: dict[int, pd.DataFrame], sets: dict[int, np.ndarray]) -> list[dict]:
    rows = []
    for L in LEVELS:
        df = frames[L]
        for name, base in (("comparison", sets[L]), ("comparison+ndvi", sets[L] & df[f"ok_{REFERENCE}"].to_numpy(bool)),
                           ("own shared", df["shared"].to_numpy(bool)), ("labels only", df["labels_pass"].to_numpy(bool))):
            row = {"fire": fire_key, "level": L, "set": name, "tiles": int(base.sum()), "grid_tiles": len(df),
                   **{f"covered_{p}": int((df["labels_pass"] & df[f"ok_{p}"]).sum()) for p in PRODUCTS + [REFERENCE]}}
            for test in TESTS:
                m, y = test_subset(df, base, test)
                row[f"n_{test}"] = int(m.sum())
                if test != "severity":
                    row[f"n_pos_{test}"] = int(y.sum())
                row[f"blocks_{test}"] = len(np.unique(block_keys(df[m], L)))
            rows.append(row)
    return rows


def run(fires: list[str], out_dir: Path, counts_only: bool, ref_dir: Path = Path("results")) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    count_rows, level_rows, read_rows, own_rows = [], [], [], []
    for fire_key in fires:
        frames = {L: level_tiles(fire_key, L) for L in LEVELS}
        s480, s240 = comparison_sets(frames[GRID_TILE_SIZE_M], frames[FINE])
        sets = {GRID_TILE_SIZE_M: s480, FINE: s240}
        count_rows += counts(fire_key, frames, sets)
        logger.info(f"[{fire_key}] comparison set: {int(s480.sum()):,} tiles at 480 m, {int(s240.sum()):,} at 240 m")
        if counts_only:
            continue
        ndvi_sets = {L: sets[L] & frames[L][f"ok_{REFERENCE}"].to_numpy(bool) for L in LEVELS}
        own = {L: frames[L]["shared"].to_numpy(bool) for L in LEVELS}
        for test in TESTS:
            rows, draws = paired(fire_key, test, frames, sets, PRODUCTS)
            level_rows += [{**r, "set": "comparison"} for r in rows]
            read_rows += readout_rows(fire_key, test, draws, ["tessera", "clay"], "comparison")
            rows, draws = paired(fire_key, test, frames, ndvi_sets, [BASE, REFERENCE])
            level_rows += [{**r, "set": "comparison+ndvi"} for r in rows]
            read_rows += readout_rows(fire_key, test, draws, [REFERENCE], "comparison+ndvi")
            for L in LEVELS:  # own-set check: point estimates only
                m, y = test_subset(frames[L], own[L], test)
                d = frames[L][m]
                base = score(test, d[f"cos_{BASE}"].to_numpy(float), y)
                for p in ["tessera", "clay"]:
                    own_rows.append({"fire": fire_key, "test": test, "level": L, "product": p, "n": int(m.sum()),
                                     "d": score(test, d[f"cos_{p}"].to_numpy(float), y) - base})
        logger.info(f"[{fire_key}] done")
    pd.DataFrame(count_rows).to_csv(out_dir / "counts.csv", index=False)
    if counts_only:
        print(pd.DataFrame(count_rows)[["fire", "level", "set", "tiles", "n_severity", "n_burned", "n_pos_burned",
                                        "n_burned_low", "n_pos_burned_low", "blocks_severity",
                                        "blocks_burned"]].to_string(index=False))
        return
    levels, readout = pd.DataFrame(level_rows), pd.DataFrame(read_rows)
    levels.to_csv(out_dir / "levels.csv", index=False)
    readout.to_csv(out_dir / "readout.csv", index=False)
    pd.DataFrame(own_rows).to_csv(out_dir / "own_set.csv", index=False)
    (out_dir / "headline.md").write_text(headline_md(levels, readout))
    fig_readout(readout, out_dir / "readout.png")
    chk = check_480(levels, ref_dir)
    chk.to_csv(out_dir / "check_480.csv", index=False)
    bad = chk[(chk["abs_diff"] > 1e-12) | (chk["n"] != chk["n_ref"])]
    logger.info(f"Wrote {out_dir}. 480 m check against {ref_dir}: {len(chk) - len(bad)}/{len(chk)} rows identical")
    if len(bad):
        logger.error("480 m side differs from the 480 m outputs (decision 018: a bug, blocks the readout):\n%s",
                     bad.to_string(index=False))


def check_480(levels: pd.DataFrame, ref_dir: Path) -> pd.DataFrame:
    """The 480 m point estimates must equal the 480 m analysis outputs (009 severity_r.csv, 013 auc.csv; decision 018)."""
    rows = []
    sev_ref = pd.read_csv(ref_dir / "severity_a480" / "severity_r.csv")
    sev_ref = sev_ref[(sev_ref["subset"] == "inside_perimeter") & (sev_ref["target"] == sev.HEADLINE_TARGET)
                      & (sev_ref["tile_set"] == "shared")]
    auc_ref = pd.read_csv(ref_dir / "extent_a480" / "auc.csv")
    auc_ref = auc_ref[auc_ref["tile_set"] == "shared"].drop_duplicates(["fire", "test", "product"])
    mine = levels[(levels["level"] == GRID_TILE_SIZE_M)
                  & ((levels["set"] == "comparison") | (levels["product"] == REFERENCE))]
    for _, x in mine.iterrows():
        if x["test"] == "severity":
            if x["product"] == REFERENCE:
                continue  # 009 has no NDVI-loss row (011's Q1 reports it)
            ref = sev_ref[(sev_ref["fire"] == x["fire"]) & (sev_ref["product"] == x["product"])]
            want, n_want = (ref["pearson_r"].iat[0], ref["n"].iat[0]) if len(ref) else (np.nan, None)
        else:
            ref = auc_ref[(auc_ref["fire"] == x["fire"]) & (auc_ref["test"] == x["test"]) & (auc_ref["product"] == x["product"])]
            want, n_want = (ref["auc"].iat[0], ref["n_pos"].iat[0] + ref["n_neg"].iat[0]) if len(ref) else (np.nan, None)
        rows.append({"fire": x["fire"], "test": x["test"], "product": x["product"], "value": x["value"], "ref": want,
                     "n": x["n"], "n_ref": n_want, "abs_diff": abs(x["value"] - want)})
    return pd.DataFrame(rows)


def headline_md(levels: pd.DataFrame, readout: pd.DataFrame) -> str:
    f3 = lambda v: "" if pd.isna(v) else f"{v:+.3f}"
    lines = ["# 240 m vs 480 m (decision 018)", "",
             "C = (product − AlphaEarth at 240 m) − (product − AlphaEarth at 480 m); expected above 0. "
             "Reading from the paired 95% block-bootstrap CI (017's rule).", ""]
    for kind in ("read", "secondary"):
        r = readout[readout["kind"] == kind]
        lines += [f"## {'Readout' if kind == 'read' else 'Secondary rows'}", "",
                  "| Fire | Test | Product | 480 m: p − AE | 240 m: p − AE | Change C | Reading |", "|---|---|---|---|---|---|---|"]
        for _, x in r.iterrows():
            ci = lambda a, b: "" if pd.isna(a) else f" [{a:+.3f}, {b:+.3f}]"
            lines.append(f"| {FIRE_YEAR_CONFIG[x['fire']]['label']} | {TESTS[x['test']]} | {x['product']} "
                         f"| {f3(x['d480'])}{ci(x['d480_lo'], x['d480_hi'])} | {f3(x['d240'])}{ci(x['d240_lo'], x['d240_hi'])} "
                         f"| {f3(x['change'])}{ci(x['change_lo'], x['change_hi'])} | {x['reading']} |")
        lines.append("")
    lines += ["## Per level (reported, not read)", "", "| Fire | Test | Level | Product | Value [95% CI] | n | Blocks |",
              "|---|---|---|---|---|---|---|"]
    for _, x in levels[levels["set"] == "comparison"].iterrows():
        ci = "" if pd.isna(x["lo"]) else f" [{x['lo']:.3f}, {x['hi']:.3f}]"
        lines.append(f"| {FIRE_YEAR_CONFIG[x['fire']]['label']} | {TESTS[x['test']]} | {x['level']} m | {x['product']} "
                     f"| {x['value']:.3f}{ci} | {x['n']:,} | {x['n_blocks']} |")
    return "\n".join(lines) + "\n"


def fig_readout(readout: pd.DataFrame, path: Path) -> None:
    """The read rows: product − AlphaEarth at 480 m (hollow) and 240 m (filled) with 95% CIs, per fire,
    and the reading of the change C beside each fire. Colour follows the product (severity_a480's slots);
    the level is carried by fill, and every panel names its product and test."""
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import MaxNLocator

    sg = lambda v: f"{v:+.3f}".replace("-", "−")

    r = readout[(readout["kind"] == "read") & (readout["set"] == "comparison")]
    fires = [f for f in FIRES if f in set(r["fire"])]
    tests, prods = ["severity", "burned"], ["tessera", "clay"]
    fig, axes = plt.subplots(2, 2, figsize=(9.6, 1.1 + 0.62 * len(fires) * 2), facecolor=sev.SURFACE,
                             gridspec_kw={"hspace": 0.45, "wspace": 0.62})
    y = np.arange(len(fires))[::-1].astype(float)
    for i, test in enumerate(tests):
        for j, p in enumerate(prods):
            ax, col = axes[i, j], sev.COLOURS[p]
            sev._style(ax)
            ax.grid(axis="y", visible=False)
            ax.axvline(0, color=sev.INK_2, linewidth=0.8, zorder=1)
            for yi, f in zip(y, fires):
                x = r[(r["fire"] == f) & (r["test"] == test) & (r["product"] == p)]
                if not len(x):
                    continue
                x = x.iloc[0]
                for L, dy, face in ((GRID_TILE_SIZE_M, 0.16, sev.SURFACE), (FINE, -0.16, col)):
                    v, lo, hi = x[f"d{L}"], x[f"d{L}_lo"], x[f"d{L}_hi"]
                    if not pd.isna(lo):
                        ax.plot([lo, hi], [yi + dy] * 2, color=col, linewidth=2, solid_capstyle="round", zorder=2)
                    ax.plot(v, yi + dy, "o", ms=6.5, mfc=face, mec=col, mew=1.6, zorder=3)
                c_txt = f"C {sg(x['change'])}" + ("" if pd.isna(x["change_lo"])
                                                  else f" [{sg(x['change_lo'])}, {sg(x['change_hi'])}]")
                ax.annotate(f"{x['reading']}\n{c_txt}", xy=(1.02, yi), xycoords=("axes fraction", "data"),
                            va="center", ha="left", fontsize=7, color=sev.INK if x["reading"] != "not shown" else sev.INK_2)
            ax.set_yticks(y, [sev._fire_label(f) for f in fires] if j == 0 else [""] * len(fires))
            ax.set_ylim(y.min() - 0.6, y.max() + 0.6)
            ax.tick_params(axis="y", length=0, labelsize=8.5, labelcolor=sev.INK)
            metric = "r" if test == "severity" else "AUC"
            ax.set_xlabel(f"{sev.LABELS[p]} − AlphaEarth ({metric})", fontsize=8, color=sev.INK_2)
            ax.xaxis.set_major_locator(MaxNLocator(5))
            ax.set_title(f"{TESTS[test][0].upper() + TESTS[test][1:]} · {sev.LABELS[p]}", fontsize=9.5, color=sev.INK, loc="left")
    handles = [Line2D([], [], marker="o", ls="none", ms=6.5, mfc=sev.SURFACE, mec=sev.INK_2, mew=1.6, label="480 m"),
               Line2D([], [], marker="o", ls="none", ms=6.5, mfc=sev.INK_2, mec=sev.INK_2, mew=1.6, label="240 m")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.01, 1.0), ncol=2, frameon=False, fontsize=8,
               labelcolor=sev.INK)
    fig.suptitle("Product − AlphaEarth at 480 m and 240 m, 95% paired block-bootstrap CIs (decision 018)",
                 x=0.99, ha="right", y=0.995, fontsize=9, color=sev.INK_2)
    fig.text(0.01, 0.005, "C = (240 m difference) − (480 m difference); expected above 0. "
             "Reading from C's CI: agrees (above 0) / not shown / disagrees (below 0).",
             fontsize=7, color=sev.INK_2)
    fig.savefig(path, dpi=200, facecolor=sev.SURFACE, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Tier 2 (decision 018, descriptive): leave-one-fire-out, k = all, mean features
# ---------------------------------------------------------------------------
# Models: each product's difference vector alone (004), ΔNDVI alone (011 model A) and
# ΔNDVI + embedding with ΔNDVI bypassing the PCA (011 model B; severity only). Tiles: the
# Tier 1 comparison set ∩ NDVI covered at each level. Training drops every tile on the test
# fire's grid (004). Each model's out-of-fold predictions are saved as one part, so the run
# can stop at any model (29 Nov) and `--tier2-assemble` summarises what exists.
T2_EMBED = ["alphaearth", "tessera", "clay"]
T2_TASKS = ("severity", "extent")
T2_MODELS = [*["alphaearth", "tessera", REFERENCE], *[f"{REFERENCE}+{p}" for p in ["alphaearth", "tessera"]],
             "clay", f"{REFERENCE}+clay"]   # 018's order: AlphaEarth, TESSERA, ΔNDVI, then Clay


def t2_dir(out_dir: Path) -> Path:
    return out_dir / "tier2"


def t2_sets(fires: list[str], out_dir: Path) -> pd.DataFrame:
    """(fire, level, tile_id) of the Tier 1 comparison set ∩ NDVI covered; cached in tier2/sets.parquet."""
    path = t2_dir(out_dir) / "sets.parquet"
    if path.exists():
        s = pd.read_parquet(path)
        if set(fires) <= set(s["fire"]):
            return s
    rows = []
    for fire_key in fires:
        frames = {L: level_tiles(fire_key, L) for L in LEVELS}
        sets = dict(zip(LEVELS, comparison_sets(frames[GRID_TILE_SIZE_M], frames[FINE])))
        for L in LEVELS:
            m = sets[L] & frames[L][f"ok_{REFERENCE}"].to_numpy(bool)
            rows.append(pd.DataFrame({"fire": fire_key, "level": L, "tile_id": frames[L]["tile_id"].to_numpy()[m]}))
    s = pd.concat(rows, ignore_index=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    s.to_parquet(path, index=False)
    return s


def t2_load(product: str, fire_key: str, year: int, tile_ids: np.ndarray) -> np.ndarray:
    """Mean feature matrix of one product file, grid order (only the mean column is read: Clay at 240 m is large)."""
    col = "embedding" if product != REFERENCE else REFERENCE
    df = pd.read_parquet(bcv.product_path(product, fire_key, year), columns=["tile_id", col])
    if not np.array_equal(df["tile_id"].to_numpy(), tile_ids):
        raise ValueError(f"{product} {fire_key} {year}: rows are not in grid order")
    return bcv._as_matrix(df[col])


def t2_fire(fire_key: str, level: int, ids: np.ndarray, products: list[str]) -> dict:
    """{task: {y, tile_id, ix, iy, X: {product: difference matrix}}} on the Tier 2 tiles of one fire and level."""
    use(level)
    try:
        pre, post = bcv.primary_pair(fire_key)
        t = bcv.tile_table(fire_key, pre, post)
        tiles = t["tile_id"].to_numpy()
        sel = np.isin(tiles, ids)
        out = {}
        masks = {"severity": sel & t["severity_ok"].to_numpy(bool),
                 "extent": sel & np.isfinite(t["extent_y"].to_numpy(float))}
        ys = {"severity": t["dnbr_mean"].to_numpy(float), "extent": t["extent_y"].to_numpy(float)}
        D = {}
        for p in products:
            D[p] = t2_load(p, fire_key, post, tiles) - t2_load(p, fire_key, pre, tiles)
            bad = sel & ~np.isfinite(D[p]).all(axis=1)
            if bad.any():  # the comparison set requires coverage of every product in both years
                raise ValueError(f"{p} {fire_key} {level} m: {int(bad.sum())} Tier 2 tiles without a finite change")
        for task, m in masks.items():
            out[task] = {"y": ys[task][m], "tile_id": tiles[m], "ix": t["ix"].to_numpy()[m],
                         "iy": t["iy"].to_numpy()[m], "X": {p: D[p][m] for p in products}}
        return out
    finally:
        use(GRID_TILE_SIZE_M)


def t2_part(out_dir: Path, level: int, task: str, model: str) -> Path:
    return t2_dir(out_dir) / "parts" / f"{level}_{task}_{model.replace('+', '_plus_')}.parquet"


def t2_run(fires: list[str], models: list[str], out_dir: Path) -> None:
    """LOFO out-of-fold predictions per level × task × model (skips parts already saved)."""
    sets = t2_sets(fires, out_dir)
    for L in LEVELS:
        for task in T2_TASKS:
            todo = [m for m in models if (task == "severity" or "+" not in m) and not t2_part(out_dir, L, task, m).exists()]
            if not todo:
                continue
            need = sorted({q for m in todo for q in m.split("+")})
            data = {}
            for f in fires:
                ids = sets.loc[(sets["fire"] == f) & (sets["level"] == L), "tile_id"].to_numpy()
                data[f] = t2_fire(f, L, ids, need)[task]
            y = np.concatenate([data[f]["y"] for f in fires])
            tiles = np.concatenate([data[f]["tile_id"] for f in fires])
            fire_ids = np.concatenate([[i] * len(data[f]["y"]) for i, f in enumerate(fires)])
            splits = []
            for i, f in enumerate(fires):
                on_test_grid = np.isin(tiles, load_grid(f, L)["tile_id"].to_numpy())
                splits.append((np.flatnonzero((fire_ids != i) & ~on_test_grid), np.flatnonzero(fire_ids == i)))
            meta = pd.DataFrame({"fire": np.array(fires)[fire_ids], "tile_id": tiles, "y": y,
                                 "ix": np.concatenate([data[f]["ix"] for f in fires]),
                                 "iy": np.concatenate([data[f]["iy"] for f in fires])})
            for model in todo:
                parts = model.split("+")
                X = np.vstack([np.hstack([data[f]["X"][q] for q in parts]) for f in fires])
                keep = 1 if len(parts) == 2 else 0
                use(L)  # cv_predict reads no level state, but keep block_cv's level consistent
                try:
                    res, _ = bcv.cv_predict(task, X, y, fire_ids, "lofo", 0, splits=splits, ks=[bcv.HEADLINE_K], keep=keep)
                finally:
                    use(GRID_TILE_SIZE_M)
                pred, chosen, gains = res[bcv.HEADLINE_K]
                edge, binding = bcv.warn_edge(task, chosen, gains, f"tier2 {L} m {task} {model}")
                part = meta.assign(pred=pred, model=model, level=L, task=task, n_dims=X.shape[1],
                                   penalty=np.array(chosen)[fire_ids], penalty_at_edge=edge, penalty_binding=binding)
                path = t2_part(out_dir, L, task, model)
                path.parent.mkdir(parents=True, exist_ok=True)
                part.to_parquet(path.with_suffix(".tmp"), index=False)
                path.with_suffix(".tmp").rename(path)
                logger.info("tier2 %d m %s %s: LOFO done (%d tiles, %d dims)", L, task, model, len(y), X.shape[1])
                del X


def t2_assemble(out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per level and model: LOFO r / R² (severity) or AUC (extent) per test fire with CIs on one shared
    block resample per fire and task (both levels); differences vs AlphaEarth, Δr over ΔNDVI, and their change."""
    from beyond_ndvi import boot_r2

    parts = sorted((t2_dir(out_dir) / "parts").glob("*.parquet"))
    if not parts:
        raise SystemExit("No Tier 2 parts yet (run --tier2 first)")
    P = pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)
    level_rows, diff_rows = [], []
    for (fire_key, task), g in P.groupby(["fire", "task"], sort=False):
        data = {}
        for L in LEVELS:
            gl = g[g["level"] == L]
            if gl.empty:
                continue
            wide = gl.pivot(index="tile_id", columns="model", values="pred")
            base = gl.drop_duplicates("tile_id").set_index("tile_id").loc[wide.index]
            d = pd.DataFrame({"ix": base["ix"].to_numpy(), "iy": base["iy"].to_numpy()})
            data[L] = (base["y"].to_numpy(float), wide, block_keys(d, L))
        if len(data) < 2:
            continue
        keys = np.unique(np.concatenate([data[L][2] for L in LEVELS]))
        n_blocks = {L: len(np.unique(data[L][2])) for L in LEVELS}
        with_ci = min(n_blocks.values()) >= sev.MIN_BLOCKS
        W = sev.boot_weights(len(keys)) if with_ci else None
        metric_names = ["r", "r2"] if task == "severity" else ["auc"]
        draws = {}
        for L in LEVELS:
            y, wide, k = data[L]
            preds = {m: wide[m].to_numpy(float) for m in wide.columns if wide[m].notna().all()}
            blocks = np.searchsorted(keys, k)
            if task == "severity":
                est = {("r", m): float(stats.pearsonr(v, y)[0]) for m, v in preds.items()}
                est |= {("r2", m): float(1 - ((y - v) ** 2).sum() / ((y - y.mean()) ** 2).sum()) for m, v in preds.items()}
                boots = ({("r", m): b for m, b in sev.boot_r(preds, y, blocks, W, spearman=False).items()}
                         | {("r2", m): b for m, b in boot_r2(preds, y, blocks, W).items()}) if with_ci else {}
            else:
                est = {("auc", m): float(roc_auc_score(y, v)) for m, v in preds.items()}
                boots = {("auc", m): b for m, b in ext.boot_auc(preds, y.astype(int), blocks, W).items()} if with_ci else {}
            for (met, m), v in est.items():
                lo, hi = sev.ci(boots[(met, m)]) if boots else (np.nan, np.nan)
                level_rows.append({"fire": fire_key, "task": task, "level": L, "model": m, "metric": met, "value": v,
                                   "lo": lo, "hi": hi, "n": len(y), "n_blocks": n_blocks[L]})
                draws[(L, met, m)] = (v, boots.get((met, m)))

        def diff(met: str, a: str, b: str, kind: str) -> None:
            if not all((L, met, q) in draws for L in LEVELS for q in (a, b)):
                return
            e = {L: draws[(L, met, a)][0] - draws[(L, met, b)][0] for L in LEVELS}
            has = with_ci and all(draws[(L, met, q)][1] is not None for L in LEVELS for q in (a, b))
            bd = {L: draws[(L, met, a)][1] - draws[(L, met, b)][1] for L in LEVELS} if has else None
            ci_ = lambda s: sev.ci(s) if has else (np.nan, np.nan)
            row = {"fire": fire_key, "task": task, "metric": met, "kind": kind, "model": a, "versus": b}
            for L in LEVELS:
                row[f"d{L}"] = e[L]
                row[f"d{L}_lo"], row[f"d{L}_hi"] = ci_(bd[L] if has else None)
            row["change"] = e[FINE] - e[GRID_TILE_SIZE_M]
            row["change_lo"], row["change_hi"] = ci_(bd[FINE] - bd[GRID_TILE_SIZE_M] if has else None)
            diff_rows.append(row)

        for met in metric_names:
            for p in ["tessera", "clay", REFERENCE]:
                diff(met, p, BASE, "product − AlphaEarth")
            if task == "severity":
                for p in T2_EMBED:
                    diff(met, f"{REFERENCE}+{p}", REFERENCE, "gain over ΔNDVI")
    lv, df = pd.DataFrame(level_rows), pd.DataFrame(diff_rows)
    lv.to_csv(out_dir / "tier2_levels.csv", index=False)
    df.to_csv(out_dir / "tier2_diffs.csv", index=False)
    (out_dir / "tier2_headline.md").write_text(t2_md(lv, df, [m for m in T2_MODELS if m in set(P["model"])]))
    logger.info("Wrote %s/tier2_levels.csv, tier2_diffs.csv, tier2_headline.md (%d parts)", out_dir, len(parts))
    return lv, df


def t2_md(lv: pd.DataFrame, df: pd.DataFrame, done: list[str]) -> str:
    f3 = lambda v: "" if pd.isna(v) else f"{v:+.3f}".replace("-", "−")
    ci = lambda a, b: "" if pd.isna(a) else f" [{f3(a)}, {f3(b)}]"
    lines = ["# Tier 2 (decision 018): LOFO, k = all, mean features. Descriptive, no reading", "",
             f"Models run: {', '.join(done)}. Models missing from a table were not run.", "",
             "## Differences and their change (240 m − 480 m), paired 95% block-bootstrap CIs", "",
             "| Fire | Task | Metric | Model | vs | 480 m | 240 m | Change |", "|---|---|---|---|---|---|---|---|"]
    for _, x in df.iterrows():
        lines.append(f"| {FIRE_YEAR_CONFIG[x['fire']]['label']} | {x['task']} | {x['metric']} | {x['model']} | {x['versus']} "
                     f"| {f3(x['d480'])}{ci(x['d480_lo'], x['d480_hi'])} | {f3(x['d240'])}{ci(x['d240_lo'], x['d240_hi'])} "
                     f"| {f3(x['change'])}{ci(x['change_lo'], x['change_hi'])} |")
    lines += ["", "## Per level", "", "| Fire | Task | Metric | Level | Model | Value [95% CI] | n | Blocks |",
              "|---|---|---|---|---|---|---|---|"]
    for _, x in lv.iterrows():
        c = "" if pd.isna(x["lo"]) else f" [{x['lo']:.3f}, {x['hi']:.3f}]"
        lines.append(f"| {FIRE_YEAR_CONFIG[x['fire']]['label']} | {x['task']} | {x['metric']} | {x['level']} m | {x['model']} "
                     f"| {x['value']:.3f}{c} | {x['n']:,} | {x['n_blocks']} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="240 m vs 480 m product ranking (decision 018, #104).")
    parser.add_argument("--fire", nargs="+", choices=list(FIRES), default=list(FIRES))
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--ref-dir", type=Path, default=Path("results"),
                        help="Where the 480 m severity_a480/ and extent_a480/ outputs are, for the 480 m check.")
    parser.add_argument("--counts-only", action="store_true",
                        help="Coverage and tile counts at both levels (no feature compared with a label).")
    parser.add_argument("--tier2", action="store_true",
                        help="Tier 2: LOFO out-of-fold predictions per level, task and model (parts under tier2/).")
    parser.add_argument("--models", nargs="+", choices=T2_MODELS, default=T2_MODELS,
                        help="Tier 2 models to run, in 018's order by default.")
    parser.add_argument("--tier2-assemble", action="store_true",
                        help="Tier 2: CIs and differences from the saved parts → tier2_*.csv, tier2_headline.md.")
    args = parser.parse_args()
    if not args.counts_only and not decision_accepted():
        raise SystemExit(f"{DECISION.name} is not Accepted: metrics wait for `accept 018` (use --counts-only).")
    if args.tier2 or args.tier2_assemble:
        if args.tier2:
            t2_run(args.fire, args.models, args.out_dir)
        t2_assemble(args.out_dir)
        return
    run(args.fire, args.out_dir, args.counts_only, args.ref_dir)


if __name__ == "__main__":
    main()
