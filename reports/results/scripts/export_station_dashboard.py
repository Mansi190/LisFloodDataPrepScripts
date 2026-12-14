"""Export GRRR nested-station LISCal results, including stations awaiting scores."""
import argparse
import datetime as dt
import io
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd

from calibration_catalog import dashboard_for_run, optimizer_timing, publish
from export_dashboard import discharge_metrics


def station_result(run, station):
    meta = pd.read_csv(station/'station/station_data.csv', index_col=0).iloc[:, 0]
    gauge = meta['GaugeID'].removeprefix('hybas_')
    start, end = pd.to_datetime([meta['Split_date'], meta['Obs_end']], dayfirst=True)
    result = dict(run=run.name, basin=gauge, reference='GRRR modeled discharge',
                  areaKm2=float(meta['DrainingArea.km2.LDD']), dates={'calibration':[str(start.date()), str(end.date())]},
                  capturedAt=dt.datetime.now().astimezone().isoformat(timespec='seconds'),
                  history=[], candidates=[], parameters=[], days=[], validation=None, validationStatus='No archived result',
                  provenance=f'Station {station.name}. Calibration dates and gauge from station_data.csv.')
    result['timing'] = optimizer_timing(run, station.name)
    path = station/'paramsHistory.csv'
    if not path.exists():
        return result, None
    raw = path.read_text()
    frame = pd.read_csv(io.StringIO(raw[:raw.rfind('\n')+1]), index_col=0)
    bounds = frame.loc[['MinValue','DefaultValue','MaxValue']].T.dropna().astype(float)
    metric = 'Kling Gupta Efficiency'
    history = frame[frame.index.str.fullmatch(r'\d+_\d+')].apply(pd.to_numeric, errors='coerce')
    history = history.dropna(subset=[metric, 'generation', 'runNumber', *bounds.index])
    history = history[~history.index.duplicated()]
    if history.empty:
        return result, None
    best = history.loc[history[metric].idxmax()]
    trial = best.name
    result['parameters'] = bounds.rename_axis('ParameterName').reset_index().to_dict('records')
    result['history'] = [dict(id=i, generation=int(row.generation), run=int(row.runNumber), kge=row[metric])
                         for i, row in history.iterrows()]
    candidate = dict(id=trial, kge=best[metric], parameters=best[bounds.index].to_dict())
    result['candidates'] = [candidate]
    tss = station/'out'/trial/'dis.tss'
    xml = next((p for p in (station/'settings'/f'{prefix}{trial}.xml' for prefix in ('settings_lisfloodRun','templateRun')) if p.exists()), None)
    if tss.exists() and xml:
        settings = {e.get('name'): e.get('value') for e in ET.parse(xml).iter('textvar')}
        origin = pd.to_datetime(settings['CalendarDayStart'], dayfirst=True)
        with tss.open() as stream:
            next(stream)
            columns = int(next(stream))
        values = np.loadtxt(tss, skiprows=columns+2, ndmin=2)
        dates = pd.date_range(start, end)
        sim = pd.Series(values[:,1], index=origin+pd.to_timedelta(values[:,0]-1, unit='D')).reindex(dates)
        observed = pd.read_csv(station/'station/observations.csv', index_col=0).iloc[:,0]
        observed.index = pd.to_datetime(observed.index, dayfirst=True)
        ref = observed.reindex(dates)
        if not np.isfinite([sim, ref]).all() or max(sim.abs().max(), ref.abs().max()) >= 1e20:
            raise ValueError(f'Incomplete or invalid daily pairs for {station} trial {trial}')
        metrics = discharge_metrics(sim, ref)
        if not np.isclose(metrics['kge'], candidate['kge'], atol=1e-5):
            raise ValueError(f'KGE mismatch for {station} trial {trial}: {metrics["kge"]} vs {candidate["kge"]}')
        candidate.update(metrics, daily=sim.round(5).tolist())
        result.update(days=dates.strftime('%Y-%m-%d').tolist(), referenceDaily=ref.round(5).tolist())
        result['provenance'] += ' Selected trial discharge checked against its optimizer KGE.'
    return result, history.reset_index()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--date', required=True)
    parser.add_argument('--title', required=True)
    parser.add_argument('--out', type=Path, help='Override the regional dashboard output directory')
    args = parser.parse_args()
    args.run = args.run.resolve()
    out = args.out.resolve() if args.out else dashboard_for_run(args.run)
    for path in sorted((args.run/'catchments').glob('*/station/station_data.csv')):
        data, history = station_result(args.run, path.parents[1])
        publish(out, data, args.title, args.date, history=history)
        print(data['basin'], len(data['history']), len(data['days']))


if __name__ == '__main__':
    main()
