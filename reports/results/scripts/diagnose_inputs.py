"""Read archived single-gauge inputs/results; never run or modify LISFLOOD.

Run with the lisflood Python environment. Outputs are written under regions/lev6_4061001260_single/reports/single_gauge_bias_review/.
"""
import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import sys

import netCDF4
import numpy as np
import pandas as pd
import pcraster as pcr

ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT.parent / (ROOT.name + ".worktrees") / "kge-volume-debugging-steps/archive/roi_lev6_4061001260/Calibration"
OUT = ROOT / "regions/lev6_4061001260_single/reports/single_gauge_bias_review"
OUT.mkdir(parents=True, exist_ok=True)
MAPS = ARCHIVE / "catchments/1/maps"
MODULES = Path(sys.prefix) / "lib/python3.10/site-packages/lisflood/hydrological_modules"


def raster(name):
    with netCDF4.Dataset(MAPS / name) as ds:
        var = next(v for v in ds.variables.values() if v.ndim == 2)
        return np.ma.filled(var[:].astype(float), np.nan)


def tss(path):
    with path.open() as fh:
        fh.readline()
        count = int(fh.readline())
    arr = np.loadtxt(path, skiprows=count + 2)
    dates = pd.Timestamp("2003-01-01") + pd.to_timedelta(arr[:, 0] - 1, unit="D")
    return pd.Series(arr[:, 1], index=dates).where(np.abs(arr[:, 1]) < 1e20)


def expression(path, target):
    tree = ast.parse(path.read_text())
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Assign)
             and any(ast.unparse(t) == target for t in n.targets)]
    assert len(nodes) == 1, (path, target, len(nodes))
    return ast.Expression(nodes[0].value)


pcr.setclone(str(MAPS / "ldd.map"))
ldd = pcr.readmap(str(MAPS / "ldd.map"))
outlet = pcr.readmap(str(MAPS / "outletsmall.map"))
basin = pcr.pcr2numpy(pcr.catchment(ldd, pcr.nominal(outlet)), 0) > 0
chan = np.nan_to_num(raster("chan.nc"), nan=0) > 0
cell_area = pcr.clone().cellSize() ** 2
area = basin.sum() * cell_area
channel_map = pcr.numpy2pcr(pcr.Boolean, np.where(basin, chan, 255).astype("uint8"), 255)
connected = pcr.pcr2numpy(pcr.catchment(pcr.lddmask(ldd, channel_map), pcr.nominal(outlet)), 0) > 0
summary = {"archive": str(ARCHIVE), "upstream_cells": int(basin.sum()),
           "channel_cells": int((basin & chan).sum()), "area_km2": area / 1e6,
           "channel_fraction": float(chan[basin].mean()),
           "channel_cells_connected_to_outlet": int((connected & basin).sum())}
summary["geometry_coverage"] = {}
for name in ["chanleng", "changrad", "chanman", "chanbw", "chanbnkf", "chans"]:
    arr = raster(name + ".nc")
    good = np.isfinite(arr) & (arr > 0)
    summary["geometry_coverage"][name] = {
        "positive_finite_upstream_cells": int((good & basin).sum()),
        "positive_finite_nonchannel_cells": int((good & basin & ~chan).sum()),
    }

# Execute only the two existing algebraic expressions on synthetic 1 mm/day
# groundwater runoff. This is an input compatibility check, not a model run.
var = SimpleNamespace(UZOutflowPixel=np.zeros(basin.sum()),
                      LZOutflowToChannelPixel=np.ones(basin.sum()),
                      MMtoM3=cell_area * .001, OFToChanM3=np.zeros(basin.sum()),
                      IsChannelKinematic=chan[basin], InvChanLength=1., InvDtRouting=1/86400.)
scope = {"np": np, "self": SimpleNamespace(var=var)}
surface = MODULES / "surface_routing.py"
routing = MODULES / "routing.py"
scope["SideflowChanM3"] = eval(compile(expression(surface, "self.var.ToChanM3Runoff"), str(surface), "eval"), scope)
sideflow_expr = compile(expression(routing, "SideflowChan"), str(routing), "eval")
current_rate = eval(sideflow_expr, scope).sum()
var.IsChannelKinematic = np.ones(basin.sum(), dtype=bool)
full_rate = eval(sideflow_expr, scope).sum()
summary["synthetic_uniform_groundwater_check"] = {
    "generated_m3_s": area * .001 / 86400,
    "admitted_current_mask_m3_s": float(current_rate),
    "admitted_all_cells_mask_m3_s": float(full_rate),
    "note": "Routing-input algebra only; not a prediction of corrected outlet discharge. Geometry must also be regenerated.",
}
summary["source_sha256"] = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in [surface, routing]}
assert np.isclose(full_rate, area * .001 / 86400)
assert np.isclose(current_rate / full_rate, chan[basin].mean())

ref = pd.read_csv(ROOT / "regions/lev6_4061001260_single/GRRR/grrr_selected_2003_2020.csv", index_col=0, parse_dates=True)["hybas_4120998630"]
metrics, monthly = [], []
for run in ["13_23", "0_47", "0_48"]:
    run_dir = ARCHIVE / "catchments/1/out" / run
    data = pd.DataFrame({key: tss(run_dir / (key + ".tss"))
                         for key in ["dis", "rainUps", "snowUps", "etUps", "lzUps"]})
    data["reference"] = ref
    data = data.loc["2012-07-02":"2020-12-31"].dropna()
    r = data.dis.corr(data.reference)
    beta = data.dis.mean() / data.reference.mean()
    gamma = (data.dis.std() / data.dis.mean()) / (data.reference.std() / data.reference.mean())
    metrics.append(dict(run=run, n=len(data), r=r, beta=beta, gamma=gamma,
                        kge=1-np.sqrt((r-1)**2+(beta-1)**2+(gamma-1)**2),
                        sim_mean_m3_s=data.dis.mean(), reference_mean_m3_s=data.reference.mean(),
                        precipitation_mm_year=(data.rainUps + data.snowUps).mean()*365.25,
                        reference_pet_mm_year=data.etUps.mean()*365.25,
                        simulated_runoff_mm_year=data.dis.mean()*86400/area*1000*365.25,
                        reference_runoff_mm_year=data.reference.mean()*86400/area*1000*365.25,
                        lz_change_mm=data.lzUps.iloc[-1]-data.lzUps.iloc[0]))
    month = data.groupby(data.index.month).mean()
    month.index.name = "month"
    month["run"] = run
    monthly.append(month.reset_index())
pd.DataFrame(metrics).to_csv(OUT / "diagnostic_metrics.csv", index=False)
pd.concat(monthly).to_csv(OUT / "monthly_diagnostics.csv", index=False)
(OUT / "input_audit.json").write_text(json.dumps(summary, indent=2) + "\n")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), constrained_layout=True)
img = np.where(basin, np.where(chan, 2., 1.), np.nan)
from matplotlib.colors import ListedColormap
axes[0].imshow(img, cmap=ListedColormap(["#e4e8eb", "#176b9a"]), interpolation="nearest")
axes[0].set_title("Only 11.7% of basin cells are routing cells")
axes[0].set_axis_off()
axes[0].text(.02, .02, "Blue: current channels | Grey: excluded cells", transform=axes[0].transAxes, fontsize=9)
for frame, label, color in [(monthly[0], "Best surviving trial", "#d47831"),
                            (monthly[1], "Trial with nearly correct mean", "#777777")]:
    axes[1].plot(frame.month, frame.dis, label=label, color=color)
axes[1].plot(monthly[0].month, monthly[0].reference, color="#176b9a", label="GRRR model reference", linewidth=2)
axes[1].set_xticks(range(1, 13), list("JFMAMJJASOND"))
axes[1].set_ylabel("Monthly mean discharge (m³/s)")
axes[1].set_title("More volume did not restore dry-season flow")
axes[1].legend(fontsize=8, frameon=False)
axes[1].spines[["top", "right"]].set_visible(False)
fig.savefig(OUT / "input_and_seasonal_diagnosis.png", dpi=160)
plt.close(fig)
print(json.dumps(summary, indent=2))
print(pd.DataFrame(metrics).to_string(index=False))
