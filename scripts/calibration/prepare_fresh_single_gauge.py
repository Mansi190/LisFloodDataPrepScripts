"""Prepare a new calibration from corrected maps, without reading past parameters.

Run with the lisflood-calibration environment. Existing destinations are never overwritten.
Only input/configuration files are written; this script runs no simulations.
"""
import argparse
import configparser
from datetime import datetime
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import netCDF4
import lisflood
import numpy as np
import pandas as pd
import pcraster as pcr
from liscal import config
from liscal_v2 import installed_script, write_settings

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/pipeline'))
from corestack_classes import (FRACTION_CLASSES, ZERO_FRACTIONS, LULC_YEARS, annual_source,
                               validate_fractions, provenance, validate_annual_maps)
PARAMETER_SOURCE = 'https://ec-jrc.github.io/lisflood-code/5_annex_parameters/'
FRACTION_SOURCE = 'https://ec-jrc.github.io/lisflood-code/4_Static-Maps_land-use/'
INITIALIZATION_SOURCE = 'https://ec-jrc.github.io/lisflood-code/3_step4_model-initialisation/'
CALIBRATION_WORKERS = 14
# Documented ranges/defaults, independent of any previous calibration output.
PARAMETERS = [
    ('UpperZoneTimeConstant', .01, 40, 10),
    ('LowerZoneTimeConstant', 40, 730, 100),
    ('GwPercValue', .01, 2, .8),
    ('LZThreshold', 0, 30, 10),
    ('b_Xinanjiang', .01, 5, .5),
    ('PowerPrefFlow', .5, 8, 4),
    ('CalChanMan1', .5, 2, 1),
]
FIXED = {'GwLoss': 0, 'CalChanMan2': 1, 'QSplitMult': 2, 'adjust_Normal_Flood': .8}
FRACTIONS = list(FRACTION_CLASSES)
CHANNELS = ['chan', 'chanbw', 'chanbnkf', 'changrad', 'chanleng', 'chanman', 'chans']


def read_nc(path):
    with netCDF4.Dataset(path) as ds:
        v = next(v for v in ds.variables.values() if v.ndim == 2)
        return np.ma.filled(v[:].astype(float), np.nan)


def write_static(path, values, x, y, active, units='1'):
    with netCDF4.Dataset(path, 'w') as ds:
        for name, coordinates in [('y', y), ('x', x)]:
            ds.createDimension(name, len(coordinates))
            variable = ds.createVariable(name, 'f8', (name,))
            variable[:] = coordinates
            variable.units = 'm'
            variable.axis = name.upper()
        variable = ds.createVariable('Band1', 'f4', ('y', 'x'), fill_value=-9999., zlib=True)
        variable[:] = np.where(active, values, -9999.)
        variable.units = units
        ds.description = 'Projected cell area' if units == 'm2' else 'Land cover fraction'


def station_statistics(dest, station):
    """Run the installed preprocessing step before freezing station_data.csv."""
    script = installed_script('CAL_5c_FORCING_STATS.py')
    subprocess.run([sys.executable, str(script), str(dest/'settings_calibration.txt'), '1'],
                   cwd=dest, check=True)
    # init_settings creates this empty output folder for its settings preview.
    # The launcher requires a clean output directory before optimization.
    (station/'out/0').rmdir()
    data = pd.read_csv(station/'station/station_data.csv', index_col=0)['1']
    stats = {key: float(data[key]) for key in
             ('precip_budyko', 'PET_budyko', 'min_TAvgS', 'min_AridIdx')}
    if not all(np.isfinite(list(stats.values()))) or min(stats['precip_budyko'], stats['PET_budyko']) <= 0:
        raise ValueError(f'Invalid LisCal forcing statistics: {stats}')
    return stats


def change_xml(path, values=None, options=None):
    tree = ET.parse(path)
    for name, value in (values or {}).items():
        nodes = [e for e in tree.iter('textvar') if e.get('name') == name]
        if not nodes:
            nodes = [ET.SubElement(tree.getroot().find('lfbinding'), 'textvar', name=name)]
        for e in nodes:
            # Retain references from binding to uservariables, avoiding recursion.
            if e.get('value') != '$(' + name + ')':
                e.set('value', str(value))
    for name, value in (options or {}).items():
        nodes = [e for e in tree.iter('setoption') if e.get('name') == name]
        for e in nodes or [ET.SubElement(tree.getroot().find('lfoptions'), 'setoption', name=name)]:
            e.set('choice', str(value))
    tree.write(path, encoding='utf-8', xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study-area', type=Path, default=ROOT/'regions/lev6_4061001260_single/calibration',
                        help='Area folder containing shared discharge, settings and templates')
    parser.add_argument('--out', type=Path, help='Default: a dated calibration folder inside this area/experiments')
    parser.add_argument('--source-maps', type=Path, required=True,
                        help='Prepared corrected maps; supply explicitly rather than using a historical experiment')
    parser.add_argument('--stations', type=Path, help='Default: study-area stations_data.csv')
    parser.add_argument('--reference', type=Path, help='Default: study-area grrr_selected_2003_2020.csv')
    parser.add_argument('--v5-cold-start', action='store_true', help='Use per-trial prerun fluxes for v5 analytical layer-3 initialization')
    args = parser.parse_args()
    args.study_area = args.study_area.resolve()
    args.stations = args.stations or args.study_area/'stations_data.csv'
    args.reference = args.reference or args.study_area/'grrr_selected_2003_2020.csv'
    args.out = args.out or args.study_area/'experiments'/datetime.now().strftime('calibration_4120998630_%Y%m%d_%H%M%S')
    launcher = installed_script('CAL_6_CALIBRATION.py')
    if version('lisflood-model') != '5.1.0':
        parser.error('This profile requires LISFLOOD 5.1.0')
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    source = args.source_maps.resolve()
    station = dest/'catchments/1'
    for directory in ['maps', 'station', 'inflow', 'settings', 'out']:
        (station/directory).mkdir(parents=True)
    for directory in ['templates', 'logs', 'summary', 'temp', 'cache', 'reference']:
        (dest/directory).mkdir()
    # Freeze small static inputs; link the large meteorological time stacks.
    for path in source.iterdir():
        # These are intermediate DEM products, not model bindings; the 30 m
        # product deliberately has a different grid from the 300 m model.
        if path.stem in FRACTIONS + ['dem_30m', 'dem_300m']:
            continue
        target = station/'maps'/path.name
        if path.stem in ['pr', 'ta', 'et', 'es', 'e0']:
            target.symlink_to(path.resolve())
        else:
            shutil.copy2(path.resolve(), target)
    maps = station/'maps'
    pcr.setclone(str(maps/'masksmall.map'))
    active = pcr.pcr2numpy(pcr.readmap(str(maps/'masksmall.map')), 0) > 0
    outlet = pcr.pcr2numpy(pcr.readmap(str(maps/'outletsmall.map')), 0)
    assert np.count_nonzero(outlet) == 1 and np.all(active[outlet > 0])
    catch = pcr.pcr2numpy(pcr.catchment(pcr.readmap(str(maps/'ldd.map')), pcr.nominal(str(maps/'outletsmall.map'))), 0)
    assert np.all(catch[active] > 0), 'Disconnected active cells'
    with netCDF4.Dataset(maps/'chan.nc') as ds:
        x, y = ds['x'][:], ds['y'][:]
    assert active.shape == (len(y), len(x))
    assert np.all(read_nc(maps/'chan.nc')[active] == 1)
    channel_audit = {}
    for name in CHANNELS:
        data = read_nc(maps/f'{name}.nc')[active]
        assert np.isfinite(data).all() and (data > 0).all(), name
        channel_audit[name] = {'min': float(data.min()), 'max': float(data.max())}
    for name in FRACTIONS:
        with netCDF4.Dataset(source/f'{name}.nc') as ds:
            if not (np.array_equal(ds['x'][:], x) and np.array_equal(ds['y'][:], y)):
                raise ValueError(f'{name}: fraction coordinates do not match calibration grid')
    original = [read_nc(source/f'{name}.nc') for name in FRACTIONS]
    validate_annual_maps(maps, x, y, active, dict(zip(FRACTIONS, original)))
    total = sum(original)
    assert all(np.isfinite(a[active]).all() and (a[active] >= 0).all() and (a[active] <= 1).all() for a in original)
    separate = {name: read_nc(source/f'{name}.nc') for name in ZERO_FRACTIONS}
    validate_fractions({**dict(zip(FRACTIONS, original)), **separate}, active, require_zero=True)
    original_six = total + sum(separate.values())
    for name, array in zip(FRACTIONS, original):
        write_static(maps/f'{name}.nc', array, x, y, active)
    write_static(maps/'fraczero.nc', np.zeros(active.shape), x, y, active)
    if not (np.all(np.diff(x) == 300) and np.all(np.diff(y) == -300)):
        raise ValueError('Expected the projected 300 m grid for pixel area')
    write_static(maps/'pixarea.nc', np.full(active.shape, 300**2), x, y, active, 'm2')
    corrected_sum = sum(read_nc(maps/f'{name}.nc') for name in FRACTIONS)
    assert np.allclose(corrected_sum[active], 1., rtol=0, atol=1e-4)
    fraction_audit = dict(active_cells=int(active.sum()),
        original_four_sum_min=float(total[active].min()), original_four_sum_max=float(total[active].max()),
        cells_four_sum_error_above_1e_6=int(np.sum(np.abs(total[active]-1) > 1e-6)),
        original_six_sum_mean=float(np.mean(original_six[active])),
        original_six_sum_max=float(np.max(original_six[active])),
        corrected_six_sum_min=float(corrected_sum[active].min()), corrected_six_sum_max=float(corrected_sum[active].max()),
        assumption='Agriculture remains within other land. No separate irrigated/rice class or irrigation water use is represented.',
        method='Preserve validated forest/other/sealed/water fractions; bind irrigation/rice to a zero raster.',
        mapping_policy=provenance(),
        annual_sources={year: annual_source(year) for year in LULC_YEARS},
        reference=FRACTION_SOURCE)
    (dest/'fraction_audit.json').write_text(json.dumps(fraction_audit, indent=2)+'\n')
    # Check alignment and representative forcing values, without pretending to
    # have validated meteorological accuracy or every daily pixel.
    for path in maps.glob('*.nc'):
        with netCDF4.Dataset(path) as ds:
            assert np.array_equal(ds['x'][:], x) and np.array_equal(ds['y'][:], y), path
    forcing_audit = {}
    for name in ['pr', 'ta', 'et', 'es', 'e0']:
        with netCDF4.Dataset(maps/f'{name}.nc') as ds:
            t = ds['time']
            dates = netCDF4.num2date(t[:], t.units, calendar=getattr(t, 'calendar', 'standard'))
            actual_dates = [d.strftime('%Y-%m-%d') for d in dates]
            assert actual_dates == list(pd.date_range('2003-01-01', '2020-12-31').strftime('%Y-%m-%d'))
            variable = next(v for v in ds.variables.values() if v.ndim == 3)
            sample = np.ma.filled(variable[[0, len(dates)//2, len(dates)-1]], np.nan)[:, active]
            assert np.isfinite(sample).all(), name
            forcing_audit[name] = dict(path=str((maps/f'{name}.nc').resolve()), days=len(dates),
                units=getattr(variable, 'units', ''), calendar=getattr(t, 'calendar', 'standard'),
                finite_check='first, middle, last day only')
    # Same one gauge/reference product, with no nested inflows or old trial files.
    metadata = pd.read_csv(args.stations).query('ObsID == 1').copy()
    assert metadata.GaugeID.tolist() == ['hybas_4120998630']
    metadata['DrainingArea.km2.LDD'] = active.sum()*.09
    metadata['Spinup_days'] = 1096  # 2003-2005 includes leap day in 2004.
    metadata.to_csv(dest/'stations_data.csv', index=False)
    (dest/'stations_links.csv').write_text('ID,upstream\n1,\n')
    (dest/'CatchmentsToProcess.txt').write_text('1\n')
    pcr.report(pcr.nominal(pcr.ifthen(pcr.boolean(str(maps/'masksmall.map')), pcr.scalar(0))), str(station/'inflow/inflow.map'))
    reference = pd.read_csv(args.reference, index_col=0, parse_dates=True)[['hybas_4120998630']]
    assert reference.index.equals(pd.date_range('2003-01-01', '2020-12-31'))
    assert np.isfinite(reference.values).all() and (reference.values >= 0).all()
    reference.to_csv(dest/'reference/grrr_full.csv')
    training = reference.loc['2003-01-01':'2015-12-31'].rename(columns={'hybas_4120998630':'1'})
    training.index = training.index.strftime('%d/%m/%Y %H:%M')
    training.to_csv(station/'station/observations.csv')
    training.to_csv(dest/'observed_discharges.csv')
    data = metadata.set_index('ObsID').loc[1].copy()
    for key, value in dict(Obs_start='01/01/2003 00:00', Obs_end='31/12/2015 00:00',
                           Split_date='01/01/2006 00:00', Spinup_days=1096, N_data=len(training)).items():
        data[key] = value
    data.to_frame('1').to_csv(station/'station/station_data.csv')
    pd.DataFrame(PARAMETERS, columns=['ParameterName','MinValue','MaxValue','DefaultValue']).to_csv(dest/'param_ranges.csv', index=False)
    template = dest/'templates/settings_lisflood.xml'
    text = (args.study_area/'templates/settings_lisflood.xml').read_text()
    for name, value in FIXED.items():
        text = text.replace('%'+name, str(value))
    template.write_text(text)
    overrides = {name: '$(PathMaps)/fraczero.nc' for name in ['IrrigationFraction','RiceFraction']}
    overrides.update(proj4_params='+proj=utm +zone=45 +datum=WGS84 +units=m +no_defs',
                     MBErrorStorageRatioTSS='$(PathOut)/mb_storage_ratio.tss', AverageFractionsCatchmentTSS='$(PathOut)/fraction_sum.tss',
                     actETPBUDYKOUpsTS='$(PathOut)/actETPBUDYKOUps.tss', LZInitValue='-9999')
    # Mixed standard/proleptic Gregorian metadata is equivalent for 2003-2020;
    # actual decoded daily coordinates were checked above. Preserve source files.
    assert {v['calendar'] for v in forcing_audit.values()} <= {'standard', 'gregorian', 'proleptic_gregorian'}
    overrides['CalendarConvention'] = 'proleptic_gregorian'
    change_xml(template, overrides, dict(repMBTs=1, repBal1=0, repRateUpsGauges=0, repStateUpsGauges=0, repMeteoUpsGauges=0,
                                       repEtactBudykoTs=1, ColdStart=0, InitLisfloodwithoutsplit='%InitLisflood'))
    if args.v5_cold_start:
        change_xml(template, {'NumDaysSpinUp': 1096}, {'ColdStart': '%ColdStart'})
    cfg = configparser.ConfigParser(interpolation=None)
    if not cfg.read(args.study_area/'settings_calibration.txt'):
        raise FileNotFoundError(args.study_area/'settings_calibration.txt')
    for section, values in {
        'Main': dict(prerun_start='01/01/2003 00:00', prerun_end='31/12/2020 00:00', fast_debug='0'),
        'Stations': {k: str(dest/f'{k}.csv') for k in ['stations_data','stations_links','observed_discharges']},
        'Path': dict(PYTHONCMD=sys.executable, param_ranges=str(dest/'param_ranges.csv'), subcatchment_path=str(dest/'catchments'), summary_path=str(dest/'summary'), Temp=str(dest/'temp'),
                     gauges_path=str(maps/'outletsmall.map'), interstation_regions=str(maps/'masksmall.map'), inlets=str(station/'inflow/inflow.map')),
        'Templates': dict(LISFLOODSettings=str(template)),
        'DEAP': dict(objectives='KGE', numCPUs=str(CALIBRATION_WORKERS), pop='48', mu='16', lambda_='32', min_gen='6', max_gen='16', gen_offset='3', effmax_tol='0.003')
    }.items():
        for key, value in values.items():
            cfg.set(section, key, value)
    with (dest/'settings_calibration.txt').open('w') as f:
        cfg.write(f)
    loaded = config.ConfigCalibration(str(dest/'settings_calibration.txt'), n_cpus=CALIBRATION_WORKERS, seed='20261012')
    defaults = loaded.param_ranges.DefaultValue.values
    sub = SimpleNamespace(obsid=1, path=str(station), gaugeloc='242850.0 2473350.0', inflowflag='0')
    write_settings(loaded, sub, 'DEFAULT_PREVIEW', '31/12/2015 00:00', defaults)
    # A separate default-parameter diagnostic spans training and validation.
    preflight = dest/'preflight'
    for directory in ['settings', 'out/prerun', 'out/run']:
        (preflight/directory).mkdir(parents=True, exist_ok=True)
    (preflight/'maps').symlink_to(maps, target_is_directory=True)
    sub.path = str(preflight)
    files = write_settings(loaded, sub, 'DEFAULT', '31/12/2020 00:00', defaults)
    for stage, file in zip(['prerun','run'], files):
        target = preflight/'settings'/f'{stage}.xml'
        Path(file).rename(target)
        # Redirect only initial-state paths, leaving outputs in their own stage.
        tree = ET.parse(target)
        for e in tree.iter('textvar'):
            value = e.get('value', '')
            if re.fullmatch(r'\$\(PathOut\)/(uz|uzf|uzi|lz|tha|thb|thc|thfa|thfb|thfc|thia|thib|thic)\.end\.nc', value):
                e.set('value', value.replace('$(PathOut)', '$(PathInit)'))
        tree.write(target, encoding='utf-8', xml_declaration=True)
        change_xml(target, {'PathOut': str(preflight/'out'/stage), 'PathInit': str(preflight/'out/prerun')},
                   {'repMBTs': int(stage == 'run'), 'repStateUpsGauges': int(stage == 'run')})
    smoke = dest/'smoke'
    (smoke/'settings').mkdir(parents=True)
    (smoke/'out/run').mkdir(parents=True)
    (smoke/'maps').symlink_to(maps, target_is_directory=True)
    (smoke/'out/prerun').symlink_to(preflight/'out/prerun', target_is_directory=True)
    (smoke/'settings/run.xml').write_text((preflight/'settings/run.xml').read_text().replace(str(preflight), str(smoke)))
    change_xml(smoke/'settings/run.xml', {'StepEnd': '31/12/2003 00:00'})
    stats = station_statistics(dest, station)
    for path in list(station.glob('settings/*.xml')) + list(preflight.glob('settings/*.xml')) + list(smoke.glob('settings/*.xml')):
        if any(re.search(r'%[A-Za-z_]', value) for e in ET.parse(path).iter() for value in e.attrib.values()):
            raise ValueError(f'Unresolved template variable in {path}')
    hashes = {}
    for path in dest.rglob('*'):
        relative = path.relative_to(dest)
        if path.is_file() and 'cache' not in relative.parts:
            with path.open('rb') as stream:
                hashes[str(relative)] = hashlib.file_digest(stream, 'sha256').hexdigest()
    manifest = dict(status='prepared_pending_water_balance', gauge='hybas_4120998630', station_id=1,
        lisflood_version=lisflood.__version__, liscal_version=version('liscal'),
        liscal_launcher_sha256=hashlib.sha256(launcher.read_bytes()).hexdigest(),
        station_statistics=stats, cold_start=args.v5_cold_start, calibration_workers=CALIBRATION_WORKERS,
        seed='20261012', previous_calibration_values_used=False, previous_history_copied=False,
        parameter_source=PARAMETER_SOURCE, diagnostic_parameters=dict(zip(loaded.param_ranges.index, defaults)), fixed_parameters=FIXED,
        fixed_reason='Split routing/reservoirs disabled; groundwater loss fixed at zero absent evidence of an external loss.',
        dates=dict(prerun=['2003-01-01','2020-12-31'], normal_warmup=['2003-01-01','2005-12-31'],
                   calibration=['2006-01-01','2015-12-31'], validation=['2016-01-01','2020-12-31']),
        initialization_reference=INITIALIZATION_SOURCE,
        initialization_method='Separate climatological prerun; lower-zone steady state via LZInitValue=-9999 and soil moisture from prerun end states (ColdStart=0). Normal run restarts at 2003 and discards 1096 days.',
        objective='Installed LisCal ObjectiveKGE (KGE with coefficient-of-variation ratio)',
        reference='GRRR modeled discharge, not in-situ observations', forcing_audit=forcing_audit,
        channel_audit=channel_audit, active_cells=int(active.sum()), area_km2=float(active.sum()*.09),
        caveats=['New channel geometry is extrapolated from existing preparation relationships, not surveyed.',
                 'Climatological prerun uses full-period meteorological forcing, including validation years; validation discharge is withheld. This is retrospective validation, not a strict future-blind initialization test.',
                 'Analytical layer-3 initialization (v5 ColdStart=1) is not enabled; the template preserves end-state initialization for the version comparison.',
                 'Static land cover is used throughout the historical forcing period.',
                 'Forcing accuracy has not been established against independent observations.'],
        input_sha256=hashes)
    if args.v5_cold_start:
        manifest['initialization_method'] = 'Per-trial climatological prerun with ColdStart=0; exclude 1096 days from average fluxes. Normal simulation uses ColdStart=1 with its own prerun seepage maps and end states; discard 2003–2005 before KGE.'
        manifest['caveats'] = [v for v in manifest['caveats'] if not v.startswith('Analytical layer-3')]
    (dest/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(f'Prepared {dest}; no optimizer or simulation started.')


if __name__ == '__main__':
    main()
