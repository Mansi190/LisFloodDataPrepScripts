"""Stage the Gunupur single-gauge LISFLOOD/LisCal calibration."""
from pathlib import Path
import shutil
import sys
import configparser
import numpy as np
import pandas as pd
import pcraster as pcr
from netCDF4 import Dataset
import json

run = Path(__file__).resolve().parent
region = run.parents[1]
root = region.parents[1]
inputs = region/'inputs'
prior = root/'regions/lev6_4061001260_single/calibration/experiments/calibration_4120998630_20261123_runtime2'
short = Path('/tmp/lf-gunupur-cal01')
assert short.resolve()==run
sys.path.insert(0,str(root/'scripts/calibration'))
from prepare_channel_diagnostic import write_nc
gauge='hybas_4121059830'
station=run/'catchments/1'
maps=station/'maps'
for folder in [maps, station/'station', station/'settings', station/'inflow', station/'out',run/'logs',run/'templates',run/'summary',run/'temp',run/'cache']:
    folder.mkdir(parents=True,exist_ok=True)

with Dataset(inputs/'reportingStations/outlets.nc') as d:
    pts=d['Band1'][:].filled(0).astype('int32')
    x,y=d['x'][:],d['y'][:]
row,col=np.argwhere(pts==1).item(0),np.argwhere(pts==1).item(1)
assert np.count_nonzero(pts)==1
pcr.setclone(str(inputs/'maps/ldd.map'))
ldd=pcr.readmap(str(inputs/'maps/ldd.map'))
out=pcr.numpy2pcr(pcr.Nominal,pts,-9999)
active=pcr.pcr2numpy(pcr.catchment(ldd,out),0)==1
ldd=pcr.lddrepair(pcr.ifthen(pcr.numpy2pcr(pcr.Boolean,active.astype('uint8'),255),ldd))
pcr.report(ldd,str(maps/'ldd.map'))
mask=pcr.numpy2pcr(pcr.Boolean,active.astype('uint8'),255)
pcr.report(mask,str(maps/'masksmall.map'))
pcr.report(out,str(maps/'outletsmall.map'))
pcr.report(pcr.nominal(pcr.ifthen(mask,pcr.scalar(0))),str(station/'inflow/inflow.map'))
assert np.all(pcr.pcr2numpy(pcr.catchment(ldd,out),0)[active]==1)
write_nc(maps/'ldd.nc',pcr.pcr2numpy(pcr.scalar(ldd),np.nan),x,y,'1')
with Dataset(inputs/'maps/uparea.nc') as d:
    areas=d['Band1'][:]
    assert np.isclose(areas[row,col],active.sum()*.09)
    write_nc(maps/'upArea.nc',np.where(active,areas*1e6,np.nan),x,y,'m2')
for path in [*(inputs/'maps').rglob('*.nc'), *(inputs/'lai').rglob('*.nc'),*[inputs/'meteo'/f'{n}.nc' for n in ['pr','ta','e0','es','et']]]:
    if path.stem.lower() in ['uparea','ldd']: continue
    with Dataset(path) as d:
        assert np.array_equal(d['x'][:],x) and np.array_equal(d['y'][:],y),path
    (maps/path.name).symlink_to(path)
(maps/'fraczero.nc').symlink_to('fracrice.nc')
with Dataset(maps/'fraczero.nc') as d: assert (d['Band1'][:][active]==0).all()
reference=pd.read_csv(region/'GRRR/grrr_4121059830_2003_2020.csv',index_col='date',parse_dates=True)
assert reference.columns.tolist()==[gauge] and reference.index.equals(pd.date_range('2003-01-01','2020-12-31'))
assert np.isfinite(reference.values).all() and (reference.values>=0).all()
obs=reference.loc[:'2015'].rename(columns={gauge:'1'})
obs.index=obs.index.strftime('%d/%m/%Y %H:%M')
obs.to_csv(run/'observed_discharges.csv')
obs.to_csv(station/'station/observations.csv')
info=dict(StationName='Gunupur GRRR',GaugeID=gauge,EC_calib=1,CAL_TYPE=24,Spinup_days=1096,Min_calib_days=1095,LisfloodX=x[col],LisfloodY=y[row],DrainingArea=6999,**{'DrainingArea.km2.LDD':active.sum()*.09})
pd.DataFrame([dict(ObsID=1,**info)]).to_csv(run/'stations_data.csv',index=False)
info.update(Obs_start=obs.index[0],Obs_end=obs.index[-1],Split_date='01/01/2006 00:00',N_data=len(obs))
(run/'stations_links.csv').write_text('ID,upstream\n1,\n')
def field(name):
    with Dataset(maps/(name+'.nc')) as d:
        return d['Band1'][:][active].astype(float)
cover=field('fracforest')+field('fracother')
sums={}
for name,key in [('pr','precip_budyko'),('et','PET_budyko'),('ta','min_TAvgS')]:
    with Dataset(maps/(name+'.nc')) as d:
        v=d[name]
        total=np.zeros(active.sum()); training=total.copy(); minimum=np.full(active.sum(),np.inf)
        for i in range(0,len(v),32):
            a=np.ma.filled(v[i:i+32][:,active],np.nan)
            assert np.isfinite(a).all(),(name,i)
            total+=a.sum(axis=0,dtype=float)
            train=a[:max(0,len(obs)-i)]
            if len(train):
                training+=train.sum(axis=0,dtype=float)
                minimum=np.minimum(minimum,train.min(axis=0))
        if name=='ta':
            info[key]=float((minimum-.9674*.0065*field('elvstd')).min())
        else:
            sums[name]=total
            info[key]=float((training*cover).mean())
info['min_AridIdx']=float((sums['pr']/sums['et']).min())
pd.Series(info,name='1').to_csv(station/'station/station_data.csv')
shutil.copyfile(prior/'param_ranges.csv',run/'param_ranges.csv')
tpl=(prior/'templates/settings_lisflood.xml').read_text()
assert '+zone=45 ' in tpl
(run/'templates/settings_lisflood.xml').write_text(tpl.replace('+zone=45 ','+zone=44 '))
cfg=configparser.ConfigParser(interpolation=None)
cfg.read_string((prior/'settings_calibration.txt').read_text().replace('/tmp/lisflood-calibration-20261123',str(short)))
cfg['DEAP']['numcpus']='12'
with (run/'settings_calibration.txt').open('w') as f: cfg.write(f)
(run/'CatchmentsToProcess.txt').write_text('1\n')
(run/'preparation.json').write_text(json.dumps(dict(gauge=gauge,workers=12,objective='KGE',active_cells=int(active.sum()),area_km2=active.sum()*.09,calibration=['2006-01-01','2015-12-31'],held_out=['2016-01-01','2020-12-31'],seed=20261012,settings_source=str(prior),regional_inputs=str(inputs)),indent=2))
print('Prepared Gunupur',active.sum(),'cells',flush=True)
