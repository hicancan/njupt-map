"""West entrance proportion study in local metres; not a world-pack input."""
import json
import sys
from pathlib import Path
import bpy
from mathutils import Vector
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()
scene=bpy.context.scene
def material(name,rgb,metal=0,rough=.78):
 m=bpy.data.materials.new(name); m.diffuse_color=(*rgb,1); m.use_nodes=True
 p=m.node_tree.nodes.get("Principled BSDF"); p.inputs["Base Color"].default_value=(*rgb,1); p.inputs["Metallic"].default_value=metal; p.inputs["Roughness"].default_value=rough
 return m
ROOT = Path(__file__).resolve().parents[2]
palette = json.loads((ROOT / 'twin/vocabulary/materials.json').read_text())
roles = {
    'tile': 'tile-white', 'edge': 'concrete-light', 'recess': 'stone-dark-grey',
    'frame': 'facade-oxide-orange', 'glass': 'glass-dark', 'glass-block': 'glass-blue',
    'roofglass': 'sport-apron', 'steel': 'paint-navy', 'sash': 'alu-grey',
    'granite': 'granite-grey', 'ground': 'paving-grey', 'seam': 'stone-dark-grey',
    'green': 'foliage', 'green-dark': 'grass', 'wood': 'bark',
}

def linear(channel):
    return channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4

def use_shared_material(spec):
    srgb = bytes.fromhex(spec['base_color'][1:])
    return tuple(linear(c / 255) for c in srgb)

m = {}
for role, key in roles.items():
    spec = palette[key]
    m[role] = material(key, use_shared_material(spec), spec['metallic'], spec['roughness'])
# Preview the observed split between blue-green panes and the dark rib metal.
# This is only a study material; it is not a new game/three-dimensional map token.
p = m['roofglass'].node_tree.nodes.get('Principled BSDF')
p.inputs['Transmission Weight'].default_value = .68
p.inputs['Roughness'].default_value = .24
p.inputs['IOR'].default_value = 1.43
def box(name, loc, size, key):
 bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
 o=bpy.context.object; o.name=name; o.dimensions=size; o.data.materials.append(m[key]); return o
def strut(name,a,b,side,key):
 o=box(name,(Vector(a)+Vector(b))*.5,(side,side,(Vector(b)-Vector(a)).length),key)
 o.rotation_euler=(Vector(b)-Vector(a)).to_track_quat('Z','Y').to_euler()
# The pale deep piers and two shaded horizontal bands read from far away.
box('back wall',(0,.50,6.12),(29,1.1,12.24),'tile')
for s in (-1,1):
 box('visible wing',(s*8.65,-.05,4.42),(11.70,.84,8.84),'tile')
 for x in [4.67,7.78,11.9]:
  box('tiled square pier',(s*x,-.63,5.77),(.55,.85,11.54),'tile')
 for z in [2.42,5.86]:
  box('glass block panel',(s*6.13,-.49,z),(1.52,.05,2.08),'glass-block')
  for i in range(1,7):
   box('panel vertical mortar',(s*6.13-0.76+i*1.52/7,-.528,z),(.024,.018,2.08),'edge')
  for i in range(1,9):
   box('panel horizontal mortar',(s*6.13,-.528,z-1.04+i*2.08/9),(1.52,.016,.021),'edge')
 for x in [9.8,13.2]:
  box('dark wing glazing',(s*x,-.491,5.8),(2.22,.065,2.38),'glass')
  for a in [-.72,0,.72]:
   box('wing mullion',(s*x+a,-.54,5.8),(.065,.066,2.38),'steel')
for z,y,d,h in [(8.85,-.53,.82,.30),(9.76,-.58,.93,.31),(11.62,-.62,1.06,.39)]:
 box('deep horizontal fin',(0,y,z),(29,d,h),'tile')
box('roof edge',(0,.0,12.24),(29,1.40,.7),'tile')
# Threshold: recessed glazing and orange frame, not a large imagined sign.
box('recess ceiling',(0,-.06,8.20),(8.8,1.22,.3),'recess')
box('recessed glazing',(0,-.085,3.44),(4.03,.05,5.64),'glass')
for s in (-1,1):
 box('orange portal jamb',(2.15*s,-.19,3.60),(.26,.29,5.96),'frame')
box('orange portal lintel',(0,-.19,6.64),(4.55,.30,.30),'frame')
for x in [-1.98,-1.32,-.66,0,.66,1.32,1.98]:
 box('door sash',(x,-.16,2.46),(.056,.09,3.7),'sash')
for z in [4.26,4.99,5.75]:
 box('portal transom',(0,-.16,z),(4.08,.094,.075),'sash')
# Column-free glass canopy, drawn as individual panes between the ribs.
for i in range(5):
 box('canopy pane',(0,-.36-(i+.5)*.73,4.82),(6.65,.71,.052),'roofglass')
for i in range(6):
 box('canopy rib',(0,-.36-i*.73,4.72),(6.83,.09,.20),'steel')
for x in [-3.34,3.34]:
 box('canopy perimeter',(x,-2.185,4.76),(.11,3.75,.23),'steel')
 strut('diagonal canopy hanger',(x,-3.79,4.83),(x,-.44,7.10),.065,'sash')
# A shallow broad stair; grey forecourt remains deliberately empty.
for i in range(4):
 toe=-3.03+i*.34
 box('continuous stair tread',(0,(toe+.18)*.5,(i+1)*.08),(16.4,.18-toe,(i+1)*.16),'granite')
box('entrance paving',(0,-13,-.13),(47,28,.25),'ground')
box('narrow paving joint',(0,-7.62,.003),(38,.32,.014),'seam')
for s in (-1,1):
 box('planter edge',(s*10.1,-2.4,.21),(3.38,.71,.42),'granite')
 box('quiet hedge',(s*10.1,-2.4,.51),(3.1,.63,.34),'green-dark')
 x=s*11.5
 box('trunk',(x,-3,1.7),(.32,.34,3.40),'wood')
 for pos,d in [((x,-3,4.7),(2.5,2.35,2.1)),((x-.8,-2.6,4),(1.85,1.7,1.5)),((x+.9,-2.7,4.15),(1.6,1.7,1.4))]:
  bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1, location=pos); o=bpy.context.object;o.dimensions=d;o.data.materials.append(m['green'])
bpy.ops.object.camera_add(location=(.2,-18.3,1.68)); cam=bpy.context.object
cam.rotation_euler=(Vector((0,-.4,4.4))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.lens=23; scene.camera=cam
bpy.ops.object.light_add(type='SUN',location=(1,0,10)); sun=bpy.context.object; sun.rotation_euler=(.46,-.53,-.28); sun.data.energy=2.0; sun.data.angle=.23
scene.world.use_nodes=True; scene.world.node_tree.nodes.get('Background').inputs['Color'].default_value=(.62,.72,.81,1); scene.world.node_tree.nodes.get('Background').inputs['Strength'].default_value=.48
scene.render.engine='CYCLES'; scene.cycles.samples=40; scene.cycles.use_denoising=False; scene.render.threads_mode='FIXED'; scene.render.threads=3
scene.render.resolution_x=900; scene.render.resolution_y=700; scene.render.resolution_percentage=100
scene.view_settings.view_transform='AgX'
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
out = Path(args[0]) if args else ROOT / 'build/review/south-canteen'
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out/'entrance-study.blend'))
scene.render.filepath=str(out/'entrance-study.png'); bpy.ops.render.render(write_still=True)
