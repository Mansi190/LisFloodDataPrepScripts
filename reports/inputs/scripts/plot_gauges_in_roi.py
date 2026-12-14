from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/pipeline"))
from pipeline_config import region_for_path
import os
ROOT = Path(__file__).resolve().parents[3]

def plot_gauges(roi, pts, inside, lon, lat, stem_r, out, roi_path=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ax = roi.plot(figsize=(8, 8), facecolor="#cfe3ff", edgecolor="#1f6feb", linewidth=1.2)
    ax.scatter(pts[lon], pts[lat], s=10, c="0.75", zorder=3, label="all gauges")
    ax.scatter(inside[lon], inside[lat], s=55, c="red", edgecolor="k",
               linewidth=0.5, zorder=4, label=f"inside ROI ({len(inside)})")
    b = roi.total_bounds
    pad = 0.15 * max(b[2] - b[0], b[3] - b[1])
    ax.set_xlim(b[0] - pad, b[2] + pad); ax.set_ylim(b[1] - pad, b[3] + pad)
    ax.set_title(f"Gauges inside {stem_r}", fontweight="bold")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    ax.legend(loc="best", fontsize=8)
    ax.grid(True, ls=":", lw=0.4, alpha=0.5)
    png = region_for_path(roi_path or out) / "plots/gauges" / (Path(out).stem + ".png")
    png.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(png, dpi=140, bbox_inches="tight"); plt.close()
    print(f"map    : {png}")
