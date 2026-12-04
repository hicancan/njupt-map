"""The plaza palette and masks must reference author vocabulary, not copied GIS."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_paving_policy_uses_existing_layers_and_materials():
    read=lambda path:json.loads((ROOT/path).read_bytes())
    ground=read('twin/landscape/ground.json')
    mat=read('twin/vocabulary/materials.json')
    policy=ground['paving_partition']
    assert policy['zone_priority']==['verge_trim','entry_apron','promenade','forecourt']
    assert {policy['field_material'],policy['inlay_material'],*policy['carriageway_materials']} <= mat.keys()
    for layer in policy['reserve_layers']:
        assert (ROOT / 'map/layers' / f'{layer}.geojson').is_file()
    assert {'waters','buildings','greens'} <= set(policy['reserve_layers'])
    # This policy must not fork a second, separately editable version of the
    # entry, avenue perimeter or forecourt edge shapes.
    assert not {'coordinates','features','height','datum','origin'} & policy.keys()
