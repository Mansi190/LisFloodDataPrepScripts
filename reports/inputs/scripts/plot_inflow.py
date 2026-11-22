"""Plotting helper used by the data preparation pipeline."""
from pathlib import Path
import os
ROOT = Path(__file__).resolve().parents[3]

def plot(basin, gauges, points, png, hid):
    png = ROOT / "reports/inputs/generated/inflow" / Path(png).parent.name / Path(png).name
    png.parent.mkdir(parents=True, exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ax = basin.plot(figsize=(9, 9), facecolor="#e8f1fb", edgecolor="#1f6feb", linewidth=1.3)
    ax.scatter(gauges.longitude, gauges.latitude, s=55, c="#1d4f75", zorder=4, label="gauge")
    if len(points):
        ax.scatter(points.outflow_lon, points.outflow_lat, s=90, marker="*", c="#c1121f",
                   edgecolor="white", linewidth=0.6, zorder=5, label="outflow point")
        for _, r in points.iterrows():
            ax.annotate(r.gauge_id.replace("hybas_", ""),
                        (r.outflow_lon, r.outflow_lat), fontsize=7,
                        xytext=(4, 4), textcoords="offset points")
    ax.set_title(f"Gauge outflow points — HydroBASINS {hid}", fontweight="bold")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    ax.grid(True, ls=":", lw=0.4, alpha=0.5)
    ax.legend(loc="best", fontsize=8)
    plt.savefig(png, dpi=140, bbox_inches="tight")
    plt.close()
