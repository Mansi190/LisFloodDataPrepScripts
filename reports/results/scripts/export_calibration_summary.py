"""Refresh dashboard calibration statistics from archived optimizer outputs."""
import argparse
import csv
import json
import math
import re
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[3]
REGIONS = ROOT / 'regions'
TRIAL_ID = re.compile(r'\d+_\d+')


def read_scores(path):
    scores = {}
    if path.is_file():
        with path.open() as source:
            for row in csv.reader(source):
                if len(row) != 2 or not TRIAL_ID.fullmatch(row[0]):
                    continue
                try:
                    score = float(row[1])
                except ValueError:
                    continue
                if math.isfinite(score):
                    scores[row[0]] = score
    return scores


def trial_intervals(station, scores):
    intervals = []
    for trial in scores:
        discharge = station / 'out' / trial / 'dis.tss'
        if not discharge.is_file():
            continue
        for prefix in ('settings_lisfloodPreRun', 'templatePreRun'):
            settings = station / 'settings' / f'{prefix}{trial}.xml'
            if settings.is_file():
                start, end = settings.stat().st_mtime, discharge.stat().st_mtime
                if end > start:
                    intervals.append((start, end))
                break
    return intervals


def station_summary(run, station, nested):
    scores = read_scores(station / 'runs_log.csv')
    data = {}
    if scores:
        intervals = trial_intervals(station, scores)
        data.update(trials=len(scores), kge=max(scores.values()))
        if intervals:
            data.update(timedTrials=len(intervals), medianMinutes=median(end-start for start, end in intervals)/60,
                        recordedSpanMinutes=(max(end for _, end in intervals)-min(start for start, _ in intervals))/60)
    if nested:
        log_dir = run / 'logs'
        paths = [log_dir / f'{station.name}_CAL_6_CALIBRATION.log', log_dir / f'cal6_station_{station.name}.log']
        log = next((path for path in paths if path.is_file()), None)
        if log:
            content = log.read_text(errors='replace')
            if not re.search(r'^>> Time elapsed:', content, re.MULTILINE):
                generations = re.findall(r'^Generation (\d+), run \d+\s*$', content, re.MULTILINE)
                if generations:
                    data['status'] = f'Generation {generations[-1]} last recorded'
    else:
        for status_path in sorted((run / 'logs').glob('failed_*/workflow_status.json')):
            status = json.loads(status_path.read_text())
            if not scores and status.get('status') == 'failed' and status.get('phase') == 'calibration':
                data.update(status='Optimizer startup failed', workers=status.get('workers'))
                break
    return data


def refresh(region):
    out = region / 'reports/calibration_dashboard/dist'
    runs = sorted(settings.parent for layout in ('calibration/*', 'calibration/experiments/*')
                  for settings in region.glob(layout + '/settings_calibration.txt'))
    summary = {}
    for run in runs:
        stations = sorted((run / 'catchments').glob('*/station/station_data.csv'))
        if not stations:
            continue
        for metadata in stations:
            station = metadata.parents[1]
            with metadata.open() as source:
                gauge = dict(csv.reader(source))['GaugeID'].removeprefix('hybas_')
            data = station_summary(run, station, nested=len(stations) > 1)
            if run.name == 'five_gauges_liscal_20261201' and station.name == '5' and not data:
                data['status'] = 'Waiting for station 1 at capture'
            if data:
                summary.setdefault(run.name, {})[gauge] = data
    (out / 'calibration-summary.js').write_text(
        'window.CALIBRATION_SUMMARIES = ' + json.dumps(summary, indent=2, sort_keys=True) + ';\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--region', type=Path, help='Refresh one published regional dashboard')
    args = parser.parse_args()
    if args.region:
        refresh(args.region)
    else:
        for dashboard in REGIONS.glob('*/reports/calibration_dashboard/dist/catalog.js'):
            refresh(dashboard.parents[3])
