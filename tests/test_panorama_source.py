import copy
from hashlib import sha256
import json

import pytest

from src.acquire.panorama_source import ARCHIVE, INDEX, SOURCE_ID, check_projection
from src.map.authored import ROOT


def test_registered_source_is_pinned_without_tracked_media():
    entry = json.loads((ROOT / "observations/catalog.json").read_bytes())["sources"][SOURCE_ID]
    source = entry["external_repository"]
    index = json.loads((ROOT / INDEX).read_bytes())
    assert not entry.get("local_path") and entry["redistribution"]["status"] == "local_only"
    assert source["revision"] == index["revision"] and len(index["revision"]) == 40
    assert source["tour_xml_sha256"] == index["tour_xml_sha256"]
    assert index["geotag_reference"] == source["geotag_reference"]
    assert index["geotag_reference"]["datum"] == "BD-09"
    assert index["geotag_reference"]["documentation_revision"].startswith("336849c")
    assert index["revision"] != index["geotag_reference"]["documentation_revision"]
    assert sha256((ROOT / ARCHIVE).read_bytes()).hexdigest() == index["archived_observation_projection_sha256"]
    assert index["counts"]["scenes"] == 117 and len(index["north_deg"]) == 11


def fixture():
    layout = dict(campus="仙林", face=512, tiles="cube/%s/%v/%h.jpg")
    inputs = [dict(layout, name="xl_air_a", aerial=True, lng=118.9, lat=32.1, north=83,
                   hotspots=[dict(name="xl_gro_b", scene="xl_gro_b", ath=1, atv=115)]),
              dict(layout, name="XL_GRO_B", aerial=False, hotspots=[])]
    archived = [dict(layout, scene="xl_air_a", view="air", lng=118.9, lat=32.1,
                     links=[dict(name="xl_gro_b", ath="1", atv="115")]),
                dict(layout, scene="xl_gro_b", view="gro", links=[])]
    return inputs, archived, {"xl_gro_b": {"scene_navigation_icons": []}}


def test_verified_observations_preserve_signed_raw_north_and_case_alias():
    north, counts, aliases = check_projection(*fixture())
    assert north == {"xl_air_a": 83}
    assert counts["valid_navigation_links"] == 1
    assert aliases == {"xl_gro_b": "XL_GRO_B"}


def test_authoritative_angle_change_invalidates_previous_bindings():
    inputs, archived, runtime = fixture()
    changed = copy.deepcopy(inputs)
    changed[0]["hotspots"][0]["atv"] = 90
    with pytest.raises(ValueError, match="navigation angles differ"):
        check_projection(changed, archived, runtime)


def test_legacy_review_requires_exact_jpeg_roundtrip(tmp_path):
    from io import BytesIO
    from PIL import Image
    from src.acquire.panorama_source import legacy_face_bytes

    path = tmp_path / "f.png"
    image = Image.new("RGB", (16, 16), (66, 123, 155))
    image.save(path)
    jpeg = BytesIO()
    image.save(jpeg, format="JPEG", quality=92)
    expected = sha256(jpeg.getvalue()).hexdigest()
    assert legacy_face_bytes(path, 16, expected) == jpeg.getvalue()
    Image.new("RGB", (16, 16), (156, 123, 156)).save(path)
    with pytest.raises(ValueError, match="cannot reproduce"):
        legacy_face_bytes(path, 16, expected)
