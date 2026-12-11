"""Export an unplaced front-elevation study from campus vocabulary.

Scratch only: no coordinates, height datum, footprint, water depth, collider,
or runtime registration. Neither the World nor the Twinview build imports it.
"""
import argparse
import json
from pathlib import Path

from shapely.affinity import scale, translate
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[2]
VOCAB = ROOT / 'twin/vocabulary'
# Dimensionless proportions from the wide photo, not a survey.
WIDTH, HEIGHT = 9.65, 1.0
TEXT_SPAN, TEXT_HEIGHT = .65 * WIDTH, .60 * HEIGHT


def path(rings):
    return ' '.join('M ' + ' L '.join(f'{x:.5f} {y:.5f}' for x, y in coords) + ' Z'
                    for coords in rings)


def study():
    materials = json.loads((VOCAB/'materials.json').read_bytes())
    sign = json.loads((VOCAB/'glyphs/university-name.json').read_bytes())
    graphite = materials['stone-dark-grey']['base_color']
    grout = materials['paint-navy']['base_color']
    brass = materials[sign['material']]['base_color']
    assert sign['text'] == '南京邮电大学' and len(sign['glyphs']) == 6
    parts = []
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
            parts.append(f'<path d="{path([q.exterior.coords, *(r.coords for r in q.interiors)])}"/>')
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(study(), encoding='utf-8')


if __name__ == '__main__':
    main()
