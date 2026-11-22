"""Routing topology, units, cache validity and downstream-consumer regressions."""
from pathlib import Path
import sys
import tempfile
import unittest

import netCDF4
import numpy as np
import pcraster as pcr
import rasterio
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/pipeline'))
from channels import (calculate_upstream_area, channel_manning, finalize_ldd,
                      generate_local_maps, generate_upstream_area, load_upstream_area)
from make_outlets import align_station


class ChannelMaps(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.maps = Path(self.temp.name)
        self.transform = from_origin(500000, 2500000, 100, 100)
        self.active = np.array([[1, 1, 1], [1, 1, 1], [0, 0, 0]], dtype='uint8')
        self.write('area.tif', self.active, 0)
        # Outlet initially points outside the domain; finalisation must repair it.
        self.write('ldd.tif', np.array([[6, 2, 2], [6, 6, 2], [255, 255, 255]], dtype='uint8'), 255)
        self.write('dem_100m.tif', np.full((3, 3), 600., dtype='float32'), -9999)
        finalize_ldd(self.maps)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, data, nodata):
        with rasterio.open(self.maps/name, 'w', driver='GTiff', height=3, width=3,
                           count=1, dtype=data.dtype, nodata=nodata,
                           transform=self.transform, crs='EPSG:32645') as dst:
            dst.write(data, 1)

    def test_branching_accumulation_includes_current_cell_and_uses_grid_area(self):
        area = generate_upstream_area(self.maps)
        np.testing.assert_allclose(area[:2], np.array([[1, 2, 1], [1, 4, 6]])*.01)
        self.assertTrue(np.isnan(area[2]).all())
        np.testing.assert_equal(load_upstream_area(self.maps), area)

    def test_final_ldd_formats_and_netcdf_coordinates(self):
        with rasterio.open(self.maps/'ldd.tif') as src:
            expected = src.read(1, masked=True).astype(float).filled(np.nan)
        pcr.setclone(str(self.maps/'ldd.map'))
        np.testing.assert_equal(pcr.pcr2numpy(pcr.scalar(pcr.readmap(str(self.maps/'ldd.map'))), np.nan), expected)
        generate_upstream_area(self.maps)
        with netCDF4.Dataset(self.maps/'ldd.nc') as ds:
            np.testing.assert_equal(ds['Band1'][:].filled(np.nan), expected)
        with netCDF4.Dataset(self.maps/'uparea.nc') as ds:
            self.assertEqual(ds['Band1'].units, 'km2')
            np.testing.assert_equal(ds['x'][:], [500050, 500150, 500250])
            np.testing.assert_equal(ds['y'][:], [2499950, 2499850, 2499750])
            self.assertEqual(ds['Band1'][:].mask.sum(), 3)

    def test_stale_source_rejected(self):
        generate_upstream_area(self.maps)
        self.write('area.tif', np.ones((3, 3), dtype='uint8'), 0)
        with self.assertRaisesRegex(ValueError, 'Stale upstream area'):
            load_upstream_area(self.maps)

    def test_altered_output_rejected(self):
        generate_upstream_area(self.maps)
        with rasterio.open(self.maps/'uparea.tif', 'r+') as dst:
            dst.write(np.ones((3, 3)), 1)
        with self.assertRaisesRegex(ValueError, 'Stale upstream area'):
            load_upstream_area(self.maps)

    def test_manning_units_caps_and_missing_data(self):
        area = np.array([[100., 10., 1000., np.nan]])
        dem = np.array([[600., 2500., 0., np.nan]])
        active = np.array([[True, True, True, False]])
        result = channel_manning(area, dem, active)
        np.testing.assert_allclose(result[active], [.0415, .070, .02575])
        self.assertTrue(np.isnan(result[0, 3]))
        dem[0, 0] = -1
        with self.assertRaises(ValueError):
            channel_manning(area, dem, active)

    def test_local_generation_and_legacy_units_preserve_parent_area(self):
        generate_local_maps(self.maps)
        parent = load_upstream_area(self.maps)
        # A crop keeps upstream contributions from cells outside its window.
        cropped_m2 = parent[1:2, 1:3] * 1_000_000
        np.testing.assert_allclose(cropped_m2, [[40000., 60000.]])
        with netCDF4.Dataset(self.maps/'chanman.nc') as ds:
            np.testing.assert_allclose(ds['Band1'][:2], .049)
            self.assertEqual(ds['Band1'].units, 's m-1/3')

    def test_gauge_selection_unchanged_after_count_to_area_migration(self):
        area = generate_upstream_area(self.maps)
        with rasterio.open(self.maps/'ldd.tif') as src:
            ldd = src.read(1)
        old = align_station(0, 1, area/.01, ldd, self.active, target_km2=.04, px_km2=.01)
        new = align_station(0, 1, area, ldd, self.active, target_km2=.04, px_km2=1.)
        self.assertEqual(old, new)
        self.assertEqual(new[:2], (1, 1))


if __name__ == '__main__':
    unittest.main()
