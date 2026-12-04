"""Load the site's authored grade; surface assembly lives in the compiler."""
import json

from shapely import union_all
from shapely.geometry import shape

from twinview_compile.ground import grade_ties, level_waters, prepare_terrain, tiles


def mapped_terrain(map_dir, layers, local, area, *, water_styles=None, datum_info=None):
    controls = map_dir / 'layers' / 'terrain.geojson'
    grade_path = map_dir / 'terrain-grade.json'
    grade = json.loads(grade_path.read_bytes()) if controls.is_file() else None
    model, water = prepare_terrain(controls, layers, local, area, grade=grade,
                                   water_styles=water_styles, datum_info=datum_info)
    if grade and (rows := grade.get('entry_transitions')):
        from twinview_compile.entry_transitions import resolve, tie_to_grade
        requested = {r[k] for r in rows for k in ('width_form', 'threshold_form')}
        requested.update(fid for row in rows for fid in row.get('replace_forms', ()))
        forms = {p['id']: (p['building'], local(shape(f['geometry'])))
                 for f in json.loads((map_dir / 'layers' / 'building_forms.geojson').read_bytes())['features']
                 if (p := f['properties'])['id'] in requested}
        owners = {f['properties']['id']:local(shape(f['geometry'])) for f in layers['buildings']}
        tie_to_grade(model, resolve(rows, forms), owners, water)
    region = map_dir / 'terrain-region' / 'index.json'
    if region.is_file():
        from twinview_compile.regional_terrain import Field, extend
        from ..map.authored import origin_of
        # The calibrated campus, registered building bases and existing
        # hydraulic/apron ties are positive constraints. Unbuilt terrain outside
        # them must not inherit a sparse control plane just because it lies in
        # the layer bounding box.
        footprint = union_all([local(shape(f['geometry'])) for key in ('campuses','buildings')
                               for f in layers[key]] + [w.polygon.buffer(
                                   (style['blend_m']+style.get('crest_apron_m',0.)) if style else
                                   min(25.,max(4.,w.polygon.area**.5*.28))+.65,quad_segs=4)
                                   for w,style in water] + [
                                       e.area.union(e.core.buffer(e.blend, quad_segs=4))
                                       for e in getattr(model, 'entry_transitions', {}).values()
                                   ])
        region_model = extend(model, Field.load(region, origin_m=origin_of(layers),
                                 vertical_origin_m=model.origin_m, horizontal_crs='EPSG:32650'), footprint=footprint)
        from twinview_compile.regional_terrain import tie_regional_water
        from twinview_compile.regional_water import from_layers
        region_model.water=from_layers(layers['waters'],local,model.water_m,
                                       retaining_keys=(grade or {}).get('lake_relief',{}),
                                       clip=region_model.core)
        tie_regional_water(model,region_model.water,protected=[footprint])
    return model, water
