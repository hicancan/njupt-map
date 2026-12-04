"""Check the shared witnessed south opening against named source solids and physical pack.

The reference is a project artefact, not a physical survey and not proof of any
other portal. Ground must come from the physical channel, not highest material.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from pyproj import Transformer
from shapely import Point, Polygon, STRtree, union_all
from shapely.geometry import shape, mapping
from shapely.ops import transform
from twinview_compile.pack import load_pack


def lookup(base):
    sys.path.insert(0, str(base/'bindings/terrain/axis-qa'))
    from scene_probe import Eager
    return Eager


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(evidence, author, physical_pack, qa_map):
    reference=json.loads(evidence.read_bytes())
    m, blob=load_pack(physical_pack)
    xy0=m['origin_easting_northing']
    assert xy0 == reference['computed']['campus_utm50_origin_xy_m'], 'shared/candidate horizontal datums differ'
    proj=Transformer.from_crs(4326,32650,always_xy=True)
    def local(x,y,z=None):
        e,n=proj.transform(x,y)
        from numpy import asarray
        return asarray(e)-xy0[0],asarray(n)-xy0[1]

    features=json.loads((author/'map/layers/building_forms.geojson').read_bytes())['features']
    solids={f['properties']['id']:f for f in features}
    roof_id=reference['basis']['roof']; column_id=reference['basis']['supports']
    roof=transform(local,shape(solids[roof_id]['geometry']))
    shafts=transform(local,shape(solids[column_id]['geometry']))
    aperture=transform(local,Polygon(*reference['opening']['coordinates']))
    assert len(shafts.geoms)==8 and aperture.intersection(shafts).area == 0.
    assert abs(aperture.area-reference['computed']['polygon_area_m2'])<1e-6
    delta=aperture.difference(roof).area  # report separately, not a wet/support hole
    forms={k:{'expected_sha256':v,'actual_sha256':sha(author/k),'matches':sha(author/k)==v}
           for k,v in reference['basis']['file_sha256'].items()}
    assert forms['map/layers/building_forms.geojson']['matches'], 'model forms must not be moved to make the route pass'

    packed=lookup(qa_map)(m,blob,'physical')
    cells=[Polygon(p[:,:2]) for p in packed.tris]
    hit=[cells[i].intersection(aperture) for i in STRtree(cells).query(aperture,predicate='intersects')]
    cover=union_all(hit)
    double_coverage_m2=max(0.,sum(f.area for f in hit)-cover.area)
    empty_area=aperture.difference(cover).area
    terrain_boundary={}
    claims=[]
    for side in ('south','north'):
        mouth=reference['opening'][side]
        heights={}
        for name, witness in mouth.items():
            if not isinstance(witness,dict) or 'lng_lat' not in witness:
                continue
            marker=Point(*local(*witness['lng_lat']))
            h=sorted({round(v,6) for v,_ in packed.column(marker)})
            heights[name]={'sample':list(marker.coords[0]),'ground_from_pack_m':h,
                           'ground_from_shared_witness_m':witness['local_grade_z_m'],
                           'different_from_witness_m':[z-witness['local_grade_z_m'] for z in h],
                           'distance_to_named_shaft_m':marker.distance(shafts)}
        a,b=mouth['ground_local_min_max_m']
        claims.append({'id':reference['opening']['id']+':'+side,
                       'mouth':[list(local(lng,lat)) for lng,lat in mouth['span_lng_lat']],
                       'polygon':mapping(aperture),
                       'forward':mouth['inward_enu_xy'],
                       'head_z_m':reference['terrain']['soffit_local_z_m'],
                       # Limit tied to the named model's expected grade and less
                       # than four 1/128m support increments, not to its surfaces.
                       'foot_z_bounds_m':[a-.025,b+.025]})
        terrain_boundary[side]=heights
    evidence_json={'evidence_sha256':sha(evidence),
            'effective_opening_area_m2':aperture.area,
            'true_source_shaft_count':len(shafts.geoms),'opening_to_shafts_m':aperture.distance(shafts),
            'slight_shared_mouth_extension_beyond_roof_m2':delta,
            'source_lock':forms,
            'actual_support':{'intersecting_nonduplicate_area_m2':cover.area,
                              'uncovered_area_m2':empty_area,
                              'overlapping_area_m2':double_coverage_m2,
                              'boundary_witnesses':terrain_boundary},
            'phase_limit':'Aperture model/height fit only. Walk and true coupled replay separate.'}
    return evidence_json, {'openings':claims}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('evidence','author','physical-pack','qa-map','adapted'):
        p.add_argument('--'+name, type=Path,required=True)
    a=p.parse_args()
    result, ledger=check(a.evidence,a.author,a.physical_pack,a.qa_map)
    a.adapted.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
