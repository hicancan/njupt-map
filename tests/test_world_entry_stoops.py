"""Offline relief, contact and walk checks for the authored west dining entrance."""
from itertools import groupby
import math
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, box

from src.map.authored import load_layers, origin_of, project_local
from src.map.entry_stoops import entry_stoops
from src.world.entry_stoops import tread_boxes

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def west():
    layers = load_layers(ROOT, names=("campuses", "entrances", "surfaces"))
    origin = origin_of(layers)
    return next(s for s in entry_stoops(ROOT, layers, lambda p: project_local(p, origin))
                if s.key == "仙林/一食堂/entrance/01")


def test_masonry_flanks_do_not_fill_the_door(west):
    parts, walls = west.wings(floor=1)
    assert len(walls) == 2
    for poly, base, top in walls:
        assert base == 1 and base < top < 12.2
        assert poly.distance(Point(*west.xy(0, 0))) >= 2.09
    for part in parts.values():
        assert all(abs(west.uv(x,z)[0]) >= 2.09 for x,z,_ in part.positions)

    # Two stacks, two windows in each; all the light joints face the approaching player.
    joints = np.array(parts[west.returns["mortar"]].positions).reshape((-1, 3, 3))
    assert len(joints) == 2*2*(7+13)*2
    n = np.cross(joints[:,1]-joints[:,0], joints[:,2]-joints[:,0])
    assert (n @ [west.frame.nx, west.frame.ny, 0] > 0).all()


def test_wide_risers_are_continuous_at_actual_voxel_boundaries(west):
    # Reconstruct every emitted subcell from the merged boxes rather than
    # sampling the continuous design profile we intended to render.
    heights = {}
    a,b,c,d = west.paving.bounds
    for x in range(math.floor(a), math.ceil(c)):
        for z in range(math.floor(b), math.ceil(d)):
            pieces = tread_boxes(west, x, z)
            if len(pieces) == 1 and pieces[0][4] == .5:
                continue
            assert west.paving.covers(box(x, z, x+1, z+1))
            area = 0
            for x0,y0,z0,x1,y1,z1 in pieces:
                assert y0 == -.5 and 0 <= y1 <= .5
                for i in range(round(8*(x0+.5)), round(8*(x1+.5))):
                    for j in range(round(8*(z0+.5)), round(8*(z1+.5))):
                        key = x*8+i,z*8+j
                        assert key not in heights
                        heights[key] = y1
                        area += 1
            assert area == 64
    for (x,z), h in heights.items():
        for dx,dz in ((1,0),(-1,0),(0,1),(0,-1)):
            assert abs(h-heights.get((x+dx,z+dz), .5)) <= .125

    def foot(u, v):
        x,z = west.xy(u,v)
        return heights.get((math.floor(8*x),math.floor(8*z)), .5)

    for u in (-5,-2,0,2,5):
        lane = (foot(u,i/50) for i in range(750,0,-1))
        assert [h for h,_ in groupby(lane)] == [.5,.375,.25,.125,0,.125,.25,.375,.5]
