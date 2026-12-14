# Scientific review follow-up

The fresh single-gauge 4120998630 v2 calibration was launched on 2026-10-12.
The items below remain open scientific review tasks; running calibration does not
close them. The gauge-placement and multi-station settings sections concern the
older five-station basin 4061001260 setup and its provisional placement rules.

## Preparatory run, normal run, and warm-up

The conceptual explanation is in [Understanding the modelling workflow](../docs/MODELLING_WORKFLOW.md).
The sensitivity checks below still require evidence before scientific closure.

- Explain why LISFLOOD runs over the full 2003–2020 period before calibration:
  is that full period necessary, and what would justify a shorter preparatory run?
- Distinguish the fresh experiment's separate 2003–2020 preparatory simulation
  from its normal calibration simulation (2003–2015), excluded warm-up
  (2003–2005), fitted period (2006–2015), and held-out validation (2016–2020).
- Trace which initial states and climatological recharge estimates the preparatory
  run supplies, and why it is repeated for each parameter candidate. Review the
  execution sequence and computational cost rather than assuming the preparatory
  pass is an additional scored calibration run.
- Check soil and groundwater state convergence to justify the preparatory period
  and three-year warm-up. Document evidence before closing this item.
- Assess use of validation-era meteorological forcing in initialization: compare
  the current retrospective setup with initialization using training-era forcing
  only. Validation discharge must remain excluded from parameter fitting.

Review and any comparison experiments remain pending. Do not alter the active
calibration to carry out this review.

## Gauge coordinates and placement

- Trace catalogue longitude/latitude through CRS conversion, pixel indexing,
  snapping, reporting maps, calibration station coordinates and plotted markers.
- Review `scripts/pipeline/make_outlets.py`: `round` versus pixel-centre indexing,
  square search window versus a true distance radius, upstream-area matching,
  distance tie-breaking, 20% area tolerance, channel membership and duplicate cells.
- Compare cached `regions/lev6_4061001260_single/inputs/raw/facc_snapped.tif`, `ldd.tif`, `ldd.nc` and the repaired
  `ldd.map` actually used by calibration. Check accumulation and network consistency.
- Review `scripts/pipeline/make_inflow.py`, `align_station`, and all other places
  that move coordinates. Catalogue coordinates must remain recorded unchanged.
- Review CAL_2 inlet placement: it moves upstream outlets one cell downstream,
  and may move them farther to resolve inlet collisions. These are inflow boundary
  cells, not new physical gauge positions.
- Plot original and model positions with connecting lines and displacement distances.
  Inspect river identity and upstream topology, not just matching drainage area.
- Current candidate placements are kilometres from catalogue locations. Resolve
  this before accepting the station placement for scientific use.

## Calibration settings

- Review forcing, prerun, calibration/validation split and station spin-up dates.
- Review parameter ranges, objective (KGE), DEAP population/generations and stopping.
- Review upstream/downstream order, inflow files and interstation masks.
  Prepared order: 2/3/4 before 1, then 5. Inflows are required only for 1 and 5;
  stations 2/3/4 use no inflow. Check the TSS-header ObsID to raster-ID mapping.
- Check the gap between the current prerun end (2008-12-31) and the calibration
  run start (2011-07-03); understand how stored states are transferred across it.
- Choose worker count after a RAM/CPU benchmark on the intended Ubuntu host.
- Review portability of paths and dependencies before transferring the workspace.
- GRRR discharge is modelled reanalysis, not measured gauge discharge. Four selected
  locations are not quality-verified in the local catalogue; assess suitability.
- Revisit plotting compatibility and required optional spatial diagnostics.

## Start condition

Wait for the user's explicit instruction to start. Preparation and validation of
files do not authorise CAL_6, CAL_7, or a LISFLOOD simulation.
