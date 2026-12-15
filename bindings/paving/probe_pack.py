"""Read transmitted, quantized eager faces at fixed samples in the candidate zones.

Use the same published map and candidate zone policy for BOTH packs. This tests
vertical agreement with mapped terrain, not accuracy against a ground survey.
"""
from __future__ import annotations
from collections import Counter
import argparse, hashlib, json, math, sys
from pathlib import Path

import numpy as np
from shapely import STRtree, union_all
from shapely.geometry import Point, Polygon, shape

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.map.authored import project_local,load_layers,origin_of
from src.twin.ground import mapped_terrain
from twinview_compile.pack import COARSE,load_pack,read_packed_section
from twinview_compile.paving import build_paving


def metrics(pack):
    m,b=load_pack(pack)
    tables,vertices,indices,instances=read_packed_section(b,m['eager'])
    terrain_shapes=[]; tris=[]; materials=[]
    local_xy=origin_of(layers:=load_layers(ROOT)); local=lambda g:project_local(g,local_xy)
    ldir=ROOT/'twin/landscape'
    rule=json.loads((ldir/'ground.json').read_bytes())
    entries=json.loads((ldir/'forecourts.json').read_bytes())
    area=local(shape(layers['campuses'][0]['geometry'])).buffer(250)
    datum=json.loads((ldir/'vertical-datum.json').read_bytes())
    terrain,_=mapped_terrain(ROOT/'map',layers,local,area,water_styles=rule['lake_relief'],datum_info=datum)
    patch=build_paving(layers,local,rule,area,entries)
    for x,y,z,rx,ry,rz,rw,m_id,_,__,flags,___ in instances:
        if flags & COARSE: continue
        if (rx,ry,rz,rw)!=(0,0,0,32767):raise ValueError('unsupported rotation; audit must be extended')
        first,n,istart,count,scale,material,_=tables[m_id-m['palette']['count']]
        verts=vertices['p'][first:first+n].astype(float)*scale+np.array((x,y,z))
        for tri in verts[indices[istart:istart+count].reshape(-1,3)]:
            g=Polygon(tri[:,:2])
            if g.area<1.e-9 or not patch.footprint.envelope.intersects(g):continue
            terrain_shapes.append(g); tris.append(tri); materials.append(m['materials'][material]['id'])
    index=STRtree(terrain_shapes)
    counts=Counter(); offsets=[]; largest=None; stacks=Counter()
    for mat,poly,z in patch.faces:
        safe=poly.buffer(-.025)   # avoid claiming 2 cm vertex quantization as map error
        if safe.is_empty:continue
        x0,y0,x1,y1=safe.bounds
        xs=range(math.floor(x0/2),math.ceil(x1/2))
        ys=range(math.floor(y0/2),math.ceil(y1/2))
        points=[Point(2*i+.317,2*j+.583) for i in xs for j in ys if safe.covers(Point(2*i+.317,2*j+.583))]
        # Preserve coverage of narrow inlays even if a regular grid misses them.
        if not points:points=[safe.representative_point()]
        for p in points:
            counts['sampled']+=1
            hits=[]
            for q in index.query(p,predicate='intersects'):
                a,bb,c=tris[q]
                ab,ac=bb-a,c-a
                ax,ay=p.x-a[0],p.y-a[1]
                det=ab[0]*ac[1]-ab[1]*ac[0]
                if abs(det)<1.e-10:continue
                u=(ax*ac[1]-ay*ac[0])/det;v=(ab[0]*ay-ab[1]*ax)/det
                hits.append((float(a[2]+u*ab[2]+v*ac[2]),materials[q]))
            if not hits:
                counts['no_face']+=1;continue
            stacks[len({(mid,round(h,3)) for h,mid in hits})]+=1
            ztop,mtop=max(hits)
            if mtop==mat:counts['top_material_match']+=1
            if not any(mid==mat for _,mid in hits):counts['expected_material_missing']+=1
            off=ztop-terrain.ground(p.x,p.y)
            offsets.append(off)
            if largest is None or abs(off)>abs(largest['signed_m']):
                largest={'signed_m':off,'xy_m':[p.x,p.y],'expected':mat,'actual':mtop}
    return {'sha256':hashlib.sha256(b).hexdigest(),'wire_bytes':{
        'manifest':(pack/'manifest.json').stat().st_size,'eager':m['eager']['length'],'palette':m['palette']['length'],'pack':len(b)},
        'counts':dict(sorted(counts.items())),'column_depth_counts':dict(sorted(stacks.items())),
        'top_grade_abs_m':dict(zip(('median','p95','max'),np.percentile(np.abs(offsets),[50,95,100]))),
        'worst':largest}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('pack',type=Path)
    print(json.dumps(metrics(p.parse_args().pack),indent=2))
