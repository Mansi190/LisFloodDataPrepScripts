"""Plotting helper used by the data preparation pipeline."""
from pathlib import Path
import os
ROOT = Path(__file__).resolve().parents[3]
import numpy as np
from shapely.geometry import box
from shapely.strtree import STRtree

def plot_review(output, gauges, roi_frame, network, results, paths, entries, snapped, crs):
    output = ROOT / "display/inputs/generated/inflow" / Path(output).name
    # Keep all plotting caches with generated outputs, not in the user's home.
    os.environ.setdefault("MPLCONFIGDIR", str(output / "cache" / "matplotlib"))
    os.environ.setdefault("XDG_CACHE_HOME", str(output / "cache"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection

    projected = gauges.to_crs(crs)
    roi = roi_frame.to_crs(crs)
    all_lines = [np.asarray(e.geometry.coords) for e in network.reaches]
    orders = np.array([e.order for e in network.reaches])
    tree = STRtree([e.geometry for e in network.reaches])
    maps_dir = output / "maps"
    maps_dir.mkdir(parents=True, exist_ok=True)
    colours = {row.gauge_id: plt.get_cmap("tab20")(i % 20) for i, row in enumerate(projected.itertuples())}

    def draw(ax, ids, gauge_ids):
        collection = LineCollection([all_lines[i] for i in ids], cmap="Blues",
                                    linewidths=0.25 + orders[ids] * 0.10, alpha=0.6)
        collection.set_array(orders[ids])
        collection.set_clim(1, max(orders))
        ax.add_collection(collection)
        roi.boundary.plot(ax=ax, color="black", linewidth=1.4)
        for record in paths:
            if record["gauge_id"] in gauge_ids:
                x, y = record["geometry"].xy
                ax.plot(x, y, color=colours[record["gauge_id"]], linewidth=2)
        for row in projected.itertuples():
            if row.gauge_id in gauge_ids:
                ax.scatter(row.geometry.x, row.geometry.y, color=colours[row.gauge_id],
                           marker="o", edgecolor="black", s=45, zorder=5)
                ax.annotate(row.gauge_id.removeprefix("hybas_"),
                            (row.geometry.x, row.geometry.y), xytext=(5, 5),
                            textcoords="offset points", fontsize=7)
        for record in entries:
            if record["gauge_id"] in gauge_ids:
                p = record["geometry"]
                ax.scatter(p.x, p.y, marker="*", s=140, color=colours[record["gauge_id"]],
                           edgecolor="black", zorder=6)
        for record in snapped:
            if record["gauge_id"] in gauge_ids:
                p = record["geometry"]
                original = projected.loc[projected.gauge_id == record["gauge_id"], "geometry"].iloc[0]
                ax.plot([original.x, p.x], [original.y, p.y], "--", color="orange", linewidth=1)
                ax.scatter(p.x, p.y, marker="x", color="red", s=30, zorder=6)
        ax.set_aspect("equal")
        ax.set_xlabel("Easting (m)")
        ax.set_ylabel("Northing (m)")
        ax.ticklabel_format(style="plain", useOffset=False)
        ax.grid(alpha=0.2)
        return collection

    bounds = np.array([*roi.total_bounds, *projected.total_bounds]).reshape(2, 4)
    x0, y0 = bounds[:, :2].min(axis=0) - 3000
    x1, y1 = bounds[:, 2:].max(axis=0) + 3000
    fig, ax = plt.subplots(figsize=(12, 12))
    ids = np.array(tree.query(box(x0, y0, x1, y1)), dtype=int)
    collection = draw(ax, ids, set(projected.gauge_id))
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_title("Boundary gauges and CoreStack drainage — candidate review\n"
                 "Circle: supplied gauge · ×: nearest match · star: inferred entry")
    fig.colorbar(collection, ax=ax, label="CoreStack stream order", shrink=0.55)
    fig.savefig(maps_dir / "boundary_gauges_overview.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    for result in results:
        gid = result["gauge_id"]
        point = projected.loc[projected.gauge_id == gid, "geometry"].iloc[0]
        objects = [point] + [p["geometry"] for p in paths if p["gauge_id"] == gid]
        bb = np.array([g.bounds for g in objects])
        a, b = bb[:, :2].min(axis=0) - 1500
        c, d = bb[:, 2:].max(axis=0) + 1500
        ids = np.array(tree.query(box(a, b, c, d)), dtype=int)
        fig, ax = plt.subplots(figsize=(9, 9))
        draw(ax, ids, {gid})
        ax.set_xlim(a, c)
        ax.set_ylim(b, d)
        ax.set_title(f"{gid}\n{result['status']}")
        safe = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in gid)
        fig.savefig(maps_dir / f"{safe}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
