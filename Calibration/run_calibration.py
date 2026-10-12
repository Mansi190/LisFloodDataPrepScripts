"""Run CAL_6/7 in dependency order with all artifacts in an isolated workspace."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from run_workspace import CAL, create_run, now, resolve_run, update_manifest


def execute(run, liscal, ncpus):
    env = os.environ.copy()
    env.update(TMPDIR=str(run/'temp'), TMP=str(run/'temp'), TEMP=str(run/'temp'),
               MPLCONFIGDIR=str(run/'cache/matplotlib'), NUMBA_CACHE_DIR=str(run/'cache/numba'),
               XDG_CACHE_HOME=str(run/'cache/xdg'), PYTHONDONTWRITEBYTECODE='1',
               OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
               VECLIB_MAXIMUM_THREADS='1', NUMEXPR_NUM_THREADS='1',
               CALIBRATION_RUN_DIR=str(run))
    env['PATH'] = str(Path(sys.executable).parent)+os.pathsep+env.get('PATH', '')
    env['PYTHONPATH'] = str(liscal)+os.pathsep+env.get('PYTHONPATH', '')
    (run/'logs/calibration.pid').write_text(str(os.getpid())+'\n')
    update_manifest(run, status='running', started_at=now(), pid=os.getpid(), ncpus=ncpus)
    try:
        with (run/'logs/full_calibration.log').open('w', buffering=1) as full:
            def emit(line):
                full.write(line)
                print(line, end='', flush=True)
            for station in (run/'CatchmentsToProcess.txt').read_text().split():
                for stage, script in (('cal6', 'CAL_6_CALIBRATION.py'), ('cal7', 'CAL_7_LONGTERM_RUN.py')):
                    emit(f'=== START {now()} | {stage} station={station} ncpus={ncpus} ===\n')
                    command = [sys.executable, '-u', str(liscal/'bin'/script),
                               str(run/'settings_calibration.txt'), station]
                    if stage == 'cal6':
                        command.append(str(ncpus))
                    with (run/f'logs/{stage}_station_{station}.log').open('w', buffering=1) as log:
                        with subprocess.Popen(command, cwd=run, env=env, stdout=subprocess.PIPE,
                                              stderr=subprocess.STDOUT, text=True) as child:
                            for line in child.stdout:
                                log.write(line)
                                emit(line)
                            if child.wait():
                                raise subprocess.CalledProcessError(child.returncode, command)
            emit(f'=== ALL DONE {now()} ===\n')
        update_manifest(run, status='completed', finished_at=now(), exit_code=0)
    except BaseException as exc:
        update_manifest(run, status='failed', finished_at=now(), error=str(exc),
                        exit_code=getattr(exc, 'returncode', 1))
        raise
    finally:
        (run/'logs/calibration.pid').unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hybas-id')
    parser.add_argument('--prepared-dir')
    parser.add_argument('--run-dir', help='Start an already allocated prepared workspace once')
    args = parser.parse_args()
    liscal = Path(os.environ.get('LISCAL', CAL.parent.parent/'lisflood-calibration')).resolve()
    for name in ('CAL_6_CALIBRATION.py', 'CAL_7_LONGTERM_RUN.py'):
        if not (liscal/'bin'/name).is_file():
            parser.error(f'Missing LisCal script: {liscal}/bin/{name}')
    ncpus = int(os.environ.get('NCPUS', '6'))
    if ncpus < 1:
        parser.error('NCPUS must be positive')
    run = resolve_run(args.run_dir) if args.run_dir else create_run(args.hybas_id, source=args.prepared_dir)
    import json
    if json.loads((run/'run_manifest.json').read_text())['status'] != 'prepared':
        parser.error('Only an unstarted prepared workspace can be started')
    # An exclusive claim prevents accidental restart/overwrite of an existing run.
    with (run/'.started').open('x'):
        pass
    print(f'Calibration workspace: {run}', flush=True)
    execute(run, liscal, ncpus)


if __name__ == '__main__':
    main()
