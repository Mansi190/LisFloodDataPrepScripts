"""
=============================================================================
LISFLOOD LULC FRACTIONS MAP GENERATOR (GEE Version)
=============================================================================
"""

import os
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
from corestack_classes import (
    ASSET, MAPPING_VERSION, FRACTION_CLASSES, OTHER_CLASSES, ZERO_FRACTIONS,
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
                ds.source_asset = ASSET
                ds.coverage_policy = 'recognized-area-v1'
            nc_paths[name] = nc_path
            log(f"  {name}.nc  V")
        else:
            raise RuntimeError(f"NetCDF conversion failed: {nc_path}")
    _write_convert_script(tif_paths)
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

def validate_fractions(results, mask):
    check_fractions(results, mask > 0, require_classes=True, require_zero=True)


def compute_and_download_gee_lulc(info):
    cached = os.path.join(_cfg.DIR_RAW, 'lulc_raw_gee_classes.tif')
    if os.path.exists(cached):
        log(f'Using cached CoreStack export: {cached}')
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

    lulc10m = ee.Image(ASSET)
    lulc_label = lulc10m.select('predicted_label')

    # Include background/masked pixels in the coverage audit.
    lulc_label = lulc_label.unmask(0)
    def class_mask(classes):
        return lulc_label.remap(list(classes), [1] * len(classes), 0)

    # Process categorical LULC (Mode)
    lulc30m = lulc_label \
        .reduceResolution(reducer=ee.Reducer.mode(), maxPixels=1024) \
        .reproject(crs=str(info.crs), scale=_cfg.RESOLUTION_M) \
        .rename('lulc')

    # Function to process Fractions (Mean)
    def calculateFraction(image, name):
        return image.reduceResolution(reducer=ee.Reducer.mean(), maxPixels=1024) \
                    .reproject(crs=str(info.crs), scale=_cfg.RESOLUTION_M) \
                    .rename(name)

    combined = lulc30m.toFloat()
    for name, classes in FRACTION_CLASSES.items():
        combined = combined.addBands(calculateFraction(class_mask(classes), name).toFloat())
    for class_id in OTHER_CLASSES:
        combined = combined.addBands(calculateFraction(
            lulc_label.eq(class_id), f"fracother_class{class_id}").toFloat())
    combined = combined.addBands(calculateFraction(class_mask(VALID_CLASSES), 'fracvalid').toFloat())

    raw_dir = _cfg.DIR_RAW
    make_dirs(raw_dir)
    make_dirs(OUTPUT_DIR)
    
    raw_tif = os.path.join(raw_dir, "lulc_raw_gee_classes.tif")
    if not os.path.exists(raw_tif):
        log(f"Downloading GEE LULC data to {raw_tif}...")
        ee_export_tiled(combined, raw_tif, _cfg.RESOLUTION_M, info.crs, region)
        import rasterio
        with rasterio.open(raw_tif, 'r+') as dst:
            if dst.count != len(EXPORT_BANDS):
                raise ValueError('Incomplete CoreStack export')
            dst.descriptions = EXPORT_BANDS
            dst.update_tags(mapping_version=MAPPING_VERSION, source_asset=ASSET)
    else:
        log(f"Raw GEE data already exists: {raw_tif}")
        
    return raw_tif

def process_local_lulc(raw_tif, mask_arr, info):
    log("STEP 3 - Aligning and masking outputs to area.tif...", "STEP")
    import rasterio
    tif_paths = {}
    maps_dir = OUTPUT_DIR
    
    band_names = EXPORT_BANDS
    aligned_bands = {}
    
    with rasterio.open(raw_tif) as src:
        if (src.count != len(EXPORT_BANDS) or src.descriptions != EXPORT_BANDS or
                src.tags().get('mapping_version') != MAPPING_VERSION or
                src.tags().get('source_asset') != ASSET):
            raise ValueError('Stale CoreStack cache: move the raw export aside and regenerate it')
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
    coverage = aligned_bands['fracvalid']
    if not np.all(np.isfinite(coverage[domain]) & (coverage[domain] > 0) & (coverage[domain] <= 1)):
        raise ValueError('Zero or invalid CoreStack coverage inside model domain')
    # Ratio of aggregated class area to recognized area is the masked weighted
    # mean. Retain numerator/denominator separately through alignment so cells
    # with less coverage do not receive the same weight as complete cells.
    total = sum(aligned_bands[n] for n in FRACTION_CLASSES)
    if not np.allclose(total[domain], coverage[domain], atol=1e-4, rtol=0):
        raise ValueError('Class area does not match valid coverage')
    for name in (*FRACTION_CLASSES, *(f'fracother_class{c}' for c in OTHER_CLASSES)):
        normalized = np.full(coverage.shape, np.nan, dtype='float32')
        np.divide(aligned_bands[name], coverage, out=normalized, where=domain)
        aligned_bands[name] = normalized
    partial = domain & (coverage < 1 - 1e-6)
    log(f'Recognized-area fractions: {int(partial.sum())} partial cells; '
        f'minimum coverage {float(coverage[domain].min()):.6f}')
    if not np.all(np.isin(aligned_bands['lulc'][domain], VALID_CLASSES)):
        raise ValueError('Unknown CoreStack label inside model domain')
    results = {name: np.where(domain, arr, -9999).astype('float32')
               for name, arr in aligned_bands.items()}
    for name in ZERO_FRACTIONS:
        results[name] = np.where(domain, 0, -9999).astype('float32')
    validate_fractions(results, mask_arr)
    # Validate the complete partition before writing any output.
    for name, final in results.items():
        tif_paths[name] = os.path.join(maps_dir, f'{name}.tif')
        save_aligned(final, tif_paths[name], 'float32', -9999, like=AREA_TIF)
        with rasterio.open(tif_paths[name], 'r+') as dst:
            dst.update_tags(mapping_version=MAPPING_VERSION, source_asset=ASSET, coverage_policy='recognized-area-v1')
    report = provenance()
    report['domain_cells'] = int(domain.sum())
    report['coverage'] = dict(partial_cells=int(partial.sum()),
        minimum=float(coverage[domain].min()), mean=float(coverage[domain].mean()),
        cells_below_97_percent=int(np.sum(domain & (coverage < .97))),
        maximum_scale_factor=float((1 / coverage[domain]).max()),
        method='Aligned class-area numerator divided by aligned recognized-area denominator; equivalent to masked weighted aggregation.',
        source_cache=str(raw_tif))
    report['mean_fractions'] = {n: float(results[n][domain].mean())
                                for n in (*FRACTION_CLASSES, *ZERO_FRACTIONS)}
    Path(maps_dir, 'corestack_provenance.json').write_text(json.dumps(report, indent=2) + '\n')

    return tif_paths, results

def print_summary(tif_paths: dict, map_paths: dict, info: GridInfo):
    print("\n" + "=" * 62)
    print("  *  DONE - All LISFLOOD LULC Maps perfectly aligned")
    print("=" * 62)
    print(f"\n  Grid    : {info.width} cols x {info.height} rows @ {RESOLUTION_M}m")
    print(f"  CRS     : {info.crs}")
    print(f"  Origin  : ({info.transform.c:.2f} m E, {info.transform.f:.2f} m N)\n")

    print("  LISFLOOD .ini (LULC section):")
    for key in ["lulc", "fracsealed", "fracwater", "fracforest", "fracother"]:
        val = map_paths.get(key, f"W  run manual_convert.sh for {key}.nc")
        print(f"    {key} = {val}")
    print(f"\n  Output : {OUTPUT_DIR}/maps/")
    print("=" * 62 + "\n")

def main():
    print("\n" + "=" * 62)
    print("  LISFLOOD LULC MAP GENERATOR (GEE Version)")
    print(f"  Reference raster : {AREA_TIF}")
    print("=" * 62 + "\n")

    check_imports(["rasterio", "numpy", "geemap"])
    make_dirs(OUTPUT_DIR)

    log("STEP 1 - Load canonical grid (locks all alignment to area.tif)", "STEP")
    info, mask = load_grid(AREA_TIF)

    raw_tif = compute_and_download_gee_lulc(info)
    tif_paths, results = process_local_lulc(raw_tif, mask, info)
    map_paths = convert_to_netcdf(tif_paths)
    validate_alignment(tif_paths, info)
    validate_fractions(results, mask)
    
    print_summary(tif_paths, map_paths, info)

if __name__ == "__main__":
    main()
