"""Read existing calibration artifacts; write this diagnostic directory only."""
from pathlib import Path
from datetime import datetime, timezone
from io import StringIO
import hashlib
import json
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
EXPERIMENT = ROOT / "regions/lev6_4061001260_single/calibration/experiments/single_gauge_4120998630_20261012_v2"
OUT = ROOT / 'regions/lev6_4061001260_single/reports/single_gauge_4120998630_20261012_v2/diagnosis/optimizer'
CATCHMENT = EXPERIMENT / "catchments/1"
history_text = (CATCHMENT / "paramsHistory.csv").read_text()
history = pd.read_csv(StringIO(history_text)).iloc[3:].reset_index(drop=True)
history["generation"] = history.generation.astype(int)
bounds = pd.read_csv(EXPERIMENT / "param_ranges.csv").set_index("ParameterName")
names = bounds.index.tolist()
kge_name = "Kling Gupta Efficiency"
best = history.loc[history[kge_name].idxmax()]
obs = pd.read_csv(CATCHMENT / "station/observations.csv", index_col=0)
obs.index = pd.to_datetime(obs.index, format="%d/%m/%Y %H:%M")
obs = obs.loc["2006-01-01":"2015-12-31"].iloc[:, 0].to_numpy()

def xml_values(path):
    tree = ET.parse(path)
    # Literal user variables precede bindings that refer to those user variables.
    result = {}
    for elem in tree.iter("textvar"):
        result.setdefault(elem.attrib["name"], elem.attrib["value"])
    return result

score_checks = []
parameter_mismatches = []
path_mismatches = []
for _, row in history.iterrows():
    rid = row.randId
    values = np.loadtxt(CATCHMENT / "out" / rid / "dis.tss", skiprows=4)
    if values.shape != (4748, 2):
        raise ValueError((rid, values.shape))
    sim = values[1096:, 1]
    if len(sim) != len(obs) or not np.isfinite(sim).all():
        raise ValueError((rid, "invalid discharge length or values"))
    r = np.corrcoef(obs, sim)[0, 1]
    beta = sim.mean() / obs.mean()
    gamma = (sim.std() / sim.mean()) / (obs.std() / obs.mean())
    recomputed = 1 - np.sqrt((r - 1)**2 + (beta - 1)**2 + (gamma - 1)**2)
    score_checks.append({"run_id": rid, "stored_kge": row[kge_name],
                         "recomputed_kge": recomputed,
                         "absolute_difference": abs(row[kge_name] - recomputed)})
    for kind in ["Run", "PreRun"]:
        xml = xml_values(CATCHMENT / f"settings/settings_lisflood{kind}{rid}.xml")
        for name in names:
            actual = float(xml["CalChanMan" if name == "CalChanMan1" else name])
            if not np.isclose(actual, row[name], rtol=1e-14, atol=1e-14):
                parameter_mismatches.append([rid, kind, name, actual, row[name]])
        if xml["PathOut"] != f"$(PathRoot)/out/{rid}":
            path_mismatches.append([rid, kind, xml["PathOut"]])
        if kind == "Run" and xml["UZInitValue"] != "$(PathOut)/uz.end.nc":
            path_mismatches.append([rid, kind, "UZInitValue", xml["UZInitValue"]])

top = history.nlargest(min(24, len(history)), kge_name)
bound_summary = []
for name in names:
    lo, hi = bounds.loc[name, ["MinValue", "MaxValue"]]
    scaled = (top[name] - lo) / (hi - lo)
    bound_summary.append({"parameter": name, "allowed_min": lo, "allowed_max": hi,
                          "best_value": best[name], "top24_min": top[name].min(),
                          "top24_max": top[name].max(),
                          "top24_within_lower_5percent": int((scaled <= .05).sum()),
                          "top24_within_upper_5percent": int((scaled >= .95).sum())})

unique = history.drop_duplicates(subset=names).reset_index(drop=True)
x = unique[names].to_numpy()
pairs = []
for i in range(len(unique)):
    for j in range(i + 1, len(unique)):
        mask = ~np.isclose(x[i], x[j], rtol=1e-12, atol=1e-12)
        if mask.sum() != 1:
            continue
        name = names[np.flatnonzero(mask)[0]]
        a, b = sorted([i, j], key=lambda index: unique.loc[index, name])
        low, high = unique.loc[a], unique.loc[b]
        pairs.append({"parameter": name, "low_run": low.randId, "high_run": high.randId,
                      "low_value": low[name], "high_value": high[name],
                      "low_kge": low[kge_name], "high_kge": high[kge_name],
                      "delta_kge": high[kge_name] - low[kge_name],
                      "low_r": low.Correlation, "high_r": high.Correlation,
                      "low_beta": low["Signal ratio (s/o) (Bias)"],
                      "high_beta": high["Signal ratio (s/o) (Bias)"],
                      "low_gamma": low["Noise ratio (s/o) (Spread)"],
                      "high_gamma": high["Noise ratio (s/o) (Spread)"]})

generation = history.groupby("generation")[kge_name].agg(["count", "min", "median", "max"])
generation["best_so_far"] = generation["max"].cummax()
generation["gain_over_three_generations"] = generation.best_so_far.diff(3)
generation["complete"] = generation["count"] == [48 if g == 0 else 32 for g in generation.index]
generation["stall_condition_if_complete"] = (
    generation.index.to_numpy() >= 6
) & (generation.gain_over_three_generations < .003) & generation.complete

duplicates = history[history.duplicated(subset=names, keep=False)]
duplicate_variation = duplicates.groupby(names)[kge_name].agg(["min", "max"])
stats = {
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "history_sha256": hashlib.sha256(history_text.encode()).hexdigest(),
    "evaluations": len(history), "unique_ids": history.randId.nunique(),
    "unique_parameter_vectors": len(unique), "duplicate_evaluations": len(history)-len(unique),
    "largest_duplicate_kge_difference": float((duplicate_variation["max"]-duplicate_variation["min"]).max()),
    "best_run": best.randId, "best_kge": best[kge_name],
    "best_r": best.Correlation, "best_beta": best["Signal ratio (s/o) (Bias)"],
    "best_gamma": best["Noise ratio (s/o) (Spread)"],
    "score_days": len(obs), "warmup_days_excluded": 1096,
    "score_start": "2006-01-01", "score_end": "2015-12-31",
    "max_absolute_recomputed_kge_difference": max(s["absolute_difference"] for s in score_checks),
    "parameter_xml_mismatches": parameter_mismatches,
    "candidate_output_or_initialization_path_mismatches": path_mismatches,
    "top24_bounds_are_associations_not_global_sensitivity": True,
    "one_parameter_pairs_compare_existing_runs_only": True,
}
(OUT / "summary.json").write_text(json.dumps(stats, indent=2) + "\n")
pd.DataFrame(score_checks).to_csv(OUT / "score_reproduction.csv", index=False)
pd.DataFrame(bound_summary).to_csv(OUT / "top24_bounds.csv", index=False)
pd.DataFrame(pairs).to_csv(OUT / "existing_one_parameter_pairs.csv", index=False)
generation.to_csv(OUT / "generation_summary.csv")
history.to_csv(OUT / "history_snapshot.csv", index=False)
print(json.dumps(stats, indent=2))
print(generation.to_string())
