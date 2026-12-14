
# 01 · Model grid and topography

How the basin polygon and elevation data become the grid, terrain and drainage maps used by the LISFLOOD preparation pipeline.

This chapter documents the current source code and audits the existing basin files. It does not regenerate model inputs or establish that historical files were produced by the current code revision. The full study-area grid and the smaller gauge catchment used for calibration are different domains.

Snapshot generated 2026-11-03T10:47:06.371252+00:00. The builder reads inputs only; it does not change a calibration or regenerate terrain.


## At a glance

| Property | Current basin |
| --- | --- |
| Grid | 314 columns × 504 rows |
| Resolution | 300 × 300 m |
| CRS | EPSG:32645 |
| Active cells | 77,779 |
| Modelled raster area | 7,000.11 km² |
| Corner origin | E 180,900 m; N 2,586,300 m |

The stored polygon has HYBAS_ID [4061001260] and a projected geometry area of 6,913.91 km². The raster area above counts full included cells; these two areas are not expected to be identical.


## Sources

- [HydroATLAS / HydroBASINS boundary](https://developers.google.com/earth-engine/datasets/catalog/WWF_HydroATLAS_v1_Basins_level06): Configured polygon: regions/lev6_4061001260_single/roi/hydrobasins_roi_lev6_4061001260/hydrobasins_roi_lev6_4061001260.shp. The download script uses WWF/HydroATLAS/v1/Basins/level06 and selects HYBAS_ID 4061001260. Verify attributes in the stored polygon, rather than relying on a basin name.

- [NASA / USGS SRTMGL1 version 3](https://developers.google.com/earth-engine/datasets/catalog/USGS_SRTMGL1_003): Earth Engine asset USGS/SRTMGL1_003; elevation in metres, nominal 1 arc-second (about 30 m). The mission acquired data in February 2000. The product includes void filling; it is not a current-year elevation survey. Our export is projected at 30 m with a 2 km buffer.

- [JRC: topography definitions and drainage guidance](https://ec-jrc.github.io/lisflood-code/4_Static-Maps_topography/): Defines drainage direction, terrain gradient, elevation variability and upstream area. Advises checking and repairing drainage at the domain boundary. The local processing choices below are implemented by this repository and are not an assertion of exact equivalence to a published global dataset.


## From sources to model files

1. Read the configured boundary; reproject to the target projected CRS. With TARGET_CRS=None, the configuration derives a UTM zone from the polygon centroid.

2. Rasterize the boundary at 30 m; resample to the configured 300 m grid; retain cells whose resampled value is positive. The aligned origin, extent and cell size define area.tif.

3. Export buffered SRTM elevation at 30 m and cache it. Condition it using fill_pits → fill_depressions → resolve_flats. Derive fine-grid D8 directions and accumulation with pysheds.

4. Average conditioned elevation to the master grid. Derive D8 gradient and sub-grid elevation standard deviation.

5. Trace dominant fine-grid paths to assign coarse PCRaster LDD codes and an estimated within-cell flow-path length. This array-index tracing has an alignment assumption requiring review.

6. Write GeoTIFFs and NetCDFs. Subsequent calibration preparation crops the selected gauge catchment, repairs its LDD and creates its own masksmall.map. Inspect the experiment bindings to identify the files actually read.


## Map previews and distributions

![Six terrain map previews with separate scales](assets/grid_topography_maps.png)

![Four terrain value distributions](assets/grid_topography_distributions.png)


## Input inventory

| File stem | Role | Units | TIFF / NC |
| --- | --- | --- | --- |
| area | Direct input | Boolean: 1 active, 0 outside | present / present |
| dem_30m | Intermediate | m | present / present |
| dem_300m | Derived terrain / pipeline dependency | m | present / present |
| gradient | Direct input | m/m (dimensionless) | present / present |
| elvstd | Direct input | m | present / present |
| ldd | Direct input; repaired for calibration | PCRaster categorical codes 1–9 | present / present |
| chanleng_300m | Intermediate for channel-length input | m | present / absent |


## area · Model domain and master grid

**Meaning and model use:** Identifies active basin cells and defines the spatial template for all coarse inputs. Each included cell contributes its full model area.

**Source / dependencies:** Configured basin polygon; RESOLUTION_M=300; target CRS from pipeline_config.resolve_crs().

**LISFLOOD binding:** MaskMap; basin area.nc is replaced by a cropped masksmall.map in calibration.

**Generation steps**

1. gdal_rasterize burns 1 inside the polygon at 30 m with target-aligned pixels (-tap). Zero is both initialization and nodata.
2. gdalwarp uses average resampling to 300 m with -tap. area.tif is 1 wherever the result is positive.
3. Every downstream coarse raster inherits this transform, CRS, shape and active domain.

```text
area = 1 if resampled boundary value > 0; otherwise 0. Model area = active-cell count × 300 × 300 m².
```

**Assumptions and limitations:** This is a 30 m sampled inclusion rule, not exact polygon intersection or GDAL all_touched rasterization. Boundary cells are represented as whole 300 m cells. Because zeros are nodata, the cached area_fraction.tif is not a trustworthy fractional-area product; its valid values are all 1.

**Missing data and fallbacks:** Outside cells are zero/nodata. Empty or incorrect geometry is not a valid domain. The area conversion does not preserve a fractional weight for boundary cells.

**Validation to perform:** Positive active count; projected metre-based grid; expected transform/resolution; binary active values; polygon identity. Compare raster area with polygon area as a diagnostic, not an equality requirement.


### Current-file evidence

| Check / statistic | Observed |
| --- | --- |
| Statistics over | active basin |
| Valid cells | 77,779 |
| Minimum / mean / maximum | 1 / 1 / 1 |
| Grid matches master | yes |
| Unmasked nonfinite values | 0 |
| File modified (UTC) | 2026-09-01T15:37:52+00:00 |
| netcdf values match | yes |
| netcdf mask matches | yes |
| netcdf coordinates match | yes |
| netcdf y descending | yes |
| NetCDF units attribute | not recorded; units above are semantic definitions |
| Outside-domain cells carrying values | 0 |

**Files and implementation**

- [area.tif](../../../../regions/lev6_4061001260_single/inputs/maps/area.tif)
- [area.nc](../../../../regions/lev6_4061001260_single/inputs/maps/area.nc)
- [scripts/pipeline/topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) — reproject_shapefile; rasterize_watershed
- [scripts/pipeline/pipeline_config.py](../../../../scripts/pipeline/pipeline_config.py) — resolve_crs; resolve_centroid


## dem_30m · Conditioned fine-resolution elevation

**Meaning and model use:** Fine-resolution terrain after hydrological conditioning. Its rectangular buffered extent differs from area.tif.

**Source / dependencies:** raw/topo_raw_gee_30m.tif, exported from USGS/SRTMGL1_003.

**LISFLOOD binding:** No direct elevation binding identified in the current calibration template; this raster supplies terrain derivation.

**Generation steps**

1. Read the buffered raster with pysheds.
2. Fill single-cell pits, fill depressions and resolve flats in that order.
3. Derive D8 flow directions and accumulation from the conditioned surface; save the conditioned DEM using the raw raster transform.

```text
DEM_conditioned = resolve_flats(fill_depressions(fill_pits(DEM_raw))).
```

**Assumptions and limitations:** Conditioning can alter elevations, including genuine closed depressions. This is a hydrological modelling surface, not an unmodified survey. Projected 30 m sampling does not imply 30 m vertical accuracy.

**Missing data and fallbacks:** The saved conditioned DEM translates the raw nodata sentinel to -9999. It retains the buffered rectangle instead of applying the basin mask. The script does not perform a separate explicit source-void audit.

**Validation to perform:** Expected 30 m resolution and CRS; source metadata; finite valid values. A different shape/extent from the master grid is intentional.


### Current-file evidence

| Check / statistic | Observed |
| --- | --- |
| Statistics over | buffered fine raster valid pixels |
| Valid cells | 16,939,676 |
| Minimum / mean / maximum | 167 / 519.151 / 1,155 |
| Grid matches master | no |
| Unmasked nonfinite values | 0 |
| File modified (UTC) | 2026-09-01T15:40:06+00:00 |
| netcdf values match | yes |
| netcdf mask matches | yes |
| netcdf coordinates match | yes |
| netcdf y descending | yes |
| NetCDF units attribute | not recorded; units above are semantic definitions |

**Files and implementation**

- [dem_30m.tif](../../../../regions/lev6_4061001260_single/inputs/maps/dem_30m.tif)
- [dem_30m.nc](../../../../regions/lev6_4061001260_single/inputs/maps/dem_30m.nc)
- [scripts/pipeline/utils.py](../../../../scripts/pipeline/utils.py) — condition_dem
- [scripts/pipeline/topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) — compute_and_download_gee_topo; process_local_topo


## dem_300m · Model-grid mean elevation

**Meaning and model use:** Mean conditioned elevation represented by each model cell.

**Source / dependencies:** Conditioned 30 m DEM and the area.tif template.

**LISFLOOD binding:** No direct DEM binding identified in the active calibration template; other preparation steps and plots use this terrain product.

**Generation steps**

1. Reproject conditioned elevation to the exact master transform and dimensions with average resampling.
2. Apply the active basin mask and write dem_300m.tif/.nc.

```text
DEM300 = area-overlap-weighted average of valid conditioned elevations contributing to the coarse cell.
```

**Assumptions and limitations:** The average smooths peaks and valleys. It differs from a cell-centre sample and from averaging the original, unconditioned SRTM.

**Missing data and fallbacks:** Ignore source nodata during resampling; write -9999 outside the domain. There is no additional mean-elevation gap-fill rule in this function.

**Validation to perform:** Master-grid identity, finite values in active cells, matching TIFF/NetCDF values and masks, descending NetCDF y coordinates.


### Current-file evidence

| Check / statistic | Observed |
| --- | --- |
| Statistics over | active basin |
| Valid cells | 77,779 |
| Minimum / mean / maximum | 176.901 / 540.088 / 1,107.53 |
| Grid matches master | yes |
| Unmasked nonfinite values | 0 |
| File modified (UTC) | 2026-09-01T15:40:07+00:00 |
| netcdf values match | yes |
| netcdf mask matches | yes |
| netcdf coordinates match | yes |
| netcdf y descending | yes |
| NetCDF units attribute | not recorded; units above are semantic definitions |
| Outside-domain cells carrying values | 0 |

**Files and implementation**

- [dem_300m.tif](../../../../regions/lev6_4061001260_single/inputs/maps/dem_300m.tif)
- [dem_300m.nc](../../../../regions/lev6_4061001260_single/inputs/maps/dem_300m.nc)
- [scripts/pipeline/topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) — process_local_topo
- [scripts/pipeline/utils.py](../../../../scripts/pipeline/utils.py) — reproject_to_grid; gdal_convert_netcdf


## gradient · Terrain slope gradient

**Meaning and model use:** Steepest downhill slope toward one of eight neighbouring coarse cells; used for surface routing. It is not a slope angle in degrees.

**Source / dependencies:** The averaged coarse DEM, before its final basin masking.

**LISFLOOD binding:** Grad → maps/gradient; the current model template also sets GradMin=0.001.

**Generation steps**

1. For each of the eight neighbours, divide elevation drop by cell-centre distance: 300 m orthogonally, 300√2 m diagonally.
2. Take the largest nonnegative downhill gradient.
3. Replace nonpositive or NaN results with 1e-5; then apply the basin mask. Positive results smaller than 1e-5 are retained.

```text
g = max(0, max_neighbours((z_cell − z_neighbour) / distance)); if g ≤ 0 or NaN, set g = 1e-5.
```

**Assumptions and limitations:** Derived at coarse resolution and not constrained to the upscaled LDD path. The script's 1e-5 replacement is not a universal minimum for positive slopes. GradMin in model settings is a separate runtime control.

**Missing data and fallbacks:** NaN/nonpositive gradient is replaced with 1e-5, potentially concealing problematic terrain; outside cells are -9999.

**Validation to perform:** All active values finite and positive; correct units and grid; TIFF/NetCDF equality. Positivity alone does not validate the terrain source.


### Current-file evidence

| Check / statistic | Observed |
| --- | --- |
| Statistics over | active basin |
| Valid cells | 77,779 |
| Minimum / mean / maximum | 5.08626e-08 / 0.0493256 / 0.5017 |
| Grid matches master | yes |
| Unmasked nonfinite values | 0 |
| File modified (UTC) | 2026-09-01T15:40:07+00:00 |
| netcdf values match | yes |
| netcdf mask matches | yes |
| netcdf coordinates match | yes |
| netcdf y descending | yes |
| NetCDF units attribute | not recorded; units above are semantic definitions |
| Outside-domain cells carrying values | 0 |

**Files and implementation**

- [gradient.tif](../../../../regions/lev6_4061001260_single/inputs/maps/gradient.tif)
- [gradient.nc](../../../../regions/lev6_4061001260_single/inputs/maps/gradient.nc)
- [scripts/pipeline/topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) — calc_d8_gradient; process_local_topo


## elvstd · Within-cell elevation variability

**Meaning and model use:** Standard deviation of fine-scale elevation within each coarse cell, used by LISFLOOD's sub-grid snow calculations.

**Source / dependencies:** Conditioned DEM, bilinearly resampled onto a 30 m grid nested exactly inside area.tif.

**LISFLOOD binding:** ElevationStD → maps/elvstd in the active calibration template. The generic pipeline-generated template uses ElevStdev; confirm the settings actually being run.

**Generation steps**

1. Create a nested fine grid using the master transform scaled by 1/10.
2. Reproject conditioned elevation onto it with bilinear resampling.
3. Reshape into 10×10 subpixel blocks and calculate np.nanstd over the two within-cell axes (population standard deviation).
4. Replace negative or NaN results with zero and apply the basin mask.

```text
σz = sqrt(mean((z − mean(z))²)) over valid fine pixels in the model cell; ddof=0.
```

**Assumptions and limitations:** Variability is based on the conditioned, interpolated elevation surface. Interpolation and conditioning affect the estimate. Zero can mean genuinely flat terrain or the script's fallback for invalid blocks.

**Missing data and fallbacks:** NaNs are ignored within blocks; wholly invalid blocks ultimately become zero. Outside cells are -9999.

**Validation to perform:** Finite and nonnegative active values, master-grid alignment, TIFF/NetCDF equality. Review zero-valued cells when diagnosing source gaps.


### Current-file evidence

| Check / statistic | Observed |
| --- | --- |
| Statistics over | active basin |
| Valid cells | 77,779 |
| Minimum / mean / maximum | 2.59399e-05 / 7.22623 / 74.662 |
| Grid matches master | yes |
| Unmasked nonfinite values | 0 |
| File modified (UTC) | 2026-09-01T15:40:07+00:00 |
| netcdf values match | yes |
| netcdf mask matches | yes |
| netcdf coordinates match | yes |
| netcdf y descending | yes |
| NetCDF units attribute | not recorded; units above are semantic definitions |
| Outside-domain cells carrying values | 0 |

**Files and implementation**

- [elvstd.tif](../../../../regions/lev6_4061001260_single/inputs/maps/elvstd.tif)
- [elvstd.nc](../../../../regions/lev6_4061001260_single/inputs/maps/elvstd.nc)
- [scripts/pipeline/topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) — process_local_topo


## ldd · Local drainage direction

**Meaning and model use:** Connects model cells into a drainage graph. Code 5 indicates a pit/terminal cell; other codes specify a neighbour.

**Source / dependencies:** Fine-grid D8 directions, fine-grid accumulation and the coarse basin mask.

**LISFLOOD binding:** Ldd → maps/ldd; calibration preparation applies PCRaster lddrepair to its cropped network.

**Generation steps**

1. For each active coarse array block, select the fine pixel with maximum accumulation.
2. Trace that pixel downstream until the path enters another coarse block; convert its row/column displacement to the PCRaster code.
3. Assign code 5 if the block has no usable accumulation, the fine direction is invalid, tracing leaves the fine raster, or the downstream trace exceeds 400 steps.
4. Write 255 outside the basin. Cropping and repair are later calibration-preparation steps, not proof that the basin LDD was already topologically closed.

```text
PCRaster neighbourhood: NW=7, N=8, NE=9; W=4, pit=5, E=6; SW=1, S=2, SE=3.
```

**Assumptions and limitations:** Dominant-path tracing is inspired by network upscaling; it is not evidence of exact implementation of a published Yamazaki algorithm. compute_ldd_snapped uses array blocks and does not transform fine indices to the master origin. Its caller supplies buffered arrays: this spatial assumption requires review.

**Missing data and fallbacks:** Outside-domain nodata=255. In-domain fallback code 5 is a real terminal and must not be treated as harmless missing data.

**Validation to perform:** Grid identity, codes 1–9, counts of pits and directions leaving the active mask. A full drainage validation also requires cycle, connectivity, outlet and contributing-area checks on the actual repaired calibration graph; those are outside this chapter's lightweight file audit.


### Current-file evidence

| Check / statistic | Observed |
| --- | --- |
| Statistics over | active basin |
| Valid cells | 77,779 |
| Minimum / mean / maximum | 1 / 4.78627 / 9 |
| Grid matches master | yes |
| Unmasked nonfinite values | 0 |
| File modified (UTC) | 2026-09-01T15:40:09+00:00 |
| netcdf values match | yes |
| netcdf mask matches | yes |
| netcdf coordinates match | yes |
| netcdf y descending | yes |
| NetCDF units attribute | not recorded; units above are semantic definitions |
| Outside-domain cells carrying values | 0 |

**Files and implementation**

- [ldd.tif](../../../../regions/lev6_4061001260_single/inputs/maps/ldd.tif)
- [ldd.nc](../../../../regions/lev6_4061001260_single/inputs/maps/ldd.nc)
- [scripts/pipeline/topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) — compute_ldd_snapped
- [scripts/pipeline/utils.py](../../../../scripts/pipeline/utils.py) — condition_dem
- [scripts/calibration/prepare_regenerated_single_gauge.py](../../../../scripts/calibration/prepare_regenerated_single_gauge.py) — main: catchment crop and lddrepair


## chanleng_300m · Estimated fine-path length per coarse cell

**Meaning and model use:** An estimated length along the dominant fine-grid path within a coarse array block. It is not a surveyed river length or a river-presence mask.

**Source / dependencies:** The same fine D8 directions and accumulation blocks used for LDD upscaling.

**LISFLOOD binding:** The channel family consumes this raster and produces chanleng → ChanLength; chanleng_300m is not itself the final binding.

**Generation steps**

1. Start at the block's highest-accumulation fine pixel.
2. Walk upstream within the block, choosing the contributing neighbour with the highest accumulation.
3. Accumulate 30 m for orthogonal steps and about 30√2 m for diagonal steps. Stop when no contributing fine neighbour remains in the block.
4. Write the coarse-grid raster. Later, channels.py imposes a minimum channel length of 300 m for routing.

```text
Estimated path length = Σ fine-step distance along the selected within-block upstream trace.
```

**Assumptions and limitations:** Only one selected path is traced. The routine's accumulation includes the step at the starting pixel; do not describe it as an exact clipped geometry length. It shares the LDD array-alignment concern. The upstream trace does not include the explicit 400-step guard used by downstream tracing.

**Missing data and fallbacks:** The implementation initializes the full rectangle to zero, including cells outside the basin, although the TIFF declares -9999 nodata. Thus its mask differs from the other coarse terrain maps. Use area.tif explicitly when interpreting it.

**Validation to perform:** Master-grid identity; finite/nonnegative values on the active domain; TIFF/NetCDF equality. Zero values and values below 300 m are permitted here; the channel processor handles the final minimum.


### Current-file evidence

| Check / statistic | Observed |
| --- | --- |
| Statistics over | active basin |
| Valid cells | 77,779 |
| Minimum / mean / maximum | 30 / 314.25 / 776.985 |
| Grid matches master | yes |
| Unmasked nonfinite values | 0 |
| File modified (UTC) | 2026-09-01T15:40:09+00:00 |
| NetCDF | Absent: the current topography main does not add this intermediate length raster to its conversion list. |
| Outside-domain cells carrying values | 80,477 |

**Files and implementation**

- [chanleng_300m.tif](../../../../regions/lev6_4061001260_single/inputs/maps/chanleng_300m.tif)
- [scripts/pipeline/topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) — compute_ldd_snapped
- [scripts/pipeline/channels.py](../../../../scripts/pipeline/channels.py) — process_local_channels


## Review findings and evidence limits

- Boundary coverage: zeros are nodata during 30 m → 300 m averaging. The current area_fraction.tif has only valid ones; do not present it as exact fractional polygon coverage. The selected model domain is still explicitly defined by area.tif.

- Fine/coarse indexing: compute_ldd_snapped takes factor = fine_height // coarse_height and slices fine arrays from index zero. The current fine raster is buffered and has a different origin. This assumption can displace the terrain paths associated with a coarse cell; it needs a separate controlled audit, not an undocumented correction during calibration.

- LDD topology: legal numeric direction codes do not guarantee valid downstream connectivity. The snapshot reports nonpit directions that leave the active master mask. Calibration's cropped and repaired graph is a separate artifact.

- Historical provenance: the terrain outputs do not carry a full generation manifest. This atlas hashes the present files and current source code, but cannot reconstruct the exact historical source revision, export request or conditioning parameters.

- Naming: the active calibration uses ElevationStD. The generic pipeline template uses ElevStdev. File preparation and runtime binding names must be reviewed together; this atlas does not change live settings.

Current raw basin LDD: 0 pit cells; 593 nonpit directions lead outside the active mask. These are a review screen, not counts from the repaired calibration network.

The master origin is offset from the fine DEM origin by 67 fine columns and 67 fine rows. The LDD trace routine does not account for this offset explicitly.


## Regeneration and reproducibility

To rebuild this documentation snapshot, run: python scripts/docs/build_input_atlas.py. This reads current files, hashes outputs and source scripts, and renders the chapter and figures without network access.

To regenerate terrain itself, the pipeline command is python scripts/pipeline/topographyMapsScript.py. It writes the shared master grid and terrain; do not run it in a checkout with active calibration. Resolve the review items and validate the full drainage graph in an isolated preparation before adopting new terrain.

The snapshot JSON includes file hashes, timestamps, transforms, value checks and source-code hashes. It identifies what was inspected; it cannot prove the exact processing history of older outputs.

[Machine-readable inventory and validation](grid_topography_inventory.json)

