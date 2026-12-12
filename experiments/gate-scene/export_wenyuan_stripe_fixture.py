"""Export a local-only exact-pack Luanti nodebox/paint fixture, not a release producer."""
import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import sys
import tarfile

import numpy as np
from PIL import Image, ImageColor
from shapely import box, contains_xy, union_all
from shapely.geometry import LineString
import zstandard

from src.map.authored import load_layers, origin_of, project_local
from src.map.road_markings import PAINT, authored_crossings
from src.world.build import archive_bytes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/campus-life"))
from inspect_routes import Scene

CAMPUS = "luanti/games/njupt/mods/campus/"
STAMP = "luanti/worlds/njupt/WENYUAN-STRIPE-FIXTURE.txt"
EXPECTED = "303c93f8e43435333cc1fba1c79bf713fb11f077e15bca7948c897f3bcb3a4b6"
R = 64


def paint_rgba(outline, x, z, rgb, res=R):
    """The texture U axis follows +X and image rows follow -Z on a normal flat top."""
    domain = np.arange(res, dtype=float)
    count = np.zeros((res, res), dtype=np.uint8)
    for dh in (.125, .375, .625, .875):
        for dw in (.125, .375, .625, .875):
            count += contains_xy(outline, x + (domain[None, :] + dw) / res,
                                 z + 1 - (domain[:, None] + dh) / res)
    alpha = np.rint(count.astype(float) * 255 / 16).astype(np.uint8)
    if not alpha.any():
        return None
    pix = Image.new("RGBA", alpha.shape[::-1], (*rgb, 0))
    pix.putalpha(Image.fromarray(alpha))
    stream = BytesIO()
    pix.save(stream, format="PNG", optimize=True)
    return stream.getvalue()


def tick_height_parts(parts, q, y_host, datum, old_top, fixtures):
    """Every edited rectangle uses the existing solid asphalt bottom; zero holes/overlaps."""
    g = np.full((8, 8), np.nan)
    boxes = []
    for a,b,c,d,t in parts:
        assert all(type(i) is int for i in (a,b,c,d,t)) and 0 <= a < c <= 8 and 0 <= b < d <= 8
        top = datum + t / 64
        assert y_host - .5 < top <= y_host + .5 and abs(top - old_top) <= .125, (q, top, old_top)
        assert np.isnan(g[a:c, b:d]).all(), q
        g[a:c, b:d] = top
        boxes.append([a/8-.5, -.5, b/8-.5, c/8-.5, top-y_host, d/8-.5])
    assert np.isfinite(g).all(), q
    fixtures[q] = g
    return boxes


def read_pack(pack):
    with pack.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as d:
        with tarfile.open(fileobj=d, mode="r|") as tf:
            return {m.name: tf.extractfile(m).read() for m in tf if m.isfile()}


def emit(pack, cad, out):
    scene = Scene(pack)
    assert scene.sha == EXPECTED == cad["sha"]
    assert cad["schema"] == "diagnostic-wenyuan-cad/1" and cad["setback"] == .32
    assert (cad["horizontal_ticks_per_m"], cad["vertical_ticks_per_m"]) == (8,64)
    parts = {(x,z): entries for x,z,entries in cad["columns"]}
    assert 0 < len(parts) == len(cad["columns"]) <= 150
    files = read_pack(pack)
    materials = json.loads(files[CAMPUS+"materials.json"])
    asph = materials["materials"][materials["ground"]["asphalt"]]["texture"]
    vocab = json.loads((ROOT/"twin/vocabulary/materials.json").read_bytes())
    rgb = ImageColor.getrgb(vocab[PAINT]["base_color"])
    ground = json.loads(files[CAMPUS+"finished.json"])
    before_hosts = {(x,z):y for x,z,y,_ in ground["columns"]}
    landmarks = json.loads(files[CAMPUS+"landmarks.json"])
    blocked = {(x,z) for x,y,z in landmarks["solid"]+landmarks.get("covered",[])}
    blocked |= {(x,z) for (x,y,z),_ in landmarks["shaped"]}
    blocked |= {(r["pos"][0],r["pos"][2]) for k in landmarks["subjects"] for r in k["parts"]}
    track = json.loads(files["luanti/games/njupt/mods/campus_life/tracks.json"])
    ribbons = union_all([LineString([(x+.5,z+.5) for x,z in t["xz"]]).buffer(.45) for t in track["tracks"]])
    vegetation = json.loads(files[CAMPUS+"vegetation.json"])
    blocked |= {(r[0],r[2]) for r in vegetation["anchors"]}

    def asphalt(q):
        _,surface,owner = scene.cell(*q)
        return surface == "asphalt" and not owner and q not in blocked

    l = load_layers(ROOT, names=("campuses","places"))
    o = origin_of(l)
    crossing, = authored_crossings(ROOT, l, lambda g: project_local(g,o))
    assert not crossing.publish_paint
    scope = union_all(crossing.stripes).buffer(1.3)
    lo,so,hi,no = scope.bounds
    dry = union_all([box(x,z,x+1,z+1) for x in range(math.floor(lo)-1,math.ceil(hi)+1)
                     for z in range(math.floor(so)-1,math.ceil(no)+1) if asphalt((x,z))])
    stripes = [p.intersection(dry.buffer(-cad["setback"],join_style="mitre")) for p in crossing.stripes]
    assert all(p.geom_type == "Polygon" and p.area > 1 for p in stripes)
    marked = defaultdict(list)
    for i,bar in enumerate(stripes):
        xmin,zmin,xmax,zmax = bar.bounds
        for x in range(math.floor(xmin),math.ceil(xmax)):
            for z in range(math.floor(zmin),math.ceil(zmax)):
                if (piece := bar.intersection(box(x,z,x+1,z+1))).area > 1e-9:
                    marked[x,z].append((i,piece))
    shapes, columns, tiles = {}, [], {}
    fixtures = {}
    top_heights = defaultdict(set)
    for q in sorted(parts.keys() | marked.keys()):
        x,z = q
        assert asphalt(q), q
        old_top,_,_ = scene.cell(x,z)
        y = before_hosts.get(q, math.ceil(old_top-.5))
        if q in parts:
            assert scope.intersection(box(x,z,x+1,z+1)).area > 0, q
            boxes = tick_height_parts(parts[q],q,y,cad["datum_y_m"],old_top,fixtures)
            for a,b in zip(*np.nonzero(fixtures[q]!=old_top),strict=True):
                assert contains_xy(scope,x+(a+.5)/8,z+(b+.5)/8)
                assert not ribbons.intersects(box(x+a/8,z+b/8,x+(a+1)/8,z+(b+1)/8))
        else:
            assert y-.5 < old_top <= y+.5
            boxes = [[-.5,-.5,-.5,.5,old_top-y,.5]]
        pigment = None
        if q in marked:
            joined = union_all([p for _,p in marked[q]])
            data = paint_rgba(joined,x,z,rgb)
            if data:
                pigment = "campus_stripe_fixture_" + sha256(data).hexdigest()[:20] + ".png"
                tiles[pigment] = data
            for i,sub in marked[q]:
                for a in range(8):
                    for b in range(8):
                        if sub.intersection(box(x+a/8,z+b/8,x+(a+1)/8,z+(b+1)/8)).area>1e-9:
                            top_heights[i].add(fixtures[q][a,b] if q in fixtures else old_top)
        model = {"asphalt":asph,"paint":pigment,"boxes":boxes}
        key = sha256(json.dumps(model,sort_keys=True).encode("ascii")).hexdigest()[:20]
        shapes[key] = model
        columns.append([x,z,y,max(b[4] for b in boxes)+y,key])
    assert len(top_heights) == len(stripes) and all(len(tops)==1 for tops in top_heights.values())
    assert len(tiles) < 410 and len(shapes) < 520 and len(columns) < 530

    new = dict(files)
    old_hook = "    return function(x,z)\n        local line=tops[z];if line then return line[x] end"
    hook = """    local prototype = dofile(path .. "/stripe-fixture.lua")(path)
    return function(x,z)
        local changed = prototype(x,z)
        if changed then return changed end
        local line=tops[z];if line then return line[x] end"""
    before = new[CAMPUS+"finished.lua"].decode("ascii")
    assert before.count(old_hook) == 1
    new[CAMPUS+"finished.lua"] = before.replace(old_hook,hook).encode("ascii")
    new[CAMPUS+"stripe-fixture.lua"] = Path(__file__).with_name("wenyuan_stripe_fixture.lua").read_bytes()
    spec = {"schema":"wenyuan-nodebox-fixture/1","columns":columns,"nodes":shapes}
    new[CAMPUS+"stripe-fixture.json"] = json.dumps(spec,separators=(",",":")).encode("ascii")
    new.update({CAMPUS+"textures/"+k:v for k,v in tiles.items()})
    new[STAMP]=b"DIAGNOSTIC ONLY: Wenyuan solid stripe support; never use this as world.pack for a release.\n"
    assert {k for k in files if files[k]!=new[k]} == {CAMPUS+"finished.lua"}
    out.mkdir(parents=True,exist_ok=True)
    fixture = archive_bytes(new)
    (out/"fixture.pack").write_bytes(fixture)
    receipt = {"base_sha256":scene.sha,"fixture_sha256":sha256(fixture).hexdigest(),"fixture_only":True,
               "raw_added_asset_bytes":sum(len(v) for k,v in new.items() if k not in files),
               "packed_delta_bytes":len(fixture)-pack.stat().st_size,
               "microcolumns":len(parts),"painted_columns":sum(bool(shapes[t[4]]["paint"]) for t in columns),
               "actual_columns":len(columns),"box_vertices":sum(8*len(shapes[t[4]]["boxes"]) for t in columns),
               "max_face_triangles":sum(12*len(shapes[t[4]]["boxes"]) for t in columns),
               "registered_nodes":len(shapes),"new_masks":len(tiles),"masks_bytes":sum(map(len,tiles.values())),
               "plan_area_fraction":sum(p.area for p in stripes)/sum(p.area for p in crossing.stripes),
               "supported_bars":len(top_heights)}
    (out/"export.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("pack","cad","out"):
        p.add_argument(arg,type=Path)
    args = p.parse_args()
    emit(args.pack,json.loads(args.cad.read_bytes()),args.out)
