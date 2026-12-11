"""Colour the top-down node dump: colour_node_dump.py <top.raw> <top.ids> <w> <h> <out.png>"""
import sys, numpy as np
from PIL import Image
raw, ids, w, h, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
a = np.frombuffer(open(raw, 'rb').read(), '<u2').reshape(h, w)
names = dict(l.split('=', 1) for l in open(ids).read().split('\n') if l)
col = {'campus:green': (110, 160, 80), 'default:dirt_with_grass': (110, 160, 80), 'default:leaves': (50, 110, 45), 'default:tree': (90, 70, 40), 'default:apple': (180, 30, 30),
       'default:water_source': (70, 120, 200), 'campus:asphalt': (60, 62, 65), 'campus:paving': (185, 182, 174), 'campus:path': (168, 162, 150),
       'campus:concrete': (201, 198, 191), 'campus:steps': (143, 141, 136), 'campus:slab': (156, 152, 144), 'campus:glass': (127, 169, 201)}
img = np.zeros((h, w, 3), np.uint8)
for k, n in names.items():
    img[a == int(k)] = col.get(n, (230, 120, 60) if n.startswith('campus:wall') else (255, 0, 255))
Image.fromarray(img).save(out)
print({n: int((a == int(k)).sum()) for k, n in names.items()})
