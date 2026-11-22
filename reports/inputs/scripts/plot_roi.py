"""Plotting helper used by the data preparation pipeline."""
from pathlib import Path
import os
ROOT = Path(__file__).resolve().parents[3]

def visualize(shp_path, level, mode, POINT_LONLAT=None):
    """Plot the extracted shapefile (+ outlet point + area) and save a PNG under reports/inputs/generated/roi."""
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    g = gpd.read_file(shp_path)
    # area in km^2 via the local UTM zone (accurate near the basin)
    c = g.geometry.union_all().centroid
    zone = int((c.x + 180) // 6) + 1
    epsg = (32600 if c.y >= 0 else 32700) + zone
    area = g.to_crs(epsg).area.sum() / 1e6

    ax = g.plot(figsize=(8, 8), facecolor="#cfe3ff", edgecolor="#1f6feb", linewidth=1.2)
    if POINT_LONLAT is not None:
        ax.scatter([POINT_LONLAT[0]], [POINT_LONLAT[1]], c="red", s=80, marker="*",
                   zorder=5, label="outlet point")
        ax.legend(loc="best")
    ax.set_title(f"HydroBASINS ROI — level {level}, {mode}\n"
                 f"{len(g)} feature(s), {area:,.0f} km²", fontweight="bold")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    ax.grid(True, ls=":", lw=0.4, alpha=0.5)

    png = ROOT / "reports/inputs/generated/roi" / (Path(shp_path).stem + ".png")
    png.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(png, dpi=140, bbox_inches="tight")
    plt.close()
    print(f"Map -> {png}   ({len(g)} feature(s), {area:,.0f} km^2)")
