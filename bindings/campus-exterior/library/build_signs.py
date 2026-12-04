"""Build the two public library signs from pinned open fonts. No imagery is read.

Requires Python 3.12, fonttools and shapely. The normal map build reads only
the resulting JSON. See README.md for the font inputs and regeneration command.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from shapely import LinearRing, Polygon, get_parts, polygonize, unary_union

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[2] / "twin/vocabulary/glyphs"
# Dimensions set by the mounting, not by the shape of the original lettering.
SIGNS = {
    "library-crown": ("图书馆", "Bold", "1505ee3b9c0890fae6302ee0e9c6fd74d690f4a55a6ace1d9944f3f6352d622d", 16.2, 2.75, .16),
    "library-entry": ("LIBRARY", "Regular", "5d9c31a059600193c9d7968a998bde886ccdc77e934006ad243b41794c496a7d", 5.1, .82, .10),
}


def middle(p, q):
    return ((p[0]+q[0])*.5, (p[1]+q[1])*.5)


class Outlines(BasePen):
    """Adaptive de Casteljau flattening; less than 1.5 font units of chord error."""
    def __init__(self, glyphs):
        super().__init__(glyphs)
        self.rings = []

    def _moveTo(self, p):
        self.rings.append([p])

    def _lineTo(self, p):
        if p != self.rings[-1][-1]:
            self.rings[-1].append(p)

    def curve(self, points, depth=0):
        a, b = points[0], points[-1]
        dx, dy = b[0]-a[0], b[1]-a[1]
        if (depth >= 12 or
            all((a[0]-p[0])**2+(a[1]-p[1])**2 <= 1.5**2 for p in points) or
            (dx*dx+dy*dy > 0 and all(
                ((p[0]-a[0])*dy-(p[1]-a[1])*dx)**2 <= 1.5**2*(dx*dx+dy*dy)
                and 0 <= (p[0]-a[0])*dx+(p[1]-a[1])*dy <= dx*dx+dy*dy for p in points[1:-1]))):
            self._lineTo(b)
            return
        levels = [points]
        while len(levels[-1]) > 1:
            row = levels[-1]
            levels.append([middle(p, q) for p, q in zip(row, row[1:])])
        self.curve([row[0] for row in levels], depth+1)
        self.curve([row[-1] for row in reversed(levels)], depth+1)

    def _curveToOne(self, p1, p2, p3):
        self.curve([self.rings[-1][-1], p1, p2, p3])

    def _qCurveToOne(self, p1, p2):
        self.curve([self.rings[-1][-1], p1, p2])

    def _closePath(self):
        self._lineTo(self.rings[-1][0])


def ink(glyphs, name):
    pen = Outlines(glyphs)
    glyphs[name].draw(pen)
    boundaries = [LinearRing(r) for r in pen.rings if len(r) > 3]
    loops = [(Polygon(line.coords), 1 if line.is_ccw else -1) for line in boundaries]
    cells = get_parts(polygonize(get_parts(unary_union(boundaries))))
    return unary_union([p for p in cells if sum(d for ring, d in loops
                        if ring.covers(p.representative_point()))]).simplify(2.0)


def canonical_ring(xy, transform):
    ring = [transform(x, y) for x, y in xy[:-1]]
    start = min(range(len(ring)), key=ring.__getitem__)
    return ring[start:] + ring[:start]


def build(folder, sign):
    text, style, expected, width, height, depth = SIGNS[sign]
    path = folder / f"NotoSerifCJK-{style}.ttc"
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"unexpected font bytes: {path.name}")
    with TTFont(path, fontNumber=2) as face:
        if face["name"].getDebugName(6) != f"NotoSerifCJKsc-{style}":
            raise ValueError("wrong regional font face")
        glyphs = face.getGlyphSet()
        shapes = [ink(glyphs, face.getBestCmap()[ord(ch)]) for ch in text]
    low = min(s.bounds[1] for s in shapes)
    scale = 1/(max(s.bounds[3] for s in shapes)-low)
    widths = [(s.bounds[2]-s.bounds[0])*scale for s in shapes]
    gap = (width/height - sum(widths))/(len(shapes)-1)
    if gap <= 0:
        raise ValueError("font does not fit the sign without intersecting")
    glyph_data = []
    left = 0.
    for ch, geom, advance in zip(text, shapes, widths):
        offset = geom.bounds[0]
        def at(x, y):
            return [round(left+(x-offset)*scale, 6), round((y-low)*scale, 6)]
        polys = []
        for p in sorted(get_parts(geom), key=lambda p: p.bounds):
            polys.append({"outer":canonical_ring(p.exterior.coords[:], at),
                          "holes":sorted(canonical_ring(h.coords[:], at) for h in p.interiors)})
        glyph_data.append({"character":ch,"polygons":polys})
        left += advance + gap
    return {"text":text,"height_m":height,"depth_m":depth,
            "material":"sport-roof-alloy","glyphs":glyph_data}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("fonts", type=Path, help="directory of Noto Serif CJK v2.003 OTC files")
    cli.add_argument("--out", type=Path, default=TARGET)
    cli.add_argument("--check", action="store_true", help="compare instead of writing")
    args = cli.parse_args()
    for name in SIGNS:
        result = (json.dumps(build(args.fonts, name), ensure_ascii=False, separators=(",",":"))+"\n").encode()
        output = args.out / f"{name}.json"
        if args.check:
            if output.read_bytes() != result:
                raise SystemExit(f"out of date: {output}")
        else:
            output.write_bytes(result)


if __name__ == "__main__":
    main()
