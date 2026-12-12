"""Read the twins' authoritative, already-partitioned dry surface from source.

No new XYs or surface ownership rules are authored here. Physical stairs / ramps
reserve their cut before driving roads, then carriageways and reserve geometries
are removed from the plazas just as in the twin compiler.
"""
import json
from shapely.geometry import shape
from twinview_compile.entry_transitions import resolve
from twinview_compile.paving import build_paving
from twinview_compile.road_profiles import plan_roads


def from_layers(root, layers, to_local, area):
    def read(rel):
        return json.loads((root / rel).read_bytes())

    rules = read('twin/landscape/ground.json')
    entry_rows = read('map/terrain-grade.json').get('entry_transitions', [])
    names = {key for r in entry_rows for key in
             (r['width_form'], r['threshold_form'], *r.get('replace_forms', []))}
    forms = {f['properties']['id']: (f['properties']['building'], to_local(shape(f['geometry'])))
             for f in layers['building_forms'] if f['properties']['id'] in names}
    cuts = tuple(e.ground_cut() for e in resolve(entry_rows, forms).values())
    roads = plan_roads(layers, to_local, rules, area, reserved_surfaces=cuts)
    return build_paving(layers, to_local, rules, area, read('twin/landscape/forecourts.json'),
                        carriageway=roads.carriageway, reserved_surfaces=cuts)
