"""Independently probe the issued physical page against the calibrated source TIN.

No surface or height is ever taken from a visible material or a visual mesh.
Generate with --write; optionally check only the explicitly signed eager
physical section from a new pack via --pack. The tiny oracle is not a substitute
for continuous route sweeps or verification of road, step and entry overrides.
"""
import argparse,hashlib,json,math,struct,sys
from pathlib import Path
import numpy as np
from shapely import STRtree,get_parts,maximum_inscribed_circle,union_all
from shapely.geometry import Point,Polygon,box,shape
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT))
from twinview_compile.pack import load_pack,read_packed_section


def make(root):
    # Probe the requested author's source tree paired with the caller's
    # explicitly selected compiler revision, not a different local adapter.
    sys.path.insert(0,str(root.resolve()))
    from src.map.authored import load_layers,origin_of,project_local
    from src.twin.ground import mapped_terrain
    from twinview_compile.terrain_physics import terrain_support
    layers=load_layers(root);ori=origin_of(layers);local=lambda g:project_local(g,ori)
    campus=local(shape(layers['campuses'][0]['geometry']));area=campus.buffer(250)
    rule=json.loads((root/'twin/landscape/ground.json').read_bytes())
    t,near=mapped_terrain(root/'map',layers,local,area,water_styles=rule['lake_relief'])
    raw_water=[(f['properties']['id'],local(shape(f['geometry']))) for f in layers['waters']]
    dom,records,wet=terrain_support(t,area,near,authored_water=(p for _,p in raw_water))
    # This is an author-source coverage test, not a visual material or a
    # whole-body crossing test. Opaque bridge/deck overrides are checked by QA.
    narrowest_inset=.05
    def raw_wet_rows():
        for key,poly in raw_water:
            interior=poly.buffer(-narrowest_inset).intersection(dom)
            yield [key, round(interior.area,6), round(interior.difference(wet).area,9)]
    water_audit=list(raw_wet_rows())
    if any(failed for _,_,failed in water_audit):
        raise ValueError('physical wet exclusion omits positive original water evidence')
    solids=tuple(records); polys=[p for p,_ in solids];tree=STRtree(polys)
    # Canonical checksum of every input face's coordinates and heights (local
    # micrometres). No IDs, order, private frames or encoded draw material.
    rows=[]
    for p,(a,b,z,dx,dy) in solids:
        rings=[]
        for ring in [p.exterior,*p.interiors]:
            triples=sorted((round(x*1e6),round(y*1e6),round((z+(x-a)*dx+(y-b)*dy)*1e6)) for x,y in ring.coords[:-1])
            rings.append(b''.join(struct.pack('<qqq',*q) for q in triples))
        rows.append(hashlib.sha256(b''.join(hashlib.sha256(r).digest() for r in sorted(rings))).digest())
    source_sha=hashlib.sha256(b''.join(sorted(rows))).hexdigest()
    # Distinct source-owned surfaces may legitimately replace generic ground.
    # Keep them out of the positive/negative grade checks, not out of the TIN.
    obstructions=[]
    for k in ('buildings','context_buildings','surfaces','sports'):
        obstructions +=[local(shape(f['geometry'])) for f in layers[k]]
    for f in layers['ways']:
        k=f['properties'].get('kind'); conf=rule['ways'].get(k) or {}
        obstructions.append(local(shape(f['geometry'])).buffer(float(conf.get('width_m',3))/2+2.25,quad_segs=2))
    index=STRtree(obstructions)
    def ordinary(p):return not len(index.query(p.buffer(1.5),predicate='intersects')) and not wet.intersects(p.buffer(1.))
    def plane(p):
        values=[]
        for i in tree.query(p,predicate='intersects'):
            a,b,z,dx,dy=solids[i][1]; values.append(z+(p.x-a)*dx+(p.y-b)*dy)
        if not values or max(values)-min(values)>1.e-6:raise ValueError('ambiguous source grade')
        return float(values[0])
    selected=[]; seen=set()
    def append(p,role,label,expected=True):
        xy=tuple(round(v,3) for v in p.coords[0]);q=Point(xy)
        if xy in seen:return
        seen.add(xy)
        selected.append({'role':role,'source':label,'xy_m':list(xy),'has_ordinary_support':expected,
                         **({'z_m':round(plane(q),6)} if expected else {})})
    for f in json.loads((root/'map/layers/terrain.geojson').read_bytes())['features']:
        if f['properties']['kind']=='water-level':continue
        p=local(shape(f['geometry']))
        if campus.covers(p) and ordinary(p):append(p,'campus_grade',f['properties']['id'])
    # Interior points of DSM facets in every distance/LoD tier; include
    # remote mountains and valleys, not just the map's near render footprint.
    groups={}
    for (i,j),step in sorted(t.region.tiles.items()):
        p=Point((i+.397)*t.region.field.spec['tile_m'],(j+.731)*t.region.field.spec['tile_m'])
        if ordinary(p):groups.setdefault(step,[]).append(p)
    for step,pts in groups.items():
        for i in np.linspace(0,len(pts)-1,16,dtype=int): append(pts[i],f'regional_grade_{step}m',f'physical-tin-{step}')
    for f in layers['waters']:
        id=f['properties']['id'];loc=local(shape(f['geometry']))
        g=loc.intersection(t.region.water.by_level[t.water_m[id][1]])
        parts=[p for p in get_parts(g) if p.geom_type=='Polygon' and p.area>.5]
        if not parts:continue
        circle=maximum_inscribed_circle(max(parts,key=lambda p:p.area),tolerance=.05);p=Point(circle.coords[0])
        if not len(index.query(p.buffer(.5),predicate='intersects')) and circle.length>1: append(p,'known_wet',id,False)
    for k,part in enumerate(get_parts(t.region.water.uncertain)):
        line=maximum_inscribed_circle(part,tolerance=.025);p=Point(line.coords[0]);append(p,'unresolved_wet',f'overlap-{k}',False)
    # The rectangular author-grid envelope itself must not become a dry plane.
    outside=box(*dom.bounds).difference(dom);q=Point(maximum_inscribed_circle(outside,tolerance=10).coords[0]);append(q,'outside_domain','gap-in-source-envelope',False)
    assert any(r['role']=='campus_grade' for r in selected) and len([r for r in selected if r['role']=='unresolved_wet'])>=2
    return {'format':'axis-physical-source-probes/1','crs':'EPSG:32650','origin_easting_northing':ori,
            'local_zero_egm2008_m':t.origin_m,'input_heightfile_sha256':t.region.field.spec['sha256'],
            'author_terrain_facets':len(solids),'normalized_xyz_um_sha256':source_sha,
            'sparse_domain_m2':round(dom.area,4),'wet_mask_m2':round(wet.area,4),'unknown_wet_m2':round(t.region.water.uncertain.area,4),
            'original_water_coverage':{'body_count':len(raw_water),'inset_m':narrowest_inset,
                                  'columns':['water_id','original_inset_area_m2','source_unexcluded_m2'],
                                  'bodies':water_audit},
            'contract':'Ordinary grade only. No labelled road/entry/bridge override is inferred from appearance. A positive point must lie on exactly one physical grade; unsurveyed and wet ordinary ground must be absent. Per-point metric below uses absolute local Z metres, not absolute DSM elevation.',
            'probes':selected}


def compare(src,directory,limit=.025):
    m,pack=load_pack(directory)
    if m.get('ground_support',{}).get('format')!='heightfield-walk/1':
        raise ValueError('absent physical contract: visual eager geometry is not a substitute')
    if m['origin_easting_northing']!=src['origin_easting_northing'] or m['vertical_datum']['origin_m']!=src['local_zero_egm2008_m']: raise ValueError('datum mismatch')
    ms,vertices,indices,inst=read_packed_section(pack,m['eager']);tris=[]
    for x,y,z,qx,qy,qz,qw,ref,_,_,flags,_ in inst:
        if not flags&4:continue
        if (qx,qy,qz,qw)!=(0,0,0,32767):raise ValueError('unexpected rotated physical page')
        vi,n,start,count,scale,_,_=ms[ref-m['palette']['count']]
        pts=vertices['p'][vi:vi+n].astype(float)*scale+np.array([x,y,z]);tris.extend(pts[indices[start:start+count].reshape(-1,3)])
    if not tris:raise ValueError('signed page has no physical faces')
    tree=STRtree([Polygon(tri[:,:2]) for tri in tris]);fail=[];errors=[];types={}
    for row in src['probes']:
        p=Point(row['xy_m']); zs=[]
        for i in tree.query(p,predicate='intersects'):
            aa,bb,cc=tris[i]; mat=np.column_stack((bb[:2]-aa[:2],cc[:2]-aa[:2]))
            if abs(np.linalg.det(mat))<1.e-9:continue
            u,v=np.linalg.solve(mat,np.asarray(p.coords[0])-aa[:2]);zs.append(float(aa[2]+u*(bb[2]-aa[2])+v*(cc[2]-aa[2])))
        types[row['role']]=types.get(row['role'],0)+1
        if row['has_ordinary_support'] and zs:
            error=max(abs(z-row['z_m']) for z in zs);errors+= [error]
            if error<=limit:continue
        elif not row['has_ordinary_support'] and not zs:continue
        fail.append({'role':row['role'],'source':row['source'],'xy_m':row['xy_m'],'expected':row.get('z_m'),
                     'physical_page_heights_m':[round(z,5) for z in zs]})
    return {'source_sha256':src['normalized_xyz_um_sha256'],'pack_sha256':hashlib.sha256(pack).hexdigest(),
            'signed_pages_triangles':len(tris),'probes_by_role':types,'limit_m':limit,'max_abs_m':max(errors,default=None),'failures':fail}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--write',type=Path)
    p.add_argument('--read',type=Path);p.add_argument('--pack',type=Path);a=p.parse_args()
    src=json.loads(a.read.read_bytes()) if a.read else make(a.root)
    if a.write:a.write.write_text(json.dumps(src,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    if a.pack:
        report=compare(src,a.pack);print(json.dumps(report,ensure_ascii=False,indent=2));sys.exit(bool(report['failures']))
    else:print(json.dumps({k:v for k,v in src.items() if k!='probes'},indent=2))
