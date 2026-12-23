"""Run the prepared preflight, fresh calibration, or selected-parameter validation.

The optimizer is gated by a completed full-period default-parameter budget check.
No installed LISFLOOD or LisCal source files are changed.
"""
import argparse
import configparser
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from importlib.metadata import version
from liscal_v2 import installed_script

ROOT = Path(__file__).resolve().parents[2]


def write_status(run, **values):
    path = run/'workflow_status.json'
    status = json.loads(path.read_text()) if path.exists() else {}
    status.update(values, updated_at=datetime.now(timezone.utc).isoformat())
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(status, indent=2)+'\n')
    temporary.replace(path)


def check_inputs(run, manifest):
    if manifest.get('liscal_version') != '2.0.0' or version('lisflood-model') != manifest['lisflood_version']:
        raise ValueError('Use the calibration environment and a run prepared with LisCal 2.0.0')
    launcher = installed_script('CAL_6_CALIBRATION.py')
    if hashlib.sha256(launcher.read_bytes()).hexdigest() != manifest['liscal_launcher_sha256']:
        raise ValueError('Installed CAL_6 changed since preparation')
    for relative, expected in manifest['input_sha256'].items():
        path = run/relative
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != expected:
            raise ValueError(f'Prepared input changed; review and regenerate preflight: {relative}')
    assert manifest['previous_calibration_values_used'] is False
    assert (run/'CatchmentsToProcess.txt').read_text().split() == ['1']
    return launcher


def verify_preparation(run, manifest):
    """Check the installed readers, with no model initialization or optimization."""
    from types import SimpleNamespace
    import pandas as pd
    from liscal import config, objective, subcatchment
    from lisflood.global_modules.checkers import ModulesInputs
    from lisflood.global_modules.settings import LisSettings

    cfg = config.ConfigCalibration(str(run/'settings_calibration.txt'))
    sub = subcatchment.SubCatchment(cfg, 1, create_links=False)
    obj = objective.create_objective(cfg, sub)
    dates = pd.to_datetime(obj.observed_streamflow.index, format='%d/%m/%Y %H:%M')
    if not dates.equals(pd.date_range('2003-01-01', '2015-12-31')):
        raise ValueError('Expected complete training discharge through December 2015 only')
    if cfg.deap_param.objectives_list != ['KGE'] or sub.inflowflag != '0':
        raise ValueError('Expected KGE and a single catchment without upstream inflows')
    for key, expected in manifest['station_statistics'].items():
        if float(sub.data[key]) != expected:
            raise ValueError(f'Station statistic differs from manifest: {key}')
    prerun = LisSettings(str(run/'preflight/settings/prerun.xml'))
    ModulesInputs.check(prerun)
    if not prerun.options['InitLisflood'] or prerun.options['ColdStart']:
        raise ValueError('Unexpected prerun initialization')
    for path, end in [
        (run/'preflight/settings/run.xml', '31/12/2020 00:00'),
        (run/'catchments/1/settings/settings_lisfloodRunDEFAULT_PREVIEW.xml', '31/12/2015 00:00'),
    ]:
        settings = LisSettings(str(path))
        if (settings.binding['StepEnd'] != end or settings.options['InitLisflood']
                or settings.options['ColdStart'] != manifest['cold_start']):
            raise ValueError(f'Unexpected dates or initialization in {path}')
        for key in ('DisTS', 'actETPBUDYKOUpsTS'):
            if key not in settings.report_timeseries or not settings.binding.get(key):
                raise ValueError(f'Missing {key} in {path}')
    # This profile has no active lake or reservoir parameter maps. LisCal
    # only needs the parsed settings and station file to filter its parameters.
    cfg.filter_param_ranges_after_init(SimpleNamespace(lissettings=settings, subcatch=sub),
                                       cfg.deap_param.split_lake_params)
    if list(cfg.param_ranges.index) != list(manifest['diagnostic_parameters']):
        raise ValueError('LisCal filtered the intended calibration parameters')
    print(f"Verified {len(manifest['input_sha256'])} inputs, {len(dates)} reference days, "
          f"{len(cfg.param_ranges)} parameters. No simulation started.")


def budget_report(case, expected_start, expected_end):
    import numpy as np
    import pandas as pd
    state = json.loads((case/'run_status.json').read_text())
    assert state['status'] == 'completed' and state['lisflood_source_unchanged'], state['status']
    budget = pd.read_csv(case/'out/run/water_budget.csv', index_col='date', parse_dates=True)
    assert budget.index.equals(pd.date_range(expected_start, expected_end))
    assert np.isfinite(budget.values).all()
    initial = json.loads((case/'out/run/initial_budget.json').read_text())
    fractions = initial['effective_land_fraction_sum']
    assert max(abs(fractions['min']-1), abs(fractions['max']-1)) < 2e-7
    assert initial['channel_cells'] == initial['active_cells'] and initial['outlets'] == 1
    p = float(budget.precipitation_mm.sum())
    net = float(budget.residual_mm.sum())
    absolute = float(budget.residual_mm.abs().sum())
    peak = float(budget.residual_mm.abs().max())
    report = dict(days=len(budget), precipitation_mm=p, net_residual_mm=net,
                  net_residual_percent_precipitation=100*net/p,
                  absolute_daily_residual_mm=absolute, max_absolute_daily_residual_mm=peak,
                  mean_discharge_m3_s=float(budget.outlet_discharge_m3_s.mean()),
                  effective_fraction_sum=fractions,
                  criteria='Project screening thresholds: |net|/P < 0.001, sum(|daily residual|)/P < 0.001, max daily error < 0.1 mm.',
                  passed=bool(abs(net)/p < .001 and absolute/p < .001 and peak < .1))
    (case/'budget_report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def execute(command, cwd, env, log):
    print('Running:', ' '.join(map(str, command)), flush=True)
    print('Log:', log, flush=True)
    with log.open('x') as stream:
        with subprocess.Popen(list(map(str, command)), cwd=cwd, env=env, stdout=stream,
                              stderr=subprocess.STDOUT) as child:
            write_status(cwd, phase=log.stem, child_pid=child.pid, log=str(log))
            code = child.wait()
            if code:
                raise subprocess.CalledProcessError(code, command)
        write_status(cwd, child_pid=None)


def diagnostic(run, case, env, adopt_running=False):
    script = ROOT/'scripts/calibration/run_channel_diagnostic.py'
    for stage in ['prerun', 'run']:
        state = case/f'{stage}_status.json'
        if state.exists():
            saved = json.loads(state.read_text())
            if adopt_running and stage == 'run' and saved['status'] == 'running':
                write_status(run, phase='preflight_run', child_pid=saved['pid'],
                             log=str(run/'logs/preflight_run.log'))
                while saved['status'] == 'running':
                    os.kill(saved['pid'], 0)  # Fail if the adopted simulation disappears.
                    time.sleep(5)
                    saved = json.loads(state.read_text())
            if saved['status'] == 'completed' and saved['lisflood_source_unchanged']:
                continue
            raise RuntimeError(f'{case.name}/{stage} already attempted; inspect it before restarting')
        execute([sys.executable, '-u', script, case, stage], run, env, run/'logs'/f'{case.name}_{stage}.log')


def prepare_selected(run, manifest):
    import pandas as pd
    import shutil
    import xml.etree.ElementTree as ET
    from liscal import config
    from prepare_fresh_single_gauge import change_xml
    assert (run/'.calibration_completed').exists(), 'Finish the new calibration before validation'
    history = pd.read_csv(run/'catchments/1/paramsHistory.csv').iloc[3:]
    cfg = config.ConfigCalibration(str(run/'settings_calibration.txt'))
    selected = history.loc[history['Kling Gupta Efficiency'].idxmax()]
    parameters = selected.loc[cfg.param_ranges.index].values.astype(float)
    assert all(cfg.param_ranges.MinValue <= parameters) and all(parameters <= cfg.param_ranges.MaxValue)
    case = run/'selected_validation'
    case.mkdir(exist_ok=False)
    (case/'maps').symlink_to(run/'catchments/1/maps', target_is_directory=True)
    for stage in ['prerun', 'run']:
        (case/'out'/stage).mkdir(parents=True)
    template = ET.parse(run/'templates/settings_lisflood.xml')
    bindings = {}
    for name, value in zip(cfg.param_ranges.index, parameters):
        nodes = template.findall(f".//textvar[@value='%{name}']")
        if not nodes:
            raise ValueError(f'Missing calibration template binding for {name}')
        bindings.update({node.attrib['name']: value for node in nodes})
    (case/'settings').mkdir()
    for stage in ['prerun', 'run']:
        source = run/'preflight/settings'/f'{stage}.xml'
        target = case/'settings'/f'{stage}.xml'
        root = Path(ET.parse(source).find(".//textvar[@name='PathRoot']").get('value'))
        assert root.resolve() == run/'preflight'
        model_case = root.parent/case.name
        shutil.copyfile(source, target)
        change_xml(target, dict(bindings,
                                PathRoot=str(model_case), PathOut=str(model_case/'out'/stage),
                                PathInit=str(model_case/'out/prerun')))
    (case/'parameters.json').write_text(json.dumps(dict(zip(cfg.param_ranges.index, parameters)), indent=2)+'\n')
    (case/'selection.json').write_text(json.dumps(dict(trial=str(selected.randId),
        criterion='Maximum calibration-period KGE; full-precision values from this new run history.'), indent=2)+'\n')
    return case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('action', choices=['inputs', 'check', 'preflight', 'calibrate', 'validate', 'start'])
    parser.add_argument('--workers', type=int, help='Parallel calibration workers (one computation thread each)')
    parser.add_argument('--adopt-preflight-run', action='store_true',
                        help='Continue a running preflight after its previous controller has been stopped')
    args = parser.parse_args()
    # Keep the whole workflow awake, including preflight and optimizer children.
    # The assertion ends automatically when this controller exits.
    if sys.platform == 'darwin' and args.action not in ('inputs', 'check'):
        subprocess.Popen(['/usr/bin/caffeinate', '-is', '-w', str(os.getpid())],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    run = args.run.resolve()
    manifest = json.loads((run/'manifest.json').read_text())
    launcher = check_inputs(run, manifest)
    if args.action == 'inputs':
        verify_preparation(run, manifest)
        return
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(run/'settings_calibration.txt')
    workers = args.workers if args.workers is not None else cfg.getint('DEAP', 'numCPUs')
    if workers < 1:
        parser.error('--workers must be positive')
    if args.action in ['start', 'calibrate']:
        # Claim before changing metadata or starting any expensive subprocess.
        claim = run/'.workflow_started'
        if args.adopt_preflight_run:
            assert args.action == 'start' and claim.exists()
            assert not (run/'.calibration_started').exists(), 'Optimizer already started'
            previous = json.loads((run/'workflow_status.json').read_text())
            assert previous['phase'] == 'preflight_run'
            try:
                os.kill(previous['pid'], 0)
            except ProcessLookupError:
                pass
            else:
                raise RuntimeError('Previous workflow controller is still alive')
            claim = run/'.workflow_adopted'
        with claim.open('x'):
            pass
        if cfg.getint('DEAP', 'numCPUs') != workers:
            cfg.set('DEAP', 'numCPUs', str(workers))
            settings_path = run/'settings_calibration.txt'
            with settings_path.open('w') as stream:
                cfg.write(stream)
            manifest['input_sha256']['settings_calibration.txt'] = hashlib.sha256(settings_path.read_bytes()).hexdigest()
        manifest['calibration_workers'] = workers
        manifest['status'] = 'preflight_running' if args.action == 'start' else 'calibration_starting'
        (run/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    write_status(run, status='running', action=args.action, pid=os.getpid(), workers=workers,
                 started_at=datetime.now(timezone.utc).isoformat(), phase='checking_inputs')
    # macOS AF_UNIX socket paths are limited to roughly 104 bytes. Python's
    # multiprocessing manager places its socket under TMPDIR, so a deeply
    # nested experiment directory cannot serve as the process temporary root.
    temp_root = Path('/private/tmp') if sys.platform == 'darwin' else Path(tempfile.gettempdir())
    process_temp = temp_root/('lfcal-' + hashlib.sha256(str(run).encode()).hexdigest()[:12])
    process_temp.mkdir(mode=0o700, exist_ok=True)
    env = os.environ.copy()
    env.pop('PYTHONPATH', None)
    env.update(PYTHONDONTWRITEBYTECODE='1',
               MPLCONFIGDIR=str(run/'cache/matplotlib'), NUMBA_CACHE_DIR=str(run/'cache/numba'),
               EARTHKIT_DATA_CONFIG_FILE=str(run/'cache/config/earthkit-data.yaml'),
               XDG_CACHE_HOME=str(run/'cache/xdg'), TMPDIR=str(process_temp), TMP=str(process_temp), TEMP=str(process_temp),
               OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMBA_NUM_THREADS='1',
               VECLIB_MAXIMUM_THREADS='1', NUMEXPR_NUM_THREADS='1')
    env['PATH'] = str(Path(sys.executable).parent)+os.pathsep+env.get('PATH','')
    os.environ.update(env)
    preflight = run/'preflight'
    if args.action in ['preflight', 'start']:
        diagnostic(run, preflight, env, adopt_running=args.adopt_preflight_run)
    if args.action in ['check', 'preflight', 'calibrate', 'start']:
        if not (preflight/'run_status.json').exists():
            raise SystemExit('Full-period water-balance preflight is pending. Run the preflight action before calibration.')
        report = budget_report(preflight, '2003-01-01', '2020-12-31')
        print(json.dumps(report, indent=2))
        if not report['passed']:
            raise RuntimeError('Water-balance screening failed; calibration cannot start')
    if args.action in ['calibrate', 'start']:
        # LisCal forks after loading the forcing data. A threaded Dask pool
        # inherited from the parent can hang on the first NetCDF read.
        # Each trial reads synchronously, with parallelism across trials.
        env['DASK_SCHEDULER'] = 'synchronous'
        forbidden = ['paramsHistory.csv', 'pareto_front.csv', 'runs_log.csv']
        assert not any((run/'catchments/1'/name).exists() for name in forbidden), 'Existing optimizer history'
        assert not list((run/'catchments/1/out').iterdir()), 'Calibration output must be empty'
        with (run/'.calibration_started').open('x'):
            pass
        manifest['status'] = 'calibration_running'
        (run/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
        execute([sys.executable, '-u', launcher,
                 run/'settings_calibration.txt', '1', str(workers), '--seed', manifest['seed']], run, env, run/'logs/calibration.log')
        (run/'.calibration_completed').touch(exist_ok=False)
        manifest['status'] = 'calibration_completed_validation_pending'
        (run/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
        print('Calibration completed. Run the validate action to evaluate the selected set on withheld years.')
    if args.action == 'validate':
        case = prepare_selected(run, manifest)
        diagnostic(run, case, env)
        report = budget_report(case, '2003-01-01', '2020-12-31')
        import pandas as pd
        from liscal.hydro_stats import fKGE
        budget = pd.read_csv(case/'out/run/water_budget.csv', index_col='date', parse_dates=True)
        reference = pd.read_csv(run/'reference/grrr_full.csv', index_col=0, parse_dates=True).iloc[:, 0]
        for period in ['calibration', 'validation']:
            start, end = manifest['dates'][period]
            sim = budget.loc[start:end, 'outlet_discharge_m3_s']
            ref = reference.reindex(sim.index)
            report[period] = dict(days=len(sim), mean_sim_m3_s=float(sim.mean()), mean_reference_m3_s=float(ref.mean()),
                                  kge_components=list(map(float, fKGE(sim.values, ref.values))))
        (run/'summary/selected_results.json').write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps(report, indent=2))
    write_status(run, status='completed', phase=args.action+'_completed', child_pid=None)
    if args.action in ('start', 'calibrate', 'validate'):
        exporter = ROOT/'reports/results/scripts/export_dashboard.py'
        result = subprocess.run([sys.executable, str(exporter), str(run)], check=False)
        if result.returncode:
            print(f'Dashboard export failed. Retry with {sys.executable} {exporter} "{run}".', file=sys.stderr)


if __name__ == '__main__':
    try:
        main()
    except BaseException as exc:
        # Keep a detached workflow's failure visible after its terminal exits.
        if len(sys.argv) > 1:
            candidate = Path(sys.argv[1]).resolve()
            if (candidate/'workflow_status.json').exists():
                current = json.loads((candidate/'workflow_status.json').read_text())
                if current.get('pid') == os.getpid():
                    write_status(candidate, status='failed', error=repr(exc), child_pid=None)
        raise
