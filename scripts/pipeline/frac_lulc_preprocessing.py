"""
=============================================================================
LISFLOOD LULC FRACTIONS MAP GENERATOR (GEE Version)
=============================================================================
"""

import os
from contextlib import ExitStack
from datetime import datetime
from tempfile import TemporaryDirectory
import json
from pathlib import Path
import sys
import numpy as np
import warnings
warnings.filterwarnings("ignore")

import pipeline_config as _cfg
from utils import (GridInfo, log, check_imports, make_dirs, ee_export_tiled,
                            gdal_convert_netcdf, load_grid, save_aligned, reproject_to_grid,
                            init_ee)

AREA_TIF        = _cfg.AREA_TIF
OUTPUT_DIR      = _cfg.DIR_FRACTION
RESOLUTION_M    = _cfg.RESOLUTION_M
import glc_fcs_classes as glc
from corestack_classes import (
    annual_source, STATIC_REFERENCE_YEAR, CORESTACK_START_YEAR,
    get_lulc_asset, LULC_START_YEAR, LULC_YEARS, ANNUAL_FRACTIONS, MAPPING_VERSION, FRACTION_CLASSES, OTHER_CLASSES, CLASS_FRACTIONS, ZERO_FRACTIONS,
    VALID_CLASSES, EXPORT_BANDS, provenance, validate_fractions as check_fractions,
)

def _write_convert_script(tif_paths: dict):
    sh_path = os.path.join(OUTPUT_DIR, "manual_convert.sh")
    with open(sh_path, "w") as f:
        f.write("#!/bin/bash\n# Run this if gdal_translate was not found during script execution\n")
        f.write("# sudo apt install gdal-bin\n\n")
        for name, tif in tif_paths.items():
            out = tif.replace(".tif", ".nc")
            f.write(f"gdal_translate -of netCDF -co FORMAT=NC4 -co COMPRESS=DEFLATE {tif} {out}\n")
    log(f"  manual_convert.sh written -> {sh_path}")

def convert_to_netcdf(tif_paths: dict) -> dict:
    log("STEP 4 - Converting GeoTIFFs -> NetCDF .nc", "STEP")
    nc_paths = {}
    for name, tif_path in tif_paths.items():
        nc_path = tif_path.replace(".tif", ".nc")
        if gdal_convert_netcdf(tif_path, nc_path):
            import netCDF4
            with netCDF4.Dataset(nc_path, 'r+') as ds:
                ds.mapping_version = MAPPING_VERSION
                ds.source_asset = get_lulc_asset(STATIC_REFERENCE_YEAR)
                ds.coverage_policy = 'recognized-area-v1'
            nc_paths[name] = nc_path
            log(f"  {name}.nc  V")
        else:
            raise RuntimeError(f"NetCDF conversion failed: {nc_path}")
    return nc_paths

def validate_alignment(tif_paths: dict, info: GridInfo):
    log("STEP 5 - Validating alignment of all outputs", "STEP")
    import rasterio
    TOLERANCE = 0.01

    print("\n  ALIGNMENT PROOF - every file must show identical values:")
    print(f"  {'File':<20} {'Origin (E, N)':<32} {'Size':<14} {'Pixel':<8} {'CRS'}")
    print(f"  {'-'*20} {'-'*32} {'-'*14} {'-'*8} {'-'*20}")

    errors = []
    for name, path in tif_paths.items():
        if not os.path.exists(path):
            errors.append(f"    {name}: file missing")
            continue
        with rasterio.open(path) as src:
            t     = src.transform
            crs   = str(src.crs)
            w, h  = src.width, src.height

            print(f"  {name+'.tif':<20} "
                  f"({t.c:.2f}, {t.f:.2f}){'':<14} "
                  f"{w}x{h}{'':<6} "
                  f"{t.a:.1f}m    "
                  f"{crs}")

            if src.crs and src.crs.to_epsg() != info.crs.to_epsg():
                errors.append(f"    {name}: CRS {src.crs} != {info.crs}")
            if w != info.width or h != info.height:
                errors.append(f"    {name}: size {w}x{h} != {info.width}x{info.height}")
            if abs(t.c - info.transform.c) > TOLERANCE:
                errors.append(f"    {name}: origin_x {t.c:.4f} != {info.transform.c:.4f}")
            if abs(t.f - info.transform.f) > TOLERANCE:
                errors.append(f"    {name}: origin_y {t.f:.4f} != {info.transform.f:.4f}")

    print()
    if errors:
        print("  X  ALIGNMENT FAILURES:")
        for e in errors:
            print(e)
        sys.exit(1)
    else:
        log("  All outputs pass alignment check  V  *", "DONE")

def compute_and_download_gee_lulc(info, year, *, use_glc):
    asset = glc.ASSET if use_glc else get_lulc_asset(year)
    filename = f'glc_fcs30d_{year}.tif' if use_glc else f'lulc_raw_gee_classes_{year}_{year+1}.tif'
    cached = os.path.join(_cfg.DIR_RAW, filename)
    if os.path.exists(cached):
        log(f'Using cached LULC export: {cached}')
        return cached  # Schema/source checks happen before local processing.
    log("STEP 2 - Computing LULC fractions in GEE...", "STEP")
    
    try:
        import ee
        import geemap
    except ImportError:
        log("Missing: earthengine-api geemap", "ERROR")
        sys.exit(1)
        
    init_ee(_cfg.GEE_PROJECT)

    t = info.transform
    xmin, ymax = t.c, t.f
    xmax, ymin = xmin + t.a * info.width, ymax + t.e * info.height

    buf = 2000  # 2km buffer
    region = ee.Geometry.Rectangle(
        [xmin - buf, ymin - buf, xmax + buf, ymax + buf], 
        proj=str(info.crs), 
        geodesic=False
    )

    if use_glc:
        labels = glc.labels(ee, region, year)
        groups, valid, bands = glc.FRACTION_CLASSES, glc.VALID_CLASSES, glc.EXPORT_BANDS
    else:
        labels = ee.Image(asset).select('predicted_label')
        groups, valid, bands = FRACTION_CLASSES, VALID_CLASSES, EXPORT_BANDS
    labels = labels.unmask(0)

    def class_mask(classes):
        return labels.remap(list(classes), [1] * len(classes), 0)

    def aggregate(image, name, reducer):
        return (image.reduceResolution(reducer=reducer, maxPixels=1024)
                .reproject(crs=str(info.crs), scale=_cfg.RESOLUTION_M).rename(name).toFloat())

    masks = {name: class_mask(classes) for name, classes in groups.items()}
    if not use_glc:
        masks.update({f'fracother_class{c}': labels.eq(c) for c in OTHER_CLASSES})
    masks['fracvalid'] = class_mask(valid)
    if use_glc:
        masks['ice'] = labels.eq(220)
        masks['unknown'] = class_mask((*valid, *glc.FILL_CLASSES, 220)).Not()
    images = [aggregate(image, name, ee.Reducer.mean()) for name, image in masks.items()]
    if not use_glc:
        images.insert(0, aggregate(labels, 'lulc', ee.Reducer.mode()))
    combined = ee.Image.cat(*images)

    import rasterio
    make_dirs(_cfg.DIR_RAW)
    log(f"Downloading GEE LULC data to {cached}...")
    with TemporaryDirectory(dir=_cfg.DIR_RAW) as tmp:
        raw_tif = os.path.join(tmp, os.path.basename(cached))
        ee_export_tiled(combined, raw_tif, _cfg.RESOLUTION_M, info.crs, region)
        with rasterio.open(raw_tif, 'r+') as dst:
            if dst.count != len(bands):
                raise ValueError('Incomplete LULC export')
            dst.descriptions = bands
            dst.update_tags(mapping_version=glc.MAPPING_VERSION if use_glc else MAPPING_VERSION,
                            source_asset=asset, source_band=glc.band(year) if use_glc else 'predicted_label')
        os.replace(raw_tif, cached)
    return cached


def process_local_lulc(raw_tif, mask_arr, year, maps_dir, *, use_glc):
    import rasterio
    asset = glc.ASSET if use_glc else get_lulc_asset(year)
    band_names = glc.EXPORT_BANDS if use_glc else EXPORT_BANDS
    version = glc.MAPPING_VERSION if use_glc else MAPPING_VERSION
    tif_paths = {}
    aligned_bands = {}
    with rasterio.open(raw_tif) as src:
        tags = src.tags()
        if (src.descriptions != band_names or tags.get('mapping_version') != version
                or tags.get('source_asset') != asset
                or (use_glc and tags.get('source_band') != glc.band(year))):
            raise ValueError(f'Stale LULC cache: {raw_tif}')
        raw_data = src.read().astype('float32')
        for i, name in enumerate(band_names):
            band_arr = raw_data[i]
            src_nd = src.nodata if src.nodata is not None else -9999
            band_arr[band_arr == src_nd] = np.nan
            
            # LULC gets nearest neighbor, fractions get bilinear
            resamp = "nearest" if name == 'lulc' else "bilinear"
            
            aligned = reproject_to_grid(
                src_array=band_arr,
                src_transform=src.transform,
                src_crs=src.crs,
                like=AREA_TIF,
                src_nodata=np.nan,
                dst_nodata=-9999,
                resampling_method=resamp
            ).astype(np.float32)
            aligned_bands[name] = aligned

    domain = mask_arr > 0
    if use_glc:
        for key, label in [('ice', 'permanent ice/snow (220)'), ('unknown', 'unmapped labels')]:
            count = np.count_nonzero(aligned_bands.pop(key)[domain] > 0)
            if count:
                raise ValueError(f'GLC_FCS30D {year}: review {label} in {count} active cells')
    coverage = aligned_bands['fracvalid']
    if not np.all(np.isfinite(coverage[domain]) & (coverage[domain] > 0) & (coverage[domain] <= 1)):
        raise ValueError('Zero or invalid LULC coverage inside model domain')
    # Ratio of aggregated class area to recognized area is the masked weighted
    # mean. Retain numerator/denominator separately through alignment so cells
    # with less coverage do not receive the same weight as complete cells.
    total = sum(aligned_bands[n] for n in FRACTION_CLASSES)
    if not np.allclose(total[domain], coverage[domain], atol=1e-4, rtol=0):
        raise ValueError('Class area does not match valid coverage')
    fractions = tuple(FRACTION_CLASSES) if use_glc else (*FRACTION_CLASSES, *CLASS_FRACTIONS)
    for name in fractions:
        normalized = np.full(coverage.shape, np.nan, dtype='float32')
        np.divide(aligned_bands[name], coverage, out=normalized, where=domain)
        aligned_bands[name] = normalized
    partial = domain & (coverage < 1 - 1e-6)
    log(f'Recognized-area fractions: {int(partial.sum())} partial cells; '
        f'minimum coverage {float(coverage[domain].min()):.6f}')
    if not use_glc and not np.all(np.isin(aligned_bands['lulc'][domain], VALID_CLASSES)):
        raise ValueError('Unknown CoreStack label inside model domain')
    results = {name: np.where(domain, arr, -9999).astype('float32')
               for name, arr in aligned_bands.items()}
    for name in ZERO_FRACTIONS:
        results[name] = np.where(domain, 0, -9999).astype('float32')
    check_fractions(results, domain, require_classes=not use_glc, require_zero=True)
    if not use_glc and year == STATIC_REFERENCE_YEAR:
        for name, final in results.items():
            tif_paths[name] = os.path.join(maps_dir, f'{name}.tif')
            save_aligned(final, tif_paths[name], 'float32', -9999, like=AREA_TIF)
            with rasterio.open(tif_paths[name], 'r+') as dst:
                dst.update_tags(mapping_version=MAPPING_VERSION, source_asset=asset, coverage_policy='recognized-area-v1')
    report = glc.provenance(year) if use_glc else provenance(year)
    report['domain_cells'] = int(domain.sum())
    report['coverage'] = dict(partial_cells=int(partial.sum()),
        minimum=float(coverage[domain].min()), mean=float(coverage[domain].mean()),
        cells_below_97_percent=int(np.sum(domain & (coverage < .97))),
        maximum_scale_factor=float((1 / coverage[domain]).max()),
        method='Aligned class-area numerator divided by aligned recognized-area denominator; equivalent to masked weighted aggregation.',
        source_cache=str(raw_tif))
    report['mean_fractions'] = {n: float(results[n][domain].mean())
                                for n in (*FRACTION_CLASSES, *ZERO_FRACTIONS)}
    return tif_paths, results, report


def create_annual_stack(stack, directory, name, info):
    import netCDF4
    ds = stack.enter_context(netCDF4.Dataset(directory / f'{name}_annual.nc', 'w'))
    ds.crs = str(info.crs)
    ds.mapping_version = MAPPING_VERSION
    ds.glc_mapping_version = glc.MAPPING_VERSION
    ds.source_assets = json.dumps([annual_source(y) for y in LULC_YEARS])
    ds.createDimension('time', len(LULC_YEARS))
    time = ds.createVariable('time', 'i4', ('time',))
    time.units = f'days since {LULC_START_YEAR}-01-01 00:00:00'
    time.calendar = 'standard'
    time[:] = netCDF4.date2num([datetime(y, 1, 1) for y in LULC_YEARS], time.units)
    t = info.transform
    for axis, size, origin, step in [('y', info.height, t.f, t.e), ('x', info.width, t.c, t.a)]:
        ds.createDimension(axis, size)
        ds.createVariable(axis, 'f8', (axis,))[:] = origin + (np.arange(size) + .5) * step
    data = ds.createVariable(name, 'f4', ('time', 'y', 'x'), fill_value=-9999.,
                             zlib=True, chunksizes=(1, min(512, info.height), min(512, info.width)))
    data.units = '1'
    return data


def generate_fractions(info, mask):
    # Publish only after every year has passed the grid and partition checks.
    with TemporaryDirectory(dir=OUTPUT_DIR) as tmp:
        directory = Path(tmp)
        reports = {}
        overlap = {}
        domain = mask > 0
        with ExitStack() as stack:
            outputs = {n: create_annual_stack(stack, directory, n, info) for n in ANNUAL_FRACTIONS}
            for i, year in enumerate(LULC_YEARS):
                use_glc = year < CORESTACK_START_YEAR
                raw = compute_and_download_gee_lulc(info, year, use_glc=use_glc)
                paths, results, reports[year] = process_local_lulc(raw, mask, year, directory, use_glc=use_glc)
                if year == STATIC_REFERENCE_YEAR:
                    validate_alignment(paths, info)
                    reference = paths
                if CORESTACK_START_YEAR <= year <= glc.LAST_YEAR:
                    raw = compute_and_download_gee_lulc(info, year, use_glc=True)
                    _, comparison, audit = process_local_lulc(raw, mask, year, directory, use_glc=True)
                    differences = {}
                    for name in FRACTION_CLASSES:
                        diff = comparison[name][domain] - results[name][domain]
                        differences[name] = dict(mean_glc_minus_corestack=float(diff.mean()),
                                                 mean_absolute_difference=float(np.abs(diff).mean()))
                    overlap[year] = dict(glc=audit, differences=differences)
                    del comparison
                for name, variable in outputs.items():
                    variable[i] = results[name]
                del results
        report = dict(reports[STATIC_REFERENCE_YEAR], annual=reports, overlap=overlap)
        (directory / 'corestack_provenance.json').write_text(json.dumps(report, indent=2) + '\n')
        convert_to_netcdf(reference)
        for path in directory.iterdir():
            path.replace(Path(OUTPUT_DIR) / path.name)
    tif_paths = {name: os.path.join(OUTPUT_DIR, f'{name}.tif') for name in reference}
    _write_convert_script(tif_paths)
    log(f"Static reference: {STATIC_REFERENCE_YEAR}. Annual fractions: {LULC_YEARS[0]}–{LULC_YEARS[-1]} in {OUTPUT_DIR}", "DONE")


def main():
    print("\n" + "=" * 62)
    print("  LISFLOOD LULC MAP GENERATOR (GEE Version)")
    print(f"  Reference raster : {AREA_TIF}")
    print("=" * 62 + "\n")

    check_imports(["rasterio", "numpy", "geemap"])
    make_dirs(OUTPUT_DIR)

    log("STEP 1 - Load canonical grid (locks all alignment to area.tif)", "STEP")
    info, mask = load_grid(AREA_TIF)

    generate_fractions(info, mask)

if __name__ == "__main__":
    main()
