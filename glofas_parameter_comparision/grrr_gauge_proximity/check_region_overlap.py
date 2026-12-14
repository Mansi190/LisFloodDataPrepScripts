"""Rank basin 4061001260 GRRR watersheds by overlap with published calibrated GloFAS units.

Supply the standard Asia level-12 HydroBASINS ZIP as the positional argument.
Reads the original JRC raster polygons previously exported for this study or builds
the needed units directly from the JRC ID raster. Areas are in UTM zone 45N.
"""
import argparse
from pathlib import Path

import geopandas as gpd
import netCDF4
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import shapes
from shapely import union_all
from shapely.geometry import shape

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
REGION = ROOT / 'regions/lev6_4061001260_single'
REPORTS = REGION / 'reports/glofas_comparision'
DATA = OUT.parent / 'data/v2.1.1_OS-LISFLOOD-v5.x/intercatchments'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('asia_zip', type=Path)
    args = parser.parse_args()
    reaches = pd.read_csv(REPORTS / 'nearest_calibrated_gauges.csv')
    basins = gpd.read_file(args.asia_zip, bbox=(80, 18, 90, 28)).set_index('HYBAS_ID').to_crs(32645)
    watersheds = {}
    for key in reaches.grrr_id:
        reach = int(key.split('_')[1])
        ids = {reach}
        while True:
            upstream = ids | set(basins.index[basins.NEXT_DOWN.isin(ids)])
            if ids == upstream:
                break
            ids = upstream
        sub = basins.loc[list(ids)]
        area = basins.loc[reach, 'UP_AREA']
        assert abs(sub.SUB_AREA.sum()-area) < max(2, .005*area)
        watersheds[reach] = (area, sub.geometry.union_all())
    with rasterio.open(REGION / 'inputs/maps/area.tif') as ds:
        mask = ds.read(1, masked=True).filled(0) > 0
        domain = union_all([shape(g) for g,_ in shapes(mask.astype('uint8'),mask=mask,transform=ds.transform)])
    with netCDF4.Dataset(next(DATA.glob('*intercatchments.nc'))) as ds:
        a = ds['Band1'][:].filled(-999999).astype('int32')
    bounds = gpd.GeoSeries([b for _,b in watersheds.values()],crs=32645).to_crs(4326).total_bounds
    xmin,ymin,xmax,ymax = bounds
    regional = a[int((90-ymax)*20):int((90-ymin)*20)+1,int((xmin+180)*20):int((xmax+180)*20)+1]
    calibrated = pd.read_excel(next(DATA.glob('*.xlsx')),sheet_name='Calibrated').set_index('ID')
    units = {}
    for ident in set(np.unique(regional)) & set(calibrated.index):
        rr,cc = np.where(a==ident)
        i,j = rr.min(),cc.min()
        sub = a[i:rr.max()+1,j:cc.max()+1]
        tr = rasterio.transform.from_origin(-180+j*.05,90-i*.05,.05,.05)
        geom = union_all([shape(g) for g,_ in shapes(sub,mask=sub==ident,transform=tr)])
        units[ident] = gpd.GeoSeries([geom.segmentize(.025)],crs=4326).to_crs(32645).iloc[0]
    rows = []
    for key,(area,b) in watersheds.items():
        for ident,g in units.items():
            overlap = g.intersection(b).area
            if overlap:
                rows.append((key,ident,area,100*overlap/b.area,100*overlap/g.area,
                             100*overlap/(b.area+g.area-overlap),100*g.intersection(domain).area/g.area))
    result = pd.DataFrame(rows,columns=['hybas_id','glofas_id','hydrobasins_up_area_km2','pct_grrr_in_region',
                                        'pct_region_in_grrr','overlap_pct_of_union','pct_region_in_local_mask'])
    result = result.sort_values('overlap_pct_of_union',ascending=False)
    result.to_csv(REPORTS/'calibration_region_overlap.csv',index=False,float_format='%.4f')
    print(result.head(5).to_string(index=False))


if __name__ == '__main__':
    main()
