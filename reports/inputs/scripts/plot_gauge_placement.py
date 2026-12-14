"""Plotting helper used by the data preparation pipeline."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/pipeline"))
from pipeline_config import region_for_path
import os
ROOT = Path(__file__).resolve().parents[3]

def plot(out, roi, audit, channel_x, channel_y):
    out = region_for_path(out) / "plots/gauges" / Path(out).name
    out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('MPLCONFIGDIR', str(out / 'cache/matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(12, 13))
    roi.boundary.plot(ax=ax, color='#343a40', linewidth=1)
    ax.scatter(channel_x, channel_y, s=.5, color='#9cc7de', label='Model channel cells')
    for g in audit.itertuples():
        color = '#b71932' if g.status != 'CANDIDATE_REQUIRES_TOPOLOGY_CHECK' else '#146a42'
        ax.scatter(g.original_x, g.original_y, s=26, marker='o', facecolors='none', edgecolors=color)
        ax.annotate(str(g.ObsID), (g.original_x, g.original_y), xytext=(4, 4), textcoords='offset points', fontsize=8, color=color)
        if g.candidate_count:
            ax.plot([g.original_x, g.candidate_x], [g.original_y, g.candidate_y], color=color, linewidth=.7)
            ax.scatter(g.candidate_x, g.candidate_y, s=16, color=color, marker='x')
    ax.set(title='ROI 4061001260: all 38 non-CWC gauges — placement audit', xlabel='Easting (m)', ylabel='Northing (m)')
    ax.text(.01, .01, 'Circles: catalogue coordinates; crosses: nearest eligible candidates\nRed: missing placement, topology conflict, or duplicate cell\nLabels are ObsID in gauge_placement_audit.csv; candidates are not approved outlets',
            transform=ax.transAxes, fontsize=9, bbox=dict(facecolor='white', alpha=.9, edgecolor='none'))
    ax.set_aspect('equal')
    fig.tight_layout()
    fig.savefig(out / 'gauge_placement_review.png', dpi=180)
    plt.close(fig)
