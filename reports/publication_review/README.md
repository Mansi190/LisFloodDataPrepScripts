# Can the LISFLOOD project support a CS or ML conference paper?

**Assessment on 13 December 2026** · [Two-page illustrated brief](publication_brief.pdf) · [Evidence and reproduction](#reproduce-the-checks)

**Yes. I would prepare a short applied computing paper and run a focused validation experiment before submission.** The most promising result is a way to detect a misplaced drainage network even when the simulation passes its water balance check. If the intended audience specifically wants machine learning, the experimental archive supports a second question about transferring calibration choices between basins. The current evidence for that question is preliminary.

## What you have built

The [14-stage pipeline](../../scripts/pipeline/pipeline.py) builds 300 m inputs from terrain, land cover, soil and meteorological data. The [calibration workflow](../../scripts/CALIBRATION.md) adds network tracing, catchment extraction, parameter search, water accounting and a separate evaluation period. The individual trial settings, discharge files and dashboards make it possible to investigate failures without running hundreds of simulations again. That recorded evidence is a research asset.

| Evidence I checked | What it establishes |
|---|---|
| [Sankh single outlet](../../regions/lev6_4061001260_single/calibration/experiments/calibration_4120998630_20261123_runtime2/summary/selected_results.json) | 368 scored trials, selected trial 10_11, 3,652 calibration days and 1,827 later evaluation days. Both default and selected runs passed the project's water balance test. |
| [Gunupur single outlet](../../regions/lev12_4121059830_catchment/calibration/run_01/preparation.json) | 304 scored trials through generation 8 in this review. Best calibration KGE′ of 0.861. I found no corresponding held-out result in the run summary. |
| [Nested Sankh experiments](../../regions/lev6_4061001260_single/reports/calibration_dashboard/README.md) | Useful for studying dependencies and robustness. The December experiment uses connected catchments, a different scoring window and 11 parameter columns. Counting these as independent seven-parameter replications would overstate the evidence. |

The preparation and simulations predate this review. I added the terrain scan, baseline comparisons, and exploratory ML tests below. All use saved files. I did not launch, modify or stop a calibration.

## My first choice for a paper

**Working title — Detecting hidden drainage-grid offsets before hydrological model calibration**

Can a check that compares the direction of water flow with local terrain catch spatial errors that survive conventional file and connectivity checks?

The [existing terrain audit](../../regions/lev6_4061001260_single/reports/atlas/01_grid_topography.md) already flagged an indexing risk. The [upscaling routine](../../scripts/pipeline/topographyMapsScript.py#L167) chooses 30 m blocks by array position starting from zero. The fine elevation model includes a buffer around the 300 m grid. The elevation averaging code uses map coordinates. These operations can assign two different locations to the same array index, even when the output files have matching coordinates.

I tested the saved **calibration** drainage graphs. For each directed link I asked whether its receiving cell has a lower mean elevation. I held the links fixed and varied where I sampled the 30 m elevation model. The 300 m block means at zero offset agree with the mapped coarse elevation grid to within 0.001 m. Both local drainage file formats agree on active cells. The Sankh drainage file hashes match the run manifest.

| Network | Links | Downhill at mapped location | Downhill if the buffer is ignored | Best terrain sampling offset |
|---|---:|---:|---:|---|
| Sankh | 53,653 | 53.1% | 89.2% | 2,010 m west and 2,010 m north |
| Gunupur | 76,823 | 90.2% | 51.7% | Zero |

The [scan](offset_scan.csv) searched ±2.4 km in both axes at 300 m intervals and refined the best location at 30 m intervals. It used a fixed set of interior links at every offset, dropping 50 edge links at Gunupur. The percentages in the table use all links at the two specified locations. [Numerical results](routing_check.csv)

The Sankh peak exactly matches the 67 fine pixels between the two origins on each axis. This is strong evidence of a spatial mismatch. The diagnostic alone cannot tell us how much it changed the hydrograph. A correctly routed subcell channel can pass through a cell of higher mean elevation. The Gunupur result also cautions against assuming that every archived grid came from today's code. Do not mechanically translate either network by the measured offset.

### The experiment that would make this defensible

1. **Establish an independent reference.** Preserve both archive versions. In a separate directory, obtain the precise fine-grid window from the two spatial transforms, retain the buffer during terrain conditioning, then trace the correct blocks. Rebuild affected channel lengths, upstream areas, catchments and dependent maps. Check outlet identity, tributaries and main-stem position against independent river lines or imagery. Trace the same physical outlet in each version.
2. **Test known errors.** On independently checked grids introduce blind row, column and diagonal offsets, including partial coarse cells and true zero shifts. Include flat and steep areas and additional independent basins. Hold out entire basins when choosing thresholds. Compare the scan with metadata checks, connectivity and outlet-area checks, and a simple direction-versus-slope check at zero shift. Report error in recovered offset, missed errors, false alarms on clean grids, runtime and peak memory.
3. **Measure consequences separately.** Compare archived and regenerated Sankh using the same forcing, dates and fixed parameters first. Report changes in catchment overlap, reach alignment, contributing area, flow and water balance. Refit both with equal budgets only if studying whether calibration conceals the problem. A paper limited to detecting offsets can be evaluated on known shifts and independent maps even when measured discharge is unavailable.
4. **Make it reusable.** Release a small synthetic example with known truth, coordinate-aware tests, versioned settings, and a runnable check that needs no cloud credentials. The existing regeneration instructions rely on local data, external accounts and large files outside Git. Test a clean checkout and document data permissions before distributing an artifact.

The contribution would be a tested, inexpensive way to detect spatial inconsistency before costly calibration. A single corrected indexing bug is insufficient. A useful negative result would identify terrain or channel types on which the check is unreliable.

## The ML paper I would investigate next

**Working title — When do parameter rankings transfer across river basins during evolutionary calibration?**

I verified the seven parameter values in the trial XML and recomputed the calibration score from daily discharge for all 672 selected trials. The maximum score discrepancy was below 10⁻¹². The two runs share a seed, bounds, reference product and the same 48 starting parameter vectors. Matching by the actual seven values matters because trial IDs differ. The [starting rankings](starting_ranks.csv) have Spearman correlation **0.995** and identical top-five membership. Each basin's best starter ranks third in the other. The final fitted parameters can still differ substantially.

I trained a 100-tree Extra Trees regressor on one basin's initial 48 trials and predicted KGE′ from parameters alone for later batches in the other basin. I reversed the direction, removed repeated parameter vectors, and used generations 1–8 in both cases. Each batch contained 28–32 new vectors. For a five-candidate shortlist I compared the best actual score with the exact expected best score of five uniformly sampled candidates without replacement.

| Source → target | Gain in first offspring batch | Mean gain in batches 2–8 |
|---|---:|---:|
| Sankh → Gunupur | +0.340 | −0.0068 |
| Gunupur → Sankh | +0.352 | +0.0014 |

For tree seed 0, the shortlist beat the random expectation in only 5 of the 14 later batches. The later mean gain was −0.0027. Averaging over 20 tree seeds gave −0.0024 and linear regression gave −0.0024. [Per-batch results](transfer_replay.csv)

**Early screening looks promising.** The evolving populations soon contain many good candidates, making random shortlists competitive. The first offspring vectors are also shared across runs. The early-versus-late distinction was noticed after examining these data. There are two target basins, one shared optimizer seed and a suspected Sankh alignment problem. These results support a hypothesis. They establish neither a general advantage for ML nor a runtime saving.

**For a stronger ML submission**, test a procedure that transfers rankings only at initialization, then learns from target-basin trials or falls back to ordinary search. Compare against random or space-filling search, unmodified LisCal, direct reuse of the source rankings, and target-only learning. Use independently seeded, live searches with equal simulation budgets and worker counts. Hold whole basins out, group nested stations together, and report best score versus simulator calls, wall time, training cost, failed runs and variation across optimizer seeds. Check that reduced computation preserves performance on untouched years. A fixed replay cannot generate the offspring that a different selection policy would have produced.

## What the discharge scores mean

The [downloader](../../scripts/calibration/grrr_discharge_for_gauges.py) selects the **reanalysis** in Google's GRRR model store 8583a5c2 v0. [Google describes the model and reanalysis here](https://research.google/blog/a-flood-forecasting-ai-model-trained-and-evaluated-globally/). These comparisons measure model agreement. The 2016–2020 GRRR discharge was withheld from the single-outlet optimizer, but the initialization used weather through 2020. The [Sankh land-cover audit](../../regions/lev6_4061001260_single/calibration/experiments/calibration_4120998630_20261123_runtime2/fraction_audit.json) records a static 2024–2025 map. Call this a retrospective simulation. Claims about real-time flood prediction or independent field accuracy need separate evidence.

**Sankh, 2016–2020.** Modified Kling–Gupta efficiency (KGE′) rewards agreement in correlation, mean and relative variability, with 1 as the best score. Mean absolute error (MAE) gives the average daily difference in flow units. I added two simple comparisons using only 2006–2015 to estimate their parameters.

| Daily series | KGE′ | MAE, m³/s | Mean bias | High days matched out of 76 | Extra high days flagged |
|---|---:|---:|---:|---:|---:|
| Project defaults | −0.014 | 81.69 | +26.7% | 70 | 295 |
| Calibrated LISFLOOD | 0.622 | 43.04 | +24.3% | 63 | 230 |
| One GRRR mean for each calendar month | 0.679 | 22.20 | −0.8% | 0 | 0 |
| Calibrated flow multiplied by 0.83939 | 0.707 | 37.91 | +4.3% | 44 | 140 |

The monthly baseline beat the calibrated run on KGE′ in four of five individual years. It missed every day above the training GRRR 95th percentile of 267.13 m³/s. The calibrated model captured 63 such days, with many extra exceedances. The last row uses the training reference mean divided by the training simulation mean. It rescales the output only and has no separate mass balance guarantee. The threshold is exploratory, with no implication of a local flood warning level. [Full scores and yearly breakdown](sankh_scores.csv)

For a river-performance paper, first match station coordinates, drainage area, river branch, measurement units and date coverage. The CWC lists [Odisha](https://nwdp.nwic.gov.in/dataset/river-discharge-manual-dailly-central-water-commission-cwc/resource/1286575d-3616-499a-a9db-45ed33f103e8) and [Jharkhand](https://nwdp.nwic.gov.in/dataset/river-discharge-manual-dailly-central-water-commission-cwc/resource/29fddd3b-2ff0-4bcb-99aa-9234aa6778aa) daily data. [CAMELS-IND v2.2](https://zenodo.org/records/14999580) is another lead. I have not established an exact observed series for either modeled outlet. Check possible overlap with the GRRR training data. Compare GRRR itself, default LISFLOOD and calibrated LISFLOOD on the same measured days. Reserve a new test period or new basins for any method developed after seeing these results.

## What prior work rules out as a novelty claim

| Related work | Implication for this project |
|---|---|
| [JRC calibration guide](https://ec-jrc.github.io/lisflood-usecases/4_calibration.html) and [large-scale surface field preparation](https://hess.copernicus.org/articles/28/2991/2024/) | DEAP calibration and Earth Engine preparation already have precedent. Identify what the new test detects and measure its benefit. |
| [Iterative Hydrography Upscaling](https://hess.copernicus.org/articles/25/5287/2021/) and [alignment of terrain and river lines](https://www.mdpi.com/2220-9964/9/5/334) | Distinguish a diagnostic for a finished raster graph from existing network construction and alignment approaches. Compare with those approaches where they answer the same question. |
| [USGS study of calibration using simulated flows](https://www.usgs.gov/publications/calibration-usgs-national-hydrologic-model-ungauged-basins-using-statistical-site) | Fitting to simulated discharge has precedent. Show downstream value against measurements if making a hydrological claim. |
| [Evolutionary calibration with a surrogate](https://www.mdpi.com/2073-4441/16/5/652) and [SUMMA emulator experiments](https://hess.copernicus.org/articles/29/4515/2025/) | The ML opportunity is to establish when cross-basin screening helps, how it fails, and whether a policy can save evaluations. Simply adding a regressor would be weak. |

This was a targeted comparison with related work. It does not establish priority for either proposed method.

## Where to submit

The dates below come from official calls checked on 13 December 2026. Pick one venue for substantially the same submission.

| Venue | Deadline | Fit and publication route |
|---|---|---|
| [MIGARS 2027](https://migars2027.org/call-for-papers/), IIIT Hyderabad | [1 February 2027](https://migars2027.org/important-dates/) | My first choice for a focused four-page application paper. Tentative track 6 includes water applications. The call specifies peer review. Verify the publisher and indexing if your institution has a requirement. |
| [International Conference on Computational Science 2027](https://www.iccs-meeting.org/iccs2027/call-for-papers/) | [5 February 2027, AoE](https://www.iccs-meeting.org/iccs2027/important-dates/) | Stronger fit if the goal is a computer science proceedings paper. A 6–8 page short paper including references and appendices goes into Springer LNCS if accepted. Demonstrate relevance to automated simulation beyond LISFLOOD. |
| [GIScience 2027](https://geods.github.io/GIScience2027/index.html) | 2 April 2027, AoE, for short papers | Allows more time for spatial experiments. About six pages, peer reviewed, DOI via Zenodo or similar. LIPIcs is for full papers. |
| [GECCO 2027](https://gecco-2027.sigevo.org/call-for-papers/) | 25 January 2027 for poster-only papers | Consider only if the ML study advances. The [Learning for Evolutionary Computation track](https://gecco-2027.sigevo.org/Track?itemId=2671) covers expensive objective functions. Up to four pages including references, ACM Companion Proceedings, in-person presentation. |

If a ranking study uses this review, record exactly how the assistant helped design experiments, generate code, analyze results and prepare figures. GECCO's call explicitly covers AI-use disclosures and runnable code. Check the chosen venue's current policy. Keep a versioned record of the human verification and write the submission in your own words.

## Reproduce the checks

Run from the project root with the local experiment archives present and the lisflood5 environment active. These commands regenerate only the five review CSVs. The PDF is a dated visual summary. Large experiment files and the PDF are excluded by this repository's Git rules.

```sh
python -B reports/publication_review/check_routing.py
python -B reports/publication_review/check_evidence.py
```

The scripts use Python 3.12, NumPy 2.2.6, pandas 2.3.3, SciPy 1.18.1, scikit-learn 1.9.1, Rasterio 1.5.2 and netCDF4 1.7.4 in this workspace. [Terrain check](check_routing.py) · [Trial verification and ML replay](check_evidence.py)
