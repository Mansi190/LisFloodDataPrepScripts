"""Publish offline dashboard bundles and register them by experiment and gauge."""
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd


sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts/pipeline'))
from pipeline_config import region_for_path


def dashboard_for_run(run):
    return region_for_path(run) / 'reports/calibration_dashboard/dist'


PREFIX = 'window.CALIBRATION_CATALOG = '


def optimizer_timing(run, station=None):
    if station is None:
        logs = [('recovery_resume.log', 'Resumed optimizer attempt'),
                ('calibration.log', 'Optimizer attempt')]
    else:
        logs = [(f'{station}_CAL_6_CALIBRATION.log', 'Station optimizer attempt'),
                (f'cal6_station_{station}.log', 'Station optimizer attempt')]
    for name, interval in logs:
        path = run/'logs'/name
        if not path.is_file():
            continue
        timing = {}
        with path.open(errors='replace') as log:
            for line in log:
                start = re.fullmatch(r'Running calibration using (\d+) cpus', line.strip())
                if start:
                    timing = {'workers': int(start[1])}
                end = re.fullmatch(r'>> Time elapsed: (\d+(?:\.\d+)?) s', line.strip())
                if end:
                    timing['seconds'] = float(end[1])
        if timing:
            return dict(timing, interval=interval, source='logs/'+name)


def single_gauge_timing(run):
    attempt = optimizer_timing(run)
    completed = run/'.calibration_completed'
    starts = list((run/'attempts').glob('*/.calibration_started'))
    if starts and completed.is_file():
        start = min(starts, key=lambda path: path.stat().st_mtime)
        seconds = completed.stat().st_mtime - start.stat().st_mtime
        if seconds >= 0:
            return dict(seconds=seconds, interval='First calibration start to completion (includes interruptions)',
                        source=f'{start.relative_to(run)} → {completed.name}',
                        attempts=[attempt] if attempt else [])
    if attempt:
        return attempt
    status_path = run/'workflow_status.json'
    if status_path.is_file():
        status = json.loads(status_path.read_text())
        if (status.get('status') == 'failed' and status.get('phase', '').startswith('preflight')
                and status.get('started_at') and status.get('updated_at')):
            seconds = (dt.datetime.fromisoformat(status['updated_at'])
                       - dt.datetime.fromisoformat(status['started_at'])).total_seconds()
            if seconds >= 0:
                return dict(seconds=seconds, interval='Workflow start to preflight failure (optimizer never started)',
                            source=status_path.name)


def parameter_maps(directory, data):
    """Read fitted-value comparison images supplied for this experiment and gauge."""
    assets = {}
    for parameter in data['parameters']:
        name = parameter['ParameterName']
        path = directory/(name+'.png')
        if path.is_file():
            assets['glofas/'+path.name] = path.read_bytes()
    if not assets:
        raise ValueError(f'No maps matching the fitted parameter names in {directory}')
    data['maps'] = [Path(name).stem for name in assets]
    return assets


def publish(out, data, title, date, *, history=None, assets=None):
    """Publish files first, then atomically switch the catalog to the new revision."""
    run, gauge = data['run'], data['basin']
    for value in (run, gauge):
        if not re.fullmatch(r'[\w-]+', value):
            raise ValueError(f'Unsupported experiment or gauge ID: {value}')
    dt.date.fromisoformat(date+'-01' if len(date) == 7 else date)
    parent = out/'runs'/run/gauge
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        stage = Path(temp)/'bundle'
        stage.mkdir()
        if history is not None:
            history.to_csv(stage/'candidate_history.csv', index=False)
        if data.get('days'):
            pd.DataFrame(dict(date=data['days'], reference_m3_s=data['referenceDaily'],
                              simulated_m3_s=data['candidates'][0]['daily'])).to_csv(stage/'daily_comparison.csv', index=False)
        for name, content in (assets or {}).items():
            dest = stage/name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(content)
        data['downloads'] = sorted(p.name for p in stage.glob('*.csv')) + ['snapshot.json']
        payload = json.dumps(data, allow_nan=False, separators=(',', ':'))
        (stage/'snapshot.json').write_text(payload)
        (stage/'data.js').write_text('window.receiveCalibration('+payload+');\n')
        digest = hashlib.sha256()
        for path in sorted(stage.rglob('*')):
            if path.is_file():
                digest.update(str(path.relative_to(stage)).encode())
                digest.update(hashlib.sha256(path.read_bytes()).digest())
        bundle = parent/digest.hexdigest()[:16]
        catalog = out/'catalog.js'
        # Lock a stable directory inode across catalog replacements.
        fd = os.open(out, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            if not bundle.exists():
                stage.rename(bundle)
            entries = json.loads(catalog.read_text()[len(PREFIX):].rstrip(';\n')) if catalog.exists() else []
            entries = [e for e in entries if (e['run'], e['gauge']) != (run, gauge)]
            entry = dict(run=run, gauge=gauge, title=title, date=date,
                                path=bundle.relative_to(out).as_posix(), flow=bool(data.get('days')))
            if data.get('candidates'):
                entry['kge'] = data['candidates'][0]['kge']
            if data.get('timing'):
                entry['timing'] = data['timing']
            entries.append(entry)
            entries.sort(key=lambda e: (e['date'], e['run']), reverse=True)
            tmp = Path(temp)/'catalog.js'
            tmp.write_text(PREFIX+json.dumps(entries, indent=2)+';\n')
            if not (out/'index.html').exists():
                index = Path(temp)/'index.html'
                shutil.copyfile(Path(__file__).with_name('regional_dashboard.html'), index)
                index.replace(out/'index.html')
            tmp.replace(catalog)
        finally:
            os.close(fd)
