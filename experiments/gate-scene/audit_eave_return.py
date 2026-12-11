"""Compare a gate fascia refinement with the exact west-spawn v1.0.9 archive."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from shapely.geometry import Polygon

from audit_basin import CAMPUS, unpack
from audit_soffit import packed_bearing


PORTAL = "colonnade/仙林/圆楼/0"
SOFFIT = "soffit/仙林/南门/高门廊"
BASE = "4d71e1a59f32cc03199d87c19ac5642a75ea6dc0f426a0cb958254fad7099ae2"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_name(part):
    return CAMPUS + "models/" + part["model"] + ".obj"


def faces(files, subject):
    """Canonical world-space triangles; model-local anchor changes are not edits."""
    out = Counter()
    for part in subject["parts"]:
        e0, y0, n0 = part["pos"]
        vertices, uv = [], []
        for row in files[model_name(part)].decode("ascii").splitlines():
            tag, *values = row.split()
            if tag == "v":
                x, y, z = map(float, values)
                vertices.append(tuple(round(k,4) for k in (e0-x, y0+y, n0+z)))
            elif tag == "vt":
                uv.append(tuple(map(float, values)))
            elif tag == "f":
                picked = [tuple(map(int,v.split("/"))) for v in values]
                out[tuple(sorted((vertices[v-1], uv[t-1]) for v,t in picked))] += 1
    return out


def audit(before, after):
    assert digest(before) == BASE, "baseline is not the approved v1.0.9 package"
    a,b = map(unpack, (before, after))
    ix = CAMPUS + "landmarks.json"
    old, new = (json.loads(q[ix]) for q in (a,b))
    assert {k:v for k,v in old.items() if k!="subjects"} == {
        k:v for k,v in new.items() if k!="subjects"}
    assert [s for s in old["subjects"] if s["subject"] not in (PORTAL,SOFFIT)] == [
        s for s in new["subjects"] if s["subject"] not in (PORTAL,SOFFIT)]
    ox,nx = [{s["subject"]:s for s in q["subjects"]} for q in (old,new)]
    assert ox.keys() == nx.keys()
    goal = {model_name(part) for d in (ox,nx) for s in (PORTAL,SOFFIT) for part in d[s]["parts"]}
    diff = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    assert diff - {ix} and diff <= goal | {ix}, diff - goal - {ix}

    bearing = packed_bearing(b)
    supported = 0
    report = {}
    for key in (PORTAL,SOFFIT):
        baseline, candidate = faces(a,ox[key]), faces(b,nx[key])
        added, dropped = candidate-baseline, baseline-candidate
        assert added and dropped
        all_y = [v[1] for face in (*added, *dropped) for v,_ in face]
        assert min(all_y) >= -5.80 and max(all_y) <= -5.37, (
            key, min(all_y), max(all_y))
        report[key] = dict(faces_before=sum(baseline.values()), faces_after=sum(candidate.values()),
                           edited_faces_y_m=[min(all_y),max(all_y)])
        if key == SOFFIT:
            for tri, n in candidate.items():
                footprint = Polygon([(v[0],v[2]) for v,_ in tri]).convex_hull
                assert bearing.covers(footprint), (key,tri)
                supported += n
    return dict(before_sha256=digest(before), after_sha256=digest(after),
                bytes=after.stat().st_size, delta_bytes=after.stat().st_size-before.stat().st_size,
                archive_entries_changed=len(diff), supported_soffit_triangles=supported,
                subjects=report, unchanged_spawn_raster_routes_and_collision=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before",type=Path)
    parser.add_argument("after",type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), ensure_ascii=False, indent=2))
