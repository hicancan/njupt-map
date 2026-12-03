"""Check the shared lake mesh in a built v2 pack, after coordinate quantization."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import Point, Polygon, shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import _local, load_layers
from src.twin.__main__ import origin_of
from src.twin.ground import level_waters
from src.twin.pack import COARSE, load_pack, read_packed_section
from src.twin.terrain import Terrain


def audit(pack):
    manifest,blob = load_pack(pack)
    meshes,verts,indices,instances = read_packed_section(blob,manifest['eager'])
    materials = [m['id'] for m in manifest['materials']]
    local_origin = origin_of(load_layers(ROOT))
    local = lambda g:_local(g,local_origin)
    layers = load_layers(ROOT)
    area = local(shape(layers['campuses'][0]['geometry'])).buffer(250.)
    terrain = Terrain.load(ROOT/'map/layers/terrain.geojson',local)
    rules = json.loads((ROOT/'twin/landscape/ground.json').read_bytes())
    shore,spec = next((w,s) for w,s in level_waters(layers,local,rules,terrain,area) if s)
    eps = .02  # More than a 256 m tile's combined integer XY and Z quantization.
    solid = shore.polygon.buffer(-eps)
    rings = shore.polygon.boundary.buffer(eps)
    shore_rows = []
    wet_rows = []
    common_bases = {}
    clipped = 0.
    for x,y,z,_,_,_,_,mesh,bid,_,flags,_ in instances:
        if flags & COARSE:
            if bid in common_bases and common_bases[bid]!=z:
                raise ValueError('a building has more than one eager ground base')
            common_bases[bid] = z
            continue
        off,nv,fi,ni,scale,material,_ = meshes[mesh-manifest['palette']['count']]
        pts = verts['p'][off:off+nv]*scale+[x,y,z]
        mat = materials[material]
        if mat==spec['wall_material']:
            shore_rows.extend(v for v in pts if rings.covers(Point(*v[:2])))
        for face in indices[fi:fi+ni].reshape(-1,3):
            v = pts[face]
            px = Polygon(v[:,:2])
            if px.area<1e-8 or not px.intersects(solid):
                continue
            if mat==spec['water_material']:
                wet_rows.extend(v)
            else:
                clipped += px.intersection(solid).area
    shore_rows = np.asarray(shore_rows)
    wet_rows = np.asarray(wet_rows)
    if not len(shore_rows) or not len(wet_rows):
        raise ValueError('missing shared shoreline vertices or water face')
    z = shore_rows[:,2]
    has_bottom = np.abs(z-shore.height_m)<eps
    has_crest = np.abs(z-shore.crest_m)<eps
    if not has_bottom.any() or not has_crest.any() or not (has_bottom|has_crest).all():
        raise ValueError('the retaining face does not share water and crest heights')
    if np.max(np.abs(wet_rows[:,2]-shore.height_m))>=eps:
        raise ValueError('packed water is not level')
    if clipped>eps*eps:
        raise ValueError(f'dry terrain overlaps the wet core by {clipped} m²')
    if len(common_bases)!=len(manifest['buildings']):
        raise ValueError('a mapped building is missing its common eager base')
    return {'water_z_m':shore.height_m,'crest_z_m':shore.crest_m,
            'quantized_tolerance_m':eps,'water_vertex_count':len(wet_rows),
            'shore_vertex_count':len(shore_rows),'dry_overlap_m2':clipped,
            'common_building_bases':len(common_bases)}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pack_dir',type=Path)
    args = p.parse_args()
    print(json.dumps(audit(args.pack_dir),indent=2,allow_nan=False))
