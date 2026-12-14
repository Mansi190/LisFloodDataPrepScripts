"""Read-only diagnosis from completed candidate outputs; never runs LISFLOOD."""
import argparse, datetime as dt, io, json, os
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/pipeline"))
from pipeline_config import region_for_path

def metrics(s,o):
    p=pd.concat([s.rename('s'),o.rename('o')],axis=1).dropna();s,o=p.s,p.o
    r=s.corr(o);beta=s.mean()/o.mean();gamma=(s.std(ddof=0)/s.mean())/(o.std(ddof=0)/o.mean())
    penalties=np.array([(r-1)**2,(beta-1)**2,(gamma-1)**2])
    return dict(n=len(p),kge=float(1-np.sqrt(penalties.sum())),r=float(r),beta=float(beta),gamma=float(gamma),
        bias_pct=float((beta-1)*100),nse=float(1-((s-o)**2).sum()/((o-o.mean())**2).sum()),
        rmse=float(np.sqrt(((s-o)**2).mean())),mean_sim=float(s.mean()),mean_ref=float(o.mean()),
        penalty_fraction=(penalties/penalties.sum()).tolist())

def read_trial(run,trial,index):
    xml=ET.parse(run/f'catchments/1/settings/settings_lisfloodRun{trial}.xml')
    settings={e.get('name'):e.get('value') for e in xml.iter('textvar')}
    origin=pd.to_datetime(settings['CalendarDayStart'],dayfirst=True)
    p=run/f'catchments/1/out/{trial}/dis.tss'
    with p.open() as f: next(f);n=int(next(f))
    a=np.loadtxt(p,skiprows=n+2,ndmin=2)
    return pd.Series(a[:,1],index=origin+pd.to_timedelta(a[:,0]-1,unit='D')).reindex(index)

def lag_table(s,o,maxlag=30):
    ix=s.index[maxlag+31:-maxlag-31]
    transforms={'raw':(s,o),'monthly_anomaly':(s-s.groupby(s.index.month).transform('mean'),o-o.groupby(o.index.month).transform('mean')),
        '31day_highpass':(s-s.rolling(31,center=True).mean(),o-o.rolling(31,center=True).mean()),'daily_change':(s.diff(),o.diff())}
    rows=[]
    for mode,(a,b) in transforms.items():
        for lag in range(-maxlag,maxlag+1):
            rows.append(dict(mode=mode,shift_sim_days=lag,r=a.shift(lag).loc[ix].corr(b.loc[ix])))
    return pd.DataFrame(rows)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('run',type=Path);args=ap.parse_args();run=args.run.resolve()
    out=region_for_path(run)/'reports'/run.name/'diagnosis';out.mkdir(parents=True,exist_ok=True)
    os.environ['MPLCONFIGDIR']=str(out/'mplcache')
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    text=(run/'catchments/1/paramsHistory.csv').read_text();text=text[:text.rfind('\n')+1]
    h=pd.read_csv(io.StringIO(text));k='Kling Gupta Efficiency';h=h[h.randId.str.match(r'^\d+_\d+$',na=False)].dropna(subset=[k]);best=h.loc[h[k].idxmax()];initial=h[h.generation==0];initial=initial.loc[initial[k].idxmax()]
    ref=pd.read_csv(run/'observed_discharges.csv',index_col=0);ref.index=pd.to_datetime(ref.index,format='%d/%m/%Y %H:%M');ref=ref.iloc[:,0].loc['2006':'2015']
    assert len(ref)==3652 and ref.notna().all()
    sim=read_trial(run,best.randId,ref.index);first=read_trial(run,initial.randId,ref.index)
    budget=pd.read_csv(run/'preflight/out/run/water_budget.csv',index_col='date',parse_dates=True).loc['2006':'2015']
    default=budget.outlet_discharge_m3_s.reindex(ref.index)
    m=metrics(sim,ref);assert abs(m['kge']-best[k])<1e-5
    summary=dict(captured_at=dt.datetime.now().astimezone().isoformat(),evaluations=len(h),best_trial=best.randId,
        best=m,initial_best_trial=initial.randId,initial_best=metrics(first,ref),default_preflight=metrics(default,ref),
        monthly_best=metrics(sim.resample('MS').mean(),ref.resample('MS').mean()),
        rainfall_mm=float(budget.precipitation_mm.sum()),reference_runoff_mm=float(ref.sum()*86400/(4828.86*1e6)*1000))
    lag=lag_table(sim,ref);lag.to_csv(out/'lag_diagnostics.csv',index=False)
    summary['lag_tests']={mode:dict(best_shift_sim_days=int(g.loc[g.r.idxmax(),'shift_sim_days']),best_r=float(g.r.max()),unshifted_r=float(g.loc[g.shift_sim_days==0,'r'].iloc[0])) for mode,g in lag.groupby('mode')}
    yearly=[]
    for year in range(2006,2016):
        s,o=sim.loc[str(year)],ref.loc[str(year)];a=metrics(s,o);a.pop('penalty_fraction')
        ix=s.index[30:-30];lags={j:s.shift(j).loc[ix].corr(o.loc[ix]) for j in range(-20,21)}
        a.update(year=year,best_raw_shift_sim_days=max(lags,key=lags.get),shifted_r=max(lags.values()),
            sim_annual_peak=str(s.idxmax().date()),ref_annual_peak=str(o.idxmax().date()),
            annual_peak_date_difference_days=int((s.idxmax()-o.idxmax()).days),rainfall_mm=float(budget.loc[str(year),'precipitation_mm'].sum()))
        yearly.append(a)
    pd.DataFrame(yearly).to_csv(out/'yearly_diagnostics.csv',index=False)
    seasons=pd.DataFrame({'sim':sim,'ref':ref,'initial':first,'default':default,'rainfall':budget.precipitation_mm}).groupby(ref.index.month).mean();seasons.to_csv(out/'monthly_climatology.csv')
    daily=pd.DataFrame({'reference':ref,'best':sim,'initial_best':first,'default':default,'rainfall_mm':budget.precipitation_mm});daily.to_csv(out/'daily_diagnostics.csv',index_label='date')
    summary['daily_change_std_ratio']=float(sim.diff().std()/ref.diff().std())
    # Flow quantiles are sorted independently; they do not pair events.
    summary['flow_quantiles']={str(q):{'sim':float(sim.quantile(q)),'ref':float(ref.quantile(q))} for q in [.01,.1,.5,.9,.95,.99,1.]}
    (out/'fit_diagnosis.json').write_text(json.dumps(summary,indent=2)+'\n')
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    fig,axs=plt.subplots(2,2,figsize=(13,8),layout='constrained');fig.suptitle(f'Preliminary fit diagnosis · trial {best.randId} · 2006–2015 only',fontsize=16)
    axs[0,0].bar(['Correlation','Mean bias','CV ratio'],np.array(m['penalty_fraction'])*100,color=['#087f82','#d17a3a','#849b84']);axs[0,0].set(ylabel='Share of squared KGE penalty (%)',title=f'Daily KGE {m["kge"]:.4f}; correlation dominates')
    for mode,g in lag.groupby('mode'):axs[0,1].plot(g.shift_sim_days,g.r,label=mode.replace('_',' '))
    axs[0,1].axvline(0,color='grey',lw=.8);axs[0,1].set(title='Does one fixed lag explain the mismatch?',xlabel='Shift simulated series (days); negative = earlier',ylabel='Correlation');axs[0,1].legend(fontsize=8)
    for col,label,color in [('ref','GRRR','#087f82'),('sim','Best','#d17a3a'),('default','Default preflight','#888888')]:axs[1,0].plot(seasons.index,seasons[col],label=label,color=color)
    axs[1,0].set(title='Mean seasonal hydrograph',xlabel='Month',ylabel='Discharge (m³/s)');axs[1,0].legend()
    yr=pd.DataFrame(yearly);axs[1,1].plot(yr.year,yr.kge,'o-',color='#087f82',label='KGE');axs[1,1].plot(yr.year,yr.r,'o-',color='#d17a3a',label='Correlation');axs[1,1].set(title='Mismatch persists across calibration years',xlabel='Year',ylabel='Score');axs[1,1].legend()
    for ext in ['png','pdf']:fig.savefig(out/f'fit_diagnosis.{ext}',dpi=160)
    plt.close(fig)
    fig,axs=plt.subplots(3,1,figsize=(14,10),layout='constrained');fig.suptitle('Event shape and seasonal response · unshifted daily discharge',fontsize=16)
    for ax,year in zip(axs,[2008,2011,2012]):
        d=daily.loc[f'{year}-05-01':f'{year}-12-31'];ax.plot(d.index,d.reference,color='#087f82',label='GRRR');ax.plot(d.index,d.best,color='#d17a3a',label='Best candidate');ax.plot(d.index,d.default,color='#888888',alpha=.6,lw=.8,label='Default preflight');ax.set(ylabel='m³/s',title=str(year));ax.legend(loc='upper left',ncol=3)
    for ext in ['png','pdf']:fig.savefig(out/f'event_comparison.{ext}',dpi=160)
    plt.close(fig)
    print(json.dumps(summary,indent=2));print('Output:',out)
if __name__=='__main__':main()
