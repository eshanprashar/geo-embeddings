import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Settings (README, "Reproducing"). Each comes from an environment variable or from a `.env` file
# (KEY=VALUE lines, gitignored) at the root of the main checkout; a real environment variable wins.
#   GEO_EMBEDDINGS_DATA_ROOT  folder holding raw/, interim/, processed/ (default: <main checkout>/data)
#   GEE_PROJECT               your Google Earth Engine cloud project (needed by the GEE export scripts)
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]


def _main_checkout(repo: Path) -> Path:
    """The main checkout of this repo. A git worktree's `.git` is a file pointing into the main
    checkout's `.git/worktrees/<name>`, so every worktree shares the main checkout's data/ (and .env)."""
    git = repo / ".git"
    if git.is_file():
        line = git.read_text().strip()
        if line.startswith("gitdir:"):
            gitdir = Path(line.split(":", 1)[1].strip())
            if not gitdir.is_absolute():
                gitdir = (repo / gitdir).resolve()
            if gitdir.parent.name == "worktrees":
                return gitdir.parents[2]
    return repo


MAIN_CHECKOUT = _main_checkout(REPO_ROOT)


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    out = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip().strip("'\"")
    return out


_ENV_FILE = _read_env_file(MAIN_CHECKOUT / ".env")


def setting(key: str, default: str | None = None) -> str | None:
    """A setting from the environment, else the main checkout's .env, else `default`."""
    return os.environ.get(key) or _ENV_FILE.get(key) or default


DATA_ROOT = Path(setting("GEO_EMBEDDINGS_DATA_ROOT", str(MAIN_CHECKOUT / "data"))).expanduser()

# ---------------------------------------------------------------------------
# Source file paths
# ---------------------------------------------------------------------------
MTBS_PERIMETERS = DATA_ROOT / "raw" / "fire_perimeters" / "mtbs_perimeter_data" / "mtbs_perims_DD.shp"

# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
FIRE_PERIMETERS_DIR = DATA_ROOT / "raw" / "fire_perimeters"
PROCESSED_DIR = DATA_ROOT / "processed"
INTERIM_DIR = DATA_ROOT / "interim"

# ---------------------------------------------------------------------------
# Google Earth Engine — AlphaEarth
# ---------------------------------------------------------------------------
GEE_PROJECT = setting("GEE_PROJECT")  # None: Earth Engine falls back to your default project
COLLECTION_ID = "GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL"
EMBEDDING_BANDS = [f"A{i:02d}" for i in range(64)]  # A00 through A63
AE_NUM_BANDS = 64

# Landsat collections
LANDSAT_8 = "LANDSAT/LC08/C02/T1_L2"
LANDSAT_9 = "LANDSAT/LC09/C02/T1_L2"

# ---------------------------------------------------------------------------
# TESSERA
# ---------------------------------------------------------------------------
TESSERA_NUM_BANDS = 128

# Streamed Zarr store read by src/data/extract_tessera_embeddings.py (#21).
# One dataset for every fire-year: variants are separate model runs whose
# embeddings do not interoperate. The legacy 500 m files are v1.0 ("vultr").
TESSERA_DATASET_VERSION = "v1.1"
TESSERA_DATASET_VARIANT = "dclimate"
# Product directory → (version, variant). "tessera" is the pinned headline;
# "tessera_v1" (the legacy model, primary-pair years only) separates the grid
# and reducer change from the model change when comparing with the 500 m r.
TESSERA_PRODUCTS = {
    "tessera": (TESSERA_DATASET_VERSION, TESSERA_DATASET_VARIANT),
    "tessera_v1": ("v1", "vultr"),
}
TESSERA_PIXEL_M = 10
TESSERA_EXPECTED_PIXELS = 2304  # full 480 m tile of 10 m pixels (decision 001)

# Staged a480 outputs, checked before they replace data/processed (#20, #21)
A480_STAGING_DIR = INTERIM_DIR / "a480_staging"

# ---------------------------------------------------------------------------
# Coordinate reference system (output / default)
# ---------------------------------------------------------------------------
EPSG = 4326
CRS = "EPSG:4326"

# ---------------------------------------------------------------------------
# Tile grid
# ---------------------------------------------------------------------------
TILE_SIZE_M = 500
BBOX_BUFFER_KM = 2.0

# Embedding columns for standardized schema
EMBED_METADATA_COLS = [
    "tile_id",
    "grid_col",
    "grid_row",
    "centroid_lat",
    "centroid_lon",
    "fire_key",
    "year",
]

# ---------------------------------------------------------------------------
# GEE export chunking
#
# GEE enforces a 10MB limit on the request payload (serialized computation
# graph) when starting an export task. Large fires (e.g. Dixie ~7,500 tiles)
# exceed this limit with a single reduceRegions call.
# When n_tiles > GEE_CHUNK_SIZE, the tile grid is split into chunks and each
# chunk is exported as a separate CSV task. Small fires are unaffected (single
# GeoJSON task as before).
# ---------------------------------------------------------------------------
GEE_CHUNK_SIZE = 5000

# ---------------------------------------------------------------------------
# Fires of interest
#
# name_match : 'exact'    → Incid_Name == incid_name
#              'contains' → Incid_Name.str.contains(incid_name, case=False)
# burn_bnd_ac_min : optional acreage floor (disambiguates common names like CREEK)
# state       : two-letter abbreviation (CA, CO, NM). Used as an additional
#               filter on the Event_ID column — MTBS Event_IDs begin with the
#               state code (e.g. 'CA3957212149520181108'), so filtering
#               Event_ID.str[:2] == state ensures we only match records from
#               the correct state. Check exact casing in the shapefile before
#               using (MTBS typically stores these as uppercase).
# event_id    : None on first use; populated by create_fire_geos.py after the
#               first MTBS lookup so downstream scripts skip re-filtering.
# pre_years / post_years are derived via utils.pre_years() / utils.post_years()
# ---------------------------------------------------------------------------
FIRES = {
    'camp_fire': {
        'incid_name': 'CAMP',
        'name_match': 'exact',
        'ig_year': 2018,
        'state': 'CA',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2018,
        'all_years': list(range(2017, 2025)),
    },
    'creek_fire': {
        'incid_name': 'CREEK',
        'name_match': 'exact',
        'ig_year': 2020,
        'state': 'CA',
        'burn_bnd_ac_min': 100_000,
        'event_id': None,
        'fire_year': 2020,
        'all_years': list(range(2017, 2026)),
    },
    'dixie_fire': {
        'incid_name': 'DIXIE',
        'name_match': 'exact',
        'ig_year': 2021,
        'state': 'CA',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2021,
        'all_years': list(range(2017, 2026)),
    },
    'marshall_fire': {
        'incid_name': 'MARSHALL',
        'name_match': 'exact',
        'ig_year': 2021,
        'state': 'CO',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2021,
        'all_years': list(range(2017, 2026)),
    },
    'hermits_peak_fire': {
        'incid_name': 'HERMITS',
        'name_match': 'contains',
        'ig_year': 2022,
        'state': 'NM',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2022,
        'all_years': list(range(2017, 2026)),
    },
}

# ---------------------------------------------------------------------------
# Held-out fires (decision 014, docs/decisions/014-held-out-fires.md)
#
# Pre-registered test fires: models are trained on the five FIRES and applied
# once to each of these; results go in their own table, never in the headline.
# They live in a separate dict so that every `list(FIRES)` default stays the
# five by construction. Scripts that take a fire key look it up in ALL_FIRES.
# Primary-pair years plus the fire year E0 (decision 021, #123: fire-year pairs,
# run once). Analysis code reads FIRE_YEAR_CONFIG's pairs, never all_years.
# ---------------------------------------------------------------------------
HELD_OUT_FIRES = {
    'cameron_peak_fire': {
        'incid_name': 'CAMERON PEAK',
        'name_match': 'exact',
        'ig_year': 2020,
        'state': 'CO',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2020,
        'all_years': [2019, 2020, 2021],  # + E0 for 021's fire-year pairs (#123)
    },
    'moose_fire': {
        'incid_name': 'MOOSE',
        'name_match': 'exact',
        'ig_year': 2022,
        'state': 'ID',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2022,
        'all_years': [2021, 2022, 2023],  # + E0 (021, #123)
    },
    'schneider_springs_fire': {
        'incid_name': 'SCHNEIDER SPRINGS',
        'name_match': 'exact',
        'ig_year': 2021,
        'state': 'WA',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2021,
        'all_years': [2020, 2021, 2022],  # + E0 (021, #123)
    },
}

# ---------------------------------------------------------------------------
# Stress-test fires (decision 019, #111, #112)
#
# Two fires where ΔNDVI is expected to break (Marshall's result: structure loss
# at the urban edge, grass regrowth before the post year). Training-free extent
# test only, reported in its own table (talk only), never in medians, the poster
# or the held-out table. Same schema and the same separation as HELD_OUT_FIRES:
# every `list(FIRES)` default stays the five. Primary-pair years plus E0 or E−1 (021).
# ---------------------------------------------------------------------------
STRESS_FIRES = {
    'woolsey_fire': {
        'incid_name': 'WOOLSEY',
        'name_match': 'exact',
        'ig_year': 2018,
        'state': 'CA',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2018,
        'all_years': [2017, 2018, 2019],  # + E−1 = 2017 (021, #123)
    },
    'shovel_creek_fire': {
        'incid_name': 'SHOVEL CREEK',
        'name_match': 'exact',
        'ig_year': 2021,
        'state': 'ID',
        'burn_bnd_ac_min': None,
        'event_id': None,
        'fire_year': 2021,
        'all_years': [2020, 2021, 2022],  # + E0 (021, #123)
    },
}
# Fire groups outside the five, by name (output paths and script guards).
FIRE_GROUPS = {"held_out": HELD_OUT_FIRES, "stress": STRESS_FIRES}
ALL_FIRES = {**FIRES, **HELD_OUT_FIRES, **STRESS_FIRES}


def fire_group(fire_key: str) -> str:
    """'five', 'held_out' (014) or 'stress' (019)."""
    if fire_key in FIRES:
        return "five"
    for name, group in FIRE_GROUPS.items():
        if fire_key in group:
            return name
    raise KeyError(fire_key)

# ---------------------------------------------------------------------------
# Fire configuration: primary and sensitivity year pairs
#
# Keyed by fire, for lookups: it holds the held-out and stress fires too. Iterate over
# FIRES (the five), never over this dict.
# ---------------------------------------------------------------------------
FIRE_YEAR_CONFIG = {
    "camp_fire": {
        "primary": (2018, 2019),
        "sensitivity": [(2017, 2019), (2017, 2018), (2018, 2020)],
        # For recovery trajectory
        "baseline_year": 2018,
        "fire_year": 2018,  # Nov 2018
        "label": "Camp Fire",
    },
    "creek_fire": {
        "primary": (2019, 2021),
        "sensitivity": [(2019, 2022), (2020, 2021)],
        # For recovery trajectory
        "baseline_year": 2019,
        "fire_year": 2020,  # Sep 2020
        "label": "Creek Fire",
    },
    "dixie_fire": {
        "primary": (2020, 2022),
        "sensitivity": [(2019, 2022), (2020, 2023)],
        # For recovery trajectory
        "baseline_year": 2020,
        "fire_year": 2021,  # Jul 2021
        "label": "Dixie Fire",
    },
    "marshall_fire": {
        "primary": (2020, 2022),
        "sensitivity": [(2021, 2022), (2020, 2023)],
        # For recovery trajectory
        "baseline_year": 2020,
        "fire_year": 2021,  # Dec 2021
        "label": "Marshall Fire",
    },
    "hermits_peak_fire": {
        "primary": (2021, 2023),
        "sensitivity": [(2020, 2023), (2021, 2024)],
        # For recovery trajectory
        "baseline_year": 2021,
        "fire_year": 2022,  # Apr 2022
        "label": "Hermits Peak Fire",
    },
    # Held-out fires (014): primary pair only, no sensitivity or fire-year pairs
    "cameron_peak_fire": {
        "primary": (2019, 2021),
        "sensitivity": [],
        "baseline_year": 2019,
        "fire_year": 2020,  # Aug 2020, burned into December
        "label": "Cameron Peak Fire",
    },
    "moose_fire": {
        "primary": (2021, 2023),
        "sensitivity": [],
        "baseline_year": 2021,
        "fire_year": 2022,  # Jul 2022
        "label": "Moose Fire",
    },
    "schneider_springs_fire": {
        "primary": (2020, 2022),
        "sensitivity": [],
        "baseline_year": 2020,
        "fire_year": 2021,  # Aug 2021
        "label": "Schneider Springs Fire",
    },
    # Stress-test fires (019): primary pair only
    "woolsey_fire": {
        "primary": (2018, 2019),
        "sensitivity": [],
        "baseline_year": 2018,
        "fire_year": 2018,  # Nov 2018
        "label": "Woolsey Fire",
    },
    "shovel_creek_fire": {
        "primary": (2020, 2022),
        "sensitivity": [],
        "baseline_year": 2020,
        "fire_year": 2021,  # Jul 2021
        "label": "Shovel Creek Fire",
    },
}

# ---------------------------------------------------------------------------
# MTBS severity class labels (dnbr6 thematic raster)
# ---------------------------------------------------------------------------

DNBR6_CLASSES = {
    1: "Unburned to Low",
    2: "Low",
    3: "Moderate",
    4: "High",
    5: "Increased Greenness",
    6: "Non-Processing Area",
}

# MTBS label rules on the canonical grid (decision 007, src/analysis/zonal_severity_a480.py)
MTBS_FILL = -32768                 # dNBR/RdNBR fill value at every fire, declared or not
DNBR6_NON_PROCESSING = 6           # cloud, shadow or missing data: excluded from every label
DNBR6_BURNED_CLASSES = (2, 3, 4)   # Low, Moderate, High: Knezevic et al.'s refined mask (arXiv 2609.25731)

# MTBS Event IDs for each fire — used to locate folder names
FIRE_EVENT_IDS = {
    "camp_fire": "ca3982012144020181108",
    "creek_fire": "ca3720111927220200905",
    "dixie_fire": "ca3987612137920210714",
    "marshall_fire": "co3995610523120211230",
    "hermits_peak_fire": "nm3571810539920220406",
    # Held-out fires (014). Their bundles come in MTBS's newer layout
    # (mtbs_{event_id}_{n}/ folders), renamed to the bare event ID on download.
    "cameron_peak_fire": "co4060910587920200813",
    "moose_fire": "id4537511409120220717",
    "schneider_springs_fire": "wa4684012114620210804",
    # Stress-test fires (019). Woolsey's MTBS assessment uses Sentinel-2 scenes.
    "woolsey_fire": "ca3424011870020181108",
    "shovel_creek_fire": "id4601211691120210707",
}
# ---------------------------------------------------------------------------
# Canonical grid (decision 001, docs/decisions/001-canonical-grid.md)
#
# The MTBS pixel lattice: CONUS Albers, 30 m pixels with corners at 15 m mod 30.
# EPSG:5070 is parameter-identical to the ESRI:102039 MTBS rasters declare
# (same NAD83 Albers, checked 2026-11-14) and is the code Earth Engine accepts.
# Tile corners sit at GRID_ORIGIN_M + size * k; see src/grid.py.
# ---------------------------------------------------------------------------
GRID_CRS = "EPSG:5070"
GRID_ORIGIN_M = 15
GRID_PIXEL_M = 30
GRID_TILE_SIZE_M = 480  # 16 x 16 MTBS pixels
GRID_DIR = PROCESSED_DIR / "grid"

# ---------------------------------------------------------------------------
# Clay input imagery (decision 003, docs/decisions/003-clay-input.md; #24)
# ---------------------------------------------------------------------------
S2_SR = "COPERNICUS/S2_SR_HARMONIZED"
S2_CLOUD_SCORE = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
# Clay v1.5 metadata.yaml 'sentinel-2-l2a' band_order → Sentinel-2 band names
CLAY_S2_BANDS = {
    "blue": "B2", "green": "B3", "red": "B4",
    "rededge1": "B5", "rededge2": "B6", "rededge3": "B7",
    "nir": "B8", "nir08": "B8A", "swir16": "B11", "swir22": "B12",
}
CLAY_CHIP_PX = 256        # Clay chip side (px at 10 m)
CLAY_GSD_M = 10
CLAY_EXPECTED_PATCHES = 36  # ~80 m patches in a full 480 m tile (decision 001)
# Recipe A target day (month, day), the same in the pre and post year: MTBS scene
# day-of-year (decision 006 table); Marshall's MTBS scenes are March, so mid-July.
CLAY_TARGET_DATE = {
    "camp_fire": (7, 20),
    "creek_fire": (8, 28),
    "dixie_fire": (7, 10),
    "marshall_fire": (7, 15),
    "hermits_peak_fire": (9, 10),
    # Held-out fires (014): mid-point of the MTBS pre and post scene day-of-year
    "cameron_peak_fire": (9, 11),       # 15 Sep 2018 (258) / 7 Sep 2021 (250)
    "moose_fire": (7, 24),              # 17 Jul 2021 (198) / 1 Aug 2023 (213)
    "schneider_springs_fire": (7, 26),  # 25 Jul 2021 (206) / 28 Jul 2022 (209)
    # Stress-test fires (019, accepted 2026-12-02).
    # Woolsey's MTBS scenes are 15 Dec 2017 / 15 Dec 2018; a 15 Dec target falls after
    # ignition in the 2018 pre year, so Marshall's summer precedent: mid-July.
    "woolsey_fire": (7, 15),
    "shovel_creek_fire": (8, 28),       # 27 Aug 2020 (240) / 30 Aug 2021 (242): 003's MTBS day-of-year rule
}
CLAY_BUCKET = "geo-embeddings-clay-usw1"
CLAY_BUCKET_PREFIX = "s2_composites"
# Clay patch maps (decision 010, #25) and their a480 tile tables (#26)
CLAY_EMBED_PREFIX = "clay_embeddings"                       # gs://{CLAY_BUCKET}/{prefix}/{fire}_{year}_{recipe}.zarr
CLAY_EMBED_LOCAL_DIR = DATA_ROOT / "raw" / "clay_embeddings"  # local copies of the Zarr maps (#26)
CLAY_EMBED_MANIFEST = PROCESSED_DIR / "clay_embeddings" / "manifest.csv"
CLAY_DIM = 1024
CLAY_PATCH_M = 80
# a480 product directory → Clay recipe (decision 003): A is the headline for every
# fire; B (Jun–Sep median) exists for Camp only, as a sensitivity result.
CLAY_PRODUCTS = {"clay": "A", "clay_b": "B"}
# Event-timed Camp pair (decision 016, #45): one single-date image just before ignition
# (Epre) and one just after containment (Epost), both 2018, so files are named by role,
# not year: data/processed/clay_event/camp_fire_{pre,post}_a480.parquet. A Camp-only
# sensitivity product set against `clay`; never a distance across the two.
CLAY_EVENT_PRODUCT = "clay_event"
CLAY_EVENT_ROLE = {"Epre": "pre", "Epost": "post"}                     # recipe → file key
CLAY_EVENT_WINDOWS = {"camp_fire": {"Epre": ("2018-10-01", "2018-11-07"),  # both days included
                                    "Epost": ("2018-11-26", "2018-12-31")}}
CLAY_EVENT_YEAR = {"camp_fire": 2018}                                  # year of both images
# Tile QA column per recipe: tile mean of the patch QA layer (band 11 mean over the patch)
CLAY_QA_COLUMN = {"A": "clear_frac", "B": "n_obs_mean", "Epre": "clear_frac", "Epost": "clear_frac"}

# Native units in a full 480 m tile, per product (decision 001). The coverage
# filter keeps a tile when n_pixels >= GRID_COVERAGE_MIN x this.
# (src/data/export_a480.py keeps its own copy for alphaearth and ndvi.)
EXPECTED_N_PIXELS = {
    "alphaearth": 2304,  # 10 m pixels
    "tessera": TESSERA_EXPECTED_PIXELS,     # 10 m pixels (one source: TESSERA_EXPECTED_PIXELS)
    "tessera_v1": TESSERA_EXPECTED_PIXELS,  # legacy v1.0 model (decision 008)
    "clay": CLAY_EXPECTED_PATCHES,          # ~80 m patches
    "clay_b": CLAY_EXPECTED_PATCHES,        # Camp recipe B, sensitivity only (decision 003)
    "clay_event": CLAY_EXPECTED_PATCHES,    # Camp event-timed pair, sensitivity only (decision 016)
    "ndvi": 256,         # 30 m Landsat pixels
    "s2a": 2304,         # 10 m pixels of the Clay recipe A frame (same-scene S2 indices, decision 015)
    "s2_label": 2304,    # 10 m pixels of the recipe A frame on MTBS's own S2 scenes (Woolsey 019, Marshall #118)
}

# Label-date Sentinel-2 indices (decision 019, #112; Marshall #118): NBR and NDVI on MTBS's
# own two scenes, a reference row (would an index work given the label's dates?), never
# the test. Keyed by the scene's calendar year, so the files are
# s2_label/{fire}_{year}_a480.parquet and the pair is the scenes' years, not the primary
# pair. Built by export_a480.py --product s2_label (same mask and lattice as s2a).
# Woolsey's files predate #118 and hold NDVI only; Marshall's hold NBR and NDVI.
S2_LABEL_DATES = {
    "woolsey_fire": {2017: "2017-12-15", 2018: "2018-12-15"},  # S2B / S2A, tiles 11SLT + 11SLU
    # MTBS initial assessment: Pre_ID A13TDE20190310_30m, Post_ID A13TDE20220314_30m (talk only, #118)
    "marshall_fire": {2019: "2019-03-10", 2022: "2022-03-14"},  # S2A, tile 13TDE
}
# Responders' maps (decision 020, #120): rapid post-fire labels for Camp, put on the a480
# grid by src/data/responders.py. Camp only, talk only; never a headline label.
#   sbs   exported from the USFS image service (`service`, `raster_id`). `valid` = classes 1-4;
#         nodata (15), 0 are dropped.
#   ravg  the per-fire RAVG bundle from the Burn Severity Portal, downloaded by hand (`bundle`,
#         `prefix`): continuous CBI (from RdNBR), dNBR and the bundle's CBI-4 classes, all 30 m
#         on the MTBS lattice. `valid` = CBI is not `nodata` (the dNBR file's own nodata tag, 0,
#         is wrong: real 0s occur inside the fire).
# `burned` = classes 2-4, `mod_high` = classes 3-4.
_IIPP = "https://imagery.geoplatform.gov/iipp/rest/services/Fire_Aviation"
RESPONDERS_RAW_DIR = DATA_ROOT / "raw" / "responders"
RESPONDERS_DIR = PROCESSED_DIR / "responders"
RESPONDER_LABELS = {
    "sbs": {  # BAER soil burn severity: BARC from Sentinel-2 dNBR, field-adjusted; published 2018-11-21
        "service": f"{_IIPP}/USFS_EDW_BAER_SoilBurnSeverityClassification/ImageServer",
        "raster_id": {"camp_fire": 3333},          # camp_sbs.tif (SBS_2018/ca3982012144020181108_sbs)
        "crs": "EPSG:26910", "pixel_m": 20, "expected": 576,
        # WERT report (UC ANR 304942), Appendix E. Neither date has a Sentinel-2 acquisition over
        # the fire (nearest: 9, 11, 14, 16, 19 Nov), and 10 Nov is after ignition (decision 020).
        "dates": {"camp_fire": "Sentinel-2, 2018-11-10 -> 2018-11-18 as stated by WERT (dates unverified)"},
    },
    "ravg": {  # RAVG initial assessment, per-fire bundle (USGS WFS pre_id / post_id 804403220171207 / ...20181210)
        "bundle": {"camp_fire": RESPONDERS_RAW_DIR / "camp_fire" / "ravg_bundle"},
        "prefix": {"camp_fire": "ravg_ca3982012144020181108_10008952_20171207_20181210"},
        "layers": {"cbi": "rdnbr_cbi", "dnbr": "dnbr", "cls": "rdnbr_cbi4"},
        "nodata": -32768,
        "crs": "EPSG:5070", "pixel_m": 30, "expected": 256,
        "dates": {"camp_fire": "Landsat 8 p44r32, 2017-12-07 -> 2018-12-10"},
    },
}
RESPONDER_VALID_CLASSES = (1, 2, 3, 4)

GRID_COVERAGE_MIN = 0.9
