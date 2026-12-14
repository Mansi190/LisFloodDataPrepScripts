"""Plot six generated LISFLOOD inputs on the selected regional grid."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
import numpy as np
import rasterio

import pipeline_config as cfg


def main():
    maps = Path(cfg.DIR_MAPS)
    with rasterio.open(cfg.AREA_TIF) as grid:
        outside = grid.read(1) == 0
        transform, crs = grid.transform, grid.crs
    layers = [
        ("dem_300m", "Elevation", "m", "terrain", 1),
        ("gradient", "Terrain gradient", "%", "magma", 100),
        ("uparea", "Upstream drainage area", "km² · log scale", "Blues", 1),
        ("fraction/fracforest", "Forest cover", "% of cell", "Greens", 100),
        ("fraction/fracwater", "Water cover", "% of cell", "PuBu", 100),
        ("table2map/soildep3_forest", "Forest soil depth, layer 3", "m", "YlOrBr", 0.001),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(12, 9), layout="constrained")
    fig.suptitle(f"LISFLOOD inputs · Basin {cfg.BASIN_ID}\n"
                 f"HydroBASINS level {cfg.BASIN_LEVEL} · {cfg.BASIN_EXTENT} · {cfg.RESOLUTION_M} m")
    for ax, (name, title, units, cmap, factor) in zip(axes.flat, layers):
        with rasterio.open(maps / (name + ".tif")) as src:
            if src.shape != outside.shape or src.transform != transform or src.crs != crs:
                raise ValueError(f"{name} does not match the selected ROI grid")
            values = np.ma.masked_where(outside, src.read(1, masked=True)) * factor
        options = {}
        if name == "uparea":
            options["norm"] = LogNorm()
        elif name.startswith("fraction/"):
            options.update(vmin=0, vmax=100)
        im = ax.imshow(values, cmap=cmap, interpolation="nearest", **options)
        ax.set_title(title)
        ax.set_axis_off()
        fig.colorbar(im, ax=ax, orientation="horizontal", shrink=.85, pad=.025, label=units)
    output = Path(cfg.DIR_PLOTS) / "input_maps.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=155)
    plt.close(fig)
    print(output)


if __name__ == "__main__":
    main()
