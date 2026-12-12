import runpy
from pathlib import Path
from shapely.geometry import Point,shape
from src.map.authored import load_layers,origin_of,project_local

ROOT=Path(__file__).resolve().parents[1]
NAME='仙林/surfaces/038'
RECIPE=runpy.run_path(str(ROOT/'bindings/campus-exterior/wenyuan/rebuild_nearside_stone.py'))

def test_patch_is_on_plaza_side_and_reproducible():
    layers=load_layers(ROOT,names=('campuses','surfaces','buildings','waters','greens'))
    authored=next(f for f in layers['surfaces'] if f['properties']['id']==NAME)
    assert RECIPE['apron'](ROOT)==authored
    origin=origin_of(layers)
    bounds=project_local(shape(authored['geometry']),origin)
    assert bounds.is_valid and 285<bounds.area<520
    assert bounds.covers(Point(56,-879))
    assert not bounds.covers(Point(58,-824))
    earlier=next(f for f in layers["surfaces"] if f["properties"]["id"]=="仙林/surfaces/036")
    assert bounds.distance(project_local(shape(earlier["geometry"]),origin))>.88
    for key in ('buildings','waters','greens'):
        assert all(bounds.intersection(project_local(shape(f['geometry']),origin)).area<.001
                   for f in layers[key] if f['geometry'])
