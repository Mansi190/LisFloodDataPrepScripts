# Calibration workspace

For a new clone, follow [Regenerate inputs](../docs/REGENERATE.md). That guide
prepares the fresh single-gauge 4120998630 profile from remote-source inputs.
The multi-station workspace commands below require shared inputs already prepared
locally; those data and run folders are intentionally excluded from Git.

Prepared inputs are shared in `Calibration/`. Starting calibration creates
`calibration_{HYBAS_ID}_{run_number}/` inside this folder. Run numbers increase
independently for each ROI, beginning at 1. The HYBAS ID is read from
`ROI_SHAPEFILE` in `scripts/pipeline/pipeline_config.py`; for custom filenames,
set `CALIBRATION_HYBAS_ID` or pass `--hybas-id`.

```text
Calibration/
  catchments/<station>/maps/       # shared prepared maps and forcing
  catchments/<station>/station/    # shared extracted station records
  catchments/<station>/inflow/     # shared prepared inlet maps
  stations*.csv                    # shared station metadata
  observed_discharges.csv          # shared discharge reference
  param_ranges.csv
  templates/
  settings_calibration.txt         # preparation settings and run defaults
  calibration_4061001260_1/
    settings_calibration.txt       # resolved settings for this run
    CatchmentsToProcess.txt        # station order for this run
    run_manifest.json             # ROI, run number, input source and status
    catchments/<station>/
      maps/ -> shared inputs
      station/ -> shared inputs
      inflow/                     # inlet link; generated cropped map and chanq.tss
      settings/                   # generated LISFLOOD XML
      out/                        # simulations and optimizer outputs
      ...                         # histories, checkpoints and diagnostics
    logs/
    summary/
    temp/
    cache/
```

Inputs are referenced by links; large datasets are never copied into run folders.
LisCal regenerates `inflow_cut.map` within each run because its resampling step
writes that file. Upstream `chanq.tss` is also run-specific and uses upstream
results from the same run. Keep prepared inputs unchanged while a run is active.
Past runs continue to reference the shared inputs rather than immutable snapshots.

## Starting calibration

With a compatible LISFLOOD/PCRaster environment:

```bash
bash Calibration/run_full_calibration.sh
# Or launch in a detached session:
python Calibration/launch_detached.py
```

Both launchers allocate a new run automatically. `LISCAL`, `LISFLOOD_PYTHON` and
`NCPUS` can override the sibling LisCal checkout, Python executable and workers
(default 6). Each station completes CAL_6 then CAL_7 before the next station starts.
The existing order is 4, 3, 2, 1, 5, so upstream results are ready for downstream runs.
Optional CAL_8 plotting remains deferred; review [FOLLOW_UP.md](FOLLOW_UP.md).

To inspect a workspace before executing it:

```bash
python Calibration/run_workspace.py create
bash Calibration/run_full_calibration.sh --run-dir Calibration/calibration_4061001260_2
```

Replace the example path with the path printed by `create`. A workspace can only
be started once; a new run starts with empty outputs and fresh optimizer history.
Use `--prepared-dir /path/to/prepared/Calibration` to reference a different prepared
input set. Its `preparation_manifest.json` HYBAS ID must match if present.

Logs live inside the run: `logs/full_calibration.log` and
`logs/cal6_station_<id>.log`, `logs/cal7_station_<id>.log`. Detached-launcher errors
are recorded in `logs/launcher.log`; the live PID is in `logs/calibration.pid`.
The manifest records completion or failure. Run folders are excluded from Git.

Plot a specific run (omit `--run-dir` to use the latest run for the configured ROI):

```bash
python display/calibration/scripts/plot_simulated_vs_observed.py --run-dir Calibration/calibration_4061001260_1
```

Plots and aligned daily CSVs go into that run's `summary/discharge_comparison/`.
The preparation scripts continue to operate on the shared inputs in `Calibration/`.
They do not start calibration. Reprepare shared inputs only after active runs finish.

## Current prepared input set

Basin: 4061001260. The five calibration station IDs are 1–5, with direct upstream
stations 2/3/4 feeding station 1, and station 1 feeding station 5. Gauge placement
is provisional; see `gauge_placement_audit.csv` and [FOLLOW_UP.md](FOLLOW_UP.md).

Forcing spans 2003–2020, daily, with a 2003–2008 prerun. Station records span
2004–2020 and use the existing 2012-07-02 split. The discharge reference in
`observed_discharges.csv` is **modelled GRRR reanalysis, not measured observations**.
Its source is
`gs://flood-forecasting/hydrologic_predictions/model_id_8583a5c2_v0/reanalysis/streamflow.zarr`.

The completed existing calibration is retained as `calibration_4061001260_1`.
Its historical logs/XML retain the original recorded paths. Shared prepared inputs
remain in place. Subsequent starts allocate run 2, 3, and so on.

## Moving the workspace

Copy the entire `Calibration/` tree including the shared inputs and relative links
(e.g. `rsync -a`), plus the repository source and sibling `lisflood-calibration`.
Activate the destination LISFLOOD environment and run `Calibration/rebase_paths.py`
to update source settings. New runs resolve their settings against the destination
paths automatically. Historical run settings may still contain recorded source paths.
The local scientific environment used Python 3.10, NumPy 1.26.4, pandas 1.5.3,
PCRaster 4.4.2, liscal 1.1.0 (`141e1767d9b3d8b04a5d74804e1b71b2c4775b6c`),
and LISFLOOD 4.3.1.
