"""Report the Teaching 2 exterior against authored map forms, camera controls and the shipped pack.

Run from the checkout: uv run python bindings/campus-exterior/check_teaching_2.py --pack build/twin
--camera-out emits the registered position adjusted ONLY to this building's current vertical datum,
for an isolated building render. It is not a campus-wide camera recalibration.
"""
from collections import Counter
from pathlib import Path
import argparse
import json
import math
import sys

import numpy as np
from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from src.map.storey_levels import storey_layout
from twinview_compile.building import Built, CAP_M, facades
from twinview_compile.compare import _project
from twinview_compile.pack import COARSE, load_pack, read_packed_section

BID = '仙林/教2'
POSE = 'BV1934y1g7zT-283'


def load(path):
    return json.loads(path.read_bytes())


def collect(root=ROOT):
    layers = load_layers(root)
    origin = origin_of(layers)
    local = lambda feature: project_local(shape(feature['geometry']), origin)
    all_forms = load(root / 'map/layers/building_forms.geojson')['features']
    forms = {f['properties']['id']: f for f in all_forms if f['properties']['building'] == BID}
    g = load(root / 'twin/buildings/教2.json')
    b = next(f for f in layers['buildings'] if f['properties']['id'] == BID)
    p = b['properties']
    bodies = [f for f in forms.values() if f['properties']['top']-f['properties']['base'] >= CAP_M]
    floors = storey_layout(p['levels'], max(f['properties']['top'] for f in bodies),
                           authored=p['storey_heights_m'])
    exterior = unary_union([local(f) for f in bodies]).boundary
    entrances = {f['properties']['id']: round(float(local(f).distance(exterior)), 3)
                 for f in layers['entrances'] if f['properties'].get('parent') == BID}

    placements = []
    counts = {}
    for f in bodies:
        fp = f['properties']
        out = Built(BID)
        facades(out, g, local(f), fp['base'], fp['top'], floors, p['levels'], g['wall'], [])
        counts[fp['id']] = dict(sorted(Counter(x.component for x in out.placements).items()))
        placements.extend(out.placements)

    controls = []
    for path in sorted((root / 'bindings/cameras').glob('BV*.json')):
        camera = load(path)
        for point in camera['controls']:
            if point['form'] not in forms:
                continue
            f = forms[point['form']]
            x, y = local(f).exterior.coords[point['vertex_index']]
            z = 0 if point['height'] == 'ground' else f['properties'][point['height']]
            pixel, front = _project(camera, [x, y, z])
            if front <= 0:
                raise ValueError('control behind registered camera')
            controls.append((path.stem, float(np.linalg.norm(pixel-point['pixel_xy']))))
    errors = np.array([err for _, err in controls])
    result = {
        'body_facade_instances': counts,
        'entrance_point_to_body_outline_m': entrances,
        'legacy_control_reprojection': {
            'scope': 'recomputed from mapped vertex at the historical flat grade; calibration residuals, not holdout or silhouette',
            'frames': len(set(name for name, _ in controls)),
            'detections_not_unique_landmarks': len(errors),
            'rms_px': round(float(np.sqrt(np.mean(errors**2))), 3),
            'max_px': round(float(errors.max()), 3),
        },
    }
    return g, forms, placements, result


def pack_stats(directory, camera_out=None):
    m, data = load_pack(directory)
    bid = m['buildings'].index(BID)
    rows = [r for r in read_packed_section(data, m['eager'])[3] if r[8] == bid and r[10] & COARSE]
    if not rows or any(not math.isclose(r[2], rows[0][2], abs_tol=.001) for r in rows):
        raise ValueError('no consistent coarse building translation')
    dz = float(rows[0][2])
    chunks = [c for c in m['chunks'] if bid in c['buildings']]
    if camera_out is not None:
        camera = load(ROOT / 'bindings/cameras' / (POSE + '.json'))
        camera['position'][2] += dz
        # Blender filters by building; empty masks are deliberate. No reference silhouette exists.
        camera['silhouette'] = {'buildings': [BID]}
        camera.pop('additional_regions', None)
        camera_out.write_text(json.dumps(camera, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {
        'pack_bytes': len(data), 'manifest_bytes': (directory / 'manifest.json').stat().st_size,
        'eager_bytes': m['eager']['length'], 'shared_palette_bytes': m['palette']['length'],
        'required_detail_ranges': [{'id': c['id'], 'bytes': c['length'], 'raw_bytes': c['raw_length'],
                                    'shared_building_count': len(c['buildings'])} for c in chunks],
        'camera_vertical_translation_for_isolated_subject_m': round(dz, 5),
    }


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pack', type=Path)
    ap.add_argument('--camera-out', type=Path)
    args = ap.parse_args()
    if args.camera_out and not args.pack:
        ap.error('--camera-out requires --pack')
    result = collect()[-1]
    if args.pack:
        result['pack'] = pack_stats(args.pack, args.camera_out)
    print(json.dumps(result, ensure_ascii=False, indent=2))
