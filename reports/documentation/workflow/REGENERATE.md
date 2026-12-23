# Regenerate LISFLOOD inputs on Linux

Git excludes the large model inputs. Regeneration needs internet access,
an Earth Engine account and enabled project, Docker for LISVAP, and Conda.
The environment specifications below target Linux x86-64. Allocate disk space for downloaded raw
data, aligned forcing, cropped forcing, and calibration outputs. These remain
outside Git even when they are stored under this checkout.

These commands prepare the fresh **single-gauge 4120998630** profile. The multi-station workspace allocator is `scripts/calibration/run_workspace.py`.
Run from the repository root. Do not regenerate shared inputs in a checkout
where calibration is already running.

## Regional files

Each HydroBASINS selection has its own `regions/lev<level>_<id>_<extent>/`
directory. The boundary is in `roi/`, model inputs in `inputs/`, GRRR discharge and gauge
location files in `GRRR/`, and standalone model results in `outputs/`. Each
calibration workspace keeps its settings, trial discharges and calibrated
results together under `calibration/`. Figures go in `plots/` and analyses in
`reports/`. Sankh's historical runs are in `calibration/experiments/`.

Select an ROI for the pipeline with `LISFLOOD_BASIN_LEVEL`,
`LISFLOOD_BASIN_ID`, and `LISFLOOD_BASIN_EXTENT`. The following commands
use the Sankh single-gauge profile. The shared model-output reference accepts
`?region=lev12_4121059830_catchment` to display Gunupur's generated plots.

## 1. Set up the two environments

Both YAMLs pin direct dependencies for Python 3.13.18. The
[compatibility review](COMPATIBILITY_REVIEW.md) records the Linux resolution
checks and remaining runtime tests. The YAMLs do not lock transitive builds.

### Preparation

Skip the first two commands if you are already in the repository root.
Use this environment for basin inputs and the optional GRRR refresh.

```sh
git clone --depth 1 https://github.com/Mansi190/LisFloodDataPrepScripts.git
cd LisFloodDataPrepScripts
conda env create -f environment-preparation.yml
conda activate lisflood-preparation
python -c 'import ee, geemap, pcraster, rasterio, netCDF4, pysheds, zarr, gcsfs; print("Preparation imports OK")'
gdal_rasterize --version
gdalwarp --version
```

### Calibration

Use this environment from catchment preparation through validation. The pip
section installs LISFLOOD Model 5.1.0, LISFLOOD Utilities 1.1.0 and LisCal 2.0.0.
Utilities builds from source and needs the environment's `gdal-config`.

```sh
conda env create -f environment-calibration.yml
conda activate lisflood-calibration
gdal-config --version
python -m pip check
```

LisCal imports `lisf1`. The published model wheel omits the
[official 5.1.0 wrapper](https://github.com/ec-jrc/lisflood-code/blob/v5.1.0/src/lisf1.py).
Run the following once in the active calibration environment. It verifies the
release file, preserves its original bytes, and refuses to replace a different
file. Repeat this step after recreating the environment.

```sh
python - <<'PY'
import hashlib
import os
import sys
import sysconfig
from importlib.metadata import version
from pathlib import Path
from urllib.request import urlopen

prefix = Path(sys.prefix).resolve()
if prefix.name != "lisflood-calibration" or prefix != Path(os.environ["CONDA_PREFIX"]).resolve():
    raise SystemExit("Activate lisflood-calibration first")
if version("lisflood-model") != "5.1.0" or version("liscal") != "2.0.0":
    raise SystemExit("Check the model and LisCal versions before adding the wrapper")
target = Path(sysconfig.get_path("purelib")) / "lisf1.py"
if not target.resolve().is_relative_to(prefix) or target.is_symlink():
    raise SystemExit("Unexpected wrapper location")
url = "https://raw.githubusercontent.com/ec-jrc/lisflood-code/v5.1.0/src/lisf1.py"
expected = "5b093172a8ee5e8b1557b876cd7a1cce84ade70aca230dfe580ef9d0a5b4f346"
if target.exists():
    data = target.read_bytes()
else:
    with urlopen(url, timeout=30) as response:
        data = response.read()
if hashlib.sha256(data).hexdigest() != expected:
    raise SystemExit("Unexpected lisf1.py checksum. No file written.")
if not target.exists():
    with target.open("xb") as stream:
        stream.write(data)
print(target)
PY
python -c 'import lisf1, lisflood.main, liscal.hydro_model; assert lisf1.main is lisflood.main.main; print(lisf1.__file__)'
conda activate lisflood-preparation
```

## 2. Authorize sources and download the basin

Set your own enabled Google Cloud project, then authenticate locally. Credentials
must never be committed.

```sh
export GEE_PROJECT=your-enabled-project-id
earthengine authenticate
python scripts/pipeline/get_hydrobasins_roi.py --level 6 --hybas-id 4061001260 --extent single
```

`scripts/pipeline/pipeline_config.py` defaults to this basin, a 300 m grid, and
daily forcing for 2003–2020. The recorded station cell uses EPSG:32645. The fresh
preparation refuses a different grid or a displaced station cell instead of
silently moving the gauge.

The LULC source is
`projects/corestack-datasets/assets/datasets/LULC_v3_river_basin/pan_india_lulc_v3_2024_2025`.
Your Earth Engine account must be able to read it. Other sources include SRTM,
SoilGrids, CHIRPS, ERA5-Land, and MODIS. See the [pipeline](../../../scripts/pipeline/pipeline.py).
Remote assets and APIs can change, so a regenerated dataset is not guaranteed
to be byte-identical to the inputs used in the earlier experiment.

## 3. Generate model inputs and fetch the discharge reference

Start Docker before the pipeline reaches LISVAP. Its image is configured in
`scripts/pipeline/LisVap/run_lisvap.py`; the current setup uses `jrce1/lisvap`.

```sh
python scripts/pipeline/pipeline.py
python scripts/pipeline/pipeline.py --check
python scripts/calibration/grrr_discharge_for_gauges.py \
  --ids hybas_4120998630 --start 2003-01-01 --end 2020-12-31 \
  --out regions/lev6_4061001260_single/GRRR/grrr_selected_2003_2020.csv
```

Individual pipeline steps are available through `--step` (for example `--step
meteo`). Inspect failures before rerunning; downloads and preprocessing may take
substantial time. The source scripts and configuration determine the products;
Git does not carry copies of the downloaded data.

## 4. Prepare the full upstream catchment

This workflow uses the installed LisCal 2.0.0 scripts in the active environment.
Choose a new output name for each fresh preparation. For an existing experiment,
skip preparation and use the `inputs` check below.

```sh
conda activate lisflood-calibration
python scripts/calibration/prepare_regenerated_single_gauge.py \
  --reference regions/lev6_4061001260_single/GRRR/grrr_selected_2003_2020.csv \
  --out regions/lev6_4061001260_single/calibration/experiments/single_gauge_new_run
```

This uses the recorded station-1 coordinates in `regions/lev6_4061001260_single/calibration/stations.csv`,
derives its full upstream catchment from the regenerated LDD, crops the forcing
and static maps, and extends channel coverage using the existing diagnostic
method. There are no nested inflows and no dependency on an archived calibration
or local worktree. The channel geometry extension is an extrapolation, not a
survey. Review drainage area and placement if regenerated drainage differs.

The fresh preparation verifies the four land-cover fractions, binds separate
rice/irrigation fractions to zero, and checks grid alignment, forcing dates,
channel connectivity, and reference coverage. It creates a new parameter
population configuration and excludes previous optimizer history. Keep the
adjacent `single_gauge_new_run_inputs/` folder: the experiment links to its
large forcing files. Existing destination folders are never overwritten.

Preparation writes a 90,000 m² pixel-area map and runs the installed
`CAL_5c_FORCING_STATS.py` before hashing the inputs. The precipitation and
potential evaporation totals and minimum snow-adjusted temperature use
2003–2015, including warm-up. LisCal uses the complete forcing record for
minimum aridity. The default setup retains end-state initialization with
`ColdStart=0` and enables the Budyko evapotranspiration time series.

To verify the hashes, prerun inputs, station file, parameter filtering and
reporting settings without starting LISFLOOD, run

```sh
conda activate lisflood-calibration
python scripts/calibration/run_fresh_single_gauge.py \
  regions/lev6_4061001260_single/calibration/experiments/single_gauge_new_run inputs
```

## 5. Preflight, calibration, and validation

The `preflight` action runs only the water-balance simulations. Review their
results with `check` before starting the optimizer separately with `calibrate`.
The single-gauge setup uses 14 parallel calibration workers by default.
The combined command below also launches calibration if the screen passes.

```sh
python scripts/calibration/run_fresh_single_gauge.py \
  regions/lev6_4061001260_single/calibration/experiments/single_gauge_new_run start
```

`start` runs the full-period water-balance preflight and only starts calibration
if it passes. Use `--workers` to override the configured count on other hosts. Run
inside a persistent terminal session such as tmux on a remote machine. On macOS,
prefix the command with `caffeinate -is` to prevent idle sleep while it runs.

The run's `workflow_status.json` and `logs/` contain status and diagnostics.
After an abrupt interruption the status file can be stale; check the recorded
PID and process command before deciding it is still running. The launcher
refuses to overwrite an attempted run. Do not remove guards from a live run.

Once calibration completes, validation is a separate command:

```sh
python scripts/calibration/run_fresh_single_gauge.py \
  regions/lev6_4061001260_single/calibration/experiments/single_gauge_new_run validate
```

Calibration uses 2006–2015; validation uses 2016–2020 without resetting states.
The preparatory climatology uses full-period meteorological forcing, including
validation years, but never validation discharge. Passing the water-balance
screen does not establish initialization convergence or discharge accuracy.

## Git storage

Generated `.nc`, `.map`, `.tif`, `.tss`, figures, data folders, experiment
folders, and generated regional reports are ignored. Display source scripts
and the hand-maintained HTML report shell remain tracked. Local files remain
available after `git rm --cached`; no simulation data needs to be deleted.

Use shallow clones to avoid old generated data in history. To shrink the
existing GitHub history itself requires a separate history rewrite and force
push, coordinated with anyone else using the repository. This cleanup does not
rewrite history or remove local Git objects.

## Soil-depth minimum decision (2026-11-03)

The user approved `layer3 = max(layer3, 50 mm)` for forest and other after
model-grid averaging and gap filling. **Reason:** LISFLOOD's standard-module
input-map documentation gives an indicative minimum of 50 mm for every soil
layer, including layer 3:
https://ec-jrc.github.io/lisflood-code/5_annex_input-maps-standard-modules/

Preserve this documented rationale when regenerating maps; it supersedes the
negative-to-zero rule, which caused division by zero in the installed LISFLOOD 5
soil-water routine. The generator records the reference, decision and correction
statistics in `maps/table2map/soil_depth_provenance.json`. This input adjustment
can increase total profile depth and does not itself establish water-balance closure.
See `scripts/docs/soil_depth.md` for the method.

## Three-layer soil hydraulics correction (2026-11-16)

After preparing soil depths and land-cover fractions, run
`python scripts/pipeline/soil_preprocessing.py` in the preparation
environment. It now uses the documented JRC/Tóth equations and six per-depth
SoilGrids predictors, including pH and CEC, to write 25 hydraulic maps for
the actual three soil layers. The first run requires new six-depth GEE GeoTIFF
downloads; old fixed-depth composites cannot be reused.

See [equations, layer weighting, units and generation status](../inputs/summary/soil_hydraulics.md).
The study-area template now uses distinct maps for layers 1 and 2 and shared
layer-3 maps ending in `3.nc`. Rebuild cropped inputs and initial states before
a new calibration. Existing experiment settings/results are historical.

The soil downloader now uses the same shared GEE GeoTIFF exporter as the
other scripts, requesting six bands per predictor at 250 m in the model CRS.
The array-reconstruction path and DNS helper have been removed at the user's
request. The basin maps were successfully regenerated on 2026-11-23 using the installed
`lisflood-pcraster` environment and normal DNS. All six new GeoTIFF caches are
available for offline regeneration. The local `lisflood-preparation` environment
currently lacks `earthengine-api`; use the complete preparation dependencies for
network downloads. The previous maps are archived under
`regions/lev6_4061001260_single/inputs/raw/soilhyd_archive/20261122T223604580441Z/`.
All 24 channel and soil scientific, exporter-contract and file-generation tests
passed with `python -m unittest discover -s tests -v`.
