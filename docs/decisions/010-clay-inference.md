# 010: Clay inference: chip step, blending, precision, output format

**Status:** Accepted (2026-11-19)
**Date:** 2026-11-19 · **Issue:** #25 · **Amends:** 003

## Context

Decision 003 fixed Clay's inputs, the chip lattice (256 px chips from the image's upper-left pixel, the same for every year and recipe of a fire) and the token rules: patch tokens, outer ring dropped, overlapping chips blended. It left four things to #25: how far chips overlap, how overlapping views are combined, the numeric precision, and the output format. All four change every Clay number, and changing them later means re-running inference.

**Why overlap.** A ViT patch token depends on where the patch sits inside its chip, not only on the ground under it. Without overlap, neighbouring patches either side of a chip edge come from different chips at opposite positions, so the embedding map jumps every 2.56 km. DinoSats (geospatialml.com/posts/dinosats, DINOv3 ViT-L/16 on NAIP) measured this: going from 50% to 75% overlap cut the remaining chip-edge ripple 2.5–4×, and 87.5% did not help further. Between two runs shifted by half a step, agreement was r = 0.62 without overlap and 0.995 at 75% overlap with blending.

**Cost.** Chips for the 12 runs (Camp 2018/2019 × A/B; the other four fires pre/post × A):

| Step | Overlap | Views per patch | Chips | GPU time on an L4 (measured 21 ms/chip) |
|---|---|---|---|---|
| 256 px | 0% | 1 | 8,410 | ~3 min |
| 128 px | 50% | 4 | 32,508 | ~11 min |
| **64 px** | **75%** | **16** | **127,804** | **~45 min** |

**Measured on the VM (Camp 2018 A, smoke test, 2026-11-19):**
- The encoder weights (`model.encoder.*` in `clay-v1.5.ckpt`) load into `claymodel.model.Encoder` (large: dim 1024, depth 24, 16 heads) with a strict key match.
- bf16 autocast vs fp32: per-token cosine similarity median 0.9998, minimum 0.9976 (73 chips). Clay was trained with `precision: bf16-mixed` (`configs/config.yaml`).

**Measured on the four Camp runs (step 64, 2026-11-19):**

| Run | ms/chip (model) | Valid / NaN patches | Within-chip token cosine: median of per-chip medians (5–95%) | Median per-chip minimum |
|---|---|---|---|---|
| Camp 2018 A | 21 | 328,297 / 2,455 | 0.615 (0.390–0.786) | −0.174 |
| Camp 2018 B | 21 | 328,452 / 2,300 | 0.624 (0.407–0.791) | −0.181 |
| Camp 2019 A | 21 | 328,353 / 2,399 | 0.604 (0.416–0.774) | −0.172 |
| Camp 2019 B | 21 | 328,452 / 2,300 | 0.612 (0.425–0.779) | −0.160 |

- 2,300 NaN patches = the image's outer patch ring (never inside a kept 30 × 30 block); the rest of A's NaN patches are pixels with a masked band (below). Similarity is over chips without nodata patches (3,796–4,745 per run).
- **Within-chip similarity is far from 1** (Clay v0: ≥ 0.999). Even the most uniform chip has a minimum ≤ 0.36. Clay v1.5 patch tokens carry local information, not mostly chip context.
- **All 12 runs** (2026-11-19): 21 ms/chip on every run; 1.23 h of VM in total, about $0.90 including disk (#25). Nodata patches (any band = 0): Marshall 2020 / 2022 4,759 / 1,722 (the swath-edge wedge), Creek 2019 / 2021 949 / 46, Dixie 717 / 431, Hermits Peak 51 / 5, Camp A 156 / 101, Camp B 0. Seam ranges at 64 px: Creek 2021 and Hermits Peak 2021 ≤ 0.002; Marshall up to 0.016 by row, but highest at the chip boundary (a seam dips there) and only 28 step periods over a street grid.
- **Seams.** Mean cosine similarity between adjacent patches, by position within the chip step (Camp 2018 A, `--check`): at a 64 px step it varies by 0.004 (columns) and 0.003 (rows) around 0.76, with no dip at the chip boundary. At a 128 px step (comparison run, not kept) it varies by 0.015 and 0.011, lowest at the chip boundary: a seam pattern 3.5× stronger, in line with DinoSats. The two maps agree per patch at cosine median 0.993 (5th percentile 0.991). PCA quick-looks (`results/clay_checks/`, from `--check`) show no chip grid; the 2019 map shows the Camp burn scar.
- The export masks bands individually (`spectral(...).max(1)` then `unmask(0)` in `export_s2_clay.py`), so a pixel can have one band 0 and the rest valid. Camp 2018 A has 167 such pixels (blue 85, nir 44, green 31, red 7) and none with all bands 0; they make 156 patches NaN (2019 A: 99).

## Decision

| Rule | Value |
|---|---|
| Chip step | **64 px** (8 patches): 75% overlap, about 4 × 4 = 16 chips per patch |
| Kept tokens | The inner 30 × 30 patch tokens of each chip (outer ring dropped, as in 003) |
| Blend | Weighted mean of all views of a patch, separable Hann weights `w(t, u) = sin²(π t / 31) · sin²(π u / 31)` for token row t and column u, 0…31. The weight is 0 on the dropped ring and highest at the chip centre. Divide by the summed weights |
| Precision | **bf16 autocast** for the encoder (as trained); tokens accumulated in fp32; stored as float16 |
| Nodata pixel | **Any** spectral band = 0 (the export masks bands individually, so a 0 in one band is a missing value, not a dark pixel). Filled with the band mean before normalising, and its patch is dropped (003) |
| Model | `claymodel.model.Encoder` at Clay commit `f14e698`, weights from `made-with-clay/Clay` `v1.5/clay-v1.5.ckpt` (revision `70200eb`, sha256 `21432069…98d0`), `mask_ratio = 0`, `shuffle = False` (tokens in row-major patch order) |
| Output | Zarr v3 group per fire-year-recipe, `gs://geo-embeddings-clay-usw1/clay_embeddings/{fire}_{year}_{recipe}.zarr`: `embedding` (rows, cols, 1024) float16, NaN where no valid patch; `qa` (rows, cols) float32, the band-11 mean over the patch (`clear` fraction for A, mean `n_obs` for B); `n_views` (rows, cols) uint8. Attributes: CRS, 80 m transform at the image origin, method and versions. Patch (i, j) covers image pixels 8i…8i+7, 8j…8j+7. Per run also `{name}.json` (run record) and `{name}_token_similarity.csv`; `manifest.csv` lists all runs |
| Environment | `scripts/clay_vm/setup.sh` + `requirements.txt` (Python 3.12, torch 2.9.1 + CUDA 12.8) on a `g2-standard-4` + L4 VM made by `scripts/clay-vm` |

## Alternatives considered

- **128 px step (50% overlap).** A quarter of the compute, but each patch has only 2 views per axis, and the Camp comparison run leaves a seam pattern 3.5× stronger than 64 px (Context). At 21 ms/chip, 64 px costs about $0.50 more in total.
- **No overlap.** Visible 2.56 km seams; ruled out by 003.
- **Uniform average instead of Hann weights.** Gives views near chip edges as much weight as central ones, which is what the blending is meant to avoid.
- **fp32.** About 2× slower, and not how Clay was trained; bf16 and fp32 tokens agree to cosine 0.9998.
- **Nodata = all bands 0.** Would keep pixels with a masked band, whose 0 would enter the encoder as an extreme value (e.g. blue: (0 − 1105) / 1809 = −0.61 σ, at one pixel only). Dropping them costs 156 of 330,752 Camp patches (0.05%).
- **GeoTIFF output.** A 1,024-band raster: float16 is native only in GDAL ≥ 3.11 (float32 doubles the size to ~36 GB); reading one patch's full vector is slow unless written pixel-interleaved; the QA layer needs a second file. Zarr keeps all 1,024 values of a block together, compresses float16, holds the QA layers and attributes in one store, and #26 can read it in parts. Comparison table on #25 (comment of 2026-11-19).
- **Class token.** One vector per 2.56 km chip; too coarse for 480 m tiles (003).

## Consequences

- #26 reads Zarr (`zarr` ≥ 3) and pools 80 m patches onto the a480 grid; about 36 patches per tile. It should count valid patches per tile (NaN patches are nodata) and can use `qa` and `n_views`.
- The outermost patch ring of each image is never inside a kept 30 × 30 block, so it is NaN. It lies in the 2.56 km margin outside the grid ring.
- Marshall's NW margin and any pixel with a masked band give NaN patches; Camp 2018 A has 156.
- The within-chip similarity result goes to #23. Low similarity means v1.5 tokens carry local detail, not only chip context.
