# Soil hydraulics: Tóth equations and three model layers

The preparation code implements the equation table in the [JRC LISFLOOD static-map guide](https://ec-jrc.github.io/lisflood-code/4_Static-Maps_soil-hydraulic-properties/), attributed there to [Tóth et al. (2015), *New generation of hydraulic pedotransfer functions for Europe*](https://doi.org/10.1111/ejss.12192). This is an implementation of that particular equation set, not every PTF variant in the paper and not the HiHydroSoil product.

Implementation: [soil_hydraulics.py](../../../../scripts/pipeline/soil_hydraulics.py) and [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py).

## Generation status

Updated 2026-11-16. Direct GEE GeoTIFF downloads configured at 250 m in the model CRS, using the shared ee_export_tiled helper. Array-based TIFF reconstruction and DNS overrides removed at user request. A fresh download was attempted, but normal hostname lookup for oauth2.googleapis.com still fails in this command session. Existing basin maps are from the previous native-grid array-download run; they have not been regenerated with this revised source workflow. Historical calibration inputs/results and the remote spreadsheet are unchanged.

## Inputs and units

Download six separate depth bands for each predictor from the SoilGrids v2 Earth Engine assets `projects/soilgrids-isric/{property}_mean`. All predictors use the mean assets, including bulk density; the JRC example lists median bulk density. ISRIC allows either mean or median predictions, but the statistic choice is recorded explicitly rather than claiming exact reproduction of JRC's source selection.

| Predictor | Stored units | Divide stored value by | Equation units |
|---|---|---|---|
| clay, silt | g/kg | 10 | % by mass |
| bdod | cg/cm³ | 100 | g/cm³ |
| soc | dg/kg | 100 | organic carbon % by mass |
| phh2o | pH × 10 | 10 | pH |
| cec | mmol(c)/kg | 10 | cmol(c)/kg |

These conversions follow [ISRIC's layer documentation](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html). Organic carbon is not organic matter. `soc/10` gives g/kg, which needs another division by 10 to produce percent.

Source depths are 0–5, 5–15, 15–30, 30–60, 60–100 and 100–200 cm. For each predictor, download a six-band GeoTIFF created by Earth Engine using the shared `utils.ee_export_tiled` / `geemap.ee_export_image` method, as in the other preparation scripts. Request the projected model CRS (currently EPSG:32645) at 250 m, with a 2 km buffer. Earth Engine’s default nearest sampling aligns the predictors without averaging them. The source file is read for validation and renamed into the cache; its pixels and geographic metadata are not reconstructed locally. Band order and export details are recorded in a JSON sidecar without editing the downloaded TIFF.

The cache is `raw/soilgrids_v2_geotiff_250m/<model-grid-key>/`. Old depth composites and the superseded array-download cache are not reused. Hydraulic calculations and final TIFF/NetCDF map preparation continue locally, as in the original preprocessing workflow.

## Equations

Let C = clay %, S = silt %, B = bulk density in g/cm³, O = organic carbon %, H = pH, E = CEC in cmol(c)/kg. The source-depth indicator T is 1 for the first three bands (0–30 cm) and 0 for the remaining bands. It is determined by source depth, not by model layer number or forest cover.

```text
ThetaSat = 0.83080 − 0.28217B + 0.0002728C + 0.000187S
Sand = 100 − C − S
ThetaRes = 0.179 if Sand < 2%; otherwise 0.041
log10(Lambda) = 0.22236 − 0.30189B − 0.05558T − 0.005306C − 0.003084S − 0.01072O
log10(Alpha) = −0.43348 − 0.41729B − 0.04762O + 0.21810T − 0.01581C − 0.01207S
log10(Ksat_cm/day) = 0.40220 + 0.26122H + 0.44565T − 0.02329C − 0.01265S − 0.01038E
Ksat_mm/day = 10 × Ksat_cm/day
```

Lambda is n−1. Alpha is cm⁻¹. The water contents are m³/m³. Lambda, Alpha and Ksat require exponentiation with base 10.

Apply the documented recommended caps `Alpha <= 0.055` and `Lambda <= 0.42` at source depth; count all capped values. Reject invalid inputs or physical hurdles, including `ThetaRes >= ThetaSat`, using one common mask for the five properties. Do not replace ThetaRes with an arbitrary fraction of ThetaSat. No arbitrary positive floor or Ksat ceiling is used.

## Actual model layers

Read the existing six `soildep{1,2,3}_{forest,other}.tif` maps in mm. Reject misaligned maps, missing/invalid depths, depths below the existing 50 mm policy, or a surface layer other than 50 mm. Forest and other boundaries are computed separately.

| Model layer | Vertical interval below surface | Output suffix |
|---|---|---|
| 1, surface | 0 to L1 = 50 mm | `1_forest`, `1_other` |
| 2, middle | L1 to L1+L2, using each cover's depth map | `2_forest`, `2_other` |
| 3, bottom | L1+L2 to L1+L2+L3, using each cover's depth maps | `3`, shared |

For source interval [aᵢ,bᵢ] and model interval [z₀,z₁], use overlap weight `wᵢ=max(0,min(z₁,bᵢ)−max(z₀,aᵢ))`. Each layer's parameter is `sum(wᵢ × parameterᵢ)/(z₁−z₀)`. Apply the PTF **before** depth or horizontal averaging. For a middle layer spanning 5–50 cm, the weights are 100, 150 and 200 mm for the 5–15, 15–30 and 30–60 cm source bands. Missing overlapping source bands invalidate a profile; no silent averaging over the remaining bands occurs. Missing non-overlapping bands do not invalidate it.

The deepest source value (100–200 cm) is extended below 2 m, including intervals that cross 2 m. Counts of profiles requiring this extrapolation are recorded.

The depth maps and CoreStack fractions are available on the 300 m model grid. Nearest sampling transfers them to the exported 250 m working grid, retaining their values. This is an explicit approximation: it cannot recover soil depths or land-cover fractions within a model cell. Compute overlap-weighted hydraulic profiles there, then use cover-weighted area resampling to the model grid. For the shared bottom map, combine the separate forest and other bottom profiles by their vegetated area fractions, then resample. Different cover depths can therefore affect the shared bottom value.

Absent-cover maps use that cover's unweighted depth profile as a finite placeholder. Cells with no vegetated fraction use an other-profile placeholder for shared layer 3. Remaining gaps use the nearest valid in-basin five-parameter tuple, with counts recorded. Generation fails if an output profile has no valid tuple anywhere in the basin. No zero-conductivity fallback is allowed.

## Products and model bindings

For each of `thetas`, `thetar`, `lambda`, `alpha`, `ksat`, generate:

```text
<parameter>1_forest.nc    <parameter>1_other.nc
<parameter>2_forest.nc    <parameter>2_other.nc
<parameter>3.nc
```

There are 25 NetCDF files and matching TIFFs. Layer-3 maps have the actual layer number 3. The old unsuffixed `<parameter>2.nc` lower-soil products are obsolete. The study-area XML template binds layers 1 and 2 to their respective maps and layer 3 to the shared map. Historical experiment XML files are preserved.

`soil_hydraulic_provenance.json` records equation sources, source/depth/fraction/code hashes, units, resampling and extrapolation policies, missing-data treatment and output statistics. Each TIFF and NetCDF carries the method and units. Completed files are staged before adoption; previous products are archived under `raw/soilhyd_archive/`, outside the map tree searched by calibration preparation.

## Regeneration and checks

```sh
python scripts/pipeline/soil_preprocessing.py
python scripts/pipeline/soil_preprocessing.py --offline
python -m unittest discover -s tests -v
```

Use the preparation environment and existing Earth Engine credentials. A first run requires network access and all six per-depth predictor downloads. The offline option requires a complete GEE GeoTIFF cache. Paths can be overridden with `--area`, `--depths`, `--fractions`, `--raw` and `--output`; using a separate output folder allows inspection before adoption.

Tests cover all five equations, the exact sand threshold, pH/CEC sensitivity, the source-depth topsoil switch, units, recommended caps, partial-band overlaps, extrapolation below 2 m, nonlinear evaluation order, shared-bottom weighting, missing-data handling, output archives, template bindings and an offline TIFF-to-NetCDF run. They do not establish accuracy against measured Indian soil hydraulics or replace a basin regeneration check. Rebuild cropped calibration inputs and initial states before calibrating against the changed soil parameters.

## Standard download path

The DNS helper and its tests were deleted at the user's request. Normal system hostname resolution is used, just as in the other scripts. No NumPy-array download or source-TIFF reconstruction remains. A live attempt with the restored GeoTIFF workflow failed during Earth Engine authentication because `oauth2.googleapis.com` could not be resolved in this command session, before any export request. This is separate from the earlier custom-projection export error; the revised request uses the model’s ordinary EPSG CRS.

Run the generator from a terminal with working DNS and Earth Engine credentials. The earlier 25 maps are retained, with their original provenance, until a successful re-export and regeneration replaces them. Their earlier validation does not validate the revised download workflow. Local verification now comprises 17 tests, including preservation of the shared exporter's downloaded TIFF bytes and the scientific/file-generation checks.
