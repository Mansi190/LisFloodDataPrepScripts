"""Detach a verified v5 workflow: full water-balance preflight, then calibration."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

from run_fresh_single_gauge import check_inputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--workers', type=int, default=1)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')
    run = args.run.resolve()
    manifest = json.loads((run/'manifest.json').read_text())
    assert manifest.get('cold_start') is True
    check_inputs(run, manifest)
    import lisflood
    assert lisflood.__version__ == manifest['lisflood_version']
    verification = json.loads((run/'coldstart_check/verification.json').read_text())
    assert verification['passed'] and verification['cold_start']
    assert not (run/'.workflow_started').exists(), 'Workflow already started'
    with (run/'.launch_claimed').open('x'):
        pass
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    command = [sys.executable, '-B', '-u', str(Path(__file__).with_name('run_fresh_single_gauge.py').resolve()),
               str(run), 'start', '--workers', str(args.workers)]
    log = run/'logs/workflow.log'
    with log.open('x') as stream:
        child = subprocess.Popen(command, cwd=Path(__file__).resolve().parents[2], env=env,
                                 stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                 start_new_session=True)
    result = dict(pid=child.pid, run=str(run), log=str(log), command=command,
                  launched_at=datetime.now(timezone.utc).isoformat())
    (run/'launch.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
