import ee
import geopandas as gpd
import pandas as pd
import matplotlib.pyplot as plt
from typing import Union
from shapely.geometry import box, shape, Polygon, MultiPolygon
import cProfile
import numpy as np
import pstats
import io

# Add logging
import logging
logging.basicConfig(level=logging.INFO)

# Authenticate Earth Engine usage
# To force, type earthengine authenticate --force in the terminal
# TODO: Move project name to a separate file called constants.py and import from there
ee.Authenticate()
ee.Initialize(project='taxi-trips-carto')
print(ee.__version__)

# Load 
# TODO: This can either be a file containing fire data or natural parks data
# TODO: File source should be in a separate python file called constants.py and constants should be imported
SOURCE_FILE = r"/Users/eshan23/Documents/UChicago Local/coding/alphaearth/geo-embeddings/data/raw/fire_perimeters/a1ca0214-dcc1-45cb-8ecb-6620ab2f2c02.gdb"

# Read the campfire data
# Because we are loading this geodataframe in memory, this can't be too large; i.e.
# gdf should ideally contain limited number of geometries
# TODO: some sort of size check before loading so that system doesn't crash
gdf = gpd.read_file(SOURCE_FILE)

# Convert gdf to epsg:4326
# TODO: Add epsg as a constant to constants.py
gdf = gdf.to_crs(epsg=4326)

# Create ee object for gdf
gdf_geojson_dict = gdf.geometry.iloc[0].__geo_interface__
gdf_ee = ee.Geometry(gdf_geojson_dict)

# Pipeline Functions
# ---------------------------------------------------------------------------
# Create tile grid for the polygon area of interest (aoi)
def create_tile_grid(
    aoi: Union[gpd.GeoDataFrame, Polygon, MultiPolygon],
    tile_size_m: int = 500,
    profile:bool=False
) -> ee.FeatureCollection:
    """
    Generate a regular grid of square tiles covering an AOI geometry.

    Creates the grid locally in GeoPandas, then uploads to GEE
    as a FeatureCollection.

    Parameters
    ----------
    aoi : GeoDataFrame, shapely Polygon, or MultiPolygon
        The area of interest. If GeoDataFrame, uses the unary union
        of all geometries (handles multi-row perimeters).
    tile_size_m : int
        Side length of each square tile in meters. Default 500.
    profile : bool
        If True, prints cProfile stats showing where time is spent.

    Returns
    -------
    ee.FeatureCollection
        A collection of square tile polygons with tile_id,
        centroid_lon, and centroid_lat properties.
    """
    # Initialize the profiler
    pr = cProfile.Profile()
    if profile:
        pr.enable()

    # Handle case where multiple geometries might be provided as an input
    if isinstance(aoi, gpd.GeoDataFrame):
        aoi_shape = aoi.geometry.unary_all
    elif isinstance(aoi, (Polygon, MultiPolygon)):
        aoi_shape = aoi
    else:
        raise TypeError(
            f"Expected GeoDataFrame, Polygon or MultiPolygon, got {type(aoi)}"
        )
    
    # Compute bounding box
    min_lon, min_lat, max_lon, max_lat = aoi_shape.bounds

    # Convert tile size from meters to degrees
    center_lat = (min_lat + max_lat) / 2
    lat_step = tile_size_m / 111_320
    lon_step = tile_size_m / (111_320 * np.cos(np.radians(center_lat)))

    # Generate grid cells
    lon_edges = np.arange(min_lon, max_lon + lon_step, lon_step)
    lat_edges = np.arange(min_lat, max_lat + lat_step, lat_step)

    # Initialize list to store tiles
    tiles = []
    for i in range(len(lon_edges)-1):
        for j in range(len(lat_edges)-1):
            tile = box(lon_edges[i], lat_edges[j], lon_edges[i+1], lat_edges[j+1])
            centroid = tile.centroid
            tiles.append({
                'geometry':tile,
                'tile_id': f'{tile_size_m}_{i}_{j}',
                'grid_col': i,
                'grid_row': j,
                'centroid_lon': centroid.x,
                'centroid_lat': centroid.y,
            })
            
    
    # Create the grid using tiles

