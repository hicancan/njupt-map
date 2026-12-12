"""Negative controls for the serialized diagnostic surface, in metres."""
from pathlib import Path
import sys

import pytest
from shapely import box

sys.path.insert(0, str(Path(__file__).parent))
import export_wenyuan_stripe_mesh as qa


def ramp():
    parts = [[-.5,-.5,-.5,0,0,.5],[0,-.5,-.5,.5,.0625,.5]]
    return dict(columns=[[4,-20,-16,-15.9375,'ramp']], nodes={'ramp':{'boxes':parts}})


class Ground:
    def cell(self, x, z):
        return -16, "asphalt", 0


def test_one_surface_per_height_and_no_white_sides(tmp_path):
    grid, tiles = qa.partition(ramp())
    cells = tiles[(1,-5,-16)]
    path = tmp_path/'road.obj'
    paint = box(4.6,-19.95,4.9,-19.2)
    location, materials, top, side = qa.write_chunk(path,cells,-16,paint,grid,Ground(),'existing.png')
    assert location == (4,-20) and materials == ['existing.png',qa.WHITE]
    assert top > 4 and side == 8  # exposed four sides of the high half, nothing buried
    data = path.read_bytes()

    def check(body):
        return qa.audit_serialized(body,(4,-16,-20),materials,cells,paint,'existing.png')
    assert check(data).equals(paint)
    last = data.splitlines(keepends=True)[-1]
    assert last.startswith(b'f ')
    with pytest.raises(AssertionError):
        check(data+last)  # second face
    with pytest.raises(AssertionError):
        check(data[:-len(last)])  # hole in white
    with pytest.raises(AssertionError):
        check(data.replace(b'g road',b'g white\ng road'))  # wrong material on a side


def test_complete_support_is_mandatory():
    invalid = ramp()
    invalid['nodes']['ramp']['boxes'].pop()
    with pytest.raises(AssertionError):
        qa.partition(invalid)
    invalid = ramp()
    invalid['nodes']['ramp']['boxes'] *= 2
    with pytest.raises(AssertionError):
        qa.partition(invalid)


def test_no_route_can_be_silently_reapproved(monkeypatch):
    routes = {'tracks':[{'way':str(i),'xz':[[0,0],[1,1]]} for i in range(7)]}
    monkeypatch.setattr(qa,'build',lambda _:routes)
    files = {qa.LIFE+'tracks.json':qa.encode(routes)}
    assert len(qa.revalidate(None,files,ramp()['columns'])) == 7
    with pytest.raises(AssertionError):
        qa.revalidate(None,files,[[0,0]])  # support in the swept path
    with pytest.raises(AssertionError):
        qa.revalidate(None,{qa.LIFE+'tracks.json':b'{}'},ramp()['columns'])
