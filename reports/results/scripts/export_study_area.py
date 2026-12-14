"""Export the dashboard's study-area maps from the archived model grids."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[3]
EXPERIMENTS = ROOT / 'regions/lev6_4061001260_single/calibration/experiments'
OUT = ROOT / 'regions/lev6_4061001260_single/reports/calibration_dashboard/dist/geography'
COLORS = ['#a2d5cb', '#e8bf7b', '#afbadd', '#dbadb9', '#afc88a']


def read_grid(path):
    with rasterio.open(path) as source:
        return source.read(1, masked=True).filled(0), source.transform


def export_map(name, run, regions_path, outlets_path, area_path, *, context=False):
    regions, transform = read_grid(regions_path)
    outlets, outlet_transform = read_grid(outlets_path)
    area, area_transform = read_grid(area_path)
    if regions.shape != outlets.shape or regions.shape != area.shape or transform != outlet_transform or transform != area_transform:
        raise ValueError(f'Grids do not align for {name}')

    height, width = regions.shape
    west, north = transform * (0, 0)
    east, south = transform * (width, height)
    extent = tuple(value / 1000 for value in (west, east, south, north))
    land = np.where(regions > 0, regions, np.where(context & (area > 0), 6, 0))
    fig, ax = plt.subplots(figsize=(5.8, 7.1), layout='constrained')
    ax.imshow(land, extent=extent, interpolation='nearest', vmin=0, vmax=6,
              cmap=ListedColormap(['white', *COLORS, '#e9ede9']))
    rivers = np.ma.masked_where((regions <= 0) | (area < 50_000_000), area)
    ax.imshow(rivers, extent=extent, interpolation='nearest', cmap=ListedColormap(['#36738a']))

    gauges = []
    with (run / 'stations_data.csv').open() as source:
        stations = csv.DictReader(source)
        for station in stations:
            number = int(station['ObsID'])
            row, col = np.argwhere(outlets == number).squeeze()
            x, y = transform * (col + 0.5, row + 0.5)
            ax.scatter(x / 1000, y / 1000, s=260, c='#173c3a', edgecolors='white', linewidths=1.5)
            ax.text(x / 1000, y / 1000, str(number), color='white',
                    ha='center', va='center', fontweight='bold', zorder=3)
            local_area = np.count_nonzero(regions == number) * abs(transform.a * transform.e) / 1e6
            gauges.append(dict(number=number, gauge=station['GaugeID'].removeprefix('hybas_'),
                               area=float(station['DrainingArea.km2.LDD']), localArea=local_area,
                               color=COLORS[number - 1]))
    ax.set(xlabel='Easting (km)', ylabel='Northing (km)')
    fig.savefig(OUT / f'{name}.png', dpi=160)
    plt.close(fig)
    return gauges


def main():
    OUT.mkdir(exist_ok=True)
    nested = EXPERIMENTS / 'five_gauges_liscal_20261201'
    single = EXPERIMENTS / 'calibration_4120998630_20261123_runtime2'
    maps = single / 'catchments/1/maps'
    data = {
        'nested': export_map('nested', nested, nested / 'interstation_regions.map',
                             nested / 'gauges.map', nested / 'model_compatibility_inputs/upArea.nc', context=True),
        'single': export_map('single', single, maps / 'masksmall.map',
                             maps / 'outletsmall.map', maps / 'upArea.nc'),
    }
    (OUT / 'gauges.js').write_text('window.STUDY_AREA_GAUGES = ' + json.dumps(data, indent=2) + ';\n')


if __name__ == '__main__':
    main()
