"""Export the exact active calibration-cell footprint without changing run inputs."""
from pathlib import Path
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os

import geopandas as gpd
import netCDF4
import numpy as np
import rasterio
from rasterio.features import shapes, rasterize
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_RUN = ROOT/'regions/lev6_4061001260_single/calibration/experiments/corestack50_4120998630_20261103'
DEFAULT_OUT = ROOT/'regions/lev6_4061001260_single/roi/calibration_footprint'
DEFAULT_PREVIEW = ROOT/'regions/lev6_4061001260_single/plots/footprint/calibration_footprint_preview.png'


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, default=DEFAULT_RUN)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--preview', type=Path, default=DEFAULT_PREVIEW)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    mask_path = run/'catchments/1/maps/masksmall.map'
    region = next((parent for parent in run.parents if parent.parent == ROOT/'regions'), DEFAULT_RUN.parents[2])
    master_path = region/'inputs/maps/area.tif'
    coordinate_path = run/'catchments/1/maps/chan.nc'
    source_hash = sha(mask_path)
    frozen = (run/'manifest.json').exists()
    if frozen:
        manifest = json.loads((run/'manifest.json').read_text())
        expected = manifest['input_sha256']['catchments/1/maps/masksmall.map']
        if source_hash != expected:
            raise ValueError('Calibration mask differs from its frozen input hash')
    else:
        manifest = json.loads((run/'preparation.json').read_text())
    gauge = manifest['gauge'].removeprefix('hybas_')
    with rasterio.open(mask_path) as src:
        active = src.read(1, masked=True).filled(0) > 0
        transform = src.transform
        if src.crs is not None:
            mask_crs = src.crs
        else:
            mask_crs = None
    with rasterio.open(master_path) as src:
        crs = src.crs
        if not crs or not crs.is_projected or crs.linear_units != 'metre':
            raise ValueError('A trusted projected metre-based master CRS is required')
        if mask_crs and mask_crs != crs:
            raise ValueError('Calibration and master CRS differ')
        if transform.b or transform.d or transform.a != src.transform.a or transform.e != src.transform.e:
            raise ValueError('Calibration mask must be on the north-up master grid')
        col = (transform.c-src.transform.c)/transform.a
        row = (transform.f-src.transform.f)/transform.e
        if not np.allclose([col, row], np.round([col, row]), rtol=0, atol=1e-9):
            raise ValueError('Calibration grid is not nested on the master grid')
        col, row = int(round(col)), int(round(row))
        h, w = active.shape
        if row < 0 or col < 0 or row+h > src.height or col+w > src.width:
            raise ValueError('Calibration mask lies outside the master grid')
        master_active = src.read(1, masked=True).filled(0) > 0
        if np.any(active & ~master_active[row:row+h, col:col+w]):
            raise ValueError('Calibration contains cells outside the active master domain')
        master_bounds = src.bounds
        master_transform = src.transform
    x = transform.c+(np.arange(active.shape[1])+.5)*transform.a
    y = transform.f+(np.arange(active.shape[0])+.5)*transform.e
    with netCDF4.Dataset(coordinate_path) as ds:
        np.testing.assert_allclose(ds['x'][:], x, rtol=0, atol=.01)
        np.testing.assert_allclose(ds['y'][:], y, rtol=0, atol=.01)
    if not active.any():
        raise ValueError('Empty calibration mask')
    polygons = [shape(geom) for geom, value in shapes(active.astype('uint8'), mask=active,
                                                    transform=transform, connectivity=4) if value == 1]
    footprint = unary_union(polygons)
    if not footprint.is_valid or footprint.is_empty:
        raise ValueError('Polygonized footprint must be valid and nonempty')
    cells = int(active.sum())
    expected_area = cells*abs(transform.a*transform.e)
    if not np.isclose(footprint.area, expected_area, rtol=0, atol=.001):
        raise ValueError('Vector footprint area differs from active-cell area')
    out.mkdir(parents=True, exist_ok=True)
    if not frozen and (cells != manifest['active_cells'] or not np.isclose(expected_area/1e6, manifest['area_km2'])):
        raise ValueError('Active calibration area differs from preparation record')
    zone = crs.to_epsg() - 32600
    projected = out/f'calibration_{gauge}_utm{zone}n.gpkg'
    geographic = out/f'calibration_{gauge}_wgs84.geojson'
    tif = out/f'calibration_{gauge}_mask.tif'
    gdf = gpd.GeoDataFrame(dict(gauge_id=[gauge], active_cells=[cells],
                               area_km2=[expected_area/1e6]), geometry=[footprint], crs=crs)
    gdf.to_file(projected, layer='calibration_footprint', driver='GPKG', index=False)
    # RFC 7946 GeoJSON is longitude/latitude; retain precision for cell edges.
    wgs = gdf.to_crs('EPSG:4326')
    wgs.to_file(geographic, driver='GeoJSON', index=False, RFC7946='YES', COORDINATE_PRECISION=12)
    with rasterio.open(tif, 'w', driver='GTiff', height=active.shape[0], width=active.shape[1],
                       count=1, dtype='uint8', crs=crs, transform=transform, nodata=0,
                       compress='lzw') as dst:
        dst.write(active.astype('uint8'), 1)
        dst.update_tags(source_mask=str(mask_path), source_sha256=source_hash,
                        purpose='Exact calibration-cell footprint for GloFAS parameter extraction')
    # Validate the actual written projected and geographic files, not only memory geometry.
    validations = {}
    for path in (projected, geographic):
        recovered = gpd.read_file(path).to_crs(crs)
        geom = recovered.geometry.iloc[0]
        reconstructed = rasterize([(mapping(geom), 1)], out_shape=active.shape,
                                  transform=transform, fill=0, dtype='uint8') > 0
        mismatch = int(np.sum(reconstructed != active))
        difference_area = float(geom.symmetric_difference(footprint).area)
        if mismatch or difference_area > .1 or not geom.is_valid:
            raise ValueError(f'Written footprint does not preserve original mask: {path}')
        validations[path.name] = dict(valid_geometry=bool(geom.is_valid),
                                     rasterization_mismatched_cells=mismatch,
                                     symmetric_difference_m2=difference_area)
    if sha(mask_path) != source_hash:
        raise ValueError('Source mask changed during export')
    report = dict(created_at=datetime.now(timezone.utc).isoformat(), gauge_id=gauge,
                  source_run=str(run), source_mask=str(mask_path), source_sha256=source_hash,
                  source_hash_matches_calibration_manifest=True if frozen else None, active_cells=cells,
                  grid_shape=list(active.shape), cell_size_m=[transform.a, abs(transform.e)],
                  area_m2=expected_area, area_km2=expected_area/1e6,
                  projected_crs=str(crs), projected_bounds=list(footprint.bounds),
                  geographic_bounds=list(wgs.total_bounds),
                  source_mask_crs_recorded=mask_crs is not None,
                  crs_basis='CRS inherited from master area.tif; verified nested transform, active-domain inclusion and frozen calibration NetCDF x/y coordinates.',
                  master_grid_source=str(master_path), master_grid_sha256=sha(master_path),
                  coordinate_source=str(coordinate_path), coordinate_source_sha256=sha(coordinate_path),
                  geometry_rule='Union of full active raster-cell footprints; holes preserved; no smoothing or simplification.',
                  comparison_domain='Gauge calibration catchment, not the full study-area ROI.',
                  validations=validations,
                  files={p.name: dict(sha256=sha(p), size_bytes=p.stat().st_size)
                         for p in (projected, geographic, tif)})
    report_path = out/'footprint_provenance.json'
    report_path.write_text(json.dumps(report, indent=2)+'\n')
    args.preview.parent.mkdir(parents=True, exist_ok=True)
    preview(master_active, master_bounds, active, transform, args.preview, gauge, zone)
    print(json.dumps(dict(area_km2=report['area_km2'], active_cells=cells,
                         crs=str(crs), validations=validations, output=str(out)), indent=2))


def preview(master, bounds, active, transform, path, gauge, zone):
    os.environ.setdefault('MPLCONFIGDIR', '/tmp/glofas-comparison-matplotlib')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    fig, ax = plt.subplots(figsize=(7, 9))
    extent = [bounds.left/1000, bounds.right/1000, bounds.bottom/1000, bounds.top/1000]
    ax.imshow(np.ma.masked_where(~master, master), extent=extent, origin='upper',
              cmap=ListedColormap(['#d9e0e5']), vmin=0, vmax=1, interpolation='nearest')
    h, w = active.shape
    extent2 = [transform.c/1000, (transform.c+w*transform.a)/1000,
               (transform.f+h*transform.e)/1000, transform.f/1000]
    ax.imshow(np.ma.masked_where(~active, active), extent=extent2, origin='upper',
              cmap=ListedColormap(['#14858b']), vmin=0, vmax=1, interpolation='nearest')
    ax.set_xlim(extent[:2]); ax.set_ylim(extent[2:])
    ax.set_title(f'Footprint for GloFAS parameter comparison\nGauge catchment {gauge}', fontweight='bold')
    ax.set_xlabel(f'UTM zone {zone}N easting (km)'); ax.set_ylabel('Northing (km)')
    ax.legend(handles=[Patch(facecolor='#14858b', label=f'Calibration: {active.sum():,} cells · {active.sum()*.09:,.2f} km²'),
                       Patch(facecolor='#d9e0e5', label='Full study-area model domain')], loc='lower left', fontsize=9)
    fig.text(.5,.025,'Exact union of active 300 m cells; no smoothed boundary.', ha='center', fontsize=10)
    fig.tight_layout(rect=[0,.045,1,1]); fig.savefig(path,dpi=170); plt.close(fig)


if __name__ == '__main__':
    main()
