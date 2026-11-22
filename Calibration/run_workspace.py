"""Allocate isolated calibration runs; no scientific dependencies or model execution."""
import argparse
import ast
import configparser
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

CAL = Path(__file__).resolve().parent


def study_area_directory(basin=None):
    basin = str(basin or hybas_id())
    if not basin.isdigit():
        raise ValueError('Study area HYBAS ID must contain digits only')
    return CAL/'study_areas'/basin


def hybas_id():
    """Read the configured ROI filename without importing GIS dependencies."""
    override = os.environ.get('CALIBRATION_HYBAS_ID')
    if override:
        if not override.isdigit():
            raise ValueError('CALIBRATION_HYBAS_ID must contain digits only')
        return override
    tree = ast.parse((CAL.parent/'scripts/pipeline/pipeline_config.py').read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == 'ROI_SHAPEFILE' for t in node.targets):
            for value in ast.walk(node.value):
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    match = re.search(r'roi_lev\d+_(\d+)\.', value.value)
                    if match:
                        return match.group(1)
    raise ValueError('Cannot infer HYBAS ID from ROI_SHAPEFILE; set CALIBRATION_HYBAS_ID')


def runs(base, basin):
    pattern = re.compile(r'calibration_' + re.escape(basin) + r'_(\d+)$')
    return sorted((int(m.group(1)), p) for p in base.iterdir()
                  if p.is_dir() and (m := pattern.fullmatch(p.name)))


def resolve_run(path=None):
    supplied = path or os.environ.get('CALIBRATION_RUN_DIR')
    if supplied:
        result = Path(supplied).expanduser().resolve()
    else:
        base = study_area_directory()/'experiments'
        available = runs(base, hybas_id()) if base.exists() else []
        if not available:
            raise ValueError('No run workspace exists in this study area; supply --run-dir explicitly')
        result = available[-1][1]
    if not (result/'run_manifest.json').is_file():
        raise ValueError(f'Not a calibration run workspace: {result}')
    return result


def script_run_dir():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', help='Run workspace (default: environment or latest run for ROI)')
    return resolve_run(parser.parse_args().run_dir)


def update_manifest(run, **values):
    path = run/'run_manifest.json'
    data = json.loads(path.read_text()) if path.exists() else {}
    data.update(values)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2)+'\n')
    temporary.replace(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def write_settings(run, source, python):
    cfg = configparser.ConfigParser(interpolation=None)
    if not cfg.read(source/'settings_calibration.txt'):
        raise ValueError(f'Missing settings in {source}')
    paths = {
        'Stations': {'stations_data': source/'stations_data.csv',
                     'stations_links': source/'stations_links.csv',
                     'observed_discharges': source/'observed_discharges.csv'},
        'Path': {'param_ranges': source/'param_ranges.csv', 'subcatchment_path': run/'catchments',
                 'summary_path': run/'summary', 'gauges_path': source/'catchments/gauges.map',
                 'interstation_regions': source/'catchments/interstation_regions.map',
                 'inlets': source/'catchments/inlets.map', 'Temp': run/'temp'},
        'Templates': {'LISFLOODSettings': source/'templates/settings_lisflood.xml'}}
    for section, entries in paths.items():
        for key, path in entries.items():
            cfg.set(section, key, str(path))
    cfg.set('Path', 'PYTHONCMD', python)
    with (run/'settings_calibration.txt').open('w') as stream:
        cfg.write(stream)


def create_run(basin=None, base=None, source=None, python=None):
    basin = str(basin or hybas_id())
    if not basin.isdigit():
        raise ValueError('HYBAS ID must contain digits only')
    area = study_area_directory(basin)
    explicit_base = base is not None
    base = Path(base).resolve() if explicit_base else area/'experiments'
    source = Path(source).resolve() if source else (base if explicit_base else area)
    order = (source/'CatchmentsToProcess.txt').read_text().split()
    if not order or any(not station.isdigit() for station in order) or len(set(order)) != len(order):
        raise ValueError('Station order must contain unique numeric IDs')
    metadata = source/'preparation_manifest.json'
    if metadata.exists():
        prepared_basin = json.loads(metadata.read_text()).get('hybas_id')
        if prepared_basin and str(prepared_basin) != basin:
            raise ValueError('Prepared inputs belong to a different HYBAS ID')
    for name in ('settings_calibration.txt', 'stations_data.csv', 'stations_links.csv',
                 'observed_discharges.csv', 'param_ranges.csv', 'templates/settings_lisflood.xml'):
        if not (source/name).is_file():
            raise ValueError(f'Missing prepared input: {source/name}')
    for station in order:
        for name in ('maps', 'station', 'inflow/inflow.map'):
            if not (source/'catchments'/station/name).exists():
                raise ValueError(f'Missing prepared input: station {station}/{name}')
    base.mkdir(parents=True, exist_ok=True)
    available = runs(base, basin)
    number = available[-1][0]+1 if available else 1
    while True:
        run = base/f'calibration_{basin}_{number}'
        try:
            run.mkdir()
            break
        except FileExistsError:
            number += 1
    update_manifest(run, hybas_id=basin, run_number=number, status='preparing',
                    created_at=now(), prepared_from=str(source))
    try:
        for folder in ('logs', 'summary', 'temp', 'cache/matplotlib', 'cache/numba',
                       'cache/xdg', 'catchments'):
            (run/folder).mkdir(parents=True, exist_ok=True)
        (run/'CatchmentsToProcess.txt').write_text('\n'.join(order)+'\n')
        for station in order:
            prepared = source/'catchments'/station
            target = run/'catchments'/station
            target.mkdir()
            # LisCal requires inputs next to its station outputs. Links avoid duplicating data.
            for folder in ('maps', 'station'):
                (target/folder).symlink_to(os.path.relpath(prepared/folder, target), target_is_directory=True)
            for folder in ('inflow', 'settings', 'out'):
                (target/folder).mkdir()
            inlet = target/'inflow/inflow.map'
            inlet.symlink_to(os.path.relpath(prepared/'inflow/inflow.map', inlet.parent))
            # inflow_cut.map is regenerated by LisCal; chanq.tss uses this run's upstream results.
        write_settings(run, source, python or sys.executable)
        update_manifest(run, status='prepared')
    except Exception as exc:
        update_manifest(run, status='failed', error=str(exc))
        raise
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['create', 'resolve'])
    parser.add_argument('--hybas-id')
    parser.add_argument('--prepared-dir')
    parser.add_argument('--run-dir')
    args = parser.parse_args()
    if args.command == 'create':
        print(create_run(args.hybas_id, source=args.prepared_dir))
    else:
        run = resolve_run(args.run_dir)
        print(run)


if __name__ == '__main__':
    main()
