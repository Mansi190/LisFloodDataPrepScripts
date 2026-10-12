# Boundary-gauge inflow preparation

This folder holds the user-supplied boundary gauges and the code for identifying
where their rivers enter the configured LISFLOOD ROI.

## Inputs

- `boundary_gauges.csv`: original gauge coordinates in WGS84 (EPSG:4326), with
  columns `gauge_id,longitude,latitude`. Use the GRRR gauge ID where available.
  The 14 IDs were supplied by the user. Coordinates were copied without rounding
  from `streamflow/google/floodhub_all_noncwc_gauges_india.csv` and checked against
  `streamflow/google/floodhub_all_gauges_world.csv`; the catalogues agree for all
  14 records. Preserve the user-specified row order.
- ROI: `ROI_SHAPEFILE` from `../pipeline_config.py`.
- Drainage lines: the Earth Engine asset
  `projects/corestack-datasets/assets/datasets/drainage-line/pan_india_drainage_lines`.

Preserve the supplied coordinates. Record any snapped coordinates separately.

## Run

From the repository root, in an environment with geopandas, shapely 2, pandas,
numpy, pyproj, matplotlib, and earthengine-api:

```bash
python scripts/pipeline/Inflow/prepare_boundary_inflows.py
```

The local environment with those dependencies is
`/opt/homebrew/Caskroom/miniconda/base/envs/lisflood-pcraster/bin/python`.
Earth Engine must already be authenticated; the script uses the configured
`GEE_PROJECT` and does not start an interactive authentication flow.

To process an existing CoreStack vector export without Earth Engine:

```bash
python scripts/pipeline/Inflow/prepare_boundary_inflows.py --network /path/to/network.geojson
```

The file needs a CRS, LineString geometry, and the original `ORDER`, `start_node`,
and `end_node` fields. `source_index` is retained where available. Use a network
extending beyond the gauges and the ROI; clipping at the ROI removes the external
connections we need to trace.

Options include `--gauges`, `--roi`, `--out-dir`, `--context-km` (default 10),
`--max-snap-m` (500), `--ambiguity-m` (30), `--download-only`, and `--no-plots`.
The snap limits are screening assumptions, not verified positional accuracy.

## Algorithm

1. Load the supplied gauges and configured ROI. Use a local UTM CRS for distances.
2. Download complete CoreStack reaches intersecting the combined ROI/gauge bounds
   plus context. Cache all orders and attributes, with a request manifest and
   resumable pages. Reuse completed caches offline. A different extent uses a
   different cache key.
3. Build an undirected graph from the explicit coordinate IDs in `start_node` and
   `end_node`. Normalize IDs to seven decimal places (about a centimetre). Do not
   infer connections just because separate lines pass near each other. Geometry
   endpoints are aligned to these nodes; discrepancies over 5 m invalidate the
   component. Vertex order is not assumed to be flow direction.
4. At each interior junction, enumerate the possible outgoing reaches. An option
   is valid only when its order equals the maximum incoming order, incremented
   by one if at least two incoming reaches share that maximum. Two-edge nodes
   require equal orders. Leaves and nodes within 100 m of the download boundary
   do not seed direction, since their neighbourhood may be incomplete.
5. Iteratively eliminate orientations inconsistent with neighbouring junctions.
   Accept an edge's direction only when one possibility remains. Locally
   inconsistent junctions become barriers: no direction is propagated across them
   and no gauge trace crosses them. Consistent sections on either side can still
   be resolved independently. Components with loops/duplicate connections,
   contradictory propagation, or endpoint discrepancies are flagged.
6. Match each gauge to the closest reach within the snap limit. If another reach
   is within `--ambiguity-m` of that best distance, report an ambiguous match.
   This includes gauges near junctions; manual review may be necessary. Nearest
   reach matching alone cannot verify that it is the intended physical river.
7. Trace resolved downstream edges from the matched position. Record the first
   crossing followed by a positive-length path inside the ROI. A boundary touch
   or a path along the boundary is not an entry. Stop and record unresolved
   directions, missing links, or network-extent limits.
8. Flag other supplied entry candidates encountered downstream along each accepted
   path, to identify nested contributions. This is a screening check, not an
   automatic choice of independent discharge inputs.

This method uses CoreStack connectivity and stream order. It does not use
HydroBASINS routing, a DEM, or the existing LISFLOOD LDD to infer these directions.

Review overlapping upstream contributions and confirm that proposed inlet cells
route correctly on the LISFLOOD grid before using them in calibration.

## Generated outputs

Store downloaded network data, caches, candidate tables, traced paths, diagnostic
maps, and eventual model inflow files under `inputs_to_lisflood/inflow/` at the
repository root. Keep generated outputs out of this source folder.

| Output | Purpose |
| --- | --- |
| `boundary_gauge_entries.csv` | One row per supplied gauge, original/matched coordinates, status, entry location, trace length and nested candidates |
| `gauge_match_candidates.csv` | Closest and competing matches, including order and snap distance |
| `network_directions.csv` | Reach IDs, original feature IDs, directions relative to metadata start/end nodes, and component issues |
| `network_problem_nodes.geojson` | Junctions whose incident orders cannot satisfy Strahler, treated as tracing barriers |
| `original_gauges.geojson`, `matched_gauges.geojson` | Original and matched positions |
| `traced_paths.geojson`, `candidate_entries.geojson` | Traced paths and candidate ROI crossings in WGS84 |
| `roi.geojson` | ROI used in the review |
| `display/inputs/generated/inflow/inflow/maps/boundary_gauges_overview.png` | All gauges, stream orders, ROI, paths and entries |
| `display/inputs/generated/inflow/inflow/maps/<gauge_id>.png` | Individual gauge review maps |
| `review_manifest.json` | Inputs, method, thresholds and outcome counts |
| `cache/` | Original network download pages, metadata and plotting cache |

The output stage is **candidate review**. `entry_candidate` indicates a connection
supported by this network and these assumptions; it does not certify the gauge
match or the physical accuracy of the source network. Terminal paths without
entry cannot prove disconnection beyond the downloaded network. All rows have
`ready_for_calibration=False`.

The script does not yet map crossings onto the 300 m LISFLOOD network, fetch GRRR
discharge, write forcing maps/TSS, or launch calibration. Review river identity,
overlapping upstream contributions, the gauge-to-boundary intervening area and
travel time before using the selected entries as model inflows.

## Verification

```bash
python -m unittest discover -s scripts/pipeline/Inflow -p 'test_*.py' -v
```

The tests use synthetic networks to check direction propagation, ambiguity,
inconsistent orders, cycles, boundary clipping, actual entries versus tangential
touches, and competing gauge matches. They require no network access.
