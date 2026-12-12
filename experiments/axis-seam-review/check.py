"""Read the .22 raster without rebuilding it. This is *not* a physics or bridge test."""

import sys
from itertools import groupby, pairwise
from math import floor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments/campus-life")]
from inspect_routes import Scene

from src.world.columns import (
    Grid,
    load_layers,
    origin_of,
    project_local,
    shape,
    terrain,
)


def inspect(pack):
    scene = Scene(pack)
    print("pack", scene.sha)
    for way in (
        "0848",
        "0837",
        "0920",
        "0919",
        "0918",
        "0917",
        "1405",
        "0463",
        "0532",
        "2898",
        "1074",
        "1073",
        "2897",
        "0793",
        "4185",
    ):
        _, line = scene.geo["ways"][f"仙林/way/{way}"]
        sample = (line.interpolate(n / 4) for n in range(int(line.length * 4) + 1))
        cells = [key for key, _ in groupby((floor(p.x), floor(p.y)) for p in sample)]
        tops = [scene.cell(x, z)[0] for x, z in cells]
        wet = sum(
            scene.planes["water"][z - scene.h["z0"], x - scene.h["x0"]] != -32768 for x, z in cells
        )
        print(
            way,
            f"{line.length:.2f}m",
            len(cells),
            "cells;",
            wet,
            "water;",
            "max base rise/fall",
            max(abs(a - b) for a, b in pairwise(tops)),
        )
    layers = load_layers(ROOT, names=("campuses", "terrain"))
    origin = origin_of(layers)
    grid = Grid(40, -660, 30, 30)
    raw, _, _ = terrain(layers, grid, lambda f: project_local(shape(f["geometry"]), origin))
    for x, z in [(64, -640), (44, -654)]:
        low, high = raw[z - grid.z0 - 1 : z - grid.z0 + 1, x - grid.x0]
        print(
            x,
            z - 1,
            "->",
            z,
            f"raw {low:.8f} -> {high:.8f} ({(high - low) * 1000:.3f}mm);",
            "pack",
            scene.cell(x, z - 1)[:2],
            "->",
            scene.cell(x, z)[:2],
        )


if __name__ == "__main__":
    inspect(Path(sys.argv[1]))
