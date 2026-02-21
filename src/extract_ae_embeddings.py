import ee
from ee import batch
import geopandas as gpd
import pandas as pd
import matplotlib.pyplot as plt
from typing import Union
from shapely.geometry import box, shape, Polygon, MultiPolygon
import cProfile
import numpy as np
import pstats
import io
import time

# Add logging
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Authenticate Earth Engine usage
# To force, type earthengine authenticate --force in the terminal
# TODO: Move project name to a separate file called constants.py and import from there
ee.Authenticate()
ee.Initialize(project='taxi-trips-carto')
print(ee.__version__)

# EMBEDDING CONSTANTS
# TODO: Add these to constants.py. This list will expand with potentially some constants for TESSERA so good to differentiate
# FOR ALPHAEARTH
COLLECTION_ID = "GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL"
EMBEDDING_BANDS = [f"A{i:02d}" for i in range(64)]  # A00 through A63
NUM_BANDS = 64


# TODO: This can either be a file containing fire data or natural parks data. Since the script is for an AOI, the AOI name will be defined at run-time
# TODO: From that AOI name, pull relevant details as described below
# TODO: Create a dictionary with AOI details: name_prefix, source, years of interest for embeddings, small description, polygon area and use it in this script
# TODO: File source should be pulled from the AOI dictionary object. Same for years 
SOURCE_FILE = r"/Users/eshan23/Documents/UChicago Local/coding/alphaearth/geo-embeddings/data/raw/fire_perimeters/a1ca0214-dcc1-45cb-8ecb-6620ab2f2c02.gdb"
EMBEDDING_YEARS = [2017,2018,2019,2020,2021,2022,2023,2024]

# Read the campfire data
# Because we are loading this geodataframe in memory, this can't be too large; i.e.
# gdf should ideally contain limited number of geometries
# TODO: some sort of size check before loading so that system doesn't crash. 
# TODO: Also add comments at the top that clarify this script should be run for one AOI at a time
gdf = gpd.read_file(SOURCE_FILE)

# Convert gdf to epsg:4326
# TODO: Add epsg as a constant to constants.py
gdf = gdf.to_crs(epsg=4326)

# Create ee object for gdf
# This will be useful while pulling in AlphaEarth image/pixels
gdf_geojson_dict = gdf.geometry.iloc[0].__geo_interface__
gdf_ee = ee.Geometry(gdf_geojson_dict)

# Pipeline Functions
# ---------------------------------------------------------------------------
# Create tile grid for the polygon area of interest (aoi)
def create_tile_grid(
    name_prefix:str,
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
                'tile_id': f'{name_prefix}_{tile_size_m}_{i}_{j}',
                'grid_col': i,
                'grid_row': j,
                'centroid_lon': centroid.x,
                'centroid_lat': centroid.y,
            })
            
    
    # Create the grid using tiles
    # TODO: Use the crs variable from constants.py
    grid_gdf = gpd.GeoDataFrame(tiles, crs='EPSG:4326')

    # Clip to AOI
    # TODO: Add comment on why we need to do this if the grid coordinates were already derived from AOI
    # TODO: Also, if we don't need to do this then the next for loop is potentially not needed
    grid_gdf = grid_gdf[grid_gdf.intersects(aoi_shape)].reset_index(drop=True)

    # Upload to GEE
    features = []
    for _, row in grid_gdf.iterrows():
        geom = ee.Geometry(row.geometry.__geo_interface__)
        props = {
            'tile_id': row['tile_id'],
            'grid_col': row['grid_col'],
            'grid_row': row['grid_row'],
            'centroid_lon': row['centroid_lon'],
            'centroid_lat': row['centroid_lat']
        }
    # Configure the output
    # TODO: Add does this have to be a FeatureCollection object? If so, add relevant docs link 
    result = ee.FeatureCollection(features)

    # Check profiling
    if profile:
        pr.disable()
        s = io.StringIO()
        ps = pstats.Stats(pr, stream=s).sort_stats('cumulative')
        ps.print_stats(20)
        print(s.getvalue())
    return result 


# Function to retrieve embedding image for a single year
def get_embedding_image(year:int,
                        geometry:ee.Geometry) -> ee.Image:
    '''
    Retrieve the AlphaEarth annual embedding image for a given year.

    Filters the GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL collection to the
    specified year and (optionally) spatial bounds, then mosaics any
    overlapping tiles into a single image.

    Parameters
    ----------
    year : int
        Calendar year (2017-2024, with 2025 partially available).
    geometry : ee.Geometry, optional
        If provided, spatially filters the collection to tiles intersecting
        this geometry. Recommended for performance.

    Returns
    -------
    ee.Image
        A 64-band image (bands A00-A63) representing the annual embeddings.
    '''
    collection = ee.ImageCollection(COLLECTION_ID).filterDate(f"{year}-01-01", f"{year + 1}-01-01")
    if geometry is not None:
        collection = collection.filterBounds(geometry)

    # Mosaic handles UTM boundaries where tiles overlap
    # TODO: Add documentation on mosaic here. What happens if we don't use it?
    return collection.mosaic().select(EMBEDDING_BANDS)

# Function to extract alphaearth embeddings, given we have a tile grid and the Alphaearth image for a given year
# Function to obtain embedding vectors for tiles from AE image
def extract_tile_embeddings(
    tile_grid: ee.FeatureCollection,
    embedding_image: ee.Image,
    reducer: str = "median",
) -> ee.FeatureCollection:
    """
    Compute tile-level embeddings by aggregating pixel values within each tile.

    For each tile in the grid, reduces all 10m pixels within that tile to a
    single 64-dim vector using the specified reducer (median or mean).

    Parameters
    ----------
    tile_grid : ee.FeatureCollection
        The tile grid generated by `create_tile_grid`.
    embedding_image : ee.Image
        The annual embedding image from `get_embedding_image`.
    reducer : str
        Aggregation method: 'median' (robust to outliers) or 'mean'
        (preserves more information). Default 'median'.

    Returns
    -------
    ee.FeatureCollection
        The input tile grid with 64 additional properties (A00-A63),
        each containing the reduced embedding value for that tile.
    """
    if reducer == "median":
        ee_reducer = ee.Reducer.median()
    elif reducer == "mean":
        ee_reducer = ee.Reducer.mean()
    else:
        raise ValueError(f"Unsupported reducer: {reducer}. Use 'median' or 'mean'.")

    return embedding_image.reduceRegions(
        collection=tile_grid,
        reducer=ee_reducer,
        scale=10,  # Native AlphaEarth resolution
    )

# Function to export generated embeddings to Drive
def export_to_drive(
    feature_collection: ee.FeatureCollection,
    description: str,
    folder: str = "earth_embedding_atlas",
    file_format: str = "GeoJSON",
) -> ee.batch.Task:
    """
    Export a FeatureCollection to Google Drive as an async GEE task.

    Parameters
    ----------
    feature_collection : ee.FeatureCollection
        The tile embeddings to export.
    description : str
        A descriptive name for the export task. Also used as the filename.
        Example: 'camp_fire_2017_500m'
    folder : str
        Google Drive folder name. Created automatically if it doesn't exist.
    file_format : str
        Export format: 'GeoJSON' (default) or 'CSV'.

    Returns
    -------
    ee.batch.Task
        The started export task. Check status with task.status().
    """
    task = ee.batch.Export.table.toDrive(
        collection=feature_collection,
        description=description,
        folder=folder,
        fileFormat=file_format,
    )
    task.start()
    logger.info(f"Started export task: {description}")
    return task

# Extract AE embeddings for an AOI, given we have created the tile grid and extracted AE image for a given year
# Function to take a geodataframe and export tile level embeddings to Drive
def extract_embeddings_for_polygon(
    gdf: gpd.GeoDataFrame,
    ee_geometry: ee.Geometry,
    years: list[int],
    tile_size_m: int = 500,
    reducer: str = "median",
    name_prefix: str = "aoi",
    export_folder: str = "earth_embedding_atlas",
) -> list[ee.batch.Task]:
    """
    Orchestrator: extract embeddings for a polygon across multiple years.

    Creates a tile grid once, then loops over years to extract and export
    tile-level embeddings for each year. All exports go to Google Drive.

    Parameters
    ----------
    geometry : ee.Geometry
        The area of interest polygon.
    years : list[int]
        Calendar years to extract (e.g., [2017, 2018, 2020, 2024]).
    tile_size_m : int
        Tile size in meters. Default 500.
    reducer : str
        Pixel aggregation method: 'median' or 'mean'. Default 'median'.
    name_prefix : str
        Prefix for export filenames. Example: 'camp_fire' produces
        exports named 'camp_fire_2017_500m', 'camp_fire_2018_500m', etc.
    export_folder : str
        Google Drive folder for exports.

    Returns
    -------
    list[ee.batch.Task]
        List of started export tasks, one per year.
    """
    logger.info(
        f"Creating {tile_size_m}m tile grid for {name_prefix}..."
    )
    # Create the tile grid
    tile_grid = create_tile_grid(
        name_prefix,
        gdf, 
        tile_size_m=tile_size_m, 
        profile=True)
    
    # Create a task for each year 
    tasks = []
    for year in years:
        logger.info(f"Extracting {name_prefix} / {year}...")
        image = get_embedding_image(year, geometry=ee_geometry)
        embeddings = extract_tile_embeddings(tile_grid, image, reducer=reducer)

        description = f"{name_prefix}_alphaearth_{year}_{tile_size_m}m"
        task = export_to_drive(
            embeddings,
            description=description,
            folder=export_folder,
        )
        tasks.append(task)

    logger.info(
        f"Submitted {len(tasks)} export tasks. "
        f"Use monitor_tasks(tasks) to track progress."
    )
    return tasks 

# ---------------------------------------------------------------------------
# Task Monitoring
# ---------------------------------------------------------------------------

def monitor_tasks(
    tasks: list[ee.batch.Task],
    poll_interval_s: int = 30,
) -> dict[str, str]:
    """
    Block and poll GEE export tasks until all complete or fail.

    Prints a status update every `poll_interval_s` seconds.

    Parameters
    ----------
    tasks : list[ee.batch.Task]
        Tasks returned by `extract_embeddings_for_polygon` or `export_to_drive`.
    poll_interval_s : int
        Seconds between status checks. Default 30.

    Returns
    -------
    dict[str, str]
        Mapping of task description to final state ('COMPLETED' or 'FAILED').
    """
    task_names = {
        id(t): t.status().get("description", f"task_{i}")
        for i, t in enumerate(tasks)
    }
    pending = set(range(len(tasks)))

    while pending:
        for i in list(pending):
            status = tasks[i].status()
            state = status.get("state", "UNKNOWN")
            name = task_names[id(tasks[i])]

            if state in ("COMPLETED", "FAILED", "CANCELLED"):
                symbol = "✓" if state == "COMPLETED" else "✗"
                print(f"  {symbol} {name}: {state}")
                if state == "FAILED":
                    print(f"    Error: {status.get('error_message', 'unknown')}")
                pending.discard(i)

        if pending:
            running = len(pending)
            print(
                f"  ⏳ {running} task(s) still running... "
                f"(checking again in {poll_interval_s}s)"
            )
            time.sleep(poll_interval_s)

    print(f"\nAll {len(tasks)} tasks finished.")
    return {
        task_names[id(t)]: t.status().get("state", "UNKNOWN") for t in tasks
    }

# Run the script with the AOI name 
# TODO: Complete this chunk: with the AOI name, the user should be able to view task progress in terminal. 
# TODO: Files should be saved in Google Drive in the earth atlas folder 
if __name__ 