"""Exercise upstream selection and channel repair using a tiny synthetic grid."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/calibration'))
import prepare_regenerated_single_gauge as prepare

try:
    import numpy as np
    import pcraster
    import rasterio
    from rasterio.transform import from_origin
    from prepare_channel_diagnostic import read_nc, write_nc
except ImportError:
    HAS_GEO = False
else:
    HAS_GEO = True


@unittest.skipUnless(HAS_GEO, 'Requires the PCRaster/rasterio preparation environment')
class RegenerationTests(unittest.TestCase):
    def test_full_upstream_crop_and_preserved_channel_values(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            inputs = base/'inputs'
            for name in ['maps', 'raw', 'lai', 'meteo']:
                (inputs/name).mkdir(parents=True)
            transform = from_origin(242400, 2474100, 300, 300)
            x = np.array([242550., 242850., 243150.])
            y = np.array([2473950., 2473650., 2473350.])
            def tif(path, values):
                if values.ndim == 2:
                    values = values[None]
                with rasterio.open(path, 'w', driver='GTiff', height=3, width=3,
                                   count=len(values), dtype='float32', crs='EPSG:32645',
                                   transform=transform) as dst:
                    dst.write(values.astype('float32'))
            tif(inputs/'maps/area.tif', np.ones((3, 3)))
            # Each column drains south; the outlet is bottom-center. Only the
            # center column belongs to its catchment (no nested upstream masks).
            ldd = np.array([[2., 2., 2.], [2., 2., 2.], [5., 5., 5.]])
            write_nc(inputs/'maps/ldd.nc', ldd, x, y, '1')
            oldchan = np.zeros((3, 3)); oldchan[2, 1] = 1
            write_nc(inputs/'maps/chan.nc', oldchan, x, y, '1')
            for name in ['changrad', 'chanman', 'chanleng', 'chans', 'chanbw', 'chanbnkf']:
                write_nc(inputs/'maps'/f'{name}.nc', np.full((3, 3), 7.), x, y, '1')
            for name in ['pr', 'ta', 'et', 'es', 'e0']:
                write_nc(inputs/'meteo'/f'{name}.nc', np.ones((3, 3)), x, y, '1')
            tif(inputs/'raw/channels_raw_gee.tif', np.ones((4, 3, 3)))
            tif(inputs/'maps/chanleng_300m.tif', np.full((3, 3), 300.))
            stations = base/'stations.csv'
            stations.write_text('ObsID,GaugeID,LisfloodX,LisfloodY\n1,hybas_4120998630,242850,2473350\n')
            reference = base/'reference.csv'; reference.write_text('fixture')
            command = ['prepare', '--inputs', str(inputs), '--stations', str(stations),
                       '--reference', str(reference), '--out', str(base/'experiment')]
            with patch.object(sys, 'argv', command), patch.object(prepare.subprocess, 'run') as run:
                prepare.main()
            maps = base/'experiment_inputs/maps'
            self.assertEqual(read_nc(maps/'chan.nc').shape, (3, 1))
            np.testing.assert_array_equal(read_nc(maps/'chan.nc'), 1)
            self.assertEqual(read_nc(maps/'chanbw.nc')[-1, 0], 7.)
            self.assertGreater(read_nc(maps/'chanbw.nc')[0, 0], 0)
            self.assertNotEqual(read_nc(maps/'chanbw.nc')[0, 0], 7.)
            self.assertIn('--source-maps', run.call_args.args[0])
            # A second attempt must not overwrite already prepared inputs.
            with patch.object(sys, 'argv', command), self.assertRaises(SystemExit):
                prepare.main()


if __name__ == '__main__':
    unittest.main()
