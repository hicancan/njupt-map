"""Load the site's authored grade; surface assembly lives in the compiler."""
import json

from twinview_compile.ground import grade_ties, level_waters, prepare_terrain, tiles


def mapped_terrain(map_dir, layers, local, area, *, water_styles=None, datum_info=None):
    controls = map_dir / 'layers' / 'terrain.geojson'
    grade_path = map_dir / 'terrain-grade.json'
    grade = json.loads(grade_path.read_bytes()) if controls.is_file() else None
    model, water = prepare_terrain(controls, layers, local, area, grade=grade,
                                   water_styles=water_styles, datum_info=datum_info)
    region = map_dir / 'terrain-region' / 'index.json'
    if region.is_file():
        from twinview_compile.regional_terrain import Field, extend
        from ..map.authored import origin_of
        extend(model, Field.load(region, origin_m=origin_of(layers),
                                 vertical_origin_m=model.origin_m, horizontal_crs='EPSG:32650'))
    return model, water
