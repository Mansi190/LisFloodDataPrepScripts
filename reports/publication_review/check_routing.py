"""Check the saved routing graph against terrain without changing any model files."""
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from netCDF4 import Dataset
from scipy.ndimage import uniform_filter

HERE = Path(__file__).resolve().parent
REGIONS = HERE.parents[1] / "regions"
CASES = {
    "Sankh": ("lev6_4061001260_single", "experiments/calibration_4120998630_20261123_runtime2"),
    "Gunupur": ("lev12_4121059830_catchment", "run_01"),
}


def scan(region, experiment):
    maps = region / "inputs/maps"
    station = region / "calibration" / experiment / "catchments/1/maps"
    with rasterio.open(station / "ldd.map") as ldd, rasterio.open(
            maps / "dem_30m.tif") as fine, rasterio.open(maps / "dem_300m.tif") as coarse:
        directions = ldd.read(1)
        active = ldd.read_masks(1) > 0
        with Dataset(station / "ldd.nc") as nc:
            np.testing.assert_array_equal(directions[active], nc["Band1"][:][active])
            np.testing.assert_allclose(nc["x"][:], ldd.transform.c + 300 * (np.arange(ldd.width) + .5))
            np.testing.assert_allclose(nc["y"][:], ldd.transform.f - 300 * (np.arange(ldd.height) + .5))
        if (fine.crs != coarse.crs or fine.res != (30, 30) or coarse.res != (300, 300)
                or ldd.res != coarse.res or not np.isin(directions[active], np.arange(1, 10)).all()):
            raise ValueError("Unexpected study grid")
        x0, y0 = (~coarse.transform) * (ldd.transform.c, ldd.transform.f)
        col, row = (~fine.transform) * (coarse.transform.c, coarse.transform.f)
        offsets = np.array([x0, y0, col, row])
        np.testing.assert_allclose(offsets, np.rint(offsets), atol=1e-6)
        x0, y0, col, row = np.rint(offsets).astype(int)
        # PCRaster numbers the eight neighbours like a numeric keypad. 5 ends a path.
        i, j = np.where(active & (directions != 5))
        code = directions[i, j].astype(int) - 1
        u, v = i + 1 - code // 3, j + code % 3 - 1
        if min(u.min(), v.min()) < 0 or not active[u, v].all():
            raise ValueError("A link leaves the catchment")
        z = fine.read(1)
        if not np.isfinite(z).all() or (z == fine.nodata).any():
            raise ValueError("Review missing DEM cells before computing block means")
        # At each upper left fine pixel, take the mean over the following 10 x 10 block.
        means = uniform_filter(z, size=10, origin=-5, output=np.float64)
        origin = coarse.read(1)[y0:y0+ldd.height, x0:x0+ldd.width]
    i, j, u, v = (row + (i+y0)*10, col + (j+x0)*10,
                  row + (u+y0)*10, col + (v+x0)*10)
    np.testing.assert_allclose(means[i, j], origin[active & (directions != 5)], atol=.001)
    # East is positive x and north is positive y. The graph stays fixed.
    def downhill(east, north, source_i=i, source_j=j, dest_i=u, dest_j=v):
        a = means[source_i - north, source_j + east]
        b = means[dest_i - north, dest_j + east]
        return float(np.mean(a - b > 1e-6))

    # Use the same interior edges for every shift, including the refinement window.
    keep = np.ones(len(i), bool)
    for coord, size in zip([i, j, u, v], means.shape * 2):
        keep &= (coord >= 85) & (coord <= size - 10 - 85)
    edges = [x[keep] for x in (i, j, u, v)]
    candidates = [(x, y) for x in range(-80, 81, 10) for y in range(-80, 81, 10)]
    coarse_scores = {(x, y): downhill(x, y, *edges) for x, y in candidates}
    cx, cy = max(coarse_scores, key=coarse_scores.get)
    refined = {(x, y): downhill(x, y, *edges) for x in range(cx-5, cx+6)
               for y in range(cy-5, cy+6)}
    ex, ny = max(refined, key=refined.get)
    stats = dict(links=len(i), header_downhill=downhill(0, 0),
                 zero_index_east_m=-30*col, zero_index_north_m=30*row,
                 zero_index_downhill=downhill(-col, row), interior_links=int(keep.sum()),
                 peak_east_m=30*ex, peak_north_m=30*ny, peak_interior_downhill=refined[ex, ny])
    return stats, coarse_scores


if __name__ == "__main__":
    results, surface = [], []
    for site, (region, experiment) in CASES.items():
        stats, grid = scan(REGIONS / region, experiment)
        results.append(dict(site=site, **stats))
        surface.extend(dict(site=site, east_m=x*30, north_m=y*30, downhill=val)
                       for (x, y), val in grid.items())
    print(pd.DataFrame(results).to_string(index=False))
    pd.DataFrame(results).to_csv(HERE / "routing_check.csv", index=False)
    pd.DataFrame(surface).to_csv(HERE / "offset_scan.csv", index=False, float_format="%.7f")
