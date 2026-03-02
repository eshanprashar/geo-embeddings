import geopandas as gpd


def get_utm_epsg(gdf_wgs84: gpd.GeoDataFrame) -> int:
    """Infer UTM EPSG code from the center of a WGS84 geometry's bounding box.

    Uses total_bounds midpoint instead of .centroid to avoid the
    'Geometry is in a geographic CRS' warning — accuracy is sufficient
    for UTM zone determination (6-degree bands).
    """
    minx, miny, maxx, maxy = gdf_wgs84.total_bounds
    lon = (minx + maxx) / 2
    lat = (miny + maxy) / 2
    zone = int((lon + 180) / 6) + 1
    epsg = 32600 + zone if lat >= 0 else 32700 + zone
    return epsg


def pre_years(fire: dict) -> list[int]:
    """Return years before the fire year within all_years."""
    return [y for y in fire['all_years'] if y < fire['fire_year']]


def post_years(fire: dict) -> list[int]:
    """Return years after the fire year within all_years."""
    return [y for y in fire['all_years'] if y > fire['fire_year']]
