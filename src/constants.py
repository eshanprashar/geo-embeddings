# ---------------------------------------------------------------------------
# Source file paths
# ---------------------------------------------------------------------------
NATIONAL_PARKS = r"/Users/eshan23/Documents/UChicago Local/coding/alphaearth/geo-embeddings/data/raw/parks/Administrative_Boundaries_of_NPS_Units.gdb"
FIRE_PERIMETERS = r"/Users/eshan23/Documents/UChicago Local/coding/alphaearth/geo-embeddings/data/raw/fire_perimeters/a1ca0214-dcc1-45cb-8ecb-6620ab2f2c02.gdb"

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
