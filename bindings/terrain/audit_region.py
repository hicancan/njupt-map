"""Recompute operative elevations, seams, far bounds and source fidelity (not a survey).

Usage from njupt-map: python bindings/terrain/audit_region.py <raw_dem_dir>
For independent decoded-pack checks use the axis-qa/hills probe, not this author-side sampler.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from shapely import get_parts, union_all
from shapely.geometry import LineString,Point,box,shape

HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from src.map.authored import project_local, load_layers, origin_of, M_TO_WGS, WGS_TO_M
from src.twin.ground import mapped_terrain
from twinview_compile.ground import prepare_terrain
from twinview_compile.regional_terrain import Field


def summary(v):
    a=np.asarray(v,dtype=float)
    return {} if not len(a) else {'n':len(a),'rms_m':round(float(np.sqrt(np.mean(a*a))),6),
         'p95_abs_m':round(float(np.percentile(abs(a),95)),6),'max_abs_m':round(float(np.max(abs(a))),6)}


def audit(root,cache):
    layers=load_layers(root);org=origin_of(layers);local=lambda g:project_local(g,org)
    campus=local(shape(layers['campuses'][0]['geometry']));area=campus.buffer(250.)
    old,_=prepare_terrain(root/'map/layers/terrain.geojson',layers,local,area,
                          grade=json.loads((root/'map/terrain-grade.json').read_bytes()))
    test,_=mapped_terrain(root/'map',layers,local,area)
    reg=test.region;grid=reg.field
    xyxy=grid.bounds;w,s,e,n=xyxy
    heights={k:[] for k in ('buildings','campus_way','outside_way')};maximum={}
    for key in ('buildings','ways'):
        for f in layers[key]:
            g=local(shape(f['geometry'])); line=g.boundary if key=='buildings' else g
            for at in np.linspace(0.,line.length,max(2,math.ceil(line.length/5.)+1)):
                p=line.interpolate(at);x,y=p.coords[0]
                k='buildings' if key=='buildings' else ('campus_way' if campus.covers(p) else 'outside_way')
                dz=abs(test.ground(x,y)-old.ground(x,y));heights[k].append(dz)
                if dz>maximum.get(k,{'m':-1})['m']:maximum[k]={'m':round(dz,6),'id':f['properties']['id'],'xy_m':[round(x,3),round(y,3)]}
    seams=[]
    for p in get_parts(reg.protected):
        for ring in (p.exterior,*p.interiors):
            for d in np.linspace(0.,ring.length,max(2,math.ceil(ring.length/5.)+1)):
                x,y=ring.interpolate(d).coords[0];seams.append(old.ground(x,y)-test.ground(x,y))
    # Native-grid column/row phase is independent of the UTM tessellation.
    bounds=[M_TO_WGS(x+org[0],y+org[1]) for x in (w,e) for y in (s,n)]
    lo0,la0=np.asarray(bounds).min(axis=0);lo1,la1=np.asarray(bounds).max(axis=0)
    errors={'before':[],'after':[],'grid':[]};details={};worst={}
    for source in grid.spec['source']['tiles']:
        p=cache/source['file']
        with p.open('rb') as fin:
            if hashlib.file_digest(fin,'sha256').hexdigest()!=source['sha256']: raise ValueError('source mismatch')
        with Image.open(p) as im:
            dx,dy,_=im.tag_v2[33550];_,_,_,lo,la,_=im.tag_v2[33922]
            ii=np.arange(max(0,math.floor((lo0-lo)/dx)-2),min(im.width,math.ceil((lo1-lo)/dx)+3),5)
            jj=np.arange(max(0,math.floor((la-la1)/dy)-2),min(im.height,math.ceil((la-la0)/dy)+3),5)
            if not len(ii) or not len(jj):continue
            a,b,c,d=int(ii[0]),int(jj[0]),int(ii[-1]+1),int(jj[-1]+1)
            crop=np.asarray(im.crop((a,b,c,d)));i,j=np.meshgrid(ii,jj)
            x,y=WGS_TO_M(lo+i*dx,la-j*dy);z=crop[j-b,i-a]
            for x,y,z in zip((x-org[0]).ravel(),(y-org[1]).ravel(),z.ravel(),strict=True):
                if not test.domain.covers(Point(x,y)) or reg.core.covers(Point(x,y)):continue
                pos=(x,y); before=old.ground(*pos)+old.origin_m-float(z)
                after=test.ground(*pos)+test.origin_m-float(z);baseline=grid.height(*pos)+test.origin_m-float(z)
                for k,v in [('before',before),('after',after),('grid',baseline)]:errors[k].append(v)
                stride=reg.tiles[math.floor(x/grid.spec['tile_m']),math.floor(y/grid.spec['tile_m'])]
                details.setdefault(stride,[]).append(after)
                if abs(after)>worst.get('absolute_error_m',-1):
                    worst={'absolute_error_m':round(abs(after),6),'xy_m':[round(x,3),round(y,3)],
                           'native_egm2008_m':round(float(z),4),'triangle_egm2008_m':round(after+float(z),4)}
    return {'scope':'source agreement, not an independent ground survey or end-user performance benchmark',
            'visibility':grid.spec['visibility'],'actual_projected_bounds_m':list(xyxy),'protected_grade_m2':reg.protected.area,
            'local_z_zero_egm2008_m':test.origin_m,'school_anchor_difference':{
            k:{**summary(v),'worst':maximum[k]} for k,v in heights.items()},'calibrated_seam_difference':summary(seams),
            'registered_water_levels':{'n':len(test.water_m),'max_abs_delta_m':max(abs(test.water_m[k][1]-v[1]) for k,v in old.water_m.items())},
            'new_visible_domain_minus_outer_working_core_native_samples':{k:summary(v) for k,v in errors.items()},
            'native_samples_by_spatial_lod_m':{k:summary(v) for k,v in sorted(details.items())},'worst_native_sample':worst}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('raw_dem_dir',type=Path);p.add_argument('--root',type=Path,default=ROOT)
    a=p.parse_args();print(json.dumps(audit(a.root,a.raw_dem_dir),ensure_ascii=False,indent=2))
