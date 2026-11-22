"""Tóth (2015) PTFs as specified by the JRC LISFLOOD static-map guide.

https://ec-jrc.github.io/lisflood-code/4_Static-Maps_soil-hydraulic-properties/
https://doi.org/10.1111/ejss.12192

Functions use physical units, not encoded SoilGrids integers. Compute PTFs at
each source depth before any vertical or horizontal averaging. Lambda is n-1.
"""
import numpy as np

METHOD_URL = "https://ec-jrc.github.io/lisflood-code/4_Static-Maps_soil-hydraulic-properties/"
PAPER_DOI = "https://doi.org/10.1111/ejss.12192"
METHOD_VERSION = "jrc-toth2015-three-layers-geotiff-v2"
DEPTHS = ("0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm")
EDGES_MM = np.array([0., 50., 150., 300., 600., 1000., 2000.])
# SoilGrids: g/kg -> %, cg/cm3 -> g/cm3, dg/kg -> %, pH*10 -> pH,
# mmol(c)/kg -> cmol(c)/kg. OC is carbon, not organic matter.
DIVISORS = dict(clay=10., silt=10., bdod=100., soc=100., phh2o=10., cec=10.)
PARAMETERS = ("thetas", "thetar", "lambda", "alpha", "ksat")
UNITS = dict(thetas="m3 m-3", thetar="m3 m-3", **{"lambda": "1"},
             alpha="cm-1", ksat="mm day-1")
MAP_NAMES = tuple(f"{p}{layer}_{cover}" for p in PARAMETERS
                  for layer in (1, 2) for cover in ("forest", "other")) + tuple(
                      f"{p}3" for p in PARAMETERS)


def toth(clay, silt, bd, oc, ph, cec, topsoil):
    """Return all five properties with a common validity mask and bound counts.

    Clay/silt/OC in %, BD in g/cm3, CEC in cmol(c)/kg, topsoil in {0,1}.
    Invalid inputs/physical hurdles are masked, never repaired by changing thetaR.
    Only JRC's recommended upper caps for alpha and lambda are applied.
    """
    c, s, b, o, h, e, t = np.broadcast_arrays(*[
        np.asarray(a, dtype="float64") for a in (clay, silt, bd, oc, ph, cec, topsoil)])
    valid = (np.isfinite(c+s+b+o+h+e+t) & (c >= 0) & (s >= 0)
             & (c+s <= 100) & (b > 0) & (o >= 0) & (o <= 100)
             & (h >= 0) & (h <= 14) & (e >= 0) & ((t == 0) | (t == 1)))
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        props = {
            "thetas": 0.83080 - 0.28217*b + 0.0002728*c + 0.000187*s,
            "thetar": np.where(100-s-c < 2., 0.179, 0.041),
            "lambda": 10.**(0.22236 - 0.30189*b - 0.05558*t
                             - 0.005306*c - 0.003084*s - 0.01072*o),
            "alpha": 10.**(-0.43348 - 0.41729*b - 0.04762*o + 0.21810*t
                            - 0.01581*c - 0.01207*s),
            "ksat": 10. * 10.**(0.40220 + 0.26122*h + 0.44565*t
                                 - 0.02329*c - 0.01265*s - 0.01038*e),
        }
    valid &= ((props["thetas"] < 1) & (props["thetar"] < props["thetas"]))
    for arr in props.values():
        valid &= np.isfinite(arr) & (arr > 0)
    stats = dict(invalid=int((~valid).sum()),
                 alpha_capped=int((valid & (props["alpha"] > 0.055)).sum()),
                 lambda_capped=int((valid & (props["lambda"] > 0.42)).sum()))
    props["alpha"] = np.minimum(props["alpha"], 0.055)
    props["lambda"] = np.minimum(props["lambda"], 0.42)
    return {p: np.where(valid, a, np.nan) for p, a in props.items()}, stats


def depth_average(values, start_mm, thickness_mm):
    """Overlap-weight six source properties into one actual model soil layer.

    Extend the 100-200 cm value below 2 m. A missing overlapping band invalidates
    the result; missing non-overlapping bands do not. Never average the raw
    predictors first or silently renormalize over only the available depths.
    """
    values = np.asarray(values, dtype="float64")
    start, thickness = np.broadcast_arrays(np.asarray(start_mm, dtype="float64"),
                                           np.asarray(thickness_mm, dtype="float64"))
    if values.shape != (6, *start.shape):
        raise ValueError("Expected six source bands on the layer-depth grid")
    end = start + thickness
    valid = np.isfinite(start) & np.isfinite(thickness) & (start >= 0) & (thickness > 0)
    total = np.zeros(start.shape)
    for i in range(6):
        bottom = EDGES_MM[i+1] if i < 5 else np.inf
        weight = np.maximum(0, np.minimum(end, bottom) - np.maximum(start, EDGES_MM[i]))
        used = weight > 0
        valid &= ~used | np.isfinite(values[i])
        total += np.where(used, np.nan_to_num(values[i]) * weight, 0)
    result = np.full(start.shape, np.nan)
    np.divide(total, thickness, out=result, where=valid)
    return result


def weighted_mean(values, weights):
    """Common-mask surface averaging; zero-weight missing surfaces are harmless."""
    values, weights = np.broadcast_arrays(np.asarray(values, dtype="float64"),
                                          np.asarray(weights, dtype="float64"))
    used = weights > 0
    valid = np.all(np.isfinite(weights) & (weights >= 0)
                   & (~used | np.isfinite(values)), axis=0)
    denominator = np.sum(weights, axis=0)
    numerator = np.sum(np.where(used, values, 0) * weights, axis=0)
    result = np.full(denominator.shape, np.nan)
    np.divide(numerator, denominator, out=result, where=valid & (denominator > 0))
    return result
