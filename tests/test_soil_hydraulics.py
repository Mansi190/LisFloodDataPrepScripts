"""Scientific regression checks and an offline TIFF -> NetCDF integration test.

Run: python -m unittest discover -s tests -p 'test_soil_hydraulics.py' -v
"""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pipeline"))
from soil_hydraulics import (DEPTHS, DIVISORS, MAP_NAMES, METHOD_VERSION,
                             PARAMETERS, depth_average, toth, weighted_mean)
import soil_preprocessing as pipeline


class Equations(unittest.TestCase):
    def test_loam_reference_all_five_parameters(self):
        # Independently summed exponents for C=20%, S=40%, BD=1.3,
        # OC=2%, pH=6.5, CEC=15 cmol(c)/kg, topsoil.
        actual, stats = toth(20, 40, 1.3, 2, 6.5, 15, 1)
        expected = dict(thetas=.476915, thetar=.041,
                        **{"lambda": 10**(-.476597)},
                        alpha=10**(-1.652097), ksat=10*10**1.41828)
        for p in PARAMETERS:
            self.assertAlmostEqual(float(actual[p]), expected[p], places=12, msg=p)
        self.assertEqual(stats, dict(invalid=0, alpha_capped=0, lambda_capped=0))

    def test_sand_threshold_is_strict_and_ignores_carbon(self):
        actual, _ = toth([50, 50.001, 50], 48, 1.3, [0, 0, 20], 6.5, 15, 0)
        np.testing.assert_array_equal(actual["thetar"], [.041, .179, .041])

    def test_ph_and_cec_control_ksat(self):
        baseline, _ = toth(20, 40, 1.3, 2, 6, 15, 0)
        higher_ph, _ = toth(20, 40, 1.3, 2, 7, 15, 0)
        higher_cec, _ = toth(20, 40, 1.3, 2, 6, 25, 0)
        self.assertAlmostEqual(float(higher_ph["ksat"]/baseline["ksat"]), 10**.26122)
        self.assertAlmostEqual(float(higher_cec["ksat"]/baseline["ksat"]), 10**(-.1038))

    def test_topsoil_switch_changes_three_parameters(self):
        top, _ = toth(20, 40, 1.3, 2, 6.5, 15, 1)
        sub, _ = toth(20, 40, 1.3, 2, 6.5, 15, 0)
        for p, exponent in [("lambda", -.05558), ("alpha", .21810), ("ksat", .44565)]:
            self.assertAlmostEqual(float(top[p]/sub[p]), 10**exponent)

    def test_invalid_hurdles_mask_all_properties(self):
        # Negative sand; missing pH; density yielding ThetaSat <= ThetaRes.
        props, stats = toth([70, 20, 50], [40, 40, 49], [1.3, 1.3, 2.5],
                            2, [6.5, np.nan, 6.5], 15, 0)
        self.assertEqual(stats["invalid"], 3)
        for arr in props.values():
            self.assertTrue(np.isnan(arr).all())

    def test_only_documented_caps(self):
        props, stats = toth(0, 0, .5, 0, 7, 0, 1)
        self.assertEqual(float(props["alpha"]), .055)
        self.assertEqual(float(props["lambda"]), .42)
        self.assertEqual(stats["alpha_capped"], 1)
        self.assertEqual(stats["lambda_capped"], 1)

    def test_soilgrids_units(self):
        encoded = dict(clay=200, silt=400, bdod=130, soc=200, phh2o=65, cec=150)
        decoded = {p: encoded[p]/DIVISORS[p] for p in DIVISORS}
        self.assertEqual(decoded, dict(clay=20, silt=40, bdod=1.3, soc=2, phh2o=6.5, cec=15))


class DepthOverlap(unittest.TestCase):
    def test_surface_middle_and_partial_bottom(self):
        values = np.array([1., 2., 3., 4., 5., 6.])
        self.assertEqual(float(depth_average(values, 0., 50.)), 1.)
        # JRC example: 5-50 cm, 100 mm + 150 mm + partial 200 mm.
        self.assertAlmostEqual(float(depth_average(values, 50., 450.)), (100*2+150*3+200*4)/450)
        self.assertAlmostEqual(float(depth_average(values, 500., 300.)), (100*4+200*5)/300)

    def test_deepest_band_extends_below_2m(self):
        values = np.arange(1., 7.)
        self.assertEqual(float(depth_average(values, 2100., 500.)), 6.)
        self.assertAlmostEqual(float(depth_average(values, 900., 1600.)), (100*5+1500*6)/1600)

    def test_missing_band_only_matters_if_overlapped(self):
        values = np.array([1., 2., np.nan, 4., 5., 6.])
        self.assertEqual(float(depth_average(values, 0., 50.)), 1.)
        self.assertTrue(np.isnan(depth_average(values, 50., 450.)))
        self.assertTrue(np.isnan(depth_average(values, 0., 0.)))

    def test_nonlinear_ptf_is_applied_before_averaging(self):
        props, _ = toth(20, 40, 1.3, 2, [5, 9, 6, 6, 6, 6], 15, 1)
        result = depth_average(props["ksat"], 0., 150.)
        at_mean, _ = toth(20, 40, 1.3, 2, (50*5+100*9)/150, 15, 1)
        self.assertAlmostEqual(float(result), float((50*props["ksat"][0]+100*props["ksat"][1])/150))
        self.assertGreater(float(result), float(at_mean["ksat"]))

    def test_shared_bottom_uses_area_not_equal_or_thickness_weights(self):
        self.assertAlmostEqual(float(weighted_mean([2., 8.], [.25, .75])), 6.5)
        self.assertEqual(float(weighted_mean([np.nan, 8.], [0., 1.])), 8.)
        self.assertTrue(np.isnan(weighted_mean([np.nan, 8.], [.5, .5])))


class Integration(unittest.TestCase):
    def test_download_uses_shared_gee_geotiff_exporter_without_rewriting(self):
        from types import SimpleNamespace
        grid = dict(height=3, width=4, crs="EPSG:32645",
                    transform=from_origin(200000, 2500000, 300, 300))
        downloaded_bytes, exports = {}, []
        encoded = dict(clay=200., silt=400., bdod=130., soc=200., phh2o=65., cec=150.)

        class Image:
            def __init__(self, asset):
                self.p = asset.rsplit("/", 1)[1].removesuffix("_mean")
            def select(self, bands):
                self.bands = bands
                return self
            def unmask(self, value):
                return self
            def toFloat(self):
                return self

        def export(image, filename, scale, crs, region):
            exports.append((image.p, scale, str(crs), list(image.bands)))
            left, bottom, right, top = region
            width, height = int(np.ceil((right-left)/scale)), int(np.ceil((top-bottom)/scale))
            pixels = np.stack([np.full((height, width), encoded[image.p]+i, dtype="float32") for i in range(6)])
            # Fixture represents bytes produced by GEE, not the production code.
            with rasterio.open(filename, "w", driver="GTiff", width=width, height=height,
                               count=6, dtype="float32", crs=crs,
                               transform=from_origin(left, top, scale, scale)) as dst:
                dst.write(pixels)
            downloaded_bytes[image.p] = Path(filename).read_bytes()

        gee = SimpleNamespace(Initialize=lambda **kwargs: None, Image=Image,
                              Geometry=SimpleNamespace(Rectangle=lambda bounds, **kwargs: bounds))
        with tempfile.TemporaryDirectory() as directory:
            paths = pipeline.source_paths(Path(directory), grid)
            with patch.dict(sys.modules, {"ee": gee}), \
                 patch.object(pipeline, "ee_export_tiled", side_effect=export), \
                 contextlib.redirect_stdout(io.StringIO()):
                pipeline.download_sources(paths, grid, "unused", list(DIVISORS))
            self.assertEqual(len(exports), 6)
            self.assertTrue(all(e[1] == 250 and e[2] == grid["crs"] for e in exports))
            raw, working = pipeline.load_sources(paths, grid)
            self.assertEqual(working["crs"], rasterio.crs.CRS.from_user_input(grid["crs"]))
            for p in DIVISORS:
                self.assertEqual(paths[p].read_bytes(), downloaded_bytes[p])
                self.assertIn("soilgrids_v2_geotiff", str(paths[p]))
                for i in range(6):
                    np.testing.assert_allclose(raw[p][i], (encoded[p]+i)/DIVISORS[p])
                metadata = json.loads(paths[p].with_suffix(".json").read_text())
                self.assertEqual(metadata["format"], "GEE GeoTIFF")
            self.assertEqual(pipeline.fetch_sources(paths, grid, "unused", offline=True)["method"],
                             "cached GEE GeoTIFFs; no network")

    def test_native_ptfs_are_area_averaged_after_evaluation(self):
        grid = dict(height=1, width=1, crs="EPSG:32645",
                    transform=from_origin(200000, 2500000, 300, 300))
        native = {**grid, "height": 2, "width": 2,
                  "transform": from_origin(200000, 2500000, 150, 150)}
        raw = {p: np.full((6, 2, 2), v) for p, v in
               dict(clay=20., silt=40., bdod=1.3, soc=2., phh2o=6.5, cec=15.).items()}
        raw["phh2o"][:] = [[5., 6.], [7., 8.]]
        depths = {f"soildep{layer}_{cover}": np.full((1, 1), 50.)
                  for layer in (1, 2, 3) for cover in ("forest", "other")}
        fractions = {"fracforest": np.full((1, 1), .25), "fracother": np.full((1, 1), .75)}
        maps, _ = pipeline.build_maps(raw, native, grid, np.ones((1, 1), bool), depths, fractions)
        # Uniform areas, nonlinear pH effect: average four conductivities.
        expected = np.mean(10*10**(-.27965 + .26122*np.array([5., 6., 7., 8.])))
        self.assertAlmostEqual(float(maps["ksat1_forest"][0, 0]), expected)
        at_mean, _ = toth(20, 40, 1.3, 2, 6.5, 15, 1)
        self.assertGreater(expected, float(at_mean["ksat"]))

    @patch.object(pipeline, "EXPORT_SCALE_M", 300.)
    def test_offline_generation_depth_binding_and_archive(self):
        import netCDF4
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            for folder in ("depths", "fractions", "raw", "output"):
                (base/folder).mkdir()
            profile = dict(driver="GTiff", height=3, width=4, count=1,
                           dtype="float32", crs="EPSG:32645", transform=from_origin(200000, 2500000, 300, 300),
                           nodata=-9999.)
            grid = profile.copy()
            domain = np.ones((3, 4), bool)
            domain[0, 0] = False

            def write(path, arr, **tags):
                with rasterio.open(path, "w", **profile) as dst:
                    dst.write(np.where(domain, arr, -9999).astype("float32"), 1)
                    dst.update_tags(**tags)

            write(base/"area.tif", np.ones(domain.shape))
            for cover, middle in [("forest", 450.), ("other", 950.)]:
                for layer, thickness in [(1, 50.), (2, middle), (3, 1000.)]:
                    write(base/"depths"/f"soildep{layer}_{cover}.tif", np.full(domain.shape, thickness))
            for name, fraction in dict(fracforest=.25, fracother=.75, fracwater=0., fracsealed=0.,
                                       fracirrigated=0., fracrice=0.).items():
                write(base/"fractions"/f"{name}.tif", np.full(domain.shape, fraction))
            # Encoded source values. Deliberate depth gradient in bulk density.
            encoded = dict(clay=200., silt=400., bdod=130., soc=200., phh2o=65., cec=150.)
            paths = pipeline.source_paths(base/"raw", grid)
            for p, path in paths.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                source = np.full((6, 3, 4), encoded[p])
                if p == "bdod":
                    source += np.arange(6)[:, None, None]*5
                # One source hole: common tuple fill, never zero conductivity.
                source[:, 2, 3] = -9999
                with rasterio.open(path, "w", **{**profile, "count": 6}) as dst:
                    dst.write(source.astype("float32"))
                    for i, depth in enumerate(DEPTHS, 1):
                        dst.set_band_description(i, f"{p}_{depth}_mean")
                    dst.update_tags(asset=pipeline.ASSET_PREFIX+p+"_mean", model_grid_key=pipeline.grid_key(grid))
                path.with_suffix(".json").write_text(json.dumps(pipeline.export_metadata(p, grid)))
            (base/"output"/"thetas2.nc").write_bytes(b"old shared lower layer")
            args = SimpleNamespace(area=base/"area.tif", depths=base/"depths", fractions=base/"fractions",
                                   raw=base/"raw", output=base/"output", offline=True, project="unused")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pipeline.run(args), 0)
            self.assertEqual({p.stem for p in (base/"output").glob("*.nc")}, set(MAP_NAMES))
            self.assertEqual(len(list((base/"raw"/"soilhyd_archive").rglob("thetas2.nc"))), 1)
            # Distinct layer-2 depth overlaps, and shared bottom from both profiles.
            source_theta = .83080 - .28217*np.arange(1.3, 1.551, .05) + .0002728*20 + .000187*40
            forest_middle = (100*source_theta[1]+150*source_theta[2]+200*source_theta[3])/450
            other_middle = (100*source_theta[1]+150*source_theta[2]+300*source_theta[3]+400*source_theta[4])/950
            forest_bottom = (100*source_theta[3]+400*source_theta[4]+500*source_theta[5])/1000
            expected = dict(thetas1_forest=source_theta[0], thetas2_forest=forest_middle,
                            thetas2_other=other_middle, thetas3=.25*forest_bottom+.75*source_theta[5])
            for name in MAP_NAMES:
                with rasterio.open(base/"output"/f"{name}.tif") as src:
                    actual = src.read(1, masked=True)
                    self.assertEqual(src.transform, profile["transform"])
                    self.assertTrue(actual.mask[0, 0])
                with netCDF4.Dataset(base/"output"/f"{name}.nc") as ds:
                    np.testing.assert_array_equal(ds["Band1"][:].data, actual.data)
                    self.assertEqual(ds.soil_hydraulic_method, METHOD_VERSION)
                    self.assertEqual(ds["Band1"].dimensions, ("y", "x"))
                if name in expected:
                    np.testing.assert_allclose(actual[domain], expected[name], rtol=1e-6)
            report = json.loads((base/"output"/"soil_hydraulic_provenance.json").read_text())
            self.assertTrue(all(n == 1 for n in report["diagnostics"]["nearest_filled_cells"].values()))

    def test_all_missing_fails_instead_of_zero_maps(self):
        with self.assertRaisesRegex(ValueError, "No valid hydraulic profile"):
            pipeline.fill_property_group({p: np.full((2, 2), np.nan) for p in PARAMETERS}, np.ones((2, 2), bool))

    def test_template_and_pipeline_require_distinct_layers(self):
        import pipeline as driver
        self.assertIn("soil_depth", driver.STEP_DEPS["soil"])
        self.assertEqual({Path(p).stem for p in driver.EXPECTED_OUTPUTS["soil"]}, set(MAP_NAMES))
        root = ET.parse(ROOT/"Calibration/study_areas/4061001260/templates/settings_lisflood.xml")
        bindings = {node.get("name"): node.get("value") for node in root.iter("textvar")}
        for name, p in [("ThetaSat", "thetas"), ("ThetaRes", "thetar"), ("Lambda", "lambda"),
                        ("GenuAlpha", "alpha"), ("KSat", "ksat")]:
            for layer in (1, 2):
                self.assertEqual(bindings[f"Map{name}{layer}"], f"$(PathSoilHyd)/{p}{layer}_other")
                self.assertEqual(bindings[f"Map{name}{layer}Forest"], f"$(PathSoilHyd)/{p}{layer}_forest")
            self.assertEqual(bindings[f"Map{name}3"], f"$(PathSoilHyd)/{p}3")


if __name__ == "__main__":
    unittest.main()
