"""Read build/twin back and write an OBJ of what a renderer would draw, for looking at it in any 3D tool.

    uv run python -m src.twin.preview [--radius 200] [--out build/twin/preview.obj]
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np

from ..map.authored import ROOT
from .pack import COARSE, read_section


def rotate(points, q):
    x, y, z, w = q
    # rotation about z only is all the pack uses today, but apply the full quaternion
    m = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    return points @ m.T


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dir', type=Path, default=ROOT / 'build' / 'twin')
    parser.add_argument('--radius', type=float, default=220)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.dir / 'manifest.json').read_text(encoding='utf-8'))
    blob = (args.dir / 'twin.pack').read_bytes()
    e = manifest['eager']
    eager = read_section(blob[e['offset']:e['offset'] + e['length']])
    palette = [k for k, m in enumerate(eager[0]) if m[6] & 1]
    sections = [(eager, False)] + [(read_section(blob[c['offset']:c['offset'] + c['length']]), True) for c in manifest['chunks']]
    detailed = {b for c in manifest['chunks'] for b in c['buildings']}
    names = [m['id'] for m in manifest['materials']]
    colours = {m['id']: m['base_color'] for m in manifest['materials']}

    centre = None
    out = args.out or args.dir / 'preview.obj'
    lines, base = [f'mtllib {out.stem}.mtl'], 1
    def mesh_points(section, k):
        meshes, verts, idx, _ = section
        first_vertex, count, first_index, icount, scale, material, flags = meshes[k]
        v = verts[first_vertex:first_vertex + count]
        p = v['p'].astype(np.float64) * scale
        return p[idx[first_index:first_index + icount]], material
    for section, is_chunk in sections:
        for inst in section[3]:
            x, y, z, qx, qy, qz, qw, mesh, building, room, flags, _ = inst
            if flags & COARSE and building in detailed:
                continue
            if mesh < len(palette) and is_chunk:
                points, material = mesh_points(eager, mesh)
            else:
                local = mesh - len(palette) if is_chunk else mesh
                points, material = mesh_points(section, local)
            q = np.array([qx, qy, qz, qw]) / 32767
            world = rotate(points, q) + [x, y, z]
            if centre is None:
                b = manifest['chunks'][0]['bounds']
                centre = np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2])
            if not (np.hypot(*(world[:, :2] - centre).T) < args.radius).any():
                continue
            world = world.copy(); world[:, :2] -= centre
            lines.append(f'usemtl {names[material]}')
            lines += [f'v {a:.3f} {c:.3f} {-b:.3f}' for a, b, c in world]
            lines += [f'f {base + i} {base + i + 1} {base + i + 2}' for i in range(0, len(world), 3)]
            base += len(world)
    out.write_text('\n'.join(lines), encoding='utf-8')
    mtl = []
    for name, hexc in colours.items():
        r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5))
        mtl += [f'newmtl {name}', f'Kd {r:.3f} {g:.3f} {b:.3f}']
    out.with_suffix('.mtl').write_text('\n'.join(mtl), encoding='utf-8')
    print(out, base - 1, 'vertices')


if __name__ == '__main__':
    main()
