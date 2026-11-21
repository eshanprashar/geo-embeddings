# Held-out fires: prior work and candidate screen

**Date:** 2026-11-20 to 2026-11-21 · **Issue:** #80 · **Decision:** [014](../../decisions/014-held-out-fires.md)

This is the evidence behind decision 014. It records which US fires earlier foundation-model studies used, which large MTBS fires we screened, how each claim was checked, and where we disagreed with the first recommendation. The decision record holds the criteria, the choice and the evaluation rules. This file holds everything else.

## How the research was done

1. **Survey:** a research agent (Claude Opus 5.5) read the papers and datasets under "Sources", queried the MTBS ArcGIS service and ran one read-only Earth Engine query, on 2026-11-20. It changed no repo files.
2. **Orchestrator check:**
   - I spot-checked the agent's MTBS claims (assessment type, ignition date, acres, overlaps) against its raw query output, saved here. Every claim I checked matched.
   - I added the remaining Kamran et al. fires to the comparison.
   - I measured two overlaps from the MTBS perimeters on disk.
3. **Choice:** the user reviewed the 15-fire table in decision 014 on 2026-11-21. They chose Cameron Peak, Moose and Schneider Springs.

Raw files in this folder:
- `mtbs_large_fires.txt`: every MTBS wildfire of at least 40,000 acres with ignition 2017–2026, with assessment type and scene IDs (MTBS layer 62).
- `mtbs_overlaps.txt`: MTBS fires that intersect each candidate's perimeter from the pre year − 1 to the post year (layer 63). "Intersect" includes perimeters that only touch along an edge.

## Prior work

| Paper | Model(s) | Task | Fires used |
|---|---|---|---|
| Kamran, Kamran Habibkhani & Dorrani, "Reusable Change Signal: An Outcome-Blind Audit of Annual Earth Embeddings", NeurIPS 2026 REO-2 workshop | AlphaEarth displacement (TESSERA secondary). Baseline: **Sentinel-2 dNBR / dNDVI** | Within-fire Spearman against MTBS severity on H3 res-8 cells; pre = ignition year − 1, post = + 1 (our rule). Result: median ρ = 0.712, no consistent advantage over the S2 index baseline, same for TESSERA | 10 MTBS fires (`final_cohort.json`): Rhea OK 2018, Woolsey CA 2018, Hadweenzic River AK 2019, Walker CA 2019, Beachie Creek OR 2020, Sarpy MT 2020, Shovel Creek ID 2021, Black NM 2022, Double Creek OR 2022, York CA 2023 |
| Stark, Sopasakis & Hall, arXiv 2609.34602 | TESSERA v1.0, AlphaEarth (2022); against pre-fire-year S2 NDVI / NDMI / NBR summaries | Burned vs unburned, leave-one-fire-out. **No severity** | **No US fires:** Rhodes, Evros, Parnitha (GR 2023); Cáceres, Tenerife (ES 2023); Varnavas (GR 2024) |
| Knezevic, Atzberger, Feng, Pellegrini, Keshav & Coomes, arXiv 2609.25731 (**not** the TESSERA paper) | TESSERA, AlphaEarth | Burn-scar mapping, annual burned area, CA wall-to-wall, US → EU transfer, fire timing | HLS Burn Scars (CONUS 2018–21, 1,162 MTBS fires, unnamed); CA 2021 (37 MTBS fires, unnamed); 88 EU fires. Only the Lions Fire (CA) is named |
| TESSERA paper, Feng et al., arXiv 2506.20380 | TESSERA | Burned-area classification, MTBS labels | Two 15 × 15 km CA regions, 2020; only "the August fire" is named |
| Young & Keshav, arXiv 2610.32617 | TESSERA (some AlphaEarth) | Burn features against a dNBR reference | Dixie CA 2021 (screening); North Complex CA 2020, Caldor CA 2021, Mosquito CA 2022 (held out) |
| Seydi, arXiv 2509.07852 | AlphaEarth + Siamese U-Net | Burned-area mapping | Trained on MTBS "central United States" (not listed); tested on 17 European EMSR sites |
| Prithvi-EO-1/2.0 HLS Burn Scars | Prithvi | Burn-scar segmentation | CONUS 2018–2021, MTBS-derived masks, 804 scenes, no fire list |
| Prithvi-EO-2.0 burn-intensity dataset, arXiv 2412.02732 | Prithvi | 5-class severity, **BAER labels (not MTBS)** | 66 western-US fires from the chip filenames, e.g. Beachie Creek OR 2020, Cedar Creek WA 2021, Mangum AZ 2020, Cerro Pelado NM 2022, Badger ID 2020, Griffin AZ 2020, Green Ridge WA 2021, Dixie **ID** 2021, Buzzard NM 2018, Watson Creek OR 2018, Indian Ridge ID 2022, Bedrock OR 2023 |
| Clay docs, burn-scar notebook (`docs/clay-v0/partial-inputs.ipynb`) | Clay v0 | Embedding time series over a burn scar | Monchique, Portugal 2018 only |
| Klimas, Yocom, Murphy et al., Fire Ecology 21:8 (2025) | Hand-engineered features, random forest | Pre-fire dNBR prediction, Utah forests | Not listed (full text blocked); a search summary says 203 fires from 2002–2020. Unverified |
| Zhuang et al., arXiv 2608.12663 | AlphaEarth | Wildfire susceptibility | Victoria, Australia; no named fires |

**How often each US fire appears:**
- **Beachie Creek OR 2020** appears twice (Kamran; Prithvi burn-intensity). It is the only US fire in two independent studies.
- **Dixie CA 2021** appears once (Young & Keshav) and is already one of our five.
- Every other named fire appears once.
- **None of Camp, Creek, Marshall, Hermits Peak, Bootleg, Cameron Peak or East Troublesome appears in any foundation-model study found.**

**What this means for us:**
- Kamran et al. is the closest comparison: the same models, MTBS severity and our year-pair rule. Their baseline is a **Sentinel-2** index. Our decision 011 baseline is Landsat ΔNDVI, and #78 adds a same-scene S2 index, which puts our comparison on their footing.
- Stark et al. is burned vs unburned in Europe, so it is a weak comparison for our California severity results (decision 011 cites it next to Kamran; to soften in a later docs PR).

## Corrections found along the way

- **arXiv 2609.25731 is Knezevic et al., not the TESSERA paper (2506.20380).** `CLAUDE.md` cites 2609.25731 as "the TESSERA paper" for "E0 is the most informative year for TESSERA". To check and fix in a docs PR.
- **AlphaEarth 2025 embeddings exist.** The catalog page says availability ends 2025-01-01. A live query returned 11,078 images for 2025 against 11,073 for 2024, and the GCS readme says "2017 to 2025, inclusive". Fires from 2024 would be usable with a 2023 → 2025 pair, but our year span stays 2017–2024.

## Candidate screen

Assessment type, ignition and acres come from MTBS layer 62. "Overlap" is any MTBS fire intersecting the perimeter from the pre year − 1 to the post year (layer 63). Tree % is ESA WorldCover 2020 tree cover inside the perimeter; it postdates the 2018–2020 fires, so it understates their pre-fire forest. Ecosystem labels are general knowledge backed by those fractions. Containment dates were not verified.

### Screened by the survey

| Fire | St | Ignition | Acres | Ecosystem (tree %) | MTBS | Pair | Overlap | Prior work | Red flags |
|---|---|---|---|---|---|---|---|---|---|
| Beachie Creek | OR | 16 Aug 2020 | 194K | W. Cascades wet Douglas-fir / hemlock (93%) | Extended | 2019→2021 | Lionshead (touches; see below) | Kamran, Prithvi | Heavy private salvage logging in 2021, the post year |
| Riverside | OR | 8 Sep 2020 | 138K | W. Cascades conifer (96%) | Extended | 2019→2021 | none | none | Salvage logging on private land |
| Holiday Farm | OR | 8 Sep 2020 | 174K | W. Cascades conifer (95%) | Extended | 2019→2021 | Terwilliger 2018 (11K) | none | Private industrial salvage |
| Bootleg | OR | 6 Jul 2021 | 413K | E. Cascades ponderosa / lodgepole (76%) | Extended | 2020→2022 | Log 2021 (16K), small 2021 fires | none | > 150K acres of industrial private land, likely salvaged |
| Cedar Creek | OR | 1 Aug 2022 | 136K | High Cascades lodgepole / hemlock (92%) | Extended | 2021→2023 | Kwis 2021 (1.6K) | none | Burned into Oct–Nov; smoke in 2022 |
| **Schneider Springs** | WA | 4 Aug 2021 | 115K | E. Cascades dry mixed conifer (92%) | Extended | 2020→2022 | none | none | none found |
| Cedar Creek | WA | 8 Jul 2021 | 59K | Methow mixed conifer (91%) | Extended | 2020→2022 | none (Cub Creek 2 adjacent) | Prithvi | Smallest |
| **Cameron Peak** | CO | 13 Aug 2020 | 209K | Front Range lodgepole / spruce-fir (86%) | Extended | 2019→2021 | none | none | Beetle-killed stands; burned into December |
| East Troublesome | CO | 14 Oct 2020 | 194K | Lodgepole / spruce-fir (73%) | Extended | 2019→2021 | none | none | Same region as Cameron Peak |
| Mullen | WY | 17 Sep 2020 | 180K | Medicine Bow lodgepole (71%) | Extended | 2019→2021 | Badger Creek 2018 (21K) | none | Partial re-burn of a 2018 scar |
| East Fork | UT | 21 Aug 2020 | 106K | Uinta lodgepole / spruce-fir (70%) | Extended | 2019→2021 | none | none | none found |
| **Moose** | ID | 17 Jul 2022 | 142K | N. Rockies Douglas-fir / lodgepole (78%) | Extended | 2021→2023 | none | none | none found |
| Boundary | ID | 10 Aug 2021 | 98K | Frank Church mixed conifer (64%) | Extended | 2020→2022 | none | none | Wilderness; likely 2000s re-burn |
| Trail Creek | MT | 8 Jul 2021 | 62K | Big Hole conifer (91%) | Extended | 2020→2022 | none | none | none found |
| Mangum | AZ | 8 Jun 2020 | 72K | Kaibab ponderosa / mixed conifer (68%) | Extended | 2019→2021 | Rx burns 2019, 2021 | Prithvi | Prescribed burns in the window |
| Black | NM | 14 May 2022 | 328K | Gila ponderosa / mixed conifer (75%) | **Initial** | 2021→2023 | none | Kamran | Post scene Jul 2022 |
| Telegraph | AZ | 4 Jun 2021 | 187K | Chaparral / oak (shrub 74%) | Extended | 2020→2022 | Mescal 2021 (79K), Habanero 2020 | none | Mostly shrub |
| Rejected outright: Cerro Pelado NM 2022 (46K, Initial), Bush AZ 2020 and Bighorn AZ 2020 (Initial, desert / shrub), Shovel Creek ID 2021 (Initial, 78% grass), Double Creek OR 2022 (55% grass) | | | | | | | | | |

Fires from 2024, usable only if the year span is extended to 2025 (all Extended): Red Rock ID (88K, 86% tree, no overlap), Falls OR (150K, 72%), Elk WY (99K, ignited 27 Sep), Rail Ridge OR (181K, 43%), Lava ID (87K; 2022 Four Corners overlap).

### Added by the orchestrator: the rest of Kamran et al.'s cohort

| Fire | St | Ignition | Acres | Ecosystem | MTBS (scenes) | Our pair | Note |
|---|---|---|---|---|---|---|---|
| Woolsey | CA | 8 Nov 2018 | 98K | Chaparral / coastal sage, Santa Monica Mountains | Initial (Dec 2017 / Dec 2018) | 2018→2019 | Winter scenes; structure loss at the urban edge |
| Walker | CA | 4 Sep 2019 | 59K | Northern Sierra mixed conifer (Plumas NF) | Extended (Jul 2019 / Jul 2020) | 2018→2020 | 8% of its area is inside Dixie 2021 (measured below) |
| Hadweenzic River | AK | 22 Jun 2019 | 57K | Interior boreal black spruce | Extended (Jul 2018 / Jul 2020) | 2018→2020 | Outside the CONUS grid (EPSG:5070) |
| Rhea | OK | 12 Apr 2018 | 278K | Mixed-grass prairie / shrub | Initial (Apr 2017 / Apr 2018) | 2017→2019 | Spring scenes; grass regrows within months |
| Sarpy | MT | 2 Sep 2020 | 52K | Grassland / ponderosa savanna, SE Montana | Initial (17 Aug / 6 Sep 2020) | 2019→2021 | Post scene four days after ignition |
| York | CA | 28 Jul 2023 | 95K | Mojave desert shrub / Joshua tree | Initial (Jul / Aug 2023) | 2022→2024 | Desert |

## Overlaps measured by the orchestrator

These come from MTBS perimeters (`data/raw/fire_perimeters/mtbs_perimeter_data/mtbs_perims_DD.shp`), projected to EPSG:5070, on 2026-11-21:

| Pair | Result |
|---|---|
| Beachie Creek ∩ Lionshead (both Aug 2020) | 0.000 of Beachie's area. They **touch** along an edge, they don't overlap. The survey's "overlap" meant intersection. |
| Riverside to Beachie Creek | 3.9 km apart, no overlap |
| Walker 2019 ∩ Dixie 2021 | 0.08 of Walker's area is inside Dixie's perimeter |

```python
p = gpd.read_file("data/raw/fire_perimeters/mtbs_perimeter_data/mtbs_perims_DD.shp").to_crs(5070)
# select by Incid_Name and ignition year, then: a.intersection(b).area / a.area, a.distance(b)
```

## Salvage logging (why Beachie Creek, Riverside, Holiday Farm and Bootleg were set aside)

After the 2020 Oregon fires, owners of private timberland salvage-logged burned stands quickly, mostly in 2021. They clear-cut the standing dead trees, piled the slash, built roads and replanted. On federal land, logging was limited mostly to roadside hazard trees. For a 2020 fire, 2021 is our post year, so:

1. **Embedding change exceeds fire change on logged land.** A moderate-severity stand that was then clear-cut looks like bare ground, which adds scatter at low and moderate severity. At high severity there is less left to cut.
2. **The target is affected only partly, depending on timing.** MTBS's post scene for Beachie Creek is 10 Aug 2021. Logging before that date is in dNBR too; logging after it is not, but the annual AlphaEarth and TESSERA embeddings see it.
3. **The products are affected unequally.** Clay's scene is matched to MTBS's date, so it sees roughly what dNBR sees, while annual products see the rest of the year's logging. A held-out result could favour Clay for reasons of timing (see #78).
4. **Extent controls get noisier.** Private timberland in the 2 km ring is clear-cut on rotation regardless of fire, as with Dixie's regrowth controls (decision 013).

**Fix, if one of these fires is ever used:** score federal land only, with the PAD-US ownership layer, as a pre-registered fire-specific rule. Not measured here.

## Sources

**Papers and datasets**
- Kamran et al.: https://neurips.cc/virtual/2026/157096; cohort file: https://github.com/whotank/alphaearth-disaster-pipeline/blob/main/studies/mtbs_heldout_20260817/outputs/final_cohort.json
- Stark et al.: https://arxiv.org/html/2609.34602v1
- Knezevic et al.: https://arxiv.org/html/2609.25731v1
- TESSERA paper: https://arxiv.org/html/2506.20380v4
- Young & Keshav: https://arxiv.org/html/2610.32617
- Seydi: https://arxiv.org/html/2509.07852v1
- Prithvi-EO-2.0: https://arxiv.org/html/2412.02732v3; burn intensity: https://huggingface.co/datasets/ibm-nasa-geospatial/burn_intensity; HLS Burn Scars: https://huggingface.co/datasets/ibm-nasa-geospatial/hls_burn_scars
- Clay burn-scar notebook: https://github.com/Clay-foundation/model/blob/main/docs/clay-v0/partial-inputs.ipynb
- Klimas et al. 2025: https://doi.org/10.1186/s42408-024-00346-z
- Zhuang et al.: https://arxiv.org/abs/2608.12663

**MTBS** (queried 2026-11-20)
- Fire occurrence points (`asmnt_type`): https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MTBS_01/MapServer/62
- Burned-area boundaries: https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MTBS_01/MapServer/63

**AlphaEarth 2025 availability**
- https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_SATELLITE_EMBEDDING_V1_ANNUAL
- https://developers.google.com/earth-engine/guides/aef_on_gcs_readme

**Salvage logging**
- https://opb.org/article/2021/03/12/oregon-wildfires-2020-logging-rules-environmental-problems
- https://eugeneweekly.com/2021/05/28/after-the-fires/
- https://forestwatch.org/news/oregons-bootleg-fire-grew-rapidly-in-areas-subject-to-logging-and-other-management-activities/
