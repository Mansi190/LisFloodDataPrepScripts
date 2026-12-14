"""Compare completed paired channel diagnostics and independently close the budget."""
import argparse
import json
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/pipeline"))
from pipeline_config import region_for_path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]


def metrics(sim, ref):
    pair = pd.concat([sim.rename('sim'), ref.rename('ref')], axis=1).dropna()
    r = pair.sim.corr(pair.ref)
    beta = pair.sim.mean()/pair.ref.mean()
    gamma = (pair.sim.std()/pair.sim.mean())/(pair.ref.std()/pair.ref.mean())
    return dict(n=len(pair), mean_sim_m3_s=float(pair.sim.mean()), mean_ref_m3_s=float(pair.ref.mean()),
                r=float(r), beta=float(beta), gamma=float(gamma),
                kge=float(1-np.sqrt((r-1)**2+(beta-1)**2+(gamma-1)**2)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment', type=Path)
    args = p.parse_args()
    root = args.experiment.resolve()
    out = region_for_path(root)/'reports'/root.name
    out.mkdir(parents=True, exist_ok=True)
    ref = pd.read_csv(ROOT/'regions/lev6_4061001260_single/GRRR/grrr_selected_2003_2020.csv', index_col=0, parse_dates=True)['hybas_4120998630']
    report, budgets = {}, {}
    for case in ['baseline','corrected']:
        for stage in ['prerun','run']:
            status = json.loads((root/case/f'{stage}_status.json').read_text())
            assert status['status']=='completed', (case,stage,status['status'])
            assert status['lisflood_source_unchanged']
        b = pd.read_csv(root/case/'out/run/water_budget.csv', parse_dates=['date']).set_index('date')
        assert len(b)==3470 and b.index.is_unique and b.index.is_monotonic_increasing
        assert np.isfinite(b.drop(columns=['model_mb_error_mm'])).all().all()
        budget = {}
        for period, data in [('full_run',b),('evaluation',b.loc['2012-07-02':'2020-12-31'])]:
            sums = data.filter(regex='_mm$').sum().to_dict()
            aet = sums['actual_transpiration_mm']+sums['actual_soil_evaporation_mm']+sums['interception_evaporation_mm']
            residual = sums['precipitation_mm']-aet-sums['groundwater_loss_mm']-sums['outlet_runoff_mm']-sums['storage_change_mm']
            assert np.isclose(residual, sums['residual_mm'], atol=1e-7)
            budget[period] = dict(days=len(data), precipitation_mm=sums['precipitation_mm'], actual_et_mm=aet,
                                 groundwater_loss_mm=sums['groundwater_loss_mm'], runoff_mm=sums['outlet_runoff_mm'],
                                 storage_change_mm=sums['storage_change_mm'], residual_mm=residual,
                                 residual_percent_precipitation=100*residual/sums['precipitation_mm'],
                                 sum_absolute_daily_residual_mm=float(data.residual_mm.abs().sum()),
                                 max_absolute_daily_residual_mm=float(data.residual_mm.abs().max()),
                                 excluded_groundwater_mm=sums['groundwater_excluded_mm'],
                                 unexplained_after_excluded_groundwater_mm=residual-sums['groundwater_excluded_mm'],
                                 model_mb_finite_days=int(np.isfinite(data.model_mb_error_mm).sum()))
        eval_data = b.loc['2012-07-02':'2020-12-31']
        budget['discharge_metrics'] = metrics(eval_data.outlet_discharge_m3_s,ref)
        annual = eval_data.filter(regex='_mm$').resample('YS').sum()
        annual.to_csv(out/f'{case}_annual_budget.csv')
        report[case] = budget
        budgets[case] = b
    assert np.allclose(budgets['baseline'].precipitation_mm, budgets['corrected'].precipitation_mm)
    report['forcing_identical'] = True
    report['lisflood_source_unchanged'] = True
    report['recalibration_performed'] = False
    report['closure_screen'] = 'abs(net residual) < 0.1% of precipitation; also inspect absolute daily errors'
    corrected = report['corrected']['evaluation']
    report['corrected_passes_net_closure_screen'] = abs(corrected['residual_percent_precipitation']) < .1
    (out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
    os.environ.setdefault('MPLCONFIGDIR',str(root/'corrected/cache/matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1,3,figsize=(15,4),constrained_layout=True)
    for case,color in [('baseline','#d07835'),('corrected','#198477')]:
        b=budgets[case].loc['2012-07-02':'2020-12-31']
        axes[0].plot(b.groupby(b.index.month).outlet_discharge_m3_s.mean(),label=case,color=color)
        axes[1].plot(b.index,b.residual_mm.cumsum(),label=case,color=color)
        axes[2].plot(b.index,b.residual_mm,label=case,color=color,linewidth=.6)
    ref=ref.loc['2012-07-02':'2020-12-31']
    axes[0].plot(ref.groupby(ref.index.month).mean(),label='GRRR reference',color='#2864a5')
    axes[0].set_xticks(range(1,13),list('JFMAMJJASOND'))
    axes[0].set_title('Fixed parameters: seasonal flow'); axes[0].set_ylabel('Discharge (m³/s)')
    axes[0].legend(frameon=False,fontsize=8)
    axes[1].set_title('Cumulative water-balance residual'); axes[1].set_ylabel('mm over catchment')
    axes[2].set_title('Daily water-balance residual'); axes[2].set_ylabel('mm/day')
    for ax in axes: ax.spines[['top','right']].set_visible(False)
    fig.savefig(out/'comparison.png',dpi=160)
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
