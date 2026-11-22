"""JRC soil-layer equations using SoilGrids, Fan groundwater and CoreStack fractions."""
import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import reproject, transform_bounds, transform as transform_xy
from rasterio.windows import Window, from_bounds

import pipeline_config as cfg
from corestack_classes import CROP_CLASSES, OTHER_CLASSES, read_fractions, provenance
from utils import gdal_convert_netcdf

NODATA = -9999.0
# User-approved on 2026-11-03: follow the documented indicative minimum,
# rather than introducing an arbitrary epsilon solely to avoid division by zero.
MIN_THIRD_LAYER_MM = 50.0
MIN_DEPTH_REFERENCE = "https://ec-jrc.github.io/lisflood-code/5_annex_input-maps-standard-modules/"
MIN_DEPTH_REASON = "LISFLOOD standard-module input-map documentation lists an indicative minimum of 50 mm for each soil layer, including layer 3."
THIRD_LAYER_POLICY = "minimum-50mm-after-model-grid-averaging-and-gap-fill"
METHOD_URL = "https://ec-jrc.github.io/lisflood-code/4_Static-Maps_land-use-depending/"
# Explicit proxies in mm: CoreStack does not identify crop or tree species.
FOREST_ROOT_MM = 1500.0
OTHER_ROOT_MM = {**dict.fromkeys(CROP_CLASSES, 1000.), 7: 0., 12: 900.}
FILL_ARCMIN = (1, 3, 15, 60, 180, 900, 3600)


def layers(total, roots):
    """Literal JRC equations, in mm; no additional total/third-layer floor."""
    first = np.full(np.shape(total), 50.0)
    second = np.maximum(50, np.where(total <= 300, (total - 50) / 2,
                                    np.minimum(roots, total - 350)))
    return first, second, total - first - second


def root_depth(fractions):
    """Fraction-weighted rooting depth within CoreStack's other cover."""
    denominator = sum(fractions.values())
    numerator = sum(fractions[c] * OTHER_ROOT_MM[c] for c in OTHER_ROOT_MM)
    result = np.full(denominator.shape, np.nan)
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result


def centres(grid):
    rows, cols = np.indices((grid["height"], grid["width"]))
    x, y = rasterio.transform.xy(grid["transform"], rows.ravel(), cols.ravel())
    lon, lat = transform_xy(grid["crs"], "EPSG:4326", x, y)
    return np.asarray(lon), np.asarray(lat)


def fill_missing(source, native, target, grid, domain):
    """Unweighted native-pixel bin means, finest first, then JRC's zero fallback.

    Bins use the available input extent, not unprovided global source pixels.
    Finite values are retained, including shallow or negative layer thicknesses.
    """
    result = target.copy()
    valid = np.isfinite(source).ravel()
    lon, lat = centres(native)
    x, y = centres(grid)
    for arcmin in FILL_ARCMIN:
        missing = np.flatnonzero(domain & ~np.isfinite(result))
        if not len(missing) or not valid.any():
            break
        size = arcmin / 60
        ncols = round(360 / size)
        def keys(lon, lat):
            col = np.clip(np.floor((lon + 180) / size), 0, ncols - 1).astype('int64')
            row = np.clip(np.floor((90 - lat) / size), 0, round(180 / size) - 1).astype('int64')
            return row * ncols + col
        bins, inverse, counts = np.unique(keys(lon[valid], lat[valid]),
                                          return_inverse=True, return_counts=True)
        means = np.bincount(inverse, weights=source.ravel()[valid]) / counts
        wanted = keys(x[missing], y[missing])
        indices = np.searchsorted(bins, wanted)
        found = indices < len(bins)
        found[found] &= bins[indices[found]] == wanted[found]
        result.ravel()[missing[found]] = means[indices[found]]
    result[domain & ~np.isfinite(result)] = 0
    return result


def warp(array, source, target, method):
    result = np.full((target["height"], target["width"]), np.nan, dtype="float64")
    reproject(array.astype("float64"), result,
              src_transform=source["transform"], src_crs=source["crs"],
              dst_transform=target["transform"], dst_crs=target["crs"],
              src_nodata=np.nan, dst_nodata=np.nan, resampling=method)
    return result


def read_aligned(path, grid):
    with rasterio.open(path) as src:
        if (src.crs != grid["crs"] or src.transform != grid["transform"]
                or src.shape != (grid["height"], grid["width"])):
            raise ValueError(f"Grid does not match area.tif: {path}")
        return src.read(1, masked=True).astype("float64").filled(np.nan)


def native_bedrock(path, grid):
    """Read only the native bedrock window covering the model grid + one pixel."""
    with rasterio.open(path) as src:
        if not src.crs or src.transform.b or src.transform.d or src.count != 1:
            raise ValueError("Bedrock must be a single-band, north-up georeferenced raster")
        bounds = rasterio.transform.array_bounds(grid["height"], grid["width"], grid["transform"])
        bounds = transform_bounds(grid["crs"], src.crs, *bounds, densify_pts=21)
        w = from_bounds(*bounds, transform=src.transform)
        left, top = np.floor([w.col_off, w.row_off]).astype(int) - 1
        right, bottom = np.ceil([w.col_off + w.width, w.row_off + w.height]).astype(int) + 1
        window = Window(left, top, right-left, bottom-top)
        data = src.read(1, window=window, boundless=True, masked=True).astype("float64").filled(np.nan)
        # ISRIC BDTICM physical units are cm; honour any encoded scale/offset.
        data = (data * src.scales[0] + src.offsets[0]) * 10.0
        native = dict(crs=src.crs, transform=src.window_transform(window),
                      height=data.shape[0], width=data.shape[1])
    return data, native


def groundwater_on_native(path, native, units, positive="down"):
    with rasterio.open(path) as src:
        if not src.crs or src.count != 1:
            raise ValueError("Use a georeferenced single-band Fan raster or a static NetCDF variable")
        # Nearest retains the original coarse estimates; does not imply finer information.
        with WarpedVRT(src, crs=native["crs"], transform=native["transform"],
                       width=native["width"], height=native["height"],
                       dtype="float64", nodata=np.nan, resampling=Resampling.nearest) as vrt:
            data = vrt.read(1, masked=True).filled(np.nan)
        sign = -1 if positive == "up" else 1
        return sign * (data * src.scales[0] + src.offsets[0]) * {"m": 1000, "cm": 10, "mm": 1}[units]


def save_tif(path, array, grid, domain, **tags):
    profile = dict(driver="GTiff", width=grid["width"], height=grid["height"],
                   crs=grid["crs"], transform=grid["transform"], count=1,
                   dtype="float32", nodata=NODATA, compress="lzw")
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.where(domain & np.isfinite(array), array, NODATA).astype("float32"), 1)
        dst.update_tags(soil_depth_method="JRC_CoreStack", **tags)


def run(args):
    import netCDF4
    with rasterio.open(args.area) as src:
        grid = src.profile.copy()
        domain = src.read(1, masked=True).filled(0) > 0
    if not domain.any():
        raise ValueError("Empty model domain")
    fraction_maps = read_fractions(args.fractions, grid, domain, require_classes=True)
    fractions = {c: fraction_maps[f'fracother_class{c}'] for c in OTHER_CLASSES}
    roots = root_depth(fractions)
    bedrock, native = native_bedrock(args.bedrock, grid)
    groundwater = groundwater_on_native(args.groundwater, native, "m", args.groundwater_positive)
    total = np.minimum(bedrock, groundwater)
    # Class fractions are on the model grid; nearest sampling retains their values.
    roots = warp(roots, grid, native, Resampling.nearest)
    maps = {}
    for cover, root in [("forest", FOREST_ROOT_MM), ("other", roots)]:
        for i, source in enumerate(layers(total, root), 1):
            target = warp(source, native, grid, Resampling.average)
            maps[f"soildep{i}_{cover}"] = fill_missing(source, native, target, grid, domain)

    # Apply the documented indicative 50 mm minimum to final third-layer cells.
    # Layers 1/2 and third-layer depths already >= 50 mm remain unchanged.
    corrections = {}
    for cover in ('forest', 'other'):
        name = f'soildep3_{cover}'
        arr = maps[name]
        shallow = domain & (arr < MIN_THIRD_LAYER_MM)
        added = np.where(shallow, MIN_THIRD_LAYER_MM - arr, 0)
        corrections[name] = dict(raised_to_minimum_cells=int(shallow.sum()),
                                 negative_before_cells=int(np.sum(domain & (arr < 0))),
                                 minimum_before_mm=float(arr[domain].min()),
                                 mean_total_depth_increase_mm=float(added[domain].mean()),
                                 maximum_total_depth_increase_mm=float(added[domain].max()))
        maps[name] = np.where(shallow, MIN_THIRD_LAYER_MM, arr)

    args.output.mkdir(parents=True, exist_ok=True)
    stats = {}
    for name, arr in maps.items():
        tif, nc = args.output / f"{name}.tif", args.output / f"{name}.nc"
        if tif.is_symlink() or nc.is_symlink():
            raise ValueError(f"Output is a shared symlink: {name}")
        save_tif(tif, arr, grid, domain, units="mm", third_layer_policy=THIRD_LAYER_POLICY, minimum_third_layer_mm=str(MIN_THIRD_LAYER_MM),
                 minimum_depth_reference=MIN_DEPTH_REFERENCE, minimum_depth_reason=MIN_DEPTH_REASON)
        if not gdal_convert_netcdf(str(tif), str(nc)):
            raise RuntimeError(f"NetCDF conversion failed: {nc}")
        with netCDF4.Dataset(nc, "r+") as ds:
            ds.soil_depth_method = "JRC_CoreStack"
            ds.third_layer_policy = THIRD_LAYER_POLICY
            ds.minimum_third_layer_mm = MIN_THIRD_LAYER_MM
            ds.minimum_depth_reference = MIN_DEPTH_REFERENCE
            ds.minimum_depth_reason = MIN_DEPTH_REASON
            ds["Band1"].units = "mm"
        stats[name] = dict(mean_mm=float(arr[domain].mean()),
                          below_50_cells=int(np.sum(arr[domain] < 50 - 1e-6)),
                          negative_cells=int(np.sum(arr[domain] < 0)))
    report = dict(minimum_third_layer_mm=MIN_THIRD_LAYER_MM,
                  correction_reason=MIN_DEPTH_REASON, correction_reference=MIN_DEPTH_REFERENCE,
                  decision_date="2026-11-03", decision="User approved the documented 50 mm minimum; supersedes negative-to-zero correction, which caused division by zero in LISFLOOD 5.",
                  third_layer_policy=THIRD_LAYER_POLICY, third_layer_corrections=corrections, corestack=provenance(), method=METHOD_URL, bedrock=str(args.bedrock),
                  groundwater=str(args.groundwater), groundwater_version=args.groundwater_version,
                  groundwater_positive=args.groundwater_positive,
                  corestack_fractions=str(args.fractions), forest_root_mm=FOREST_ROOT_MM,
                  other_roots_mm=OTHER_ROOT_MM, cells=int(domain.sum()), layers=stats,
                  gap_fill="Unweighted native pixel means in available source window; final fallback zero")
    (args.output / "soil_depth_provenance.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    return 0


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--area", type=Path, default=Path(cfg.AREA_TIF))
    p.add_argument("--fractions", type=Path, default=Path(cfg.DIR_FRACTION))
    p.add_argument("--bedrock", default=str(Path(cfg.DIR_RAW) / "BDTICM_2017_basin_cm.tif"))
    p.add_argument("--groundwater", default=str(Path(cfg.DIR_RAW) / "Fan2017_WTD_annualmean_basin_m.tif"))
    p.add_argument("--groundwater-version", choices=["2013", "2017"], default="2017")
    p.add_argument("--groundwater-positive", choices=["up", "down"], default="up")
    p.add_argument("--output", type=Path, default=Path(cfg.DIR_TABLE2MAP))
    return p


if __name__ == "__main__":
    raise SystemExit(run(parser().parse_args()))
