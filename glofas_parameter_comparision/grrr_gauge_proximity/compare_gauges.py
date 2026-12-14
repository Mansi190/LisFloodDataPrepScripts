"""Compare original GRRR reach outlets in basin 4061001260 to calibrated GloFAS v5 points."""
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pyproj import Geod
from shapely import intersects_xy
import xarray as xr

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
REGION = ROOT / 'regions/lev6_4061001260_single'
REPORTS = REGION / 'reports/glofas_comparision'
BASIN = "4061001260"
STORE = "gs://flood-forecasting/hydrologic_predictions/model_id_8583a5c2_v0/hybas_outlet_locations_UNOFFICIAL.zarr"
DATA = OUT.parent / "data/v2.1.1_OS-LISFLOOD-v5.x/intercatchments"
BOOK = DATA / "GloFASv5_calibrated_regionalized_catchements_outlets.xlsx"


def load_reaches(roi):
    with xr.open_zarr(STORE, consolidated=True, chunks=None, storage_options={
        "token": "anon", "session_kwargs": {"trust_env": True}
    }) as ds:
        x, y = ds.longitude.values, ds.latitude.values
        xmin, ymin, xmax, ymax = roi.bounds
        idx = np.flatnonzero((x >= xmin) & (x <= xmax) & (y >= ymin) & (y <= ymax))
        idx = idx[intersects_xy(roi, x[idx], y[idx])]
        points = pd.DataFrame({"grrr_id": ds.gauge_id.values[idx].astype(str),
                               "grrr_lon": x[idx], "grrr_lat": y[idx]})
    assert points.grrr_id.is_unique and points.grrr_id.str.startswith("hybas_").all()
    return points


def main():
    roi = gpd.read_file(REGION / f"roi/hydrobasins_roi_lev6_{BASIN}/hydrobasins_roi_lev6_{BASIN}.shp").to_crs(4326)
    reach = load_reaches(roi.geometry.union_all())
    gauges = pd.read_excel(BOOK, sheet_name="Calibrated")
    selected = pd.read_csv(REGION / "calibration/stations.csv")
    assert set(selected.GaugeID) <= set(reach.grrr_id)
    x, y = gauges.LISFLOOD_X.to_numpy(), gauges.LISFLOOD_Y.to_numpy()
    geod = Geod(ellps="WGS84")
    rows = []
    for p in reach.itertuples():
        _, _, metres = geod.inv(np.full_like(x,p.grrr_lon),np.full_like(y,p.grrr_lat),x,y)
        j = np.argmin(metres)
        rows.append((p.grrr_id,p.grrr_lon,p.grrr_lat,int(gauges.ID.iloc[j]),x[j],y[j],
                     metres[j]/1000,p.grrr_id in set(selected.GaugeID)))
    pairs = pd.DataFrame(rows,columns=["grrr_id","grrr_lon","grrr_lat","glofas_id","glofas_lon",
                                      "glofas_lat","distance_km","selected_for_calibration"])
    pairs = pairs.sort_values("distance_km")
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REGION/"plots/glofas_comparision").mkdir(parents=True, exist_ok=True)
    pairs.to_csv(REPORTS/"nearest_calibrated_gauges.csv",index=False,float_format="%.8f")
    fig, ax = plt.subplots(figsize=(8,8),layout="constrained")
    roi.boundary.plot(ax=ax,color="#66727b",linewidth=1)
    nearest = pairs.drop_duplicates("glofas_id")
    ax.scatter(pairs.grrr_lon,pairs.grrr_lat,s=18,color="#167a82",label="GRRR reach outlet")
    chosen = pairs[pairs.selected_for_calibration]
    ax.scatter(chosen.grrr_lon,chosen.grrr_lat,s=65,facecolors="none",edgecolors="#167a82",label="Calibration shortlist")
    ax.scatter(nearest.glofas_lon,nearest.glofas_lat,s=70,marker="^",color="#aa4936",label="Nearest GloFAS calibrated outlets")
    for p in nearest.itertuples():
        ax.annotate(str(p.glofas_id),(p.glofas_lon,p.glofas_lat),xytext=(5,5),textcoords="offset points")
    for p in pairs.itertuples():
        ax.plot([p.grrr_lon,p.glofas_lon],[p.grrr_lat,p.glofas_lat],color="#9caaa9",alpha=.55,linewidth=.7,zorder=0)
    ax.set(title=f"Nearest GloFAS calibrated outlets to {len(pairs)} GRRR points\nBasin {BASIN}",
           xlabel="Longitude (°E)",ylabel="Latitude (°N)")
    ax.legend(loc="best",fontsize=8)
    fig.savefig(REGION/"plots/glofas_comparision/nearest_calibrated_gauges.png",dpi=175)
    print(pairs.head(10).to_string(index=False))
    print("Total",len(pairs),"counts within 5, 10, 20 km:",[(pairs.distance_km<=d).sum() for d in (5,10,20)])
    print(pairs[pairs.selected_for_calibration].to_string(index=False))


if __name__ == "__main__":
    main()
