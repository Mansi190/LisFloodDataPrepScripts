"""Audit all experiment gauges against the actual LISFLOOD LDD and channel grid.

Writes candidates and diagnostics only. A nearest candidate is not an approved
outlet: published NEXT_DOWN links and cell collisions are checked separately.
Run in the lisflood-pcraster environment.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pcraster as pcr
import rasterio
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/pipeline'))
from channels import load_upstream_area

DEFAULT = ROOT / 'regions/lev6_4061001260_single/calibration/experiments/noncwc_all_4061001260'
OFFSETS = {1: (1, -1), 2: (1, 0), 3: (1, 1), 4: (0, -1),
           6: (0, 1), 7: (-1, -1), 8: (-1, 0), 9: (-1, 1)}


def downstream_path(ldd, row, col):
    """Strict downstream cells, stopping at a pit or the domain edge."""
    seen = {(row, col)}
    path = set()
    while int(ldd[row, col]) in OFFSETS:
        dr, dc = OFFSETS[int(ldd[row, col])]
        row, col = row + dr, col + dc
        if not (0 <= row < ldd.shape[0] and 0 <= col < ldd.shape[1]):
            break
        if (row, col) in seen:
            raise ValueError('Cycle in the model LDD')
        if not 1 <= ldd[row, col] <= 9:
            break
        seen.add((row, col))
        path.add((row, col))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment-dir', type=Path, default=DEFAULT)
    parser.add_argument('--radius-m', type=float, default=5000)
    parser.add_argument('--area-tolerance', type=float, default=.20)
    args = parser.parse_args()
    out = args.experiment_dir.resolve()
    if args.radius_m <= 0 or not 0 < args.area_tolerance < 1:
        parser.error('Radius must be positive and area tolerance between 0 and 1')
    out.mkdir(parents=True, exist_ok=True)
    gauges = pd.read_csv(out / 'gauges.csv').sort_values('gauge_id').reset_index(drop=True)
    if gauges.gauge_id.duplicated().any():
        raise ValueError('Duplicate gauge IDs')
    gauges.insert(0, 'ObsID', np.arange(1, len(gauges) + 1))
    gauges['HYBAS_ID'] = gauges.gauge_id.str.replace('hybas_', '', regex=False).astype('int64')
    gauges = gauges.merge(pd.read_csv(ROOT / 'regions/lev6_4061001260_single/GRRR/gauge_hydrobasins_metadata_4061001260.csv'),
                           on='HYBAS_ID', validate='one_to_one', how='left')
    if gauges.UP_AREA.isna().any() or (gauges.UP_AREA <= 0).any():
        raise ValueError('Missing or invalid published upstream area')
    roi = gpd.read_file(ROOT / 'regions/lev6_4061001260_single/roi/hydrobasins_roi_lev6_4061001260/hydrobasins_roi_lev6_4061001260.shp')
    points = gpd.GeoDataFrame(gauges, geometry=gpd.points_from_xy(gauges.longitude, gauges.latitude), crs=4326)
    if not points.geometry.apply(roi.to_crs(4326).geometry.union_all().covers).all():
        raise ValueError('Catalogue contains gauges outside the requested ROI')
    with rasterio.open(ROOT / 'regions/lev6_4061001260_single/inputs/maps/area.tif') as src:
        transform, crs, mask = src.transform, src.crs, src.read(1) > 0
    with rasterio.open(ROOT / 'regions/lev6_4061001260_single/inputs/maps/chan.tif') as src:
        if src.transform != transform or src.crs != crs or src.shape != mask.shape:
            raise ValueError('Channel map does not match the model grid')
        channels = src.read(1) > 0
    ldd_path = ROOT / 'regions/lev6_4061001260_single/inputs/maps/ldd.map'
    pcr.setclone(str(ldd_path))
    clone = pcr.clone()
    if (clone.nrRows(), clone.nrCols()) != mask.shape or not np.allclose(
            [clone.west(), clone.north(), clone.cellSize()], [transform.c, transform.f, transform.a]):
        raise ValueError('LDD and geographic grid are not aligned')
    ldd = pcr.readmap(str(ldd_path))
    ldd_array = pcr.pcr2numpy(ldd, 255)
    accumulation = load_upstream_area(ROOT / "regions/lev6_4061001260_single/inputs/maps")
    rr, cc = np.where(mask & channels & np.isfinite(accumulation))
    xx, yy = (np.asarray(a) for a in rasterio.transform.xy(transform, rr, cc))
    to_model = Transformer.from_crs(4326, crs, always_xy=True)
    to_geo = Transformer.from_crs(crs, 4326, always_xy=True)
    all_candidates, audit, candidates_by_id = [], [], {}
    for g in gauges.itertuples():
        x, y = to_model.transform(g.longitude, g.latitude)
        distance = np.hypot(xx - x, yy - y)
        relative_error = abs(accumulation[rr, cc] - g.UP_AREA) / g.UP_AREA
        eligible = np.flatnonzero((distance <= args.radius_m) & (relative_error <= args.area_tolerance))
        eligible = eligible[np.lexsort((relative_error[eligible], distance[eligible]))]
        candidates_by_id[g.HYBAS_ID] = [(int(rr[j]), int(cc[j])) for j in eligible]
        nearest = int(np.argmin(distance))
        record = dict(ObsID=g.ObsID, gauge_id=g.gauge_id, HYBAS_ID=g.HYBAS_ID,
                      NEXT_DOWN=g.NEXT_DOWN, longitude=g.longitude, latitude=g.latitude,
                      original_x=x, original_y=y, qualityVerified=g.qualityVerified,
                      published_upstream_km2=g.UP_AREA, candidate_count=len(eligible),
                      nearest_channel_distance_m=float(distance[nearest]),
                      nearest_channel_upstream_km2=float(accumulation[rr[nearest], cc[nearest]]),
                      status='CANDIDATE_REQUIRES_TOPOLOGY_CHECK' if len(eligible) else 'NO_LOCAL_AREA_MATCH')
        matching = np.flatnonzero(relative_error <= args.area_tolerance)
        if len(matching):
            k = matching[np.argmin(distance[matching])]
            record['nearest_area_match_distance_m'] = float(distance[k])
        for rank, j in enumerate(eligible, 1):
            lon, lat = to_geo.transform(xx[j], yy[j])
            candidate = dict(ObsID=g.ObsID, gauge_id=g.gauge_id, rank=rank,
                             row=int(rr[j]), col=int(cc[j]), x=xx[j], y=yy[j],
                             longitude=lon, latitude=lat, distance_m=distance[j],
                             upstream_km2=float(accumulation[rr[j], cc[j]]), area_error_fraction=relative_error[j])
            all_candidates.append(candidate)
            if rank == 1:
                record.update({f'candidate_{k}': v for k, v in candidate.items()
                               if k not in ['ObsID', 'gauge_id', 'rank']})
        audit.append(record)
    audit = pd.DataFrame(audit)
    pd.DataFrame(all_candidates).to_csv(out / 'placement_candidates.csv', index=False)
    gauges.to_csv(out / 'gauge_metadata.csv', index=False)
    # Evaluate both nearest choices and whether ANY candidate pair can respect
    # each direct published link. Intermediate unselected basins are not inferred.
    paths, links = {}, []
    for g in gauges.itertuples():
        if g.NEXT_DOWN not in candidates_by_id:
            continue
        ups, downs = candidates_by_id[g.HYBAS_ID], candidates_by_id[g.NEXT_DOWN]
        compatible = 0
        for cell in ups:
            if cell not in paths:
                paths[cell] = downstream_path(ldd_array, *cell)
            compatible += sum(d in paths[cell] for d in downs)
        nearest_ok = bool(ups and downs and downs[0] in paths[ups[0]])
        links.append(dict(upstream_gauge=g.gauge_id, downstream_gauge=f'hybas_{g.NEXT_DOWN}',
                          compatible_candidate_pairs=compatible, nearest_choices_connected=nearest_ok,
                          status='NO_CANDIDATE_FOR_ENDPOINT' if not ups or not downs else
                          'NO_CONNECTED_CANDIDATE_PAIR' if not compatible else
                          'NEAREST_CHOICES_CONNECTED' if nearest_ok else 'ALTERNATIVE_PLACEMENT_REQUIRED'))
    links = pd.DataFrame(links)
    links.to_csv(out / 'placement_topology_audit.csv', index=False)
    conflicts = links[links.status != 'NEAREST_CHOICES_CONNECTED']
    affected = set(conflicts.upstream_gauge) | set(conflicts.downstream_gauge)
    audit.loc[audit.gauge_id.isin(affected) & (audit.candidate_count > 0), 'status'] = 'TOPOLOGY_CONFLICT'
    placed = audit[audit.candidate_count > 0]
    duplicates = placed.duplicated(['candidate_row', 'candidate_col'], keep=False)
    duplicate_ids = placed.loc[duplicates, 'gauge_id'].tolist()
    audit.loc[audit.gauge_id.isin(duplicate_ids), 'status'] = 'DUPLICATE_CANDIDATE_CELL'
    audit.to_csv(out / 'gauge_placement_audit.csv', index=False)
    points.to_file(out / 'original_gauges.geojson', driver='GeoJSON')
    if len(placed):
        snapped = gpd.GeoDataFrame(placed, geometry=gpd.points_from_xy(
            placed.candidate_longitude, placed.candidate_latitude), crs=4326)
        snapped.to_file(out / 'candidate_gauges.geojson', driver='GeoJSON')
    summary = dict(gauges=len(gauges), gauges_with_local_candidates=len(placed),
                   gauges_without_local_candidates=audit.loc[audit.candidate_count == 0, 'gauge_id'].tolist(),
                   radius_m=args.radius_m, maximum_relative_area_error=args.area_tolerance,
                   direct_published_links_checked=len(links), nearest_choice_link_conflicts=len(conflicts),
                   links_with_no_compatible_candidate_pair=int((links.compatible_candidate_pairs == 0).sum()),
                   duplicate_candidate_gauges=duplicate_ids,
                   note='Candidates are diagnostic only. Missing NEXT_DOWN intermediates are not covered by this local metadata audit.',
                   ready_for_catchment_preparation=False)
    (out / 'placement_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    plot(out, roi.to_crs(crs), audit, xx, yy)
    print(json.dumps(summary, indent=2))


def plot(out, roi, audit, channel_x, channel_y):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from reports.inputs.scripts.plot_gauge_placement import plot as render
    return render(out, roi, audit, channel_x, channel_y)


if __name__ == '__main__':
    main()
