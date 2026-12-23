"""Check the full PySheds calculation without downloading a basin."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from scripts.pipeline.utils import condition_dem


class TerrainTests(unittest.TestCase):
    def test_eastward_slope_accumulates_each_row(self):
        slope = np.tile(np.arange(6, 0, -1, dtype="float32"), (5, 1))
        original = getattr(np, "in1d", None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "slope.tif"
            with rasterio.open(
                path, "w", driver="GTiff", width=6, height=5, count=1,
                dtype="float32", nodata=-9999, crs="EPSG:32645",
                transform=from_origin(180900, 2586300, 30, 30),
            ) as dst:
                dst.write(slope, 1)
            _, accumulation, _ = condition_dem(str(path))
        np.testing.assert_array_equal(accumulation, np.tile(np.arange(1, 7), (5, 1)))
        self.assertIs(getattr(np, "in1d", None), original)
