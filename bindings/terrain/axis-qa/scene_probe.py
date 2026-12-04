"""Independently intersect the transmitted, quantized eager mesh. Counts are not survey error."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from pyproj import Transformer
from shapely import STRtree, union_all
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import transform
from twinview_compile.pack import COARSE, load_pack, read_packed_section

AXIS_BUILDINGS = ("仙林/教1", "仙林/教2", "仙林/教3", "仙林/教4", "仙林/图书馆")
GATE_ID = "仙林/南门"
CANONICAL_ROADS = frozenset({"paving-grey", "asphalt", "granite-grey", "concrete-light", "stone-dark-grey"})
MAX_FACE_SLOPE = 2.5  # exclude sidelines/vertical trim as walking grounds; not an accessible-grade criterion.

def points(line, spacing):
    n = max(1, math.ceil(line.length / spacing))
    return [line.interpolate(i/n, normalized=True) for i in range(n+1)]

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def quantiles(values):
    if not values: return None
    a=np.asarray(values, dtype=float)
    return {k: round(float(v),6) for k,v in zip(("min","median","p95","max"), np.percentile(a,[0,50,95,100]))}

def triangle_height(t,p):
    a=t[0]; v=t[1]-a; w=t[2]-a; x,y=p[0]-a[0],p[1]-a[1]
    det=v[0]*w[1]-v[1]*w[0]
    if abs(det)<1e-9:return None
    u=(x*w[1]-y*w[0])/det; b=(v[0]*y-v[1]*x)/det
    if min(u,b,1-u-b)<-1e-7:return None
    return float(a[2]+u*v[2]+b*w[2])

class Eager:
    def __init__(self,m,blob,channel="visual"):
        if channel not in ("visual","physical"):raise ValueError(channel)
        if channel=="physical" and m.get("ground_support",{}).get("format")!="heightfield-walk/1":raise ValueError("no authoritative physical channel")
        meshes,verts,indices,instances=read_packed_section(blob,m['eager'])
        self.tris=[]; self.mats=[]; self.shell=defaultdict(list); self.cap=defaultdict(list); self.bases=defaultdict(set)
        for x,y,z,qx,qy,qz,qw,ref,bid,_,flag,_ in instances:
            if bool(flag & 4)!=(channel=="physical"):continue
            assert (qx,qy,qz,qw)==(0,0,0,32767),'rotated eager mesh: extend audited transformation before reuse'
            o,n,start,count,scale,material,_=meshes[ref-m['palette']['count']]
            xyz=verts['p'][o:o+n].astype(float)*scale+np.array([x,y,z])
            faces=xyz[indices[start:start+count].reshape(-1,3)]
            if flag & COARSE:
                key=m['buildings'][bid]; self.bases[key].add(z)
                for t in faces:
                    xy=t[:,:2]
                    face=Polygon(xy)
                    if face.area>1e-7:self.cap[key].append(face)
                    # A wall triangle has two horizontally coincident corner vertices.
                    dup=next(((i,j) for i,j in ((0,1),(1,2),(2,0)) if np.linalg.norm(xy[i]-xy[j])<1e-6),None)
                    if dup and np.ptp(t[:,2])>.05:
                        i,j=dup; k=3-i-j
                        if np.linalg.norm(xy[k]-xy[i])<1e-4: continue
                        self.shell[key].append((LineString([xy[i],xy[k]]),t[i,2],t[j,2],t[k,2]))
                continue
            for t in faces:
                normal=np.cross(t[1]-t[0],t[2]-t[0])
                if abs(normal[2])<1e-8 or np.linalg.norm(normal[:2])>abs(normal[2])*MAX_FACE_SLOPE:continue
                self.tris.append(t)
                self.mats.append(m['materials'][material]['id'])
        self.index=STRtree([Polygon(t[:,:2]) for t in self.tris])
    def column(self, p):
        hits=[]
        for i in self.index.query(p):
            z=triangle_height(self.tris[i],p.coords[0])
            if z is not None: hits.append((z,self.mats[i]))
        return sorted(hits, reverse=True)
    def building(self, key, geom):
        if geom.geom_type=='MultiPolygon':
            if len(geom.geoms)!=1: raise ValueError(key+': multiple components: report separately')
            geom=geom.geoms[0]
        walls=self.shell[key]; index=STRtree([l for l,*_ in walls])
        gaps=[]; embeds=[]; miss_wall=miss_dry=counts=0; worst=None
        rendered=union_all(self.cap[key])
        footprint_iou=geom.intersection(rendered).area/geom.union(rendered).area
        components=rendered.geoms if rendered.geom_type=="MultiPolygon" else [rendered]
        rings=[ring for poly in components for ring in (poly.exterior,*poly.interiors)]
        for ring in rings:
            # retain every corner, not only regularly spaced points along the whole perimeter
            samples=[p for a,b in zip(ring.coords, list(ring.coords)[1:]) for p in points(LineString([a,b]),2)[:-1]]
            for p in samples:
                counts+=1
                ground=[v for v,mat in self.column(p) if mat!='water']
                if not ground: miss_dry+=1;continue
                ranges=[]
                for i in index.query(p.buffer(.0201), predicate='intersects'):
                    line,z0,z1,z2=walls[i]
                    f=line.project(p,normalized=True);a=z0+(z2-z0)*f; b=z1+(z2-z1)*f
                    ranges.append((min(a,b),max(a,b)))
                if not ranges:miss_wall+=1;continue
                # Report the visible lowest facade edge near the actual packed perimeter; below-grade
                # skirts are permitted, recorded separately rather than mislabeled impassable "wall cuts".
                low=min(v[0] for v in ranges); raw=low-max(ground)
                gaps.append(max(0.,raw));embeds.append(max(0.,-raw))
                if worst is None or raw>worst[0]:worst=(float(raw),[round(p.x,4),round(p.y,4)])
        return {'rendered_footprint_iou_against_source':round(footprint_iou,6),'rendered_footprint_boundary_hausdorff_m':round(geom.boundary.hausdorff_distance(rendered.boundary),6),'samples':counts,'no_matching_facade_within_2cm':miss_wall,'no_dry_face':miss_dry,
                'matched':len(gaps),'facade_above_ground_m':quantiles(gaps),'lower_wall_embedded_m':quantiles(embeds),
                'worst_positive_signed_gap_sample':worst, 'coarse_instance_base_m':sorted(self.bases[key])}

def read(root,name):
    return json.loads((root/'map/layers'/f'{name}.geojson').read_bytes())['features']

def run(pack,root,graph):
    m,b=load_pack(pack); data=Eager(m,b)
    proj=Transformer.from_crs('EPSG:4326','EPSG:32650',always_xy=True); ox,oy=m['origin_easting_northing']
    def local(f):
        def xy(x,y,z=None):
            e,n=proj.transform(x,y);return np.asarray(e)-ox,np.asarray(n)-oy
        return transform(xy,shape(f['geometry']))
    def byid(name):
        return {f['properties']['id']:f for f in read(root,name)}
    bodies={f['properties']['id']:local(f) for f in read(root,'waters')}
    def water_at(p):return {k:round(v.boundary.distance(p),6) for k,v in bodies.items() if v.covers(p)}
    point=local(byid('places')[GATE_ID]);data_sources={'gate_poi':{'xy_m':[point.x,point.y],'water_inset_m':water_at(point)}}
    if graph:
        g=json.loads(graph.read_bytes()); ng=g['targets'][GATE_ID]
        rec=[]
        for n in ng:
            xy=g['nodes'][n];p=local({'geometry':{'type':'Point','coordinates':xy[:2]}})
            rec.append({'node':n,'position':xy[:2],'grade_in_graph_m':xy[3],'xy_m':list(p.coords[0]),'poi_distance_m':round(p.distance(point),4),'water_inset_m':water_at(p),'packed_surface_hits':data.column(p)})
        data_sources['gate_graph_target_nodes']=rec
    facades={k:data.building(k,local(byid('buildings')[k])) for k in AXIS_BUILDINGS}
    rules=json.loads((root/'twin/landscape/ground.json').read_bytes())['ways']
    hist=Counter();diff=[]; buried=[]; largest=None; seen=set(); ncross=0
    for f in read(root,'ways'):
        props=f['properties'];rule=rules.get(props.get('kind'))
        if props.get('name')!='鼎新大道' or rule is None:continue
        line=local(f)
        for a,v in zip(line.coords,list(line.coords)[1:]):
            segment=LineString([a,v])
            if segment.length<0.01:continue
            dx,dy=(v[0]-a[0])/segment.length,(v[1]-a[1])/segment.length
            for row in points(segment,5):
                # De-duplicate adjacent/collocated geographic samples and opposite digitization.
                key=(round(row.x,4),round(row.y,4),round(abs(dx),3),round(abs(dy),3),props['kind'])
                if key in seen: continue
                seen.add(key);ncross+=1
                for r in [-.45,0.,.45]:
                    w=float(props.get('width_m') or rule.get('width_m',0.)); q=Point(row.x-dy*r*w,row.y+dx*r*w)
                    vals=data.column(q); paving=[z for z,mat in vals if mat in CANONICAL_ROADS]
                    grade=[z for z,mat in vals if mat in {'grass','earth','terrain'}]
                    hist['total']+=1; hist['no_surface']+=int(not vals); hist['no_recognized_paved_face']+=int(not paving)
                    if not (paving and grade):continue
                    delta=max(paving)-max(grade);diff.append(delta)
                    if delta<-.02:buried.append((round(delta,6),props['id'],[round(q.x,4),round(q.y,4)]))
                    if largest is None or delta>largest[0]:largest=(delta,props['id'],[round(q.x,4),round(q.y,4)])
    return {'format':'central-axis-mesh-probes/1','pack_sha256':digest(pack/'twin.pack'),'manifest_sha256':digest(pack/'manifest.json'),
        'counts':{'eager_packed_surface_faces':len(data.tris),'chunks':len(m['chunks'])},
        'wire_bytes':{'manifest':(pack/'manifest.json').stat().st_size,'pack':len(b),'eager':m['eager']['length'],'palette':m['palette']['length']},
        'anchors':data_sources,'facades':facades,'road':{'unique_named_transects':ncross,'width_rule':'authored width_m else class width_m (baseline 0.45*width edge inset each side)',
          **hist,'paved_minus_grass_m':quantiles(diff),'buried_over_2cm':len(buried),'worst_buried':min(buried,default=None),'largest_positive':largest,
          'limit':'A material shared by road/plaza is not proof of road ownership; use authored zone and role tests too. No underlying grass is expected when intentionally own-partitioned.'}}

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('pack',type=Path); ap.add_argument('--map',type=Path,default=Path(__file__).resolve().parents[3]);ap.add_argument('--graph',type=Path)
    a=ap.parse_args();print(json.dumps(run(a.pack,a.map,a.graph),ensure_ascii=False,indent=2,allow_nan=False))
