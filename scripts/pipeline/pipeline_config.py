"""Shared settings for the LISFLOOD input preparation scripts.

Change the settings below to choose the basin, grid size, folders and dates.
Other pipeline scripts import this file to use the same settings.
Run topographyMapsScript.py first to create the grid and elevation maps.
"""

import os
from pathlib import Path

# Google Earth Engine project: used by topography, land-cover, soil, channel,
# weather, LAI, and inflow scripts when downloading data.
# Use the GEE_PROJECT environment variable if it is set; otherwise use this ID.
GEE_PROJECT = os.environ.get("GEE_PROJECT", "gssha-480613")

# Project folder: used by the paths below, pipeline.py, make_inflow.py,
# and LisVap/run_lisvap.py.
# Go up from this file to pipeline/, then scripts/, then the project folder.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Choose the basin here. The downloader and pipeline use these same settings.
# Use the ID for the chosen HydroBASINS level (1 to 12).
# "single" downloads one polygon; "catchment" includes all upstream basins.
BASIN_ID = int(os.environ.get("LISFLOOD_BASIN_ID", "4061001260"))
BASIN_LEVEL = int(os.environ.get("LISFLOOD_BASIN_LEVEL", "6"))
BASIN_EXTENT = os.environ.get("LISFLOOD_BASIN_EXTENT", "single")


def region_directory(basin_id, level, extent):
    """Each HydroBASINS selection owns its inputs, boundary and plots."""
    return os.path.join(REPO_ROOT, "regions", f"lev{level}_{basin_id}_{extent}")


REGION_DIR = region_directory(BASIN_ID, BASIN_LEVEL, BASIN_EXTENT)


def region_for_path(path):
    """Use the ROI owning a file, or the configured ROI for external files."""
    regions = Path(REPO_ROOT) / "regions"
    source = Path(path).resolve()
    for parent in (source, *source.parents):
        if parent.parent == regions:
            return parent
    return Path(REGION_DIR)


BASIN_OUTPUT_DIR = os.path.join(REGION_DIR, "roi")
DIR_PLOTS = os.path.join(REGION_DIR, "plots")

# Build the boundary path automatically. Keep catchment downloads separate
# because their boundary can differ from the single-basin boundary.
BASIN_NAME = f"hydrobasins_roi_lev{BASIN_LEVEL}_{BASIN_ID}"
if BASIN_EXTENT == "catchment":
    BASIN_NAME += "_catchment"

# Used by the downloader, topography, resolve_centroid(), inflow, and pipeline.
ROI_SHAPEFILE = os.path.join(
    BASIN_OUTPUT_DIR, BASIN_NAME, BASIN_NAME + ".shp",
)

# Missing-data value: used by soil, vegetation-cover, weather, LisVap-input,
# and LAI scripts for cells outside the basin or with missing/invalid data.
NODATA = -9999

# Cell size in metres: used by topography, land-cover, soil, channel, LAI,
# and LisVap-input scripts; pipeline.py also displays it.
RESOLUTION_M = 300

# Coordinate system: used by resolve_crs() for topographyMapsScript.py and
# make_inflow.py; pipeline.py also displays this setting.
# CRS means coordinate reference system. It tells us how map coordinates work.
# The pipeline converts the basin's latitude/longitude coordinates (WGS84)
# to UTM coordinates in metres to build the model grid.
# None chooses a UTM system from the basin location. UTM uses metres.
# To choose a system yourself, enter a value such as "EPSG:32645".
TARGET_CRS = None

# Prepared-input folders: pipeline.py creates/checks these folders and files.
# Each comment below also names the scripts that use that path.
# Parent input folder: used by make_outlets.py and both inflow preparers,
# as well as the folder definitions below.
BASE_DIR = os.environ.get("LISFLOOD_INPUT_DIR", os.path.join(REGION_DIR, "inputs"))
# Grid and terrain maps: used by topography, channel, outlet,
# and latitude-map scripts.
DIR_MAPS = os.path.join(BASE_DIR, "maps")

# Land-cover fractions: used by land-cover, soil, soil-depth, vegetation-cover,
# and LAI scripts.
DIR_FRACTION = os.path.join(DIR_MAPS, "fraction")
# Soil hydraulic maps: written by soil_preprocessing.py.
DIR_SOILHYD = os.path.join(DIR_MAPS, "soilhyd")
# Vegetation and soil-depth maps: written by lulc_cover.py
# and soil_depth.py.
DIR_TABLE2MAP = os.path.join(DIR_MAPS, "table2map")
# Weather and evaporation inputs: used by meteo_forcing.py
# and LisVap/meteo_lisvap_inputs.py.
DIR_METEO = os.path.join(BASE_DIR, "meteo")
# Leaf-area folder: used by lai_forcing.py and the paths below.
DIR_LAI = os.path.join(BASE_DIR, "lai")
# Forest leaf-area maps: written by lai_forcing.py.
DIR_LAI_FOREST = os.path.join(DIR_LAI, "forest")
# Other-vegetation leaf-area maps: written by lai_forcing.py.
DIR_LAI_OTHER = os.path.join(DIR_LAI, "other")
# Source downloads and temporary maps: used by topography, land-cover, soil,
# soil-depth, channel, weather, LAI, outlet, and make_inflow.py scripts.
DIR_RAW = os.path.join(BASE_DIR, "raw")

# Gauge search distance in metres: used by make_outlets.py when the station
# CSV supplies an upstream drainage area. It compares drainage areas to choose
# a suitable model cell. The search is square, so corners can be farther away.
# Without an upstream area, that script uses a fixed two-cell search instead.
GAUGE_SNAP_DIST_M = 5000

# Weather data dates
# These dates are shared by three input-preparation scripts:
# - meteo_forcing.py: prepares rainfall and temperature data.
# - LisVap/meteo_lisvap_inputs.py: prepares weather data for evaporation.
# - lai_forcing.py: selects satellite leaf-area data used to build
#   the seasonal LAI maps that repeat each year.
# Calibration dates and GRRR discharge selection are set separately.
# Prepare one continuous dataset. Each model settings XML selects the dates
# needed for its own run, including the period used to settle initial storage.
# Starting in 2003 also keeps the full period within the available MODIS LAI data.
FORCING_START = "2003-01-01"
FORCING_END = "2020-12-31"


# Soil hydraulics uses all six native SoilGrids depths (soil_hydraulics.py)
# and the six soildep{1,2,3}_{forest,other} thickness maps in DIR_TABLE2MAP.
# No fixed 0-60/60-200 cm composites are used.

# Shared map paths
# Basin mask and grid: written by topographyMapsScript.py; read by land-cover,
# soil, soil-depth, vegetation-cover, channel, weather, LAI, and LisVap scripts.
# area.tif identifies basin cells and defines their size, position, and CRS.
# It does not tell us whether a cell is forest, cropland, water, or another class.
AREA_TIF = os.path.join(DIR_MAPS, "area.tif")

# Land-cover classes: read by soil_preprocessing.py and
# lulc_cover.py to identify valid land-cover cells.
# lulc.tif stores land-cover classes on the same grid as area.tif.
# The two files contain different information and cannot replace each other.
LULC_ALIGNED = os.path.join(DIR_FRACTION, "lulc.tif")


# Used by topographyMapsScript.py and make_inflow.py.
# Return the coordinate system used to build the model grid.
# Use TARGET_CRS when it is set. Otherwise, choose the UTM zone from the
# basin centre and use the code for the northern or southern hemisphere.
def resolve_crs():
    if TARGET_CRS:
        return TARGET_CRS

    latitude, longitude = resolve_centroid()
    zone = int((longitude + 180) // 6) + 1

    if latitude >= 0:
        epsg_code = 32600 + zone
    else:
        epsg_code = 32700 + zone

    return f"EPSG:{epsg_code}"


# Used by resolve_crs() to choose a UTM zone.
# Return the basin's centre as (latitude, longitude) in WGS84 degrees.
# Read the boundary, convert its coordinates to WGS84, and find the centre
# of the combined shapes. Return (0.0, 0.0) if the file is missing or unreadable.
def resolve_centroid():
    if not os.path.exists(ROI_SHAPEFILE):
        return 0.0, 0.0

    try:
        import geopandas as gpd

        basin = gpd.read_file(ROI_SHAPEFILE)
        if basin.crs is None or basin.crs.to_epsg() != 4326:
            basin = basin.to_crs("EPSG:4326")

        centre = basin.geometry.unary_union.centroid
        latitude = float(centre.y)
        longitude = float(centre.x)
        return latitude, longitude
    except Exception:
        return 0.0, 0.0
