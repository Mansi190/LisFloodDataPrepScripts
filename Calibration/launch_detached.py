#!/usr/bin/env python3
"""Allocate a new calibration workspace and start its runner in a POSIX session."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from run_workspace import CAL, create_run, resolve_run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hybas-id')
    parser.add_argument('--prepared-dir')
    parser.add_argument('--run-dir', help='Start an already allocated prepared workspace once')
    args = parser.parse_args()
    python = os.environ.get('LISFLOOD_PYTHON', sys.executable)
    liscal = Path(os.environ.get('LISCAL', CAL.parent.parent/'lisflood-calibration')).resolve()
    for name in ('CAL_6_CALIBRATION.py', 'CAL_7_LONGTERM_RUN.py'):
        if not (liscal/'bin'/name).is_file():
            parser.error(f'Missing LisCal script: {liscal}/bin/{name}')
    subprocess.run([python, '-c', 'pass'], check=True)
    if int(os.environ.get('NCPUS', '6')) < 1:
        parser.error('NCPUS must be positive')
    run = resolve_run(args.run_dir) if args.run_dir else create_run(
        args.hybas_id, source=args.prepared_dir, python=python)
    if (run/'.started').exists():
        parser.error('This workspace has already been started; allocate a new run')
    with (run/'logs/launcher.log').open('a') as output:
        child = subprocess.Popen([python, '-u', str(CAL/'run_calibration.py'),
                                  '--run-dir', str(run)], stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=subprocess.STDOUT,
                                 start_new_session=True)
    print(f'Calibration workspace: {run}\nLauncher PID: {child.pid}\nLog: {run}/logs/full_calibration.log')


if __name__ == '__main__':
    main()
