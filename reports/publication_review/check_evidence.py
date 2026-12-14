"""Offline review of the two archived single-outlet runs. Never launches LISFLOOD.

Run in the lisflood5 environment. Only review tables in this folder are written.
Gunupur is pinned to complete generations 0..8 to avoid using a changing run.
"""
from math import comb
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import LinearRegression

HERE = Path(__file__).resolve().parent
REGIONS = HERE.parents[1] / "regions"
SANKH = (REGIONS / "lev6_4061001260_single/calibration/experiments"
         / "calibration_4120998630_20261123_runtime2")
GUNUPUR = REGIONS / "lev12_4121059830_catchment/calibration/run_01"
KGE = "Kling Gupta Efficiency"
PARAMS = ["UpperZoneTimeConstant", "LowerZoneTimeConstant", "GwPercValue",
          "LZThreshold", "b_Xinanjiang", "PowerPrefFlow", "CalChanMan1"]


def scores(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    if y.shape != p.shape or not np.isfinite([y, p]).all() or (p >= 1e20).any():
        raise ValueError("Invalid daily pairs")
    r = np.corrcoef(y, p)[0, 1]
    beta = p.mean() / y.mean()
    gamma = (p.std() / y.std()) / beta
    return dict(kge_prime=1 - np.linalg.norm([r - 1, beta - 1, gamma - 1]),
                correlation=r, bias_pct=100 * (beta - 1), cv_ratio=gamma,
                mae_m3_s=np.abs(y - p).mean(), rmse_m3_s=np.mean((y - p)**2)**0.5,
                nse=1 - np.sum((y - p)**2) / np.sum((y - y.mean())**2))


def sankh_comparison():
    def read(path):
        frame = pd.read_csv(SANKH / path, index_col="date", parse_dates=True)
        if not frame.index.equals(pd.date_range("2003-01-01", "2020-12-31")):
            raise ValueError(path)
        return frame

    y = read("reference/grrr_full.csv")["hybas_4120998630"]
    data = {}
    for name, folder in [("Default", "preflight"), ("Calibrated", "selected_validation")]:
        budget = read(folder + "/out/run/water_budget.csv")
        data[name] = budget.outlet_discharge_m3_s
    train = y.loc["2006":"2015"]
    # Twelve means, each estimated using only days in the calibration window.
    data["Monthly GRRR mean"] = pd.Series(
        y.index.month.map(train.groupby(train.index.month).mean()), index=y.index)
    ratio = train.mean() / data["Calibrated"].loc[train.index].mean()
    data["Calibrated x train ratio"] = data["Calibrated"] * ratio
    threshold = train.quantile(.95)
    print("Training ratio and GRRR daily Q95", ratio, threshold)
    rows = []
    for start, end in [("2006", "2015"), ("2016", "2020"),
                       *((str(i), str(i)) for i in range(2016, 2021))]:
        ref = y.loc[start:end]
        for name, values in data.items():
            pred = values.loc[ref.index]
            high, flagged = ref > threshold, pred > threshold
            rows.append(dict(start=start, end=end, days=len(ref), method=name,
                             **scores(ref, pred), hits=(high & flagged).sum(),
                             false_alarms=(~high & flagged).sum(), misses=(high & ~flagged).sum(),
                             high_day_mae_m3_s=(pred - ref).abs()[high].mean()))
    return pd.DataFrame(rows)


def read_trials(run, end_gen):
    station = run / "catchments/1"
    hist = pd.read_csv(station / "paramsHistory.csv", skiprows=[1, 2, 3],
                       float_precision="round_trip")
    hist = hist[hist.generation.between(0, end_gen)].copy()
    if (hist.groupby("generation").size().to_dict() !=
            {0: 48, **{g: 32 for g in range(1, end_gen + 1)}} or not hist.randId.is_unique):
        raise ValueError(f"Unexpected trial counts for {run.name}")
    ref = pd.read_csv(station / "station/observations.csv", index_col=0).iloc[:, 0]
    ref.index = pd.to_datetime(ref.index, format="%d/%m/%Y %H:%M")
    if not ref.index.equals(pd.date_range("2003-01-01", "2015-12-31")):
        raise ValueError("Unexpected calibration window")
    days = np.arange(1, 1 + len(ref))
    deltas = []
    for _, row in hist.iterrows():
        trial = row.randId
        xml = station / "settings" / f"settings_lisfloodRun{trial}.xml"
        values = {v.get("name"): v.get("value") for v in ET.parse(xml).iter("textvar")
                  if not v.get("value", "").startswith("$")}
        if values["CalendarDayStart"] != "01/01/2003 00:00":
            raise ValueError(xml)
        params = [float(values[p.replace("CalChanMan1", "CalChanMan")]) for p in PARAMS]
        np.testing.assert_allclose(params, row[PARAMS].to_numpy(float), rtol=1e-12, atol=1e-12)
        # Both runs have one discharge column and 1,096 warm-up days.
        path = station / "out" / trial / "dis.tss"
        step, discharge = np.loadtxt(path, skiprows=4, unpack=True)
        np.testing.assert_array_equal(days, step)
        measured = scores(ref.iloc[1096:], discharge[1096:])["kge_prime"]
        deltas.append(abs(measured - row[KGE]))
    if not np.isfinite(deltas).all() or max(deltas) > 1e-5:
        raise ValueError(f"Trial score discrepancy {max(deltas)}")
    print(run.name, len(hist), "verified, max KGE difference", max(deltas))
    # Some offspring repeat earlier vectors. Keep their first occurrence only.
    return hist.sort_values(["generation", "runNumber"]).drop_duplicates(PARAMS)


def random_best(y, k):
    """Exact mean maximum over uniform k-subsets. Each maximum fixes one item."""
    return sum(v * comb(i, k - 1) for i, v in enumerate(sorted(y))) / comb(len(y), k)


def transfer(sankh, gunupur):
    paired = sankh.query("generation == 0").merge(
        gunupur.query("generation == 0"), on=PARAMS, validate="one_to_one",
        suffixes=("_s", "_g"))
    if len(paired) != 48:
        raise ValueError("Expected 48 identical starting vectors")
    table = paired[["randId_s", "randId_g", KGE + "_s", KGE + "_g"]].copy()
    table.columns = ["sankh_trial", "gunupur_trial", "sankh_kge", "gunupur_kge"]
    for region in ("sankh", "gunupur"):
        table[region + "_rank"] = table[region + "_kge"].rank(ascending=False).astype(int)
    print("Initial Spearman", table.sankh_rank.corr(table.gunupur_rank))
    print("Shared top five", ((table.sankh_rank <= 5) & (table.gunupur_rank <= 5)).sum())
    rows = []
    for name, source, target in [("Gunupur", sankh, gunupur), ("Sankh", gunupur, sankh)]:
        training = source.query("generation == 0")
        # Fixed source-only model. No trial ID, generation, flow or other output as input.
        batches = target[target.generation.between(1, 8)]
        trees = []
        for seed in range(20):
            model = ExtraTreesRegressor(n_estimators=100, random_state=seed, n_jobs=1)
            model.fit(training[PARAMS], training[KGE])
            trees.append(pd.Series(model.predict(batches[PARAMS]), index=batches.index))
        linear = LinearRegression().fit(training[PARAMS], training[KGE])
        for gen, batch in batches.groupby("generation"):
            if not batch.merge(training, on=PARAMS).empty:
                raise ValueError("Shared parameter vectors between training and test")
            actual = batch[KGE]
            pred = trees[0].loc[batch.index]
            picks = [actual.loc[p.loc[batch.index].nlargest(5).index].max() for p in trees]
            line = pd.Series(linear.predict(batch[PARAMS]), index=batch.index)
            expected = random_best(actual, 5)
            rows.append(dict(target=name, generation=int(gen), n=len(batch),
                             spearman=pred.rank().corr(actual.rank()), best_in_batch=actual.max(),
                             best_of_five_ml=picks[0], expected_best_of_five_random=expected,
                             ml_minus_random=picks[0] - expected,
                             mean_over_20_tree_seeds=np.mean(picks),
                             best_of_five_linear=actual.loc[line.nlargest(5).index].max()))
    return table.sort_values("sankh_rank"), pd.DataFrame(rows)


if __name__ == "__main__":
    comparison = sankh_comparison()
    matched, replay = transfer(read_trials(SANKH, 10), read_trials(GUNUPUR, 8))
    print(comparison.head(8).round(4).to_string(index=False))
    print(replay.groupby("target").mean().round(4).to_string())
    for tag, data in [("sankh_scores", comparison), ("starting_ranks", matched),
                      ("transfer_replay", replay)]:
        data.to_csv(HERE / (tag + ".csv"), index=False, float_format="%.9f")
