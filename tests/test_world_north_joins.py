"""South-axis walk: full-width checks, not just samples on the navigation line."""
from pathlib import Path
import json
import math

from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, project_local
from src.world.audit import read_columns
from src.world.build import build
from src.world.format import MISSING
from src.world.grade_seams import neighbours


def test_dingxin_north_joins_cover_the_path_without_new_verge_cliffs(tmp_path: Path):
    build(ROOT, tmp_path, None)
    mod = tmp_path / "mods/campus"
    header, planes = read_columns(mod, False)
    finish = json.loads((mod / "finished.json").read_bytes())
    ways = {f["properties"]["id"]: f for f in load_layers(ROOT, names=("ways",))["ways"]}
    x0, z0 = header["x0"], header["z0"]

    def cell(k, q):
        return int(planes[k][q[1] - z0, q[0] - x0])

    def base(q):
        return cell("ground", q) + .5

    def kind(q):
        return header["surfaces"][cell("surf", q)]

    def support(x, z, y, key):
        node = finish["nodes"][key]
        assert len(node) == 4 and node[0] == cell("surf", (x, z))
        return y - .5 + node[1] / 8

    for number in ("0467", "0470", "0478"):
        feature = ways["仙林/way/" + number]
        assert feature["properties"]["kind"] == "pedestrian"
        axis = project_local(shape(feature["geometry"]), header["origin_easting_northing"])
        west, south, east, north = axis.bounds
        caps = {(x, z): support(x, z, y, k) for x, z, y, k in finish["columns"]
                if west-9 < x < east+9 and south-10 < z < north+10}
        assert caps, number
        top = lambda q: caps.get(q, base(q))

        # From a fixed row before the first changed surface to a fixed
        # row beyond the last: include the joins, not just the middle.
        left, right = [], []
        for z in range(min(q[1] for q in caps)-1, max(q[1] for q in caps)+2):
            v = min(1, max(0, (z+.5-south)/(north-south)))
            x = math.floor(axis.interpolate(v, normalized=True).x)
            lo = hi = x
            while kind((lo-1, z)) == "path":
                lo -= 1
            while kind((hi+1, z)) == "path":
                hi += 1
            assert hi-lo+1 >= 8
            left.append(lo)
            right.append(hi)
            for i in range(lo, hi+1):
                q = (i, z)
                assert kind(q) == "path" and not cell("building", q) and cell("water", q) == MISSING
                for n in neighbours(*q):
                    if kind(n) == "path":
                        assert abs(top(q)-top(n)) <= .125, (number, q, n)
        assert min(right) - max(left) + 1 >= 7
        for q in caps:
            for n in neighbours(*q):
                delta = abs(top(q)-top(n))
                if delta > .375:
                    assert kind(q) == kind(n) == "grass"
                    assert delta <= min(.5, abs(base(q)-base(n)))
