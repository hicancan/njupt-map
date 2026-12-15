from src.bindings.panoramas.runtime import export


def test_runtime_navigation_angles_are_separate_from_compass_and_view():
    rows = [
        {"name": "xl_air_demo", "north": "90", "content": """
        <view hlookat="12" vlookat="30" fov="120" fovtype="MFOV"/>
        <image type="CUBE" prealign="0|0|0"/>
        <hotspot ath="180.35" atv="22.87" onclick="loadscene(xl_gro_demo, null, MERGE);"/>
        <hotspot ath="1" atv="2" onclick="togglepause();"/>
        """},
        {"name": "xl_gro_demo", "north": None, "content":
            '<view hlookat="0" vlookat="-13" fov="120" fovtype="MFOV"/>'},
    ]
    got = export(rows, {"xl_air_demo", "xl_gro_demo"}, "0" * 64)
    assert got["scenes"]["xl_air_demo"]["scene_navigation_icons"] == [
        {"target": "xl_gro_demo", "ath": 180.35, "atv": 22.87}]
    ground = got["scenes"]["xl_gro_demo"]
    assert ground["north_field_deg"] is None
    assert ground["default_view"]["vlookat"] == -13
    assert not ground["scene_navigation_icons"]
