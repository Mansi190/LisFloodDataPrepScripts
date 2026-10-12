"""Prepare gauge 4120998630 from regenerated pipeline inputs, without archives.

This profile uses the recorded gauge cell on a 300 m EPSG:32645 grid. It crops
the full upstream catchment (no nested inflows), then applies the same channel
coverage correction used by the fresh experiment. No simulation is launched.
"""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, default=ROOT/'inputs_to_lisflood')
    parser.add_argument('--stations', type=Path, default=ROOT/'Calibration/stations.csv')
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    import numpy as np
    import pandas as pd
    import pcraster as pcr
    import rasterio
    from rasterio.warp import reproject, Resampling
    from rasterio.transform import from_origin
    from prepare_catchment_inputs import crop_nc
    from prepare_channel_diagnostic import read_nc, write_nc

    inputs, dest = args.inputs.resolve(), args.out.resolve()
    staged = dest.with_name(dest.name + '_inputs')
    if dest.exists() or staged.exists():
        raise SystemExit('Use a new --out path; existing inputs and runs are never overwritten.')
    if not args.reference.is_file():
        raise SystemExit('Download the GRRR reference first; --reference does not exist.')
    station = pd.read_csv(args.stations).query('ObsID == 1').copy()
    if station.GaugeID.tolist() != ['hybas_4120998630']:
        raise SystemExit('This profile requires station 1 = hybas_4120998630.')
    with rasterio.open(inputs/'maps/area.tif') as src:
        transform, crs = src.transform, src.crs
        if crs.to_epsg() != 32645 or not np.allclose(
                [transform.a, transform.b, transform.d, transform.e], [300, 0, 0, -300]):
            raise SystemExit('This profile requires the 300 m EPSG:32645 master grid.')
        x = transform.c + (np.arange(src.width)+.5)*300
        y = transform.f - (np.arange(src.height)+.5)*300
        row, col = src.index(float(station.iloc[0].LisfloodX), float(station.iloc[0].LisfloodY))
        if not (0 <= row < src.height and 0 <= col < src.width):
            raise SystemExit('Recorded gauge is outside the regenerated master grid.')
        if not np.allclose([x[col], y[row]], station.iloc[0][['LisfloodX', 'LisfloodY']].astype(float), rtol=0, atol=.01):
            raise SystemExit('Gauge cell centers changed; review placement before calibration.')
        pcr.setclone(src.height, src.width, 300, transform.c, transform.f)
    full_ldd = read_nc(inputs/'maps/ldd.nc')
    ldd = pcr.lddrepair(pcr.numpy2pcr(pcr.Ldd, np.where(np.isfinite(full_ldd), full_ldd, 255).astype('uint8'), 255))
    outlets = np.zeros(full_ldd.shape, dtype='int32')
    outlets[row, col] = 1
    basin = pcr.catchment(ldd, pcr.numpy2pcr(pcr.Nominal, outlets, -9999))
    active = pcr.pcr2numpy(basin, 0) == 1
    if not active[row, col]:
        raise SystemExit('Gauge is not on valid drainage; review regenerated LDD.')
    rr, cc = np.where(active)
    ys, xs = slice(rr.min(), rr.max()+1), slice(cc.min(), cc.max()+1)
    cropped = active[ys, xs]
    cx, cy = x[xs], y[ys]
    maps = staged/'maps'
    maps.mkdir(parents=True)
    sources = list((inputs/'maps').rglob('*.nc')) + list((inputs/'lai').rglob('*.nc'))
    sources += [inputs/'meteo'/f'{name}.nc' for name in ['pr', 'ta', 'et', 'es', 'e0']]
    seen = set()
    for source in sources:
        if source.name in ['dem_30m.nc', 'ldd.nc']:
            continue
        if source.name in seen:
            raise ValueError(f'Duplicate input basename: {source.name}')
        seen.add(source.name)
        print(f'Cropping {source.name}', flush=True)
        crop_nc(source, maps/source.name, ys, xs, x, y)
    cut_ldd = np.where(cropped, pcr.pcr2numpy(ldd, 255)[ys, xs], 255).astype('uint8')
    pcr.setclone(len(cy), len(cx), 300, cx[0]-150, cy[0]+150)
    repaired = pcr.lddrepair(pcr.numpy2pcr(pcr.Ldd, cut_ldd, 255))
    pcr.report(repaired, str(maps/'ldd.map'))
    pcr.report(pcr.numpy2pcr(pcr.Boolean, cropped.astype('uint8'), 255), str(maps/'masksmall.map'))
    pcr.report(pcr.numpy2pcr(pcr.Nominal, outlets[ys, xs].copy(), -9999), str(maps/'outletsmall.map'))
    write_nc(maps/'ldd.nc', np.where(cropped, cut_ldd, np.nan), cx, cy, '1')

    # Extend channel geometry to active cells, retaining existing river values.
    area_km2 = pcr.pcr2numpy(pcr.accuflux(repaired, pcr.scalar(1)), np.nan)*.09
    oldchan = np.nan_to_num(read_nc(maps/'chan.nc')) > 0
    arrays = {}
    target_transform = from_origin(cx[0]-150, cy[0]+150, 300, 300)
    with rasterio.open(inputs/'raw/channels_raw_gee.tif') as src:
        for band, name in enumerate(['changrad', 'chanman', 'chanleng', 'chans'], 1):
            values = np.full(cropped.shape, np.nan, dtype='float32')
            reproject(rasterio.band(src, band), values, src_transform=src.transform,
                      src_crs=src.crs, src_nodata=src.nodata, dst_transform=target_transform,
                      dst_crs=crs, dst_nodata=np.nan, resampling=Resampling.bilinear)
            arrays[name] = values
    with rasterio.open(inputs/'maps/chanleng_300m.tif') as src:
        length = np.full(cropped.shape, np.nan, dtype='float32')
        reproject(rasterio.band(src, 1), length, src_transform=src.transform, src_crs=src.crs,
                  src_nodata=src.nodata, dst_transform=target_transform, dst_crs=crs,
                  dst_nodata=np.nan, resampling=Resampling.nearest)
    arrays.update(chanleng=np.maximum(length, 300), chanbw=.0032*area_km2, chanbnkf=.27*area_km2**.33)
    for name, values in arrays.items():
        original = read_nc(maps/f'{name}.nc')
        values[oldchan & cropped] = original[oldchan & cropped]
        if np.any((~np.isfinite(values) | (values <= 0)) & cropped):
            raise ValueError(f'Invalid regenerated channel geometry: {name}')
        write_nc(maps/f'{name}.nc', np.where(cropped, values, np.nan), cx, cy,
                 'm' if name in ['chanleng', 'chanbw', 'chanbnkf'] else '1')
    write_nc(maps/'chan.nc', np.where(cropped, 1., np.nan), cx, cy, '1')
    station['DrainingArea.km2.LDD'] = float(cropped.sum()*.09)
    station.to_csv(staged/'stations.csv', index=False)
    subprocess.run([sys.executable, str(ROOT/'scripts/calibration/prepare_fresh_single_gauge.py'),
                    '--source-maps', str(maps), '--stations', str(staged/'stations.csv'),
                    '--reference', str(args.reference.resolve()), '--out', str(dest)], check=True)
    print(f'Regenerated upstream catchment: {cropped.sum()} cells. Keep {staged}: forcing is linked there.')


if __name__ == '__main__':
    main()
