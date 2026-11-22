"""
clay_inference.py — Clay v1.5 patch embeddings on the GPU VM (#25, decision 003).

Runs on the VM built by scripts/clay-vm (env and checkpoint from
scripts/clay_vm/setup.sh). For one fire-year-recipe image it writes a map of
80 m patch embeddings (1,024 float16 per patch) to the bucket as Zarr.

Method (decision 003 and the #25 plan notes):
  chips     256 px on a fixed lattice from the image's upper-left pixel, every
            --step px (default 64 → 75% overlap); the same lattice for every year
            and recipe of a fire, so a ground point sits at the same chip
            positions pre and post
  inputs    10 bands in Clay band_order, raw DN; nodata pixels (spectral bands 0)
            filled with the band mean; (x − mean) / std from Clay's metadata.yaml
            sentinel-2-l2a; time and latlon zeros; gsd 10; metadata wavelengths
  model     Clay v1.5 encoder (large), mask_ratio 0, no shuffle, bf16 autocast
            (Clay was trained bf16-mixed); patch tokens, not the class token
  blend     drop each chip's outer ring of patch tokens (30 × 30 kept); weighted
            mean of overlapping views with separable Hann weights
            w(t) = sin²(π t / 31), t = 0…31 (zero on the dropped ring)
  nodata    a patch with any nodata pixel is NaN (all its views are dropped);
            chips with no valid kept patch are skipped
  QA        per patch: mean of band 11 (`clear` fraction for A, mean `n_obs` for
            B) and n_views (chips that contributed)
  check     within-chip cosine similarity between all 1,024 patch tokens (min,
            p05, median, mean per chip) → {name}_token_similarity.csv

Output (gs://geo-embeddings-clay-usw1/clay_embeddings/):
  {fire}_{year}_{recipe}.zarr   group: embedding (rows, cols, 1024) float16,
                                qa (rows, cols) float32, n_views (rows, cols) uint8;
                                attrs: crs, transform (80 m, image origin), method
  {fire}_{year}_{recipe}.json   run record (timing, counts, versions)
  {fire}_{year}_{recipe}_token_similarity.csv
  manifest.csv                  one row per run (--manifest)
Patch (i, j) covers image pixels 8i…8i+7 (rows), 8j…8j+7 (cols).

Usage (on the VM, from ~/geo-embeddings, with ~/clay-env/bin/python):
    python src/data/clay_inference.py --fire camp_fire --years 2018 --recipe A --max-chip-rows 2 --no-upload --check-precision
    python src/data/clay_inference.py --fire camp_fire --years 2018 2019 --recipe A B
    python src/data/clay_inference.py --fire dixie_fire --years 2020 2022 --recipe A
    python src/data/clay_inference.py --fire camp_fire --years 2018 --recipe Epre Epost     # decision 016 (#45)
    python src/data/clay_inference.py --manifest
    python src/data/clay_inference.py --check --fire camp_fire --years 2018 2019 --recipe A B   # seams + PCA png
"""

import argparse
import io
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import torch
import yaml
import zarr

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from constants import CLAY_BUCKET, CLAY_BUCKET_PREFIX, CLAY_CHIP_PX, CLAY_GSD_M, CLAY_S2_BANDS, ALL_FIRES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("clay")

PATCH_PX = 8
GRID = CLAY_CHIP_PX // PATCH_PX            # 32 patches per chip side
DIM = 1024
OUT_PREFIX = "clay_embeddings"
HOME = Path.home()
CKPT = HOME / "clay-v1.5.ckpt"
CLAY_REPO = HOME / "clay-model"
WORK = HOME / "work"
# Pins, recorded with every run (set in scripts/clay_vm/setup.sh)
CLAY_COMMIT = "f14e698f3c237cabf8d28dec669a362d66625381"
CKPT_SHA256 = "21432069250b9b3f9a65ffd0071c5ad56b793247285ab0604edf7f531d4798d0"
# Decision 003 table: metadata.yaml sentinel-2-l2a means and stds, as published
D003_MEAN = [1105, 1355, 1552, 1887, 2422, 2630, 2743, 2785, 2388, 1835]
D003_STD = [1809, 1757, 1888, 1870, 1732, 1697, 1742, 1648, 1470, 1379]


# --- Bucket ------------------------------------------------------------------

def gs(path: str) -> str:
    return f"gs://{CLAY_BUCKET}/{path}"


def gcloud(*args: str, capture: bool = False) -> str:
    r = subprocess.run(["gcloud", "storage", *args], check=True, text=True,
                       stdout=subprocess.PIPE if capture else None)
    return r.stdout if capture else ""


def input_manifest() -> pd.DataFrame:
    return pd.read_csv(io.StringIO(gcloud("cat", gs(f"{CLAY_BUCKET_PREFIX}/manifest.csv"), capture=True)))


# --- Clay metadata and model ---------------------------------------------------

def clay_metadata() -> dict:
    meta = yaml.safe_load(open(CLAY_REPO / "configs" / "metadata.yaml"))["sentinel-2-l2a"]
    order = meta["band_order"]
    assert order == list(CLAY_S2_BANDS), f"band_order {order} != constants.CLAY_S2_BANDS"
    mean = [float(meta["bands"]["mean"][b]) for b in order]
    std = [float(meta["bands"]["std"][b]) for b in order]
    waves = [float(meta["bands"]["wavelength"][b]) for b in order]
    assert np.allclose(mean, D003_MEAN) and np.allclose(std, D003_STD), "metadata.yaml differs from decision 003"
    assert float(meta["gsd"]) == CLAY_GSD_M
    return {"band_order": order, "mean": mean, "std": std, "waves": waves}


def load_encoder(device: torch.device) -> torch.nn.Module:
    from claymodel.model import Encoder  # large: clay_mae_large in claymodel/model.py

    enc = Encoder(mask_ratio=0.0, patch_size=PATCH_PX, shuffle=False,
                  dim=DIM, depth=24, heads=16, dim_head=64, mlp_ratio=4)
    sd = torch.load(CKPT, map_location="cpu", weights_only=False)["state_dict"]
    prefix = "model.encoder."
    enc_sd = {k[len(prefix):]: v for k, v in sd.items() if k.startswith(prefix)}
    enc.load_state_dict(enc_sd, strict=True)
    return enc.to(device).eval()


def encode(enc: torch.nn.Module, pixels: torch.Tensor, waves: torch.Tensor,
           bf16: bool = True) -> torch.Tensor:
    """Normalised chips (B, 10, 256, 256) → patch tokens (B, 32, 32, 1024) float32."""
    b = pixels.shape[0]
    cube = {
        "pixels": pixels,
        "time": torch.zeros(b, 4, device=pixels.device),
        "latlon": torch.zeros(b, 4, device=pixels.device),
        "gsd": torch.tensor(float(CLAY_GSD_M), device=pixels.device),
        "waves": waves,
    }
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16, enabled=bf16):
        out, unmasked_idx, _, _ = enc(cube)                      # (B, 1 + 1024, D)
    # mask_ratio 0 and no shuffle: tokens stay in row-major patch order
    assert out.shape[1] == 1 + GRID * GRID
    return out[:, 1:, :].float().reshape(b, GRID, GRID, DIM)


def hann_2d() -> np.ndarray:
    t = np.arange(GRID)
    w = np.sin(np.pi * t / (GRID - 1)) ** 2       # 0 at t = 0 and t = 31: the dropped ring
    return np.outer(w, w).astype(np.float32)


# --- Image -------------------------------------------------------------------

def load_image(rec: pd.Series, local_dir: Path) -> tuple[np.ndarray, list[float], str]:
    """Download the parts and assemble them into one (11, H, W) uint16 array."""
    local_dir.mkdir(parents=True, exist_ok=True)
    paths = rec["paths"].split(";")
    for p in paths:
        dst = local_dir / Path(p).name
        if not dst.exists():
            gcloud("cp", p, str(dst))
    tf = json.loads(rec["transform"])
    x0, y0 = tf[2], tf[5]
    H, W = int(rec["height"]), int(rec["width"])
    img = np.zeros((11, H, W), dtype=np.uint16)
    covered = 0
    for p in paths:
        with rasterio.open(local_dir / Path(p).name) as src:
            names = list(src.descriptions)
            assert names[:10] == list(CLAY_S2_BANDS), f"band names {names}"
            assert str(src.crs) == rec["crs"], f"{src.crs} != {rec['crs']}"
            c = round((src.transform.c - x0) / 10)
            r = round((y0 - src.transform.f) / 10)
            img[:, r:r + src.height, c:c + src.width] = src.read()
            covered += src.height * src.width
    assert covered == H * W, f"parts cover {covered} px, image is {H * W}"
    return img, tf, names[10]


# --- One run -------------------------------------------------------------------

def run(fire: str, year: int, recipe: str, args, enc, meta, device) -> dict:
    name = f"{fire}_{year}_{recipe}{args.tag}"
    recs = input_manifest()
    sel = recs[(recs.fire == fire) & (recs.year == year) & (recs.recipe == recipe)]
    assert len(sel) == 1, f"{name}: {len(sel)} rows in the input manifest"
    rec = sel.iloc[0]

    t_start = time.time()
    img, tf, qa_name = load_image(rec, WORK / "inputs" / name)
    _, H, W = img.shape
    assert H % CLAY_CHIP_PX == 0 and W % CLAY_CHIP_PX == 0
    PH, PW = H // PATCH_PX, W // PATCH_PX
    step = args.step
    sp = step // PATCH_PX
    log.info(f"{name}: {W} × {H} px → {PW} × {PH} patches; loaded in {time.time() - t_start:.0f} s")

    # Patch-level nodata and QA, from the whole image
    nod_px = (img[:10] == 0).any(axis=0)
    patch_nodata = nod_px.reshape(PH, PATCH_PX, PW, PATCH_PX).any(axis=(1, 3))
    qa = img[10].astype(np.float32).reshape(PH, PATCH_PX, PW, PATCH_PX).mean(axis=(1, 3))

    mean = torch.tensor(meta["mean"], device=device).view(1, 10, 1, 1)
    std = torch.tensor(meta["std"], device=device).view(1, 10, 1, 1)
    waves = torch.tensor(meta["waves"], device=device)
    w2d = torch.from_numpy(hann_2d()).to(device)

    ys = list(range(0, H - CLAY_CHIP_PX + 1, step))
    xs = list(range(0, W - CLAY_CHIP_PX + 1, step))
    if args.max_chip_rows:
        ys = ys[:args.max_chip_rows]
    n_total = len(ys) * len(xs)

    out_dir = WORK / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    emb_mm = np.lib.format.open_memmap(WORK / f"{name}_emb.npy", mode="w+", dtype=np.float16, shape=(PH, PW, DIM))
    emb_mm[:] = np.nan
    n_views = np.zeros((PH, PW), dtype=np.uint8)

    # Rolling accumulator over patch rows [base, base + GRID): a chip row at y0
    # adds to kept rows y0/8 + 1 … y0/8 + 30; rows above the next chip row's
    # first kept row are final and are flushed.
    acc = torch.zeros(GRID, PW, DIM, device=device)
    wsum = torch.zeros(GRID, PW, device=device)
    cnt = torch.zeros(GRID, PW, device=device, dtype=torch.int32)
    base = 0
    sim_rows, n_done, n_skipped, t_model = [], 0, 0, 0.0
    iu = torch.triu_indices(GRID * GRID, GRID * GRID, offset=1, device=device)
    t_loop = time.time()

    def flush(upto: int):
        nonlocal acc, wsum, cnt, base
        upto = min(upto, base + GRID)    # rows past the buffer were never reached (--max-chip-rows)
        n = upto - base
        if n <= 0:
            return
        w = wsum[:n]
        e = torch.where(w[..., None] > 0, acc[:n] / w.clamp_min(1e-12)[..., None], torch.nan)
        emb_mm[base:upto] = e.half().cpu().numpy()
        n_views[base:upto] = cnt[:n].clamp_max(255).to(torch.uint8).cpu().numpy()
        acc = torch.cat([acc[n:], torch.zeros(n, PW, DIM, device=device)])
        wsum = torch.cat([wsum[n:], torch.zeros(n, PW, device=device)])
        cnt = torch.cat([cnt[n:], torch.zeros(n, PW, device=device, dtype=torch.int32)])
        base = upto

    for ri, y0 in enumerate(ys):
        pr0 = y0 // PATCH_PX
        strip = torch.from_numpy(img[:10, y0:y0 + CLAY_CHIP_PX].astype(np.float32)).to(device)[None]
        strip_nod = (strip == 0).any(dim=1, keepdim=True)
        strip = torch.where(strip_nod, mean, strip)          # nodata → band mean → 0 after normalising
        strip = (strip - mean) / std
        # chips in this row with at least one valid kept patch
        todo = []
        for x0 in xs:
            pc0 = x0 // PATCH_PX
            valid = ~patch_nodata[pr0:pr0 + GRID, pc0:pc0 + GRID]
            if valid[1:-1, 1:-1].any():
                todo.append((x0, pc0, valid))
            else:
                n_skipped += 1
        for b0 in range(0, len(todo), args.batch):
            batch = todo[b0:b0 + args.batch]
            pix = torch.cat([strip[:, :, :, x0:x0 + CLAY_CHIP_PX] for x0, _, _ in batch])
            torch.cuda.synchronize()
            t0 = time.time()
            tok = encode(enc, pix, waves, bf16=not args.fp32)
            torch.cuda.synchronize()
            t_model += time.time() - t0

            if args.check_precision and ri == 0 and b0 == 0:
                ref = encode(enc, pix, waves, bf16=False)
                cos = torch.nn.functional.cosine_similarity(tok, ref, dim=-1)
                log.info(f"bf16 vs fp32 token cosine: min {cos.min():.5f}, median {cos.median():.5f}")

            # within-chip token similarity (all 1,024 tokens of fully valid chips)
            tn = torch.nn.functional.normalize(tok.reshape(len(batch), -1, DIM), dim=-1)
            for k, (x0, pc0, valid) in enumerate(batch):
                if valid.all():
                    s = (tn[k] @ tn[k].T)[iu[0], iu[1]]
                    q = torch.quantile(s, torch.tensor([0.0, 0.05, 0.5], device=device))
                    sim_rows.append({"y0": y0, "x0": x0, "sim_min": q[0].item(), "sim_p05": q[1].item(),
                                     "sim_p50": q[2].item(), "sim_mean": s.mean().item()})

            # blend
            for k, (x0, pc0, valid) in enumerate(batch):
                wt = w2d * torch.from_numpy(valid).to(device)
                r_lo, r_hi = pr0 + 1 - base, pr0 + GRID - 1 - base
                acc[r_lo:r_hi, pc0 + 1:pc0 + GRID - 1] += (tok[k] * wt[..., None])[1:-1, 1:-1]
                wsum[r_lo:r_hi, pc0 + 1:pc0 + GRID - 1] += wt[1:-1, 1:-1]
                cnt[r_lo:r_hi, pc0 + 1:pc0 + GRID - 1] += (wt[1:-1, 1:-1] > 0).int()
            n_done += len(batch)

        last = ri == len(ys) - 1
        flush(PH if last else ys[ri + 1] // PATCH_PX + 1)
        if ri == 0 or (ri + 1) % 10 == 0 or last:
            el = time.time() - t_loop
            rate = (n_done + n_skipped) / el
            log.info(f"{name}: chip row {ri + 1}/{len(ys)}, {n_done} chips run, {n_skipped} skipped, "
                     f"{1000 * t_model / max(n_done, 1):.1f} ms/chip in the model, "
                     f"ETA {(n_total - n_done - n_skipped) / max(rate, 1e-9) / 60:.1f} min")

    # patches with any nodata pixel are dropped even if a view reached them
    emb_mm[patch_nodata] = np.nan
    n_views[patch_nodata] = 0
    emb_mm.flush()
    t_infer = time.time() - t_loop

    # Zarr
    zpath = out_dir / f"{name}.zarr"
    if zpath.exists():
        shutil.rmtree(zpath)
    root = zarr.open_group(str(zpath), mode="w")
    chunks = (32, 32, DIM)
    z = root.create_array("embedding", shape=(PH, PW, DIM), chunks=chunks, dtype="float16", fill_value=np.nan)
    for r0 in range(0, PH, chunks[0]):
        z[r0:r0 + chunks[0]] = emb_mm[r0:r0 + chunks[0]]
    root.create_array("qa", shape=(PH, PW), chunks=(256, 256), dtype="float32")[:] = qa
    root.create_array("n_views", shape=(PH, PW), chunks=(256, 256), dtype="uint8")[:] = n_views
    patch_tf = [tf[0] * PATCH_PX, 0, tf[2], 0, tf[4] * PATCH_PX, tf[5]]
    valid_out = n_views > 0
    record = {
        "fire": fire, "year": year, "recipe": recipe, "dates": rec["dates"],
        "zarr": gs(f"{OUT_PREFIX}/{name}.zarr"),
        "crs": rec["crs"], "transform": patch_tf, "width": PW, "height": PH,
        "image_transform": tf, "image_width": W, "image_height": H,
        "qa": f"mean of band 11 ({qa_name}) over the patch's 8 x 8 px",
        "patch_px": PATCH_PX, "chip_px": CLAY_CHIP_PX, "step_px": step,
        "overlap": 1 - step / CLAY_CHIP_PX,
        "blend": "outer token ring dropped; weights sin^2(pi t/31) x sin^2(pi u/31), t,u = 0..31",
        "nodata": "spectral band = 0; filled with band mean before normalising; patches with any nodata pixel are NaN",
        "inputs": "metadata.yaml sentinel-2-l2a mean/std, time and latlon zeros, gsd 10, metadata wavelengths",
        "precision": "fp32" if args.fp32 else "bf16 autocast",
        "chips_total": n_total, "chips_run": n_done, "chips_skipped": n_skipped,
        "max_chip_rows": args.max_chip_rows,
        "patches_valid": int(valid_out.sum()), "patches_nan": int((~valid_out).sum()),
        "patches_nodata": int(patch_nodata.sum()),
        "size_mb": round(sum(f.stat().st_size for f in zpath.rglob("*") if f.is_file()) / 1e6, 1),
        "ms_per_chip_model": 1000 * t_model / max(n_done, 1),
        "seconds_inference": t_infer, "seconds_total": time.time() - t_start,
        "gpu": torch.cuda.get_device_name(0), "torch": torch.__version__,
        "clay_commit": CLAY_COMMIT, "checkpoint_sha256": CKPT_SHA256,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    root.attrs.update(record)
    (out_dir / f"{name}.json").write_text(json.dumps(record, indent=2))
    sim = pd.DataFrame(sim_rows)
    sim.to_csv(out_dir / f"{name}_token_similarity.csv", index=False)
    if len(sim):
        log.info(f"{name}: within-chip token cosine over {len(sim)} chips: "
                 f"min of mins {sim.sim_min.min():.4f}, median min {sim.sim_min.median():.4f}, "
                 f"median p05 {sim.sim_p05.median():.4f}, median median {sim.sim_p50.median():.4f}")
    log.info(f"{name}: {record['patches_valid']} valid patches, {record['patches_nan']} NaN; "
             f"{t_infer / 60:.1f} min inference, {record['seconds_total'] / 60:.1f} min total")

    if not args.no_upload:
        dest = gs(f"{OUT_PREFIX}/{name}.zarr")
        gcloud("rsync", "--recursive", "--delete-unmatched-destination-objects", str(zpath), dest)
        for f in (f"{name}.json", f"{name}_token_similarity.csv"):
            gcloud("cp", str(out_dir / f), gs(f"{OUT_PREFIX}/{f}"))
        log.info(f"{name}: uploaded to {dest}")
        shutil.rmtree(zpath)
        shutil.rmtree(WORK / "inputs" / name, ignore_errors=True)
    os.remove(WORK / f"{name}_emb.npy")
    return record


def manifest() -> None:
    out = gcloud("ls", gs(f"{OUT_PREFIX}/*.json"), capture=True).split()
    rows = [json.loads(gcloud("cat", p, capture=True)) for p in out]
    df = pd.DataFrame(rows).sort_values(["fire", "year", "recipe"])
    for c in ("transform", "image_transform"):
        df[c] = df[c].map(json.dumps)
    local = WORK / "manifest.csv"
    df.to_csv(local, index=False)
    gcloud("cp", str(local), gs(f"{OUT_PREFIX}/manifest.csv"))
    print(df[["fire", "year", "recipe", "width", "height", "patches_valid", "patches_nan",
              "chips_run", "seconds_total"]].to_string(index=False))


def check(name: str, step: int) -> None:
    """Seam check and PCA quicklook of one uploaded run → ~/work/checks/.

    Seams: cosine similarity between horizontally (vertically) adjacent patches,
    averaged by column (row) position modulo the chip step in patches. Blending
    worked if the profile is flat; a dip every step means chip-edge seams remain.
    """
    out = WORK / "checks"
    out.mkdir(parents=True, exist_ok=True)
    local = WORK / "out" / f"{name}.zarr"           # a --no-upload run
    if not local.exists():
        local = WORK / "checks" / f"{name}.zarr"
    if not local.exists():
        gcloud("cp", "--recursive", gs(f"{OUT_PREFIX}/{name}.zarr"), str(out))
    root = zarr.open_group(str(local), mode="r")
    e = torch.from_numpy(root["embedding"][:].astype(np.float32))      # (PH, PW, D)
    e = torch.nn.functional.normalize(e, dim=-1)
    sp = step // PATCH_PX
    rows = []
    for axis, label in ((1, "col"), (0, "row")):
        a = e.narrow(axis, 0, e.shape[axis] - 1)
        b = e.narrow(axis, 1, e.shape[axis] - 1)
        cos = (a * b).sum(-1)                                          # pair (k, k+1) along axis
        pos = torch.arange(cos.shape[axis]) % sp
        for m in range(sp):
            v = cos.index_select(axis, torch.nonzero(pos == m).flatten())
            v = v[~torch.isnan(v)]
            rows.append({"axis": label, "pos_mod_step": m, "mean_cos_adjacent": v.mean().item(), "n": v.numel()})
    seams = pd.DataFrame(rows)
    seams.to_csv(out / f"{name}_seams.csv", index=False)
    print(seams.pivot(index="pos_mod_step", columns="axis", values="mean_cos_adjacent").round(4).to_string())

    # PCA quicklook: first 3 components of valid patches → RGB PNG (2–98% stretch)
    flat = e.reshape(-1, DIM)
    ok = ~torch.isnan(flat[:, 0])
    x = flat[ok] - flat[ok].mean(0)
    _, _, v = torch.pca_lowrank(x, q=3, center=False)
    pc = x @ v[:, :3]
    lo, hi = torch.quantile(pc[::50], 0.02, dim=0), torch.quantile(pc[::50], 0.98, dim=0)
    rgb = torch.zeros(flat.shape[0], 3, dtype=torch.uint8)
    rgb[ok] = (((pc - lo) / (hi - lo)).clamp(0, 1) * 255).to(torch.uint8)
    img = rgb.reshape(e.shape[0], e.shape[1], 3).permute(2, 0, 1).numpy()
    with rasterio.open(out / f"{name}_pca.png", "w", driver="PNG", width=img.shape[2],
                       height=img.shape[1], count=3, dtype="uint8") as dst:
        dst.write(img)
    print(f"wrote {out / f'{name}_pca.png'} and {name}_seams.csv")


def main() -> None:
    p = argparse.ArgumentParser(description="Clay v1.5 patch embeddings (decision 003, #25).")
    p.add_argument("--fire", choices=list(ALL_FIRES))
    p.add_argument("--years", type=int, nargs="+")
    p.add_argument("--recipe", nargs="+", choices=["A", "B", "Epre", "Epost"], default=["A"],
                   help="Epre/Epost: Camp's event-timed pair (decision 016), both --years 2018.")
    p.add_argument("--step", type=int, default=64, help="Chip step in px; must divide 256 and be a multiple of 8.")
    p.add_argument("--batch", type=int, default=32, help="Chips per forward pass.")
    p.add_argument("--max-chip-rows", type=int, default=0, help="Smoke test: only the first N chip rows.")
    p.add_argument("--no-upload", action="store_true", help="Keep outputs on the VM (~/work/out).")
    p.add_argument("--fp32", action="store_true", help="Run the encoder in fp32 instead of bf16 autocast.")
    p.add_argument("--check-precision", action="store_true", help="Compare bf16 and fp32 tokens on the first batch.")
    p.add_argument("--manifest", action="store_true", help="Collect run records into clay_embeddings/manifest.csv.")
    p.add_argument("--check", action="store_true", help="Seam check + PCA quicklook of uploaded runs.")
    p.add_argument("--tag", default="", help="Suffix for the run name (comparison runs, e.g. _s128 with --no-upload).")
    args = p.parse_args()

    if args.manifest:
        manifest()
        return
    if args.check:
        for year in args.years:
            for recipe in args.recipe:
                check(f"{args.fire}_{year}_{recipe}{args.tag}", args.step)
        return
    if not (args.fire and args.years):
        p.error("--fire and --years are required")
    if CLAY_CHIP_PX % args.step or args.step % PATCH_PX:
        p.error("--step must divide 256 and be a multiple of 8")

    device = torch.device("cuda")
    meta = clay_metadata()
    enc = load_encoder(device)
    log.info(f"Clay v1.5 encoder loaded on {torch.cuda.get_device_name(0)}")
    for year in args.years:
        for recipe in args.recipe:
            run(args.fire, year, recipe, args, enc, meta, device)


if __name__ == "__main__":
    main()
