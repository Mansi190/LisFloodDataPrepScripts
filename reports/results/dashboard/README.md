# Calibration results dashboard

This folder contains a saved, interactive LISFLOOD calibration dashboard and its downloadable results.

## View the dashboard

Download or clone this repository, then open `dist/index.html` in a web browser. Keep the entire `dist` folder together so the charts, images, and downloads remain available. GitHub displays HTML source rather than running the dashboard directly.

## Snapshot and limitations

- Run: `single_gauge_4120998630_20261012_v2`
- Captured: **18 October 2026, 12:28:50 IST**
- Reference gauge: `hybas_4120998630`
- Reference discharge: **GRRR modeled discharge**, not independent gauge measurements
- Calibration is marked complete in the saved snapshot.
- Held-out validation results are **not present** in the snapshot.

This is a historical snapshot. Labels such as “current” refer to this saved run, not the latest calibration performed in the project. Some presentation text may describe an earlier progress state; `dist/snapshot.json` records the exported state.

## Included results

- `dist/index.html`: calibration results, discharge charts, parameter values, and previous/current comparisons
- `dist/snapshot.json`: exported calibration data and provenance
- `dist/daily_comparison.csv`: daily discharge comparison
- `dist/candidate_history.csv`: calibration candidate history
- `dist/previous_current_comparison.csv`: previous/current comparison data
- `dist/research.html` and `dist/research-downloads/`: supporting regional research and parameter comparisons

The dashboard is exported by `../scripts/export_dashboard.py`. Refreshing requires the original run and supporting inputs; this folder alone does not contain the complete simulation workspace.
