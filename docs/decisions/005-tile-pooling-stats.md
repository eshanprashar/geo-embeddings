# 005: Tile pooling statistics: std, min and max alongside the mean

**Status:** Accepted (2026-11-15)
**Date:** 2026-11-15 · **Issue:** #38 · **Amends:** 001 (output contract). Does not supersede it.

## Context

A 480 m tile holds about 2,304 native 10 m embedding pixels (about 256 Landsat pixels, about 36 Clay patches), and the analysis needs one row per tile. Reducing a set of pixel vectors to one fixed-length vector is **pooling**. Decision 001 pools with the unweighted mean only. The mean keeps the centre of the pixel distribution and drops its spread and extremes. A tile that is uniformly moderate and a tile that is half high-severity, half unburned can have the same mean.

Corley, Robinson, Becker-Reshef and Lavista Ferres, *From Pixels to Patches: Pooling Strategies for Earth Embeddings* (arXiv 2603.02080, ICLR 2026 ML4RS workshop; cited in Stewart et al., arXiv 2608.03410, §5) compare 11 training-free pooling methods on EuroSAT with AlphaEarth, TESSERA and OlmoEarth embeddings. Pooling is per channel (per dimension), and multi-statistic methods concatenate the statistics. Table 1, linear probe, averaged over encoders:

| Pooling (paper's name) | What it stores | Spatial-split accuracy | Gap, random → spatial |
|---|---|---|---|
| Mean | mean | 87.3 | 8.8 pp |
| Mean+Std | mean, std | 89.7 | 6.9 pp |
| Median+IQR | median, IQR | 89.5 | n/a |
| Percentiles | 5 quantiles | 91.3 | n/a |
| Mean+Max | mean, max | 91.8 | 4.6 pp |
| **Stats** | **min, max, mean, std** | **93.0** | **3.8 pp** (−57% vs mean) |
| Covariance | upper triangle of the D × D covariance | 92.8 | 4.3 pp |

The paper recommends "mean as a baseline" and stats pooling "as the default". Its headline (gap cut by over 50%, up to 6% on spatial splits) comes from stats pooling, not from Mean+Std. The evidence is from land-cover classification, not burn severity, so whether the extra statistics help here is an open question for the analysis. Computing them during the re-extractions (#20, #21, #26) costs little. Adding them later means re-running every export.

Measured in #20 (comment on #38): Earth Engine's `ee.Reducer.stdDev()` is the **population** std. On an NDVI tile with identical pixels on both sides it matched numpy `ddof=0` to 5e-16 and differed from `ddof=1` by 2e-4.

## Decision

### Rules at a glance

| Rule | Value | Used by |
|---|---|---|
| Statistics stored | Per-dimension **mean** (001), **std**, **min**, **max**, plus `n_pixels` | #20, #21, #26 |
| Embedding columns | `embedding` (001, unchanged), `embedding_std`, `embedding_min`, `embedding_max`: float32 list columns, same length as `embedding` | #20, #21, #26 |
| NDVI columns | `ndvi` (001, unchanged), `ndvi_std`, `ndvi_min`, `ndvi_max`: float | #20 |
| Pixels | Exactly the pixels of the mean: valid native pixels whose centres fall in the tile, unweighted | all |
| Std | **Population std** (`ddof=0`) | all |
| Nulls | `n_pixels == 0`: every value null. `n_pixels == 1`: std null; min = max = mean | all |
| Use in analysis | Optional, decided by the analysis issues. The mean stays the input to cosine distance | #28–#31 |

### Columns

The output contract in 001 is unchanged apart from three extra value columns per product. Path, one row per grid tile, `fire_key, year, tile_id, n_pixels`, the unweighted centre-in assignment and the `embedding` / `ndvi` mean columns all stay as they are.

| Product | Columns after `n_pixels` |
|---|---|
| AlphaEarth, TESSERA, Clay | `embedding`, `embedding_std`, `embedding_min`, `embedding_max` (each a float32 list of length 64 / 128 / 1024) |
| NDVI | `ndvi`, `ndvi_std`, `ndvi_min`, `ndvi_max` |

Element `k` of `embedding_std` is the std of dimension `k` across the tile's pixels. Std, min and max are taken across **pixels in space**. For NDVI, each pixel is already a Jun–Sep median composite (decision 006), so `ndvi_std` is spatial spread, not seasonal spread.

Per-dimension std, min and max are **features, not embeddings**. A vector of per-dimension maxima is not the embedding of any pixel, so never take cosine distances on them.

### Why these four: they are mergeable

Mean, std, min and max can each be built from small running totals, and partial totals from separate pieces of data combine exactly into the totals for the whole:

| Kept per tile while scanning pixels | Merging two partial results |
|---|---|
| `n` (count) | add |
| `S1 = Σx`, `S2 = Σx²` (float64) | add |
| `min`, `max` | elementwise min / max |

From these: `mean = S1/n`, `std = sqrt(max(S2/n − mean², 0))`.

Being mergeable is what makes three things in this project work:

1. **Streaming with bounded memory.** TESSERA (#21) reads one ~50 MB source tile at a time. A grid tile that straddles two source tiles merges its totals and never needs its pixels in memory together.
2. **Parallel work.** Source tiles, Earth Engine chunks or Clay batches can run in separate processes or tasks and be combined at the end in any order. Earth Engine parallelises its fast reducers internally for the same reason.
3. **Coarser levels without re-reading pixels.** A coarser tile's statistics (e.g. 480 m from 240 m or 30 m children, or a region from its 480 m tiles) come from its children's stored `n`, mean, std, min and max:
   - `n = Σ nᵢ`
   - `mean = Σ nᵢ·meanᵢ / n`
   - `E[x²] = Σ nᵢ·(stdᵢ² + meanᵢ²) / n`, so `std = sqrt(E[x²] − mean²)`
   - `min = min(minᵢ)`, `max = max(maxᵢ)`

   When merging, treat a child's null std as 0 if `nᵢ == 1`, and skip children with `nᵢ == 0`. This is exact only because std is the population std. A sample std would need converting first.

A median, IQR or percentiles do not have this property (see Alternatives).

### How each producer computes them

**Earth Engine (#20: AlphaEarth, NDVI).** One combined reducer, unweighted as a whole, so every statistic sees the same centre-in pixels as the mean:

```python
reducer = (
    ee.Reducer.mean()
    .combine(ee.Reducer.stdDev(), sharedInputs=True)
    .combine(ee.Reducer.minMax(), sharedInputs=True)
    .combine(ee.Reducer.count(), sharedInputs=True)
    .unweighted()
)
```

- Output properties are `{band}_mean`, `{band}_stdDev`, `{band}_min`, `{band}_max` and `{band}_count` for a multi-band image (AlphaEarth `A00_mean` … `A63_count`), and `mean`, `stdDev`, `min`, `max`, `count` for a single band (NDVI). Confirm the names on the first chunk before launching the rest.
- `.unweighted()` matters for min and max too. The default weighted mode includes boundary pixels whose centres lie outside the tile.
- Ingest sets `n_pixels` from the count columns and asserts that every band's count agrees. It sets std to null where `n_pixels < 2` (Earth Engine returns 0 at n = 1).
- Reduce in the native projection and scale, as in 001.

**TESSERA (#21) and Clay (#26).** Extend the per-tile accumulators that 001 already asks for (sums and counts across source tiles):
- Keep `n`, `S1` and `S2` in **float64** and `min` / `max` in float32, per tile and dimension.
- At the end compute mean and std as above, clamp a negative variance from rounding to 0, and cast to float32.
- A per-source-tile mean and M2 merged with Chan's parallel formula is an acceptable, more stable alternative. Either way the result must pass the check below.
- Clay's "pixels" are its ~36 patches per tile, assigned by patch centre. Its std, min and max come from far fewer samples than the 10 m products, so they are noisier.

**Check (each producer, before the full run).** On one full tile, compare mean, std, min and max with numpy on the same native pixels (`np.std(..., ddof=0)`). They must match to float32 precision (relative 1e-6). Report the tile and the maximum difference in the issue.

### Size cost

Value columns grow to **4× the mean-only size**. Float32, before parquet compression (embeddings compress poorly):

| Product | Per tile (mean → all four) | Dixie, per year | All five fires (48,919 tiles), all years |
|---|---|---|---|
| AlphaEarth (64-d) | 256 B → 1.0 KB | 6 → 25 MB | 100 → 401 MB (8 years) |
| TESSERA (128-d) | 512 B → 2.0 KB | 13 → 51 MB | 200 → 801 MB (8 years) |
| Clay (1024-d) | 4.1 → 16.4 KB | 101 → 405 MB | 0.4 → 1.6 GB (2 primary years) |
| NDVI | negligible | negligible | negligible |

**Earth Engine limits (`docs/gotchas.md`).**
- *10 MB request payload:* unchanged. The payload is the computation graph plus the tile polygons, and the reducer adds a few hundred bytes. #20 measured one Dixie chunk at ~2 MB with mean + std + count. Chunking (5 × 5,000 tiles at Dixie) is unchanged.
- *"Computed value is too large":* all four reducers keep small fixed-size state per band (no pixel lists), so memory per tile grows by a constant, not with pixel count. #20 already runs mean + std + count. Run one full Dixie chunk with `minMax` added before launching the rest.
- *Export size:* an AlphaEarth CSV row goes from 128 value columns (mean, count) to 320 (5 × 64). A 5,000-tile chunk is about 30 MB of CSV. The number of export tasks does not change.

## Alternatives considered

- **Std only (the issue's original proposal).** Mean+Std gets about 40% of the paper's spatial accuracy gain and about 20% of its gap reduction. Min and max cost the same to compute and are just as mergeable. Rejected on 2026-11-15 in favour of the full stats set.
- **Median (or median + IQR, percentiles).** Not mergeable: the median of two medians is not the median of the union, so the producer has to hold every pixel value of a tile at once.
  - TESSERA: a grid tile can straddle TESSERA source tiles, so pixels would have to be buffered across source tiles or spilled to disk and grouped. Holding all of Dixie is about 24,700 tiles × 2,304 pixels × 128 dimensions × 4 B ≈ 29 GB. Estimated half a day to a day of extra work on the VM pipeline.
  - Earth Engine: `ee.Reducer.median()` is one line, but it holds pixel values per tile (more memory, risking "Computed value is too large" and smaller Dixie chunks). Above a threshold of raw values it also approximates the median from a histogram.
  - Coarser levels could not be derived from finer ones, so each level of the multi-scale panel would need its own pass over raw pixels.
  - Evidence: Median+IQR (89.5) is no better than Mean+Std (89.7), and percentiles (91.3) are below stats (93.0).
  - Adding it only where it is cheap (Earth Engine, Clay) would give TESSERA a different feature set, which undermines the like-for-like benchmark.

  Rejected on 2026-11-15.
- **Covariance pooling.** Best on two encoders in the paper, but D(D+1)/2 values per tile: 2,080 for AlphaEarth and about 525,000 for Clay. Out of scope.
- **Sample std (`ddof=1`).** Earth Engine returns the population std, and the population std merges exactly across pieces. A sample std can be derived as `std·sqrt(n/(n−1))` if an analysis wants it.
- **Add the statistics later if the analysis needs them.** That needs a full re-export of every product and fire-year, during the crunch.

## Consequences

- #20, #21 and #26 write the three extra columns per product, run the one-tile check, and report it. #20's mean-only run is re-ingested with them.
- 001's rule "unweighted mean of native pixels" now reads "unweighted mean, std, min and max of the same native pixels". Everything else in 001 stands.
- Readers that select columns by name are unaffected. Code that assumes `embedding` is the only list column must select it explicitly.
- Analysis issues decide whether to use the statistics, e.g. mean-only against mean + stats as features in decision 004's PCA + linear model under spatial block CV. More features per tile means more risk of overfitting on small fires (Marshall has 108 inside tiles), so compare against mean-only rather than replacing it.
- Std, min and max are features. Cosine distance stays on the mean.
- Coarser levels come from finer ones with the merge rules above. For the multi-scale panel (30 / 120 / 240 / 480 m), extracting once at the finest level gives every coarser level without another pass over raw pixels. The 480 m files cannot produce the finer levels.
