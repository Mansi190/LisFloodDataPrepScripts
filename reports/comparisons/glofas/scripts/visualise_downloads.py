"""Visualise downloaded GloFAS maps on their native grid around our catchment."""
from pathlib import Path
import csv
import json
import os
os.environ.setdefault('MPLCONFIGDIR', '/tmp/lisflood-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
import netCDF4
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from pyproj import Transformer
from shapely.geometry import box, shape
from shapely.ops import transform

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(__file__).resolve().parents[4]
DATA_ROOT = ROOT / 'glofas_parameter_comparision'
DATA = DATA_ROOT / 'data/v2.1.1_OS-LISFLOOD-v5.x'
REGION = ROOT / 'regions/lev6_4061001260_single'
FOOTPRINT = REGION / 'roi/calibration_footprint'
OUT = REGION / 'reports/glofas/downloaded_maps'
PARAMS = [
    ('UpperZoneTimeConstant', 'Upper groundwater time constant', 'days'),
    ('LowerZoneTimeConstant', 'Lower groundwater time constant', 'days'),
    ('GwPercValue', 'Maximum groundwater percolation', 'mm/day'),
    ('LZThreshold', 'Lower-zone outflow threshold', 'mm'),
    ('b_Xinanjiang', 'Xinanjiang infiltration exponent', 'dimensionless'),
    ('PowerPrefFlow', 'Preferential-flow exponent', 'dimensionless'),
    ('CalChanMan1', 'Channel Manning multiplier', 'dimensionless'),
]


def save_csv(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    geo = json.loads((FOOTPRINT / 'calibration_4120998630_wgs84.geojson').read_text())
    roi = shape(geo['features'][0]['geometry'])
    roi_m = gpd.read_file(FOOTPRINT / 'calibration_4120998630_utm45n.gpkg').to_crs(32645).geometry.union_all()
    footprint_info=json.loads((FOOTPRINT/'footprint_provenance.json').read_text())
    outlet_source=Path(footprint_info['source_run'])/'catchments/1/maps/outletsmall.map'
    with rasterio.open(outlet_source) as src:
        outlet=src.read(1,masked=True)
        rr,cc=np.where((~np.ma.getmaskarray(outlet)) & (outlet.filled(0)>0))
        assert len(rr)==1, 'Expected one calibration outlet'
        outlet_x,outlet_y=src.xy(int(rr[0]),int(cc[0]))
    # PCRaster clone CRS inherits the verified UTM 45N footprint CRS.
    outlet_lon,outlet_lat=Transformer.from_crs(32645,4326,always_xy=True).transform(outlet_x,outlet_y)
    to_m = Transformer.from_crs(4326, 32645, always_xy=True).transform
    bounds = roi.bounds
    with netCDF4.Dataset(DATA / 'parameters/UpperZoneTimeConstant_GloFASv5.nc') as ds:
        lon, lat = ds['lon'][:], ds['lat'][:]
    dx, dy = float(np.diff(lon).mean()), float(-np.diff(lat).mean())
    xi = np.where((lon >= bounds[0]-.20) & (lon <= bounds[2]+.20))[0]
    yi = np.where((lat >= bounds[1]-.20) & (lat <= bounds[3]+.20))[0]
    xs, ys = slice(xi[0], xi[-1]+1), slice(yi[0], yi[-1]+1)
    x, y = lon[xs], lat[ys]
    extent = [float(x[0]-dx/2), float(x[-1]+dx/2), float(y[-1]-dy/2), float(y[0]+dy/2)]
    weights = np.zeros((len(y), len(x)))
    for r, yy in enumerate(y):
        for c, xx in enumerate(x):
            pixel = transform(to_m, box(xx-dx/2, yy-dy/2, xx+dx/2, yy+dy/2))
            weights[r,c] = pixel.intersection(roi_m).area
    assert abs(weights.sum()-roi_m.area) < 10, 'Pixel intersections must cover the exact catchment'
    overlap = weights > .001

    arrays, summaries = {}, []
    for key, title, unit in PARAMS:
        with netCDF4.Dataset(DATA / 'parameters' / f'{key}_GloFASv5.nc') as ds:
            assert np.allclose(ds['lon'][xs],x) and np.allclose(ds['lat'][ys],y)
            arr = ds[key][ys,xs].astype('float64').filled(np.nan)
        arrays[key] = arr
        valid = overlap & np.isfinite(arr)
        vals, area = arr[valid], weights[valid]
        assert len(vals), key
        summaries.append(dict(parameter=key, units=unit,
                              min=float(vals.min()), area_weighted_mean=float(np.average(vals,weights=area)),
                              max=float(vals.max()), valid_native_cells=int(valid.sum()),
                              coverage_percent=float(min(100,100*area.sum()/roi_m.area))))

    with netCDF4.Dataset(DATA / 'intercatchments/GloFASv5_calibrated_regionalized_intercatchments.nc') as ds:
        ids = ds['Band1'][ys,xs].astype('float64').filled(np.nan)
    xlsx = DATA / 'intercatchments/GloFASv5_calibrated_regionalized_catchements_outlets.xlsx'
    outlets = pd.concat([pd.read_excel(xlsx,sheet_name=s).assign(method=s) for s in ('Calibrated','Regionalized')],ignore_index=True)
    assert not outlets['ID'].duplicated().any()
    lookup = outlets.set_index('ID')
    region_stats = []
    for ident in np.unique(ids[overlap & np.isfinite(ids)]):
        ident = int(ident)
        area = weights[(ids == ident) & overlap].sum()
        row = dict(region_id=ident, type=('Nearest-neighbour extrapolation' if ident == -1 else
                    'Calibrated' if 0 <= ident < 900000 else 'Regionalized' if ident >= 900000 else 'Unclassified'),
                   overlap_km2=float(area/1e6), catchment_percent=float(area/roi_m.area*100),
                   outlet_lon='', outlet_lat='')
        if ident in lookup.index:
            station = lookup.loc[ident]
            row.update(outlet_lon=float(station.LISFLOOD_X),outlet_lat=float(station.LISFLOOD_Y))
        region_stats.append(row)
    region_stats.sort(key=lambda r:r['overlap_km2'],reverse=True)
    save_csv(OUT/'catchment_parameter_summary.csv',summaries)
    save_csv(OUT/'overlapping_glofas_regions.csv',region_stats)

    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
    boundary = gpd.GeoSeries([roi],crs=4326)

    def base(ax):
        boundary.boundary.plot(ax=ax,color='#de2727',linewidth=1.2,zorder=4)
        ax.scatter([outlet_lon],[outlet_lat],s=60,c='#1265de',edgecolor='white',linewidth=1.3,zorder=8)
        ax.set_xlim(extent[:2]); ax.set_ylim(extent[2:])
        ax.set_aspect(1/np.cos(np.deg2rad((bounds[1]+bounds[3])/2)))
        ax.tick_params(labelsize=8)
        ax.set_xlabel('Longitude (°E)',fontsize=9)
        ax.set_ylabel('Latitude (°N)',fontsize=9)

    all_ids = np.unique(ids[np.isfinite(ids)])
    region_index = np.full(ids.shape,np.nan)
    for i, ident in enumerate(all_ids):
        region_index[ids == ident] = i
    colors = plt.get_cmap('tab20')(np.arange(len(all_ids)) % 20)
    region_cmap = ListedColormap(colors)
    region_norm = BoundaryNorm(np.arange(len(all_ids)+1)-.5,len(all_ids))

    fig, axes = plt.subplots(2,4,figsize=(19,12))
    fig.subplots_adjust(left=.045,right=.985,top=.87,bottom=.13,wspace=.40,hspace=.40)
    fig.suptitle('GloFAS v5 parameter maps around our calibration catchment',fontsize=21,weight='bold',y=.975)
    fig.text(.5,.925,'Red outline: our 4,828.86 km² catchment · blue circle: our outlet · native 0.05° GloFAS pixels',ha='center',fontsize=11)
    for ax, (key,title,unit), summary in zip(axes.flat,PARAMS,summaries):
        arr=arrays[key]
        valid=arr[np.isfinite(arr)]
        low,high=float(valid.min()),float(valid.max())
        if low == high:
            delta=max(abs(low)*.05,.01);low-=delta;high+=delta
        im=ax.imshow(np.ma.masked_invalid(arr),extent=extent,origin='upper',interpolation='nearest',cmap='viridis',vmin=low,vmax=high)
        base(ax)
        ax.set_title(key+'\n'+title,fontsize=10,weight='bold',pad=9)
        cb=fig.colorbar(im,ax=ax,orientation='horizontal',fraction=.045,pad=.14)
        cb.ax.tick_params(labelsize=8)
        suffix='' if unit=='dimensionless' else ' '+unit
        ax.text(.5,-.38,f'Within catchment: {summary["min"]:.3g}–{summary["max"]:.3g}{suffix}\nArea-weighted mean: {summary["area_weighted_mean"]:.3g}',transform=ax.transAxes,ha='center',fontsize=9)
    ax=axes.flat[-1]
    ax.imshow(np.ma.masked_invalid(region_index),extent=extent,origin='upper',interpolation='nearest',cmap=region_cmap,norm=region_norm)
    base(ax);ax.set_title('GloFAS calibration regions\nCategorical region IDs',fontsize=10,weight='bold',pad=9)
    ax.text(.5,-.25,'Overlapping IDs: '+', '.join(str(r['region_id']) for r in region_stats),transform=ax.transAxes,ha='center',fontsize=9,wrap=True)
    fig.text(.5,.025,'Each parameter has its own colour scale. No interpolation to 300 m. Summary statistics use exact pixel–catchment intersection areas in UTM 45N.\nThese are downloaded GloFAS values; our ongoing calibration results are not included.',ha='center',fontsize=10,linespacing=1.5)
    fig.savefig(OUT/'glofas_parameter_maps.png',dpi=170,facecolor='white')
    fig.savefig(OUT/'glofas_parameter_maps.pdf',facecolor='white')
    plt.close(fig)

    fig,(ax,side)=plt.subplots(1,2,figsize=(14,10),gridspec_kw={'width_ratios':[1.1,1]})
    fig.subplots_adjust(left=.07,right=.97,top=.85,bottom=.12,wspace=.18)
    fig.suptitle('Which GloFAS calibration regions overlap our catchment?',fontsize=19,weight='bold',y=.96)
    ax.imshow(np.ma.masked_invalid(region_index),extent=extent,origin='upper',interpolation='nearest',cmap=region_cmap,norm=region_norm)
    base(ax)
    patches=[]
    side.axis('off')
    text_y=.98
    side.text(0,text_y,'Overlap with our catchment',weight='bold',fontsize=14,transform=side.transAxes)
    text_y-=.065
    for r in region_stats:
        ident=r['region_id'];i=np.where(all_ids==ident)[0][0]
        patches.append(Patch(facecolor=colors[i],label=f'ID {ident} ({r["type"].lower()})'))
        side.text(0,text_y,f'ID {ident} · {r["type"]}\n{r["overlap_km2"]:,.2f} km²  |  {r["catchment_percent"]:.2f}% of our catchment',transform=side.transAxes,fontsize=11,linespacing=1.4)
        text_y-=.085
        if r['outlet_lon'] != '':
            xx,yy=r['outlet_lon'],r['outlet_lat']
            if extent[0]<=xx<=extent[1] and extent[2]<=yy<=extent[3]:
                ax.scatter([xx],[yy],marker='*',s=150,c='black',edgecolor='white',zorder=6)
                ax.annotate(str(ident),(xx,yy),xytext=(5,5),textcoords='offset points',fontsize=9)
            side.text(0,text_y+.025,f'Outlet: {xx:.3f}°E, {yy:.3f}°N',transform=side.transAxes,fontsize=10,color='#555555')
            text_y-=.025
    ax.legend(handles=patches,loc='upper left',fontsize=8,framealpha=.95)
    side.text(0,.015,f'Blue circle = OUR outlet: {outlet_lon:.4f}°E, {outlet_lat:.4f}°N\nRed outline = our calibration catchment\nColours = GloFAS region IDs, not parameter magnitude\n★ = GloFAS outlet, when inside this map window\n\nRegion IDs are matched to the downloaded outlet workbook.\n“Calibrated” and “regionalized” follow the source classification.',transform=side.transAxes,fontsize=9,linespacing=1.4)
    fig.text(.5,.035,'Native GloFAS grid: 0.05° (3 arcmin). Areas are intersections with our exact model-cell catchment footprint.\nGloFAS calibration-region boundaries need not match our catchment boundary.',ha='center',fontsize=10,linespacing=1.5)
    fig.savefig(OUT/'glofas_calibration_regions.png',dpi=170,facecolor='white')
    fig.savefig(OUT/'glofas_calibration_regions.pdf',facecolor='white')
    plt.close(fig)

    wb_path=OUT/'glofas_catchment_summary.xlsx'
    with pd.ExcelWriter(wb_path,engine='openpyxl') as writer:
        pd.DataFrame(summaries).to_excel(writer,sheet_name='Parameter summary',index=False)
        pd.DataFrame(region_stats).to_excel(writer,sheet_name='Overlapping regions',index=False)
        associated=outlets[outlets.ID.isin([r['region_id'] for r in region_stats])]
        associated.to_excel(writer,sheet_name='Associated outlets',index=False)
    (OUT/'visualisation_provenance.json').write_text(json.dumps(dict(native_resolution_degrees=dx,
        our_outlet=dict(source=str(outlet_source),source_crs='EPSG:32645',x=outlet_x,y=outlet_y,longitude=outlet_lon,latitude=outlet_lat),
        catchment_area_km2=roi_m.area/1e6,intersection_area_km2=weights.sum()/1e6,
        area_crs='EPSG:32645',intersecting_native_cells=int(overlap.sum()),
        method='Intersect projected native-grid pixel polygons with exact model catchment; area-weight means. Display original native-grid values without interpolation.',
        parameters=summaries,regions=region_stats),indent=2)+'\n')
    print(json.dumps(dict(parameters=summaries,regions=region_stats),indent=2))
    print('Outputs:',OUT)


if __name__=='__main__':
    main()
