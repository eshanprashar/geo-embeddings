import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Auto-detect environment
# ---------------------------------------------------------------------------
_HOME = Path.home()
if _HOME == Path("/home/eshan23"):
    ENV = "vm"
    DATA_ROOT = Path("/home/eshan23/geo-embeddings/data")
else:
    ENV = "local"
    DATA_ROOT = Path("/Users/eshan23/Documents/UChicago Local/coding/alphaearth/geo-embeddings/data")

# ---------------------------------------------------------------------------
# Source file paths (derived from DATA_ROOT)
# ---------------------------------------------------------------------------
MTBS_PERIMETERS = DATA_ROOT / "raw" / "fire_perimeters" / "mtbs_perimeter_data" / "mtbs_perims_DD.shp"

# ---------------------------------------------------------------------------
# Google Earth Engine
# ---------------------------------------------------------------------------
GEE_PROJECT = 'taxi-trips-carto'

# AlphaEarth annual satellite embedding collection
COLLECTION_ID = "GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL"
EMBEDDING_BANDS = [f"A{i:02d}" for i in range(64)]  # A00 through A63
NUM_BANDS = 64

# ---------------------------------------------------------------------------
# Coordinate reference system
# ---------------------------------------------------------------------------
EPSG = 4326           # integer, for gdf.to_crs(epsg=EPSG)
CRS = "EPSG:4326"     # string, for gpd.GeoDataFrame(..., crs=CRS)

# ---------------------------------------------------------------------------
# Areas of Interest
# ---------------------------------------------------------------------------
# Each entry maps a short key to the metadata needed by extract_ae_embeddings.py
# and create_aois.py.  Fields:
#   name        – human-readable label; used as the export name_prefix
#   description – one-line summary of the AOI
#   source      – path to the raw geodatabase / file for this AOI type
#   years       – embedding years of interest
#   filter_col  – column used to filter the source file (populated by create_aois.py)
#   filter_val  – value to match in filter_col   (populated by create_aois.py)
AOI_DICT = {
    'parks': {
        'name': 'crater_lake',
        'description': 'Crater Lake National Park boundary',
        'source': NATIONAL_PARKS,
        'years': [2018, 2019, 2020, 2021, 2022, 2023, 2024],
        'filter_col': 'UNIT_NAME',
        'filter_val': 'Crater Lake',
    },
    'campfire': {
        'name': 'camp_fire',
        'description': '2018 Camp Fire perimeter (Butte County, CA)',
        'source': FIRE_PERIMETERS,
        'years': [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024],
        'filter_col': 'IncidentName',
        'filter_val': 'CAMP',
    },
}
