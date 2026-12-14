"""Review boundary gauges using CoreStack connectivity and Strahler stream order.

Produces candidate entry points, traced paths and maps, not calibration-ready
discharge forcing. No HydroBASINS topology or DEM-derived directions are used.
See README.md for assumptions, commands and output descriptions.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import LineString, Point, box
from shapely.ops import substring, transform
from shapely.strtree import STRtree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import pipeline_config as cfg

ASSET = "projects/corestack-datasets/assets/datasets/drainage-line/pan_india_drainage_lines"
REQUIRED = {"ORDER", "start_node", "end_node"}


def log(message):
    print(message, flush=True)


def write_json(path, value):
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def read_gauges(path):
    frame = pd.read_csv(path, dtype={"gauge_id": str})
    if not {"gauge_id", "longitude", "latitude"}.issubset(frame):
        raise ValueError("Gauge CSV requires gauge_id,longitude,latitude")
    if frame.empty or frame.gauge_id.isna().any() or frame.gauge_id.duplicated().any():
        raise ValueError("Supply at least one gauge, with nonempty unique gauge IDs")
    if frame.gauge_id.str.strip().eq("").any():
        raise ValueError("Gauge IDs must not be blank")
    for column, bound in (("longitude", 180), ("latitude", 90)):
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        if not np.isfinite(frame[column]).all() or (frame[column].abs() > bound).any():
            raise ValueError(f"Invalid WGS84 {column}")
    return gpd.GeoDataFrame(frame, geometry=gpd.points_from_xy(
        frame.longitude, frame.latitude), crs="EPSG:4326")


def download_network(bounds, directory, project, max_features):
    """Read complete features intersecting the context; cache pages for offline use."""
    import ee

    request = {"asset": ASSET, "bounds_wgs84": list(bounds), "schema": 2}
    key = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()[:16]
    cache = directory / "cache" / key
    cache.mkdir(parents=True, exist_ok=True)
    manifest_path = cache / "download.json"
    state = json.loads(manifest_path.read_text()) if manifest_path.exists() else {
        **request, "pages": 0, "features": 0, "complete": False,
        "next_page_token": None,
    }
    if not state["complete"]:
        # Do not launch interactive authentication or alter the user's credentials.
        ee.Initialize(project=project)
        collection = ee.FeatureCollection(ASSET).filterBounds(
            ee.Geometry.Rectangle(list(bounds), proj="EPSG:4326", geodesic=False))
        collection = collection.map(lambda f: f.set("source_index", f.id()))
        collection = collection.select([
            "ORDER", "start_node", "end_node", "network", "source_index",
            "stream_typ", "type_code",
        ])
        count = collection.size().getInfo()
        log(f"CoreStack context contains {count:,} reaches")
        if count == 0 or count > max_features:
            raise ValueError(f"Network has {count:,} reaches; allowed range is "
                             f"1..{max_features:,}. Adjust --context-km or --max-features.")
        if state.get("expected_features", count) != count:
            raise ValueError("Network changed since the cached download began; use a fresh output directory")
        state["expected_features"] = count
        while not state["complete"]:
            params = {"expression": collection, "pageSize": 5000}
            if state["next_page_token"]:
                params["pageToken"] = state["next_page_token"]
            page = ee.data.computeFeatures(params)
            features = page.get("features", [])
            token = page.get("nextPageToken", page.get("next_page_token"))
            total = state["features"] + len(features)
            if not features or total > max_features or (not token and total != count):
                raise ValueError("Incomplete or inconsistent network page; cached prior pages are retained")
            write_json(cache / f"page_{state['pages']:05d}.geojson", {
                "type": "FeatureCollection", "features": features,
            })
            state["pages"] += 1
            state["features"] += len(features)
            state["next_page_token"] = token
            state["complete"] = not state["next_page_token"] and state["features"] == count
            state["retrieved_at"] = datetime.now(timezone.utc).isoformat()
            if state["features"] > max_features:
                raise ValueError("Download exceeded --max-features")
            write_json(manifest_path, state)
            log(f"  cached {state['features']:,}/{count:,} reaches")
            if not state["next_page_token"] and not state["complete"]:
                raise ValueError("Network download ended before the expected feature count")
        if state["features"] != count:
            raise ValueError("Download count changed during paging; use a fresh output directory")
    features = []
    for page in range(state["pages"]):
        features.extend(json.loads((cache / f"page_{page:05d}.geojson").read_text())["features"])
    if len(features) != state["features"]:
        raise ValueError("Cached feature count does not match its manifest")
    ids = [f["properties"]["source_index"] for f in features]
    if any(i is None for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Downloaded network contains missing or duplicate feature IDs")
    return gpd.GeoDataFrame.from_features(features, crs="EPSG:4326"), manifest_path


def parse_node(value):
    """Normalize CoreStack coordinate node IDs to ~centimetre precision."""
    if not isinstance(value, str):
        raise ValueError(f"Expected a CoreStack coordinate node ID, got {value!r}")
    parts = value.strip().strip("()[]").split(",")
    if len(parts) != 2:
        raise ValueError(f"Invalid CoreStack node ID: {value!r}")
    x, y = map(float, parts)
    if not (math.isfinite(x) and math.isfinite(y) and abs(x) <= 180 and abs(y) <= 90):
        raise ValueError(f"Invalid node coordinates: {value!r}")
    return round(x, 7), round(y, 7)


@dataclass
class Reach:
    start: int
    end: int
    order: int
    geometry: LineString
    source_id: str
    endpoint_offset_m: float = 0.0


class Network:
    def __init__(self, reaches, nodes, boundary_nodes=()):
        self.reaches = reaches
        self.nodes = nodes
        self.boundary_nodes = set(boundary_nodes)
        self.incident = [[] for _ in nodes]
        for i, edge in enumerate(reaches):
            self.incident[edge.start].append(i)
            self.incident[edge.end].append(i)
        self.domains = [{1, -1} for _ in reaches]
        self.components = []
        self.component_of = [-1] * len(reaches)
        self.issues = {}
        self.node_issues = {}
        seen = set()
        for first in range(len(nodes)):
            if first in seen:
                continue
            todo = [first]
            seen.add(first)
            component_nodes, component_edges = [], set()
            while todo:
                n = todo.pop()
                component_nodes.append(n)
                for e in self.incident[n]:
                    component_edges.add(e)
                    edge = reaches[e]
                    other = edge.end if n == edge.start else edge.start
                    if other not in seen:
                        seen.add(other)
                        todo.append(other)
            ci = len(self.components)
            self.components.append((component_nodes, sorted(component_edges)))
            for e in component_edges:
                self.component_of[e] = ci

    def sign(self, edge_id, node, outgoing):
        forward_leaves = self.reaches[edge_id].start == node
        return 1 if forward_leaves == outgoing else -1

    def infer(self, endpoint_tolerance=5.0):
        """Arc consistency on a tree: keep all directions satisfying node rules.

        Interior junctions have exactly one outgoing edge and obey Strahler.
        Leaves and nodes near the downloaded boundary do not seed directions.
        Locally contradictory junctions become barriers: no constraints propagate
        across them and no trace crosses them. Loops, contradictory propagation
        or malformed geometry invalidate a component.
        """
        for ci, (nodes, edges) in enumerate(self.components):
            if len(edges) >= len(nodes):
                self.issues[ci] = "cycle_or_duplicate_connection"
                continue
            if any(self.reaches[e].endpoint_offset_m > endpoint_tolerance for e in edges):
                self.issues[ci] = "node_geometry_mismatch"
                continue
            options = {}
            for n in nodes:
                incident = self.incident[n]
                if len(incident) <= 1 or n in self.boundary_nodes:
                    # At a cut edge an omitted downstream reach may be the outlet.
                    options[n] = incident + [None]
                    continue
                possible = []
                for outgoing in incident:
                    orders = [self.reaches[e].order for e in incident if e != outgoing]
                    top = max(orders)
                    expected = top + (orders.count(top) >= 2)
                    if self.reaches[outgoing].order == expected:
                        possible.append(outgoing)
                if not possible:
                    self.node_issues[n] = "inconsistent_stream_orders"
                options[n] = possible
            active = [n for n in nodes if n not in self.node_issues]
            queue, queued = deque(active), set(active)
            while queue:
                n = queue.popleft()
                queued.remove(n)
                incident = self.incident[n]
                valid = [out for out in options[n] if all(
                    self.sign(e, n, e == out) in self.domains[e] for e in incident)]
                options[n] = valid
                if not valid:
                    self.issues[ci] = "inconsistent_stream_orders"
                    break
                for e in incident:
                    supported = {self.sign(e, n, e == out) for out in valid}
                    narrowed = self.domains[e] & supported
                    if narrowed != self.domains[e]:
                        self.domains[e] = narrowed
                        edge = self.reaches[e]
                        other = edge.end if edge.start == n else edge.start
                        if other not in queued and other not in self.node_issues:
                            queue.append(other)
                            queued.add(other)
        return self

    def direction(self, edge_id):
        if self.component_of[edge_id] in self.issues:
            return 0
        choices = self.domains[edge_id]
        return next(iter(choices)) if len(choices) == 1 else 0

    def directed_line(self, edge_id):
        edge = self.reaches[edge_id]
        return edge.geometry if self.direction(edge_id) == 1 else LineString(
            list(edge.geometry.coords)[::-1])


def build_network(frame, crs, context_boundary=None):
    if frame.crs is None or not REQUIRED.issubset(frame.columns):
        raise ValueError("Network requires a CRS and ORDER, start_node, end_node fields")
    frame = frame.to_crs(crs).reset_index(drop=True)
    if frame.empty:
        raise ValueError("No drainage lines found")
    converter = Transformer.from_crs(4326, crs, always_xy=True)
    node_lookup, nodes, reaches = {}, [], []
    for i, row in enumerate(frame.itertuples(index=False)):
        ids = []
        for value in (row.start_node, row.end_node):
            key = parse_node(value)
            if key not in node_lookup:
                node_lookup[key] = len(nodes)
                nodes.append(Point(converter.transform(*key)))
            ids.append(node_lookup[key])
        order = float(row.ORDER)
        if not math.isfinite(order) or order < 1 or not order.is_integer():
            raise ValueError(f"Reach {i}: ORDER must be a positive integer")
        geom = row.geometry
        if geom is None or geom.geom_type != "LineString" or geom.is_empty or geom.length == 0:
            raise ValueError(f"Reach {i}: expected a nonempty LineString")
        coords = list(geom.coords)
        a, b = nodes[ids[0]], nodes[ids[1]]
        forward = Point(coords[0]).distance(a) + Point(coords[-1]).distance(b)
        reverse = Point(coords[-1]).distance(a) + Point(coords[0]).distance(b)
        if reverse < forward:
            coords.reverse()
        offset = max(Point(coords[0]).distance(a), Point(coords[-1]).distance(b))
        # Align only line endpoints to their explicit metadata nodes. Large
        # discrepancies invalidate the component; nearby different nodes are NOT joined.
        coords[0], coords[-1] = a.coords[0], b.coords[0]
        reaches.append(Reach(*ids, int(order), LineString(coords),
                             str(getattr(row, "source_index", i)), offset))
    boundary = [] if context_boundary is None else [i for i, point in enumerate(nodes)
        if not context_boundary.contains(point) or point.distance(context_boundary.boundary) < 100]
    return Network(reaches, nodes, boundary).infer()


def line_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [line for g in geometry.geoms for line in line_parts(g)]
    return []


def first_entry(line, roi):
    """First boundary crossing followed by a positive-length interior interval.

    Boundary touches and a path running along the boundary are not entries.
    Taking the midpoint of each intersection interval avoids an arbitrary step
    size that could jump across a narrow part of the ROI.
    """
    entries = []
    for part in line_parts(line.intersection(roi)):
        if part.length <= 1e-6 or not roi.contains(part.interpolate(0.5, normalized=True)):
            continue
        distances = [line.project(Point(part.coords[0])), line.project(Point(part.coords[-1]))]
        entries.append(min(distances))
    if not entries:
        return None
    distance = min(entries)
    return distance, line.interpolate(distance)


def trace(network, edge_id, snapped, roi):
    segments, edge_ids, visited = [], [], set()
    length = 0.0
    first = True
    while True:
        ci = network.component_of[edge_id]
        if ci in network.issues:
            return "network_" + network.issues[ci], None, segments, edge_ids, length
        direction = network.direction(edge_id)
        if not direction:
            return "unresolved_direction", None, segments, edge_ids, length
        if edge_id in visited:
            return "network_loop", None, segments, edge_ids, length
        visited.add(edge_id)
        edge_ids.append(edge_id)
        line = network.directed_line(edge_id)
        if first:
            line = substring(line, line.project(snapped), line.length)
            first = False
        if line.geom_type == "LineString":
            hit = first_entry(line, roi)
            if hit is not None:
                distance, point = hit
                part = substring(line, 0, distance)
                if part.geom_type == "LineString":
                    segments.append(part)
                return "entry_candidate", point, segments, edge_ids, length + distance
            segments.append(line)
            length += line.length
        edge = network.reaches[edge_id]
        downstream = edge.end if direction == 1 else edge.start
        if downstream in network.node_issues:
            return "network_" + network.node_issues[downstream], None, segments, edge_ids, length
        others = [e for e in network.incident[downstream] if e != edge_id]
        outgoing = [e for e in others if network.direction(e) == network.sign(e, downstream, True)]
        if downstream in network.boundary_nodes:
            return "network_extent_reached", None, segments, edge_ids, length
        if len(outgoing) > 1:
            return "multiple_downstream_branches", None, segments, edge_ids, length
        if len(outgoing) == 1:
            edge_id = outgoing[0]
        elif any(not network.direction(e) for e in others):
            return "unresolved_direction", None, segments, edge_ids, length
        else:
            # A local terminal might be a genuine outlet or a missing segment.
            return "terminal_without_entry", None, segments, edge_ids, length


def analyse_gauges(gauges, network, roi, crs, max_snap_m, ambiguity_m):
    tree = STRtree([e.geometry for e in network.reaches])
    to_ll = Transformer.from_crs(crs, 4326, always_xy=True)
    results, matches, path_records, entry_records, match_records = [], [], [], [], []
    projected = gauges.to_crs(crs)
    for row in projected.itertuples(index=False):
        original = row.geometry
        result = {"gauge_id": row.gauge_id, "longitude": row.longitude,
                  "latitude": row.latitude, "status": "no_reach_within_snap_limit",
                  "distance_to_roi_m": original.distance(roi.boundary),
                  "original_inside_roi": roi.contains(original),
                  "matched_reach": None, "stream_order": None, "snap_distance_m": None,
                  "snapped_longitude": None, "snapped_latitude": None,
                  "entry_longitude": None, "entry_latitude": None,
                  "traced_distance_m": 0.0, "path_reaches": "",
                  "downstream_supplied_gauges": "", "overlap_status": "not_assessed",
                  "ready_for_calibration": False}
        candidates = sorted((original.distance(network.reaches[int(i)].geometry), int(i))
            for i in tree.query(original.buffer(max_snap_m))
            if original.distance(network.reaches[int(i)].geometry) <= max_snap_m)
        relevant = [(distance, e) for distance, e in candidates
                    if distance <= candidates[0][0] + ambiguity_m] if candidates else []
        for rank, (distance, e) in enumerate(relevant, 1):
            matches.append({"gauge_id": row.gauge_id, "rank": rank, "reach_id": e,
                            "source_id": network.reaches[e].source_id,
                            "order": network.reaches[e].order, "distance_m": distance,
                            "direction_resolved": bool(network.direction(e))})
        if candidates:
            distance, edge_id = candidates[0]
            edge = network.reaches[edge_id]
            snapped = edge.geometry.interpolate(edge.geometry.project(original))
            lon, lat = to_ll.transform(snapped.x, snapped.y)
            result.update(matched_reach=edge_id, stream_order=edge.order,
                          snap_distance_m=distance, snapped_longitude=lon, snapped_latitude=lat)
            match_records.append({"gauge_id": row.gauge_id, "geometry": snapped})
            if roi.covers(original):
                result["status"] = "gauge_inside_or_on_roi"
            elif roi.contains(snapped):
                result["status"] = "snap_crosses_into_roi"
            elif len(relevant) > 1:
                result["status"] = "ambiguous_gauge_match"
            else:
                status, entry, segments, path, length = trace(network, edge_id, snapped, roi)
                result.update(status=status, traced_distance_m=length,
                              path_reaches=";".join(map(str, path)))
                for number, line in enumerate(segments):
                    path_records.append({"gauge_id": row.gauge_id, "segment": number,
                                         "status": status, "geometry": line})
                if entry is not None:
                    lon, lat = to_ll.transform(entry.x, entry.y)
                    result.update(entry_longitude=lon, entry_latitude=lat)
                    entry_records.append({"gauge_id": row.gauge_id, "geometry": entry})
        results.append(result)
        log(f"  {row.gauge_id}: {result['status']}")
    # Confirm nested candidates by their positions on an already traced path.
    for upstream in results:
        if upstream["status"] != "entry_candidate":
            continue
        path = [int(e) for e in upstream["path_reaches"].split(";")]
        nested = []
        for downstream in results:
            if downstream is upstream or downstream["status"] != "entry_candidate":
                continue
            e = downstream["matched_reach"]
            if e not in path:
                continue
            if e == path[0]:
                line = network.directed_line(e)
                a = projected.loc[projected.gauge_id == upstream["gauge_id"], "geometry"].iloc[0]
                b = projected.loc[projected.gauge_id == downstream["gauge_id"], "geometry"].iloc[0]
                if line.project(b) < line.project(a) - 1e-6:
                    continue
            if e == path[-1]:
                line = network.directed_line(e)
                b = projected.loc[projected.gauge_id == downstream["gauge_id"], "geometry"].iloc[0]
                entry = next(record["geometry"] for record in entry_records
                             if record["gauge_id"] == upstream["gauge_id"])
                if line.project(b) > line.project(entry) + 1e-6:
                    continue
            nested.append(downstream["gauge_id"])
        upstream["downstream_supplied_gauges"] = ";".join(nested)
        upstream["overlap_status"] = "nested_candidates_review" if nested else "no_downstream_candidate_found"
    return results, matches, path_records, entry_records, match_records


def write_geojson(path, records, crs):
    if not records:
        write_json(path, {"type": "FeatureCollection", "features": []})
    else:
        gpd.GeoDataFrame(records, crs=crs).to_crs(4326).to_file(path, driver="GeoJSON")


def plot_review(output, gauges, roi_frame, network, results, paths, entries, snapped, crs):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from reports.inputs.scripts.plot_boundary_inflows import plot_review as render
    return render(output, gauges, roi_frame, network, results, paths, entries, snapped, crs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gauges", type=Path, default=HERE / "boundary_gauges.csv")
    parser.add_argument("--roi", type=Path, default=Path(cfg.ROI_SHAPEFILE))
    parser.add_argument("--network", type=Path, help="Local CoreStack vector file; skip Earth Engine")
    parser.add_argument("--out-dir", type=Path, default=Path(cfg.BASE_DIR) / "inflow")
    parser.add_argument("--context-km", type=float, default=10.0)
    parser.add_argument("--max-snap-m", type=float, default=500.0)
    parser.add_argument("--ambiguity-m", type=float, default=30.0,
                        help="Flag competing reaches within this distance of the closest match")
    parser.add_argument("--max-features", type=int, default=250000)
    parser.add_argument("--project", default=cfg.GEE_PROJECT)
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    if args.context_km <= 0 or args.max_snap_m <= 0 or args.ambiguity_m < 0:
        parser.error("Context and snap distances must be positive; ambiguity distance must be nonnegative")
    output = args.out_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    gauges = read_gauges(args.gauges)
    roi_frame = gpd.read_file(args.roi)
    if roi_frame.crs is None or roi_frame.empty or not roi_frame.is_valid.all():
        raise ValueError("ROI must contain valid polygons and have a CRS")
    if not roi_frame.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("ROI must be polygonal")
    crs = roi_frame.estimate_utm_crs()
    roi = roi_frame.to_crs(crs).geometry.union_all()
    gauge_points = gauges.to_crs(crs)
    extent = roi.union(gauge_points.geometry.union_all()).envelope.buffer(args.context_km * 1000)
    to_ll = Transformer.from_crs(crs, 4326, always_xy=True)
    bounds = transform(to_ll.transform, extent).bounds
    request_extent = transform(Transformer.from_crs(4326, crs, always_xy=True).transform, box(*bounds))
    if args.network:
        source = args.network.resolve()
        frame = gpd.read_file(source)
        # A local file may itself be clipped; treat its outer extent conservatively.
        local = frame.to_crs(crs)
        request_extent = box(*local.total_bounds)
    else:
        frame, source = download_network(bounds, output, args.project, args.max_features)
    if args.download_only:
        log(f"Network cache ready: {source}")
        return
    log(f"Building graph for {len(frame):,} reaches")
    network = build_network(frame, crs, request_extent)
    log(f"Graph: {len(network.nodes):,} nodes, {len(network.components):,} components; "
        f"{sum(bool(network.direction(i)) for i in range(len(network.reaches))):,} directed reaches")
    log("Matching and tracing gauges")
    results, matches, paths, entries, snapped = analyse_gauges(
        gauges, network, roi, crs, args.max_snap_m, args.ambiguity_m)
    pd.DataFrame(results).to_csv(output / "boundary_gauge_entries.csv", index=False)
    pd.DataFrame(matches, columns=["gauge_id", "rank", "reach_id", "source_id", "order",
                                  "distance_m", "direction_resolved"]).to_csv(
        output / "gauge_match_candidates.csv", index=False)
    write_geojson(output / "traced_paths.geojson", paths, crs)
    write_geojson(output / "candidate_entries.geojson", entries, crs)
    write_geojson(output / "matched_gauges.geojson", snapped, crs)
    gauges.to_file(output / "original_gauges.geojson", driver="GeoJSON")
    roi_frame.to_crs(4326).to_file(output / "roi.geojson", driver="GeoJSON")
    diagnostics = []
    for i, edge in enumerate(network.reaches):
        ci = network.component_of[i]
        diagnostics.append({"reach_id": i, "source_id": edge.source_id, "order": edge.order,
                            "start_node": edge.start, "end_node": edge.end,
                            "direction": network.direction(i), "component": ci,
                            "component_issue": network.issues.get(ci, ""),
                            "start_node_issue": network.node_issues.get(edge.start, ""),
                            "end_node_issue": network.node_issues.get(edge.end, ""),
                            "endpoint_offset_m": edge.endpoint_offset_m})
    pd.DataFrame(diagnostics).to_csv(output / "network_directions.csv", index=False)
    write_geojson(output / "network_problem_nodes.geojson", [
        {"node_id": n, "issue": issue,
         "incident_orders": ";".join(str(network.reaches[e].order) for e in network.incident[n]),
         "geometry": network.nodes[n]} for n, issue in network.node_issues.items()], crs)
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "stage": "candidate_review",
                "gauges_csv": str(args.gauges.resolve()), "roi": str(args.roi.resolve()),
                "network_source": str(source), "asset": ASSET, "crs": str(crs),
                "context_km": args.context_km, "max_snap_m": args.max_snap_m,
                "ambiguity_m": args.ambiguity_m, "gauge_count": len(gauges),
                "reaches": len(network.reaches), "components": len(network.components),
                "direction_counts": dict(Counter(str(network.direction(i))
                    for i in range(len(network.reaches)))),
                "component_issues": dict(Counter(network.issues.values())),
                "junction_issues": dict(Counter(network.node_issues.values())),
                "status_counts": dict(Counter(r["status"] for r in results)),
                "method": "Strahler junction constraints on explicit CoreStack node connectivity",
                "limitations": ["Gauge matches require river-identity review",
                    "Terminal paths without entry do not prove disconnection outside the downloaded extent",
                    "No model-grid inlet placement or discharge time series generated",
                    "No calibration launched; candidate entries are not ready-to-use forcing"]}
    write_json(output / "review_manifest.json", manifest)
    if not args.no_plots:
        log("Drawing overview and per-gauge maps")
        plot_dir = Path(cfg.DIR_PLOTS) / "inflow" if output == (Path(cfg.BASE_DIR) / "inflow").resolve() else output
        plot_dir.mkdir(parents=True, exist_ok=True)
        plot_review(plot_dir, gauges, roi_frame, network, results, paths, entries, snapped, crs)
    log(f"Review written to {output}")
    log(str(manifest["status_counts"]))


if __name__ == "__main__":
    main()
