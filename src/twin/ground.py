"""Load the site's authored grade; surface assembly lives in the compiler."""
import json

from twinview_compile.ground import grade_ties, level_waters, prepare_terrain, tiles


def mapped_terrain(map_dir, layers, local, area, *, water_styles=None, datum_info=None):
    controls = map_dir / 'layers' / 'terrain.geojson'
    grade_path = map_dir / 'terrain-grade.json'
    grade = json.loads(grade_path.read_bytes()) if controls.is_file() else None
    terrain, water = prepare_terrain(controls, layers, local, area, grade=grade,
                           water_styles=water_styles, datum_info=datum_info)
    if grade and (rows := grade.get('entry_transitions')):
        from shapely.geometry import shape
        from twinview_compile.entry_transitions import resolve, tie_to_grade
        requested = {r[k] for r in rows for k in ('width_form', 'threshold_form')}
        requested.update(fid for row in rows for fid in row.get('replace_forms', ()))
        forms = {p['id']: (p['building'], local(shape(f['geometry'])))
                 for f in json.loads((map_dir / 'layers' / 'building_forms.geojson').read_bytes())['features']
                 if (p := f['properties'])['id'] in requested}
        owners = {f['properties']['id']:local(shape(f['geometry'])) for f in layers['buildings']}
        tie_to_grade(terrain, resolve(rows, forms), owners, water)
    return terrain, water
