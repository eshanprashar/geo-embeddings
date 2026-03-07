"""
cosine_distance.py

Step 1: Compute pre/post cosine distance per tile for a given fire and model.

Input:  data/processed/{model}/{fire_key}_{year}.parquet
Output: data/interim/{model}/{fire_key}_cosine.parquet

Schema (output):
    fire_key, tile_id, grid_col, grid_row, centroid_lon, centroid_lat,
    pre_year, post_year, cosine_distance

Usage:
    python cosine_distance.py --fire camp_fire --model tessera
    python cosine_distance.py --fire camp_fire --model alphaearth
    python cosine_distance.py --all --model tessera
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import FIRES
