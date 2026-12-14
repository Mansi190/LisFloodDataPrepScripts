"""Plot the six current soil-depth inputs without changing model files."""
from pathlib import Path
import json
import os
import sys

os.environ.setdefault('MPLCONFIGDIR', '/tmp/lisflood-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/pipeline"))
import pipeline_config as cfg

OUT = Path(cfg.DIR_PLOTS) / 'soil_depth'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with rasterio.open(Path(cfg.AREA_TIF)) as src:
        domain = src.read(1, masked=True).filled(0) > 0
        grid = (src.crs, src.transform, src.shape)
        extent = [src.bounds.left / 1000, src.bounds.right / 1000,
                  src.bounds.bottom / 1000, src.bounds.top / 1000]
    maps, stats = {}, {}
    for cover in ('forest', 'other'):
        for layer in (1, 2, 3):
            name = f'soildep{layer}_{cover}'
            path = Path(cfg.DIR_TABLE2MAP) / (name + '.tif')
            with rasterio.open(path) as src:
                assert (src.crs, src.transform, src.shape) == grid, name
                data = src.read(1, masked=True).astype('float64').filled(np.nan)
            assert np.isfinite(data[domain]).all(), name
            maps[cover, layer] = np.ma.masked_where(~domain, data)
            vals = data[domain]
            stats[name] = dict(source=os.path.relpath(path, ROOT), cells=int(vals.size),
                               min_mm=float(vals.min()), mean_mm=float(vals.mean()),
                               max_mm=float(vals.max()))

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11})
    fig, axes = plt.subplots(2, 3, figsize=(15, 11))
    fig.subplots_adjust(left=.075, right=.975, top=.86, bottom=.17,
                        wspace=.24, hspace=.27)
    fig.suptitle('Current LISFLOOD soil-depth inputs', fontsize=21, weight='bold', y=.97)
    fig.text(.5, .925, 'Forest (top) and other land cover (bottom) · depths in mm',
             ha='center', fontsize=12)
    cmap = plt.get_cmap('YlGnBu').copy()
    cmap.set_bad('#ffffff')
    for col, layer in enumerate((1, 2, 3)):
        low = min(stats[f'soildep{layer}_{c}']['min_mm'] for c in ('forest', 'other'))
        high = max(stats[f'soildep{layer}_{c}']['max_mm'] for c in ('forest', 'other'))
        # A constant field needs a nonzero plotting range; label its actual value.
        norm = Normalize(0 if low == high else low, 100 if low == high else high)
        for row, cover in enumerate(('forest', 'other')):
            ax = axes[row, col]
            im = ax.imshow(maps[cover, layer], extent=extent, origin='upper',
                           cmap=cmap, norm=norm, interpolation='nearest')
            ax.set_title(f'{cover.capitalize()} — layer {layer}', fontsize=13, weight='bold', pad=9)
            ax.set_facecolor('white')
            ax.spines[['top', 'right']].set_visible(False)
            ax.tick_params(labelsize=9)
            if col == 0:
                ax.set_ylabel('Northing (km)')
            if row == 1:
                ax.set_xlabel('Easting (km)')
            s = stats[f'soildep{layer}_{cover}']
            label = (f'Uniform {s["min_mm"]:,.0f} mm' if s['min_mm'] == s['max_mm']
                     else f'Min {s["min_mm"]:,.0f} · mean {s["mean_mm"]:,.0f} · max {s["max_mm"]:,.0f} mm')
            ax.text(.5, -.17 if row == 1 else -.10, label,
                    transform=ax.transAxes, ha='center', fontsize=9)
        pos = axes[1, col].get_position()
        cax = fig.add_axes([pos.x0, .093, pos.width, .014])
        cb = fig.colorbar(im, cax=cax, orientation='horizontal')
        cb.set_label(f'Layer {layer} depth (mm)', fontsize=10)
        cb.ax.tick_params(labelsize=9)
        if low == high:
            cb.set_ticks([0, 50, 100])
    fig.text(.5, .025,
             'Shared colour scale within each layer column; scales differ between layers. '
             'Layer 3 includes the approved 50 mm minimum.\n'
             'All active basin cells shown; forest/other fractions weight these depths within LISFLOOD.',
             ha='center', fontsize=10, color='#444444', linespacing=1.5)
    output = OUT / 'soil_depth_six_maps.png'
    fig.savefig(output, dpi=190, facecolor='white')
    fig.savefig(output.with_suffix('.pdf'), facecolor='white')
    plt.close(fig)
    (OUT / 'soil_depth_six_maps_stats.json').write_text(json.dumps(stats, indent=2) + '\n')
    print(output)
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
