# LISFLOOD inputs: concise generation table

Soil hydraulics updated 2026-11-16; other sections retain their 2026-11-04 review. The reference sheet supplies input names and grouping only. Additional current inputs appear within their relevant groups.

[Original sheet](https://docs.google.com/spreadsheets/d/1_mAJCwS6bIqZ40fLVZ5DYe9VFDwu74FFSYaM1-4Z3AM/edit?gid=0) · [Excel table](lisflood_input_summary.xlsx) · [CSV table](lisflood_input_summary.csv)

## Mask Map

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| Mask Map | Configured basin polygon (currently HydroBASINS) | Rasterize at 30 m; average to 300 m; retain cells with positive coverage. Boundary caveat: see note 1. |

## 1. TOPOGRAPHY MAPS

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| Local drain direction | SRTM 30 m DEM | Fill pits/depressions and resolve flats; compute D8; trace dominant fine-grid flow into the next coarse block; encode PCRaster directions. See note 2. |
| Grad | SRTM-derived 300 m mean DEM | Take steepest downhill slope to the eight neighbours; replace nonpositive/NaN values with 0.00001. |
| Elevation stdev | Conditioned SRTM 30 m DEM | Align the fine DEM to the master grid; calculate elevation standard deviation within each 10 × 10 block. |

## 2. LAND USE - fraction maps

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| Fraction of water | CoreStack LULC v3, 2024–2025 (10 m) | Average binary masks for classes 2, 3, 4 (static water all year); align to 300 m; divide by recognized-class coverage. |
| Fraction of sealed surface | CoreStack LULC v3, 2024–2025 (10 m) | Average binary masks for classes 1 (built-up); align to 300 m; divide by recognized-class coverage. |
| Fraction of forest | CoreStack LULC v3, 2024–2025 (10 m) | Average binary masks for classes 6 (trees as forest proxy); align to 300 m; divide by recognized-class coverage. |
| Fraction of other land cover | CoreStack LULC v3, 2024–2025 (10 m) | Average binary masks for classes 5, 7, 8, 9, 10, 11, 12 (crops, barren, shrubs/scrubs); align to 300 m; divide by recognized-class coverage. |
| Fraction of irrigated | Agreed static baseline | Assign zero throughout the active basin; these processes are not separately represented. |
| Fraction of rice | Agreed static baseline | Assign zero throughout the active basin; these processes are not separately represented. |

## 3. LULC COVER depending maps

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| Crop coef for forest | Direct value source: Dataset_hydro.pdf, JRC, A Pan-European Data Set for Hydrological Modelling, printed p. 14 (PDF p. 21), Crop coefficient; uniform forest value 1.0. https://european-flood.emergency.copernicus.eu/sites/default/files/Manuals/Dataset_hydro.pdf#page=21 | Documented baseline: 1.0, transferred from the published LISFLOOD dataset; not an India-specific measurement or an FAO mid-season forest value. Implemented in the generator as 1.0 (Float32); existing outputs require regeneration. LISFLOOD scales canopy demand with LAI and models soil evaporation separately. A constant coefficient does not imply constant full-canopy demand. Check seasonal LAI before interpreting fallow/barren transpiration. |
| Crop coef. for other | Direct value source: Dataset_hydro.pdf, JRC, A Pan-European Data Set for Hydrological Modelling, Annex 3 lookup table, printed p. 48 (PDF p. 55), Crop coef. column. https://european-flood.emergency.copernicus.eu/sites/default/files/Manuals/Dataset_hydro.pdf#page=55 | Documented baseline: uniform 1.0, following non-irrigated arable land, annual crops, pastures, natural grasslands and transitional woodland-shrub. Applying it to all CoreStack other classes is a simplifying assumption. Table exceptions include permanently irrigated land=1.1 and rice=1.2. Implemented in the generator as 1.0 (Float32); existing outputs require regeneration. Do not describe this baseline as a maize Kc mid value or a basal Kcb value; FAO Table 12 and Table 17 coefficients are not interchangeable. See crop_parameter_sources.md for formulation and LAI qualifications. |
| Crop group number for forest | Direct value source: Dataset_hydro.pdf. JRC, A Pan-European Data Set for Hydrological Modelling, printed p. 14 (PDF p. 21), Crop group number. https://european-flood.emergency.copernicus.eu/sites/default/files/Manuals/Dataset_hydro.pdf#page=21 Underlying crop-group framework: Supit, I., Hooijer, A. A., and Van Diepen, C. A. (1994), System description of the WOFOST 6.0 crop simulation model implemented in CGMS, Volume 1: Theory and Algorithms, EUR 15956 EN, Tables 6.1-6.2. https://op.europa.eu/en/publication-detail/-/publication/a99325a7-c776-11e6-a6db-01aa75ed71a1 . Dataset_hydro is the immediate source of the adopted land-cover values; WOFOST provides the underlying framework. | Baseline: 3.5, using the report's uniform forest value. Transferred European LISFLOOD assumption, not an India-specific measurement. Implemented in the generator as Float32 to avoid truncation to 3; existing outputs require regeneration. Applied to the forest fraction. |
| Crop group number for other | Direct value source: Dataset_hydro.pdf. JRC, A Pan-European Data Set for Hydrological Modelling, Annex 3, printed p. 48 (PDF p. 55), Crop group no. column. https://european-flood.emergency.copernicus.eu/sites/default/files/Manuals/Dataset_hydro.pdf#page=55 Underlying crop-group framework: Supit, I., Hooijer, A. A., and Van Diepen, C. A. (1994), System description of the WOFOST 6.0 crop simulation model implemented in CGMS, Volume 1: Theory and Algorithms, EUR 15956 EN, Tables 6.1-6.2. https://op.europa.eu/en/publication-detail/-/publication/a99325a7-c776-11e6-a6db-01aa75ed71a1 . Dataset_hydro is the immediate source of the adopted land-cover values; WOFOST provides the underlying framework. | Agreed baseline: uniform 3, following non-irrigated arable land, annual crops, complex cultivation patterns, pastures, natural grasslands and transitional woodland-shrub. Applying 3 to all CoreStack other classes (5, 7, 8, 9, 10, 11, 12) is a simplification, not an India-specific measurement. Table exceptions include rice=1, permanently irrigated land=2, bare rocks=2 and sclerophyllous vegetation=4. Implemented in the generator as uniform 3.0 with Float32 storage; existing outputs require regeneration. Applied to the other fraction. |
| Manning for forest | Burek, Bianchi & Gentile (2014), Dataset_hydro.pdf, Annex 3, Mixed forest (row 25), printed p.48 / PDF p.55. https://ec-jrc.github.io/lisflood/pdfs/Dataset_hydro.pdf#page=55 | Assign 0.30 throughout the valid basin, matching the Mixed forest lookup value. Forest/other fractions determine its model contribution. |
| Manning for other | Burek, Bianchi & Gentile (2014), Dataset_hydro.pdf, Annex 3, Annual crops (row 19), printed p.48 / PDF p.55. https://ec-jrc.github.io/lisflood/pdfs/Dataset_hydro.pdf#page=55 | Assign 0.10 throughout the valid basin as the user-approved approximation (2026-11-22) based on Annual crops. The table lists 0.08; 0.10 is an intentional modelling choice, not an exact quoted value. Apply this common proxy to all other classes; forest/other fractions determine its model contribution. |
| Soil depth for forest for layer 1 | Fixed surface-layer thickness | Assign 50 mm on the source grid; average to 300 m and fill missing values. |
| Soil depth for other for layer 1 | Fixed surface-layer thickness | Assign 50 mm on the source grid; average to 300 m and fill missing values. |
| Soil depth for forest for layer 2 | Bedrock depth + Fan 2017 water-table depth + rooting proxy | Use D = min(bedrock, water-table depth), R = 1500 mm. If D ≤ 300: max(50, (D−50)/2); otherwise max(50, min(R, D−350)); average to 300 m. Units: mm. |
| Soil depth for other for layer 2 | Bedrock depth + Fan 2017 water-table depth + rooting proxy | Use D = min(bedrock, water-table depth), R = fraction-weighted crop/barren/shrub roots. If D ≤ 300: max(50, (D−50)/2); otherwise max(50, min(R, D−350)); average to 300 m. Units: mm. |
| Soil depth for forest for layer 3 | Bedrock and Fan 2017 depth, after layers 1 and 2 | Calculate D−L1−L2 on the source grid; average to 300 m; fill gaps; raise final values below 50 mm to 50 mm. |
| Soil depth for other for layer 3 | Bedrock and Fan 2017 depth, after layers 1 and 2 | Calculate D−L1−L2 on the source grid; average to 300 m; fill gaps; raise final values below 50 mm to 50 mm. |

## 4. CHANNELS MAPS

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| Channels | Master basin mask | Set channel routing to 1 in every active basin cell. The separate river reports mask uses upstream area ≥ 5 km². |
| ChanGrad | SRTM elevations on CoreStack drainage lines | Calculate (90th−10th percentile elevation) / 330 m within coarse cells; fill missing with 0.0001; clamp to 0.0001–0.05; align bilinearly. |
| ChanMan | Canonical upstream area (km²) and processed model-grid DEM (m) | Burek et al. (2014), printed p.31: `0.025 + 0.015*min(50/uparea,1) + 0.030*min(elevation/2000,1)`. Calculated on every active cell. |
| ChanLength | SRTM-derived 30 m flow paths | Use chanleng_300m.tif: sum fine-grid flow-path steps within each coarse block; raise lengths below 300 m to 300 m. See note 2. |
| ChanBottomWidth | Flow accumulation on the upscaled LDD | Convert accumulated cell count to upstream area A (km²); calculate width = 0.0032 × A (m). |
| ChanSdXdY | Script constant | Assign channel side slope dx/dy = 1. |
| ChanDepthThreshold | Flow accumulation on the upscaled LDD | Convert accumulated cell count to upstream area A (km²); calculate bankfull depth = 0.27 × A^0.33 (m). |

## 5. METEOROLOGICAL VARIABLES

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| Precipitation Maps | CHIRPS daily rainfall | Download native-grid daily rainfall; nearest-neighbour resample to 300 m; mask basin; save time series (mm/day). |
| TavgMaps | ERA5-Land daily mean 2 m temperature | Convert kelvin to °C; nearest-neighbour resample to 300 m; mask basin; save daily time series. |
| E0Maps | ERA5-Land weather + DEM + latitude, processed by LISVAP | Prepare daily min/max temperature, vapour pressure, wind and solar radiation; run LISVAP to calculate potential open-water evaporation (mm/day). |
| ES0Maps | ERA5-Land weather + DEM + latitude, processed by LISVAP | Prepare daily min/max temperature, vapour pressure, wind and solar radiation; run LISVAP to calculate potential bare-soil evaporation (mm/day). |
| ET0Maps | ERA5-Land weather + DEM + latitude, processed by LISVAP | Prepare daily min/max temperature, vapour pressure, wind and solar radiation; run LISVAP to calculate potential reference-crop evapotranspiration (mm/day). |

## 6. SOIL HYDRAULIC PROPERTIES

[Full method and status](soil_hydraulics.md). **GEE GeoTIFF re-export and regeneration are pending; existing maps reflect the previous download workflow.**

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| ThetaSat1 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt % and bulk density; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaSat1 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt % and bulk density; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaSat2 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt % and bulk density; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaSat2 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt % and bulk density; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaSat3 for forest and other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt % and bulk density; overlap-average separately over forest and other bottom-layer intervals, combine by vegetated area fractions, and area-resample to one shared layer-3 map. Extend deepest values below 2 m. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaRes1 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using sand = 100−clay%−silt%; 0.179 if sand<2%, otherwise 0.041; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaRes1 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using sand = 100−clay%−silt%; 0.179 if sand<2%, otherwise 0.041; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaRes2 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using sand = 100−clay%−silt%; 0.179 if sand<2%, otherwise 0.041; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaRes2 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using sand = 100−clay%−silt%; 0.179 if sand<2%, otherwise 0.041; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| ThetaRes3 for forest and other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using sand = 100−clay%−silt%; 0.179 if sand<2%, otherwise 0.041; overlap-average separately over forest and other bottom-layer intervals, combine by vegetated area fractions, and area-resample to one shared layer-3 map. Extend deepest values below 2 m. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Lambda1 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Lambda1 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Lambda2 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Lambda2 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Lambda3 for forest and other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; overlap-average separately over forest and other bottom-layer intervals, combine by vegetated area fractions, and area-resample to one shared layer-3 map. Extend deepest values below 2 m. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| GenuAlpha1 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| GenuAlpha1 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| GenuAlpha2 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| GenuAlpha2 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| GenuAlpha3 for forest and other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, bulk density, OC % and source-depth topsoil indicator; base-10 regression; overlap-average separately over forest and other bottom-layer intervals, combine by vegetated area fractions, and area-resample to one shared layer-3 map. Extend deepest values below 2 m. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Ksat1 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt %, pH, CEC and source-depth topsoil indicator; base-10 regression and ×10 to mm/day; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Ksat1 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply the JRC/Tóth equation at source 0–5 cm using clay %, silt %, pH, CEC and source-depth topsoil indicator; base-10 regression and ×10 to mm/day; cover-weighted area resampling to the model grid. Surface depth is 50 mm. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Ksat2 for forest | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, pH, CEC and source-depth topsoil indicator; base-10 regression and ×10 to mm/day; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Ksat2 for other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, pH, CEC and source-depth topsoil indicator; base-10 regression and ×10 to mm/day; average hydraulic values by overlap with this cover’s actual middle-layer interval from the soil-depth maps, then cover-weighted area resampling. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |
| Ksat3 for forest and other | SoilGrids v2 means (250 m); six bands via GEE GeoTIFF export | Apply JRC/Tóth at each source depth using clay %, silt %, pH, CEC and source-depth topsoil indicator; base-10 regression and ×10 to mm/day; overlap-average separately over forest and other bottom-layer intervals, combine by vegetated area fractions, and area-resample to one shared layer-3 map. Extend deepest values below 2 m. Physical checks and missing-data policy: see note 4 and soil_hydraulics.md. Direct-GeoTIFF re-export and regeneration pending. |

## 7. LEAF AREA INDEX (LAI)

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| LAI Maps for forest | MODIS MCD15A3H v061 (4-day, 500 m) + CoreStack fractions | Scale valid LAI by 0.1; align to 300 m; average into 36 seasonal slots; select forest fraction ≥ 0.70 anchors; interpolate by IDW (5 neighbours). See note 5. |
| LAI Maps for other | MODIS MCD15A3H v061 (4-day, 500 m) + CoreStack fractions | Scale valid LAI by 0.1; align to 300 m; average into 36 seasonal slots; select other fraction ≥ 0.80 anchors; interpolate by IDW (5 neighbours). See note 5. |

## 8. REPORTING STATIONS

| Input to LISFLOOD | Source | How the automation generates it |
|---|---|---|
| Outlets Maps | Station coordinates and optional upstream areas in stations.csv | Project coordinates; snap to an LDD cell by upstream-area match (or nearby maximum accumulation); write station IDs. |
| Sites Maps | No separate generator in the current pipeline | Not generated by make_outlets.py; that script produces outlets.nc only. |


## Short notes

Scope: non-soil sections retain their 2026-11-04 review. Soil hydraulic code and documentation updated 2026-11-16 for the actual three model layers and the shared GEE GeoTIFF downloader. The table describes the revised generator; basin maps still reflect the preceding download method until a new online run succeeds. The remote spreadsheet has not been edited. Source files records current hashes for the changed code.

1. Basin boundary: the 30 m mask marks outside pixels as NoData=0, so averaging excludes outside pixels. Positive output defines the mask; do not interpret the intermediate values as exact fractional coverage or a guaranteed any-touch rule.

2. LDD/channel length: current tracing slices fine arrays into blocks without accounting for the buffered DEM origin offset. The Input Atlas flags alignment/topology for review. Calibration preparation also repairs the routing graph; this table describes pipeline generation. Channel generation used the traced chanleng_300m.tif; the alternate drainage-line area approximation is a code fallback, not the method described for the existing traced product.

3. Soil depth: D is min(BDTICM 2017 bedrock depth, Fan 2017 annual-mean water-table depth), converted to mm (Fan negative-up depths have their sign reversed). Other rooting proxy is the within-other weighted mean of crop classes 5/8/9/10/11 = 1000 mm, barren 7 = 0 mm, shrub/scrub 12 = 900 mm. Compute layers on the native bedrock grid before averaging. Gaps use available source-bin means, then zero fallback. The final third-layer floor is 50 mm because the user approved the indicative minimum in LISFLOOD input-map documentation; it can increase the final total above source D.

4. Soil hydraulics: Tóth et al. (2015), specifically the equation table at https://ec-jrc.github.io/lisflood-code/4_Static-Maps_soil-hydraulic-properties/. Download six source-depth bands per predictor as GEE-created GeoTIFFs at 250 m in the model CRS, through utils.ee_export_tiled. GEE uses nearest sampling; no predictor depth/area averaging precedes the PTFs. Stored clay/silt /10 = %, bdod /100 = g/cm³, soc /100 = OC %, phh2o /10 = pH, cec /10 = cmol(c)/kg. T=1 at 0–30 cm, otherwise 0. Weight calculated properties over actual three-layer intervals, then cover-weighted area resampling; shared bottom combines forest/other profiles. Extend deepest values below 2 m. Write 25 maps with documented physical checks and gap-fill counts. Source statistics are means; model-grid depth/fraction sampling is an approximation. No array reconstruction or DNS override is used. Fresh GeoTIFF download/regeneration remains pending because normal DNS fails in this command session; existing maps are from the preceding workflow.

5. LAI: fallback anchors are the top 5% of cells with positive relevant cover; absent cover gets unused LAI=0. The 36-slot climatology repeats annually. Slots use floor((day-of-year−1)/10), capped at 35; they are not exact calendar dekads. IDW uses inverse-distance squared weights.

6. Implementation details retained: forest crop-group constant 3.5 is stored as integer 3 (confirmed in the generated TIFF); other is 1. Channel roughness now uses the area/elevation relationship, independently of land cover. The current evaporation output is e0.nc; the generic settings file still has an e.nc binding, whereas the active calibration template uses the e0 prefix.

## Soil hydraulics guide

[Full method and status](soil_hydraulics.md).

| Step | What the script does |
|---|---|
| Equation source | Tóth et al. (2015), DOI 10.1111/ejss.12192; use the specific equation table in the JRC static-map guide: https://ec-jrc.github.io/lisflood-code/4_Static-Maps_soil-hydraulic-properties/ |
| 1. Get soil data | Download clay, silt, bdod, soc, phh2o and cec as six-band GEE-created GeoTIFFs using the same ee_export_tiled/geemap helper as the other preparation scripts. Export at 250 m in the projected model CRS, with nearest sampling. No NumPy download or local source-TIFF reconstruction. |
| 2. Convert units | C=clay/10 (%), S=silt/10 (%), B=bdod/100 (g/cm³), O=soc/100 (%), H=phh2o/10, E=cec/10 (cmol(c)/kg). |
| 3. Compute each source depth | Apply all five JRC/Tóth equations before averaging. T=1 for 0–30 cm source bands, otherwise 0. Lambda=n−1; exponentiate logarithmic regressions with base 10; convert Ksat from cm/day to mm/day. |
| 4. Match actual soil layers | Read all six soildep{1,2,3}_{forest,other} maps in mm. Use actual overlap thicknesses, including partial source bands. Surface layer is 50 mm. Extend 100–200 cm properties below 2 m. |
| 5. Spatial averaging | GEE exports all predictors onto a common 250 m working grid in the model CRS with nearest sampling. Nearest-sample model-grid depth/fraction maps onto that working grid; apply PTFs per source depth and actual layer-overlap weighting, then cover-weighted area resampling to the model grid. |
| 6. Shared bottom layer | Compute forest and other bottom profiles over their own intervals, then combine by vegetated area fractions. Absent surfaces receive finite unused profile placeholders. |
| 7. Validate and fill | Require 0<ThetaRes<ThetaSat<1 and positive finite conductivity/shape parameters. Apply recommended Alpha<=0.055 and Lambda<=0.42 caps. Fill remaining gaps with nearest valid in-basin five-parameter tuples; fail if no valid profile exists. Record all counts. |
| 8. Save 25 maps | Each parameter has 1_forest, 1_other, 2_forest, 2_other and shared 3 products in TIFF/NetCDF, with units/method metadata. Stage outputs; archive obsolete products outside the maps tree. |
| Source statistic | All six predictors use Earth Engine mean assets; JRC’s source-data example lists median bulk density. This deliberate source-statistic choice is recorded in provenance. |
| Generation status | Direct GEE GeoTIFF downloads configured at 250 m in the model CRS, using the shared ee_export_tiled helper. Array-based TIFF reconstruction and DNS overrides removed at user request. A fresh download was attempted, but normal hostname lookup for oauth2.googleapis.com still fails in this command session. Existing basin maps are from the previous native-grid array-download run; they have not been regenerated with this revised source workflow. Historical calibration inputs/results and the remote spreadsheet are unchanged. |
| Full method | See soil_hydraulics.md for sources, equations, overlap example, assumptions, regeneration command and current generation status. |

| Parameter | Equation implemented in the script |
|---|---|
| ThetaSat | 0.83080 − 0.28217B + 0.0002728C + 0.000187S |
| ThetaRes | Sand=100−C−S; 0.179 if Sand<2%, otherwise 0.041 |
| Lambda | min(10^(0.22236 − 0.30189B − 0.05558T − 0.005306C − 0.003084S − 0.01072O), 0.42) |
| GenuAlpha | min(10^(−0.43348 − 0.41729B − 0.04762O + 0.21810T − 0.01581C − 0.01207S), 0.055) [cm⁻¹] |
| Ksat | 10 × 10^(0.40220 + 0.26122H + 0.44565T − 0.02329C − 0.01265S − 0.01038E) [mm/day] |

## Code and output references

| Input | Output basename | Generator |
|---|---|---|
| Mask Map | area.nc | [topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) |
| Local drain direction | ldd.nc | [topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) |
| Grad | gradient.nc | [topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) |
| Elevation stdev | elvstd.nc | [topographyMapsScript.py](../../../../scripts/pipeline/topographyMapsScript.py) |
| Fraction of water | fracwater.nc | [frac_lulc_preprocessing.py](../../../../scripts/pipeline/frac_lulc_preprocessing.py) |
| Fraction of sealed surface | fracsealed.nc | [frac_lulc_preprocessing.py](../../../../scripts/pipeline/frac_lulc_preprocessing.py) |
| Fraction of forest | fracforest.nc | [frac_lulc_preprocessing.py](../../../../scripts/pipeline/frac_lulc_preprocessing.py) |
| Fraction of other land cover | fracother.nc | [frac_lulc_preprocessing.py](../../../../scripts/pipeline/frac_lulc_preprocessing.py) |
| Crop coef for forest | cropcoef_forest.nc | [lulc_cover.py](../../../../scripts/pipeline/lulc_cover.py) |
| Crop coef. for other | cropcoef_other.nc | [lulc_cover.py](../../../../scripts/pipeline/lulc_cover.py) |
| Crop group number for forest | crgrnum_forest.nc | [lulc_cover.py](../../../../scripts/pipeline/lulc_cover.py) |
| Crop group number for other | crgrnum_other.nc | [lulc_cover.py](../../../../scripts/pipeline/lulc_cover.py) |
| Manning for forest | mannings_forest.nc | [lulc_cover.py](../../../../scripts/pipeline/lulc_cover.py) |
| Manning for other | mannings_other.nc | [lulc_cover.py](../../../../scripts/pipeline/lulc_cover.py) |
| Soil depth for forest for layer 1 | soildep1_forest.nc | [soil_depth.py](../../../../scripts/pipeline/soil_depth.py) |
| Soil depth for other for layer 1 | soildep1_other.nc | [soil_depth.py](../../../../scripts/pipeline/soil_depth.py) |
| Soil depth for forest for layer 2 | soildep2_forest.nc | [soil_depth.py](../../../../scripts/pipeline/soil_depth.py) |
| Soil depth for other for layer 2 | soildep2_other.nc | [soil_depth.py](../../../../scripts/pipeline/soil_depth.py) |
| Channels | chan.nc | [channels.py](../../../../scripts/pipeline/channels.py) |
| ChanGrad | changrad.nc | [channels.py](../../../../scripts/pipeline/channels.py) |
| ChanMan | chanman.nc | [channels.py](../../../../scripts/pipeline/channels.py) |
| ChanLength | chanleng.nc | [channels.py](../../../../scripts/pipeline/channels.py) |
| ChanBottomWidth | chanbw.nc | [channels.py](../../../../scripts/pipeline/channels.py) |
| ChanSdXdY | chans.nc | [channels.py](../../../../scripts/pipeline/channels.py) |
| ChanDepthThreshold | chanbnkf.nc | [channels.py](../../../../scripts/pipeline/channels.py) |
| Precipitation Maps | pr.nc | [meteo_forcing.py](../../../../scripts/pipeline/meteo_forcing.py) |
| TavgMaps | ta.nc | [meteo_forcing.py](../../../../scripts/pipeline/meteo_forcing.py) |
| E0Maps | e0.nc | [run_lisvap.py](../../../../scripts/pipeline/LisVap/run_lisvap.py) |
| ES0Maps | es.nc | [run_lisvap.py](../../../../scripts/pipeline/LisVap/run_lisvap.py) |
| ET0Maps | et.nc | [run_lisvap.py](../../../../scripts/pipeline/LisVap/run_lisvap.py) |
| ThetaSat1 for forest | thetas1_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaSat1 for other | thetas1_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaSat2 for forest | thetas2_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaSat2 for other | thetas2_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaSat3 for forest and other | thetas3.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaRes1 for forest | thetar1_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaRes1 for other | thetar1_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaRes2 for forest | thetar2_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaRes2 for other | thetar2_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| ThetaRes3 for forest and other | thetar3.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Lambda1 for forest | lambda1_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Lambda1 for other | lambda1_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Lambda2 for forest | lambda2_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Lambda2 for other | lambda2_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Lambda3 for forest and other | lambda3.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| GenuAlpha1 for forest | alpha1_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| GenuAlpha1 for other | alpha1_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| GenuAlpha2 for forest | alpha2_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| GenuAlpha2 for other | alpha2_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| GenuAlpha3 for forest and other | alpha3.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Ksat1 for forest | ksat1_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Ksat1 for other | ksat1_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Ksat2 for forest | ksat2_forest.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Ksat2 for other | ksat2_other.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| Ksat3 for forest and other | ksat3.nc | [soil_preprocessing.py](../../../../scripts/pipeline/soil_preprocessing.py) |
| LAI Maps for forest | laif.nc | [lai_forcing.py](../../../../scripts/pipeline/lai_forcing.py) |
| LAI Maps for other | laio.nc | [lai_forcing.py](../../../../scripts/pipeline/lai_forcing.py) |
| Outlets Maps | outlets.nc | [make_outlets.py](../../../../scripts/pipeline/make_outlets.py) |
| Sites Maps | Not generated | [make_outlets.py](../../../../scripts/pipeline/make_outlets.py) |
| Soil depth for forest for layer 3 | soildep3_forest.nc | [soil_depth.py](../../../../scripts/pipeline/soil_depth.py) |
| Soil depth for other for layer 3 | soildep3_other.nc | [soil_depth.py](../../../../scripts/pipeline/soil_depth.py) |
| Fraction of irrigated | fracirrigated.nc | [frac_lulc_preprocessing.py](../../../../scripts/pipeline/frac_lulc_preprocessing.py) |
| Fraction of rice | fracrice.nc | [frac_lulc_preprocessing.py](../../../../scripts/pipeline/frac_lulc_preprocessing.py) |

### Shared upstream area (updated 2026-11-21)

`channels.py` writes `maps/uparea.tif` and `maps/uparea.nc` in km² from the
final `ldd.map`, using PCRaster accumulation including each cell itself. Cell
area comes from the projected model grid. Topography finalises and synchronises
the routing LDD before this step. `uparea.json` records source and output hashes;
consumers reject stale maps. Gauge placement, plots and calibration preparation
reuse this output. Legacy calibration `upArea.nc` is exported in m², preserving
parent contributing area when cropped. An archived diagnostic with its own
network uses the same accumulation function rather than today's parent map.

To update only area-dependent maps from existing local inputs:

```sh
python scripts/pipeline/channels.py --local-only
```

This updates upstream area, ChanMan, channel width and bankfull depth without
downloading data or running LISFLOOD. Retain separate historical experiment
inputs. Calibration workflows were migrated but not executed in this change.

Reference: [Burek et al. (2014), printed p.31](https://ec-jrc.github.io/lisflood/pdfs/Dataset_hydro.pdf#page=38)
and the [official channel geometry guide](https://ec-jrc.github.io/lisflood-code/4_Static-Maps_channel-geometry/).
