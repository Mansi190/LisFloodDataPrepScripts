"""Run the installed LisCal optimizer for Gunupur with one thread per worker."""
import multiprocessing as mp
import os
from pathlib import Path
import runpy
import sys

if __name__ == '__main__':
    run = Path(__file__).resolve().parent
    alias = Path('/tmp/lf-gunupur-cal01')
    assert alias.resolve() == run
    mp.set_start_method('spawn')
    for name in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','NUMBA_NUM_THREADS']:
        os.environ[name]='1'
    os.environ.update(DASK_SCHEDULER='synchronous',MPLCONFIGDIR=str(run/'cache/matplotlib'),
                      XDG_CACHE_HOME=str(run/'cache/xdg'),NUMBA_CACHE_DIR=str(run/'cache/numba'),
                      EARTHKIT_DATA_CONFIG_FILE=str(run/'cache/earthkit-data.yaml'),
                      PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'])
    os.chdir(run)
    engine=Path(sys.executable).parent/'CAL_6_CALIBRATION.py'
    sys.argv=[str(engine),str(alias/'settings_calibration.txt'),'1','12','--seed','20261012']
    print('Launching Gunupur single-gauge calibration with 12 workers',flush=True)
    runpy.run_path(str(engine),run_name='__main__')
