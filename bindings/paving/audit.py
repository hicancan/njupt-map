"""Audit author geometry against the installed compiler, never field-survey precision."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from shapely import union_all
from shapely.geometry import shape

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from twinview_compile.forecourt import layout
from twinview_compile.landmarks import surface_details
from twinview_compile.paving import build_paving


def audit():
    layers=load_layers(ROOT)
    origin=origin_of(layers)
    local=lambda g:project_local(g,origin)
    landscape=ROOT/'twin/landscape'
    rules=json.loads((landscape/'ground.json').read_bytes())
    entries=json.loads((landscape/'forecourts.json').read_bytes())
    policy=rules['paving_partition']
    area=local(shape(layers['campuses'][0]['geometry'])).buffer(250)
    # These two legacy calls describe the physically separate display laminates.
    old_g=surface_details(layers,local,rules['landmark_detail'],area)
    old_f,_=layout(layers,local,entries,rules)
    old=[p for m,p,z in old_g+old_f if m==policy['field_material']]
    old_cover=union_all(old)
    bounds=old_cover.envelope.buffer(25)
    drives=[]; paths=[]
    for f in layers['ways']:
        kind=f['properties']['kind']
        r=rules['ways'].get(kind)
        if not r:
            continue
        g=local(shape(f['geometry']))
        if g.distance(bounds)>r['width_m']/2:
            continue
        buffered=g.buffer(r['width_m']/2,cap_style='flat',join_style='mitre')
        if r['material'] in policy['carriageway_materials']:
            drives.append(buffered)
        elif r['material']==policy['field_material']:
            paths.append(buffered)
    road=union_all(drives)
    walk=union_all(paths)
    result=build_paving(layers,local,rules,area,entries,carriageway=road)
    fractions={}
    for m,p,z in result.faces:
        assert z==0.0
        fractions[m]=fractions.get(m,0.)+p.area
    overlaps={}
    for k in policy['reserve_layers']:
        shapes=[g for f in layers[k] if (g:=local(shape(f['geometry']))).intersects(bounds)]
        overlaps[k]=result.footprint.intersection(union_all(shapes)).area
    overlaps['carriageway']=result.footprint.intersection(road).area
    inlays=union_all([g for m,g,z in old_g+old_f if m==policy['inlay_material']
                      and z in (.21,.19,.15)])
    double=max(0.,sum(fractions.values())-result.footprint.area)
    gap=result.footprint.symmetric_difference(union_all([g for _,g,_ in result.faces])).area
    assert max([gap, double, *overlaps.values()]) < 1.e-6
    assert len(entries)>0 and len(result.contributions)>=len(entries)+2
    assert max(result.contributions.values())>1000
    # The meshes are not a survey. Only compare common independently authored
    # map traces; compare renderer quantization and measured frames separately.
    return {
        'space':'EPSG:32650 local metres', 'local_origin_m':origin,
        'reference':'Existing mapped entrance + ring/edge ways, reserve polygons and per-class road widths; not surveyed paving',
        'baseline':{'sum_zone_areas_m2':sum(x.area for x in old),'zone_union_m2':old_cover.area,
                    'double_owned_base_m2':sum(x.area for x in old)-old_cover.area,
                    'inlays_over_field_m2':inlays.intersection(old_cover).area,
                    'over_drive_m2':old_cover.intersection(road).area,
                    'over_default_walkways_m2':old_cover.intersection(walk).area,
                    'field_render_lifts_m':sorted({z for m,g,z in old_g+old_f if m==policy['field_material']})},
        'candidate_default_class_widths':{'owner_area_m2':result.contributions,'material_area_m2':fractions,
                    'footprint_m2':result.footprint.area,'field_inlay_overlap_m2':double,
                    'hole_or_spill_m2':gap,'reserve_overlap_m2':overlaps,'field_inlay_lift_m':0.,
                    'default_walkways_to_clip_m2':result.footprint.intersection(walk).area},
    }


if __name__=='__main__':
    print(json.dumps(audit(),ensure_ascii=False,indent=2))
