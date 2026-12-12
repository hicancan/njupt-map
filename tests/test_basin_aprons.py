import json

import pytest
from shapely.geometry import box, shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.basin_aprons import BasinApron, aprons
from src.world.landmarks import packed_basin_apron


def test_apron_shape_excludes_water_named_verge_and_existing_path_width():
    layers=load_layers(ROOT,names=("campuses","waters","greens","buildings","ways"))
    origin=origin_of(layers)
    local=lambda f:project_local(f,origin)
    mats=json.loads((ROOT/"twin/vocabulary/materials.json").read_bytes())
    panel,=aprons(ROOT,layers,local,mats)
    assert [name for name,_ in panel.faces] == ["paving-grey","paving-warm-stone"]
    assert panel.faces[0][1].intersection(panel.faces[1][1]).area < 1e-8
    assert 70 < panel.footprint.area < 145
    assert sum(g.area for _,g in panel.faces) == pytest.approx(panel.footprint.area)
    bodies={p["properties"]["id"]:local(shape(p["geometry"])) for kind in layers.values()
            for p in kind if p["geometry"] and p["properties"]["id"] in (
                "仙林/waters/003","仙林/greens/020","仙林/way/3057","仙林/way/3058","仙林/way/3059")}
    assert panel.footprint.intersection(bodies["仙林/waters/003"]).area < 1e-8
    assert panel.footprint.distance(bodies["仙林/greens/020"]) >= .279
    for ident in ("仙林/way/3057","仙林/way/3058","仙林/way/3059"):
        assert panel.footprint.intersection(bodies[ident].buffer(1,cap_style="flat")).area < 1e-8


def test_mesh_stays_on_supported_dry_cells_without_inventing_a_raised_edge():
    footprint=box(0,0,4,3)
    band=box(0,.5,4,1.1)
    apron=BasinApron("test",footprint,(("grey",footprint.difference(band)),("warm",band)))
    cooked=packed_basin_apron(apron,-17,lambda x,z,h: x<2 and z<2 and h==-17)
    assert cooked.keys() == {"grey","warm"}
    for part in cooked.values():
        assert max(x for x,_,_ in part.positions)==2
        assert max(z for _,z,_ in part.positions)<=2
        assert {y for _,_,y in part.positions}=={.008}
        assert all(len(uv)==2 for uv in part.uvs)
    with pytest.raises(ValueError,match="no supported area"):
        packed_basin_apron(apron,-17,lambda *_:False)
