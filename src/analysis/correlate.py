"""
correlate.py

Step 3: Correlate cosine distance vs MTBS burn severity per tile.

Input:  data/interim/{model}/{fire_key}_cosine.parquet
        data/interim/mtbs/{fire_key}_severity.parquet
Output: results/{fire_key}_{model}_correlation.json

Usage:
    python correlate.py --fire camp_fire --model tessera
    python correlate.py --all --model alphaearth
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from constants import FIRES
