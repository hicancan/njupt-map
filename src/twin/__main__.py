"""Read the authored scene and compile it with the shared pack compiler."""
from __future__ import annotations

import argparse
from pathlib import Path

from twinview_compile.compiler import compile_scene, load_json
from ..map.authored import M_TO_WGS, ROOT, project_local, load_layers, origin_of
from ..map.openings import scene_openings
from ..map.storey_levels import storey_layout
from .ground import mapped_terrain
from .place_anchors import located_places

TWIN = ROOT / 'twin'


def _storey_resolver(grammar, levels, top, *, authored=None):
    return storey_layout(levels, top, authored=authored, profile=grammar.get('storeys'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'build' / 'twin')
    parser.add_argument('--label-parts', action='store_true',
                        help='separate authored architectural subjects in an ID-pass pack')
    parser.add_argument('--world-report', type=Path,
                        help='write exterior-context and illustrative-prop counts separately')
    args = parser.parse_args()
    layers = load_layers(ROOT)
    layers['doors'] = scene_openings(layers)
    forms = load_json(ROOT / 'map' / 'layers' / 'building_forms.geojson')['features']
    origin = origin_of(layers)
    local = lambda geometry: project_local(geometry, origin)
    datum = load_json(TWIN / 'landscape' / 'vertical-datum.json')

    def terrain_builder(area, rules):
        return mapped_terrain(ROOT / 'map', layers, local, area,
                              water_styles=rules['lake_relief'], datum_info=datum)

    compile_scene(source=TWIN, out=args.out, layers=layers, forms=forms, origin=origin,
                  crs='EPSG:32650', local=local, to_wgs=M_TO_WGS,
                  terrain_builder=terrain_builder, indoor_anchors=located_places,
                  storey_resolver=_storey_resolver,
                  label_parts=args.label_parts, world_report=args.world_report,
                  baked_ground_light=True)


if __name__ == '__main__':
    main()
