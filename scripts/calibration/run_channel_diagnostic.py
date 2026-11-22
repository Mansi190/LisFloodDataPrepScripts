"""Run the unmodified LISFLOOD model with an observational water-budget recorder.

The subclass calls the original initial/dynamic methods unchanged, then reads
their variables. It never assigns a hydrological state, flux or model option.
"""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import time
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case_dir', type=Path)
    parser.add_argument('stage', choices=['prerun', 'run'])
    args = parser.parse_args()
    case = args.case_dir.resolve()
    cache = case/'cache'
    cache.mkdir(exist_ok=True)
    for key, folder in [('MPLCONFIGDIR', 'matplotlib'), ('NUMBA_CACHE_DIR', 'numba'),
                        ('XDG_CACHE_HOME', 'xdg'), ('XDG_CONFIG_HOME', 'config')]:
        os.environ[key] = str(cache/folder)
    os.environ['EARTHKIT_DATA_CONFIG_FILE'] = str(cache/'config/earthkit-data.yaml')
    for key in ['OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMBA_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
        os.environ[key] = '1'
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    import numpy as np
    import lisflood
    from lisflood.main import LisfloodModel
    from lisflood.global_modules.settings import LisSettings, CDFFlags
    from lisflood.global_modules.checkers import ModulesInputs, MeteoForcings
    from lisflood.global_modules.zusatz import DynamicFramework

    source = Path(lisflood.__file__).parent
    hashes = {str(p.relative_to(source)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*.py')}
    statefile = case/f'{args.stage}_status.json'
    status = dict(status='running', stage=args.stage, pid=os.getpid(),
                  started_at=datetime.now(timezone.utc).isoformat(), version=lisflood.__version__,
                  source_sha256=hashes)
    statefile.write_text(json.dumps(status, indent=2)+'\n')
    settings = LisSettings(str(case/'settings'/f'{args.stage}.xml'), ['-v'])
    CDFFlags(uuid.uuid4())
    ModulesInputs.check(settings)
    MeteoForcings.check(settings)
    started = time.monotonic()
    progress_path = case/f'{args.stage}_progress.json'
    recorder = None

    class ObservedModel(LisfloodModel):
        def initial(self):
            nonlocal recorder
            super().initial()
            if args.stage == 'run':
                self._audit_area = float(np.sum(self.PixelArea))
                self._audit_storage = self.audit_storage()
                recorder = (case/'out/run/water_budget.csv').open('w', buffering=1)
                self._audit_writer = csv.DictWriter(recorder, fieldnames=[
                    'date', 'step', 'precipitation_mm', 'actual_transpiration_mm',
                    'actual_soil_evaporation_mm', 'interception_evaporation_mm',
                    'groundwater_loss_mm', 'outlet_discharge_m3_s', 'outlet_runoff_mm',
                    'storage_mm', 'storage_change_mm', 'residual_mm', 'model_mb_error_mm',
                    'upper_groundwater_runoff_mm', 'lower_groundwater_runoff_mm',
                    'surface_runoff_mm', 'total_runoff_mm', 'groundwater_excluded_mm',
                    'channel_storage_mm', 'hillslope_storage_mm', 'lz_storage_mm'])
                self._audit_writer.writeheader()
                initial = dict(area_m2=self._audit_area, initial_storage_mm=self._audit_storage,
                               outlets=int(np.sum(self.AtLastPointC)), active_cells=len(self.PixelArea),
                               channel_cells=int(np.sum(self.IsChannel)),
                               enabled_modules={k: settings.options[k] for k in ['wateruse','openwaterevapo','inflow','TransLoss','simulateLakes','simulateReservoirs','SplitRouting']})
                fraction_sum = (np.asarray(self.SoilFraction).sum(axis=0)
                                + self.DirectRunoffFraction + self.WaterFraction)
                initial['effective_land_fraction_sum'] = dict(
                    min=float(np.min(fraction_sum)), max=float(np.max(fraction_sum)),
                    mean=float(np.mean(fraction_sum)))
                (case/'out/run/initial_budget.json').write_text(json.dumps(initial, indent=2)+'\n')
                assert not any(initial['enabled_modules'].values()), initial
                assert initial['outlets'] == 1, 'Budget assumes this single-outlet basin'

        def mean_depth(self, values):
            values = np.asarray(values)
            if not np.all(np.isfinite(values)):
                raise ValueError('Nonfinite hydrological flux/storage in diagnostic budget')
            return float(np.sum(values*self.PixelArea)/self._audit_area)

        def audit_storage(self):
            # Channel arrays can be undefined outside the original channel mask;
            # only channel cells hold channel water. Hillslope storage covers all cells.
            channel = np.where(self.IsChannel, self.waterbalance_module.storage_channel(settings.options), 0.)
            hill = self.waterbalance_module.storage_hillslope()
            if not np.all(np.isfinite(channel)) or not np.all(np.isfinite(hill)):
                raise ValueError('Nonfinite water storage within its valid domain')
            return float(np.sum(channel+hill)/self._audit_area*1000)

        def dynamic(self):
            super().dynamic()
            step = int(self.currentTimeStep())
            date = (datetime(2003, 1, 1)+timedelta(days=step-1)).date().isoformat()
            if args.stage == 'run':
                storage = self.audit_storage()
                delta = storage-self._audit_storage
                precipitation = self.mean_depth(self.TotalPrecipitationWB)
                ta = self.mean_depth(self.TaWB)
                soil_evap = self.mean_depth(self.ESActWB)
                interception = self.mean_depth(self.TaInterceptionWB)
                gw_loss = self.mean_depth(self.GwLossWB)
                discharge = float(np.sum(self.ChanQAvg[self.AtLastPointC]))
                runoff = discharge*self.DtSec/self._audit_area*1000
                row = dict(date=date, step=step, precipitation_mm=precipitation,
                           actual_transpiration_mm=ta, actual_soil_evaporation_mm=soil_evap,
                           interception_evaporation_mm=interception, groundwater_loss_mm=gw_loss,
                           outlet_discharge_m3_s=discharge, outlet_runoff_mm=runoff,
                           storage_mm=storage, storage_change_mm=delta,
                           residual_mm=precipitation-ta-soil_evap-interception-gw_loss-runoff-delta,
                           model_mb_error_mm=float(np.asarray(self.MBErrorMM)[self.AtLastPointC][0]),
                           upper_groundwater_runoff_mm=self.mean_depth(self.UZOutflowPixel),
                           lower_groundwater_runoff_mm=self.mean_depth(self.LZOutflowToChannelPixel),
                           surface_runoff_mm=self.mean_depth(self.SurfaceRunoff),
                           total_runoff_mm=self.mean_depth(self.TotalRunoff),
                           groundwater_excluded_mm=self.mean_depth(np.where(self.IsChannel,0.,self.UZOutflowPixel+self.LZOutflowToChannelPixel)),
                           channel_storage_mm=float(np.sum(np.where(self.IsChannel, self.ChanM3, 0.))/self._audit_area*1000),
                           hillslope_storage_mm=float(np.sum(self.waterbalance_module.storage_hillslope())/self._audit_area*1000),
                           lz_storage_mm=self.mean_depth(self.LZ))
                self._audit_writer.writerow(row)
                self._audit_storage = storage
            if (step-settings.model_steps[0]) % 30 == 0 or step == settings.model_steps[1]:
                progress = dict(step=step, end_step=int(settings.model_steps[1]), date=date,
                                elapsed_seconds=time.monotonic()-started)
                progress_path.write_text(json.dumps(progress)+'\n')
                print(json.dumps(progress), flush=True)

    try:
        model = ObservedModel()
        framework = DynamicFramework(model, firstTimestep=settings.model_steps[0], lastTimeStep=settings.model_steps[1])
        framework.rquiet = True
        framework.rtrace = False
        framework.run()
        status.update(status='completed', elapsed_seconds=time.monotonic()-started)
    except BaseException as exc:
        status.update(status='failed', error=repr(exc), elapsed_seconds=time.monotonic()-started)
        raise
    finally:
        if recorder is not None:
            recorder.close()
        after = {str(p.relative_to(source)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*.py')}
        status['lisflood_source_unchanged'] = hashes == after
        status['finished_at'] = datetime.now(timezone.utc).isoformat()
        statefile.write_text(json.dumps(status, indent=2)+'\n')


if __name__ == '__main__':
    main()
