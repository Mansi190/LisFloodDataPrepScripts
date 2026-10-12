"""Synthetic hydrological checks; no Earth Engine or LISFLOOD execution."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import geopandas as gpd
from shapely.geometry import LineString, Point, box

from prepare_boundary_inflows import (
    Network, Reach, analyse_gauges, build_network, download_network, first_entry, trace,
)


def network(points, links, boundary=()):
    nodes = [Point(p) for p in points]
    reaches = [Reach(a, b, order, LineString([points[a], points[b]]), str(i))
               for i, (a, b, order) in enumerate(links)]
    return Network(reaches, nodes, boundary).infer()


class StreamOrderTests(unittest.TestCase):
    def test_increase_resolves_equal_order_chain(self):
        net = network([(-1, 1), (-1, -1), (0, 0), (1, 0), (2, 0)],
                      [(0, 2, 1), (1, 2, 1), (2, 3, 2), (4, 3, 2)])
        self.assertEqual([net.direction(i) for i in range(4)], [1, 1, 1, -1])

    def test_unequal_order_junction_does_not_invent_direction(self):
        net = network([(0, 0), (-1, 0), (1, 0), (0, 1)],
                      [(1, 0, 3), (0, 2, 3), (3, 0, 2)])
        self.assertEqual([net.direction(i) for i in range(3)], [0, 0, 1])

    def test_upstream_seed_resolves_unequal_order_junction(self):
        net = network([(-2, 1), (-2, -1), (-1, 0), (0, 0), (1, 0), (0, 1)],
                      [(0, 2, 2), (1, 2, 2), (2, 3, 3), (3, 4, 3), (5, 3, 1)])
        self.assertTrue(all(net.direction(i) == 1 for i in range(5)))

    def test_boundary_junction_does_not_seed_direction(self):
        net = network([(-1, 1), (-1, -1), (0, 0), (1, 0)],
                      [(0, 2, 1), (1, 2, 1), (2, 3, 2)], boundary=[2])
        self.assertTrue(all(net.direction(i) == 0 for i in range(3)))

    def test_conflicting_junction_does_not_seed_direction(self):
        net = network([(-1, 1), (-1, -1), (0, 0), (1, 0)],
                      [(0, 2, 2), (1, 2, 2), (2, 3, 2)])
        self.assertEqual(net.node_issues[2], 'inconsistent_stream_orders')
        self.assertTrue(all(net.direction(i) == 0 for i in range(3)))

    def test_trace_stops_at_bad_junction_but_can_enter_before_it(self):
        net = network([(-2, 1), (-2, -1), (-1, 0), (1, 0), (2, 1), (2, -1)],
                      [(0, 2, 1), (1, 2, 1), (2, 3, 2), (3, 4, 2), (3, 5, 2)])
        self.assertEqual(net.direction(2), 1)
        self.assertEqual(net.node_issues[3], 'inconsistent_stream_orders')
        self.assertEqual(trace(net, 2, Point(-0.9, 0), box(3, -1, 4, 1))[0],
                         'network_inconsistent_stream_orders')
        self.assertEqual(trace(net, 2, Point(-0.9, 0), box(0, -0.5, 0.5, 0.5))[0],
                         'entry_candidate')

    def test_loop_is_not_accepted_as_tree(self):
        net = network([(0, 0), (1, 0), (1, 1)], [(0, 1, 2), (1, 2, 2), (2, 0, 2)])
        self.assertEqual(net.issues[0], 'cycle_or_duplicate_connection')

    def test_first_entry_not_later_reentry(self):
        roi = box(0, -1, 1, 1).union(box(2, -1, 3, 1))
        hit = first_entry(LineString([(-1, 0), (4, 0)]), roi)
        self.assertEqual(hit[0], 1)
        self.assertTrue(hit[1].equals(Point(0, 0)))

    def test_boundary_touches_and_boundary_following_are_not_entries(self):
        roi = box(0, 0, 1, 1)
        self.assertIsNone(first_entry(LineString([(-1, 1), (1, -1)]), roi))
        self.assertIsNone(first_entry(LineString([(-1, 0), (2, 0)]), roi))

    def test_trace_stops_at_first_entry(self):
        net = network([(-1, 1), (-1, -1), (0, 0), (1, 0), (3, 0)],
                      [(0, 2, 1), (1, 2, 1), (2, 3, 2), (3, 4, 2)])
        status, entry, segments, edges, distance = trace(net, 2, Point(0.2, 0), box(2, -1, 4, 1))
        self.assertEqual(status, 'entry_candidate')
        self.assertTrue(entry.equals(Point(2, 0)))
        self.assertAlmostEqual(distance, 1.8)
        self.assertEqual(edges, [2, 3])
        self.assertAlmostEqual(sum(s.length for s in segments), 1.8)

    def test_uniform_order_path_is_unresolved(self):
        net = network([(0, 0), (1, 0), (2, 0)], [(0, 1, 2), (1, 2, 2)])
        self.assertEqual(trace(net, 0, Point(0.1, 0), box(1.5, -1, 3, 1))[0],
                         'unresolved_direction')

    def test_network_edge_is_not_declared_disconnected(self):
        net = network([(-1, 1), (-1, -1), (0, 0), (1, 0)],
                      [(0, 2, 1), (1, 2, 1), (2, 3, 2)], boundary=[3])
        self.assertEqual(trace(net, 2, Point(0.2, 0), box(2, -1, 4, 1))[0],
                         'network_extent_reached')

    def test_nearby_competing_reaches_are_flagged(self):
        net = network([(0, 0), (100, 0), (0, 20), (100, 20)], [(0, 1, 2), (2, 3, 3)])
        gauges = gpd.GeoDataFrame({'gauge_id': ['g'], 'longitude': [0], 'latitude': [0]},
                                 geometry=[Point(50, 9)], crs=32644).to_crs(4326)
        gauges['longitude'], gauges['latitude'] = gauges.geometry.x, gauges.geometry.y
        rows, matches, *_ = analyse_gauges(gauges, net, box(200, -1, 300, 30),
                                           32644, max_snap_m=50, ambiguity_m=5)
        self.assertEqual(rows[0]['status'], 'ambiguous_gauge_match')
        self.assertEqual(len(matches), 2)
        self.assertFalse(rows[0]['ready_for_calibration'])

    def test_geometry_vertex_order_does_not_set_flow_direction(self):
        nodes = [(84, 23), (84.01, 23.01), (84.01, 22.99), (84.02, 23)]
        records = []
        for a, b, order in [(1, 0, 1), (2, 0, 1), (0, 3, 2)]:
            records.append({'start_node': str(nodes[a]), 'end_node': str(nodes[b]),
                            'ORDER': order, 'geometry': LineString([nodes[b], nodes[a]])})
        net = build_network(gpd.GeoDataFrame(records, crs=4326), 32644)
        self.assertEqual([net.direction(i) for i in range(3)], [1, 1, 1])
        self.assertLess(net.reaches[2].geometry.coords[0][0], net.reaches[2].geometry.coords[-1][0])

    def test_gauge_after_first_entry_is_not_counted_as_nested_before_it(self):
        # Two disjoint ROI pieces: an external gauge between them enters only
        # the second piece, not the first entry encountered by the upstream gauge.
        net = network([(399000, 2501000), (399000, 2499000), (400000, 2500000),
                       (410000, 2500000)], [(0, 2, 1), (1, 2, 1), (2, 3, 2)])
        gauges = gpd.GeoDataFrame({'gauge_id': ['a', 'b']},
            geometry=[Point(401000, 2500000), Point(405000, 2500000)], crs=32644).to_crs(4326)
        gauges['longitude'], gauges['latitude'] = gauges.geometry.x, gauges.geometry.y
        roi = box(402000, 2499000, 403000, 2501000).union(box(406000, 2499000, 407000, 2501000))
        rows, *_ = analyse_gauges(gauges, net, roi, 32644, 500, 30)
        self.assertEqual([r['status'] for r in rows], ['entry_candidate', 'entry_candidate'])
        self.assertEqual(rows[0]['downstream_supplied_gauges'], '')


class DownloadTests(unittest.TestCase):
    def fake_ee(self, pages, count):
        api = MagicMock()
        collection = api.FeatureCollection.return_value
        collection.filterBounds.return_value = collection
        collection.map.return_value = collection
        collection.select.return_value = collection
        collection.size.return_value.getInfo.return_value = count
        api.data.computeFeatures.side_effect = pages
        return api

    def feature(self, name):
        return {'type': 'Feature', 'properties': {'source_index': name},
                'geometry': {'type': 'LineString', 'coordinates': [[84, 23], [84.1, 23.1]]}}

    def test_all_pages_downloaded_and_complete_cache_reused_offline(self):
        api = self.fake_ee([
            {'features': [self.feature('a')], 'nextPageToken': 'page-two'},
            {'features': [self.feature('b')]},
        ], 2)
        with tempfile.TemporaryDirectory() as folder, patch.dict('sys.modules', {'ee': api}):
            frame, _ = download_network([83, 22, 85, 24], Path(folder), 'test-project', 10)
            self.assertEqual(len(frame), 2)
            self.assertEqual(api.data.computeFeatures.call_args_list[1].args[0]['pageToken'], 'page-two')
            api.Initialize.reset_mock()
            api.data.computeFeatures.reset_mock()
            cached, _ = download_network([83, 22, 85, 24], Path(folder), 'test-project', 10)
            self.assertEqual(len(cached), 2)
            api.Initialize.assert_not_called()
            api.data.computeFeatures.assert_not_called()

    def test_truncated_download_is_not_accepted(self):
        api = self.fake_ee([{'features': [self.feature('a')]}], 2)
        with tempfile.TemporaryDirectory() as folder, patch.dict('sys.modules', {'ee': api}):
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                download_network([83, 22, 85, 24], Path(folder), 'test-project', 10)


if __name__ == '__main__':
    unittest.main()
