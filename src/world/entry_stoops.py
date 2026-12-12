"""Snap authored steps to eighth-metre pieces of the existing dry finished surface."""
from hashlib import sha256
from itertools import groupby
import json
import math

import numpy as np

from shapely.geometry import box

from src.map.authored import load_layers, project_local
from src.map.entry_stoops import entry_stoops
from .format import MISSING, SURFACES, read_planes


def tread_boxes(stair, x, z):
    """Join adjacent equal runs; drawing and walking both use these exact boxes."""
    boxes, active = [], {}
    for j in range(8):
        line = [8-round(8*stair.drop_m(*stair.uv(x+(i+.5)/8, z+(j+.5)/8)))
                for i in range(8)]
        start, previous, active = 0, active, {}
        for cap, group in groupby(line):
            end = start + len(list(group))
            key = start, end, cap
            if key in previous:
                bounds = previous[key]
                bounds[5] = (j+1)/8-.5
            else:
                bounds = [start/8-.5, -.5, j/8-.5, end/8-.5, cap/8-.5, (j+1)/8-.5]
                boxes.append(bounds)
            active[key] = bounds
            start = end
    return boxes


def finish_entry_stoops(root, mod, header):
    if not (root/"twin/landscape/entry-stoops.json").is_file():
        return
    layers = load_layers(root, names=("entrances", "surfaces"))
    path = mod/"finished.json"
    finished = json.loads(path.read_bytes())
    materials = json.loads((mod/"materials.json").read_bytes())
    fields = read_planes(mod/"campus.bin", header["w"], header["h"])
    occupied = {(x,z) for x,z,*_ in finished["columns"]}
    occupied.update((x,z) for x,_,z,*_ in json.loads((mod/"vegetation.json").read_bytes())["anchors"])
    paving = SURFACES.index("paving")

    def texture(key):
        return materials["materials"][key]["texture"]

    local = lambda geom: project_local(geom, header["origin_easting_northing"])
    for stair in entry_stoops(root, layers, local):
        s = stair.steps
        owner = header["building_ids"].index(stair.owner)
        levels, counts = np.unique(fields["ground"][fields["building"] == owner], return_counts=True)
        slab = int(levels[counts.argmax()])+1
        west,south,east,north = stair.paving.bounds
        for x in range(math.floor(west),math.ceil(east)):
            for z in range(math.floor(south),math.ceil(north)):
                boxes = tread_boxes(stair, x, z)
                cap = round(8*(max(b[4] for b in boxes)+.5))
                if cap == 8 and len(boxes) == 1:
                    continue
                j,i = z-header["z0"], x-header["x0"]
                if (not stair.paving.covers(box(x,z,x+1,z+1)) or (x,z) in occupied
                        or fields["water"][j,i] != MISSING
                        or fields["surf"][j,i] != paving or fields["building"][j,i]
                        or fields["ground"][j,i] != slab):
                    raise ValueError(f"{stair.key}: unsupported or occupied tread at {(x,z)}")
                _, v = stair.uv(x+.5, z+.5)
                if v < s["landing_m"] + s["count"]*s["run_m"]+.4:
                    top, side = texture(s["tread"]), texture(s["riser"])
                else:
                    top = side = texture(materials["ground"]["paving"])
                entry = [paving, cap, side, top]
                if len(boxes) > 1:
                    entry.append(boxes)
                key = "stoop_" + sha256(json.dumps(entry).encode()).hexdigest()[:16]
                finished["nodes"][key] = entry
                finished["columns"].append([x,z,slab,key])
                occupied.add((x,z))
    finished["columns"].sort(key=lambda p:p[:2])
    path.write_text(json.dumps(finished,separators=(",",":"))+"\n", encoding="utf8", newline="\n")
