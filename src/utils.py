import geopandas as gpd


def get_utm_epsg(gdf_wgs84: gpd.GeoDataFrame) -> int:
    """Infer UTM EPSG code from the centroid of a WGS84 geometry."""
    centroid = gdf_wgs84.geometry.centroid.iloc[0]
    zone = int((centroid.x + 180) / 6) + 1
    epsg = 32600 + zone if centroid.y >= 0 else 32700 + zone
    return epsg


def pre_years(fire: dict) -> list[int]:
    """Return years before the fire year within all_years."""
    return [y for y in fire['all_years'] if y < fire['fire_year']]


def post_years(fire: dict) -> list[int]:
    """Return years after the fire year within all_years."""
    return [y for y in fire['all_years'] if y > fire['fire_year']]
