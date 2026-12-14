"""Plot the Gunupur site using the saved GIS and GRRR files and official GloFAS v5 routing grids."""
import argparse
import sys
from pathlib import Path

import geopandas as gp
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
import netCDF4
import numpy as np
import pandas as pd
from pyproj import Geod

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[1] / 'scripts/pipeline'))
from pipeline_config import region_directory

REGION = Path(region_directory(4121059830, 12, "catchment"))
PURPLE, ORANGE, SHARED, WATER = "#583879", "#ac5413", "#d5e8dc", "#367d9f"
OFFSETS = {1:(1,-1),2:(1,0),3:(1,1),4:(0,-1),6:(0,1),7:(-1,-1),8:(-1,0),9:(-1,1)}


def routing(flow_file, area_file):
    with netCDF4.Dataset(flow_file) as flow, netCDF4.Dataset(area_file) as areas:
        lon, lat = flow['lon'][:], flow['lat'][:]
        assert np.allclose(lon,areas['lon'][:]) and np.allclose(lat,areas['lat'][:])
        xs = np.flatnonzero((lon>83.15)&(lon<84.6))
        ys = np.flatnonzero((lat>18.7)&(lat<20.18))
        codes = flow['Band1'][ys,xs].filled(0)
        upstream = areas['Band1'][ys,xs].filled(0)/1e6
        segments, widths = [], []
        for i,j in zip(*np.where(upstream>=150)):
            code = int(codes[i,j])
            if code in OFFSETS:
                di,dj = OFFSETS[code]
                segments.append([(lon[xs[j]],lat[ys[i]]),(lon[xs[j]+dj],lat[ys[i]+di])])
                widths.append(.55+min(1.5,upstream[i,j]/3000))
        return segments,widths


def subbasin_figure(archive, outlet, local, segments):
    basins=gp.read_file(archive,bbox=(83,18.8,85,20)).set_index('HYBAS_ID')
    ident=4121059830
    ids={ident}
    while True:
        upstream=ids | set(basins.index[basins.NEXT_DOWN.isin(ids)])
        if upstream==ids:
            break
        ids=upstream
    selected=basins.loc[sorted(ids)]
    assert len(selected)==51 and abs(selected.SUB_AREA.sum()-selected.loc[ident,'UP_AREA'])<2
    target=selected.loc[[ident]]
    fig,axes=plt.subplots(1,2,figsize=(13,8))
    fig.subplots_adjust(top=.81,bottom=.21,left=.07,right=.97,wspace=.24)
    fig.suptitle('One outlet polygon, 51 contributing sub-basins',fontsize=22,fontweight='bold',y=.96)
    fig.text(.5,.88,'Gunupur  ·  HydroBASINS level 12  ·  Water from all 51 units reaches the GRRR outlet',ha='center',fontsize=13)
    for ax in axes:
        selected.plot(ax=ax,color='#edf3ea',edgecolor='#7d9083',linewidth=.6)
        target.plot(ax=ax,color='#ffd396',edgecolor=ORANGE,linewidth=1.4)
        ax.add_collection(LineCollection(segments,colors=WATER,linewidths=1.6,alpha=.8))
        local.plot(ax=ax,color='#162f35',linewidth=.85)
        ax.scatter(outlet.x,outlet.y,s=65,c=ORANGE,edgecolor='white',zorder=5)
        ax.ticklabel_format(useOffset=False)
        ax.set_xlabel('Longitude (°E)');ax.set_ylabel('Latitude (°N)')
    axes[0].set(xlim=(83.22,84.47),ylim=(18.85,20.04),title='Full upstream watershed · 6,999 km²')
    x0,y0,x1,y1=target.total_bounds
    axes[1].set(xlim=(x0-.035,x1+.035),ylim=(y0-.035,y1+.035),title='Outlet polygon 4121059830 · 54.8 km²')
    axes[0].add_patch(Rectangle((x0-.035,y0-.035),x1-x0+.07,y1-y0+.07,fill=False,linestyle='--',color='#444'))
    handles=[Patch(fc='#edf3ea',ec='#7d9083',label='Other contributing sub-basins (50)'),
             Patch(fc='#ffd396',ec=ORANGE,label='Outlet sub-basin (1)'),
             Line2D([],[],color=WATER,label='GloFAS routing'),
             Line2D([],[],color='#162f35',label='Local 300 m routing'),
             Line2D([],[],marker='o',ls='',color=ORANGE,label='GRRR outlet')]
    fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.10),ncol=3,frameon=False)
    fig.text(.5,.045,'The two directly upstream branches contribute 5,627.0 and 1,317.3 km². The outlet polygon adds 54.8 km² locally.',ha='center')
    return fig


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('flow_file','area_file','country_file','hydrobasins_zip'):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    gpkg=REGION/'roi'/'recommended_site.gpkg'
    bounds=gp.read_file(gpkg,layer='watersheds').set_index('source').to_crs(4326)
    pts=gp.read_file(gpkg,layer='outlets').set_index('source').to_crs(4326)
    g,h=bounds.loc['GloFAS'].geometry,bounds.loc['HydroBASINS'].geometry
    gs,hs=pts.loc['GloFAS'].geometry,pts.loc['HydroBASINS'].geometry
    distance=Geod(ellps='WGS84').inv(gs.x,gs.y,hs.x,hs.y)[2]/1000
    shapes=[g.intersection(h),g.difference(h),h.difference(g)]
    area=gp.GeoSeries(shapes,crs=4326).to_crs(6933).area.to_numpy()/1e6
    local=gp.read_file(REGION/'roi'/'gunupur_drainage.gpkg',layer='local_routing_300m')
    segments,widths=routing(args.flow_file,args.area_file)
    q=pd.read_csv(REGION/'GRRR'/'grrr_4121059830_2003_2020.csv',index_col='date',parse_dates=True).iloc[:,0]
    assert q.index.equals(pd.date_range('2003-01-01','2020-12-31')) and np.isfinite(q).all()
    fig=plt.figure(figsize=(13,10),facecolor='white')
    fig.text(.06,.95,'Do the two outlets drain the same land?',fontsize=24,weight='bold',color='#203338')
    fig.text(.06,.914,'Vamsadhara River near Gunupur, Odisha   /   GloFAS 17720   ·   GRRR 4121059830',fontsize=13)
    full=fig.add_axes([.055,.355,.49,.485])
    zoom=fig.add_axes([.62,.52,.32,.32])
    fig.text(.06,.86,'Upstream watershed boundaries',weight='bold',fontsize=15)
    fig.text(.61,.86,'Outlet detail',weight='bold',fontsize=15)
    for ax in (full,zoom):
        for geom,color in zip(shapes,[SHARED,'#cfbade','#ffcd96']):
            gp.GeoSeries([geom],crs=4326).plot(ax=ax,color=color,edgecolor='none')
        for geom,color in ((g,PURPLE),(h,ORANGE)):
            gp.GeoSeries([geom],crs=4326).boundary.plot(ax=ax,color=color,linewidth=.85)
        ax.add_collection(LineCollection(segments,linewidths=widths,colors=WATER,alpha=.85))
        local.plot(ax=ax,color="#162f35",linewidth=.85)
        for pt,marker,c in ((gs,'s',PURPLE),(hs,'o',ORANGE)):
            ax.scatter(pt.x,pt.y,s=72,marker=marker,c=c,edgecolor='white',linewidth=1.3,zorder=6)
        ax.tick_params(labelsize=8,color='#718184')
        ax.set_xlabel('Longitude (°E)',fontsize=9)
        ax.set_ylabel('Latitude (°N)',fontsize=9)
        ax.ticklabel_format(useOffset=False)
    full.set_xlim(83.20,84.50);full.set_ylim(18.85,20.04)
    # Label the actual detail-map window on the watershed overview.
    xmin,xmax,ymin,ymax=83.738,83.870,19.022,19.128
    full.add_patch(Rectangle((xmin,ymin),xmax-xmin,ymax-ymin,fill=False,edgecolor='#24323c',ls='--',lw=1.2,zorder=7))
    zoom.set_xlim(xmin,xmax);zoom.set_ylim(ymin,ymax)
    for v in np.arange(83.70,83.91,.05): zoom.axvline(v,color='#999',lw=.65,ls=':',zorder=1)
    for v in np.arange(19.,19.16,.05): zoom.axhline(v,color='#999',lw=.65,ls=':',zorder=1)
    zoom.plot([hs.x,gs.x],[hs.y,gs.y],ls='--',lw=1.2,c='#202020',zorder=5)
    zoom.annotate('GRRR outlet',(hs.x,hs.y),(-10,-20),textcoords='offset points',ha='right',color=ORANGE,weight='bold',fontsize=9)
    zoom.annotate('GloFAS outlet',(gs.x,gs.y),(5,12),textcoords='offset points',ha='left',color=PURPLE,weight='bold',fontsize=9)
    zoom.text(.03,.04,f'{distance:.2f} km straight-line separation',transform=zoom.transAxes,fontsize=10,bbox=dict(facecolor='white',edgecolor='none',alpha=.9))
    # Locator inset, separate from the map data.
    loc=fig.add_axes([.092,.377,.095,.105],facecolor='white')
    india=gp.read_file(args.country_file).query("iso_a3=='IND'")
    india.plot(ax=loc,color='#e4e6e1',edgecolor='#607070',linewidth=.5)
    loc.scatter(gs.x,gs.y,c='#9f291b',s=20);loc.set_axis_off()
    loc.set_title('India',fontsize=8,pad=0)
    handles=[Patch(facecolor=SHARED,label='Shared land'),Patch(facecolor='#cfbade',edgecolor=PURPLE,label='GloFAS only'),Patch(facecolor='#ffcd96',edgecolor=ORANGE,label='HydroBASINS only'),Line2D([],[],color=WATER,label='GloFAS routing'),Line2D([],[],color='#162f35',label='Local 300 m routing')]
    fig.legend(handles=handles,loc='center',bbox_to_anchor=(.50,.304),ncol=5,fontsize=9,frameon=False)
    fig.text(.605,.468,'Shared land',fontsize=12,weight='bold')
    fig.text(.605,.441,f'{area[0]:,.0f} km² of polygon overlap',fontsize=11)
    fig.text(.605,.415,f'{100*area[0]/(area[0]+area[1]):.1f}% of GloFAS   ·   {100*area[0]/(area[0]+area[2]):.1f}% of HydroBASINS',fontsize=10)
    fig.text(.605,.378,'Published upstream areas',fontsize=12,weight='bold')
    fig.text(.605,.351,'GloFAS 7,002.6 km²   ·   HydroBASINS 6,999.0 km²',fontsize=10)
    fig.text(.06,.254,'Discharge available for calibration',weight='bold',fontsize=15)
    qa=fig.add_axes([.08,.093,.88,.133])
    qa.plot(q.index,q,color='#246477',linewidth=.52)
    qa.set(ylabel='GRRR (m³/s)',ylim=(0,q.max()*1.08),xlim=(q.index.min(),q.index.max()))
    qa.grid(axis='y',alpha=.2);qa.spines[['top','right']].set_visible(False)
    fig.text(.06,.041,'Daily GRRR modelled discharge, 2003–2020. Both routing overlays show channels with ≥150 km² upstream. Dotted lines show its 0.05° grid.',fontsize=9)
    fig.text(.06,.021,'Boundaries: JRC GloFAS v5 and HydroBASINS Asia level 12. Outlet locations: JRC and Google GRRR. Overlap areas use an equal-area projection.',fontsize=8,color='#54656a')
    (REGION / "plots").mkdir(parents=True, exist_ok=True)
    fig.savefig(REGION/'plots'/'gunupur_site_analysis.png',dpi=170)
    detail=subbasin_figure(args.hydrobasins_zip,hs,local,segments)
    with PdfPages(REGION/'plots'/'gunupur_site_analysis.pdf') as pages:
        pages.savefig(fig)
        pages.savefig(detail)
    print(area)


if __name__=='__main__':
    main()
