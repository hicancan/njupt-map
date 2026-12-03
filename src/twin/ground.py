"""Load the site's authored grade; surface assembly lives in the compiler."""
import json

from twinview_compile.ground import grade_ties, level_waters, prepare_terrain, tiles


def mapped_terrain(map_dir, layers, local, area, *, water_styles=None, datum_info=None):
    controls = map_dir / 'layers' / 'terrain.geojson'
    grade_path = map_dir / 'terrain-grade.json'
    grade = json.loads(grade_path.read_bytes()) if controls.is_file() else None
    return prepare_terrain(controls, layers, local, area, grade=grade,
                           water_styles=water_styles, datum_info=datum_info)
