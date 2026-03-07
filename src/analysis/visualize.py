"""
visualize.py

Step 4: Generate maps, scatter plots, and summary tables.

Input:  data/interim/{model}/{fire_key}_cosine.parquet
        data/interim/mtbs/{fire_key}_severity.parquet
        results/{fire_key}_{model}_correlation.json
Output: results/figures/{fire_key}_{model}_*.png

Usage:
    python visualize.py --fire camp_fire --model tessera
    python visualize.py --all --model alphaearth
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import FIRES
