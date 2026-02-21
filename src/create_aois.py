import pandas as pd
import geopandas as gpd
import fiona
import folium

# TODO: For a name_prefix AOI:
# TODO: go to constants.py and check if the key exists in AOI dictionary. If not, pick source file
# TODO: Extract AOI geometry using filters for name (national park) and name + year (fires), save it in parquet as data/aoi/name_prefix. Update AOI dictionary with values such as geometry size and data source