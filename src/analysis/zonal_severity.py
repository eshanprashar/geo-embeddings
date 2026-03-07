"""
zonal_severity.py

Step 2: Extract MTBS burn severity per 500m tile via zonal statistics.

Input:  MTBS dNBR/RdNBR raster TIFs + fire perimeter GeoJSONs
Output: data/interim/mtbs/{fire_key}_severity.parquet  (model-independent)

Schema (output):
    fire_key, tile_id, grid_col, grid_row, centroid_lon, centroid_lat,
    dnbr, rdnbr, severity_class

Usage:
    python zonal_severity.py --fire camp_fire
    python zonal_severity.py --all
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import FIRES
