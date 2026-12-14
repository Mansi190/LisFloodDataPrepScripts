# Understanding LISFLOOD calibration

For the Sankh single-gauge experiment, the question is **which seven parameter values make LISFLOOD reproduce the daily flow estimated by GRRR at reach `hybas_4120998630`?** The pipeline supplies terrain, soil, vegetation and daily weather. LISFLOOD takes those inputs and simulates water moving through the landscape. LisCal is the outer program that chooses parameter values, runs LISFLOOD repeatedly, and compares the resulting flow at one cell with the reference series. GRRR is Google's modeled discharge reanalysis. Agreement measures how closely these two models reproduce the same hydrograph (flow plotted against time). Independent field measurements would answer a different question about real river flow.

## Follow one day of water through one trial

Imagine rain falling on a 300 m × 300 m cell. One millimetre of rain over that cell is 90 m³ of water. Some water can evaporate, some enter soil, some run over the surface, and some drain slowly through groundwater. Water still stored at the end of Monday becomes part of Tuesday's starting state. The drainage-direction map gives each cell a downstream neighbour. Following these links gathers water from many cells into one river reach. **Discharge**, in m³/s, measures how much volume passes a point per second. The **catchment** of a gauge is the set of cells whose downstream paths reach its cell.

In programming terms, one trial evaluates a stateful function. Its fixed inputs are the maps, daily weather and station location. Its argument is a vector of seven numbers. Its output for fitting is a vector of daily discharges. Making groundwater drain more slowly, for example, can sustain flow for longer after rain has stopped. Moving the gauge one cell across a drainage divide could instead give the function an entirely different catchment. The scripts settle the spatial inputs before searching parameter values.

### Which files belong together?

| Starting material | Entry points in this folder | What you get |
|---|---|---|
| Regenerated regional maps, station 1, daily GRRR CSV | `prepare_regenerated_single_gauge.py` → `prepare_fresh_single_gauge.py` → `run_fresh_single_gauge.py` | Fresh full-upstream-catchment experiment, optimizer history and held-out evaluation |
| Already corrected station maps for the analytical v5 initialization experiment | `stage_liscal_v5.py` → fresh preparer with `--v5-cold-start` → `verify_v5_cold_start.py` → `launch_v5_calibration.py` | Same fit/evaluation design with a specific per-trial initialization and a detached launcher |
| Several linked stations with LisCal station dependencies and masks | `prepare_catchment_inputs.py` → `run_workspace.py` | Prepared interstation inputs and an isolated workspace for a subsequent calibration |
| Archived station maps, historical parameters and settings | `prepare_channel_diagnostic.py` → `run_channel_diagnostic.py` | Paired fixed-parameter simulations for investigating water accounting |

The gauge catalogue filter, placement audit and GRRR downloader below solve independent input problems. The recorded single-gauge profile already has a selected cell. The folder is a set of entry points, so running every file in alphabetical order would mix experiments.

## 1. Give the model and the reference the same outlet

**Find gauges inside the region.** `gauges_in_roi.py` reads a polygon file and a gauge CSV with longitude and latitude. GeoPandas converts the polygon to WGS84 degrees, unions its pieces, drops rows with missing coordinates and keeps points strictly inside the combined polygon. A point exactly on its outline is excluded. Output is a filtered CSV and, with `--plot`, a location figure. This tests geographic membership. It takes a second operation to identify the corresponding model cell. [Source](calibration/gauges_in_roi.py)

**Audit possible placements.** `audit_noncwc_gauge_placements.py` reads an experiment's `gauges.csv` plus the Sankh regional boundary, published HydroBASINS area and downstream links, the model area/channel masks, drainage directions (LDD) and contributing area. Rasterio checks the grids and supplies cell centres. PyProj transforms each gauge into projected metres. By default the script keeps channel cells within 5 km whose contributing area differs from the published area by at most 20%, ranking by distance and then relative area error. It follows downstream pointers to see whether candidate pairs respect direct published `NEXT_DOWN` links. Two gauges choosing one cell, or a tributary failing to reach its supposed downstream station, are explicit conflicts. See `placement_candidates.csv`, `placement_topology_audit.csv`, `gauge_placement_audit.csv`, the original/candidate GeoJSON layers and `placement_summary.json`. The summary leaves approval pending. Unselected intermediate reaches fall outside this direct-link check. [Source](calibration/audit_noncwc_gauge_placements.py)

**Fetch a reference series.** `grrr_discharge_for_gauges.py` takes either `--ids` or a CSV with a `gauge_id` column, optional date limits and an output filename. Xarray opens the public, chunked Zarr store through anonymous Google Cloud Storage access. The script slices time and requires exactly one matching reach per ID. For a requested time window it reindexes to a daily calendar and rejects missing values. Output is a wide CSV, one row per date and one m³/s column per reach. Matching a reach ID in GRRR is a database lookup. Matching that reach to a LISFLOOD cell is the spatial placement problem above. [Source](calibration/grrr_discharge_for_gauges.py)

Three identifiers recur here. **4061001260** selects the parent level-6 preparation region. **hybas_4120998630** selects a particular reference reach. **1** is LisCal's local station ID and becomes the observation column and catchment folder name. The recorded model cell centre is **242850 m east, 2473350 m north** in EPSG:32645 (UTM zone 45N). [Station table](../regions/lev6_4061001260_single/calibration/stations.csv)

## 2. Build the experiment that one trial will use

**Extract the catchment.** `prepare_regenerated_single_gauge.py` takes the regional `inputs/`, station table, full-period reference and a new `--out` path. It verifies station 1, the 300 m grid, projection and recorded centre (within 0.01 m). PCRaster's `catchment` traces contributors using the final LDD. The smallest rectangle enclosing those cells gives array slices for all static maps, leaf-area maps and five daily weather inputs. The rectangle saves space. A separate mask identifies which cells inside it actually drain to the station. PCRaster repairs downstream links at the cut edge and writes `ldd.map`, `masksmall.map` and `outletsmall.map`. Parent contributing area is preserved and converted from km² to m² for `upArea.nc`. Each active cell adds 0.09 km² to the reported catchment area. [Source](calibration/prepare_regenerated_single_gauge.py)

The experiment routes water through every active cell. The preparer retains existing river geometry and extends it where needed using the traced length (at least 300 m), width = 0.0032 × upstream km², and bankfull depth = 0.27 × (upstream km²)^0.33, both in metres. Bankfull depth approximates the water depth when the river reaches the top of its banks. It checks that geometry is finite and positive. Today's pipeline already sets its channel mask across the active domain. This extension also explains the treatment of older inputs with narrower coverage. These relationships estimate channel dimensions even where a small flow path has never been surveyed.

**Package and check one independent run.** The regenerated preparer creates a sibling `<run>_inputs/maps/` and calls `prepare_fresh_single_gauge.py`. The latter can also start directly from corrected `--source-maps`, station metadata, the reference CSV, regional template XML and calibration settings. It creates a new experiment, copies small static files and links the five large daily stacks (`pr, ta, et, es, e0`). Keep the linked source directory available for the lifetime of the experiment. Outputs include the following. [Source](calibration/prepare_fresh_single_gauge.py)

| File inside the run | Decision or check it records |
|---|---|
| `catchments/1/maps/`, `fraction_audit.json` | One outlet reachable from every active cell, positive channel geometry everywhere, matching map coordinates. Four validated surface fractions are copied as supplied. Irrigation and rice bindings point to a zero map so agricultural area already in “other” is counted once. |
| `stations_links.csv`, `catchments/1/inflow/inflow.map` | This run models the full contributing catchment with an empty upstream-station list and zero nested inflow. |
| `observed_discharges.csv`, `catchments/1/station/observations.csv`, `reference/grrr_full.csv` | LisCal gets only 2003–2015. The full reference is retained for later evaluation. Preparation requires a daily, finite, nonnegative reference over 2003–2020. |
| `param_ranges.csv`, `settings_calibration.txt`, `templates/settings_lisflood.xml` | Allowed parameter values, search settings and model bindings, including which maps substitute for each XML variable. |
| `preflight/settings/`, `smoke/settings/`, `manifest.json` | Default-parameter XML for diagnostics, a shorter smoke configuration, model version, dates, fixed values, seed, assumptions, channel and forcing audits, and hashes of prepared files. |

Preparation checks all forcing dates and spatial coordinates. For finite weather values it samples the first, middle and last days over the active cells. File hashes cover the copied prepared files and exclude symbolic links. These checks have a narrower scope than independent verification of the weather or continuous monitoring of the linked files.

## 3. Understand the clocks before reading a score

| Stage | Dates in the fresh profile | What the model or evaluator does |
|---|---|---|
| Climatological prerun | 2003–2020 | Use weather and the trial's parameters to establish storage/flux information for initialization. Stored water can depend on years of prior conditions. |
| Normal-run warm-up | 2003–2005 | Restart the simulation clock at January 2003 with initialized stores. Discard 1,096 days from scoring, including leap day in 2004. |
| Calibration | 2006–2015 | Compare simulated and GRRR daily flows. These years determine parameter selection. |
| Validation | 2016–2020 | Run the selected parameters through the full sequence and score these last five years separately. Water stored in December 2015 carries into January 2016. |

A prerun and a warm-up do different jobs. The first computes information needed to start a trial. The second lets that initialized trial evolve before its outlet flow counts toward the score. The standard fresh setup uses prerun end states for soil moisture and the lower-zone initialization sentinel `LZInitValue=-9999` for the model's steady-state calculation. The optional v5 path below changes deep-soil initialization. Both are retrospective experiments. The prerun uses validation-period **weather**. The validation-period **discharge** stays in the separate full-reference file until evaluation.

## 4. Check the water accounting before fitting parameters

`run_channel_diagnostic.py CASE prerun` or `run` reads the case XML and maps, runs LISFLOOD, and records what the model does. Its Python subclass calls the original initialization and daily update methods, then reads the model variables. The normal run writes `out/run/initial_budget.json` and one row per day in `out/run/water_budget.csv`. Each stage writes status and progress JSON and checks the model's Python source hashes before and after execution. The recorder assumes one outlet, with external inflow, water use, open-water evaporation module, transmission loss, lakes, reservoirs and split routing disabled. A budget for another configuration would need to include its additional flows. [Source](calibration/run_channel_diagnostic.py)

The recorder puts all terms in **millimetres over the catchment** so they can be added. For example, discharge in m³/s times seconds per day gives volume. Divide by catchment area in m² and multiply by 1,000 to get mm. It computes the daily residual as

```text
rain and snow input
− plant transpiration − soil evaporation − evaporation of intercepted rain
− groundwater loss − water leaving the outlet
− (water stored today − water stored yesterday)
= unexplained water for the day
```

A day with 10 mm of input, 2 mm returned to the air, 3 mm leaving the outlet, zero groundwater loss and a 5 mm storage increase balances exactly. A high simulated outlet flow can still balance if the model sends too little water to other destinations. **Budget closure and discharge accuracy answer different questions.**

`run_fresh_single_gauge.py` is the controller. Its `preflight` action runs the full-period prerun and normal diagnostic at **default** parameter values. The controller checks date coverage, finite budget values, one outlet, full channel coverage and effective surface fractions within 2 × 10⁻⁷ of one. To pass, the absolute net residual and the sum of absolute daily residuals must each be below 0.1% of total precipitation, and the worst day below 0.1 mm. Summing absolute errors catches errors of opposite sign that cancel over a year. The report is `preflight/budget_report.json`. [Source](calibration/run_fresh_single_gauge.py)

## 5. What the optimizer changes

For example, suppose a trial uses a lower-zone time constant of 100 days. The model translates that timescale into a daily release rate. A candidate using 200 days drains the same groundwater store more slowly, which can change flow weeks after a storm. Each candidate is evaluated through simulation because the effect also depends on rain, soil and the other six values.

A trial replaces seven placeholders in the model settings with one candidate set. These values apply to the single station catchment. A multiplier such as `CalChanMan1` scales an existing spatial map, so two cells can still have different roughness. The defaults and bounds come from the fresh preparer's parameter table. The default vector supports the diagnostic and gives a documented baseline.

| Parameter | Min / default / max | Physical meaning |
|---|---|---|
| UpperZoneTimeConstant | 0.01 / 10 / 40 days | Release timescale of the faster groundwater store. A longer timescale spreads release over more days. |
| LowerZoneTimeConstant | 40 / 100 / 730 days | Release timescale of deeper groundwater that sustains flow between rainfall events. |
| GwPercValue | 0.01 / 0.8 / 2 mm/day | Rate governing transfer from the upper groundwater store into the slower lower store. |
| LZThreshold | 0 / 10 / 30 mm | Storage threshold for lower-zone outflow. Water below this threshold is held back. |
| b_Xinanjiang | 0.01 / 0.5 / 5 | Shape parameter for how much of a cell contributes runoff as its soil wets up. |
| PowerPrefFlow | 0.5 / 4 / 8 | Exponent governing preferential flow, the fraction following faster pathways that bypass the ordinary soil infiltration route. |
| CalChanMan1 | 0.5 / 1 / 2 | Multiplier on main-channel Manning roughness. Roughness affects the travel time of routed water. |

`GwLoss=0` fixes groundwater loss out of the system because the profile has no supporting evidence for an external loss. `CalChanMan2=1`, `QSplitMult=2` and `adjust_Normal_Flood=0.8` are also fixed in the template. Split routing and reservoir simulation are disabled here. The fresh run starts without earlier optimizer history or previous fitted values. [Parameter definitions and preparation](calibration/prepare_fresh_single_gauge.py)

**How candidates compete.** The controller invokes the external LisCal `bin/CAL_6_CALIBRATION.py` for station 1. LisCal's DEAP evolutionary search represents each candidate as seven numbers scaled to the unit interval and maps these to the physical parameter ranges for simulation. It proposes offspring by blending parent values or perturbing values with Gaussian noise. After evaluating the new trials it selects survivors from parents and offspring together. Think of each fitness evaluation as an expensive call to the daily simulator. The fresh settings specify an initial population of 48, selection size 16, offspring size 32, seed `20261012`, and 6–16 generations. The improvement check compares the best score with three generations earlier using a tolerance of 0.003. Parallel workers evaluate trials, with one computation thread per worker. These costs explain why generating a parameter table or starting a launcher does not yet produce fitted parameters.

**What “best” means.** The objective is modified Kling–Gupta efficiency (KGE). Let `r` be daily correlation, `B` the simulated/reference mean ratio, and `G` the simulated/reference ratio of coefficients of variation (standard deviation divided by mean). Then `KGE = 1 − sqrt((r−1)² + (B−1)² + (G−1)²)`. A perfect match has all three components equal to one. A hydrograph can follow the day-to-day pattern and still systematically overpredict volume. KGE penalizes both effects. A KGE of 0.69 does **not** mean “69% of days correct.”

## 6. Run actions and the files that answer “what happened?”

From the repository root, the following illustrates the standard single-gauge handoff once the pipeline inputs, required environments and station CSV exist. Use a fresh destination for a new attempt. The preflight and search can be expensive.

```bash
region=regions/lev6_4061001260_single
ref="$region/GRRR/grrr_selected_2003_2020.csv"
run="$region/calibration/experiments/single_gauge_new_run"
python scripts/calibration/grrr_discharge_for_gauges.py --ids hybas_4120998630 --start 2003-01-01 --end 2020-12-31 --out "$ref"
python scripts/calibration/prepare_regenerated_single_gauge.py --reference "$ref" --out "$run"
python scripts/calibration/run_fresh_single_gauge.py "$run" start --workers 2
python scripts/calibration/run_fresh_single_gauge.py "$run" validate
```

| Action | Inputs and result |
|---|---|
| `preflight` | Runs or recognizes completed diagnostic stages and writes the full default-parameter budget report. |
| `check` | Reads prepared hashes and an already completed preflight and recomputes its budget verdict. A newly prepared run will report preflight pending. |
| `calibrate` | Requires a passing full-period budget, clean output directory and empty optimizer history. Starts LisCal and writes trial history in `catchments/1/paramsHistory.csv`. |
| `start` | Runs preflight and then calibration when the budget passes. Exclusive claim files protect an attempted run. `workflow_status.json` and `logs/` record the phase, processes and failures. A saved PID/status can outlive an interrupted process. |
| `validate` | Requires calibration completion. Skips the first three metadata rows of trial history, selects the row with maximum calibration KGE, checks parameter bounds and writes its full-precision values and trial ID under `selected_validation/`. Repeats the prerun and continuous normal run for those values. Writes budget and period-specific scores to `summary/selected_results.json`. |

**Read a real result.** The locally saved `calibration_4120998630_20261123_runtime2` experiment passed the selected-run budget. Its calibration KGE was **0.691** over 3,652 days. On the 1,827 withheld days, KGE was **0.622**. Mean simulated discharge was **132.45 m³/s**, compared with **106.56 m³/s** in GRRR. The validation component array is ordered as KGE, correlation, mean ratio, relative variability ratio, and sum of absolute daily discharge errors. Here correlation was **0.789** and the mean ratio was **1.243**. So the simulation followed much of the variation through time while averaging about **24% more flow** than the reference. That conclusion applies to this reach, reference and run. The JSON field `passed` refers to its budget test. [Saved result in this workspace](../regions/lev6_4061001260_single/calibration/experiments/calibration_4120998630_20261123_runtime2/summary/selected_results.json)

## Other entry points and why they exist

### Optional LISFLOOD 5 analytical initialization

1. `stage_liscal_v5.py SOURCE DESTINATION` copies a compatible LisCal checkout's `liscal/` and `bin/` into a new private directory. It updates the NumPy spelling `np.NaN` to `np.nan` and patches the XML generator to substitute `%ColdStart` separately for each stage. `provenance.json` contains source and patched Python hashes. [Source](calibration/stage_liscal_v5.py)
2. Make the staged LisCal importable (its root on `PYTHONPATH`) when calling `prepare_fresh_single_gauge.py --v5-cold-start` with corrected source maps. The regenerated wrapper calls the standard fresh preparer without forwarding this flag. In v5 mode each trial's prerun has `ColdStart=0` and excludes the first 1,096 days from average fluxes. Its normal run has `ColdStart=1` and uses its own prerun seepage maps and end states for analytical bottom-layer initialization. The manifest records the staged code path and hashes. [Fresh preparer](calibration/prepare_fresh_single_gauge.py)
3. `verify_v5_cold_start.py RUN` derives an isolated January 1–30, 2003 case from the preflight XML, sets numeric spin-up to zero for this short check, runs both stages and checks three prerun seepage maps for finite nonnegative values. It inspects the run log and checks the 30-day budget before writing `coldstart_check/verification.json`. This is a software compatibility check. Soil equilibrium and predictive skill require separate evidence. [Source](calibration/verify_v5_cold_start.py)
4. `launch_v5_calibration.py RUN --workers N` requires the v5 manifest flag, matching model version, intact inputs and passed verification. It claims the launch once, starts the ordinary `start` controller in a detached process, redirects output to `logs/workflow.log`, and writes its PID and command to `launch.json`. Validation is still a separate action. [Source](calibration/launch_v5_calibration.py)

### Several stations sharing the same river

If station A drains into station B, simulating all of B's catchment and also injecting A's entire discharge would count A's runoff twice. The multi-station workflow models the land **between** gauges for B and uses A's flow as an inlet. It needs verified upstream links and the correct station processing order.

- `prepare_catchment_inputs.py` assumes external LisCal steps CAL_1–3 have already supplied station records, links, masks and inlets for the Sankh study area. For each station it crops regional NetCDF inputs to the mask's bounding box. Its reusable `crop_nc` checks exact x/y coordinates, preserves attributes and copies time in 30-day blocks to limit memory. It repairs the clipped LDD, writes cell area, parent contributing area in m² and elevation, preserves upstream station IDs in full and cropped inlet maps, then invokes external `CAL_5_EXTRACT_STATION.py` to create station records. `preparation_manifest.json` reports dimensions and interstation area and flags placement as provisional. This path assumes 300 m cells. [Source](calibration/prepare_catchment_inputs.py)
- `run_workspace.py create` takes a prepared directory with the ordered station list, settings, station/observation tables, ranges, template and per-station inputs. It allocates `calibration_<basin>_<number>/`, links maps/station records and inlet maps, rewrites settings paths, and creates private writable output, cache, log and summary directories. Future upstream simulations can supply this run's downstream inflow series. `resolve` finds an explicit run, `CALIBRATION_RUN_DIR`, or the latest numbered workspace for the selected basin. Its `run_manifest.json` describes allocation. This allocator stops at a prepared workspace. [Source](calibration/run_workspace.py)

### Historical experiment on channel coverage

`prepare_channel_diagnostic.py --out DIR` expects a specific archived worktree, archived settings/parameter log and cached channel rasters. It prepares a **baseline** and a **corrected** case with the same historical parameters, weather and dates. The corrected case expands channel coverage, preserves original river-cell values, and estimates geometry elsewhere using resampled rasters and area relationships. Comparing their water budgets isolates the effect of changing the channel inputs. The older windows (2003–2008 prerun, normal run starting July 2011) and the rounded parameters recovered from a log belong to this comparison. `--add-fraction-case` rebuilds a third `corrected_fractions/` case, normalizing the four archived fractions by their sum and binding rice/irrigation to zero. The fresh workflow instead validates and preserves the newer four fractions. Outputs are linked maps, case XML and a manifest. Run each case's two stages with the diagnostic recorder described above. [Preparer](calibration/prepare_channel_diagnostic.py) · [Recorder](calibration/run_channel_diagnostic.py)

For the origin of the maps and daily weather used by every trial, see the [pipeline guide](PIPELINE.md). For environment installation and data access, see the [regeneration walkthrough](../reports/documentation/workflow/REGENERATE.md).
