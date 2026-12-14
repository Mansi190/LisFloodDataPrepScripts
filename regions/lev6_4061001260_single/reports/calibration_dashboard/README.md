# Sankh calibration results dashboard

Open `dist/index.html` in a browser and keep the entire `dist` folder together. The newest cataloged experiment opens first. Choose an experiment and, for a multi-station run, a gauge. The browser address records the selection and active tab.

**Historical comparison** pairs the selected calibration with another experiment at the same gauge. Both scores are recalculated from the saved daily flows on their common dates after checking the reference values. The November experiment also includes the original September–November input-change record.

**Data & methods** contains the selected station’s provenance and downloads. Snapshot JSON includes the validation series when available. Candidate history and maps appear when archived. GRRR is modeled reference discharge. A blank validation score means that no held-out result is available in that snapshot.

## Archived experiments

- September original-mask run. The selected daily simulation survives in the October dashboard snapshot at Git revision `3a2fe83`. Its optimizer trial ID and selected parameters are unavailable.
- October basin-wide routing and land-cover correction. The archived single-gauge snapshot contains 560 evaluations and the selected calibration hydrograph.
- October regenerated five-gauge experiment. The second launch has verified trial discharge at all five stations.
- November calibration run. The optimizer selected trial `10_11` from 368 evaluations. Calibration KGE was 0.6911 in 2006–2015 and validation KGE was 0.6221 in 2016–2020.
- December nested five-gauge experiment. The saved snapshot contains verified trial discharge for four stations. Gauge 4121001150 has no scored trial at capture.

## Publishing results

Each exporter uses the run’s owning ROI and writes to `regions/<roi>/reports/calibration_dashboard/dist/`. An explicit `--out` selects a separate export destination.

The fresh single-gauge runner publishes after calibration and again after validation. To publish manually or retry, run the following from the repository root in the calibration Python environment.

```sh
python reports/results/scripts/export_dashboard.py RUN_DIRECTORY --title "Experiment name" --date YYYY-MM-DD
```

An optional `--maps-dir` accepts GloFAS comparison PNGs for the selected fit, named after each fitted parameter. For nested GRRR station workspaces, publish or refresh the saved stations with this command.

```sh
python reports/results/scripts/export_station_dashboard.py RUN_DIRECTORY --title "Experiment name" --date YYYY-MM-DD
```

Use distinct run directory names for distinct experiments. Each export places its results under `dist/runs/<run>/<gauge>/<revision>/` and updates `dist/catalog.js` after the bundle has been written. A later export of the same run and gauge updates its catalog entry. The standalone files alongside `index.html` from the original November export remain available at their original paths. Publish the catalog and its referenced bundles along with the UI when distributing updates.

## Refreshing calibration summaries

Run `python reports/results/scripts/export_calibration_summary.py --region regions/lev6_4061001260_single` from the repository root
after archiving new trial outputs. The overview uses optimizer scores and counts where
available and falls back to the published snapshots. Median trial durations use the
timestamps of each scored trial's pre-run settings and discharge output. Keep those
timestamps when archiving trial files. For an unfinished station, the recorded span runs
from the earliest matched trial's settings timestamp to the latest matched discharge
timestamp.
