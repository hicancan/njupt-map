"""Export an unplaced front-elevation study from campus vocabulary.

Scratch only: no coordinates, height datum, footprint, water depth, collider,
or runtime registration. Neither the World nor the Twinview build imports it.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageColor
from shapely import constrained_delaunay_triangles
from shapely.affinity import scale, translate
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from twinview_compile.mesh import Part

ROOT = Path(__file__).resolve().parents[2]
VOCAB = ROOT / 'twin/vocabulary'
# Dimensionless proportions from the wide photo, not a survey.
WIDTH, HEIGHT = 9.65, 1.0
TEXT_SPAN, TEXT_HEIGHT = .65 * WIDTH, .60 * HEIGHT


def path(rings):
    return ' '.join('M ' + ' L '.join(f'{x:.5f} {y:.5f}' for x, y in coords) + ' Z'
                    for coords in rings)


def layout():
    materials = json.loads((VOCAB/'materials.json').read_bytes())
    sign = json.loads((VOCAB/'glyphs/university-name.json').read_bytes())
    assert sign['text'] == '南京邮电大学' and len(sign['glyphs']) == 6
    paths = []
    path_area = 0.
    for i, glyph in enumerate(sign['glyphs']):
        polygons = [Polygon(p['outer'], p['holes']) for p in glyph['polygons']]
        left = min(p.bounds[0] for p in polygons)
        right = max(p.bounds[2] for p in polygons)
        centre = WIDTH*.5 + ((i+.5)/6-.5)*TEXT_SPAN
        for poly in polygons:
            q = translate(scale(poly, xfact=TEXT_HEIGHT, yfact=-TEXT_HEIGHT, origin=(0, 0)),
                          centre-(left+right)*TEXT_HEIGHT/2, HEIGHT*.80)
            assert q.is_valid and 0 < q.bounds[0] < q.bounds[2] < WIDTH
            assert 0 < q.bounds[1] < q.bounds[3] < HEIGHT
            path_area += q.area
            lean = q.simplify(.005, preserve_topology=True)
            # Keep an exceptional stroke exactly original rather than silently
            # erase a corner or counter to satisfy the budget.
            if (len(lean.interiors) != len(q.interiors)
                    or q.boundary.hausdorff_distance(lean.boundary) > .0051):
                lean = q
            paths.append(lean)
    assert abs(sum(p.area for p in paths)/path_area-1) < .02
    return materials, sign['material'], paths


def study(materials, brass_id, paths):
    graphite = materials['stone-dark-grey']['base_color']
    grout = materials['paint-navy']['base_color']
    brass = materials[brass_id]['base_color']
    parts = [f'<path d="{path([p.exterior.coords, *(r.coords for r in p.interiors)])}"/>'
             for p in paths]
    return '\n'.join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="190"',
        f'     viewBox="-.3 -.32 {WIDTH+.6} {HEIGHT+.64}" role="img">',
        '<title>南门水幕墙：正立面白模，未定位</title>',
        '<desc>共享材质和原创字形的正面研究，不是游戏截图、放样或发布资产。</desc>',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="{graphite}"/>',
        f'<path d="M .12 .10 H {WIDTH-.12}" stroke="{grout}" stroke-width=".017"/>',
        f'<g fill="{brass}" fill-rule="evenodd">', *parts, '</g>',
        '<text x=".05" y="1.26" font-size=".16" fill="#536674">FRONT STUDY — UNPLACED, NOT A GAME FRAME</text>',
        '</svg>',
    ])+'\n'


def obj_model(directory, materials, brass_id, paths):
    """One flat body face plus ornamental foreground triangles. No rear or volume."""
    sys.path.insert(0, str(ROOT))
    from src.world.landmarks import write_obj
    directory.mkdir(parents=True, exist_ok=True)
    stone = Part('stone-dark-grey')
    stone.quad((0,0,0),(WIDTH,0,0),(WIDTH,0,HEIGHT),(0,0,HEIGHT),
               (0,0),(WIDTH,0),(WIDTH,HEIGHT),(0,HEIGHT))
    gold = Part(brass_id)
    for p in paths:
        up = scale(p, xfact=1, yfact=-1, origin=(0,0))
        up = translate(up, 0, HEIGHT)
        for tri in constrained_delaunay_triangles(up).geoms:
            a,b,c = list(orient(tri).exterior.coords)[:3]
            # Slight relief separates the character face from the slab in the study
            # only. Dimensionless, not a measured or collision depth.
            gold.tri((a[0],-.008,a[1]),(b[0],-.008,b[1]),(c[0],-.008,c[1]),a,b,c)
    parts = (stone,gold)
    rows = {p.material:np.asarray(p.positions).reshape((-1,3,3)) for p in parts}
    ids = sorted(rows)
    atlas = Image.new('RGB',(16*len(ids),16))
    for i,key in enumerate(ids):
        atlas.paste(ImageColor.getrgb(materials[key]['base_color']),(16*i,0,16*i+16,16))
    count = write_obj(directory/'front.obj',rows,(0,0,0),ids)
    atlas.save(directory/'palette.png')
    assert count == sum(map(len,parts))
    # Exactly two front regions and no back-facing/collision geometry.
    assert len(stone)==2 and len(gold)>6
    print(f'front-only study, {count} triangles, {len(ids)} shared materials')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--obj-dir', type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    materials, brass, shapes = layout()
    args.output.write_text(study(materials,brass,shapes), encoding='utf-8')
    if args.obj_dir:
        obj_model(args.obj_dir,materials,brass,shapes)


if __name__ == '__main__':
    main()
