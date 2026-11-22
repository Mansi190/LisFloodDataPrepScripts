"""
=============================================================================
LISFLOOD CHANNEL GEOMETRY AND SHARED UPSTREAM AREA
Upstream area is accumulated once on the final routing LDD. Channel roughness
uses the Burek et al. (2014) area/elevation equation; GEE supplies other geometry.
=============================================================================
"""

import os
import sys
import argparse
import hashlib
import json
from pathlib import Path
import warnings
import numpy as np
if not hasattr(np, 'in1d'):
    np.in1d = np.isin
warnings.filterwarnings("ignore")

import pipeline_config as _cfg
from utils import (GridInfo, log, check_imports, make_dirs, ee_export_tiled,
                            load_grid, save_aligned, reproject_to_grid,
                            init_ee)
AREA_TIF        = _cfg.AREA_TIF
OUTPUT_DIR      = _cfg.DIR_MAPS
RESOLUTION_M    = _cfg.RESOLUTION_M

def _sha256(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else hashlib.sha256(stream.read()).hexdigest()


def read_aligned(path, reference):
    """Read a map without resampling; reject mismatched grids."""
    import rasterio
    with rasterio.open(reference) as ref, rasterio.open(path) as src:
        if (src.shape != ref.shape or src.transform != ref.transform or src.crs != ref.crs):
            raise ValueError(f'{path}: grid differs from {reference}')
        return src.read(1, masked=True).astype('float64').filled(np.nan)


def grid_cell_area(reference):
    import rasterio
    with rasterio.open(reference) as src:
        t = src.transform
        if (not src.crs or not src.crs.is_projected or src.crs.linear_units != 'metre'
                or t.b != 0 or t.d != 0 or t.a <= 0 or t.e >= 0 or not np.isclose(t.a, -t.e)):
            raise ValueError('PCRaster requires a north-up square grid in metres')
        return abs(t.a * t.e)


def finalize_ldd(maps_dir):
    """Topography step: repair the domain LDD and synchronise all three formats."""
    import pcraster as pcr
    import rasterio
    maps = Path(maps_dir)
    reference = maps / 'area.tif'
    grid_cell_area(reference)
    active = read_aligned(reference, reference) > 0
    directions = read_aligned(maps / 'ldd.tif', reference)
    if np.any(active & ~np.isin(directions, np.arange(1, 10))):
        raise ValueError('LDD has missing/invalid directions inside the active domain')
    with rasterio.open(reference) as src:
        t = src.transform
        pcr.setclone(src.height, src.width, t.a, t.c, t.f)
    field = pcr.numpy2pcr(pcr.Ldd, np.where(active, directions, 255).astype('uint8'), 255)
    repaired = pcr.lddrepair(field)
    pcr.report(repaired, str(maps / 'ldd.map'))
    with rasterio.open(reference) as ref, rasterio.open(maps / 'ldd.map', 'r+') as dst:
        dst.crs = ref.crs
    save_aligned(pcr.pcr2numpy(repaired, 255), str(maps / 'ldd.tif'), 'uint8', 255, like=str(reference))
    write_grid_netcdf(maps / 'ldd.nc', pcr.pcr2numpy(pcr.scalar(repaired), np.nan), reference, '1')


def calculate_upstream_area(ldd, cell_area_m2):
    """Shared accumulation for a final LDD, including each cell itself; returns km².

    Use directly only when generating canonical maps or preparing a different
    drainage network. Ordinary consumers should read load_upstream_area().
    """
    import pcraster as pcr
    if not np.isfinite(cell_area_m2) or cell_area_m2 <= 0:
        raise ValueError('Cell area must be positive square metres')
    if not np.array_equal(pcr.pcr2numpy(ldd, 255), pcr.pcr2numpy(pcr.lddrepair(ldd), 255)):
        raise ValueError('Drainage network is not final: repair it in the topography step')
    # Count first, then multiply in float64, avoiding float32 summation of m².
    counts = pcr.pcr2numpy(pcr.accuflux(ldd, pcr.scalar(1)), np.nan).astype('float64')
    return counts * (cell_area_m2 / 1_000_000)


def write_grid_netcdf(path, data, reference, units):
    import netCDF4
    import rasterio
    with rasterio.open(reference) as src:
        t, crs = src.transform, src.crs
        if data.shape != src.shape:
            raise ValueError('Output array does not match reference grid')
        with netCDF4.Dataset(path, 'w') as ds:
            ds.createDimension('y', src.height)
            ds.createDimension('x', src.width)
            for name, values, standard in (
                ('x', t.c + (np.arange(src.width) + .5) * t.a, 'projection_x_coordinate'),
                ('y', t.f + (np.arange(src.height) + .5) * t.e, 'projection_y_coordinate')):
                v = ds.createVariable(name, 'f8', (name,))
                v[:] = values
                v.units, v.standard_name, v.axis = 'm', standard, name.upper()
            projection = ds.createVariable('crs', 'i4')
            projection.spatial_ref = crs.to_wkt()
            projection.crs_wkt = crs.to_wkt()
            projection.GeoTransform = ' '.join(map(str, t.to_gdal()))
            v = ds.createVariable('Band1', 'f8', ('y', 'x'), fill_value=-9999., zlib=True)
            v[:] = np.ma.masked_invalid(data)
            v.units, v.grid_mapping = units, 'crs'
            ds.Conventions = 'CF-1.8'


def write_map_pair(maps, name, data, units):
    import rasterio
    maps = Path(maps)
    reference = maps / 'area.tif'
    save_aligned(np.where(np.isfinite(data), data, -9999), str(maps / f'{name}.tif'),
                 'float64', -9999, like=str(reference))
    with rasterio.open(maps / f'{name}.tif', 'r+') as dst:
        dst.update_tags(1, units=units)
        dst.set_band_unit(1, units)
    write_grid_netcdf(maps / f'{name}.nc', data, reference, units)


def generate_upstream_area(maps_dir):
    import pcraster as pcr
    maps = Path(maps_dir)
    reference, ldd_path = maps / 'area.tif', maps / 'ldd.map'
    active = read_aligned(reference, reference) > 0
    directions = read_aligned(ldd_path, reference)
    if not np.array_equal(np.isfinite(directions), active):
        raise ValueError('Final LDD coverage must exactly match area.tif')
    pcr.setclone(str(ldd_path))
    area = calculate_upstream_area(pcr.readmap(str(ldd_path)), grid_cell_area(reference))
    if np.any(active & (~np.isfinite(area) | (area <= 0))):
        raise ValueError('Invalid upstream area inside the model domain')
    area[~active] = np.nan
    write_map_pair(maps, 'uparea', area, 'km2')
    record = dict(units='km2', includes_current_cell=True,
                  method='PCRaster accuflux(final_ldd, 1) * grid_cell_area_m2 / 1e6',
                  ldd_sha256=_sha256(ldd_path), mask_sha256=_sha256(reference),
                  tif_sha256=_sha256(maps / 'uparea.tif'), nc_sha256=_sha256(maps / 'uparea.nc'))
    (maps / 'uparea.json').write_text(json.dumps(record, indent=2) + '\n')
    return area


def load_upstream_area(maps_dir):
    """Read the canonical km² map; fail if the map or its source has changed."""
    import rasterio
    maps = Path(maps_dir)
    record = json.loads((maps / 'uparea.json').read_text())
    for key, filename in [('ldd', 'ldd.map'), ('mask', 'area.tif'),
                          ('tif', 'uparea.tif'), ('nc', 'uparea.nc')]:
        if record[f'{key}_sha256'] != _sha256(maps / filename):
            raise ValueError(f'Stale upstream area: {filename} changed; rerun channels.py')
    with rasterio.open(maps / 'uparea.tif') as src:
        if record['units'] != 'km2' or src.tags(1).get('units') != 'km2':
            raise ValueError('Canonical upstream area must be in km2')
    data = read_aligned(maps / 'uparea.tif', maps / 'area.tif')
    active = read_aligned(maps / 'area.tif', maps / 'area.tif') > 0
    if np.any(active & (~np.isfinite(data) | (data <= 0))):
        raise ValueError('Missing/invalid upstream area')
    return data


def channel_manning(uparea_km2, elevation_m, active):
    """Burek et al. (2014), printed p.31; calculate on the model grid."""
    if uparea_km2.shape != elevation_m.shape or active.shape != elevation_m.shape:
        raise ValueError('ChanMan inputs must have matching shapes')
    if np.any(active & (~np.isfinite(uparea_km2) | (uparea_km2 <= 0)
                        | ~np.isfinite(elevation_m) | (elevation_m < 0))):
        raise ValueError('ChanMan requires positive area and valid nonnegative elevation; review inputs')
    result = np.full(elevation_m.shape, np.nan)
    result[active] = (.025 + .015 * np.minimum(50 / uparea_km2[active], 1)
                      + .030 * np.minimum(elevation_m[active] / 2000, 1))
    return result


def generate_local_maps(maps_dir):
    """No downloads or model execution; update only area-dependent channel maps."""
    maps = Path(maps_dir)
    reference = maps / 'area.tif'
    active = read_aligned(reference, reference) > 0
    resolution = int(round(np.sqrt(grid_cell_area(reference))))
    elevation = read_aligned(maps / f'dem_{resolution}m.tif', reference)
    area = generate_upstream_area(maps)
    values = {'chanman': channel_manning(area, elevation, active),
              'chanbw': .0032 * area, 'chanbnkf': .27 * area ** .33}
    for name, data in values.items():
        write_map_pair(maps, name, data, 's m-1/3' if name == 'chanman' else 'm')
    print(f'Updated uparea, ChanMan, width and bankfull depth in {maps}')


def convert_to_netcdf(tif_paths: dict) -> dict:
    """Keep coordinate order, NoData and units identical to local-only outputs."""
    nc_paths = {}
    for name, tif_path in tif_paths.items():
        nc_path = str(Path(tif_path).with_suffix('.nc'))
        units = ('s m-1/3' if name == 'chanman' else
                 'm' if name in ('chanleng', 'chanbw', 'chanbnkf') else '1')
        write_grid_netcdf(nc_path, read_aligned(tif_path, tif_path), tif_path, units)
        nc_paths[name] = nc_path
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
            if abs(abs(t.a) - RESOLUTION_M) > 0.01:
                errors.append(f"    {name}: pixel_x {abs(t.a):.2f} != {RESOLUTION_M}")

    print()
    if errors:
        print("  X  ALIGNMENT FAILURES:")
        for e in errors:
            print(e)
        sys.exit(1)
    else:
        log("  All outputs pass alignment check  V  *", "DONE")


def print_summary(tif_paths: dict, map_paths: dict, info: GridInfo):
    print("\n" + "=" * 62)
    print("  *  DONE - All LISFLOOD Channel Maps perfectly aligned")
    print("=" * 62)
    print(f"\n  Grid    : {info.width} cols x {info.height} rows @ {RESOLUTION_M}m")
    print(f"  CRS     : {info.crs}")
    print(f"  Origin  : ({info.transform.c:.2f} m E, {info.transform.f:.2f} m N)\n")

    ini_vars = {
        "chan":     "Channels          ",
        "changrad": "ChanGrad          ",
        "chanman":  "ChanMan           ",
        "chanleng": "ChanLength        ",
        "chanbw":   "ChanBottomWidth   ",
        "chans":    "ChanSdXdY         ",
        "chanbnkf": "ChanDepthThreshold",
    }
    print("  LISFLOOD .ini (channel section):")
    for key, ini_name in ini_vars.items():
        val = map_paths.get(key, f"W  run manual_convert.sh for {key}.nc")
        print(f"    {ini_name} = {val}")
    print(f"\n  Output : {OUTPUT_DIR}/maps/")
    print("=" * 62 + "\n")


def compute_and_download_gee_channels(info):
    log("STEP 2 - Computing channel parameters in GEE...", "STEP")
    
    try:
        import ee
        import geemap
    except ImportError:
        log("Missing: earthengine-api geemap", "ERROR")
        sys.exit(1)
        
    init_ee(_cfg.GEE_PROJECT)

    # Bounding box for export
    t = info.transform
    xmin, ymax = t.c, t.f
    xmax, ymin = xmin + t.a * info.width, ymax + t.e * info.height

    buf = 2000  # 2km buffer
    region = ee.Geometry.Rectangle(
        [xmin - buf, ymin - buf, xmax + buf, ymax + buf], 
        proj=str(info.crs), 
        geodesic=False
    )

    # 1) Channel Mask using provided FeatureCollection
    drainage_fc = ee.FeatureCollection("projects/corestack-datasets/assets/datasets/drainage-line/pan_india_drainage_lines")
    channelMask = ee.Image(0).byte().paint(drainage_fc, 1).rename('chan')

    # 2) Channel Gradient: 10-90 Quantile Method
    srtm_dem = ee.Image("USGS/SRTMGL1_003")
    dem_masked = srtm_dem.updateMask(channelMask.eq(1))
    
    # Get 10th and 90th elevation percentiles for channel pixels within each target grid cell
    dem_p = dem_masked.reduceResolution(
        reducer=ee.Reducer.percentile([10, 90]), 
        maxPixels=4096
    ).reproject(crs=str(info.crs), scale=RESOLUTION_M)
    
    p10 = dem_p.select('elevation_p10')
    p90 = dem_p.select('elevation_p90')
    
    # Approximate flow distance (Resolution * 1.1)
    flow_dist = ee.Image.constant(RESOLUTION_M).multiply(1.1)
    
    chanGrad = p90.subtract(p10).divide(flow_dist) \
                  .unmask(0.0001) \
                  .clamp(0.0001, 0.05) \
                  .rename('changrad')

    # 3) Channel Length: Meandering length inside target pixel
    # Paint lines at 30m resolution (1 pixel wide = 30m wide)
    channelMask_30m = ee.Image(0).paint(drainage_fc, 1).reproject(crs=str(info.crs), scale=30)
    
    # Calculate the fraction of 30m river pixels in the target pixel (e.g., 300m)
    # Area = Fraction * (RES*RES). Length = Area / 30m.
    chanLength = channelMask_30m.reduceResolution(
        reducer=ee.Reducer.mean(), 
        maxPixels=4096
    ).reproject(crs=str(info.crs), scale=RESOLUTION_M) \
     .multiply((RESOLUTION_M * RESOLUTION_M) / 30.0) \
     .max(ee.Image.constant(RESOLUTION_M)) \
     .rename('chanleng')
    
    chanSdXdY = ee.Image.constant(1.0).rename('chans')
    
    combined = ee.Image([
        chanGrad.toFloat(),
        chanLength.toFloat(), chanSdXdY.toFloat(),
        channelMask.byte()
    ])
    
    raw_dir = _cfg.DIR_RAW
    make_dirs(raw_dir)
    make_dirs(OUTPUT_DIR)
    
    raw_tif = os.path.join(raw_dir, "channels_geometry_gee.tif")
    if not os.path.exists(raw_tif):
        log(f"Downloading GEE channel data to {raw_tif}...")
        ee_export_tiled(combined, raw_tif, RESOLUTION_M, info.crs, region)
    else:
        log(f"Raw GEE data already exists: {raw_tif}")
        
    return raw_tif

def process_local_channels(raw_tif, mask_arr, info):
    log("STEP 3 - Aligning and masking outputs to area.tif...", "STEP")
    import rasterio
    tif_paths = {}
    maps_dir = OUTPUT_DIR
    
    # 'chanbnkf' and 'chanbw' are computed locally, 'chan' is derived from area mask.
    aligned_bands = {}
    names = ['changrad', 'chanleng', 'chans', 'chan']
    
    with rasterio.open(raw_tif) as src:
        raw_data = src.read()
        
        for i, name in enumerate(names):
            band_arr = raw_data[i]
            src_nd = src.nodata if src.nodata is not None else -9999
            band_arr[band_arr == src_nd] = np.nan
            
            # Use nearest neighbor for channel mask (categorical) and bilinear for others
            resampling = "nearest" if name == 'chan' else "bilinear"
            
            aligned = reproject_to_grid(
                src_array=band_arr,
                src_transform=src.transform,
                src_crs=src.crs,
                like=AREA_TIF,
                src_nodata=np.nan,
                dst_nodata=-9999,
                resampling_method=resampling
            ).astype(np.float32)
            aligned_bands[name] = aligned

    # One authoritative area calculation on the final LISFLOOD network.
    area_km2 = generate_upstream_area(OUTPUT_DIR)
    elevation = read_aligned(Path(OUTPUT_DIR) / f"dem_{int(RESOLUTION_M)}m.tif", AREA_TIF)
    active = np.isfinite(mask_arr) & (mask_arr > 0)
    aligned_bands['chanman'] = channel_manning(area_km2, elevation, active)

    chanbnkf = 0.27 * (area_km2 ** 0.33)
    chanbw = area_km2 * 0.0032
    
    # Load the physically traced meandering channel length from the topography script
    chanleng_path = os.path.join(_cfg.DIR_MAPS, "chanleng_300m.tif")
    if os.path.exists(chanleng_path):
        import rasterio
        with rasterio.open(chanleng_path) as src:
            chanleng_raw = src.read(1).astype(np.float32)
        # Ensure minimum length of pixel resolution
        chanleng_raw = np.where(chanleng_raw < RESOLUTION_M, RESOLUTION_M, chanleng_raw)
        aligned_bands['chanleng'] = chanleng_raw
    else:
        log("chanleng_300m.tif not found from topography. Using GEE approximation instead.", "WARN")
    
    aligned_bands['chanbnkf'] = chanbnkf
    aligned_bands['chanbw'] = chanbw
    # ------------------------------------------------

    # Keep the thresholded river network for display/placement only. LISFLOOD's
    # routing mask must include every active cell, including minor flow paths.
    UPSTREAM_AREA_THRESHOLD_KM2 = 5.0
    active = np.isfinite(mask_arr) & (mask_arr > 0)
    river_mask = ((area_km2 >= UPSTREAM_AREA_THRESHOLD_KM2) & active).astype(np.uint8)
    tif_paths['river_mask'] = os.path.join(maps_dir, 'river_mask.tif')
    save_aligned(river_mask, tif_paths['river_mask'], 'uint8', 0, like=AREA_TIF)
    log("  Including every active model cell in channel routing...")
    chan = active.astype(np.uint8)
    
    tif_paths['chan'] = os.path.join(maps_dir, "chan.tif")
    save_aligned(chan, tif_paths['chan'], "uint8", 0, like=AREA_TIF)
    
    results = {'chan': chan}
    for name in ['changrad', 'chanman', 'chanleng', 'chanbw', 'chans', 'chanbnkf']:
        arr = aligned_bands[name]
        
        invalid = ~np.isfinite(arr) | (arr < 0 if name == 'chans' else arr <= 0)
        if np.any(invalid & active):
            raise ValueError(f"{name}: {np.count_nonzero(invalid & active)} active cells lack valid geometry; repair the source data before running LISFLOOD")
            
        final = np.where((chan == 1) & (mask_arr > 0), arr, -9999).astype(np.float32)
        tif_paths[name] = os.path.join(maps_dir, f"{name}.tif")
        save_aligned(final, tif_paths[name], "float32", -9999, like=AREA_TIF)
        with rasterio.open(tif_paths[name], "r+") as dst:
            dst.set_band_unit(1, "s m-1/3" if name == "chanman" else "m" if name in ("chanleng", "chanbw", "chanbnkf") else "1")
        results[name] = final
        
    return tif_paths, results

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-only', action='store_true',
                        help='Regenerate upstream area, ChanMan, width and depth from existing local maps only.')
    parser.add_argument('--maps-dir', type=Path, default=Path(OUTPUT_DIR))
    args = parser.parse_args()
    if args.local_only:
        generate_local_maps(args.maps_dir)
        return
    if args.maps_dir.resolve() != Path(OUTPUT_DIR).resolve():
        parser.error('--maps-dir is supported with --local-only')
    print("\n" + "=" * 62)
    print("  LISFLOOD CHANNEL MAP GENERATOR (GEE Version)")
    print(f"  Reference raster : {AREA_TIF}")
    print("=" * 62 + "\n")

    check_imports(["rasterio", "numpy", "pcraster", "netCDF4"])
    make_dirs(OUTPUT_DIR)

    log("STEP 1 - Load canonical grid (locks all alignment to area.tif)", "STEP")
    info, mask = load_grid(AREA_TIF)

    raw_tif = compute_and_download_gee_channels(info)
    tif_paths, results = process_local_channels(raw_tif, mask, info)
    map_paths = convert_to_netcdf(tif_paths)
    validate_alignment(tif_paths, info)
    

    print_summary(tif_paths, map_paths, info)

if __name__ == "__main__":
    main()
