# Crop coefficient and crop group sources

The direct source for this project's simplified baseline is JRC's **A Pan-European Data Set for Hydrological Modelling**, file **Dataset_hydro.pdf**. These are transferred literature assumptions, not India-specific measurements.

| Parameter | Documented baseline | Exact source | Implementation status |
|---|---:|---|---|
| Forest crop coefficient | 1.0 | Printed p. 14 / PDF p. 21, “Crop coefficient”; forest entries in Annex 3 also have 1.0 | Implemented as Float32 |
| Other crop coefficient | 1.0 | Annex 3, printed p. 48 / PDF p. 55, “Crop coef.” column | Implemented as Float32 |
| Forest crop group | 3.5 | Printed p. 14 / PDF p. 21, “Crop group number” | Implemented as Float32 |
| Other crop group | 3.0 | Annex 3, printed p. 48 / PDF p. 55, “Crop group no.” column | Implemented as Float32 |

- [Dataset_hydro: printed page 14](https://european-flood.emergency.copernicus.eu/sites/default/files/Manuals/Dataset_hydro.pdf#page=21)
- [Dataset_hydro: Annex 3 lookup table](https://european-flood.emergency.copernicus.eu/sites/default/files/Manuals/Dataset_hydro.pdf#page=55)

The uniform forest group 3.5 comes from the main text, not an Annex 3 forest row: that table distinguishes forest types. For “other”, non-irrigated arable land, annual crops, pastures, natural grasslands and transitional woodland-shrub support coefficient 1.0 and group 3. Applying these to all CoreStack other classes (5, 7, 8, 9, 10, 11, 12) is a simplification. The table includes exceptions: rice coefficient/group 1.2/1; permanently irrigated land 1.1/2; bare rocks 1.0/2; sclerophyllous vegetation 1.0/4. CoreStack cropping frequency alone cannot identify these crop types.

## Supporting theory and interpretation

The underlying crop-group framework is **Supit, I., Hooijer, A. A., and Van Diepen, C. A. (1994), System description of the WOFOST 6.0 crop simulation model implemented in CGMS, Volume 1: Theory and Algorithms, EUR 15956 EN, Tables 6.1–6.2**. [Publication](https://op.europa.eu/en/publication-detail/-/publication/a99325a7-c776-11e6-a6db-01aa75ed71a1). Cite Dataset_hydro for the adopted land-cover values and WOFOST for the underlying crop-group framework.

FAO-56 (Allen et al., 1998) Table 12 contains single crop coefficients, combining transpiration and soil evaporation; Table 17 contains basal coefficients, primarily describing transpiration. Field maize and sweet maize mid-season single coefficients are 1.20 and 1.15; sweet maize basal mid-season coefficient is 1.10. These do not establish provenance for the original script constants. [Table 12](https://www.fao.org/4/x0490e/x0490e0b.htm), [Table 17](https://www.fao.org/4/x0490e/x0490e0c.htm).

LISFLOOD scales its canopy transpiration demand by crop coefficient, reference evapotranspiration and a LAI-dependent canopy term, subtracts intercepted-water evaporation, and models soil evaporation separately using ES0 and shading. Thus a constant coefficient does not imply constant full-canopy demand: seasonal/fallow and barren-area LAI must also be checked. Separate soil evaporation raises a coefficient-transfer concern but does not alone prove double counting. Do not substitute a Table 17 curve without checking its interaction with LAI. The official static-map methodology explicitly references Table 12 and weights coefficients by vegetation fractions and heights. The documented prepared-map range 0.20–1.08 is not a universal physical bound.

- [LISFLOOD transpiration](https://ec-jrc.github.io/lisflood-model/2_07_stdLISFLOOD_plant-water-uptake/)
- [LISFLOOD soil evaporation](https://ec-jrc.github.io/lisflood-model/2_08_stdLISFLOOD_soil-evaporation/)
- [LISFLOOD preparation method](https://ec-jrc.github.io/lisflood-code/4_Static-Maps_land-use-depending/)
- [LISFLOOD source appendix identifying FAO Table 12](https://ec-jrc.github.io/lisflood-code/4_Static-Maps_appendix/)

Both crop coefficients and crop groups are implemented in the generator. Existing output maps require regeneration to pick up these constants; changing code and documentation does not regenerate outputs.
