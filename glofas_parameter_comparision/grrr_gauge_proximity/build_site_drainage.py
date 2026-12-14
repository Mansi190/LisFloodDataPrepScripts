"""Build Gunupur display reaches from a project-generated 300 m mask and buffered SRTM DEM.

Usage: build_site_drainage.py <scratch maps directory with area.tif> <project GEE DEM>
Use a dedicated site scratch directory. The routing functions write maps there.
"""
import argparse
from pathlib import Path
import sys

import geopandas as gp
import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling
from shapely.geometry import LineString

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[1] / 'scripts/pipeline'))
from pipeline_config import region_directory

REGION = Path(region_directory(4121059830, 12, "catchment"))
import topographyMapsScript as topo
from channels import finalize_ldd, generate_upstream_area
from utils import condition_dem


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('maps',type=Path)
    parser.add_argument('dem',type=Path)
    args = parser.parse_args()
    mask_path = args.maps/'area.tif'
    with rasterio.open(mask_path) as ds:
        mask, grid, crs = ds.read(1), ds.transform, ds.crs
    height,width = mask.shape
    # Condition the buffered DEM, then crop on exact 10-by-10 model-cell boundaries.
    pad = 60
    fine_grid = grid * rasterio.Affine.scale(.1) * rasterio.Affine.translation(-pad,-pad)
    fine_shape = (10*height+2*pad,10*width+2*pad)
    aligned = args.maps/'srtm_aligned_buffer.tif'
    with rasterio.open(args.dem) as src, rasterio.open(aligned,'w',driver='GTiff',
            height=fine_shape[0],width=fine_shape[1],count=1,dtype='float32',crs=crs,
            transform=fine_grid,nodata=-9999,compress='lzw') as dst:
        reproject(rasterio.band(src,1),rasterio.band(dst,1),resampling=Resampling.nearest)
    directions,accumulation,_ = condition_dem(str(aligned))
    topo.OUTPUT_DIR = str(args.maps)
    topo.compute_ldd_snapped(directions[pad:-pad,pad:-pad],accumulation[pad:-pad,pad:-pad],mask,str(mask_path))
    finalize_ldd(args.maps)
    area = generate_upstream_area(args.maps)
    with rasterio.open(args.maps/'ldd.tif') as ds:
        ldd = ds.read(1)
    offsets = {1:(1,-1),2:(1,0),3:(1,1),4:(0,-1),6:(0,1),7:(-1,-1),8:(-1,0),9:(-1,1)}
    lines,weights = [],[]
    for i,j in zip(*np.where(area>=150)):
        if ldd[i,j] in offsets:
            di,dj = offsets[ldd[i,j]]
            lines.append(LineString([grid*(j+.5,i+.5),grid*(j+dj+.5,i+di+.5)]))
            weights.append(area[i,j])
    frame = gp.GeoDataFrame({'uparea_km2':weights},geometry=lines,crs=crs)
    (REGION / "roi").mkdir(parents=True, exist_ok=True)
    frame.to_crs(4326).to_file(REGION/'roi'/'gunupur_drainage.gpkg',layer='local_routing_300m')
    print(len(frame),'segments; largest contributing cell area',np.nanmax(area))


if __name__=='__main__':
    main()
