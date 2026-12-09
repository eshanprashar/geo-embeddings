"""Map of the ten fires for the AGU26 talk and poster: MTBS perimeters over the western US states.

Run from the repo root:
    poetry run python docs/agu/talk/fire_map.py <cb_2018_us_state_20m.shp> [out.png] [label font size] [dpi]

The poster (#34) uses font size 14 at 320 dpi (about 310 dpi printed): docs/agu/poster/img/fire_map.png.

States: US Census cartographic boundary file cb_2018_us_state_20m (public). Perimeters:
data/raw/fire_perimeters/{fire}_perimeter.geojson (create_fire_geos.py). Equal-area CONUS Albers (EPSG:5070),
the grid's projection.
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[3]
PERIM = ROOT / "data/raw/fire_perimeters"
FOREST, GRASS = "#2F6A20", "#C98E0C"      # group colours (not product colours)
INK, INK2, LAND, EDGE = "#1E3E49", "#4A626B", "#EEF3F5", "#B9C6CC"

# key: (label, group, label offset in km east, north)
FIRES = {
    "camp_fire": ("Camp (2018)", "forest", -300, -110),
    "dixie_fire": ("Dixie (2021)", "forest", 60, 120),
    "creek_fire": ("Creek (2020)", "forest", 90, 10),
    "woolsey_fire": ("Woolsey (2018)", "grass", -60, -130),
    "schneider_springs_fire": ("Schneider Springs (2021)", "forest", -90, 110),
    "shovel_creek_fire": ("Shovel Creek (2021)", "grass", -50, 110),
    "moose_fire": ("Moose (2022)", "forest", 70, -40),
    "cameron_peak_fire": ("Cameron Peak (2020)", "forest", -380, 90),
    "marshall_fire": ("Marshall (2021)", "grass", 70, -50),
    "hermits_peak_fire": ("Hermits Peak (2022)", "forest", 70, -30),
}
WEST = {"WA", "OR", "CA", "NV", "ID", "MT", "WY", "UT", "AZ", "CO", "NM"}


def main(states_shp: str, out: str, fs: float = 9.5, dpi: int = 250) -> None:
    for f in Path.home().glob("Library/Fonts/Montserrat-*.ttf"):
        font_manager.fontManager.addfont(str(f))
    plt.rcParams["font.family"] = "Montserrat"
    states = gpd.read_file(states_shp).to_crs(5070)
    west = states[states["STUSPS"].isin(WEST)]
    fig, ax = plt.subplots(figsize=(6.2, 7.0), facecolor="white")
    west.plot(ax=ax, color=LAND, edgecolor=EDGE, linewidth=0.8)
    for key, (label, group, dx, dy) in FIRES.items():
        g = gpd.read_file(PERIM / f"{key}_perimeter.geojson").to_crs(5070)
        col = FOREST if group == "forest" else GRASS
        g.plot(ax=ax, color=col, edgecolor=col, linewidth=0.6)
        c = g.geometry.union_all().centroid
        ax.plot(c.x, c.y, marker="o" if group == "forest" else "s", ms=5 * fs / 9.5, mfc=col, mec="white", mew=0.8, zorder=5, alpha=0.9)
        tx, ty = c.x + dx * 1000, c.y + dy * 1000
        ax.annotate(label, (c.x, c.y), (tx, ty), fontsize=fs, color=INK, ha="left", va="center",
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.6, shrinkA=0, shrinkB=4), zorder=6)
    ax.set_axis_off()
    ax.set_aspect("equal")
    handles = [Line2D([], [], marker="o", ls="", mfc=FOREST, mec="white", ms=8, label="Forest fire"),
               Line2D([], [], marker="s", ls="", mfc=GRASS, mec="white", ms=8, label="Grass and shrub fire")]
    ax.legend(handles=handles, loc="lower left", frameon=False, fontsize=fs, labelcolor=INK)
    fig.savefig(out, dpi=dpi, bbox_inches="tight", pad_inches=0.05)
    print(f"wrote {out}")


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else str(here / "img/fire_map.png"),
         float(sys.argv[3]) if len(sys.argv) > 3 else 9.5, int(sys.argv[4]) if len(sys.argv) > 4 else 250)
