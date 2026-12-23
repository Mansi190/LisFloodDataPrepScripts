# Linux compatibility review for the Sankh calibration

Step 1.3 · 14 December 2026 · Ubuntu 24.04 x86-64 · Project revision `3a2fe83`

## Recommendation

Use **CPython 3.13.18** as the first runtime test candidate for both environments. All three candidates resolved at the package metadata level. [LISFLOOD 5.1.0](https://github.com/ec-jrc/lisflood-code/releases/tag/v5.1.0) added Python 3.13 to its continuous integration checks. [Python 3.14 changes the Linux multiprocessing default](https://docs.python.org/3/whatsnew/3.14.html#multiprocessing) from fork to forkserver. [LisCal 2.0.0](https://github.com/ec-jrc/lisflood-calibration/blob/v2.0.0/liscal/calibration.py#L89) uses a process pool after loading model inputs. Test memory and worker startup before adopting 3.14. Python 3.12 remains a fallback.

Use preparation for the [data pipeline](../../../scripts/pipeline/pipeline.py), Earth Engine downloads and optional GRRR refresh. Switch to calibration **before** [catchment preparation](../../../scripts/calibration/prepare_regenerated_single_gauge.py). That script invokes the LISFLOOD and LisCal settings generator through the same Python interpreter. Use calibration for all model checks, optimization and validation.

## Resolution results

| CPython | Preparation Conda packages | Calibration Conda packages | Calibration Python metadata | Shared versions matched |
|---|---:|---:|---:|---:|
| 3.12.16 | 492 | 303 | 135 | 57 of 57 |
| 3.13.18 | 490 | 302 | 135 | 57 of 57 |
| 3.14.11 | 490 | 302 | 135 | 57 of 57 |

All six Conda dry runs succeeded. Each of the three Python metadata resolutions included [LISFLOOD Model 5.1.0](https://pypi.org/project/lisflood-model/5.1.0/), [LISFLOOD Utilities 1.1.0](https://pypi.org/project/lisflood-utilities/1.1.0/) and [LisCal 2.0.0](https://pypi.org/project/liscal/2.0.0/). The counts overlap.

### Step 1.6 verification of the pinned YAMLs

The [preparation YAML](../../../environment-preparation.yml) and [calibration YAML](../../../environment-calibration.yml) now pin the Python 3.13.18 results below, plus cftime 1.6.6 in both environments and wheel 0.48.0 in calibration for source builds. A second Linux dry run with Micromamba 2.10.0 matched all 26 direct Conda pins in preparation (490 packages) and all 27 in calibration (303 packages). The extra calibration package is wheel. This check covers the Conda portions only. The pip entries retain the three versions checked above. Installation, source builds and runtime imports remain untested. The [setup guide](REGENERATE.md) includes the separate official wrapper step.

### Proposed Conda inputs and resolved versions for Python 3.13

| Input to conda-forge | Preparation | Calibration |
|---|---|---|
| `pip` | 26.3.1 | 26.3.1 |
| `pcraster=4.4.3` | 4.4.3 | 4.4.3 |
| `gdal>=3.12.4` | 3.13.4 | 3.13.4 |
| `rasterio>=1.4.4` | 1.5.2 | 1.5.2 |
| `pyproj>=3.7.1` | 3.8.0 | 3.8.0 |
| `geopandas>=1.1.3` | 1.2.1 | 1.2.1 |
| `pyogrio` | 0.13.0 | 0.13.0 |
| `shapely` | 2.2.0 | 2.2.0 |
| `numpy>=2.3.4` | 2.5.5 | 2.5.5 |
| `pandas=2.3.3` | 2.3.3 | 2.3.3 |
| `netcdf4>=1.7.4` | 1.7.5 | 1.7.5 |
| `numexpr>=2.14.1` | 2.14.2 | 2.14.2 |
| `numba>=0.64` | 0.68.1 | 0.68.1 |
| `scipy>=1.15.3` | 1.18.1 | 1.18.1 |
| `xarray>=2025.6.1` | 2026.7.0 | 2026.12.0 |
| `matplotlib-base` | 3.11.2 | 3.11.2 |
| `affine` | 3.0.1 | — |
| `requests` | 2.34.2 | — |
| `earthengine-api` | 1.7.56 | — |
| `geemap` | 0.39.1 | — |
| `pysheds` | 0.5 | — |
| `zarr<3` | 2.18.7 | — |
| `gcsfs` | 2026.10.1 | — |
| `numcodecs` | 0.15.2 | — |
| `tbb` | — | 2023.2.0 |
| `tbb4py` | — | 2023.2.0 |
| `deap` | — | 1.4.4 |
| `scikit-learn` | — | 1.10.0 |
| `scikit-image>=0.25.2` | — | 0.26.0 |
| `rioxarray>=0.19.0` | — | 0.25.2 |
| `setuptools<82` | — | 81.0.0 |
| `openpyxl` | — | 3.1.5 |

A dash means no direct request in that environment. Dependencies may still supply the package. Both environments pin pandas 2.3.3 to satisfy Utilities. Preparation retains Zarr 2 for GRRR. Xarray resolves to different releases across the two environments. Check calendar decoding, coordinate order and NetCDF round trips on a small shared fixture.

## Changes needed before a calibration can run

1. **Make the model entry point importable.** The [LisCal model interface](https://github.com/ec-jrc/lisflood-calibration/blob/v2.0.0/liscal/hydro_model.py#L9) imports `lisf1`. The published LISFLOOD 5.1.0 wheel examined here contains `lisflood.main` and omits the top-level `lisf1.py`. The [upstream versioned wrapper](https://github.com/ec-jrc/lisflood-code/blob/v5.1.0/src/lisf1.py) re-exports `lisflood.main.main`. Provide that wrapper or adapt the import, and verify both modules resolve from the intended environment. The [runner](../../../scripts/calibration/run_fresh_single_gauge.py#L191) also expects a source directory. Use an explicit versioned launcher path or resolve the installed CAL_6 script. Avoid mixing an older checkout with the installed package.
2. **Migrate three template calls.** Update the [two preparation calls](../../../scripts/calibration/prepare_fresh_single_gauge.py#L237) and [validation call](../../../scripts/calibration/run_fresh_single_gauge.py#L122) for [LisCal 2's nine required arguments](https://github.com/ec-jrc/lisflood-calibration/blob/v2.0.0/liscal/templates.py#L66). Preserve the unfiltered parameter table as `cfg.original_param_ranges` where standalone previews bypass the optimizer. Pass the configuration, output directory and station path. Retire the older private-patch marker and provenance assumptions for the native v2 workflow. Preserve the chosen cold-start behavior and inspect both generated XML files.
3. **Generate the station statistics before hashing inputs.** [CAL_5c](https://github.com/ec-jrc/lisflood-calibration/blob/v2.0.0/bin/CAL_5c_FORCING_STATS.py) supplies `min_TAvgS`, `precip_budyko`, `PET_budyko` and `min_AridIdx`. The current generator omits them. The first three are read during parameter filtering and evaluation. The aridity minimum is needed when its check is enabled. Verify the pixel-area input and forcing period for the cropped grid. Enable `repEtactBudykoTs` and bind `actETPBUDYKOUpsTS` so the optimizer receives its required evapotranspiration series.
4. **Preserve the experiment definition.** [LisCal 2 release notes](https://github.com/ec-jrc/lisflood-calibration/releases/tag/v2.0.0) describe parameter filtering, revised stopping checks and combined ranking. The project currently selects maximum calibration KGE for validation. Keep that selection explicit unless a scientific change is agreed. Confirm all seven intended parameters and the 2006–2015 fitting and 2016–2020 validation periods. Check LISFLOOD 5.1 threading per worker and compare fixed-parameter discharge and water balance against a baseline before comparing calibration results.

## How the checks were performed

Micromamba 2.10.0 used only conda-forge with `create --dry-run --json`. Each trial used a Python minor version and the direct package requests above. uv 0.13.15 targeted Linux x86-64 for each Python version with `pip compile`. All 57 overlapping names were pinned to Conda versions for the final check, including cftime 1.6.6. The comparison maps matplotlib-base to matplotlib and python-tzdata to tzdata.

The Python check used static metadata for source distributions and selected packages. GDAL and TBB dependencies were handled by Conda, cftime used its Conda NumPy requirement, and Magics used the dependencies from its source archive. Utilities 1.1.0 is source-only and calls `gdal-config` during setup. The initial wheel-only check failed on Utilities. A subsequent metadata build for Magics lacked the wheel command in the host interpreter. Verify working build tooling and `gdal-config` before installation. Only Python 3.12.3 was present on the host. The other Python versions were resolver targets.

This review did not install packages, build the full environment, import the proposed stack, test binary compatibility or run the model. The findings cover version resolution and source inspection. See the [initial audit](ENVIRONMENT_AUDIT.md) for the previous YAML entries and package sources.
