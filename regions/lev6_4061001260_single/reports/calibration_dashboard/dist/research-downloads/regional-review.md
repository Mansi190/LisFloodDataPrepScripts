# Regional papers and comparison with our calibrated parameters

Research date: 18 October 2026. This review answers: **what values did studies in the Sankh and neighbouring basins actually calibrate, and how close are those values to ours?**

The strongest numerical agreement is for **channel roughness**: the Sankh paper reports Manning n = **0.04**, which falls among our spatial values of **0.01879–0.05370**. However, our outlet value is **53% lower** than that paper's value. The evidence does **not** establish that all seven of our parameters are regionally corroborated. Groundwater response differs markedly between the published model configurations; four of our parameters have no sufficiently equivalent fitted regional value in the material recovered.

The inventory contains **25 regional studies/documents**, with numerical settings extracted from **14**: ten journal articles, one institutional conference manuscript, one presentation, and two technical reports. The spreadsheet-style extraction contains **247 parameter/scenario entries**. These are not 247 independent experiments. Several entries are spatial variants or prescribed settings within one study. Eleven additional records retain explicit access or extraction gaps.

## 1. Geographic scope and literature search

Our model represents approximately **4,828.86 km²** of the **Sankh**, within the Brahmani system, near the Jharkhand–Chhattisgarh–Odisha border. The selected reference gauge is **4120998630**, at approximately **22.34685° N, 84.50319° E**. Its reference drainage area is **4,745.4 km²**. The comparison is to trial **15_9** in `single_gauge_4120998630_20261012_v2`.

The literature search followed these geographic priorities:

1. Sankh and Tilga: the closest river-basin evidence, although the published 4,027.4 km² Tilga domain is not identical to ours.
2. South Koel/Jaraikela and other Brahmani catchments: adjoining terrain or the same river system.
3. Ib, Upper Baitarani and Subarnarekha: nearby eastern Indian monsoon catchments, with different outlet areas and land-cover mixtures.
4. Lower Damodar and Nagavali/Vamsadhara: broader regional context, with weaker physiographic similarity.

Search combinations included basin names and spelling variants (Baitarani/Baitarni), `calibration`, `fitted parameters`, `SWAT`, `HEC-HMS`, `NAM`, `VIC`, `LISFLOOD`, `ALPHA_BF`, and `Manning`. Publisher pages, full articles, institutional repositories, author-deposited papers, conference material, and government reports were checked. References and related-study leads were followed. Numerical extraction uses the original research text/table; a secondary index alone is not evidence for a fitted value.

This is a broad, documented search of accessible material, **not a claim that every regional paper has been found or obtained**. The [complete inventory](study_inventory.csv) records titles, links, source locations and access status. Studies with missing fitted tables remain in the inventory, rather than being silently omitted.

## 2. Paper-by-paper findings

The following values are reported calibrated/fitted values or explicitly identified final model settings. `v_` means replacement; `a_` means an addition to the initial value; `r_` means a fractional adjustment, with final value = initial × (1 + adjustment). These conventions are explicitly documented in [Nagireddy et al., Table 3 note](https://ssl.tamu.edu/media/97136/water-14-02960.pdf). A value such as `a_GW_DELAY = 280` is therefore **not necessarily a final lag of 280 days**.

The [full extracted table](extracted_parameters.csv) preserves all transcribed entries, scenario names, units, application conventions, ambiguities and source locators. The table below highlights the values most useful for comparison with our seven parameters.

| Study and location | Actual reported fitted values | Comparison with ours |
|---|---|---|
| **S01: Tabassum & Singh (2026), Sankh/Tilga**, SWAT | CH_N2 **0.04**; ALPHA_BF **0 as printed**; GW_DELAY **8.49 d**; GWQMN **996.50 mm**; SOL_K **12.31 mm/h**. Table 5, p. 6. [Full paper](https://ijsc.iaswc.com/index.php/ijsc/article/download/716/521) | Best geographic match. Our n classes include **0.04296**, 7.4% above 0.04, but our outlet is 53.0% below it. Printed zero alpha cannot establish an exact response time. Lag, shallow storage threshold and conductivity cannot be substituted for our reservoir constants, lower-zone threshold or transfer cap. |
| **S02: Padhiary et al. (2019), Jaraikela**, SWAT | v_ALPHA_BF **0.40 d⁻¹**; a_GW_DELAY **+280 d**; a_GWQMN **+2600 mm**; v_CH_K2 **18.29 mm/h**. Table 3, p. 116. [Full paper](https://iaswc.com/ijsc/index.php/ijsc/article/download/265/222) | Adjacent South Koel catchment. Its isolated baseflow recession has a **1.73 d** half-life, much faster than either of our isolated reservoirs. The two groundwater adjustments are not final absolute values. No fitted channel n is listed in this table. |
| **S03: Deltares/RMSI/JPS (2015), Tilga and Jaraikela**, SOBEK NAM technical report | Both use ckif **100** and ckbf **2000**, labelled **days**; Tilga/Jaraikela cqof **0.70/0.65**. Tables 4.3b–c, pp. 29–30. Anandpur has ckbf **500**, Table 5.27c. [Report](https://assets.publishing.service.gov.uk/media/57a0899ced915d3cfd000332/61183_ADB-MoU-Research-outputs_Vol5b-Modelling-Report-BB-Final.pdf) | These are expert-judgement settings in the calibrated model. Using the printed units, our upper constant is 60% below 100 and lower constant 65.1% below 2000; our lower constant is 39.6% above Anandpur's 500. **Conditional analogy only:** unit conventions and reservoir formulations need confirmation. |
| **S04: Swagatika et al. (2022), Brahmani/Jenapur**, SWAT | CH_N2 **0.04**; ALPHA_BF **1 d⁻¹**; GW_DELAY **1.5 d**; GWQMN **4423 mm**; RCHRG_DP **0.2**. Table 3, p. 1711. [Full paper](https://www.researchtrend.net/bfij/pdf/Streamflow%20Simulation%20of%20Brahmani%20River%20Basin%20using%20SWAT%20Model-Sonali%20Swagatika-292.pdf) | Same roughness comparison as S01, but a much larger downstream basin. Alpha implies a **0.69 d** isolated half-life. Application prefixes are absent; several other entries cannot safely be read as absolute physical values. |
| **S05: Paul et al. (2019), Baitarani/Anandpur**, SWAT and SHM | SWAT channel n **0.03**, ALPHA_BF **0.5 d⁻¹**, GW_DELAY **8 d**, spatial GWQMN **0–300 mm**; SHM channel n **0.015**. Table 1, calibrated column, PDF p. 7. [Article](https://www.mdpi.com/2073-4441/11/5/871), [published PDF](https://pdfs.semanticscholar.org/89e2/54eb1230ad68331c15d45f3f58094007a6d8.pdf) | Our outlet is **37.4% below** SWAT n and **25.3% above** SHM n. Two models for the same study already give different calibrated roughness. The reported GWQMN interval is spatial calibrated variation, not a single fitted value or a confirmation of our threshold. |
| **S06: Singh & Saravanan (2020), Ib**, SWAT | v_CH_N2 **0.1875**; v_ALPHA_BF **0.675 d⁻¹**; v_GW_DELAY **87.75 d**; v_GWQMN **1147.5 mm**. Table 3, p. 99. [DOI](https://doi.org/10.1016/j.hydres.2020.09.001), [author-uploaded full text](https://www.researchgate.net/publication/344271250_Simulation_of_monthly_streamflow_using_the_SWAT_model_of_the_Ib_River_watershed_India) | A nearby basin that **does not agree numerically** with our roughness: every one of our classes is lower, by **71.4–90.0%**. Its isolated baseflow half-life is **1.03 d**. |
| **S07: Rao, Bardhan & Patra (2020), Subarnarekha/Ghatsila**, SWAT | v_CH_N2 **0.12**; v_ALPHA_BF **0.28 d⁻¹**; r_GW_DELAY **+0.06**; r_GWQMN **+0.05**. Table 5, p. 213. [Full paper](https://journal.gnest.org/sites/default/files/Submissions/gnest_03191/gnest_03191_published.pdf) | Our roughness classes are **55.3–84.3% lower**. Recession half-life is **2.48 d**. The groundwater entries mean **+6% and +5%**, not 0.06 days and 0.05 mm. |
| **S08: Das, Prusty & Patra (2018 manuscript), Upper Baitarani**, SWAT | 1995 LULC: v_ALPHA_BNK **0.949**, v_CH_K2 **117.625 mm/h**. 2013 LULC: v_GW_DELAY **171.539 d**, v_ALPHA_BF **0.463 d⁻¹**. Tables 3 and 5, PDF pp. 7 and 9. [Institutional manuscript](https://dspace.nitrkl.ac.in/dspace/bitstream/2080/2948/1/2018_STIWM_ADas_Impact.pdf) | Separate land-cover scenarios must remain separate. The 2013 baseflow half-life is **1.50 d**. Bank-storage alpha and groundwater alpha describe different stores. CH_N2 appears in sensitivity results, but no fitted CH_N2 value was extracted. |
| **S09: Visakh et al., Brahmani/Baitarani**, SWAT presentation | ALPHA_BF **0.75 d⁻¹**; GW_DELAY **200 d**; GWQMN **3000 mm**; CN2 **+4%**; SOL_AWC **+9%**. Slide 6. [Presentation](https://swat.tamu.edu/media/115956/4-visakh_swat-e4-session.pdf) | Baseflow half-life **0.92 d**. One adjusted vector is shown without separate basin assignment. Presentation date is unverified; this is supporting evidence, not an additional peer-reviewed calibration. |
| **S10: ICID (2005), Brahmani**, BHIWA technical report | Sankh + Koel Karo sub-basin A: quick-runoff fraction **0.75**; excess-rainfall groundwater fraction **0.25**; groundwater recession coefficient **0.6**. Table 14, p. 27. [Report](https://icid-ciid.org/icid_data_web/cpsp_report2_web.pdf) | Regional water-accounting context. Neither the fractions nor the monthly-model recession coefficient can be numerically equated to our mm/day transfer cap or day-valued reservoir constants without the exact time convention. |
| **S11: Padhiary et al. (2018), Altuma/Brahmani**, SWAT | v_ALPHA_BF **0.20 d⁻¹**; a_GW_DELAY **+250 d**; a_GWQMN **+2500 mm**; v_SURLAG **3 d**. Table 2, p. 2798. [Full paper](https://ijcmas.com/7-5-2018/J.%20Padhiary,%20et%20al.pdf) | Same river system, smaller catchment. Baseflow half-life **3.47 d**. The groundwater entries are additions. The printed r_SOL_AWC value of 20 has ambiguous scaling and is not applied literally. |
| **S12: Nagireddy et al. (2022), Nagavali/Vamsadhara**, SWAT | Channel n **0.033/0.084**; shallow alpha **0.642/0.093 d⁻¹**; deep alpha **0.45/0.687 d⁻¹**. Table 4, PDF pp. 9–10. [Full paper](https://ssl.tamu.edu/media/97136/water-14-02960.pdf) | Broader regional context. Our outlet is **43.0%/77.6% lower** than the respective n values. Even the reported deep-store coefficients imply much faster isolated recession than our lower reservoir, although model storage structures differ. |
| **S13: Sanyal et al. (2014), Lower Damodar**, TELEMAC-2D | River n **0.037**, floodplain n **0.038**. [Article](https://doi.org/10.1080/02626667.2014.884718) | Our outlet is **49.2% lower** than river n; some map classes are closer. A lowland hydraulic reach is a weaker analogue for the Sankh. Floodplain roughness is not mixed into the channel comparison. |
| **S14: Sahoo et al. (2020), Baitarani/Anandapur**, HEC-HMS | Composite CN **71**, lag **2178 min**; distributed CN **74/67/78**, lag **1210/2280/2000 min**; Muskingum K **10/7 h**, X **0.17/0.30**. Tables 3–4, p. 683. [Full paper](https://mausamjournal.imd.gov.in/index.php/MAUSAM/article/download/56/55/230) | Actual fitted values are available, but none is an equivalent of our seven parameters. CN cannot be converted directly into Xinanjiang b; hydrograph/routing lag is not a groundwater time constant. Monthly prescribed baseflows are retained in the extraction CSV. |

## 3. Direct comparison: channel roughness

Our selected `CalChanMan1` is **0.53698957**. It multiplies the input roughness map; it is not itself a Manning n. The resulting values are:

| Original map n | Calibrated n | Active routing cells | Difference from Sankh paper n = 0.04 |
|---:|---:|---:|---:|
| 0.035 | **0.0187946** | 231; includes the outlet | −53.0% |
| 0.045 | **0.0241645** | 21,224 | −39.6% |
| 0.080 | **0.0429592** | 472 | +7.4% |
| 0.100 | **0.0536990** | 31,727 | +34.2% |

This means “one class is close to the Sankh paper” is true, but “our entire network matches the paper” is not. The closely matching class contains only **472 of 53,654 routing cells**. Cell count is not a measure of hydraulic influence. The expanded routing mask also includes many cells that are not comparable to a paper's single main-channel coefficient.

![Regional fitted channel roughness compared with our spatial values](regional_roughness.png)

The shaded interval shows spatial variation in our model, not a confidence interval. The line marks our outlet. All nine extracted main-channel estimates are shown, including the higher Ib and Subarnarekha values. Numerical differences for every map class and source are in [roughness_comparisons.csv](roughness_comparisons.csv); an exportable figure is available as [PDF](regional_roughness.pdf).

**Interpretation:** our calibrated channel roughness has partial regional numerical support. It is not uniformly close to the literature. Differences in channel width, slope, discretization, floodplain representation and calibration target affect the fitted n. Matching the newly expanded routing mask to the appropriate physical reaches is necessary before treating these coefficients as measured channel properties.

## 4. Comparison of groundwater response

LISFLOOD's selected upper/lower time constants are **40.00/697.80 days**. SWAT papers usually give a recession *rate*, `ALPHA_BF`, instead of a time constant. Comparing 697.8 directly with 0.4 is meaningless; the corresponding isolated drainage curves can be compared conditionally.

For our daily linear-reservoir coefficient `k = 1/T`, the idealized half-life is `ln(0.5) / ln(1 − 1/T)`: **27.38 d** for the upper reservoir and **483.33 d** for the lower. This excludes replenishment, percolation interactions and threshold activation.

SWAT's no-recharge relation is `Q(t) = Q(0) exp(−alpha × t)`, giving half-life `ln(2)/alpha`. This follows [SWAT theoretical documentation, equations 2:4.2.9–2:4.2.12, printed pp. 174–175](https://swat.tamu.edu/media/99192/swat2009-theory.pdf). LISFLOOD's process meaning is described in its [groundwater equations](https://ec-jrc.github.io/lisflood-model/2_13_stdLISFLOOD_groundwater/), and the installed equations were checked in the preceding local audit.

| Regional fitted coefficient | Idealized no-recharge half-life | Comparison with our response |
|---|---:|---|
| Sankh: 0 as printed | No finite half-life recoverable | Could be exact zero or limited reporting precision. It does not identify a 698-day constant. |
| Jaraikela: 0.40 | 1.73 d | Much faster than our isolated upper and lower stores |
| Altuma: 0.20 | 3.47 d | Much faster |
| Brahmani/Jenapur: 1.00 | 0.69 d | Much faster; paper has application-convention limitations |
| Baitarani SWAT: 0.50 | 1.39 d | Much faster |
| Upper Baitarani, 2013 LULC: 0.463 | 1.50 d | Much faster |
| Ib: 0.675 | 1.03 d | Much faster |
| Subarnarekha: 0.28 | 2.48 d | Much faster |

These comparisons indicate that **our isolated reservoir drainage is substantially slower than the nonzero SWAT examples**. They do not mean the complete SWAT hydrograph recedes that quickly: delayed recharge can sustain discharge, and the two models represent different stores. The [full recession comparison](recession_comparisons.csv) also includes the presentation and the southern Odisha basins.

The local NAM report gives a different picture: it assigns a long baseflow constant at Tilga/Jaraikela, explicitly through expert judgement. Its table labels ckbf in days but labels another “time constant,” ck12, in inverse hours. Until the implementation units are confirmed, the 2000 value is best retained as **reported local modelling evidence with unresolved units**, not used to certify our 697.8 days.

## 5. What the evidence says about each of our seven values

| Our fitted parameter | Value | Closest retrieved regional evidence | Assessment of numerical similarity |
|---|---:|---|---|
| UpperZoneTimeConstant | **40 d** | NAM interflow setting 100 days as printed; SWAT groundwater response coefficients | **Not closely corroborated.** NAM is only an analogy; nonzero SWAT coefficients give faster isolated drainage. GW_DELAY values are recharge lags and cannot validate 40 d. |
| LowerZoneTimeConstant | **697.802 d** | NAM baseflow settings 2000 at Tilga/Jaraikela and 500 at Anandpur, with unit caveat; SWAT baseflow coefficients | **Mixed and conditional evidence.** Long-storage settings exist locally, but no reliable one-to-one fitted value confirms 697.8 d. |
| GwPercValue | **1.998528 mm/d** | SWAT RCHRG_DP fractions; soil/channel conductivity values | **No equivalent fitted numerical benchmark recovered.** A transfer-rate cap is different from a recharge fraction or conductivity. |
| LZThreshold | **25.67934 mm** | Sankh SWAT GWQMN 996.5 mm; Ib 1147.5 mm; Jaraikela +2600 mm adjustment | **No like-for-like numerical confirmation.** Ours is numerically smaller than those absolute shallow-aquifer thresholds, but the models' stores and threshold equations differ; the Jaraikela number is an addition. |
| b_Xinanjiang | **2.002299** | Regional VIC studies located; no exact regional fitted b vector recovered; HEC-HMS/SWAT CN values available | **Unresolved.** Curve number is not the same infiltration-shape parameter. A meaningful VIC comparison requires its actual fitted values and compatible storage/area equations. |
| PowerPrefFlow | **0.978093** | Regional SWAT recharge, revap and conductivity settings | **Unresolved.** None of the extracted fitted values is the same preferential-bypass exponent. |
| CalChanMan1 | **0.536990 multiplier** | Actual channel n: 0.04 Sankh/Brahmani; 0.03/0.015 Baitarani; 0.1875 Ib; 0.12 Subarnarekha | **Partial numerical agreement after conversion to physical n**, with substantial differences for the outlet and several regional studies. |

“Unresolved” means the literature retrieved here does not answer the parameter's numerical correctness. It does not mean the value is wrong. Likewise, agreement with another calibrated model is not independent field validation.

Our current calibration target is the **GRRR modelled reference series**. The closest SWAT papers use observed gauge discharge and mostly evaluate monthly flow. Their parameter vectors therefore also reflect different input data, spatial aggregation, calibration periods and targets. No parameter replacement or simulation was performed for this review.

## 6. Papers found but not used as numerical evidence

| ID | Study / basin | Why a fitted comparison is absent |
|---|---|---|
| S15 | [Dwivedi et al. (2025), Sankh SWAT](https://doi.org/10.53550/EEC.2025.v31i02s.033) | Full fitted table not retrieved; exact-basin priority access gap |
| S16 | [Paul & Mishra (2018), Brahmani/Baitarani](https://iwrs.org.in/journal/january2018/1jan.pdf) | Retrieved tables provide definitions/sensitivity, not an extracted fitted vector |
| S17 | [Uniyal et al. (2015), Upper Baitarani](https://doi.org/10.1002/hyp.10446) | Full fitted table not retrieved |
| S18 | [Chintalacheruvu et al. (2022), Upper Baitarani](https://doi.org/10.1007/s40899-022-00769-z) | Publisher preview does not expose the needed values |
| S19 | [Paul et al. (2020), Brahmani/Subarnarekha SHM](https://doi.org/10.1111/nrm.12283) | Parameter list recovered; basin fitted vector not extracted |
| S20 | [Das et al. (2018), eastern Indian basins, VIC](https://doi.org/10.1007/s12040-018-0921-8) | Abstract/author-deposit record recovered; fitted values not accessible in retrieved text |
| S21 | [Shah & Mishra (2020), VIC-SIMGM](https://doi.org/10.1029/2019WR026284) | Main article checked; regional fitted vector not recovered |
| S22 | [Tiwari & Mishra (2022), VIC](https://doi.org/10.1029/2021JD035737) | Main article checked; fitted regional values not recovered |
| S23 | [Naha et al. (2021), Mahanadi including Sundergarh, VIC](https://hess.copernicus.org/articles/25/6339/2021/) | Figure 6b shows behavioural ensembles, not a recovered exact vector; no values guessed from the plot |
| S24 | [Mandal et al. (2026), Brahmani SWAT](https://doi.org/10.51583/IJLTEMAS.2026.150600155) | Full fitted table not retrieved; baseflow-filter alpha 0.925 is a postprocessing coefficient |
| S25 | [Panda et al. (2021), Upper Subarnarekha SWAT](https://doi.org/10.1007/s12517-021-07170-8) | Retrieved sensitivity statistics were not mistaken for fitted values |

These gaps especially limit a numerical judgement on infiltration shape and exact-basin groundwater settings. No local LISFLOOD fitted vector matching all seven parameters was recovered in this search. This is a statement about the evidence obtained, not proof that such work does not exist.

## 7. Data and reproducibility

- [study_inventory.csv](study_inventory.csv): 25 study records, full titles, links, extraction status and limitations.
- [extracted_parameters.csv](extracted_parameters.csv): 247 transcribed parameter/scenario entries, including values that have no LISFLOOD equivalent.
- [our_parameters.csv](our_parameters.csv): seven selected values read directly from the saved run.
- [roughness_comparisons.csv](roughness_comparisons.csv): 36 comparisons, covering all four spatial roughness classes against nine published channel estimates.
- [recession_comparisons.csv](recession_comparisons.csv): 13 conditional rate/half-life comparisons, including the printed-zero case.
- [build_review.py](build_review.py): source transcription and calculation script; regenerates the CSVs and figure using saved results only.

Run with the project's LISFLOOD Python environment. Checks verify the selected multiplier, roughness conversion, study references, unique extraction keys and comparison counts. The plot was visually inspected. Literature values were checked against the cited fitted-value columns; source ambiguity is retained rather than silently corrected.

Local inputs: `selected_validation/parameters.json` from the run above, and the prior audit's `effective_channel_roughness.csv` and `audit_summary.json`. The prior audit retains input hashes and model-equation checks. This review supplies the regional fitted-value comparison that the earlier bounds-oriented review did not provide.
