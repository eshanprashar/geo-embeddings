# geo-embeddings

Benchmarking foundation-model embeddings of the land surface (AlphaEarth, TESSERA; Clay planned) for wildfire burn severity and recovery, validated against MTBS. Five US fires (Camp, Creek, Dixie, Marshall, Hermits Peak), annual embeddings 2017–2024.

## Data flow

Every table in the project is keyed on **`tile_id`**, a cell in a 500 m grid built per fire. Ingest turns each data source into one row per tile per year; analysis is joins on `tile_id`.

```mermaid
flowchart TD
    subgraph S0["0 · Geometry (once per fire)"]
        SHP[("MTBS perimeter shapefile")] --> CFG["create_fire_geos.py"]
        CFG --> PERIM["{fire}_perimeter.geojson"]
        CFG --> BBOX["{fire}_bbox.geojson<br/>perimeter + 2 km buffer"]
    end

    subgraph S1["1 · Ingest (per fire × year)"]
        PERIM --> AEX["extract_ae_embeddings.py<br/>grid in degrees · GEE reduceRegions<br/>median of 10 m pixels per tile"]
        AEX -->|"GeoJSON / chunked CSV via Drive"| AEI["ingest_alphaearth.py"]
        GRID[("processed/grid/{fire}_a480<br/>canonical grid, decision 001")] --> TEX["extract_tessera_embeddings.py<br/>streamed Zarr store, geotessera 0.11<br/>mean / std / min / max of 10 m pixels per a480 tile"]
        PERIM --> NDX["export_ndvi.py<br/>grid in degrees · Landsat 8/9 Jun–Sep<br/>median of 30 m pixels per tile"]
        NDX -->|"CSV via Drive"| NDI["ingest_ndvi.py"]
    end

    AEI --> PAE[("processed/alphaearth/<br/>64-d embedding per tile")]
    TEX --> PTE[("processed/tessera/{fire}_{year}_a480<br/>128-d embedding per tile")]
    NDI --> PND[("processed/ndvi/<br/>ndvi_median per tile")]

    subgraph S2["2 · Labels (once per fire)"]
        MTBSR[("MTBS dNBR / RdNBR / dnbr6<br/>30 m GeoTIFFs")] --> ZS["zonal_severity.py"]
        PAE -.->|"borrows AE tile grid"| ZS
        ZS --> SEV[("interim/mtbs/<br/>severity per tile")]
    end

    subgraph S3["3 · Analysis"]
        CD["cosine_distance.py<br/>pre → post year pair"] --> COS[("interim/{model}/{fire}_cosine.parquet")]
        COS --> CORR["correlate.py<br/>Pearson / Spearman vs dNBR"]
        SEV --> CORR
        CORR --> CJ[("results/{fire}_{model}_correlation.json")]
        RT["recovery_trajectory.py<br/>baseline → every year"] --> REC[("interim/{model}/{fire}_recovery.parquet")]
        REC --> RC["recovery_comparison.py<br/>vs ΔNDVI, by severity class"]
        SEV --> RC
        CJ --> VIZ["visualize.py"]
        VIZ --> FIG[("results/figures/")]
        RC --> FIG
    end

    PAE --> CD
    PTE --> CD
    PAE --> RT
    PTE --> RT
    PND --> RC
```

## From fire perimeter to tiles

![From perimeter to 500 m tiles](assets/tile_grid.png)

*Regenerate with `python src/analysis/plot_tile_grid.py`.*

1. **Perimeter.** `create_fire_geos.py` pulls one fire's polygon out of the MTBS shapefile and writes `{fire}_perimeter.geojson`. It also writes a bbox buffered 2 km, which is used **only** to decide which TESSERA tiles to download — not for the analysis grid.
2. **Grid.** Each extractor lays a regular 500 m grid whose origin is the lower-left corner of the perimeter's bounding box, then keeps every cell that **touches** the perimeter. Edge cells are therefore partly outside the fire. `tile_id = {fire}_500_{col}_{row}`.
3. **Aggregate.** All native pixels falling in a cell are reduced to one value per cell: the per-dimension median of the embedding vectors, the median NDVI, the median dNBR/RdNBR, and the modal dnbr6 class.

```
one 500 m tile
┌──────────────────────────────┐
│ 50 × 50 = 2,500  10 m pixels │  AlphaEarth, TESSERA  → median → 1 vector
│ ~17 × 17 ≈ 278   30 m pixels │  Landsat NDVI, MTBS   → median / mode → 1 value
└──────────────────────────────┘
```

| Layer | Native pixel | Pixels per 500 m tile | Values | Time step | Aggregation |
|---|---|---|---|---|---|
| AlphaEarth | 10 m | 2,500 | 64-d, unit length | annual | median (GEE `reduceRegions`, `scale=10`) |
| TESSERA | 10 m | 2,500 | 128-d | annual | median of non-zero pixels |
| Clay (planned) | 10 m input; one token per patch | ~39 at 80 m patches | model-dependent | per scene | not yet implemented |
| NDVI (Landsat 8/9) | 30 m | ~278 | 1 | Jun–Sep median | median (`scale=30`) |
| MTBS dNBR / RdNBR / dnbr6 | 30 m | ~278 | 1 | per fire | median; mode for dnbr6 |

Clay's patch size should be checked against the model card before relying on the 80 m figure.

## Known issues

- **TESSERA uses a different grid.** AlphaEarth, NDVI and MTBS share the degree-based grid. TESSERA's grid is in UTM metres. The same `tile_id` covers a different footprint in each: median offset is 136–656 m depending on the fire, up to 2.5 km on Dixie. `zonal_severity.py` takes its grid from the AlphaEarth parquet, so TESSERA results are currently compared against severity from shifted footprints. Fix pending: a single shared grid in `utils.py`.
- **No unburned controls outside the perimeter.** Only cells touching the perimeter are kept, so "unburned" means MTBS class *Unburned to Low* inside the fire.
- `src/run_rq1.py` is a stub. Run the steps individually.

## Running the pipeline

Run from the project root; analysis scripts resolve `data/` and `results/` against the working directory.

```shell
poetry install --with dev

# 0 · Geometry
python src/data/create_fire_geos.py

# 1 · Ingest — AlphaEarth (GEE → Drive; download exports into data/raw/alphaearth/)
python src/data/extract_ae_embeddings.py camp_fire
python src/data/ingest_alphaearth.py --input-dir data/raw/alphaearth --output-dir data/processed/alphaearth

# 1 · Ingest — TESSERA on the a480 grid (streamed; no tile downloads)
python src/data/extract_tessera_embeddings.py --staging --check-tile auto   # → data/interim/a480_staging/tessera/
python src/analysis/check_a480.py --staging                                 # then copy into data/processed/tessera/

# 1 · Ingest — NDVI (GEE → Drive; download exports into data/raw/ndvi/)
python src/data/export_ndvi.py --fire camp_fire
python src/data/ingest_ndvi.py --input-dir data/raw/ndvi --output-dir data/processed/ndvi

# 2 · Labels (MTBS severity rasters go in data/raw/mtbs_fire_severity/{event_id}/)
python src/analysis/zonal_severity.py --all

# 3 · Analysis
python src/analysis/cosine_distance.py --all --model alphaearth --sensitivity
python src/analysis/correlate.py --all --model alphaearth tessera
python src/analysis/recovery_trajectory.py --all --model alphaearth tessera
python src/analysis/recovery_comparison.py --all --model alphaearth tessera --plot --by-severity
python src/analysis/visualize.py
```

Every analysis step caches its output and skips work that already exists; pass `--force` to recompute.
