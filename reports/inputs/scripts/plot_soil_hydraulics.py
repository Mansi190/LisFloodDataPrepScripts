"""Render current soil hydraulic GeoTIFFs without modifying model inputs."""
from pathlib import Path
import os
import sys
import json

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

OUT = Path(cfg.DIR_PLOTS) / 'soil_hydraulics'
PROPERTIES = [
    ('thetas', 'Saturated water content', 'm³/m³'),
    ('thetar', 'Residual water content', 'm³/m³'),
    ('lambda', 'Pore-size distribution parameter (λ)', 'dimensionless'),
    ('alpha', 'van Genuchten α', 'cm⁻¹'),
    ('ksat', 'Saturated hydraulic conductivity', 'mm/day'),
]
LAYERS = [('1_forest', 'Layer 1 · forest'), ('1_other', 'Layer 1 · other'),
          ('2_forest', 'Layer 2 · forest'), ('2_other', 'Layer 2 · other'),
          ('3', 'Layer 3 · shared')]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with rasterio.open(Path(cfg.AREA_TIF)) as src:
        active = src.read(1, masked=True).filled(0) > 0
        grid = (src.shape, src.transform, src.crs)
        extent = [src.bounds.left/1000, src.bounds.right/1000,
                  src.bounds.bottom/1000, src.bounds.top/1000]
    cmap = plt.get_cmap('viridis').copy()
    cmap.set_bad('white')
    overview, axes = plt.subplots(5, 5, figsize=(17, 22))
    overview.subplots_adjust(left=.09, right=.88, bottom=.065, top=.93,
                             wspace=.08, hspace=.26)
    overview.suptitle('Current soil hydraulic properties', fontsize=25, weight='bold', y=.975)
    overview.text(.5, .951, 'SoilGrids predictors · JRC / Tóth equations · 300 m model grid',
                  ha='center', fontsize=13)
    stats = {}
    for row, (key, title, units) in enumerate(PROPERTIES):
        arrays = []
        for suffix, label in LAYERS:
            name = key + suffix
            with rasterio.open(Path(cfg.DIR_SOILHYD) / (name+'.tif')) as src:
                assert (src.shape, src.transform, src.crs) == grid, name
                data = src.read(1, masked=True).astype(float).filled(np.nan)
            assert np.isfinite(data[active]).all(), name
            arrays.append(np.ma.masked_where(~active, data))
            stats[name] = dict(min=float(data[active].min()), max=float(data[active].max()),
                               mean=float(data[active].mean()), units=units)
        lo = min(a.min() for a in arrays)
        hi = max(a.max() for a in arrays)
        norm = Normalize(lo if lo != hi else 0, hi if lo != hi else max(hi*2, .01))
        single, sax = plt.subplots(1, 5, figsize=(16, 6))
        single.subplots_adjust(left=.03, right=.97, bottom=.26, top=.8, wspace=.12)
        single.suptitle(title, fontsize=23, weight='bold', y=.96)
        single.text(.5, .89, f'Current soil hydraulic maps · {units} · common colour scale across layers',
                    ha='center', fontsize=12)
        for col, ((suffix, label), data) in enumerate(zip(LAYERS, arrays)):
            for ax in (axes[row, col], sax[col]):
                im = ax.imshow(data, origin='upper', extent=extent, cmap=cmap,
                               norm=norm, interpolation='nearest')
                ax.set_xticks([])
                ax.set_yticks([])
                for spine in ax.spines.values():
                    spine.set_visible(False)
            if row == 0:
                axes[row, col].set_title(label, fontsize=12, pad=14)
            sax[col].set_title(label, fontsize=12)
        axes[row, 0].set_ylabel(f'{title}\n({units})', fontsize=12, labelpad=15)
        pos = axes[row, -1].get_position()
        cb = overview.colorbar(axes[row, -1].images[0], cax=overview.add_axes([.90, pos.y0+.015, .012, pos.height-.03]))
        cb.ax.tick_params(labelsize=10)
        if lo == hi:
            cb.set_ticks([lo])
            cb.set_label('Uniform value', fontsize=10)
        cb = single.colorbar(im, cax=single.add_axes([.30, .16, .40, .025]), orientation='horizontal')
        cb.set_label(units)
        if lo == hi:
            cb.set_ticks([lo])
        single.text(.5, .045, 'All active basin cells · north up\n'
                    'Source: regional soil hydraulic maps · JRC / Tóth et al. (2015)',
                    ha='center', fontsize=10, linespacing=1.5)
        single.savefig(OUT / f'{key}_maps.png', dpi=200, facecolor='white')
        plt.close(single)
    overview.text(.5, .025, 'Common linear colour scale within each property row; scales differ between properties.\n'
                  'All active basin cells · north up · Layer 3 is shared between forest and other cover.\n'
                  'Source: regional soil hydraulic maps · JRC / Tóth et al. (2015)',
                  ha='center', fontsize=11, linespacing=1.6)
    overview.savefig(OUT / 'soil_hydraulic_properties.png', dpi=200, facecolor='white')
    plt.close(overview)
    (OUT / 'map_statistics.json').write_text(json.dumps(stats, indent=2)+'\n')
    print(OUT / 'soil_hydraulic_properties.png')


if __name__ == '__main__':
    main()
