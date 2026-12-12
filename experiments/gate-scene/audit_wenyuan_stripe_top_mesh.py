"""Offline unit-cell feasibility only: partition exact test-fixture tops by material."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path

from shapely import box, constrained_delaunay_triangles, union_all

from export_wenyuan_stripe_fixture import CAMPUS, EXPECTED, ROOT, read_pack
from inspect_routes import Scene
from src.map.authored import load_layers, origin_of, project_local
from src.map.road_markings import authored_crossings


def inputs(pack, fixture, cad):
    scene = Scene(pack)
    assert scene.sha == EXPECTED == cad["sha"]
    assert sha256(fixture.read_bytes()).hexdigest() == (
        "3a002afdd141d21cda9d4c2793f0529db371ee0f39100bf95001ea2222ba91c1"
    )
    files = read_pack(fixture)
    spec = json.loads(files[CAMPUS + "stripe-fixture.json"])
    assert spec["schema"] == "wenyuan-nodebox-fixture/1" and cad["setback"] == .32
    layers = load_layers(ROOT, names=("campuses", "places"))
    origin = origin_of(layers)
    crossing, = authored_crossings(ROOT, layers, lambda g: project_local(g, origin))
    # Reuse exactly the credited fixture coverage rather than inventing observed ends.
    # To reconstruct the original dry boundary, use the same obstacle rules as exporter.
    base = read_pack(pack)
    lm = json.loads(base[CAMPUS + "landmarks.json"])
    vegetation = json.loads(base[CAMPUS + "vegetation.json"])
    blocked = {(x,z) for x,_,z in lm["solid"] + lm.get("covered", [])}
    blocked |= {(x,z) for (x,_,z),_ in lm["shaped"]}
    blocked |= {(r["pos"][0],r["pos"][2]) for k in lm["subjects"] for r in k["parts"]}
    blocked |= {(r[0],r[2]) for r in vegetation["anchors"]}
    lo, so, hi, no = union_all(crossing.stripes).buffer(1.3).bounds
    dry = union_all([box(x,z,x+1,z+1)
                     for x in range(math.floor(lo)-1, math.ceil(hi)+1)
                     for z in range(math.floor(so)-1, math.ceil(no)+1)
                     if scene.cell(x,z)[1:] == ("asphalt", 0) and (x,z) not in blocked])
    paint = union_all(crossing.stripes).intersection(dry.buffer(-cad["setback"],join_style="mitre"))
    return scene, base, files, spec, crossing, paint


def measure(pack, fixture, cad):
    _, _, _, spec, crossing, paint = inputs(pack, fixture, cad)
    tops = defaultdict(int)
    covered = 0.
    nodes = 0
    support_boxes = 0
    for x,z,y,_,key in spec["columns"]:
        sides = spec["nodes"][key]["boxes"]
        nodes += 1
        support_boxes += len(sides)
        for left,_,back,right,_,front in sides:
            surface = box(x + left + .5, z + back + .5, x + right + .5, z + front + .5)
            a = surface.intersection(paint)
            b = surface.difference(paint)
            assert abs(a.area + b.area - surface.area) < 1e-9
            assert a.intersection(b).area < 1e-9
            for label, shape in (("shared_paint",a), ("existing_asphalt",b)):
                triangles = constrained_delaunay_triangles(shape)
                assert abs(triangles.area - shape.area) < 1e-9
                tops[label] += len(triangles.geoms)
            covered += a.area
    assert abs(covered - paint.area) < 1e-7
    return dict(top_triangles=tops, exact_shared_paint_m2=covered,
                authored_paint_fraction=covered/sum(g.area for g in crossing.stripes),
                cells=nodes, support_boxes_unchanged=support_boxes,
                provisional_triangles_including_all_unculled_box_faces_except_top=sum(tops.values())+10*support_boxes,
                scope="offline exact-area partition; no Luanti mesh or browser measurement")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "fixture", "cad"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.baseline,args.fixture,json.loads(args.cad.read_bytes())), indent=2))
