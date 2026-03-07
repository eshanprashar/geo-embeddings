"""
run_rq1.py

Orchestrator for RQ1 (Experiment 1 — Severity Detection).

Runs analysis Steps 1–4 in sequence for a given fire and model:
  1. cosine_distance.py  — pre/post cosine distance per tile
  2. zonal_severity.py   — MTBS severity per tile
  3. correlate.py        — cosine distance vs severity correlation
  4. visualize.py        — maps, scatter plots, tables

Usage:
    python run_rq1.py --fire camp_fire --model tessera
    python run_rq1.py --fire camp_fire --model alphaearth
    python run_rq1.py --all --model tessera
    python run_rq1.py --all --model alphaearth --force
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from constants import FIRES
