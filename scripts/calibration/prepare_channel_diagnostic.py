"""Prepare isolated, fixed-parameter channel-input diagnostics from the archive.

Uses cached rasters only. No simulation and no writes to source maps or LISFLOOD.
Run in the lisflood-pcraster environment (rasterio + PCRaster + netCDF4).
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

import netCDF4
import numpy as np
import pcraster as pcr
import rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/pipeline'))
from channels import calculate_upstream_area

ARCHIVE = ROOT.parent / (ROOT.name + '.worktrees') / 'kge-volume-debugging-steps/archive/roi_lev6_4061001260/Calibration'
NAMES = ['chan', 'changrad', 'chanman', 'chanleng', 'chanbw', 'chans', 'chanbnkf']


def read_nc(path):
    with netCDF4.Dataset(path) as ds:
        v = next(v for v in ds.variables.values() if v.ndim == 2)
        return np.ma.filled(v[:].astype(float), np.nan)


def write_nc(path, data, x, y, units):
    with netCDF4.Dataset(path, 'w') as ds:
        ds.createDimension('y', len(y)); ds.createDimension('x', len(x))
        for name, values, axis in [('y', y, 'Y'), ('x', x, 'X')]:
            v = ds.createVariable(name, 'f8', (name,)); v[:] = values
            v.units = 'm'; v.axis = axis
        v = ds.createVariable('Band1', 'f4', ('y', 'x'), fill_value=-9999., zlib=True)
        v[:] = np.where(np.isfinite(data), data, -9999)
        v.units = units
        ds.description = 'Isolated channel coverage diagnostic; original river-cell values retained.'


def settings(target, parameters, stage, end=None):
    template = ARCHIVE / 'backups/settings_lisflood.xml.chanqWin.bak'
    text = template.read_text()
    prerun = stage == 'prerun'
    out = target / 'out' / stage
    out.mkdir(parents=True, exist_ok=True)
    values = dict(parameters, SubCatchmentPath=str(target), gaugeloc='242850.0 2473350.0',
                  inflowflag='0', ForcingStart='01/01/2003 00:00',
                  InitLisflood=str(int(prerun)), EndMaps='1', run_rand_id=stage,
                  CalStart='01/01/2003 00:00' if prerun else '03/07/2011 00:00',
                  CalEnd=end or ('31/12/2008 00:00' if prerun else '31/12/2020 00:00'))
    for name in ['uz', 'uzf', 'uzi', 'lz', 'tha', 'thb', 'thc', 'thfa', 'thfb', 'thfc', 'thia', 'thib', 'thic']:
        values[name + '_init'] = ('0' if name.startswith('uz') else '-9999') if prerun else str(target/'out/prerun'/f'{name}.end.nc')
    text = re.sub(r'%([A-Za-z_][A-Za-z0-9_]*)', lambda m: str(values[m[1]]), text)
    root = ET.fromstring(text)
    overrides = {'PathInit': str(target/'out/prerun'), 'OutputMapsChunks': '1',
                 'numCPUs_parallelNumba': '1', 'proj4_params': '+proj=utm +zone=45 +datum=WGS84 +units=m +no_defs'}
    # Both archived and corrected cases use exactly the historical dates and
    # initial-state transfer, isolating the channel-input change.
    for el in root.iter('textvar'):
        if el.get('name') in overrides:
            el.set('value', overrides[el.get('name')])
    options = root.find('lfoptions')
    for name, value in {'repMBTs': not prerun, 'repRateUpsGauges': False,
                        'repBal1': False, 'repStateUpsGauges': not prerun,
                        'repMeteoUpsGauges': not prerun}.items():
        found = [el for el in options.iter('setoption') if el.get('name') == name]
        for el in found or [ET.SubElement(options, 'setoption', name=name)]:
            el.set('choice', str(int(value)))
    binding = root.find('binding')
    for name, filename in {'MBErrorStorageRatioTSS': 'mb_storage_ratio.tss',
                           'AverageFractionsCatchmentTSS': 'fraction_sum.tss'}.items():
        for el in root.iter('textvar'):
            if el.get('name') == name:
                el.set('value', str(out/filename))
                break
        else:
            ET.SubElement(binding, 'textvar', name=name, value=str(out/filename))
    dest = target/'settings'/f'{stage}.xml'
    ET.ElementTree(root).write(dest, encoding='utf-8', xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/'Calibration/study_areas/4061001260/experiments/channel_inputs_fixed_4061001260_20261011')
    parser.add_argument('--add-fraction-case', action='store_true', help='Add an isolated case removing duplicated irrigation/rice fractions')
    args = parser.parse_args()
    dest = args.out.resolve()
    if args.add_fraction_case:
        add_fraction_case(dest)
        return
    dest.mkdir(parents=True, exist_ok=False)
    source = ARCHIVE/'catchments/1/maps'
    pcr.setclone(str(source/'ldd.map'))
    ldd = pcr.readmap(str(source/'ldd.map'))
    active = pcr.pcr2numpy(pcr.readmap(str(source/'masksmall.map')), 0) > 0
    oldchan = np.nan_to_num(read_nc(source/'chan.nc')) > 0
    with netCDF4.Dataset(source/'chan.nc') as ds:
        x, y = ds['x'][:], ds['y'][:]
    transform = from_origin(float(x[0]-150), float(y[0]+150), 300, 300)
    assert active.shape == (len(y), len(x))
    # This archived network differs from today's master grid: use the shared
    # calculation, without changing archived maps or substituting today's area.
    area_km2 = calculate_upstream_area(ldd, abs(transform.a * transform.e))
    raw = ROOT/'inputs_to_lisflood/raw/channels_raw_gee.tif'
    arrays = {}
    with rasterio.open(raw) as src:
        for band, name in enumerate(['changrad', 'chanman', 'chanleng', 'chans'], 1):
            data = np.full(active.shape, np.nan, dtype='float32')
            reproject(rasterio.band(src, band), data, src_transform=src.transform,
                      src_crs=src.crs, src_nodata=src.nodata,
                      dst_transform=transform, dst_crs='EPSG:32645',
                      dst_nodata=np.nan, resampling=Resampling.bilinear)
            arrays[name] = data
    with rasterio.open(source/'chanleng_300m.tif') as src:
        length = np.full(active.shape, np.nan, dtype='float32')
        reproject(rasterio.band(src, 1), length, src_transform=src.transform,
                  src_crs=src.crs, src_nodata=src.nodata,
                  dst_transform=transform, dst_crs='EPSG:32645', dst_nodata=np.nan,
                  resampling=Resampling.nearest)
        arrays['chanleng'] = np.maximum(length, 300)
    arrays.update(chanbw=.0032*area_km2, chanbnkf=.27*area_km2**.33)
    audit = {}
    for name, data in arrays.items():
        # The original 6,296 river cells are identical: only missing coverage
        # is repaired, using the existing source data and geometry relationships.
        original = read_nc(source/(name+'.nc'))
        data[oldchan & active] = original[oldchan & active]
        bad = ~np.isfinite(data) | (data <= 0)
        if np.any(bad & active):
            raise ValueError(f'{name}: invalid active values: {np.sum(bad & active)}')
        audit[name] = dict(min=float(data[active].min()), max=float(data[active].max()),
                           valid_cells=int(active.sum()), original_river_cells_unchanged=bool(np.array_equal(data[oldchan & active], original[oldchan & active])))
        arrays[name] = np.where(active, data, np.nan)
    arrays['chan'] = np.where(active, 1., np.nan)
    log = (ARCHIVE/'backups/cal7_failed_chanqWin_20260908.log').read_text()
    parameters = {name: float(value) for name, value in re.findall(r'^param_\d+_(\S+)\s+(\S+)$', log, re.M)}
    assert len(parameters) == 11
    for case in ['baseline', 'corrected']:
        target = dest/case
        (target/'maps').mkdir(parents=True)
        (target/'settings').mkdir()
        for path in source.iterdir():
            if path.suffix not in ['.nc', '.map']:
                continue
            if case == 'corrected' and path.stem in NAMES:
                continue
            (target/'maps'/path.name).symlink_to(path)
        if case == 'corrected':
            for name, data in arrays.items():
                write_nc(target/'maps'/(name+'.nc'), data, x, y, 'm' if name in ['chanleng','chanbw','chanbnkf'] else '1')
        settings(target, parameters, 'prerun')
        settings(target, parameters, 'run')
    manifest = dict(status='prepared', gauge='hybas_4120998630', source_archive=str(ARCHIVE),
                    parameters=parameters, parameter_precision='As printed in archived selected-parameter CAL_7 log; full-precision selected vector unavailable.',
                    active_cells=int(active.sum()), original_channel_cells=int(np.sum(oldchan & active)),
                    geometry=audit, raw_source=str(raw), raw_sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),
                    comparison='Paired fixed-parameter runs; same forcing, dates and initialization; only channel maps differ.',
                    prerun_dates=['2003-01-01','2008-12-31'], run_dates=['2011-07-03','2020-12-31'],
                    evaluation_dates=['2012-07-02','2020-12-31'],
                    caveats=['Historical prerun-to-run gap retained in both cases to isolate channel correction.',
                             'New-cell geometry is an extrapolation of existing preparation methods, not surveyed stream geometry.'])
    (dest/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps(manifest, indent=2))


def add_fraction_case(dest):
    manifest = json.loads((dest/'manifest.json').read_text())
    target = dest/'corrected_fractions'
    if target.exists():
        import shutil
        shutil.rmtree(target)
    (target/'maps').mkdir(parents=True, exist_ok=False)
    (target/'settings').mkdir()
    for path in (dest/'corrected/maps').iterdir():
        (target/'maps'/path.name).symlink_to(path.resolve())
    with netCDF4.Dataset(target/'maps/chan.nc') as ds:
        x, y = ds['x'][:], ds['y'][:]
        active = ~np.ma.getmaskarray(ds['Band1'][:])
    write_nc(target/'maps/fraczero.nc', np.where(active, 0., np.nan), x, y, '1')
    fractions = [read_nc(target/'maps'/f'{name}.nc') for name in ['fracforest','fracother','fracsealed','fracwater']]
    total = sum(fractions)
    assert np.all(np.isfinite(total[active])) and np.all(total[active] > 0)
    # Four exhaustive fractions are off by at most 2.52% in only 131 cells,
    # likely quantization/rounding. Normalize these four maps together in this
    # experiment only, preserving their local proportions.
    assert np.max(np.abs(total[active]-1)) < .03
    for name, array in zip(['fracforest','fracother','fracsealed','fracwater'], fractions):
        (target/'maps'/f'{name}.nc').unlink()
        write_nc(target/'maps'/f'{name}.nc', np.where(active,array/total,np.nan), x, y, '1')
    fractions = [read_nc(target/'maps'/f'{name}.nc') for name in ['fracforest','fracother','fracsealed','fracwater']]
    total = sum(fractions)
    assert np.allclose(total[active], 1., atol=2e-6)
    for stage in ['prerun','run']:
        settings(target, manifest['parameters'], stage)
        path=target/'settings'/f'{stage}.xml'
        tree=ET.parse(path)
        for el in tree.iter('textvar'):
            if el.get('name') in ['IrrigationFraction','RiceFraction','IrrigationFractionMaps','RiceFractionMaps']:
                el.set('value',str(target/'maps/fraczero.nc'))
        tree.write(path,encoding='utf-8',xml_declaration=True)
    manifest['additional_fraction_case'] = dict(case='corrected_fractions',
        reason='Archived XML aliases other-land fraction as irrigation and rice, duplicating land area.',
        change='Zero extra irrigated and rice fractions; existing four exhaustive land fractions retained.',
        assumption='Agricultural land remains within other land; no separate irrigation or rice hydrology is represented.',
        original_effective_fraction_mean=float(np.mean((total+read_nc(target/'maps/fracother.nc'))[active])),
        duplicate_effective_irrigation_fraction_mean=float(np.mean(read_nc(target/'maps/fracother.nc')[active])),
        normalized_four_fractions=True,
        corrected_four_fraction_min=float(total[active].min()), corrected_four_fraction_max=float(total[active].max()))
    (dest/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest['additional_fraction_case'],indent=2))


if __name__ == '__main__':
    main()
