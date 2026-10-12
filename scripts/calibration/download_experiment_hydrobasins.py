"""Cache HydroATLAS geometry and NEXT_DOWN metadata for a calibration experiment."""
import argparse
import json
from pathlib import Path

import ee
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment-dir', type=Path,
                        default=ROOT / 'Calibration/experiments/noncwc_all_4061001260')
    parser.add_argument('--project', default='gssha-480613')
    args = parser.parse_args()
    out = args.experiment_dir.resolve()
    gauges = pd.read_csv(out / 'gauge_metadata.csv')
    ee.Initialize(project=args.project)
    ee.data.setDeadline(60000)
    basins = ee.FeatureCollection('WWF/HydroATLAS/v1/Basins/level12')
    fields = ['HYBAS_ID', 'NEXT_DOWN', 'MAIN_BAS', 'UP_AREA', 'SUB_AREA']
    network_file = out / 'hydrobasins_network.json'
    if not network_file.exists():
        main_basins = [int(v) for v in gauges.MAIN_BAS.unique()]
        network = basins.filter(ee.Filter.inList('MAIN_BAS', main_basins))
        metadata = network.map(lambda f: ee.Feature(None, f.toDictionary(fields))).getInfo()
        network_file.write_text(json.dumps(metadata) + '\n')
    boundary_file = out / 'gauge_basin_boundaries.geojson'
    if not boundary_file.exists():
        selected = basins.filter(ee.Filter.inList('HYBAS_ID', [int(v) for v in gauges.HYBAS_ID]))
        boundaries = selected.select(fields).getInfo()
        boundary_file.write_text(json.dumps(boundaries) + '\n')
    print(f'Cached network metadata and selected basin boundaries in {out}')


if __name__ == '__main__':
    main()
