"""Generate 25 hydraulic maps for the three actual LISFLOOD soil-depth layers.

Tóth et al. (2015), as tabulated in the JRC static-map guide; SoilGrids v2
mean predictors at all six source depths. See soil_hydraulics.py for equations.
No legacy 0-60/60-200 cm composites are used. Run --help for paths/offline use.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds

import pipeline_config as cfg
from corestack_classes import read_fractions
from utils import ee_export_tiled, gdal_convert_netcdf, log
from soil_depth import read_aligned, warp
from soil_hydraulics import (DEPTHS, DIVISORS, MAP_NAMES, METHOD_URL, METHOD_VERSION,
                             PAPER_DOI, PARAMETERS, UNITS, depth_average, toth,
                             weighted_mean)

NODATA = -9999.
ASSET_PREFIX = "projects/soilgrids-isric/"
EXPORT_SCALE_M = 250.


def grid_key(grid):
    text = json.dumps([str(grid["crs"]), list(grid["transform"]), grid["width"], grid["height"]])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def source_paths(raw, grid):
    # Separate genuine GEE GeoTIFFs from the superseded array-based cache and
    # from the old 0-60/60-200 cm predictor composites.
    directory = Path(raw) / f"soilgrids_v2_geotiff_{EXPORT_SCALE_M:g}m" / grid_key(grid)
    return {p: directory / f"{p}_mean.tif" for p in DIVISORS}


def export_metadata(property_name, grid):
    return dict(asset=ASSET_PREFIX+property_name+"_mean", model_grid_key=grid_key(grid),
                band_names=[f"{property_name}_{d}_mean" for d in DEPTHS],
                format="GEE GeoTIFF", exporter="utils.ee_export_tiled",
                export_crs=str(grid["crs"]), export_scale_m=EXPORT_SCALE_M,
                resampling="nearest (Earth Engine default); no predictor averaging",
                source_statistic="mean")


def source_records(paths):
    records = {}
    for p, path in paths.items():
        metadata = json.loads(path.with_suffix(".json").read_text())
        with rasterio.open(path) as src:
            records[p] = dict(path=str(path), sha256=file_hash(path),
                              export_metadata=metadata,
                              cache_transform=list(src.transform)[:6], cache_crs=src.crs.to_wkt())
    return records


def fetch_sources(paths, grid, project, offline=False):
    """Use the same GEE GeoTIFF exporter as the other preparation scripts.

    Export all six depth bands, using nearest sampling at 250 m in the model
    CRS. Earth Engine writes the source TIFFs; no pixel-array reconstruction or
    DNS override is used. Complete GeoTIFF caches can be used offline.
    """
    missing = [p for p, path in paths.items()
               if not path.exists() or not path.with_suffix(".json").exists()]
    if not missing:
        return dict(method="cached GEE GeoTIFFs; no network")
    if offline:
        raise FileNotFoundError("Missing GEE GeoTIFF cache: " + ", ".join(missing))
    download_sources(paths, grid, project, missing)
    return dict(method="GEE GeoTIFF via utils.ee_export_tiled",
                crs=str(grid["crs"]), scale_m=EXPORT_SCALE_M)


def download_sources(paths, grid, project, missing):
    """Download server-created GeoTIFFs in the model CRS, as other scripts do."""
    import ee
    ee.Initialize(project=project)
    crs = rasterio.crs.CRS.from_user_input(grid["crs"])
    if not crs.is_projected or crs.linear_units != "metre":
        raise ValueError("Soil exports require a projected model CRS in metres")
    left, bottom, right, top = rasterio.transform.array_bounds(
        grid["height"], grid["width"], grid["transform"])
    region = ee.Geometry.Rectangle([left-2000, bottom-2000, right+2000, top+2000],
                                   proj=str(crs), geodesic=False)
    for p in missing:
        path = paths[p]
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata = export_metadata(p, grid)
        image = (ee.Image(metadata["asset"]).select(metadata["band_names"])
                 .unmask(NODATA).toFloat())
        log(f"Downloading {p}: six depth bands as GEE GeoTIFF, {EXPORT_SCALE_M:g} m, {crs}")
        partial = path.with_suffix(".partial.tif")
        ee_export_tiled(image, str(partial), EXPORT_SCALE_M, crs, region)
        # Read-only validation; do not recreate the downloaded source TIFF.
        with rasterio.open(partial) as src:
            if (src.count != 6 or src.crs != crs or src.transform.b or src.transform.d
                    or not np.allclose(src.res, EXPORT_SCALE_M)):
                raise ValueError(f"{p}: GEE export has unexpected bands, CRS or pixel size")
        partial.replace(path)
        sidecar = path.with_suffix(".partial.json")
        sidecar.write_text(json.dumps(metadata, indent=2)+"\n")
        sidecar.replace(path.with_suffix(".json"))


def load_sources(paths, grid):
    raw, source_grid = {}, None
    for p, path in paths.items():
        metadata = json.loads(path.with_suffix(".json").read_text())
        if metadata != export_metadata(p, grid):
            raise ValueError(f"{path}: cache export metadata mismatch")
        with rasterio.open(path) as src:
            if src.count != 6:
                raise ValueError(f"{path}: expected all six SoilGrids depth bands")
            # GEE TIFFs need not include band descriptions. The exact requested
            # band order is retained in the sidecar, without modifying the TIFF.
            if any(src.descriptions) and src.descriptions != tuple(metadata["band_names"]):
                raise ValueError(f"{path}: unexpected band descriptions")
            if src.crs != rasterio.crs.CRS.from_user_input(grid["crs"]) or not np.allclose(src.res, EXPORT_SCALE_M):
                raise ValueError(f"{path}: unexpected export grid")
            current = dict(crs=src.crs, transform=src.transform, width=src.width, height=src.height)
            bounds = rasterio.transform.array_bounds(grid["height"], grid["width"], grid["transform"])
            left, bottom, right, top = transform_bounds(grid["crs"], src.crs, *bounds, densify_pts=21)
            if (src.bounds.left > left or src.bounds.bottom > bottom
                    or src.bounds.right < right or src.bounds.top < top):
                raise ValueError(f"{path}: source cache does not cover the model grid")
            if source_grid is not None and current != source_grid:
                raise ValueError(f"{path}: source grids differ")
            source_grid = current
            values = src.read(masked=True).astype("float64").filled(np.nan)
            values[values == NODATA] = np.nan
            raw[p] = values / DIVISORS[p]
    return raw, source_grid


def fill_property_group(group, domain):
    """Nearest valid in-basin parameter tuple; no zero/independent-mean fallback."""
    from scipy.ndimage import distance_transform_edt
    valid = domain & np.logical_and.reduce([np.isfinite(group[p]) for p in PARAMETERS])
    missing = domain & ~valid
    if not valid.any():
        raise ValueError("No valid hydraulic profile in the basin; cannot fill missing cells")
    if missing.any():
        indices = distance_transform_edt(~valid, return_distances=False, return_indices=True)
        for p in PARAMETERS:
            arr = group[p].copy()
            arr[missing] = arr[tuple(i[missing] for i in indices)]
            group[p] = arr
    return int(missing.sum())


def validate_group(group, domain):
    for p, arr in group.items():
        if not np.all(np.isfinite(arr[domain]) & (arr[domain] > 0)):
            raise ValueError(f"{p}: nonpositive or missing in-basin values")
    if np.any(group["thetas"][domain] >= 1) or np.any(group["thetar"][domain] >= group["thetas"][domain]):
        raise ValueError("Require 0 < ThetaRes < ThetaSat < 1")
    if np.any(group["alpha"][domain] > .05500001) or np.any(group["lambda"][domain] > .42000001):
        raise ValueError("Alpha/lambda exceeds documented cap")


def build_maps(raw, native, grid, domain, depths, fractions):
    """PTFs -> actual depth overlaps -> cover-weighted horizontal averages.

    The six existing depth TIFFs and surface fractions are model-grid products.
    Nearest sampling onto the exported 250 m working grid retains their values; this
    is an explicit spatial approximation, not recovered subcell soil depths or
    source-resolution forest cover. Layer 3 is combined by vegetated area.
    """
    source_props, counts = toth(raw["clay"], raw["silt"], raw["bdod"], raw["soc"],
                                raw["phh2o"], raw["cec"],
                                (np.arange(6) < 3)[:, None, None])
    weights = {c: warp(fractions["frac"+c], grid, native, Resampling.nearest)
               for c in ("forest", "other")}
    profiles = {}
    extrapolated = {}
    for cover in ("forest", "other"):
        start = np.zeros((native["height"], native["width"]))
        for layer in (1, 2, 3):
            thickness = warp(depths[f"soildep{layer}_{cover}"], grid, native, Resampling.nearest)
            profiles[layer, cover] = {p: depth_average(source_props[p], start, thickness)
                                      for p in PARAMETERS}
            extrapolated[f"layer{layer}_{cover}"] = int(np.sum(
                (weights[cover] > 0) & np.isfinite(start+thickness) & (start+thickness > 2000)))
            start = start + thickness

    def horizontal(group, weight):
        # A single mask ensures all properties use the same source support.
        valid = np.logical_and.reduce([np.isfinite(group[p]) for p in PARAMETERS])
        weight = np.where(valid & np.isfinite(weight) & (weight > 0), weight, 0.)
        denominator = warp(weight, native, grid, Resampling.average)
        result = {}
        for p in PARAMETERS:
            numerator = warp(np.where(weight > 0, np.nan_to_num(group[p])*weight, 0.),
                             native, grid, Resampling.average)
            result[p] = np.divide(numerator, denominator, out=np.full(domain.shape, np.nan),
                                   where=denominator > 0)
        return result

    maps, filled = {}, {}
    for layer in (1, 2):
        for cover in ("forest", "other"):
            group = horizontal(profiles[layer, cover], weights[cover])
            # Absent-cover maps need finite placeholders: use the same cover's
            # depth interval without cover weighting. Active fractions stay zero.
            fallback = horizontal(profiles[layer, cover], np.ones_like(weights[cover]))
            absent = domain & (fractions["frac"+cover] == 0)
            for p in PARAMETERS:
                group[p] = np.where(absent, fallback[p], group[p])
            filled[f"layer{layer}_{cover}"] = fill_property_group(group, domain)
            validate_group(group, domain)
            maps.update({f"{p}{layer}_{cover}": group[p] for p in PARAMETERS})

    bottom = {p: weighted_mean([profiles[3, c][p] for c in ("forest", "other")],
                               [weights[c] for c in ("forest", "other")]) for p in PARAMETERS}
    group = horizontal(bottom, weights["forest"]+weights["other"])
    # Water/sealed-only cells use a finite other-profile placeholder.
    fallback = horizontal(profiles[3, "other"], np.ones_like(weights["other"]))
    absent = domain & ((fractions["fracforest"]+fractions["fracother"]) == 0)
    for p in PARAMETERS:
        group[p] = np.where(absent, fallback[p], group[p])
    filled["layer3_shared"] = fill_property_group(group, domain)
    validate_group(group, domain)
    maps.update({p+"3": group[p] for p in PARAMETERS})
    return maps, dict(source_hurdles_and_caps=counts, nearest_filled_cells=filled,
                      exported_profiles_extending_below_2m=extrapolated)


def run(args):
    import netCDF4
    with rasterio.open(args.area) as src:
        grid = src.profile.copy()
        domain = src.read(1, masked=True).filled(0) > 0
    if not domain.any():
        raise ValueError("Empty model domain")
    depths = {f"soildep{layer}_{cover}": read_aligned(args.depths / f"soildep{layer}_{cover}.tif", grid)
              for layer in (1, 2, 3) for cover in ("forest", "other")}
    for name, arr in depths.items():
        if not np.all(np.isfinite(arr[domain]) & (arr[domain] >= 50-1e-4)):
            raise ValueError(f"{name}: requires finite depth >= 50 mm throughout the basin")
        if name.startswith("soildep1_") and not np.allclose(arr[domain], 50):
            raise ValueError(f"{name}: LISFLOOD surface layer must be 50 mm")
        depths[name] = np.where(domain, arr, np.nan)
    fractions = read_fractions(args.fractions, grid, domain)
    fractions = {p: np.where(domain, a, np.nan) for p, a in fractions.items()}
    paths = source_paths(args.raw, grid)
    source_download = fetch_sources(paths, grid, args.project, args.offline)
    raw, native = load_sources(paths, grid)
    maps, diagnostics = build_maps(raw, native, grid, domain, depths, fractions)
    assert set(maps) == set(MAP_NAMES)
    args.output.mkdir(parents=True, exist_ok=True)
    existing = [p for p in args.output.iterdir() if p.is_file()
                and (p.suffix in (".tif", ".nc") or p.name == "soil_hydraulic_provenance.json")]
    if any(p.is_symlink() for p in existing):
        raise ValueError("Refusing to overwrite symlinked hydraulic products")
    stats = {}
    with tempfile.TemporaryDirectory(prefix=".hydraulics-", dir=args.output) as temporary:
        staging = Path(temporary)
        for name, arr in maps.items():
            parameter = next(p for p in PARAMETERS if name.startswith(p))
            tif, nc = staging / f"{name}.tif", staging / f"{name}.nc"
            profile = dict(driver="GTiff", width=grid["width"], height=grid["height"],
                           crs=grid["crs"], transform=grid["transform"], count=1,
                           dtype="float32", nodata=NODATA, compress="lzw")
            with rasterio.open(tif, "w", **profile) as dst:
                dst.write(np.where(domain, arr, NODATA).astype("float32"), 1)
                dst.update_tags(method=METHOD_VERSION, reference=METHOD_URL, units=UNITS[parameter])
            if not gdal_convert_netcdf(str(tif), str(nc)):
                raise RuntimeError(f"NetCDF conversion failed: {name}")
            with netCDF4.Dataset(nc, "r+") as ds:
                ds.soil_hydraulic_method = METHOD_VERSION
                ds.reference = METHOD_URL
                ds.paper_doi = PAPER_DOI
                ds["Band1"].units = UNITS[parameter]
                ds["Band1"].long_name = name
            stats[name] = dict(min=float(arr[domain].min()), mean=float(arr[domain].mean()),
                               max=float(arr[domain].max()), units=UNITS[parameter])
        report = dict(method=METHOD_VERSION, reference=METHOD_URL, paper=PAPER_DOI,
                      generated_utc=datetime.now(timezone.utc).isoformat(),
                      source_statistic="mean for all six predictors (Earth Engine assets)",
                      source_depths_cm=list(DEPTHS), source_unit_divisors=DIVISORS,
                      source_files=source_records(paths),
                      depth_files={name: dict(path=str(args.depths/f"{name}.tif"),
                                             sha256=file_hash(args.depths/f"{name}.tif")) for name in depths},
                      area_sha256=file_hash(args.area),
                      fraction_files={name: dict(path=str(args.fractions/f"{name}.tif"),
                                                 sha256=file_hash(args.fractions/f"{name}.tif")) for name in fractions},
                      source_download=source_download,
                      code_sha256={name: file_hash(Path(__file__).with_name(name))
                                   for name in ("soil_preprocessing.py", "soil_hydraulics.py", "utils.py")},
                      spatial_method="GEE GeoTIFF export with nearest sampling at 250 m in the model CRS; PTF at each source depth on the exported working grid; nearest sampling of model-grid depths/fractions; overlap-weighted depth means, then cover-weighted area resampling to the model grid.",
                      shared_layer3="Area-weighted forest/other bottom profiles using each cover's actual boundaries; no vegetated fraction uses other-profile placeholder.",
                      absent_cover="Use that cover's depth profile without cover weighting for unused maps.",
                      below_2m="Extend the deepest (100-200 cm) hydraulic values below 200 cm.",
                      gap_fill="Nearest valid in-basin five-parameter tuple, per output profile; fail if no valid tuple exists.",
                      limitations=["Model-grid depths/fractions cannot recover native subcell variation.",
                                   "All predictors use means; JRC's example specifies median bulk density.",
                                   "GEE nearest-samples all predictors onto a common 250 m grid in the model CRS before PTF evaluation; this is source-grid reprojection, not predictor averaging.",
                                   "Arithmetic hydraulic means follow the JRC recipe; no fitted effective conductivity upscaling."],
                      cells=int(domain.sum()), diagnostics=diagnostics, maps=stats)
        (staging/"soil_hydraulic_provenance.json").write_text(json.dumps(report, indent=2)+"\n")
        if existing:
            # Keep archives outside maps/: calibration preparation recursively
            # discovers NetCDF inputs and flattens their names.
            backup = args.raw / "soilhyd_archive" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup.mkdir(parents=True)
            for path in existing:
                path.rename(backup/path.name)
            log(f"Previous hydraulic products preserved in {backup}")
        for path in staging.iterdir():
            path.replace(args.output/path.name)
    log(f"Generated {len(maps)} three-layer hydraulic maps in {args.output}")
    print(json.dumps(diagnostics, indent=2))
    return 0


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--area", type=Path, default=Path(cfg.AREA_TIF))
    p.add_argument("--depths", type=Path, default=Path(cfg.DIR_TABLE2MAP))
    p.add_argument("--fractions", type=Path, default=Path(cfg.DIR_FRACTION))
    p.add_argument("--raw", type=Path, default=Path(cfg.DIR_RAW))
    p.add_argument("--output", type=Path, default=Path(cfg.DIR_SOILHYD))
    p.add_argument("--project", default=cfg.GEE_PROJECT)
    p.add_argument("--offline", action="store_true", help="Require per-depth GEE GeoTIFF caches; no network")
    return p


if __name__ == "__main__":
    raise SystemExit(run(parser().parse_args()))
