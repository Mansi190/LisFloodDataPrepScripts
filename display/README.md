# Displays

All plotting scripts and their generated figures live here:

```text
display/
  inputs/
    scripts/       # Input maps, ROI, gauges, inflow and reference discharge
    generated/     # Figures, grouped by input type
  calibration/
    scripts/       # Calibration comparisons and diagnostic reports
    generated/     # Figures and derived CSV/JSON tables, grouped by run
  outputs/
    scripts/       # Model-output maps, time series and animations
    generated/     # Figures grouped by variable category or animation run
  shared/          # Renderer shared by input and output displays
  lisflood_outputs_reference.html
  manifest.js      # Created by the HTML renderers
```

Run from the repository root using the Python environment with the relevant plotting dependencies:

```sh
python display/inputs/scripts/generate_html_plots.py
python display/outputs/scripts/generate_html_plots.py
python display/outputs/scripts/generate_html_plots.py --scope all
python display/outputs/scripts/animate_output.py outputs/warm/dis.nc
python display/inputs/scripts/plot_grrr_discharge.py --input Calibration/grrr_selected_2003_2020.csv
```

The HTML renderers support `--force` and `--watch`. Each preserves the other renderer's manifest entries; run them sequentially. Open `lisflood_outputs_reference.html` after rendering. The shared HTML reference and its Markdown sources stay at this level because they describe both inputs and outputs.

Preparation scripts still produce model inputs in their existing data folders. Their plotting helpers now live in `inputs/scripts/` and save figures in `inputs/generated/`. Explicit `--out` arguments on standalone plots override the default destination.

Calibration displays retain their original analytical assumptions: `plot_simulated_vs_observed.py` is the legacy five-station comparison; `analyze_channel_diagnostic.py` is the paired fixed-parameter channel experiment; `diagnose_inputs.py` reads the archived single-gauge diagnosis. They are not automatic dashboards for the fresh calibration. `run_cal8_nolatex.py <settings_file> <station>` writes completed-calibration products into a run/station subfolder here.

Raw simulation files, calibration checkpoints, preflight budgets and operational status reports remain in their run directories. Existing finished display reports and derived tables have been moved here. `migration_paths.json` records the old and new locations.

More renderer details: [display documentation](../scripts/docs/display.md).
