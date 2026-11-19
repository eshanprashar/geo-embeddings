# 008: TESSERA dataset: v1.1 "dclimate", streamed from the Zarr store

**Status:** Accepted (2026-11-19)
**Date:** 2026-11-18 · **Issue:** #21

## Context

geotessera 0.11 (October 2026; we pinned 0.7.5) reads TESSERA embeddings from a public Zarr store, one array per UTM zone, over anonymous HTTPS. The NPY tile API that the 500 m pipeline used is deprecated, and the raw tiles from that run are gone (`data/raw/tessera_tiles/` is empty; the VM that held them was retired). #21 therefore streams from the Zarr store, and has to choose which dataset to read.

The store publishes several **datasets**: separate inference runs of the TESSERA model. geotessera's own docs say embeddings from different datasets do not interoperate.

| Dataset | Store path | geotessera's label | Model / build | Years |
|---|---|---|---|---|
| v1.0 "vultr" | `zarr/v1` | Legacy model | `model/1.0`, build 0.9.1 | 2017–2025 |
| **v1.1 "dclimate"** | `zarr/v1.1-dclimate` | Complete global run (0.11 default for streamed reads) | `model/1.1`, checkpoint `tessera_v1_1_aws_encoder.pt`, build 0.10.3 | 2017–2025 |
| v1.1 "cambridge" | `zarr/v1.1` | Cambridge test run | `model/1.1` | not checked |
| v2 betas | `zarr/v2-2B-L~beta*` | v2 beta | v2 | not checked |

Measured in #21 (2026-11-18):

- **Coverage.** v1.0 and v1.1 dclimate both return valid embeddings at 6 random grid tiles in each of the 40 fire-years (5 fires × 2017–2024).
- **Which dataset the old results used.** For 4 random legacy Camp 2018 tiles (`{fire}_tessera_2018_500.parquet`), the median embedding recomputed from v1.0 matches the stored one at cosine similarity ≥ 0.9999 (max abs difference 0.05–0.13, from edge pixels). From v1.1 the cosine similarity is −0.09 to 0.02. **The legacy 500 m TESSERA files are v1.0**, and v1.1 is an unrelated feature space.
- **Cost.** v1.1 at every fire-year (44) read 156 GB in 2.1 h; v1.0 at the 10 primary-pair fire-years read 35 GB in 0.4 h (21–22 MB/s on the Mac). Outputs are 0.7 GB and 0.2 GB of parquet.
- **Gaps.** v1.1 has pixels without an embedding (non-finite scale), almost all in 2017: Creek 1.64 M pixels (80% of tiles ≥ 90% full), Dixie 1.27 M (94%, 9 tiles empty), Hermits Peak 0.74 M (90%), Camp 0.12 M (97%). From 2018 on, every fire-year has ≥ 99% of tiles ≥ 90% full (lowest: Camp 2019, 99.0%). v1.0 misses at most 45 pixels in any fire-year. No primary pair uses 2017; Camp's 2017 sensitivity pairs need the coverage filter.

## Decision

| Rule | Value |
|---|---|
| Headline TESSERA dataset | **v1.1 "dclimate"** (`zarr_store_url("v1.1", "dclimate")`), every fire and every year 2017–2025 the store holds |
| Output | `data/processed/tessera/{fire}_{year}_a480.parquet` (contract of 001 + 005) |
| Comparison dataset | **v1.0 "vultr"**, primary-pair years only, in `data/processed/tessera_v1/{fire}_{year}_a480.parquet`. Used to split the change in r from the 500 m results into grid + reducer (v1.0 on a480) and model (v1.1 vs v1.0); not a headline product |
| Pinning | `TESSERA_PRODUCTS` in `src/constants.py` maps each output directory to its (version, variant). Each parquet's schema metadata records version, variant, store URL, model, build and geotessera version |
| Mixing | Never compute a distance between embeddings from two datasets, and never mix datasets across the years of one product |
| Invalid pixels | Non-finite scale (NaN: water or no source data; +inf: never written) or an all-zero vector. Dropped before the accumulators |

## Alternatives considered

- **v1.0 only.** Same model as the 500 m results, so the old-to-new change in r isolates the grid fix and the reducer change. Lost because geotessera labels it the legacy model, and the poster should benchmark the current published TESSERA. Kept as the comparison dataset instead, which gives the same separation at about 35 GB extra.
- **v1.1 only.** The cheapest. Lost because the old-to-new change in r would mix three things (grid, median → mean, model) with no way to tell them apart.
- **v1.1 "cambridge".** A test run; geotessera's NPY tiles default to it. Not complete globally.
- **v2 betas.** Beta, and a different model generation from the TESSERA paper the poster cites.
- **Re-download NPY tiles and keep the 0.7.5 pipeline.** Needs ~200 GB of storage and the Mac-to-VM transfer that the streamed reads avoid, and reads a deprecated API.

## Consequences

- TESSERA results on the a480 grid are not comparable with the 500 m TESSERA results tile by tile (001) **or** in feature space: the model changed too.
- **The grid, not the model, explains the old low TESSERA r.** Pearson r of primary-pair cosine distance against tile dNBR median, on the tiles that touch the perimeter (the subset the 500 m r used), restricted to tiles every product covers ≥ 90% and MTBS ≥ 90%:

  | Fire | Pair | n | 500 m TESSERA (v1.0, misregistered, median) | a480 v1.0 | a480 **v1.1** | a480 AlphaEarth (500 m) |
  |---|---|---|---|---|---|---|
  | Camp | 2018→2019 | 2,980 | 0.871 | 0.921 | **0.930** | 0.881 (0.880) |
  | Creek | 2019→2021 | 7,235 | 0.779 | 0.915 | **0.910** | 0.723 (0.722) |
  | Dixie | 2020→2022 | 18,104 | 0.548 | 0.887 | **0.888** | 0.842 (0.841) |
  | Hermits Peak | 2021→2023 | 6,743 | 0.750 | 0.811 | **0.840** | 0.838 (0.841) |
  | Marshall | 2020→2022 | 171 | 0.198 | 0.257 | **0.308** | 0.245 (0.194) |

  AlphaEarth, whose 500 m grid was always registered with MTBS, reproduces its old r to ±0.003 at the four large fires, so the subset is like-for-like. Re-gridding the same v1.0 model (with the mean in place of the median) lifts Dixie from 0.55 to 0.89 and Creek from 0.78 to 0.92; moving to v1.1 then changes r by −0.005 to +0.05. Over the whole 2 km ring, v1.1 r is 0.938 (Camp), 0.930 (Creek), 0.894 (Dixie), 0.853 (Hermits Peak) and 0.188 (Marshall) against dNBR median. Full table: `results/a480_checks/severity_r.csv` (Pearson and Spearman, dNBR mean and median, both subsets).
- #28–#32 use `tessera/` (v1.1). `tessera_v1/` exists only for the primary pairs and only for the comparison in #21's PR.
- When geotessera publishes a new dataset, it is a new product directory and a new decision, not a silent re-run.
