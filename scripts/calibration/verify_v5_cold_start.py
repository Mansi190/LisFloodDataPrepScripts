"""Run a short, isolated v5 cold-start compatibility check, not a skill test."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    run = args.run.resolve()
    case = run/'coldstart_check'
    case.mkdir(exist_ok=False)
    for folder in ('settings', 'out/prerun', 'out/run', 'logs'):
        (case/folder).mkdir(parents=True)
    (case/'maps').symlink_to(run/'catchments/1/maps', target_is_directory=True)
    for stage in ('prerun', 'run'):
        tree = ET.parse(run/'preflight/settings'/f'{stage}.xml')
        for e in tree.iter('textvar'):
            value = e.get('value', '')
            e.set('value', value.replace(str(run/'preflight'), str(case)))
            if e.get('name') == 'StepEnd':
                e.set('value', '30/01/2003 00:00')
            if e.get('name') == 'NumDaysSpinUp' and not value.startswith('$('):
                e.set('value', '0')
        tree.write(case/'settings'/f'{stage}.xml', encoding='utf-8', xml_declaration=True)
    driver = Path(__file__).with_name('run_channel_diagnostic.py')
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    for stage in ('prerun', 'run'):
        with (case/'logs'/f'{stage}.log').open('x') as log:
            print(f'Checking {stage}: {case}', flush=True)
            subprocess.run([sys.executable, '-B', str(driver), str(case), stage],
                           env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        if stage == 'prerun':
            import netCDF4
            import numpy as np
            for cover in ('other', 'forest', 'irrigation'):
                with netCDF4.Dataset(case/f'out/prerun/seep_average_{cover}.nc') as ds:
                    values = next(v for v in ds.variables.values() if v.ndim >= 2)[:].compressed()
                    assert values.size and np.isfinite(values).all() and (values >= 0).all(), cover
    text = (case/'logs/run.log').read_text()
    assert 'soil moisture end state for bottom layer OR average fluxes not provided/erroneous' not in text
    from run_fresh_single_gauge import budget_report
    result = budget_report(case, '2003-01-01', '2003-01-30')
    assert result['passed'], result
    result.update(cold_start=True, seepage_maps_validated=3,
                  scope='30-day software check only; no initialization-equilibrium or calibration-skill claim')
    (case/'verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
