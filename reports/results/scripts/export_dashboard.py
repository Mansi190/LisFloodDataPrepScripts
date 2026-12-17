"""Export a read-only, reproducible snapshot of completed calibration candidates."""
from calibration_catalog import dashboard_for_run, single_gauge_timing, PREFIX, parameter_maps, publish
import argparse
import datetime as dt
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]

def discharge_metrics(sim, ref):
    if (not sim.index.equals(ref.index) or not np.isfinite(sim).all() or not np.isfinite(ref).all()
            or (sim.abs()>=1e20).any() or (ref.abs()>=1e20).any()):
        raise ValueError('Discharge comparison must have complete matching dates')
    r = float(sim.corr(ref))
    beta = float(sim.mean()/ref.mean())
    gamma = float((sim.std(ddof=0)/sim.mean())/(ref.std(ddof=0)/ref.mean()))
    return dict(n=len(sim), kge=float(1-np.sqrt((r-1)**2+(beta-1)**2+(gamma-1)**2)),
                r=r,beta=beta,gamma=gamma,biasPercent=100*(beta-1),
                rmse=float(np.sqrt(((sim-ref)**2).mean())),meanSim=float(sim.mean()),meanRef=float(ref.mean()))

def previous_results(archive, run, current, reference):
    path = archive/'backups/streamflow_simulated_best_run1.csv'
    frame = pd.read_csv(path,index_col=0)
    frame.index = pd.to_datetime(frame.index,format='%d/%m/%Y %H:%M')
    old = frame.iloc[:,0]
    full = pd.read_csv(run/'reference/grrr_full.csv',index_col=0,parse_dates=True).iloc[:,0]
    native = old.loc['2012-07-02':'2020-12-31']
    if len(native)!=3105:
        raise ValueError('Archived selected simulation does not cover the historical evaluation period')
    common_dates = current.index.intersection(native.index)
    if len(common_dates)!=len(pd.date_range(common_dates.min(),common_dates.max())):
        raise ValueError('Historical/current common period has gaps')
    shared_ref = full.reindex(common_dates)
    if not np.array_equal(shared_ref.values,reference.reindex(common_dates).values):
        raise ValueError('Historical comparison reference differs from calibration reference')
    front = pd.read_csv(archive/'catchments/1/front_history.csv')
    previous = dict(label='Archived selected simulation · original channel mask',
        source=str(path),nativePeriod=['2012-07-02','2020-12-31'],metrics=discharge_metrics(native,full.reindex(native.index)),
        optimizerMax=float(front.effmax_R.max()),days=native.index.strftime('%Y-%m-%d').tolist(),
        daily=native.round(5).tolist(),referenceDaily=full.reindex(native.index).round(5).tolist())
    comparison = dict(period=[str(common_dates.min().date()),str(common_dates.max().date())],
        days=common_dates.strftime('%Y-%m-%d').tolist(),previousDaily=old.reindex(common_dates).round(5).tolist(),
        currentDaily=current.reindex(common_dates).round(5).tolist(),referenceDaily=shared_ref.round(5).tolist(),
        previous=discharge_metrics(old.reindex(common_dates),shared_ref),current=discharge_metrics(current.reindex(common_dates),shared_ref))
    return previous, comparison

def saved_baseline(snapshot, current, reference, manifest):
    saved = json.loads(snapshot.read_text())
    previous = saved['previous']
    if manifest['gauge'] != 'hybas_' + saved['basin']:
        raise ValueError('Archived dashboard covers a different gauge')
    old = pd.Series(previous['daily'], index=pd.to_datetime(previous['days']))
    dates = current.index.intersection(old.index)
    shared = reference.loc[dates]
    old_ref = pd.Series(previous['referenceDaily'], index=old.index)
    if dates.empty or not np.array_equal(shared.round(5), old_ref.loc[dates]):
        raise ValueError('Archived reference differs on the shared evaluation dates')
    comparison = dict(period=[str(dates[0].date()), str(dates[-1].date())],
                      days=dates.strftime('%Y-%m-%d').tolist(), referenceDaily=shared.round(5).tolist(),
                      previousDaily=old.loc[dates].tolist(), currentDaily=current.loc[dates].round(5).tolist(),
                      previous=discharge_metrics(old.loc[dates], shared),
                      current=discharge_metrics(current.loc[dates], shared))
    return previous, comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--out', type=Path, help='Override the regional dashboard output directory')
    parser.add_argument('--previous-run',type=Path)
    parser.add_argument('--maps-dir', type=Path, help='GloFAS comparison PNGs for this fitted trial, named by parameter')
    parser.add_argument('--title', help='Experiment name shown in the dashboard')
    parser.add_argument('--date', help='Experiment date (YYYY-MM-DD)')
    parser.add_argument('--baseline-snapshot', type=Path, help='Reuse the archived baseline discharge')
    args = parser.parse_args()
    run = args.run.resolve()
    out = args.out.resolve() if args.out else dashboard_for_run(run)
    manifest_path = run/'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
    else:
        manifest = json.loads((run/'preparation.json').read_text())
        manifest['dates'] = dict(calibration=manifest['calibration'], validation=manifest['held_out'])
    if not (run/'catchments/1/paramsHistory.csv').exists():
        if not args.date:
            parser.error('Supply --date for a workspace without scored trials')
        data = dict(run=run.name, basin=manifest['gauge'].removeprefix('hybas_'), reference='GRRR modeled discharge',
                    areaKm2=manifest.get('area_km2'), dates=manifest['dates'], capturedAt=dt.datetime.now().astimezone().isoformat(),
                    candidates=[], parameters=[], history=[], days=[], validation=None, validationStatus='No archived result',
                    provenance='Prepared single-gauge workspace. No scored candidate history is present.')
        data['timing'] = single_gauge_timing(run)
        publish(out, data, args.title or run.name, args.date)
        return
    # Capture text once; a partially appended final row is excluded below.
    text = (run/'catchments/1/paramsHistory.csv').read_text()
    text = text[:text.rfind('\n')+1]
    history = pd.read_csv(io.StringIO(text))
    history = history[history.randId.str.match(r'^\d+_\d+$', na=False)].copy()
    metric = 'Kling Gupta Efficiency'
    history[metric] = pd.to_numeric(history[metric], errors='coerce')
    history = history[np.isfinite(history[metric])].drop_duplicates('randId')
    bounds = pd.read_csv(run/'param_ranges.csv')
    required = bounds.ParameterName.tolist()+[metric,'Correlation','Signal ratio (s/o) (Bias)','Noise ratio (s/o) (Spread)','generation','runNumber']
    history[required] = history[required].apply(pd.to_numeric, errors='coerce')
    history = history.dropna(subset=required)
    best = history.loc[history[metric].idxmax()]
    ref = pd.read_csv(run/'observed_discharges.csv', index_col=0)
    ref.index = pd.to_datetime(ref.index, format='%d/%m/%Y %H:%M')
    start, end = manifest['dates']['calibration']
    ref = ref.loc[start:end].iloc[:,0]
    if len(ref) != len(pd.date_range(start,end)) or not np.isfinite(ref).all():
        raise ValueError('Incomplete calibration reference')
    dates = ref.index.strftime('%Y-%m-%d').tolist()
    candidates = []
    for row in [best]:
        trial = str(row.randId)
        xml = ET.parse(run/f'catchments/1/settings/settings_lisfloodRun{trial}.xml')
        settings = {e.get('name'):e.get('value') for e in xml.iter('textvar')}
        origin = pd.to_datetime(settings['CalendarDayStart'], dayfirst=True)
        path = run/f'catchments/1/out/{trial}/dis.tss'
        with path.open() as f:
            next(f); count = int(next(f))
        values = np.loadtxt(path, skiprows=count+2, ndmin=2)
        sim = pd.Series(values[:,1], index=origin+pd.to_timedelta(values[:,0]-1, unit='D')).reindex(ref.index)
        if not np.isfinite(sim).all() or (sim.abs() >= 1e20).any():
            raise ValueError(f'Incomplete daily discharge for {trial}')
        r = float(np.corrcoef(sim,ref)[0,1])
        beta = float(sim.mean()/ref.mean())
        gamma = float((sim.std(ddof=0)/sim.mean())/(ref.std(ddof=0)/ref.mean()))
        kge = 1-np.sqrt((r-1)**2+(beta-1)**2+(gamma-1)**2)
        if abs(kge-float(row[metric])) > 1e-5:
            raise ValueError(f'KGE mismatch for {trial}: daily={kge}, history={row[metric]}')
        candidates.append(dict(id=trial,kge=float(row[metric]),r=r,beta=beta,gamma=gamma,
            nse=float(1-((sim-ref)**2).sum()/((ref-ref.mean())**2).sum()),
            rmse=float(np.sqrt(((sim-ref)**2).mean())),biasPercent=100*(beta-1),
            parameters={k:float(row[k]) for k in bounds.ParameterName},
            daily=sim.round(5).tolist()))
    previous = comparison = None
    if args.baseline_snapshot:
        previous,comparison = saved_baseline(args.baseline_snapshot,sim,ref,manifest)
    elif args.previous_run:
        previous,comparison = previous_results(args.previous_run,run,sim,ref)
    completed = (run/'.calibration_completed').exists()
    captured = dt.datetime.now().astimezone()
    workflow_path = run/'workflow_status.json'
    if not workflow_path.exists():
        workflow_path = run/'launch.json'
    workflow = json.loads(workflow_path.read_text()) if workflow_path.exists() else {}
    if workflow.get('action') == 'validate':
        workflow = {}  # Validation timing and workers describe a separate job.
    generations = [int(p.name.split('_')[0]) for p in (run/'catchments/1/out').iterdir()
                   if p.name.split('_')[0].isdigit() and '_' in p.name]
    started = workflow.get('started_at')
    ended = workflow.get('updated_at') if workflow.get('status') == 'completed' else None
    log = run/'logs/calibration.log'
    if workflow_path.name == 'launch.json' and started and log.is_file():
        # Direct LisCal launches finish without a workflow completion marker.
        output = log.read_text(errors='replace').rstrip()
        front = run/'catchments/1/pareto_front.csv'
        if output.endswith('==================== END ====================') and front.is_file():
            selected_kge = pd.read_csv(front)['effover(KGE)'].iloc[0]
            if not np.isclose(selected_kge, kge, rtol=0, atol=1e-6):
                raise ValueError('Selected KGE differs from the best scored trial')
            completed = True
            ended = dt.datetime.fromtimestamp(log.stat().st_mtime, dt.timezone.utc).isoformat()
            workflow['status'] = 'completed'
    elapsed_end = dt.datetime.fromisoformat(ended) if ended else captured
    elapsed = (elapsed_end-dt.datetime.fromisoformat(started)).total_seconds() if started else None
    progress = dict(currentGeneration=max(generations, default=int(history.generation.max())),
                    workers=workflow.get('workers'), elapsedHours=elapsed/3600 if elapsed is not None else None,
                    reportedStatus=workflow.get('status'), startedAt=started)
    data = dict(title='LISFLOOD calibration',basin=manifest['gauge'].removeprefix('hybas_'),run=run.name,
        capturedAt=captured.isoformat(timespec='seconds'),progress=progress,
        calibrationComplete=completed,dates=manifest['dates'],reference='GRRR modeled discharge',
        history=[dict(id=str(x.randId),generation=int(x.generation),run=int(x.runNumber),kge=float(x[metric])) for _,x in history.iterrows()],
        candidates=candidates,parameters=bounds.to_dict(orient='records'),days=dates,referenceDaily=ref.round(5).tolist(),
        previous=previous,comparison=comparison,validation=None)
    validation = run/'summary/selected_results.json'
    if validation.exists():
        results = json.loads(validation.read_text())
        data['validation'] = results.get('validation')
        budget = run/'selected_validation/out/run/water_budget.csv'
        if data['validation'] and budget.exists():
            start, end = manifest['dates']['validation']
            days = pd.date_range(start, end)
            discharge = pd.read_csv(budget, index_col='date', parse_dates=True)['outlet_discharge_m3_s'].reindex(days)
            target = pd.read_csv(run/'reference/grrr_full.csv', index_col=0, parse_dates=True).iloc[:,0].reindex(days)
            metrics = discharge_metrics(discharge, target)
            if not np.isclose(metrics['kge'], data['validation']['kge_components'][0], atol=1e-6):
                raise ValueError('Validation hydrograph differs from the selected validation summary')
            data['validationFlow'] = dict(days=days.strftime('%Y-%m-%d').tolist(),
                                          daily=discharge.round(5).tolist(), referenceDaily=target.round(5).tolist())
        selection = run/'selected_validation/selection.json'
        if selection.exists() and json.loads(selection.read_text())['trial'] != best.randId:
            raise ValueError('Held-out validation belongs to a different candidate')
        if 'calibration' in results and not np.isclose(results['calibration']['kge_components'][0], kge, atol=1e-5):
            raise ValueError('Selected rerun calibration score differs from candidate history')
    data['validationStatus'] = 'Pending' if not data['validation'] else 'Evaluated'
    data['provenance'] = 'Best trial selected by calibration KGE. Discharge from the trial XML and dis.tss was checked against paramsHistory.csv.'
    if manifest.get('area_km2'):
        data['areaKm2'] = manifest['area_km2']
    # Preserve the experiment identity when validation updates a published run.
    catalog = out/'catalog.js'
    entries = json.loads(catalog.read_text()[len(PREFIX):].rstrip(';\n')) if catalog.exists() else []
    prior = next((e for e in entries if e['run'] == run.name and e['gauge'] == data['basin']), {})
    date = args.date or prior.get('date') or (started or captured.isoformat())[:10]
    # Published maps describe a particular fit and can be reused for that fit.
    assets = {}
    if prior:
        previous_dir = out/prior['path']
        published = json.loads((previous_dir/'snapshot.json').read_text())
        same_fit = bool(published.get('candidates')) and published['candidates'][0]['parameters'] == candidates[0]['parameters']
        if same_fit and published.get('maps') and not args.maps_dir:
            data['maps'] = published['maps']
            if published.get('comparisonFiles'):
                data['comparisonFiles'] = published['comparisonFiles']
                for name in data['comparisonFiles']:
                    assets['glofas/'+name] = (previous_dir/'glofas'/name).read_bytes()
            for name in data['maps']:
                path = 'glofas/'+name+'.png'
                assets[path] = (previous_dir/path).read_bytes()
        if same_fit and published.get('historicalNotes') and not comparison and published['days'] == dates and published['candidates'][0]['daily'] == candidates[0]['daily']:
            for key in ('historicalNotes', 'previous', 'comparison'):
                data[key] = published[key]
            name = 'previous_current_comparison.csv'
            assets[name] = (previous_dir/name).read_bytes()
        if published.get('methodNotes'):
            data['methodNotes'] = published['methodNotes']
    if comparison:
        assets['previous_current_comparison.csv'] = pd.DataFrame(dict(
            date=comparison['days'], grrr_m3_s=comparison['referenceDaily'],
            previous_m3_s=comparison['previousDaily'], current_m3_s=comparison['currentDaily']
        )).to_csv(index=False).encode()
    if args.maps_dir and (args.maps_dir/'provenance.json').is_file() and (args.maps_dir/'parameter_comparison.csv').is_file():
        provenance = json.loads((args.maps_dir/'provenance.json').read_text())
        if Path(provenance['source_run']).resolve() != run or provenance['trial'] != trial:
            raise ValueError('GloFAS comparison belongs to another run or trial')
        comparison_values = pd.read_csv(args.maps_dir/'parameter_comparison.csv').set_index('parameter')
        data['maps'] = list(candidates[0]['parameters'])
        for name, value in candidates[0]['parameters'].items():
            if not np.isclose(comparison_values.loc[name, 'our_value'], value, rtol=1e-12, atol=1e-12):
                raise ValueError(f'GloFAS comparison has a different fitted value for {name}')
            assets[f'glofas/{name}.png'] = (args.maps_dir/f'{name}_comparison.png').read_bytes()
        data['comparisonFiles'] = ['parameter_comparison.pdf', 'parameter_comparison.csv']
        for name in data['comparisonFiles']:
            assets['glofas/'+name] = (args.maps_dir/name).read_bytes()
    elif args.maps_dir:
        assets.update(parameter_maps(args.maps_dir, data))
    assets['daily_comparison.csv'] = pd.DataFrame(dict(date=dates, grrr_m3_s=ref.values,
                                                       best_m3_s=candidates[0]['daily'])).to_csv(index=False).encode()
    data['timing'] = single_gauge_timing(run)
    if completed and ended and workflow_path.name == 'launch.json':
        progress['completedAt'] = ended
        data['timing'] = dict(seconds=elapsed, workers=progress['workers'],
                              interval='Launch to completion including interruptions',
                              source='launch.json and logs/calibration.log',
                              attempts=[data['timing']] if data['timing'] else [])
    publish(out, data, args.title or prior.get('title') or run.name, date, history=history, assets=assets)
    print(json.dumps(dict(evaluations=len(history),best=best.randId,kge=float(best[metric]),daily_days=len(ref),out=str(out)),indent=2))

if __name__ == '__main__':
    main()
