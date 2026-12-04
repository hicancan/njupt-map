"""Compare OSM target *faces* with triangles transmitted to the runtime and raw DSM.
OSM footprints describe a named mapped feature, not a geological divide; bilinear
DSM source agreement is not a survey. Water in the park is reported separately.
"""
import argparse,hashlib,json,math
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image
from pyproj import Transformer
from shapely import STRtree,union_all
from shapely.geometry import LineString,Point,Polygon,box
from shapely.ops import polygonize_full
from scene_probe import Eager,load_pack,quantiles,triangle_height

def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def polys(root,origin):
    proj=Transformer.from_crs(4326,32650,always_xy=True).transform
    def point(o):
        a,b=proj(o['lon'],o['lat']);return a-origin[0],b-origin[1]
    out={}
    for name,kind,ident,layer in [('west_dingshan','relation',3694559,'osm_relation_3694559.json'),('east_yangshan_park','way',1390010005,'osm_map_20260930.json'),('campus_dingshan','way',224938414,'osm_map_20260930.json')]:
        src=root/'observations/spatial'/layer; es=read(src)['elements']; idx={(r['type'],r['id']):r for r in es}
        get=lambda k,i:idx[k,i]
        line=lambda w:LineString(point(get('node',i)) for i in w['nodes'])
        feature=get(kind,ident)
        if kind=='way':
            ln=line(feature);assert ln.is_ring
            p=Polygon(ln)
        else:
            assert {m['role'] for m in feature['members']}=={'outer'}
            rings,cuts,dangles,invalid=polygonize_full([line(get(m['type'],m['ref'])) for m in feature['members']]);assert cuts.is_empty and dangles.is_empty and invalid.is_empty
            p=union_all(rings.geoms)
        assert p.is_valid and not p.is_empty
        out[name]=(p,{'osm':f'{kind}/{ident}','version':feature['version'],'snapshot_sha256':sha(src),'name':feature['tags']['name']})
    return out

def main(args):
    m,b=load_pack(args.pack); e=Eager(m,b); origin=m['origin_easting_northing']; targets=polys(args.map,origin)
    inverse=Transformer.from_crs(32650,4326,always_xy=True).transform
    im=Image.open(args.dsm);im.load();tie=im.tag_v2[33922];step=im.tag_v2[33550];image=np.array(im); no_data=im.tag_v2.get(42113)
    # This tile explicitly declares PixelIsPoint, so its tiepoint is a sample centre.
    keys=im.tag_v2[34735];assert any(keys[i:i+4]==(1025,0,1,2) for i in range(4,len(keys),4))
    def sample(x,y):
        lo,la=inverse(x+origin[0],y+origin[1]); px=(lo-tie[3])/step[0];py=(tie[4]-la)/step[1]
        a,c=math.floor(px),math.floor(py);fx,fy=px-a,py-c;zs=image[c:c+2,a:a+2];assert zs.shape==(2,2) and np.isfinite(zs).all() and (no_data is None or not np.any(zs==float(no_data)))
        return float((1-fy)*((1-fx)*zs[0,0]+fx*zs[0,1])+fy*((1-fx)*zs[1,0]+fx*zs[1,1]))
    rows={}
    for name,(target,meta) in targets.items():
        group={'land':[],'water':[],'other':[]};sides=[]; heights=[]; errors=[]; n=0
        for i in e.index.query(target,predicate='intersects'):
            t=e.tris[i]; f=Polygon(t[:,:2]); cut=f.intersection(target)
            if cut.area<1e-7:continue
            k='land' if e.mats[i] in ('grass','earth','terrain') else ('water' if e.mats[i]=='water' else 'other')
            group[k].append(cut)
            if k=='land':sides.append(float(np.max(np.linalg.norm(t[:,:2]-np.roll(t[:,:2],1,axis=0),axis=1))))
        unions={k:union_all(g) for k,g in group.items()};allf=union_all(list(unions.values()))
        l,b,r,t=target.bounds
        for x in range(math.ceil(l/30)*30,math.ceil(r/30)*30,30):
            for y in range(math.ceil(b/30)*30,math.ceil(t/30)*30,30):
                p=Point(x,y)
                if not target.covers(p):continue
                n+=1; land=[z for z,mat in e.column(p) if mat in ('grass','earth','terrain')]
                if land:
                    packed=max(land)+m['vertical_datum']['origin_m'];native=sample(x,y)
                    heights.append(packed); errors.append(packed-native)
        rows[name]={**meta,'area_m2':target.area,'bounds_xy_m':target.bounds,'triangle_area_coverage':{k:v.area/target.area for k,v in unions.items()},'land_or_water_coverage':union_all([unions['land'],unions['water']]).area/target.area,'any_surface_coverage':allf.area/target.area,'missing_land_or_water_m2':target.difference(union_all([unions['land'],unions['water']])).area,'sample_grid_m':30,'in_footprint_samples':n,'dry_samples':len(heights),'packed_dry_egm2008_m':quantiles(heights),'signed_error_against_raw_dsm_m':quantiles(errors),'rmse_against_raw_dsm_m':round(float(np.sqrt(np.mean(np.square(errors)))),5) if errors else None,'terrain_faces_touching':len(sides),'max_side_of_touching_land_faces_m':quantiles(sides)}
    return {'format':'axis-packed-hills/1','pack_sha256':sha(args.pack/'twin.pack'),'raw_dsm_sha256':sha(args.dsm),'source_attribution':'© OpenStreetMap contributors (ODbL), Copernicus WorldDEM-30 credit per map source', 'hills':rows}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('pack',type=Path);p.add_argument('dsm',type=Path);p.add_argument('--map',type=Path,default=Path(__file__).resolve().parents[3]);print(json.dumps(main(p.parse_args()),ensure_ascii=False,indent=2))
