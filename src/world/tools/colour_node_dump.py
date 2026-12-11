"""Colour an actual top-down Luanti node dump using the matching staged textures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageStat


def colour(raw, ids, width, height, output, mod):
    a = np.fromfile(raw, "<u2").reshape(height, width)
    names = dict(line.split("=", 1) for line in ids.read_text(encoding="utf-8").splitlines() if line)
    bindings = json.loads((mod / "materials.json").read_text(encoding="utf-8"))
    colors = {"default:leaves": (50, 110, 45), "default:tree": (90, 70, 40),
              "default:apple": (180, 30, 30), "default:dirt": (116, 83, 58)}
    palette = {}
    for key, spec in bindings["materials"].items():
        with Image.open(mod / "textures" / spec["texture"]) as tex:
            palette[key] = tuple(round(v) for v in ImageStat.Stat(tex.convert("RGB")).mean)
        colors[spec["node"]] = palette[key]
    for surf, node in bindings["surface_nodes"].items():
        colors[node] = palette[bindings["ground"][surf]]
    # Leave unrecognised nodes visibly magenta, never mistake them for terrain.
    lookup = np.full((65536, 3), (255, 0, 255), dtype=np.uint8)
    for k, name in names.items():
        if name in colors:
            lookup[int(k)] = colors[name]
    Image.fromarray(lookup[a]).save(output)
    found, counts = np.unique(a, return_counts=True)
    print({names.get(str(k), str(k)): int(n) for k, n in zip(found.tolist(), counts, strict=True)})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("ids", type=Path)
    p.add_argument("width", type=int)
    p.add_argument("height", type=int)
    p.add_argument("output", type=Path)
    p.add_argument("--mod", type=Path, default=Path("build/world/mods/campus"))
    args = p.parse_args()
    colour(args.raw, args.ids, args.width, args.height, args.output, args.mod)
