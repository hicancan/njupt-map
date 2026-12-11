"""Rebuild the unplaced wordmark mesh from original strokes, with no photo pixels."""

import argparse
import json
from pathlib import Path

from shapely.affinity import scale, translate
from shapely.geometry import LineString
from shapely.ops import unary_union
from twinview_compile.mesh import Part, extrude


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    recipe = json.loads(Path(__file__).with_name("lawn-wordmark.json").read_bytes())
    out = Part("outline-study")
    holes = []
    for row in recipe["rows"]:
        h, x = row["height"], row["left"]
        for char in row["text"]:
            glyph = recipe["glyphs"][char]
            shape = unary_union([LineString(line).buffer(recipe["stroke"]/2, resolution=3)
                                 for line in glyph["strokes"]])
            placed = translate(scale(shape, xfact=h, yfact=h, origin=(0, 0)), x, row["baseline"])
            if not placed.is_valid or placed.geom_type != "Polygon":
                raise ValueError(f"{char}: disconnected or invalid physical outline")
            holes.extend(char for _ in placed.interiors)
            extrude(out, placed, recipe["extrusion"]/2)
            x += (glyph["width"]+row["gap"])*h
    if holes != ["O","P"]:
        raise ValueError(f"lost openings in lettering: {holes}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"v {x:.6f} {y:.6f} {z:.6f}" for x,y,z in out.positions]
    lines.extend(f"f {i+1} {i+2} {i+3}" for i in range(0,len(out.positions),3))
    args.output.write_text("\n".join(lines)+"\n",encoding="ascii",newline="\n")
    print(f"{len(out.positions)//3} triangles, {len(holes)} letter openings; no site coordinates")


if __name__ == "__main__":
    main()
