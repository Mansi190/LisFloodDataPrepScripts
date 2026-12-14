"""Select one single-region GloFAS–GRRR site from cached source data.

Arguments: regional GRRR outlet CSV (compare_gauges.load_reaches), standard Asia
HydroBASINS level-12 zip, GloFAS v5 LDD NetCDF, GloFAS v5 upstream-area NetCDF,
India country boundary file (Natural Earth country table with iso_a3).
"""
import argparse
import sys
from pathlib import Path

import geopandas as gp
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
import pandas as pd
from pyproj import Geod
from shapely import intersects_xy, union_all
from shapely.geometry import box

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[1] / 'scripts/pipeline'))
from pipeline_config import region_directory
DATA = OUT.parent / "data/v2.1.1_OS-LISFLOOD-v5.x/intercatchments"
DIRECTIONS = {1:(1,-1),2:(1,0),3:(1,1),4:(0,-1),6:(0,1),7:(-1,-1),8:(-1,0),9:(-1,1)}


def glofas_watershed(start, ident, flow, regions):
    cells = {start}
    stack = [start]
    while stack:
        i,j = stack.pop()
        if regions[i,j] != ident:
            return None
        for code,(di,dj) in DIRECTIONS.items():
            cell = i-di,j-dj
            if flow[cell] == code and cell not in cells:
                cells.add(cell)
                stack.append(cell)
    return union_all([box(j/20-180,90-(i+1)/20,(j+1)/20-180,90-i/20) for i,j in cells])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('grrr','hydrobasins','flow','uparea','countries'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    india = gp.read_file(args.countries).query("iso_a3=='IND'").to_crs(4326).geometry.iloc[0]
    stations = pd.read_excel(next(DATA.glob('*.xlsx')),sheet_name='Calibrated')
    stations = stations[intersects_xy(india,stations.LISFLOOD_X,stations.LISFLOOD_Y)]
    points = pd.read_csv(args.grrr)
    basins = gp.read_file(args.hydrobasins,bbox=(61,0,105,43)).set_index('HYBAS_ID')
    with netCDF4.Dataset(args.flow) as ds:
        flow = ds['Band1'][:].filled(0)
    with netCDF4.Dataset(next(DATA.glob('*intercatchments.nc'))) as ds:
        regions = ds['Band1'][:].filled(-999999)
    geod = Geod(ellps='WGS84')
    candidates = []
    with netCDF4.Dataset(args.uparea) as ds:
        for s in stations.itertuples():
            lon,lat = s.LISFLOOD_X,s.LISFLOOD_Y
            near = points[(abs(points.grrr_lat-lat)<.05)&(abs(points.grrr_lon-lon)<.06)]
            cell = int((90-lat)*20),int((180+lon)*20)
            area = float(ds['Band1'][cell])/1e6
            if not 500 <= area <= 10000 or near.empty:
                continue
            glo = glofas_watershed(cell,s.ID,flow,regions)
            if glo is None:
                continue
            for p in near.itertuples():
                ident = int(p.grrr_id.split('_')[1])
                km = geod.inv(lon,lat,p.grrr_lon,p.grrr_lat)[2]/1000
                if km>5 or ident not in basins.index:
                    continue
                ha = basins.loc[ident,'UP_AREA']
                if abs(ha/area-1)>.05:
                    continue
                ids = {ident}
                while True:
                    new = ids | set(basins.index[basins.NEXT_DOWN.isin(ids)])
                    if new == ids:
                        break
                    ids = new
                sub = basins.loc[list(ids)]
                if abs(sub.SUB_AREA.sum()-ha)>max(2,.005*ha):
                    continue
                hydro = sub.geometry.union_all()
                g,h = gp.GeoSeries([glo.segmentize(.025),hydro],crs=4326).to_crs(6933)
                shared = g.intersection(h).area
                candidates.append((shared/(h.area+g.area-shared),s.ID,ident,km,area,ha,shared/g.area,shared/h.area,lon,lat,p.grrr_lon,p.grrr_lat,glo,hydro))
    if not candidates:
        raise ValueError('No qualifying pair')
    score,station,reach,km,ga,ha,fg,fh,x,y,rx,ry,glo,hydro = max(candidates,key=lambda r:r[0])
    print('qualified',len(candidates),'selected',station,reach,km,ga,ha,fg,fh,score,x,y,rx,ry)
    print('bounds',hydro.bounds,'fraction within country',hydro.intersection(india).area/hydro.area)
    region = Path(region_directory(int(reach), 12, 'catchment'))
    (region / 'roi').mkdir(parents=True, exist_ok=True)
    (region / 'plots').mkdir(parents=True, exist_ok=True)
    prefix = region / 'roi' / 'recommended_site'
    geom=gp.GeoDataFrame({'source':['GloFAS','HydroBASINS'],'outlet_id':[str(station),str(reach)],
                          'up_area_km2':[ga,ha]},geometry=[glo,hydro],crs=4326)
    geom.to_file(prefix.with_suffix('.gpkg'),layer='watersheds')
    pts=geom.copy()
    pts.geometry=gp.points_from_xy([x,rx],[y,ry],crs=4326)
    pts.to_file(prefix.with_suffix('.gpkg'),layer='outlets')
    fig,axes=plt.subplots(1,2,figsize=(11,6),layout='constrained')
    for ax in axes:
        gp.GeoSeries([hydro],crs=4326).plot(ax=ax,facecolor='#deeadf',edgecolor='#217252',linewidth=1.4)
        gp.GeoSeries([glo],crs=4326).boundary.plot(ax=ax,color='#71439e',linewidth=1.3)
        ax.scatter(x,y,c='#71439e',marker='s',s=65,label=f'GloFAS {station}')
        ax.scatter(rx,ry,c='#217252',s=42,marker='o',label=f'GRRR {reach}')
        ax.set_xlabel('Longitude (°E)')
        ax.set_ylabel('Latitude (°N)')
    axes[0].set_title('Full upstream watersheds')
    axes[1].set_xlim(min(x,rx)-.04,max(x,rx)+.04)
    axes[1].set_ylim(min(y,ry)-.04,max(y,ry)+.04)
    axes[1].set_title(f'Outlets · {km:.2f} km apart')
    axes[1].legend()
    fig.savefig(region / 'plots' / 'recommended_site.png',dpi=170)


if __name__=='__main__':
    main()
