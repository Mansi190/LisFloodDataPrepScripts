"""Extract a HydroBASINS study-area shapefile (any level, any basin) for LISFLOOD.

Downloads WWF/HydroATLAS Basins from Google Earth Engine.
Reads the basin settings from pipeline_config.py and saves the boundary at
pipeline_config.ROI_SHAPEFILE. The pipeline then uses that file automatically.

Run from the repo root, in your usual prep env (needs `ee` + `geemap`, and GEE auth):
    python scripts/pipeline/get_hydrobasins_roi.py

Choose BASIN_ID, BASIN_LEVEL and BASIN_EXTENT in pipeline_config.py.
"single" downloads one basin; "catchment" merges all basins upstream of it.
Existing complete downloads are reused. Use --force to download again.
For exploration, use --point LONGITUDE LATITUDE or --hybas-id ID.
Command-line overrides affect this download only; they do not edit the config.

Notes:
  * Output CRS is WGS84 (EPSG:4326); the topography step reprojects the ROI to UTM itself.
  * "catchment" walks the NEXT_DOWN topology within the target's major basin (MAIN_BAS). Very
    large rivers (e.g. Ganga at level 12) can be slow to union server-side; pick a coarser LEVEL
    or a smaller sub-basin if it times out.
"""
import argparse
import os
import sys
from pathlib import Path

import ee
import geemap
import pipeline_config as cfg

# ----------------------------- CONFIG -----------------------------
GEE_PROJECT = cfg.GEE_PROJECT
LEVEL = cfg.BASIN_LEVEL
EXTENT = cfg.BASIN_EXTENT
HYBAS_ID = cfg.BASIN_ID
POINT_LONLAT = None
OUTPUT_DIR = cfg.BASIN_OUTPUT_DIR

# HydroATLAS carries ~295 attributes per basin; a shapefile caps at 255 fields, so the
# "single" export must be trimmed to the topology/area columns before download.
KEEP_FIELDS = ["HYBAS_ID", "NEXT_DOWN", "NEXT_SINK", "MAIN_BAS",
               "DIST_SINK", "DIST_MAIN", "SUB_AREA", "UP_AREA", "PFAF_ID"]
# ------------------------------------------------------------------


# What: Load the HydroATLAS basins for the chosen level.
# How: Build the Earth Engine dataset name, using two digits for the level.
# Where needed: main() uses this collection to find and export the study area.
def basins_fc(level):
    dataset_name = f"WWF/HydroATLAS/v1/Basins/level{level:02d}"
    return ee.FeatureCollection(dataset_name)


# What: Find the selected basin and the major river basin it belongs to.
# How: Filter by HYBAS_ID or by the point, then read HYBAS_ID and MAIN_BAS.
# Where needed: main() needs these IDs for the output name and upstream search.
def find_target(basins):
    if HYBAS_ID is not None:
        target = basins.filter(ee.Filter.eq("HYBAS_ID", HYBAS_ID)).first()
    elif POINT_LONLAT is not None:
        point = ee.Geometry.Point(POINT_LONLAT)
        target = basins.filterBounds(point).first()
    else:
        raise SystemExit("Set exactly one of POINT_LONLAT or HYBAS_ID (the other must be None).")

    info = ee.Feature(target).toDictionary(["HYBAS_ID", "MAIN_BAS"]).getInfo()
    if not info or "HYBAS_ID" not in info:
        raise SystemExit("No basin found for the given selector at this level.")
    target_id = int(info["HYBAS_ID"])
    main_basin_id = int(info["MAIN_BAS"])
    return target_id, main_basin_id


# What: Find all basins that drain into the target, including the target itself.
# How: Read NEXT_DOWN links within the same major basin and follow them upstream.
# Where needed: main() calls this only when EXTENT is "catchment".
def upstream_ids(basins, target_id, main_bas):
    same_basin = basins.filter(ee.Filter.eq("MAIN_BAS", main_bas))
    basin_ids = same_basin.aggregate_array("HYBAS_ID").getInfo()
    downstream_ids = same_basin.aggregate_array("NEXT_DOWN").getInfo()

    # For each downstream basin, list the basins that flow directly into it.
    upstream_basins = {}
    for basin_id, downstream_id in zip(basin_ids, downstream_ids):
        basin_id = int(basin_id)
        downstream_id = int(downstream_id)
        if downstream_id not in upstream_basins:
            upstream_basins[downstream_id] = []
        upstream_basins[downstream_id].append(basin_id)

    selected_ids = set()
    basins_to_check = [target_id]
    while basins_to_check:
        basin_id = basins_to_check.pop()
        if basin_id in selected_ids:
            continue
        selected_ids.add(basin_id)
        basins_to_check.extend(upstream_basins.get(basin_id, []))
    return sorted(selected_ids)


# What: Make a preview of the exported study area.
# How: Add the project folder to Python's search path and call the plotting script.
# Where needed: main() calls this after downloading the shapefile.
def visualize(shp_path, level, mode, plot_dir):
    project_folder = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(project_folder))
    from reports.inputs.scripts.plot_roi import visualize as render
    return render(shp_path, level, mode, POINT_LONLAT, plot_dir=plot_dir)


# What: Choose the output path and check whether the boundary is already saved.
# How: Name it using level, basin ID and extent; check all four required files.
# Where needed: main() uses this before downloading and after the export.
def boundary_path(target_id):
    name = f"hydrobasins_roi_lev{LEVEL}_{target_id}"
    if EXTENT == "catchment":
        name += "_catchment"
    path = os.path.join(OUTPUT_DIR, name, name + ".shp")
    file_base = os.path.splitext(path)[0]
    complete = True
    for extension in [".shp", ".shx", ".dbf", ".prj"]:
        if not os.path.isfile(file_base + extension):
            complete = False
    return path, complete


# What: Download the chosen basin or its full upstream catchment as a shapefile.
# How: Read options, connect to Earth Engine, select basins, export, and plot them.
# Where needed: The block at the end calls this when this script is run directly.
# The exported shapefile can then be used as pipeline_config.ROI_SHAPEFILE.
def main():
    global LEVEL, EXTENT, HYBAS_ID, POINT_LONLAT, OUTPUT_DIR, GEE_PROJECT
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--hybas-id', type=int)
    selection.add_argument('--point', type=float, nargs=2, metavar=('LON', 'LAT'))
    parser.add_argument('--level', type=int, choices=range(1, 13), default=LEVEL)
    parser.add_argument('--extent', choices=['single', 'catchment'], default=EXTENT)
    parser.add_argument('--project', default=GEE_PROJECT)
    parser.add_argument('--output-dir', help='Override the regional ROI directory')
    parser.add_argument('--force', action='store_true', help='Download again even if files exist')
    args = parser.parse_args()
    LEVEL = args.level
    EXTENT = args.extent
    HYBAS_ID = cfg.BASIN_ID
    POINT_LONLAT = args.point
    if args.hybas_id is not None:
        HYBAS_ID = args.hybas_id
    if POINT_LONLAT is not None:
        HYBAS_ID = None
    GEE_PROJECT = args.project
    OUTPUT_DIR = args.output_dir or os.path.join(cfg.region_directory(HYBAS_ID, LEVEL, EXTENT), "roi")
    if not 1 <= LEVEL <= 12:
        parser.error('BASIN_LEVEL must be between 1 and 12.')
    if EXTENT not in ['single', 'catchment']:
        parser.error('BASIN_EXTENT must be "single" or "catchment".')
    if HYBAS_ID is None and POINT_LONLAT is None:
        parser.error('Set BASIN_ID in pipeline_config.py or supply --point.')
    if POINT_LONLAT is not None:
        longitude, latitude = POINT_LONLAT
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            parser.error('Point must be a valid longitude and latitude in degrees.')

    def preview(path, target_id):
        regional_plots = Path(cfg.region_directory(target_id, LEVEL, EXTENT)) / "plots"
        plot_dir = Path(args.output_dir) / "plots" if args.output_dir else regional_plots
        png = plot_dir / (Path(path).stem + ".png")
        if args.force or not png.is_file():
            visualize(path, LEVEL, EXTENT, plot_dir)

    # With an ID, we can reuse the boundary without contacting Earth Engine.
    if HYBAS_ID is not None:
        out_shp, complete = boundary_path(HYBAS_ID)
        if complete and not args.force:
            preview(out_shp, HYBAS_ID)
            print('Using existing boundary:', out_shp)
            return
    ee.Initialize(project=GEE_PROJECT)
    basins = basins_fc(LEVEL)

    target_id, main_bas = find_target(basins)
    if args.output_dir is None:
        OUTPUT_DIR = os.path.join(cfg.region_directory(target_id, LEVEL, EXTENT), "roi")
    print(f"target HYBAS_ID={target_id}  MAIN_BAS={main_bas}  level={LEVEL}")

    out_shp, complete = boundary_path(target_id)
    if complete and not args.force:
        preview(out_shp, target_id)
        print('Using existing boundary:', out_shp)
        return
    os.makedirs(os.path.dirname(out_shp), exist_ok=True)

    if EXTENT == "single":
        selected_basins = basins.filter(ee.Filter.eq("HYBAS_ID", target_id))
        selected_basins = selected_basins.select(KEEP_FIELDS)
        print("mode: single HydroBASINS unit")
    elif EXTENT == "catchment":
        ids = upstream_ids(basins, target_id, main_bas)
        print(f"mode: upstream catchment — merging {len(ids)} sub-basins")
        selected_basins = basins.filter(ee.Filter.inList("HYBAS_ID", ids))
        selected_basins = selected_basins.union(ee.ErrorMargin(1))
    else:
        raise SystemExit('EXTENT must be "single" or "catchment".')

    print("Downloading ->", out_shp)
    geemap.ee_export_vector(selected_basins, filename=out_shp)
    out_shp, complete = boundary_path(target_id)
    if not complete:
        raise SystemExit('Boundary download is incomplete. Check the Earth Engine export messages.')

    try:
        preview(out_shp, target_id)
    except Exception as error:
        print(f"(visualization skipped: {error})")

    if os.path.abspath(out_shp) == os.path.abspath(cfg.ROI_SHAPEFILE):
        print('Done. The pipeline will use this boundary automatically.')
    else:
        print(f'To use this basin in the pipeline, set BASIN_ID={target_id}, '
              f'BASIN_LEVEL={LEVEL}, BASIN_EXTENT="{EXTENT}", and '
              f'BASIN_OUTPUT_DIR="{OUTPUT_DIR}" in pipeline_config.py.')


if __name__ == "__main__":
    main()
