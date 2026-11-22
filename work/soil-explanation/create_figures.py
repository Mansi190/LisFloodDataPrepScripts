"""Illustrate existing soil outputs without modifying pipeline data."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize, LogNorm
from matplotlib.ticker import MaxNLocator
import numpy as np
import rasterio
from rasterio.warp import transform

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / "inputs_to_lisflood/maps"
OUT = Path(__file__).resolve().parent

with rasterio.open(MAPS / "area.tif") as src:
    domain = src.read(1, masked=True).filled(0) > 0
    grid = (src.crs, src.transform, src.shape)
    extent = (src.bounds.left/1000, src.bounds.right/1000,
              src.bounds.bottom/1000, src.bounds.top/1000)

def read(relative):
    with rasterio.open(MAPS / relative) as src:
        assert (src.crs, src.transform, src.shape) == grid, relative
        return src.read(1, masked=True).astype(float).filled(np.nan)

fractions = {c: read(f"fraction/frac{c}.tif") for c in ("forest", "other")}
eligible = np.argwhere(domain & (fractions["forest"] > .2) & (fractions["other"] > .2))
r, c = map(int, eligible[len(eligible)//2])
x, y = rasterio.transform.xy(grid[1], r, c)
lon, lat = transform(grid[0], "EPSG:4326", [x], [y])
example = dict(row_zero_based=r, column_zero_based=c, longitude=lon[0], latitude=lat[0],
               crs=str(grid[0]), model_resolution_m=300, profiles={})
for cover in ("forest", "other"):
    start = 0.
    profile = []
    for layer in (1, 2, 3):
        thickness = float(read(f"table2map/soildep{layer}_{cover}.tif")[r,c])
        edges = [0.,50.,150.,300.,600.,1000.,float("inf")]
        overlap = [max(0., min(start+thickness, edges[i+1])-max(start,edges[i])) for i in range(6)]
        assert np.isclose(sum(overlap), thickness)
        profile.append(dict(layer=layer,start_mm=start,end_mm=start+thickness,
                            thickness_mm=thickness,overlap_mm=overlap,
                            weights=[v/thickness for v in overlap]))
        start += thickness
    example["profiles"][cover] = profile
(OUT / "example_cell.json").write_text(json.dumps(example, indent=2)+"\n")

plt.rcParams.update({"font.size":11, "axes.titlesize":12})
fig, axes = plt.subplots(3,2,figsize=(10,13),layout="constrained")
settings = [
    ("table2map/soildep2_{}.tif", "Layer 2 thickness", "mm", "viridis", False),
    ("soilhyd/thetas2_{}.tif", "Layer 2 saturated water content", "m³/m³", "cividis", False),
    ("soilhyd/ksat2_{}.tif", "Layer 2 saturated conductivity", "mm/day (log scale)", "viridis", True),
]
for row,(template,label,unit,cmap,is_log) in enumerate(settings):
    data = {cover:np.where(domain & (fractions[cover]>0),read(template.format(cover)),np.nan)
            for cover in ("forest","other")}
    vmin=min(np.nanmin(v) for v in data.values())
    vmax=max(np.nanmax(v) for v in data.values())
    norm = LogNorm(vmin=vmin,vmax=vmax) if is_log else Normalize(vmin=vmin,vmax=vmax)
    for col,cover in enumerate(("forest","other")):
        ax=axes[row,col]
        im=ax.imshow(np.ma.masked_invalid(data[cover]),extent=extent,origin="upper",
                     cmap=cmap,norm=norm,interpolation="nearest")
        ax.contour(domain.astype(float),levels=[.5],extent=extent,origin="upper",
                   colors="0.45",linewidths=.35)
        ax.plot(x/1000,y/1000,"+",color="red",markersize=8,markeredgewidth=1.4)
        ax.set_title(f"{label}\n{cover.capitalize()}")
        ax.set_xlabel("UTM easting (km)")
        ax.set_ylabel("UTM northing (km)")
        ax.xaxis.set_major_locator(MaxNLocator(4))
        ax.yaxis.set_major_locator(MaxNLocator(5))
    fig.colorbar(im,ax=list(axes[row]),label=unit,shrink=.85,pad=.02)
fig.suptitle("Existing soil maps: forest and other cover\nBasin 4061001260 · EPSG:32645 · 300 m",fontsize=15)
fig.supxlabel("Red +: example cell. White: outside basin or cover fraction = 0.\n"
               "Hydraulic maps generated 16 Nov 2026 using the earlier download workflow; regeneration pending.",fontsize=10)
fig.savefig(OUT/"forest-other-layer2.png",dpi=180)
plt.close(fig)
print(json.dumps(example,indent=2))
print("Figure:",OUT/"forest-other-layer2.png")
