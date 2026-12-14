"""Run the LISFLOOD input-preparation scripts in order.

Usage from the project folder:
    python scripts/pipeline/pipeline.py              # Prepare all inputs.
    python scripts/pipeline/pipeline.py --check      # List missing output files.
    python scripts/pipeline/pipeline.py --step topo  # Run one preparation step.
    python scripts/pipeline/pipeline.py --step plots # Render the regional input maps.

Each region uses regions/lev<level>_<basin-id>_<extent>/{roi,inputs,plots}.
Select it with LISFLOOD_BASIN_LEVEL, LISFLOOD_BASIN_ID and LISFLOOD_BASIN_EXTENT.

The steps below prepare terrain, land cover, soil, channels, gauges, weather,
leaf area, and evaporation inputs. This file does not run LISFLOOD calibration.
"""

import os
import sys
import subprocess
import argparse

import pipeline_config as cfg
from corestack_classes import ANNUAL_FRACTIONS, OTHER_CLASSES, ZERO_FRACTIONS
from soil_hydraulics import MAP_NAMES as SOIL_HYDRAULIC_MAPS

# Step definitions

STEPS = [
    ("roi",        "get_hydrobasins_roi.py"),
    ("topo",       "topographyMapsScript.py"),
    ("lulc",       "frac_lulc_preprocessing.py"),
    ("lulc_cover", "lulc_cover.py"),
    ("soil_depth", "soil_depth.py"),
    ("soil",       "soil_preprocessing.py"),
    ("chan",       "channels.py"),
    ("outlets",    "make_outlets.py"),
    ("plots",      "plot_input_maps.py"),
    ("meteo",      "meteo_forcing.py"),
    ("lai",        "lai_forcing.py"),
    ("lisvap_lat", "LisVap/generate_lat_nc.py"),
    ("lisvap_in",  "LisVap/meteo_lisvap_inputs.py"),
    ("lisvap_run", "LisVap/run_lisvap.py"),
]

# Output files checked after each step and when --check is used.
# These checks confirm that files exist; they do not check their contents.


# Build a list of NetCDF file paths from a folder and file names.
# Used below to keep the expected-output lists shorter.
def _nc(base, *names):
    paths = []
    for name in names:
        path = os.path.join(base, name + ".nc")
        paths.append(path)
    return paths

EXPECTED_OUTPUTS = {
    "roi": [os.path.splitext(cfg.ROI_SHAPEFILE)[0] + extension
            for extension in [".shp", ".shx", ".dbf", ".prj"]],
    "topo": _nc(cfg.DIR_MAPS, "area", "dem_300m", "ldd", "gradient", "elvstd") + [os.path.join(cfg.DIR_MAPS, "ldd.map")],
    "lulc": _nc(cfg.DIR_FRACTION, "fracwater", "fracsealed", "fracforest", "fracother",
                *ZERO_FRACTIONS, *[f"{n}_annual" for n in ANNUAL_FRACTIONS],
                *[f"fracother_class{c}" for c in OTHER_CLASSES]),
    "lulc_cover": _nc(cfg.DIR_TABLE2MAP,
                      "cropcoef_forest", "cropcoef_other",
                      "crgrnum_forest",  "crgrnum_other",
                      "mannings_forest", "mannings_other"),
    "soil_depth": _nc(cfg.DIR_TABLE2MAP,
                      "soildep1_forest", "soildep1_other",
                      "soildep2_forest", "soildep2_other",
                      "soildep3_forest", "soildep3_other"),
    "soil": _nc(cfg.DIR_SOILHYD, *SOIL_HYDRAULIC_MAPS),
    "chan": _nc(cfg.DIR_MAPS,
                 "chan", "changrad", "chanman", "chanleng",
                 "chanbw", "chans", "chanbnkf", "uparea") + [os.path.join(cfg.DIR_MAPS, "uparea.tif"), os.path.join(cfg.DIR_MAPS, "uparea.json")],
    "outlets": [os.path.join(cfg.BASE_DIR, "reportingStations", "outlets.nc")],
    "plots": [os.path.join(cfg.DIR_PLOTS, "input_maps.png")],
    "meteo": _nc(cfg.DIR_METEO, "pr", "ta"),
    "lai": [os.path.join(cfg.DIR_LAI_FOREST, "laif.nc"), os.path.join(cfg.DIR_LAI_OTHER, "laio.nc")],
    "lisvap_lat": _nc(cfg.DIR_MAPS, "lat"),
    "lisvap_in": _nc(cfg.DIR_METEO, "tn", "tx", "rg", "ws", "pd"),
    "lisvap_run": _nc(cfg.DIR_METEO, "et", "e0", "es"),
}

# Dependency check

STEP_DEPS = {
    "roi":    [],
    "topo":   ["roi"],
    "lulc":   ["topo"],
    "soil":   ["topo", "lulc", "soil_depth"],
    "soil_depth": ["topo", "lulc"],
    "lulc_cover": ["topo", "lulc"],
    "chan":   ["topo"],
    "outlets":["topo", "chan"],
    "plots": ["topo", "lulc", "soil_depth", "chan"],
    "meteo":  ["topo"],
    "lai":    ["topo", "lulc"],
}


# Find missing files from earlier steps needed by the requested step.
# Used by run_step() to stop before running a script without its required inputs.
def check_deps(step_name):
    missing = []
    for required_step in STEP_DEPS.get(step_name, []):
        for path in EXPECTED_OUTPUTS.get(required_step, []):
            if not os.path.exists(path):
                missing.append(path)
    return missing


# Separate a step's expected files into existing files and missing files.
# Used by run_step() after a script finishes and by print_status() for its report.
def check_outputs(step_name):
    present = []
    missing = []
    for path in EXPECTED_OUTPUTS.get(step_name, []):
        if os.path.exists(path):
            present.append(path)
        else:
            missing.append(path)
    return present, missing


# Runner

# Check the required inputs, run one preparation script, and check its outputs.
# Used by main() for --step and for the full pipeline. Return True on success.
# dry_run=True checks prerequisites and prints the script without running it;
# main() does not currently expose this option on the command line.
def run_step(step_name, script_file, dry_run=False):
    if step_name == "roi":
        present, missing = check_outputs("roi")
        if not missing and os.path.isfile(os.path.join(cfg.DIR_PLOTS, cfg.BASIN_NAME + ".png")):
            print(f"  ✔  Using existing basin boundary: {cfg.ROI_SHAPEFILE}")
            return True

    script = os.path.join(os.path.dirname(__file__), script_file)
    if not os.path.exists(script):
        print(f"  ✘  Script not found: {script}")
        return False

    missing_deps = check_deps(step_name)
    if missing_deps:
        print(f"  ✘  {step_name}: missing dependency outputs:")
        for path in missing_deps:
            print(f"       {path}")
        return False

    if dry_run:
        print(f"  (dry-run) would run: {script_file}")
        return True

    print(f"\n{'═'*62}")
    print(f"  ▶  Running step: {step_name}  ({script_file})")
    print(f"{'═'*62}\n")

    result = subprocess.run([sys.executable, script], check=False)
    if result.returncode != 0:
        print(f"\n  ✘  {step_name} FAILED (exit code {result.returncode})")
        return False

    # Post-step output check
    present, missing = check_outputs(step_name)
    if missing:
        print(f"\n  ⚠  {step_name} completed but {len(missing)} output(s) missing:")
        for path in missing:
            print(f"       {path}")
    else:
        print(f"\n  ✔  {step_name}: all {len(present)} outputs verified")
    return len(missing) == 0


# Output status report

# Print the basin settings and count the existing/missing files for each step.
# Used by main() for --check and after running the full pipeline.
def print_status():
    crs = cfg.TARGET_CRS or "Auto-detected"
    print(f"\n{'═'*62}")
    print(f"  LISFLOOD Pipeline Status")
    print(f"  ROI  : {cfg.ROI_SHAPEFILE}")
    print(f"  CRS  : {crs}  |  {cfg.RESOLUTION_M}m")
    print(f"{'═'*62}")

    total_present = 0
    total_missing = 0
    for step_name, _ in STEPS:
        present, missing = check_outputs(step_name)
        if not missing:
            status = "✔"
        elif present:
            status = "⚠"
        else:
            status = "✘"

        total = len(present) + len(missing)
        if total > 0:
            label = f"{len(present)}/{total} outputs"
        else:
            label = "no outputs tracked"
        print(f"  {status}  {step_name:<6}  {label}")
        for path in missing:
            print(f"           missing: {os.path.relpath(path)}")
        total_present += len(present)
        total_missing += len(missing)

    print(f"\n  Total: {total_present} present, {total_missing} missing")
    print(f"{'═'*62}\n")


# Entry point

# Read command-line options and choose what the pipeline should do.
# Called when this file is run directly. It prepares folders, checks files,
# or runs the preparation scripts in order.
def main():
    # Create input folders used by the preparation scripts.
    folders = [
        *(os.path.join(cfg.REGION_DIR, name) for name in ("outputs", "calibration", "GRRR", "reports", "plots", "roi")),
        cfg.DIR_MAPS,
        cfg.DIR_FRACTION,
        cfg.DIR_SOILHYD,
        cfg.DIR_TABLE2MAP,
        cfg.DIR_METEO,
        cfg.DIR_LAI_FOREST,
        cfg.DIR_LAI_OTHER,
        cfg.DIR_RAW,
    ]
    for folder in folders:
        os.makedirs(folder, exist_ok=True)

    parser = argparse.ArgumentParser(description="LISFLOOD data-prep pipeline runner")
    parser.add_argument(
        "--check", action="store_true",
        help="Show output status without running preparation scripts",
    )
    step_names = []
    for step_name, script_file in STEPS:
        step_names.append(step_name)
    parser.add_argument(
        "--step", metavar="NAME",
        help="Run one step: " + " ".join(step_names),
    )
    args = parser.parse_args()

    crs = cfg.TARGET_CRS or "Auto-detected"

    if args.check:
        print_status()
        return

    # Run only the requested step. Its earlier inputs must already exist.
    if args.step:
        step_map = {}
        for step_name, script_file in STEPS:
            step_map[step_name] = script_file

        if args.step not in step_map:
            print(f"Unknown step '{args.step}'. Choose from: {', '.join(step_map)}")
            sys.exit(1)

        success = run_step(args.step, step_map[args.step])
        if success:
            sys.exit(0)
        sys.exit(1)

    # With no option, run every step and stop at the first failure.
    print(f"\n{'═'*62}")
    print(f"  LISFLOOD Pipeline  |  ROI: {os.path.basename(cfg.ROI_SHAPEFILE)}")
    print(f"  CRS: {crs}  |  {cfg.RESOLUTION_M}m")
    print(f"{'═'*62}")

    failed_step = None
    for step_name, script_file in STEPS:
        success = run_step(step_name, script_file)
        if not success:
            failed_step = step_name
            print(f"\n  Stopping pipeline — {step_name} failed.")
            break

    print_status()

    if failed_step is None:
        print("  ★  Input preparation complete.\n")
    else:
        print(f"  ✘  Pipeline stopped at step: {failed_step}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
