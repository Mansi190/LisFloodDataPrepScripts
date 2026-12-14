"""Compare the former 3400 mm total with current cover-weighted soil depth."""
from pathlib import Path
import os
import sys
os.environ.setdefault('MPLCONFIGDIR', '/tmp/lisflood-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
import numpy as np
import rasterio
import json

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/pipeline"))
import pipeline_config as cfg

MAPS = Path(cfg.DIR_MAPS)
OUT = Path(cfg.DIR_PLOTS) / 'soil_depth'
OUT.mkdir(parents=True, exist_ok=True)

def read(path):
    with rasterio.open(path) as src:
        return src.read(1, masked=True).astype(float).filled(np.nan)

with rasterio.open(MAPS/'area.tif') as src:
    domain = src.read(1, masked=True).filled(0) > 0
    bounds = src.bounds
forest = read(MAPS/'fraction/fracforest.tif')
other = read(MAPS/'fraction/fracother.tif')
forest_depth = sum(read(MAPS/f'table2map/soildep{i}_forest.tif') for i in (1,2,3))
other_depth = sum(read(MAPS/f'table2map/soildep{i}_other.tif') for i in (1,2,3))
soil_fraction = forest + other
active = domain & np.isfinite(soil_fraction) & (soil_fraction > 0)
new = np.full(domain.shape, np.nan)
np.divide(forest*forest_depth + other*other_depth, soil_fraction, out=new, where=active)
old = np.where(active, 3400., np.nan)
new[~active] = np.nan
v = new[active]
provenance = json.loads((MAPS/'table2map/soil_depth_provenance.json').read_text())
stats = dict(previous_total_mm=3400, cells=int(active.sum()),
             new_mean_mm=float(v.mean()), new_median_mm=float(np.median(v)),
             new_min_mm=float(v.min()), new_max_mm=float(v.max()),
             deeper_percent=float(100*np.mean(v>3400)),
             shallower_percent=float(100*np.mean(v<3400)),
             definition='(fracforest * sum(forest layers) + fracother * sum(other layers)) / (fracforest + fracother)',
             source='Current generated soildep1/2/3 maps; third layer has documented 50 mm minimum.',
             third_layer_policy=provenance['third_layer_policy'],
             correction_reason=provenance['correction_reason'],
             correction_reference=provenance['correction_reference'])
(OUT/'total_depth_comparison_stats.json').write_text(json.dumps(stats, indent=2)+'\n')
levels = [0, 1000, 2000, 3400, 5000, 7500, 10000, 15000, 25000, 46000]
cmap = ListedColormap(plt.get_cmap('viridis')(np.linspace(.05,.95,len(levels)-1)))
cmap.set_bad('#f2f4f5')
norm = BoundaryNorm(levels, cmap.N)
extent = [bounds.left/1000,bounds.right/1000,bounds.bottom/1000,bounds.top/1000]
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11})
fig, axes = plt.subplots(1,2,figsize=(13,10),sharex=True,sharey=True)
fig.patch.set_facecolor('white')
fig.suptitle('How much has total soil depth changed?',fontsize=23,fontweight='bold',y=.965)
fig.text(.5,.922,'Same basin • 300 m cells • shared depth classes in millimetres',ha='center',color='#4b5563',fontsize=12)
for ax, arr, title, subtitle in zip(axes,[old,new],
        ['Previous logic','New logic · layer 3 ≥ 50 mm'],
        ['600 + 1,400 + 1,400 = 3,400 mm everywhere',
         'Sum of three layers, averaged over forest + other cover']):
    im=ax.imshow(np.ma.masked_invalid(arr),extent=extent,origin='upper',cmap=cmap,norm=norm,interpolation='nearest')
    ax.contour(domain.astype(float),levels=[.5],extent=extent,origin='upper',colors='#374151',linewidths=.45)
    ax.set_title(title,fontsize=18,fontweight='bold',pad=30)
    ax.text(.5,1.015,subtitle,transform=ax.transAxes,ha='center',fontsize=10,color='#4b5563')
    ax.set_xlabel('UTM easting (km)')
    ax.tick_params(labelsize=9)
    for spine in ax.spines.values(): spine.set_color('#cbd5e1')
axes[0].set_ylabel('UTM northing (km)')
fig.subplots_adjust(left=.08,right=.94,bottom=.28,top=.85,wspace=.16)
cax=fig.add_axes([.18,.20,.64,.025])
cb=fig.colorbar(im,cax=cax,orientation='horizontal',ticks=levels,spacing='uniform')
cb.ax.set_xticklabels([f'{x:,}' for x in levels],fontsize=9)
cb.set_label('Total soil depth (mm) — discrete classes, shared by both maps',fontsize=10)
fig.text(.5,.133,f'New mean: {v.mean():,.0f} mm   |   Median: {np.median(v):,.0f} mm   |   Range: {v.min():,.0f}–{v.max():,.0f} mm',ha='center',fontsize=13,fontweight='bold')
fig.text(.5,.103,f'{stats["deeper_percent"]:.1f}% of compared cells are deeper than 3,400 mm; {stats["shallower_percent"]:.1f}% are shallower.',ha='center',fontsize=11)
fig.text(.5,.035,'New total = (forest fraction × forest total + other fraction × other total) / (forest fraction + other fraction).\nGrey: outside basin or no soil cover. Cell statistics use the same soil-covered cells in both panels.\nLayer 3 is at least 50 mm, following LISFLOOD’s documented indicative minimum (JRC input-map guidance).',ha='center',fontsize=9,color='#4b5563',linespacing=1.5)
fig.savefig(OUT/'total_soil_depth_comparison.png',dpi=200,facecolor='white')
fig.savefig(OUT/'total_soil_depth_comparison.pdf',facecolor='white')
print(json.dumps(stats,indent=2))
print(OUT/'total_soil_depth_comparison.png')
