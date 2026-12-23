# LISFLOOD environment audit

14 December 2026 · Ubuntu 24.04 · Linux x86-64 · Repository revision `3a2fe83`

This audit and its CSV describe the original Python 3.10 YAMLs before Step 1.6. See the [compatibility review](COMPATIBILITY_REVIEW.md) for the updated Python 3.13.18 specifications and [setup guide](REGENERATE.md) for the current environment split.

## Scope and main findings

Steps 1.1 and 1.2 cover the imports in all 62 tracked Python files, the two environment files, runtime commands, optional I/O backends and selected upstream dependencies. The [CSV inventory](dependency_inventory.csv) includes source locations for direct imports and registry links. The version columns describe available releases. A working combination still needs a Linux dependency solve and runtime tests.

- **Python 3.10 limits upgrades.** Both YAMLs select Python 3.10, which [reached end of life on 1 October 2026](https://devguide.python.org/versions/). The newest Python release is [3.15.3](https://www.python.org/doc/versions/). The [PCRaster 4.4.3 Linux builds](https://api.anaconda.org/package/conda-forge/pcraster) examined cover CPython 3.10–3.14. This excludes a straightforward move to 3.15 with those builds.
- **The current model constrains NumPy.** [Model 5.0.0](https://pypi.org/pypi/lisflood-model/5.0.0/json) specifies NumPy below 2.3. [Model 5.1.0](https://pypi.org/pypi/lisflood-model/5.1.0/json) specifies at least 2.2 for Python below 3.14 and at least 2.3.4 for Python 3.14 or later. Changing the model version warrants a separate check of simulation results.
- **Pandas 3 is outside the declared range.** Both [Utilities 1.0.1](https://pypi.org/pypi/lisflood-utilities/1.0.1/json) and [1.1.0](https://pypi.org/pypi/lisflood-utilities/1.1.0/json) specify pandas ≥2.3.3 and <3, GDAL ≥3.12.4, Rasterio ≥1.4.4 and setuptools <82. The utilities also pin different earthkit-hydro releases, 1.1.0 and 1.4.0 respectively.
- **The previous solve failed across the full environment.** [PCRaster 4.4.2](https://api.anaconda.org/package/conda-forge/pcraster) has Python 3.10 Linux builds allowing libgdal-core ≥3.12.3 and <3.13. [GDAL 3.12.4](https://api.anaconda.org/package/conda-forge/gdal) falls in that range. The earlier failure does not establish a direct conflict between those two pins.

## Which scripts need which packages?

| Activity | Evidence and requirements |
|---|---|
| Prepare basin inputs | [Pipeline](../../../scripts/pipeline/pipeline.py) runs 13 steps. Earth Engine and geemap provide exports. GeoPandas needs a vector I/O backend such as Pyogrio or Fiona. Terrain work uses GDAL commands, PySheds and PCRaster. |
| Prepare a calibration experiment | [Regeneration](../../../scripts/calibration/prepare_regenerated_single_gauge.py) imports Rasterio, PCRaster and an Xarray-based cropping helper. It invokes [fresh preparation](../../../scripts/calibration/prepare_fresh_single_gauge.py), which imports LisCal. The [preparation YAML](../../../environment-preparation.yml) omits LisCal. The [regeneration guide](REGENERATE.md) adds it from Git. |
| Run calibration and validation | [Runner](../../../scripts/calibration/run_fresh_single_gauge.py) expects a LisCal source directory with `bin/CAL_6_CALIBRATION.py`. It checks the manifest, then `LISCAL`, then a sibling checkout. A pip entry alone does not configure that location. The [calibration YAML](../../../environment-calibration.yml) specifies LisCal 2.0.0. |
| Refresh GRRR or generate boundary inflows | [GRRR downloader](../../../scripts/calibration/grrr_discharge_for_gauges.py) checks Zarr, gcsfs and numcodecs at runtime. The preparation YAML limits Zarr to major version 2. The latest 2.x release is 2.18.7. The checked-in reference CSV allows the single-gauge experiment to skip this download. |
| Optional analysis | [GloFAS comparisons](../../comparisons/glofas/scripts/visualise_downloads.py) use openpyxl for Excel. [Animation export](../../results/scripts/animate_output.py) can use FFmpeg for MP4 or Pillow for GIF. |

### LisCal interface mismatch

The repository calls `write_template` with seven arguments in [two preparation calls](../../../scripts/calibration/prepare_fresh_single_gauge.py#L237) and [one validation call](../../../scripts/calibration/run_fresh_single_gauge.py#L122). [Tag 1.1.0 at commit 141e176](https://github.com/ec-jrc/lisflood-calibration/blob/141e1767d9b3d8b04a5d74804e1b71b2c4775b6c/liscal/templates.py#L58) accepts these calls. Its internal version string says 1.0.0. [Version 2.0.0](https://github.com/ec-jrc/lisflood-calibration/blob/v2.0.0/liscal/templates.py#L66) requires nine arguments, including configuration, output directory and station path. A migration would need to cover all three calls and review changes in initialization. The [existing staging script](../../../scripts/calibration/stage_liscal_v5.py) patches the older source for NumPy 2 and cold start.

### Dependency coverage

The 19 directly imported third-party packages include four absent from both YAMLs by name. They are **affine, pyproj, requests and shapely**. Other dependencies can bring them in transitively. The CSV distinguishes direct imports from runtime checks and tool dependencies. In particular, [LisCal 2](https://pypi.org/pypi/liscal/2.0.0/json) declares DEAP, Matplotlib, SciPy, scikit-learn, TBB, NumPy, pandas and Xarray. The calibration YAML relies on dependency resolution for several of these.

## Stable release inventory

The preparation and calibration columns reproduce YAML constraints. A dash means the file has no entry for that package. “3.10 metadata” is the highest stable release whose PyPI file metadata allows Python 3.10.19, a representative 3.10 patch. Missing Python constraints are permissive in this filter. This check does not establish that a Linux wheel, a Conda build or a compatible dependency tree exists. PCRaster uses conda-forge Linux builds. Other package rows use PyPI. See the [Python release list](https://www.python.org/doc/versions/) for interpreter versions.

### Model and calibration

| Package | Preparation | Calibration | Latest stable | Python required | 3.10 metadata | Role |
|---|---|---|---|---|---|---|
| [python](https://www.python.org/doc/versions/) | `=3.10` | `=3.10` | 3.15.3 | — | 3.10.22 | Interpreter for both workflows |
| [lisflood-model](https://pypi.org/project/lisflood-model/5.1.0/) | `==5.0.0` | `==5.0.0` | 5.1.0 | ≥3.10 | 5.1.0 | Model engine and diagnostics |
| [lisflood-utilities](https://pypi.org/project/lisflood-utilities/1.1.0/) | `==1.0.1` | `==1.0.1` | 1.1.0 | ≥3.10 | 1.1.0 | Required by the model |
| [liscal](https://pypi.org/project/liscal/2.0.0/) | — | `==2.0.0` | 2.0.0 | >3.8 | 2.0.0 | Settings, optimization and validation |
| [deap](https://pypi.org/project/deap/1.4.4/) | `unpinned` | — | 1.4.4 | Unspecified | 1.4.4 | Evolutionary optimizer used by LisCal |
| [tbb](https://pypi.org/project/tbb/2023.2.0/) | — | `=2023.0.0` | 2023.2.0 | Unspecified | 2023.2.0 | Parallel runtime required by LisCal 2 |
| [tbb4py](https://pypi.org/project/tbb4py/2023.2.0/) | — | `=2023.0.0` | 2023.2.0 | ≥3.7 | 2023.2.0 | Python bindings pinned in calibration |
| [numba](https://pypi.org/project/numba/0.68.1/) | `unpinned` | — | 0.68.1 | ≥3.10 | 0.68.1 | Model and utilities dependency |
| [numexpr](https://pypi.org/project/numexpr/2.14.2/) | `=2.14.1` | `=2.14.1` | 2.14.2 | ≥3.11 | 2.14.1 | Model 5.0 and utilities dependency |
| [pip](https://pypi.org/project/pip/26.3.1/) | `unpinned` | `unpinned` | 26.3.1 | ≥3.10 | 26.3.1 | Installs the PyPI section of each YAML |

### Numerical and geospatial libraries

| Package | Preparation | Calibration | Latest stable | Python required | 3.10 metadata | Role |
|---|---|---|---|---|---|---|
| [numpy](https://pypi.org/project/numpy/2.5.5/) | `=2.2.6` | `=2.2.6` | 2.5.5 | ≥3.12 | 2.2.6 | Raster arrays and numerical checks |
| [pandas](https://pypi.org/project/pandas/3.1.2/) | `=2.3.3` | `=2.3.3` | 3.1.2 | ≥3.11 | 2.3.3 | Stations, discharge and results |
| [xarray](https://pypi.org/project/xarray/2026.12.0/) | `>=2025.6.1` | — | 2026.12.0 | ≥3.12 | 2025.6.1 | Raster and time series I/O |
| [netcdf4](https://pypi.org/project/netcdf4/1.7.5.1.post1/) | `=1.7.4` | `=1.7.4` | 1.7.5.1.post1 | ≥3.11 | 1.7.4 | NetCDF I/O and calendars |
| [scipy](https://pypi.org/project/scipy/1.18.1/) | `unpinned` | — | 1.18.1 | ≥3.12 | 1.15.3 | Soil gap filling and LAI processing |
| [pcraster](https://api.anaconda.org/package/conda-forge/pcraster) | `=4.4.2` | `=4.4.2` | 4.4.3 | 3.10–3.14 builds | 4.4.3 | Drainage network and catchment masks |
| [gdal](https://pypi.org/project/gdal/3.13.4/) | `=3.12.4` | `=3.12.4` | 3.13.4 | ≥3.8.0 | 3.13.4 | Command-line terrain processing and osgeo reporting |
| [rasterio](https://pypi.org/project/rasterio/1.5.2/) | `>=1.4.4` | — | 1.5.2 | ≥3.12 | 1.4.4 | Raster grids and catchment cropping |
| [affine](https://pypi.org/project/affine/3.0.1/) | — | — | 3.0.1 | ≥3.9 | 3.0.1 | Terrain grid transforms |
| [pyproj](https://pypi.org/project/pyproj/3.8.0/) | — | — | 3.8.0 | ≥3.12 | 3.7.1 | Coordinates and station placement |
| [geopandas](https://pypi.org/project/geopandas/1.2.1/) | `unpinned` | — | 1.2.1 | ≥3.11 | 1.1.4 | Basin boundary and gauge files |
| [pyogrio](https://pypi.org/project/pyogrio/0.13.0/) | — | — | 0.13.0 | ≥3.10 | 0.13.0 | GeoPandas vector I/O backend |
| [fiona](https://pypi.org/project/fiona/1.10.1/) | — | — | 1.10.1 | ≥3.8 | 1.10.1 | Alternative GeoPandas vector I/O backend |
| [shapely](https://pypi.org/project/shapely/2.2.0/) | — | — | 2.2.0 | ≥3.11 | 2.1.2 | Boundary inflows and spatial comparisons |
| [pysheds](https://pypi.org/project/pysheds/0.5/) | `unpinned` | — | 0.5 | Unspecified | 0.5 | DEM conditioning and flow direction |

### Source data and reporting

| Package | Preparation | Calibration | Latest stable | Python required | 3.10 metadata | Role |
|---|---|---|---|---|---|---|
| [earthengine-api](https://pypi.org/project/earthengine-api/1.7.56/) | `unpinned` | — | 1.7.56 | ≥3.11 | 1.7.48 | Earth Engine access via ee |
| [geemap](https://pypi.org/project/geemap/0.39.1/) | `unpinned` | — | 0.39.1 | ≥3.12 | 0.37.2 | Earth Engine exports |
| [requests](https://pypi.org/project/requests/2.34.2/) | — | — | 2.34.2 | ≥3.10 | 2.34.2 | HTTP downloads |
| [zarr](https://pypi.org/project/zarr/3.4.2/) | `<3` | — | 3.4.2 | ≥3.12 | 2.18.3 | GRRR refresh or boundary inflows |
| [gcsfs](https://pypi.org/project/gcsfs/2026.12.0/) | `unpinned` | — | 2026.12.0 | ≥3.11 | 2026.10.2 | GRRR Google Cloud Storage access |
| [numcodecs](https://pypi.org/project/numcodecs/0.17.1/) | — | — | 0.17.1 | ≥3.12 | 0.13.1 | GRRR codec check |
| [matplotlib](https://pypi.org/project/matplotlib/3.11.2/) | `unpinned` | — | 3.11.2 | ≥3.11 | 3.10.9 | Maps, diagnostics and reports |
| [pillow](https://pypi.org/project/pillow/13.0.0/) | — | — | 13.0.0 | ≥3.11 | 12.3.0 | GIF writer used by Matplotlib |
| [openpyxl](https://pypi.org/project/openpyxl/3.1.5/) | — | — | 3.1.5 | ≥3.8 | 3.1.5 | GloFAS comparison spreadsheets |

### Selected indirect dependencies

| Package | Preparation | Calibration | Latest stable | Python required | 3.10 metadata | Role |
|---|---|---|---|---|---|---|
| [scikit-learn](https://pypi.org/project/scikit-learn/1.10.0/) | — | — | 1.10.0 | ≥3.12 | 1.7.2 | LisCal 2 dependency |
| [scikit-image](https://pypi.org/project/scikit-image/0.26.0/) | — | — | 0.26.0 | ≥3.11 | 0.25.2 | Image processing required by utilities |
| [dask](https://pypi.org/project/dask/2026.11.0/) | — | — | 2026.11.0 | ≥3.10 | 2026.11.0 | Model and utilities dependency |
| [rioxarray](https://pypi.org/project/rioxarray/0.25.2/) | — | — | 0.25.2 | ≥3.13 | 0.19.0 | Raster I/O required by utilities |
| [fsspec](https://pypi.org/project/fsspec/2026.9.0/) | — | — | 2026.9.0 | ≥3.10 | 2026.9.0 | Filesystem interface required by utilities |
| [earthkit-hydro](https://pypi.org/project/earthkit-hydro/1.4.0/) | — | — | 1.4.0 | ≥3.10 | 1.4.0 | Hydrology routines pinned by utilities |
| [pyg2p](https://pypi.org/project/pyg2p/3.3.1/) | — | — | 3.3.1 | ≥3.10 | 3.3.1 | Utilities dependency |
| [setuptools](https://pypi.org/project/setuptools/84.2.1/) | — | — | 84.2.1 | ≥3.10 | 84.2.1 | Build tooling constrained by utilities |

## External software

| Software | Latest release checked | Purpose |
|---|---|---|
| [Docker Engine](https://docs.docker.com/engine/release-notes/29/) | 29.10.2 | Runs the LISVAP image. An accessible daemon is required. |
| [Git](https://git-scm.com/) | 2.56.1 | Fetches the LisCal checkout in the guide. |
| [Micromamba](https://github.com/mamba-org/micromamba-releases/releases/tag/2.10.0-0) | 2.10.0-0 | Optional environment manager. The guide uses Conda. |
| [curl](https://curl.se/docs/releases.html) | 8.24.0 | Optional GloFAS download fallback. |
| [FFmpeg](https://ffmpeg.org/download.html) | 9.1 | Optional MP4 writer. |

[Terrain preparation](../../../scripts/pipeline/topographyMapsScript.py#L60) invokes `gdal_rasterize` and `gdalwarp`. The [conversion helper](../../../scripts/pipeline/utils.py#L270) also references `gdal_translate`. These commands are present on this host. The system GDAL version previously reported was 3.8.4. The selected environment must supply compatible binaries and Python bindings.

The [LISVAP launcher](../../../scripts/pipeline/LisVap/run_lisvap.py) references `jrce1/lisvap` without a tag. [Docker Hub](https://hub.docker.com/v2/repositories/jrce1/lisvap/tags/latest/) reported the Linux amd64 digest `sha256:b10518a904275d6675bbf7c4f72118e4d6af64a88061ded2386864a89bda3e4a` for `latest` on the audit date. The tag was updated on 17 August 2026. It can change. The application version inside the image was not verified. The earlier Docker daemon permission failure is separate from Python package resolution.

## Linux build checks

The conda-forge main channel had Linux x86-64 builds for Python 3.10 for each pinned version checked below. Their presence is an individual availability check. These records do not show that all packages will install together.

| Package | YAML version | Latest Linux release | Python 3.10 builds found for YAML version |
|---|---|---|---|
| [pcraster](https://api.anaconda.org/package/conda-forge/pcraster) | 4.4.2 | 4.4.3 | 7 |
| [gdal](https://api.anaconda.org/package/conda-forge/gdal) | 3.12.4 | 3.13.4 | 11 |
| [netcdf4](https://api.anaconda.org/package/conda-forge/netcdf4) | 1.7.4 | 1.7.5 | 15 |
| [numexpr](https://api.anaconda.org/package/conda-forge/numexpr) | 2.14.1 | 2.14.2 | 7 |
| [numpy](https://api.anaconda.org/package/conda-forge/numpy) | 2.2.6 | 2.5.5 | 1 |
| [pandas](https://api.anaconda.org/package/conda-forge/pandas) | 2.3.3 | 3.1.2 | 3 |
| [tbb4py](https://api.anaconda.org/package/conda-forge/tbb4py) | 2023.0.0 | 2023.2.0 | 3 |

The main package inventory uses PyPI release metadata for netCDF4. The latest [conda-forge Linux build](https://api.anaconda.org/package/conda-forge/netcdf4) has a different version number. [TBB](https://anaconda.org/channels/conda-forge/packages/tbb) is a native library. Its Python bindings are listed separately.

## Method and limits

The scan parsed imports, including imports inside functions, across 22 pipeline files, 12 calibration scripts, one workspace helper, 25 report scripts and two other data tools. It excluded the Python standard library and local modules. The inventory maps `ee` to earthengine-api, `osgeo` to GDAL and `lisflood` to lisflood-model. It also covers explicit runtime checks, command launches and selected indirect requirements. It does not enumerate the full recursive dependency graph.

Release filtering excluded prereleases, withdrawn PyPI files and uploads after 14 December 2026. Package dates use the first eligible upload. The CSV lists each package's first import line per file. The external tools table is separate from the Python inventory. No environment was installed or solved and no model was run during this audit.
