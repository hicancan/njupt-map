"""Reproject the pinned Copernicus point DSM to the scene's local metre grid.

Authoring only. The build reads the signed little-endian decimetres, not the
48.8 MB source raster or this script. No image pixels become texture assets.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from shapely import get_coordinates
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import WGS_TO_M, M_TO_WGS, _local, load_layers, origin_of

def sha(data):
    return hashlib.sha256(data).hexdigest()


def sample_at_points(im, lon, lat):
    sx, sy, _ = im.tag_v2[33550]
    px, py, _, x, y, _ = im.tag_v2[33922]
    keys = {int(k):int(v) for k,t,n,v in np.asarray(im.tag_v2[34735][4:]).reshape(-1,4) if t == 0 and n == 1}
    if keys.get(1025) != 2 or keys.get(2048) != 4326 or (px,py) != (0.,0.):
        raise ValueError('need an unrotated, WGS84 pixel-is-point GeoTIFF')
    col, row = (lon-x)/sx, (y-lat)/sy
    i, j = np.floor(col).astype(int), np.floor(row).astype(int)
    a,b,c,d = int(i.min()),int(j.min()),int(i.max()+2),int(j.max()+2)
    if a<0 or b<0 or c>im.width or d>im.height:
        raise ValueError('required extent is outside the documented source tile')
    z = np.asarray(im.crop((a,b,c,d)), dtype=float)
    if not np.isfinite(z).all() or np.any(z <= -32000):
        raise ValueError('void in elevation source')
    u, v = col-i, row-j
    i,j = i-a,j-b
    return (1-v)*((1-u)*z[j,i]+u*z[j,i+1]) + v*((1-u)*z[j+1,i]+u*z[j+1,i+1])


def build(root, tiff):
    root = Path(root)
    source = json.loads((root/'bindings/terrain/source.json').read_bytes())
    if (sha(tiff.read_bytes()) != source['sha256'] or tiff.stat().st_size != source['bytes']):
        raise ValueError('unexpected Copernicus release, tile or bytes')
    layers = load_layers(root)
    origin = origin_of(layers)
    tile_m, step_m = 256, 32
    horizon = math.ceil(6000/tile_m)*tile_m
    needed = ('campuses','buildings','context_buildings','ways','waters','greens','sports','surfaces')
    coords = [get_coordinates(_local(shape(f['geometry']),origin)) for k in needed for f in layers[k] if f.get('geometry')]
    core = math.ceil(np.max(np.abs(np.concatenate(coords)))/tile_m)*tile_m
    axis = np.arange(-horizon,horizon+step_m,step_m)
    ex,ny = np.meshgrid(axis+origin[0],axis+origin[1])
    lon,lat = M_TO_WGS(ex,ny)
    with Image.open(tiff) as im:
        z = sample_at_points(im,lon,lat)
    quant_m=.1
    q = np.rint(z/quant_m)
    if q.min()<=-32768 or q.max()>32767:
        raise ValueError('height outside the signed decimetre interval')
    data = q.astype('<i2').tobytes(order='C')
    datum = json.loads((root/'twin/landscape/vertical-datum.json').read_bytes())
    spec = {
        'format':'regional-heightfield/1','grid_file':'heights.i16le',
        'sha256':sha(data),'size':list(z.shape),'origin_xy_m':[-horizon,-horizon],
        'step_m':step_m,'unit_m':quant_m,'tile_m':tile_m,'mesh_tile_m':1024,
        'core_xyxy_m':[-core,-core,core,core],'collar_m':256,
        'lod':[{'through_m':512,'step_m':32},{'through_m':1536,'step_m':64},
               {'through_m':3072,'step_m':128},{'through_m':None,'step_m':256}],
        'horizontal_crs':'EPSG:32650','vertical_crs':source['vertical_crs'],
        'projected_origin_m':origin,'vertical_origin_m':source['local_absolute_origin_m'],
        'source':{'product':source['product'],'url':source['source_url'],'sha256':source['sha256'],
                  'doi': source['doi'],'license':source['license'],'attribution':datum['attribution'],
                  'notice':datum['notice']},
    }
    return spec,data


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('tiff',type=Path)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--write',type=Path,help='author directory (otherwise validate only)')
    args=p.parse_args()
    spec,data=build(args.root,args.tiff)
    if args.write:
        args.write.mkdir(parents=True,exist_ok=True)
        (args.write/spec['grid_file']).write_bytes(data)
        (args.write/'index.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:spec[k] for k in ('format','size','step_m','core_xyxy_m','sha256')}))
