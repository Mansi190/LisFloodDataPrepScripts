"""Compare the completed catchment calibration with native-grid GloFAS values."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

os.environ.setdefault('MPLCONFIGDIR', '/tmp/lisflood-matplotlib')
os.environ.setdefault('XDG_CACHE_HOME', '/tmp/lisflood-comparison-cache')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import Normalize, TwoSlopeNorm
from matplotlib.lines import Line2D
import geopandas as gpd
import netCDF4
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import box
from shapely.ops import transform

from visualise_downloads import REGION, DATA, PARAMS

OUT = REGION / 'reports/glofas/corestack50_4120998630_20261103'
METHOD_SOURCE = ('https://confluence.ecmwf.int/spaces/CEMS/pages/673567680/'
                 'GloFAS+v5+calibration+methodology+and+parameters')
MODEL_SOURCE = ('https://confluence.ecmwf.int/spaces/CEMS/pages/673567675/'
                'GloFAS+v5+hydrological+model')
BLUE, ORANGE = '#137b91', '#c4472d'


# Hash the exact sources so the comparison can be traced to this completed run.
def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# Use the inverse weighted empirical CDF: percentiles describe catchment area.
def weighted_quantiles(values, weights, probabilities):
    order = np.argsort(values)
    values, weights = np.asarray(values)[order], np.asarray(weights)[order]
    cumulative = np.cumsum(weights) / weights.sum()
    return values[np.minimum(np.searchsorted(cumulative, probabilities), len(values)-1)]


# Intersect native pixel polygons with the verified 300 m catchment footprint.
def load_comparison(footprint_dir):
    footprint = json.loads((footprint_dir/'footprint_provenance.json').read_text())
    run = Path(footprint['source_run'])
    metadata = run/'manifest.json'
    if metadata.exists():
        manifest = json.loads(metadata.read_text())
        assert (run/'.calibration_completed').exists(), 'Calibration must be complete'
    else:
        metadata = run/'preparation.json'
        manifest = json.loads(metadata.read_text())
        manifest['dates'] = dict(calibration=manifest['calibration'], validation=manifest['held_out'])
        if not (run/'logs/calibration.log').read_text().rstrip().endswith('==================== END ===================='):
            raise ValueError('LisCal has not completed')
    assert manifest['gauge'].removeprefix('hybas_') == footprint['gauge_id']
    crs = footprint['projected_crs']
    mask = run/'catchments/1/maps/masksmall.map'
    assert sha256(mask) == footprint['source_sha256'], 'Catchment mask changed'
    gpkg = footprint_dir / next(name for name in footprint['files'] if name.endswith('.gpkg'))
    assert sha256(gpkg) == footprint['files'][gpkg.name]['sha256']
    roi = gpd.read_file(gpkg).to_crs(crs).geometry.union_all()
    assert abs(roi.area-footprint['area_m2']) < 1
    history_path = run/'catchments/1/paramsHistory.csv'
    history = pd.read_csv(history_path).iloc[3:]
    history['Kling Gupta Efficiency'] = pd.to_numeric(history['Kling Gupta Efficiency'])
    best = history.loc[history['Kling Gupta Efficiency'].idxmax()]
    trial = str(best.randId)
    settings = run/f'catchments/1/settings/settings_lisfloodRun{trial}.xml'
    tree = ET.parse(settings)
    options = {e.get('name'): e.get('choice') for e in tree.iter('setoption')}
    assert options['MCTRouting'] == '0', 'Review channel multiplier applicability'
    bounds = pd.read_csv(run/'param_ranges.csv').set_index('ParameterName')
    pareto = pd.read_csv(run/'catchments/1/pareto_front.csv').iloc[0]
    for i, (key, _, _) in enumerate(PARAMS):
        # Pareto CSV is rounded; retain the full-precision history and XML values.
        assert np.isclose(best[key], pareto[f'param_{i:02}_{key}'], rtol=5e-6)
        xml_key = 'CalChanMan' if key == 'CalChanMan1' else key
        xml_value = next(e.get('value') for e in tree.iter('textvar')
                         if e.get('name') == xml_key)
        assert np.isclose(float(xml_value), best[key], rtol=1e-12)
    download = json.loads((DATA/'download_manifest.json').read_text())
    # The existing downloader stores file entries under "files".
    sources = [Path(__file__), mask, gpkg, history_path, settings, run/'param_ranges.csv', metadata, run/'catchments/1/pareto_front.csv']
    with netCDF4.Dataset(DATA/'parameters/UpperZoneTimeConstant_GloFASv5.nc') as ds:
        lon, lat = np.asarray(ds['lon'][:]), np.asarray(ds['lat'][:])
    assert np.allclose(np.diff(lon), .05) and np.allclose(np.diff(lat), -.05)
    roi_geo = gpd.GeoSeries([roi], crs=crs).to_crs(4326)
    xmin, ymin, xmax, ymax = roi_geo.total_bounds
    cols = np.where((lon >= xmin-.05) & (lon <= xmax+.05))[0]
    rows = np.where((lat >= ymin-.05) & (lat <= ymax+.05))[0]
    xs, ys = slice(cols[0], cols[-1]+1), slice(rows[0], rows[-1]+1)
    project = Transformer.from_crs(4326, crs, always_xy=True).transform
    cells, indices, areas = [], [], []
    for r, yy in enumerate(lat[ys]):
        for c, xx in enumerate(lon[xs]):
            clipped = transform(project, box(xx-.025, yy-.025, xx+.025, yy+.025)).intersection(roi)
            if clipped.area > .001:
                cells.append(clipped)
                indices.append((r, c))
                areas.append(clipped.area)
    cells = gpd.GeoDataFrame({'area_m2': areas}, geometry=cells, crs=crs)
    assert abs(cells.area_m2.sum()-roi.area) < 10
    rr, cc = np.asarray(indices).T
    for key, _, _ in PARAMS:
        path = DATA/f'parameters/{key}_GloFASv5.nc'
        sources.append(path)
        assert sha256(path) == download['files'][f'parameters/{path.name}']['sha256']
        with netCDF4.Dataset(path) as ds:
            assert np.allclose(ds['lon'][xs], lon[xs]) and np.allclose(ds['lat'][ys], lat[ys])
            arr = ds[key][ys, xs].astype('float64').filled(np.nan)
        cells[key] = arr[rr, cc]
        assert np.isfinite(cells[key]).all(), f'Missing coverage: {key}'
    path = DATA/'intercatchments/GloFASv5_calibrated_regionalized_intercatchments.nc'
    sources.append(path)
    assert sha256(path) == download['files'][f'intercatchments/{path.name}']['sha256']
    with netCDF4.Dataset(path) as ds:
        assert np.allclose(ds['lon'][xs], lon[xs]) and np.allclose(ds['lat'][ys], lat[ys])
        ids = ds['Band1'][ys, xs].astype('float64').filled(np.nan)[rr, cc]
    assert np.isfinite(ids).all()
    cells['region_id'] = ids.astype(int)
    return run, manifest, roi_geo, cells, best, bounds, trial, sources, options


# Summarize spatial distributions without treating pixels as independent samples.
def make_tables(cells, best, bounds):
    summaries, regional = [], []
    weights = cells.area_m2.to_numpy()
    for key, _, unit in PARAMS:
        values, ours = cells[key].to_numpy(), float(best[key])
        q05, q25, q50, q75, q95 = weighted_quantiles(values, weights, [.05,.25,.5,.75,.95])
        summaries.append(dict(parameter=key, units=unit, our_value=ours,
            our_min=float(bounds.loc[key, 'MinValue']), our_max=float(bounds.loc[key, 'MaxValue']),
            glofas_min=float(values.min()), glofas_p05=q05, glofas_p25=q25,
            glofas_median=q50, glofas_p75=q75, glofas_p95=q95,
            glofas_max=float(values.max()), glofas_area_weighted_mean=float(np.average(values, weights=weights)),
            difference_from_glofas_median=ours-q50,
            area_below_our_value_percent=100*weights[values < ours].sum()/weights.sum(),
            area_at_our_value_percent=100*weights[np.isclose(values, ours, rtol=1e-10, atol=1e-12)].sum()/weights.sum(),
            coverage_percent=100*weights.sum()/cells.geometry.area.sum(),
            comparability=('Multiplier only; GloFAS routing applicability unverified' if key == 'CalChanMan1'
                           else 'Descriptive parameter comparison; different model configurations')))
        for ident, group in cells.groupby('region_id'):
            v, w = group[key].to_numpy(), group.area_m2.to_numpy()
            regional.append(dict(parameter=key, units=unit, region_id=int(ident),
                catchment_percent=100*w.sum()/weights.sum(), our_value=ours,
                glofas_min=float(v.min()), glofas_median=float(weighted_quantiles(v,w,[.5])[0]),
                glofas_max=float(v.max()), glofas_area_weighted_mean=float(np.average(v,weights=w)),
                native_cells=len(v)))
    return pd.DataFrame(summaries), pd.DataFrame(regional)


# Give every parameter its own raw-unit axis and show both search bounds.
def plot_overview(summary, trial, kge, gauge, area):
    fig, axes = plt.subplots(7, 1, figsize=(12, 13))
    fig.subplots_adjust(top=.88, bottom=.075, left=.30, right=.94, hspace=1.05)
    fig.suptitle('Our fitted parameters compared with GloFAS v5', fontsize=20, weight='bold', y=.975)
    fig.text(.5,.94,f'Catchment {gauge} · {area:,.2f} km² · selected trial {trial} · calibration KGE {kge:.4f}',ha='center',fontsize=11)
    legend = [Line2D([],[],color=BLUE,lw=7,label='GloFAS middle 50% of area'),
              Line2D([],[],color=BLUE,lw=2,label='GloFAS 5th–95th percentiles'),
              Line2D([],[],color=BLUE,marker='D',ls='',label='GloFAS median'),
              Line2D([],[],color=ORANGE,marker='o',ls='',label='Our fitted value')]
    fig.legend(handles=legend,loc='upper center',bbox_to_anchor=(.54,.925),ncol=2,frameon=False)
    for ax, row, (_, title, unit) in zip(axes, summary.to_dict('records'), PARAMS):
        glofas_max = 5 if row['parameter'] == 'CalChanMan1' else row['our_max']
        ax.axvspan(row['our_min'], row['our_max'], color='#eef0f2', zorder=0)
        if glofas_max != row['our_max']:
            ax.axvspan(row['our_max'],glofas_max,facecolor='none',edgecolor='#b8bec4',hatch='///',lw=0)
        ax.plot([row['glofas_min'],row['glofas_max']], [0,0], color=BLUE,lw=.9,alpha=.5)
        ax.plot([row['glofas_p05'],row['glofas_p95']], [0,0], color=BLUE,lw=2)
        ax.plot([row['glofas_p25'],row['glofas_p75']], [0,0], color=BLUE,lw=8,solid_capstyle='butt')
        ax.scatter(row['glofas_median'],0,marker='D',s=48,color=BLUE,edgecolor='white',zorder=4)
        ax.scatter(row['our_value'],.32,s=65,color=ORANGE,zorder=5)
        ax.text(row['our_value'],.49,f"Ours {row['our_value']:.4g}",ha='center',color=ORANGE,fontsize=10)
        ax.text(-.025,.45,f"{row['parameter']}\n{title}",transform=ax.transAxes,ha='right',va='center',fontsize=10)
        ax.set_xlim(row['our_min']-.025*(glofas_max-row['our_min']),glofas_max+.04*(glofas_max-row['our_min']))
        ax.set_ylim(-.25,.9); ax.set_yticks([])
        ax.set_xlabel(unit if unit != 'dimensionless' else 'Dimensionless',labelpad=1,fontsize=9)
        ax.spines[['top','right','left']].set_visible(False)
        ax.tick_params(axis='x',labelsize=9)
    fig.text(.5,.022,'Bands show spatial variation, not uncertainty. Grey = our allowed range; hatched = GloFAS-only extension.\nThin teal line = local minimum–maximum. CalChanMan1: multiplier comparison only; GloFAS routing mask not verified.',ha='center',fontsize=10)
    return fig


# Plot exact clipped native pixels; our uniform assignment is constructed for display.
def plot_maps(geo, cells_geo, row, title):
    key = row['parameter']
    low, high = min(row['our_value'],row['glofas_min']), max(row['our_value'],row['glofas_max'])
    pad = max((high-low)*.02,1e-6)
    norm = Normalize(low-pad,high+pad)
    diffs = row['our_value']-cells_geo[key]
    limit = max(abs(diffs.min()),abs(diffs.max()),1e-8)
    fig, axes = plt.subplots(1,3,figsize=(14,7.4))
    fig.subplots_adjust(left=.055,right=.96,bottom=.22,top=.79,wspace=.24)
    fig.suptitle(f'{key} · {title}',fontsize=19,weight='bold',y=.97)
    unit = row['units']
    fig.text(.5,.91,f"Our fitted value: {row['our_value']:.6g} {unit}  |  GloFAS local median: {row['glofas_median']:.6g} {unit}",ha='center',fontsize=11)
    geo.plot(ax=axes[0],color=plt.get_cmap('viridis')(norm(row['our_value'])))
    cells_geo.plot(column=key,ax=axes[1],cmap='viridis',norm=norm,linewidth=0)
    cells_geo.assign(difference=diffs).plot(column='difference',ax=axes[2],cmap='RdBu_r',norm=TwoSlopeNorm(0,-limit,limit),linewidth=0)
    xmin,ymin,xmax,ymax=geo.total_bounds
    for ax, label in zip(axes,['Our catchment-wide assignment','GloFAS · native 0.05° pixels','Difference · ours − GloFAS']):
        geo.boundary.plot(ax=ax,color='#273444',lw=.7)
        ax.set_xlim(xmin-.025,xmax+.025);ax.set_ylim(ymin-.025,ymax+.025)
        ax.set_title(label,fontsize=11,pad=12)
        ax.set_xlabel('Longitude (°E)',fontsize=9);ax.set_ylabel('Latitude (°N)',fontsize=9)
        ax.tick_params(labelsize=8)
    for ax in axes[:2]:
        fig.colorbar(plt.cm.ScalarMappable(norm=norm,cmap='viridis'),ax=ax,orientation='horizontal',fraction=.05,pad=.15,label=unit)
    fig.colorbar(plt.cm.ScalarMappable(norm=TwoSlopeNorm(0,-limit,limit),cmap='RdBu_r'),ax=axes[2],orientation='horizontal',fraction=.05,pad=.15,label=unit)
    foot='Identical value scales on left and centre. Difference: red = ours higher; blue = ours lower.\nOur map is a visual assignment of the fitted constant; it was not exported by LisCal. GloFAS pixels are clipped, not interpolated.'
    if key == 'CalChanMan1':
        foot+='\nMultiplier comparison only. GloFAS kinematic/diffusive applicability and effective Manning roughness are not evaluated.'
    fig.text(.5,.045,foot,ha='center',fontsize=10,linespacing=1.5)
    return fig


# Keep all region assignments visible and identify the two dominant overlaps.
def plot_regions(regional, summary):
    regions=regional[['region_id','catchment_percent']].drop_duplicates().sort_values('catchment_percent',ascending=False)
    columns=['Parameter','Our value']+[f"ID {int(r.region_id)}\n{r.catchment_percent:.2f}% of area" for r in regions.itertuples()]
    rows=[]
    for s in summary.itertuples():
        label=s.parameter+(f' ({s.units})' if s.units != 'dimensionless' else '')
        row=[label,f'{s.our_value:.5g}']
        for ident in regions.region_id:
            r=regional[(regional.parameter==s.parameter)&(regional.region_id==ident)].iloc[0]
            row.append(f'{r.glofas_median:.5g}' if r.glofas_min==r.glofas_max else f'{r.glofas_median:.4g}\n[{r.glofas_min:.3g}, {r.glofas_max:.3g}]')
        rows.append(row)
    fig,ax=plt.subplots(figsize=(17,7.5));ax.axis('off')
    fig.suptitle('Compare with each overlapping GloFAS parameter region',fontsize=20,weight='bold',y=.95)
    fig.text(.5,.87,'Values are area-weighted medians within the overlap; brackets show minimum–maximum where values differ.',ha='center',fontsize=11)
    table=ax.table(cellText=rows,colLabels=columns,cellLoc='center',bbox=[0,.16,1,.68],colWidths=[.21,.09]+[.70/len(regions)]*len(regions))
    table.auto_set_font_size(False);table.set_fontsize(10)
    for (r,c),cell in table.get_celld().items():
        cell.set_edgecolor('#dbe2e7')
        if r==0:cell.set_facecolor('#e9eff3');cell.set_text_props(weight='bold')
        elif c==1:cell.set_facecolor('#fff0e9');cell.set_text_props(color=ORANGE)
        elif c in (2,3):cell.set_facecolor('#edf6f7')
    fig.text(.5,.065,'Regions are ordered by overlap area. Small edge overlaps are retained.\nCalChanMan1 is a raw multiplier comparison; active-routing and effective-roughness comparisons remain unavailable.',ha='center',fontsize=11)
    return fig


# Include the limitations in the shareable PDF, as well as in the methods file.
def plot_limitations():
    fig=plt.figure(figsize=(12,11))
    fig.suptitle('What this comparison can and cannot establish',fontsize=20,weight='bold',y=.95)
    paragraphs=[
        ('Purpose', 'Locate and quantify differences between our fitted catchment-wide constants and the downloaded\nGloFAS v5 parameter assignments. Similarity does not establish predictive skill or physical correctness.'),
        ('Different scales and spatial regions', 'Our model uses 300 m cells. GloFAS uses 0.05° cells and several calibration regions overlap our\ncatchment. Pixel statistics are weighted by overlap area. A spatial mean is not an equivalent fitted set.'),
        ('Different targets and configurations', 'Our calibration fits GRRR modelled discharge for 2006–2015. GloFAS v5 uses gauge observations\nand a different calibration procedure. Forcing, soil depths, channel geometry and model options differ.'),
        ('Parameter compensation and equifinality', 'Different combinations of parameters can reproduce similar discharge. A fitted parameter may\ncompensate for input or model errors. This comparison alone cannot identify the cause of a difference.'),
        ('Channel multiplier: limited comparability', 'Our CalChanMan1 range is 0.5–2; GloFAS v5 permits 0.5–5. Our MCT routing is off.\nGloFAS uses kinematic and diffusive routing; CalChanMan1 applies to kinematic routing.\nThe downloaded subset lacks the GloFAS base Manning, channel and MCT masks. We therefore\nshow the raw multiplier field, without claiming active-routing or effective-roughness equivalence.'),
        ('What should be checked next', 'Evaluate withheld discharge with the fitted parameters fixed. Examine seasonal and event errors,\nwater partitioning and plausible parameter interactions. The figures do not replace these checks.'),
    ]
    y=.86
    for title,body in paragraphs:
        fig.text(.07,y,title,fontsize=13,weight='bold',color=BLUE)
        fig.text(.07,y-.035,body,fontsize=11,va='top',linespacing=1.65)
        y-=.135 if title != 'Channel multiplier: limited comparability' else .17
    fig.text(.07,.055,'Sources: official ECMWF GloFAS v5 calibration methodology and hydrological-model documentation.\nLinks and source-file hashes are recorded in METHODS.md and provenance.json.',fontsize=10,color='#555555')
    return fig


# Write a self-contained report and provenance next to the comparison figures.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--region', type=Path, help='Regional directory with an exported calibration footprint')
    args = parser.parse_args()
    region = args.region.resolve() if args.region else REGION
    footprint_dir = region/'roi/calibration_footprint'
    command_args = '--region regions/' + region.name if args.region else ''
    run,manifest,geo,cells,best,bounds,trial,sources,options=load_comparison(footprint_dir)
    out = region/'reports/glofas'/run.name if args.region else OUT
    gauge = manifest['gauge'].removeprefix('hybas_')
    area = cells.area_m2.sum()/1e6
    out.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    summary,regional=make_tables(cells,best,bounds)
    summary.to_csv(out/'parameter_comparison.csv',index=False)
    regional.to_csv(out/'regional_parameter_comparison.csv',index=False)
    for key,_,_ in PARAMS:
        cells[f'{key}_ours']=float(best[key])
        cells[f'{key}_difference']=float(best[key])-cells[key]
    cells.drop(columns='geometry').to_csv(out/'native_pixel_values_and_weights.csv',index=False)
    cells.to_file(out/'comparison_native_pixels.gpkg',layer='clipped_glofas_pixels',driver='GPKG')
    cells_geo=cells.to_crs(4326)
    with PdfPages(out/'parameter_comparison.pdf') as pdf:
        fig=plot_overview(summary,trial,float(best['Kling Gupta Efficiency']), gauge, area)
        fig.savefig(out/'parameter_overview.png',dpi=160);pdf.savefig(fig);plt.close(fig)
        for row,(_,title,_) in zip(summary.to_dict('records'),PARAMS):
            fig=plot_maps(geo,cells_geo,row,title)
            fig.savefig(out/f"{row['parameter']}_comparison.png",dpi=160)
            pdf.savefig(fig);plt.close(fig)
        fig=plot_regions(regional,summary)
        fig.savefig(out/'regional_parameter_comparison.png',dpi=160);pdf.savefig(fig);plt.close(fig)
        fig=plot_limitations()
        pdf.savefig(fig);plt.close(fig)
    provenance=dict(created_at=datetime.now(timezone.utc).isoformat(),source_run=str(run),trial=trial,
        selection='Maximum full-precision calibration-period KGE; agrees with LisCal combined-ranked selection',
        calibration_kge=float(best['Kling Gupta Efficiency']),dates=manifest['dates'],
        area_km2=float(cells.area_m2.sum()/1e6),native_cells=len(cells),
        method=f'Intersect native 0.05 degree pixel polygons projected to {cells.crs} with exact model-cell catchment. No parameter resampling. Weighted empirical inverse-CDF quantiles.',
        sources={str(p):sha256(p) for p in sources},documentation=[METHOD_SOURCE,MODEL_SOURCE],
        documented_glofas_channel_multiplier_bounds=[.5,5],our_routing_options=options,
        channel_comparison='Raw CalChanMan1 only. GloFAS base roughness, channel mask and MCT routing mask are not downloaded. Active-routing applicability and effective roughness are not established.',
        uncertainty='Spatial distributions are not confidence intervals. No claim of predictive skill or parameter correctness.')
    (out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    lines=['# Our calibration compared with GloFAS v5','',
        f'Experiment: `{run.name}`. Selected trial: `{trial}`; calibration KGE: {best["Kling Gupta Efficiency"]:.8f}.',
        '', '[Open the complete ten-page PDF](parameter_comparison.pdf), including methods and limitations.', '',
        '- [Overview chart](parameter_overview.png)',
        '- [Regional comparison](regional_parameter_comparison.png)',
        '- [Numerical comparison](parameter_comparison.csv)',
        '- [Region-by-parameter values](regional_parameter_comparison.csv)',
        '- [Clipped native pixels for GIS](comparison_native_pixels.gpkg)',
        '- [Source hashes and methods](provenance.json)', '',
        '## How to read the figures','',
        'The overview uses a separate raw-unit axis per parameter. Teal bands describe the area-weighted spatial distribution of GloFAS values, not statistical uncertainty. The dot is our one fitted catchment-wide value. Grey shading shows our allowed calibration range. Hatching extends the channel-multiplier range to the GloFAS v5 upper bound of 5.', '',
        'Each map row shows our uniform assignment, the original GloFAS pixels clipped to our catchment, and ours minus GloFAS. Left and middle share a value scale. Differences have a symmetric scale centred on zero. These are comparison graphics constructed after calibration, not parameter maps written by LisCal.', '',
        f'Weights are pixel/catchment intersections in {cells.crs}. Quantiles use the inverse weighted empirical CDF. Regional tables retain all overlapping IDs; medians and ranges describe only each overlap. A spatial average is not an equivalent calibrated parameter vector.', '',
        '## Interpretation and limitations','',
        'The comparison table reports the local minimum, median, maximum and fitted value for each parameter.', '',
        'Our 300 m setup fits GRRR modelled discharge. GloFAS uses a 0.05 degree setup, different input data and a calibration procedure based on gauge observations. Soil, channel geometry, forcing, model options and parameter interactions differ. Different parameter sets can reproduce similar discharge. Similarity is descriptive and does not establish physical correctness or predictive skill.', '',
        '### Channel roughness requires a separate interpretation','',
        'Our CalChanMan1 bounds are 0.5–2; GloFAS v5 allows 0.5–5. Our MCTRouting option is off. GloFAS uses both kinematic and diffusive routing, with different multipliers. The downloaded CalChanMan1 field does not establish where it is active. The GloFAS base roughness, channel and MCT masks are not in the downloaded subset, so this report does not compare effective Manning roughness or claim routing-equivalent values. Those require additional inputs and channel-network matching.', '',
        f'[Official GloFAS parameter definitions and bounds]({METHOD_SOURCE}); [model configuration]({MODEL_SOURCE}). Documentation checked 2026-11-10.', '',
        '## Parameter maps','']
    lines += [f'- [{key}]({key}_comparison.png)' for key,_,_ in PARAMS]
    lines += ['', '## Reproduce','', 'Run `python reports/comparisons/glofas/scripts/compare_calibrated_parameters.py '+command_args+'` in the project plotting environment. Requires numpy, pandas, geopandas, shapely, pyproj, netCDF4 and matplotlib. Reads the completed run and verified downloads; writes only to this comparison directory.', '']
    (out/'METHODS.md').write_text('\n'.join(lines))
    print(f'Created comparison: {out}')
    print(f'{len(cells)} native pixels; {cells.area_m2.sum()/1e6:.2f} km²; trial {trial}')


if __name__=='__main__':
    main()
