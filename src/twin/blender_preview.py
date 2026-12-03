"""Review the actual binary (materials, baked AO, placement, LOD replacement) on a CPU.

blender -b -t 4 -P src/twin/blender_preview.py -- --dir build/twin --building 仙林/教3 --out /tmp/jiao3.png

--eye and --aim are offsets in campus metres (east, north, up) from the chosen building centre;
--eager-only renders the first frame. --camera reads calibrated ENU pose/intrinsics.
--silhouette with --camera renders only the selected building(s) on transparent
background at native resolution for src.twin.compare. No video pixels are used.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.twin.pack import COARSE, read_section
from src.twin.camera_profile import excluded_material_ids, load as load_camera, target


def read_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dir', type=Path, default=Path('build/twin'))
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--building', default='仙林/教3')
    p.add_argument('--eye', nargs=3, type=float, default=[135., -205., 112.])
    p.add_argument('--aim', nargs=3, type=float, default=[0., 0., 8.])
    p.add_argument('--radius', type=float, default=240.)
    p.add_argument('--size', nargs=2, type=int, metavar=('WIDTH', 'HEIGHT'))
    p.add_argument('--camera', type=Path, help='registered ENU camera JSON')
    p.add_argument('--silhouette', action='store_true', help='isolated building mask (requires --camera)')
    p.add_argument('--score-set', type=Path, help='external annotation and semantic ID rules')
    p.add_argument('--samples', type=int, default=32)
    p.add_argument('--eager-only', action='store_true')
    return p.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])


def make_material(entry):
    mat = bpy.data.materials.new(entry['id'])
    mat.use_nodes = True
    rgb = [int(entry['base_color'][i:i+2], 16) / 255. for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb] + [1.]
    nt = mat.node_tree
    shader = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Roughness'].default_value = entry['roughness']
    shader.inputs['Metallic'].default_value = entry['metallic']
    tint = nt.nodes.new('ShaderNodeMixRGB')
    tint.blend_type = 'MULTIPLY'
    tint.inputs[0].default_value = 1.
    tint.inputs[1].default_value = linear
    ao = nt.nodes.new('ShaderNodeVertexColor')
    ao.layer_name = 'ao'
    nt.links.new(ao.outputs['Color'], tint.inputs[2])
    nt.links.new(tint.outputs[0], shader.inputs['Base Color'])
    return mat


def render(args):
    if args.score_set and not args.silhouette:
        raise ValueError('--score-set only applies to semantic silhouettes')
    observation = load_camera(args.camera, args.score_set) if args.camera else None
    if args.silhouette and not observation:
        raise ValueError('--silhouette requires --camera')
    native_size = (observation['width'], observation['height']) if observation else None
    size = args.size or native_size or (960, 540)
    if native_size and size[0] * native_size[1] != size[1] * native_size[0]:
        raise ValueError('calibrated camera requires native aspect ratio')
    if args.silhouette and tuple(size) != native_size:
        raise ValueError('silhouette metrics require native resolution')
    manifest = json.loads((args.dir / 'manifest.json').read_bytes())
    blob = (args.dir / manifest['pack']).read_bytes()
    section = lambda r: read_section(blob[r['offset']:r['offset']+r['length']])
    eager = section(manifest['eager'])
    p_count = manifest['palette']['count']
    targets = ({manifest['buildings'].index(name) for name in target(observation)['buildings']}
               if args.silhouette else None)
    excluded = excluded_material_ids(observation, manifest) if targets else set()
    bid = min(targets) if targets else manifest['buildings'].index(args.building)
    here = next(r for r in eager[3] if r[8] == bid and r[10] & COARSE)
    origin = np.array(here[:2])
    chunks = [] if args.eager_only else manifest['chunks']
    detailed = {i for c in chunks for i in c['buildings']}
    sections = [section(manifest['palette']), eager] + [section(c) for c in chunks]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mats = [make_material(m) for m in manifest['materials']]
    meshes, bounds = {}, {}

    def buffers(si, mi):
        table, vbuf, ibuf, _ = sections[si]
        fv, nv, fi, ni, scale, mat, _ = table[mi]
        v = vbuf[fv:fv+nv]
        return v['p'].astype(np.float32) * scale, v['ao'], ibuf[fi:fi+ni].reshape(-1, 3), mat

    for si, data in enumerate(sections):
        if si == 0:
            continue
        for row in data[3]:
            x, y, z, qx, qy, qz, qw, ref, building, _, flags, _ = row
            if targets is not None and building not in targets:
                continue
            if si == 1 and flags & COARSE and building in detailed:
                continue
            key = (si, ref - p_count) if ref >= p_count else (0, ref)
            if sections[key[0]][0][key[1]][5] in excluded:
                continue
            if key not in bounds:
                coords = buffers(*key)[0]
                bounds[key] = float(np.linalg.norm(coords[:, :2], axis=1).max())
            if targets is None and np.linalg.norm(np.array([x, y]) - origin) > args.radius + bounds[key]:
                continue
            if key not in meshes:
                positions, visibility, faces, mat = buffers(*key)
                mesh = bpy.data.meshes.new(f's{key[0]}-m{key[1]}')
                mesh.from_pydata(positions.tolist(), [], faces.tolist())
                mesh.materials.append(mats[mat])
                rgba = np.ones((len(positions), 4), dtype=np.float32)
                rgba[:, :3] = visibility[:, None] / 255.
                attr = mesh.color_attributes.new('ao', 'FLOAT_COLOR', 'POINT')
                attr.data.foreach_set('color', rgba.ravel())
                mesh.update()
                meshes[key] = mesh
            obj = bpy.data.objects.new(meshes[key].name, meshes[key])
            scene.collection.objects.link(obj)
            obj.location = (x-origin[0], y-origin[1], z)
            obj.rotation_mode = 'QUATERNION'
            obj.rotation_quaternion = [v / 32767. for v in (qw, qx, qy, qz)]
            obj.rotation_quaternion.normalize()

    scene.world = bpy.data.worlds.new('Daylight')
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = (.65, .76, .93, 1.)
    bg.inputs['Strength'].default_value = .6
    bpy.ops.object.light_add(type='SUN', rotation=(.55, -.55, -.42))
    bpy.context.object.data.energy = 3.
    bpy.context.object.data.angle = .045
    bpy.ops.object.camera_add(location=args.eye)
    camera = bpy.context.object
    camera.rotation_euler = (Vector(args.aim)-camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = 37.
    if observation:
        east, north, height = observation['position']
        camera.location = (east-origin[0], north-origin[1], height)
        x, y, z, w = observation['quaternion']
        camera.rotation_mode = 'QUATERNION'
        camera.rotation_quaternion = (w, x, y, z)
        camera.data.sensor_fit = 'VERTICAL'
        camera.data.lens = camera.data.sensor_height / (2*np.tan(np.radians(observation['fov_v_deg'])/2))
    if args.silhouette:
        scene.render.film_transparent = True
        scene.render.image_settings.color_mode = 'RGBA'
        # Geometry alpha yields a simple semantic ID pass independent of albedo,
        # shadows and environmental lighting.
        scene.render.filter_size = .01

    camera.data.clip_end = max(2000., args.radius * 3.)
    scene.camera = camera
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = False
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    args.out.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(args.out.resolve())
    scene.render.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render(read_args())
