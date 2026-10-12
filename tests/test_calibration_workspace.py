"""Verify shared inputs and run isolation without executing LISFLOOD."""
import configparser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'Calibration'))
from run_workspace import create_run
from run_calibration import execute


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        (self.base/'settings_calibration.txt').write_text('[Stations]\n[Path]\n[Templates]\n[DEAP]\n')
        (self.base/'CatchmentsToProcess.txt').write_text('2\n1\n')
        for name in ('stations_data.csv', 'stations_links.csv', 'observed_discharges.csv', 'param_ranges.csv'):
            (self.base/name).write_text('prepared input\n')
        (self.base/'templates').mkdir()
        (self.base/'templates/settings_lisflood.xml').write_text('<settings/>')
        for sid in ('1', '2'):
            root = self.base/'catchments'/sid
            for folder in ('maps', 'station', 'inflow', 'out'):
                (root/folder).mkdir(parents=True)
            (root/'maps/masksmall.map').write_text('shared map')
            (root/'station/observations.csv').write_text('shared station records')
            (root/'inflow/inflow.map').write_text('shared inlet')
            (root/'inflow/inflow_cut.map').write_text('prepared cropped inlet')
            (root/'inflow/chanq.tss').write_text('old inflows')
            (root/'out/old.csv').write_text('old output')
            (root/'paramsHistory.csv').write_text('old checkpoint')

    def create(self):
        return create_run('4061001260', base=self.base)

    def test_inputs_are_linked_and_outputs_start_empty(self):
        run = self.create()
        station = run/'catchments/1'
        self.assertTrue((station/'maps').is_symlink())
        self.assertTrue((station/'station').is_symlink())
        self.assertEqual((station/'maps').resolve(), self.base/'catchments/1/maps')
        self.assertFalse((station/'inflow/inflow_cut.map').exists())
        self.assertFalse((station/'inflow/chanq.tss').exists())
        self.assertFalse((station/'paramsHistory.csv').exists())
        self.assertEqual(list((station/'out').iterdir()), [])
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read(run/'settings_calibration.txt')
        self.assertEqual(cfg['Stations']['observed_discharges'], str(self.base/'observed_discharges.csv'))
        self.assertEqual(cfg['Path']['subcatchment_path'], str(run/'catchments'))
        self.assertFalse((run/'observed_discharges.csv').exists())

    def test_concurrent_numbering_and_roi_validation(self):
        with ThreadPoolExecutor(2) as pool:
            created = list(pool.map(lambda _: self.create(), range(2)))
        self.assertEqual({p.name for p in created}, {'calibration_4061001260_1', 'calibration_4061001260_2'})
        (self.base/'preparation_manifest.json').write_text('{"hybas_id":"123"}')
        with self.assertRaisesRegex(ValueError, 'different HYBAS'):
            self.create()

    def fake_liscal(self, fail=False):
        liscal = self.base/'liscal'
        (liscal/'bin').mkdir(parents=True)
        script = '''import os, pathlib, sys
run = pathlib.Path(os.environ['CALIBRATION_RUN_DIR'])
assert pathlib.Path.cwd() == run
for name in ('TMPDIR', 'MPLCONFIGDIR', 'NUMBA_CACHE_DIR', 'XDG_CACHE_HOME'):
    assert pathlib.Path(os.environ[name]).is_relative_to(run)
sid = sys.argv[2]
stage = pathlib.Path(__file__).stem
with (run/'sequence.txt').open('a') as f:
    f.write(stage + ':' + sid + '\\n')
(run/'catchments'/sid/'inflow/inflow_cut.map').write_text('runtime inlet')
(run/'catchments'/sid/'out/result.csv').write_text('runtime result')
print('stage output', flush=True)
'''
        for name in ('CAL_6_CALIBRATION.py', 'CAL_7_LONGTERM_RUN.py'):
            (liscal/'bin'/name).write_text(script + ('sys.exit(9)\n' if fail else ''))
        return liscal

    def test_stages_logs_and_shared_data_survive(self):
        run = self.create()
        execute(run, self.fake_liscal(), 2)
        self.assertEqual((run/'sequence.txt').read_text().splitlines(), [
            'CAL_6_CALIBRATION:2', 'CAL_7_LONGTERM_RUN:2',
            'CAL_6_CALIBRATION:1', 'CAL_7_LONGTERM_RUN:1'])
        self.assertEqual(json.loads((run/'run_manifest.json').read_text())['status'], 'completed')
        self.assertIn('ALL DONE', (run/'logs/full_calibration.log').read_text())
        self.assertEqual((self.base/'catchments/1/inflow/inflow_cut.map').read_text(), 'prepared cropped inlet')
        self.assertEqual((self.base/'catchments/1/out/old.csv').read_text(), 'old output')
        self.assertFalse((run/'logs/calibration.pid').exists())
        second = self.create()
        self.assertEqual(list((second/'catchments/1/out').iterdir()), [])

    def test_failure_stops_downstream_stations(self):
        run = self.create()
        with self.assertRaises(subprocess.CalledProcessError):
            execute(run, self.fake_liscal(fail=True), 2)
        manifest = json.loads((run/'run_manifest.json').read_text())
        self.assertEqual(manifest['status'], 'failed')
        self.assertEqual(manifest['exit_code'], 9)
        self.assertEqual(len((run/'sequence.txt').read_text().splitlines()), 1)
        self.assertIn('stage output', (run/'logs/full_calibration.log').read_text())


if __name__ == '__main__':
    unittest.main()
