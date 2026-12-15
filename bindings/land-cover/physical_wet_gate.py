"""Native 29-water + two ambiguous wet + two dry control test on the authoritative support mesh.

Visible grass/pavement/water and inferred probes do not supply physical support.
If an explicit above-water deck lies at a fixture do not fudge the fixture:
inspect its source, elevation and separate registered support, and report it.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import shapely
from shapely import STRtree, union_all
from shapely.geometry import Point, shape

from regional_pack_gate import BAND,Body,ROOT,project_local,decode,load_layers,origin_of,partition,physical_refs
from bridge_support_gate import registered_bridge,inspect_overwater
from regional_walk_gate import fixtures,sha


def sites():
    bodies,_,_=physical_refs()
    wet=partition(bodies)
    pts=fixtures()
    for b in bodies:
        known=b.polygon.difference(wet.uncertain)
        circle=shapely.maximum_inscribed_circle(known,.02)
        if circle.is_empty or circle.length < .65:
            raise ValueError(f"{b.key}: cannot check a 0.35 m segment held within confirmed wet")
        x,y=circle.coords[0]
        pts[b.key]={"role":"known-wet","line":[[x,y],[x+.35,y]],"own_known_inradius_m":round(circle.length,4),
            "registered_local_height_m":b.level_m}
    return pts,wet


def check(driver,source,site,pack,visual_only):
    if len(source)!=40 or any(c not in "abcdef0123456789" for c in source):
        raise ValueError("give the full source revision actually used to rebuild the native driver")
    pts,wet=sites()
    ts,polys,mats,packsha,max_scale=decode(pack,physical=True)
    if not polys:
        raise ValueError("declared heightfield/walk data did not decode to any non-degenerate support faces")
    tree=STRtree(polys)
    def clipped_area(zone):
        return union_all([polys[i].intersection(zone) for i in tree.query(zone,predicate="intersects")]).area
    results={}
    for key,probe in pts.items():
        line=probe["line"]
        q=Point(*line[0]);hits=tree.query(q,predicate="intersects")
        run=subprocess.run([str(driver.resolve()),str(pack.resolve()),str(site.resolve()),"--line",json.dumps(line)],
                           text=True,capture_output=True,timeout=60,check=True)
        answer=json.loads(run.stdout)
        phase=answer["phase"] if isinstance(answer["phase"],str) else answer["phase"]["phase"]
        expect="arrived" if probe["role"]=="nearby-dry" else "no_standable_start"
        results[key]={"role":probe["role"],"start_xy_m":line[0],"flagged_faces_at_start":len(hits),"phase":phase,
                      "expected":expect,"pass":phase==expect and bool(len(hits))==(expect=="arrived")}
        if "travelled_xy_m" in answer:
            results[key]["travelled_xy_m"]=round(answer["travelled_xy_m"],6)
    # An above-water structure needs three pieces of independent evidence:
    # a mapped crossing, an actual deck above the named water and a positive
    # native stance on that deck. Never discard all projected wet support.
    bodies,_,original=physical_refs()
    spec=json.loads((ROOT/'twin/landscape/world-context.json').read_bytes()).get('bridge')
    bridge=None; deck_motion=None
    if spec:
        layers=load_layers(ROOT); origin=origin_of(layers)
        ways={f['properties']['id']:project_local(shape(f['geometry']),origin) for f in layers['ways']
              if f['properties']['id'] in (spec['way'],spec['approach_check_way'])}
        bridge=registered_bridge(ways[spec['way']],ways[spec['approach_check_way']],original[spec['water']],spec)
        bridge.update(water=spec['water'],way=spec['way'],thickness_m=spec['deck_thickness_m'],
                      local_wl_m=next(b.level_m for b in bodies if b.key==spec['water']))
        run=subprocess.run([str(driver.resolve()),str(pack.resolve()),str(site.resolve()),
            '--line',json.dumps(bridge['crossing_line'])],text=True,capture_output=True,timeout=60,check=True)
        move=json.loads(run.stdout)
        phase=move['phase'] if isinstance(move['phase'],str) else move['phase']['phase']
        deck_motion={'phase':phase,'registered_wet_span_m':round(bridge['crossing_m'],4),
                     'waypoints':len(bridge['crossing_line']),'travelled_xy_m':round(move.get('travelled_xy_m',0.),6),
                     'endpoint_xy_error_m':round(move.get('terminal_xy_error_m',0.),6),'pass':phase=='arrived'}
    # Exercise fail-closed once on a source-identical dry point with a site that
    # parses, not on a deliberately malformed JSON file.
    dry=next(o for o in pts.values() if o["role"]=="nearby-dry")
    run=subprocess.run([str(driver.resolve()),str(visual_only.resolve()),str(site.resolve()),"--line",json.dumps(dry["line"])],
                       text=True,capture_output=True,timeout=60)
    refused=(run.returncode!=0 and "heightfield-walk/1" in run.stderr and
             "ground_support" not in json.loads((visual_only/"manifest.json").read_bytes()))
    sure=wet.wet.difference(wet.uncertain)
    a,b=clipped_area(sure.buffer(-BAND)),clipped_area(wet.uncertain.buffer(-BAND))
    attributed=inspect_overwater(polys,ts,tree,sure.buffer(-BAND),bridge,{v.key:v.polygon for v in bodies},grid_step_m=max_scale)
    # Native points are far from the shores. Independently test the *whole*
    # unsimplified source polygons as well: a generalized eye-pleasing shore
    # is never evidence that a sliver of the actual water can support a foot.
    raw=partition([Body(b.key,original[b.key],b.level_m) for b in bodies])
    raw_known=raw.wet.difference(raw.uncertain).buffer(-BAND)
    raw_unknown=clipped_area(raw.uncertain.buffer(-BAND))
    raw_deck=inspect_overwater(polys,ts,tree,raw_known,bridge,original,grid_step_m=max_scale)
    return {"scope":"decoded eager flag 4 support only, plus actual native outdoor walk controller, all detail loaded",
            "pack_sha256":packsha,"driver_sha256":sha(driver),"driver_source_commit":source,
            "paired_artifacts_sha256":{name:sha(site/name) for name in ("entities.json","model.json","network.json")},
            "visual_only_negative_pack_sha256":sha(visual_only/"twin.pack"),"old_pack_refused_for_missing_physical_support":refused,
            "flagged_positive_area_triangles":len(polys),"max_m_per_encoded_unit":round(max_scale,8),"safe_inset_m":BAND,
            "flagged_face_area_inside_confirmed_wet_m2":round(a,7),"flagged_face_area_inside_unknown_wet_m2":round(b,7),
            "positive_control_definition":"two neighbouring real dry sites; NO dry brush, artificial road, or lowered grade supplied",
            "above_water_deck":attributed,"registered_deck_walk":deck_motion,
            "source_shapes":{"geometry":"original unsimplified author rings, including holes",
                "known_wet":raw_deck,"flagged_area_inside_unknown_wet_m2":round(raw_unknown,7)},
            "cases":results,"all_native_cases_pass":all(r["pass"] for r in results.values()),
            "all_pass":bool(all(r["pass"] for r in results.values()) and refused and max(b,raw_unknown)<.001 and attributed["pass"] and raw_deck["pass"] and (deck_motion is None or deck_motion["pass"]))}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("driver",type=Path);p.add_argument("paired_site",type=Path);p.add_argument("pack",type=Path)
    p.add_argument("--driver-commit",required=True);p.add_argument("--visual-only-control",type=Path,required=True)
    a=p.parse_args()
    report=check(a.driver,a.driver_commit,a.paired_site,a.pack,a.visual_only_control)
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    raise SystemExit(0 if report["all_pass"] else 1)
