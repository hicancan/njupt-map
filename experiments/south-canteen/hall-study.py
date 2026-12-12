"""South Canteen: an entrance-level section, not a floor plan or pack input.

Run from repo root:
blender -b -t 3 --python experiments/south-canteen/hall-study.py -- build/review/south-canteen
No images, fonts, video data, external objects, or per-stall names required.
"""
import json
from collections import defaultdict
from pathlib import Path
import sys

import bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
out = Path(args[0] if args else 'build/review/south-canteen')
out.mkdir(exist_ok=True, parents=True)
palette = json.loads(Path('twin/vocabulary/materials.json').read_text(encoding='utf-8'))
materials = {}


def colour(hex_code):
    rgb = (c / 255 for c in bytes.fromhex(hex_code.lstrip('#')))
    return tuple(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in rgb)


def mat(key, token, rough=.55, light=0, glass=0):
    # The extra swatches are local modelling aids, not renderer overrides.
    rgb = colour(token if token.startswith('#') else palette[token]['base_color'])
    material = bpy.data.materials.new(key)
    material.diffuse_color = (*rgb, 1)
    material.use_nodes = True
    tree = material.node_tree
    p = tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (*rgb, 1)
    p.inputs['Roughness'].default_value = rough
    if light:
        p.inputs['Emission Color'].default_value = (*rgb, 1)
        p.inputs['Emission Strength'].default_value = light
    if glass:
        t = tree.nodes.new('ShaderNodeBsdfTransparent')
        m = tree.nodes.new('ShaderNodeMixShader')
        m.inputs[0].default_value = glass
        tree.links.new(p.outputs[0], m.inputs[1])
        tree.links.new(t.outputs[0], m.inputs[2])
        tree.links.new(m.outputs[0], tree.nodes.get('Material Output').inputs[0])
    materials[key] = material


mat('light-floor', 'tile-white', .29)
mat('grey-floor', '#9E9B98', .35)
mat('stripe', 'stone-dark-grey', .4)
mat('wood', '#DBB17A')
mat('light-wood', '#E6C8A1')
mat('column', '#CCA879')
mat('metal', 'alu-grey', .3)
mat('white', 'road-marking-white')
mat('louver', '#533423')
mat('dark', '#272022')
mat('upright', '#452C27')
mat('terracotta', 'facade-oxide-orange')
mat('cool-glass', '#99C5CE', .16, glass=.83)
mat('edge', '#FFF1CA', light=2)
mat('tube', '#F8FDFF', light=7)
mat('white-panel', '#F0FAFF', light=1.4)
mat('coral', '#E55065', light=.9)
mat('blue', '#20A2BF', light=.9)
mat('red', 'lacquer-vermilion', light=1)
mat('gold', '#ECB25C', light=.85)
mat('leaf', 'foliage')
mat('prep', '#D6E5DE')
mat('display', 'paint-navy')
mat('green', 'sport-apron')
mat('blackboard', '#0A2429')
chunks = defaultdict(lambda: ([], []))


def box(key, centre, size):
    verts, faces = chunks[key]
    start = len(verts)
    for i in range(8):
        verts.append(tuple(c + (s / 2 if i & (1 << k) else -s / 2)
                           for k, (c, s) in enumerate(zip(centre, size))))
    for ring in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4),
                 (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
        faces.append(tuple(start + j for j in ring))


# The cut stops at the nearest stretch of service counter and furniture.
# X is along the row. Y runs from the entry towards the counter. Dimensions
# below, including height, repetition and widths, are visual estimates only.
box('light-floor', (0, -2.65, -.07), (19.2, 9.3, .14))
box('grey-floor', (0, 4.55, -.07), (19.2, 5.1, .14))
for x in (-1.22, 1.22):
    box('stripe', (x, -2.68, .003), (.065, 9.25, .006))
box('stripe', (0, 1.94, .003), (19.2, .12, .006))
box('prep', (0, 7, 1.8), (19.2, .2, 3.6))
for x in (-9.6, 9.6):
    box('white', (x, -.1, 1.79), (.1, 14.4, 3.58))
box('dark', (0, -.1, 3.66), (19.2, 14.4, .10))
for n in range(151):
    box('louver', ((n - 75) * .127, -.1, 3.54), (.064, 14.4, .13))
for y in (-5.8, -3.05, -.30, 2.45, 6.10):
    for x in (-8, -5.1, -2.2, .7, 3.6, 6.5):
        box('tube', (x, y, 3.449), (.089, 1.58, .038))
for y in (-4.93, .72):
    box('white', (0, y, 3.42), (19.1, .26, .15))
    for x in (-7.45, -3.53, 3.53, 7.45):
        box('white', (x, y, 3.285), (1.38, 1.38, .16))
        box('column', (x, y, 3.155), (.89, .89, .10))
        box('column', (x, y, 1.57), (.61, .61, 3.14))
        box('stripe', (x, y, .13), (.635, .635, .26))
        for dx in (-.241, .241):
            box('edge', (x + dx, y - .310, 1.674), (.018, .014, 2.806))

# BV1j8UsBSEpk 00:18–00:42 + BV1AM4y1j7FK 01:00–01:20.
# No stall count claimed. Repeated spans stand in for the visible frontage.
box('stripe', (0, 4.74, .09), (19.1, .77, .18))
box('terracotta', (0, 4.70, .49), (19.1, .80, .79))
box('edge', (0, 4.283, .878), (19.1, .035, .022))
box('white', (0, 4.70, .932), (19.1, .975, .09))
box('dark', (0, 4.76, 2.92), (19.10, .41, 1.18))
box('white', (0, 4.455, 3.416), (19.10, 1.25, .11))
box('metal', (0, 6.3, .468), (19.10, .86, .936))
box('upright', (0, 4.648, 1.546), (19.1, .067, .053))
for i in range(9):
    box('upright', ((i - 4) * 2.37, 4.675, 1.66), (.154, .205, 1.41))
for i, colour_key in enumerate(('blue', 'red', 'gold', 'dark', 'coral', 'blue', 'red', 'gold')):
    x = (i - 3.5) * 2.37
    box('cool-glass', (x, 4.691, 1.946), (2.23, .015, .75))
    box('white-panel', (x, 4.53, 2.576), (2.33, .087, .43))
    box(colour_key, (x, 4.52, 3.04), (1.99, .10, .416))
    # Original abstract steam-and-bowl mark and menu blocks: no invented shop names.
    for j in range(3):
        box('white-panel', (x, 4.459, 2.971 + j * .036), (.210 + j * .085, .009, .036))
    for dx in (-.07, 0, .07):
        box('white-panel', (x + dx, 4.459, 3.133), (.021, .009, .075))
    for j in range(3):
        sx = x - .81 + j * .756
        box(('terracotta', 'leaf', 'gold')[(i + j) % 3], (sx, 4.475, 2.576), (.174, .018, .167))
        for z, length in ((2.65, .34), (2.574, .294), (2.498, .36)):
            box('stripe', (sx + .307, 4.475, z), (length, .015, .021))
    # Counter terminals, serving trays and a subdued tiled prep wall behind glass.
    box('metal', (x - .73, 4.43, 1.015), (.28, .235, .069))
    box('display', (x - .73, 4.446, 1.139), (.248, .085, .20))
    box('green', (x - .73, 4.399, 1.145), (.21, .014, .152))
    for j in range(3):
        box('metal', (x + j * .337, 4.90, 1.035), (.31, .368, .11))
        box('dark', (x + j * .337, 4.90, 1.090), (.266, .319, .009))
    box('white', (x, 6.44, 2.085), (2.25, .9, .085))
    box('tube', (x, 6.04, 2.03), (1.23, .04, .02))


def chair(x, y, direction):
    box('wood', (x, y, .458), (.442, .438, .055))
    for u in (-.172, .172):
        for v in (-.169, .169):
            box('wood', (x + u, y + v, .215), (.045, .043, .43))
    for i in range(-3, 4):
        box('wood', (x + i * .064, y + direction * .199, .651), (.029, .038, .365))
    box('wood', (x, y + direction * .203, .847), (.472, .063, .078))


for row in (-5.15, -2.42, .31):
    for x in (-8.54, -6.31, -4.61, -2.345, 2.345, 4.61, 6.31, 8.54):
        box('light-wood', (x, row, .757), (1.46, .795, .061))
        for s in (-1, 1):
            for t in (-1, 1):
                box('wood', (x + s * .635, row + t * .307, .368), (.056, .055, .736))
                chair(x + s * .348, row + t * .60, t)

for key, (vertices, faces) in chunks.items():
    mesh = bpy.data.meshes.new(key)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(materials[key])
    obj = bpy.data.objects.new(key, mesh)
    scene.collection.objects.link(obj)

scene.world = bpy.data.worlds.new('Neutral daylight')
scene.world.color = (.45, .53, .63)


def light(position, target, size, watts, tint=(1, .96, .90)):
    data = bpy.data.lights.new('Bounce', type='AREA')
    data.shape = 'RECTANGLE'
    data.size = size
    data.size_y = size * .68
    data.energy = watts
    data.color = tint
    obj = bpy.data.objects.new('Bounce', data)
    scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


for y in (-3.15, 2.0, 5.775):
    for x in (-6, 0, 6):
        light((x, y, 3.21), (x, y, 0), 4.4, 195)
light((0, -7.25, 1.8), (0, 2, 1.2), 8, 450, (.84, .93, 1))

bpy.ops.object.camera_add()
cam = bpy.context.object
scene.camera = cam
scene.render.engine = 'CYCLES'
scene.cycles.samples = 42
scene.cycles.max_bounces = 3
scene.cycles.use_denoising = False
scene.render.threads_mode = 'FIXED'
scene.render.threads = 3
scene.render.resolution_x = 1040
scene.render.resolution_y = 630
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = 'AgX'
for name, position, target, lens in (
    ('hall-entry', (0, -6.85, 1.6), (0, 3.05, 1.55), 22),
    ('hall-counter', (-6.81, 1.685, 1.62), (0, 4.7, 1.65), 23),
):
    cam.location = position
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens
    scene.render.filepath = str((out / (name + '.png')).resolve())
    bpy.ops.render.render(write_still=True)
