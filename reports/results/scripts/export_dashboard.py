"""Export a read-only, reproducible snapshot of completed calibration candidates."""
import argparse
import datetime as dt
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT.parent / (ROOT.name + '.worktrees') / 'kge-volume-debugging-steps/archive/roi_lev6_4061001260/Calibration'
CHANNEL_EXPERIMENT = ROOT/'Calibration/study_areas/4061001260/experiments/channel_inputs_fixed_4061001260_20261011'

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

def previous_results(archive, experiment, run, current, reference):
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
    manifest = json.loads((experiment/'manifest.json').read_text())
    paired = json.loads((ROOT/'reports/archive/calibration'/experiment.name/'results.json').read_text())
    previous = dict(label='Archived selected simulation · original channel mask',
        source=str(path),nativePeriod=['2012-07-02','2020-12-31'],metrics=discharge_metrics(native,full.reindex(native.index)),
        optimizerMax=float(front.effmax_R.max()),days=native.index.strftime('%Y-%m-%d').tolist(),
        daily=native.round(5).tolist(),referenceDaily=full.reindex(native.index).round(5).tolist())
    comparison = dict(period=[str(common_dates.min().date()),str(common_dates.max().date())],
        days=common_dates.strftime('%Y-%m-%d').tolist(),previousDaily=old.reindex(common_dates).round(5).tolist(),
        currentDaily=current.reindex(common_dates).round(5).tolist(),referenceDaily=shared_ref.round(5).tolist(),
        previous=discharge_metrics(old.reindex(common_dates),shared_ref),current=discharge_metrics(current.reindex(common_dates),shared_ref))
    change = dict(originalCells=manifest['original_channel_cells'],activeCells=manifest['active_cells'],
        sourceTitle='Official LISFLOOD user guide · Channel mask (chan)',
        sourceUrl='https://ec-jrc.github.io/lisflood-code/4_Static-Maps_channel-geometry/#channel-mask-chan',
        implementation='scripts/calibration/prepare_channel_diagnostic.py',
        diagnosticPeriod=manifest['evaluation_dates'],
        pairedBaseline=paired['baseline']['discharge_metrics'],pairedCorrected=paired['corrected']['discharge_metrics'],
        pairedCorrectedClosurePassed=paired['corrected_passes_net_closure_screen'])
    return previous,comparison,change

def export_masks(archive,run,out):
    import os
    import netCDF4
    os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'reports/.cache/matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    def raster(path):
        with netCDF4.Dataset(path) as ds:
            return np.ma.filled(next(v for v in ds.variables.values() if v.ndim==2)[:].astype(float),np.nan)
    current_path=run/'catchments/1/maps/chan.nc'
    active=np.isfinite(raster(current_path))
    with netCDF4.Dataset(current_path) as ds:
        grid_x,grid_y=ds['x'][:],ds['y'][:]
    for label,path in [('previous',archive/'catchments/1/maps/chan.nc'),('current',run/'catchments/1/maps/chan.nc')]:
        with netCDF4.Dataset(path) as ds:
            if not np.array_equal(ds['x'][:],grid_x) or not np.array_equal(ds['y'][:],grid_y):
                raise ValueError('Channel-mask comparison coordinates differ')
        chan=raster(path)>0
        if chan.shape!=active.shape:raise ValueError('Channel-mask comparison grids differ')
        fig,ax=plt.subplots(figsize=(5,5),layout='constrained')
        ax.imshow(np.where(active,np.where(chan,1.,0.),np.nan),cmap=ListedColormap(['#dfe5dc','#087f82']),vmin=0,vmax=1,interpolation='nearest')
        ax.set_axis_off();fig.patch.set_alpha(0)
        fig.savefig(out/f'channel_mask_{label}.png',dpi=150,transparent=True);plt.close(fig)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--out', type=Path, default=ROOT/'reports/results/dashboard/dist')
    parser.add_argument('--previous-run',type=Path,default=ARCHIVE)
    parser.add_argument('--channel-experiment',type=Path,default=CHANNEL_EXPERIMENT)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    manifest = json.loads((run/'manifest.json').read_text())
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
    previous,comparison,change = previous_results(args.previous_run,args.channel_experiment,run,sim,ref)
    completed = (run/'.calibration_completed').exists()
    captured = dt.datetime.now().astimezone()
    workflow_path = run/'workflow_status.json'
    workflow = json.loads(workflow_path.read_text()) if workflow_path.exists() else {}
    generations = [int(p.name.split('_')[0]) for p in (run/'catchments/1/out').iterdir()
                   if p.name.split('_')[0].isdigit() and '_' in p.name]
    started = workflow.get('started_at')
    ended = workflow.get('updated_at') if workflow.get('status') == 'completed' else None
    elapsed_end = dt.datetime.fromisoformat(ended) if ended else captured
    elapsed = (elapsed_end-dt.datetime.fromisoformat(started)).total_seconds() if started else None
    progress = dict(currentGeneration=max(generations, default=int(history.generation.max())),
                    workers=workflow.get('workers'), elapsedHours=elapsed/3600 if elapsed is not None else None,
                    reportedStatus=workflow.get('status'), startedAt=started)
    data = dict(title='LISFLOOD calibration',basin='4120998630',run=run.name,
        capturedAt=captured.isoformat(timespec='seconds'),progress=progress,
        calibrationComplete=completed,dates=manifest['dates'],reference='GRRR modeled discharge',
        history=[dict(id=str(x.randId),generation=int(x.generation),run=int(x.runNumber),kge=float(x[metric])) for _,x in history.iterrows()],
        candidates=candidates,parameters=bounds.to_dict(orient='records'),days=dates,referenceDaily=ref.round(5).tolist(),
        previous=previous,comparison=comparison,channelChange=change,validation=None)
    validation = run/'summary/selected_results.json'
    if validation.exists():
        data['validation'] = json.loads(validation.read_text()).get('validation')
    out.mkdir(parents=True,exist_ok=True)
    payload = json.dumps(data,allow_nan=False,separators=(',',':'))
    for name, content in [('snapshot.json',payload),('data.js','window.CALIBRATION_DATA = '+payload+';\n')]:
        tmp=out/(name+'.tmp');tmp.write_text(content);tmp.replace(out/name)
    daily=pd.DataFrame({'date':dates,'grrr_m3_s':ref.values,'best_m3_s':candidates[0]['daily']})
    daily.to_csv(out/'daily_comparison.csv',index=False)
    pd.DataFrame({'date':comparison['days'],'grrr_m3_s':comparison['referenceDaily'],
                  'previous_m3_s':comparison['previousDaily'],'current_m3_s':comparison['currentDaily']}).to_csv(out/'previous_current_comparison.csv',index=False)
    export_masks(args.previous_run,run,out)
    history.to_csv(out/'candidate_history.csv',index=False)
    print(json.dumps(dict(evaluations=len(history),best=best.randId,kge=float(best[metric]),daily_days=len(ref),out=str(out)),indent=2))

if __name__ == '__main__':
    main()
