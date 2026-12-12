"""Compare native Luanti voxel readback to the shipped planting and render a north-up evidence PNG."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import zstandard

from src.world.format import ARRAYS


def audit(mod, save, out):
    h = json.loads((mod/"campus.json").read_bytes())
    v = json.loads((mod/"vegetation.json").read_bytes())
    raw = zstandard.ZstdDecompressor().decompress((mod/"campus.bin").read_bytes())
    arrays, off = [], 0
    for _, _, dtype in ARRAYS:
        a = np.frombuffer(raw, dtype, h["h"]*h["w"], off).reshape(h["h"],h["w"])
        arrays.append(a)
        off += a.nbytes
    ground, water, surface, building = arrays[:4]
    roi = json.loads((save/"vegetation-roi.json").read_bytes())
    x0,y0,z0 = (int(roi["lo"][axis]) for axis in "xyz")
    x1,y1,z1 = (int(roi["hi"][axis]) for axis in "xyz")
    dims = (1+y1-y0, 1+z1-z0, 1+x1-x0)
    actual = np.frombuffer((save/"vegetation-nodes.raw").read_bytes(), np.uint8).reshape(dims)
    expect = np.zeros(dims,np.uint8)
    palette = {"bark": 1, "foliage": 2, "foliage-autumn-gold": 3}
    path_index = h["surfaces"].index("path")
    # Bucket visitation is fixed in world coordinates, independent of chunk dimensions.
    for x,g,z,k,*_ in sorted(v["anchors"], key=lambda r: (r[2]//32, r[0]//32)):
        t = v["templates"][k-1]
        if not x0-t["reach"] <= x <= x1+t["reach"] or not z0-t["reach"] <= z <= z1+t["reach"]:
            continue
        for dx,dz,b,e,slot in t["spans"]:
            xx,zz = x+dx,z+dz
            if not (x0 <= xx <= x1 and z0 <= zz <= z1):
                continue
            i,j = xx-h["x0"],zz-h["z0"]
            canopy = surface[j,i] == path_index and slot == 2 and t["reach"] >= 5
            if building[j,i] or water[j,i] != -32768:
                continue
            if not canopy and surface[j,i] not in v["clear_surfaces"]:
                continue
            low = max(y0, g+b, int(ground[j,i])+(6 if canopy else 1))
            high = min(y1,g+e)
            if low <= high:
                col = expect[low-y0:high-y0+1,zz-z0,xx-x0]
                col[col == 0] = palette[t["materials"][slot-1]]
    diff = np.count_nonzero(expect != actual)
    # Inspect the native nodes independently. Leaves are solid for movement:
    # even matching geometry must not introduce a path trunk or a low canopy.
    s = np.s_[z0-h["z0"]:z1-h["z0"]+1, x0-h["x0"]:x1-h["x0"]+1]
    iy, iz, ix = np.nonzero((actual != 0) & (surface[s] == path_index))
    clearance = y0 + iy - ground[s][iz, ix] - 1
    if np.any(actual[iy, iz, ix] == 1) or np.any(clearance < 5):
        raise ValueError("vegetation probe: path trunk or canopy below five metres")
    stats = {"roi":roi, "tested_voxels":actual.size, "tree_voxels":int(np.count_nonzero(actual)),
             "path_canopy_voxels":len(iy), "path_canopy_columns":len(set(zip(ix, iz))),
             "path_headroom_min_m":int(clearance.min()) if len(iy) else None,
             "mismatches":int(diff), "nodes":dict(sorted(Counter(actual.ravel().tolist()).items()))}
    out.mkdir(parents=True, exist_ok=True)
    (out/"vegetation-native.json").write_text(json.dumps(stats,indent=2)+"\n",encoding="utf-8")
    # The ground is context from the archive; tree colours and heights here are engine readback.
    base = np.array([[172,183,150],[159,179,142],[194,187,171],[168,165,156],
                     [115,118,113],[182,175,154],[153,148,137],[118,160,177]], dtype=np.uint8)[surface[s]].copy()
    base[building[s]>0] = [205,196,178]
    tops = actual.shape[0]-1-np.argmax(actual[::-1]!=0,axis=0)
    zz,xx = np.indices(tops.shape)
    nodes = actual[tops,zz,xx]
    for i,color in [(1,(90,74,60)),(2,(76,107,52)),(3,(183,138,50))]:
        mask = nodes==i
        shading = np.clip(.86+.03*(tops-ground[s]+y0),.8,1.2)
        base[mask] = np.uint8(np.clip(shading[mask,None] * color,0,255))
    image = Image.fromarray(base[::-1]).resize((base.shape[1]*4,base.shape[0]*4),Image.Resampling.NEAREST)
    plate = Image.new("RGB",(image.width,image.height+52),"#FAFAF5")
    plate.paste(image,(0,52))
    d = ImageDraw.Draw(plate)
    d.text((10,5),f"XIANLIN  /  X {x0}..{x1}   Z {z0}..{z1}",fill="#243D31")
    d.text((10,20),f"Luanti node readback   |   {stats['tree_voxels']:,} tree voxels   |   {diff} mismatches",fill="#344B40")
    d.text((10,34),"North up   /   one cell = 1 m   /   ground from authored layers",fill="#536459")
    plate.save(out/"vegetation-native.png")
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("mod","save","out"):
        p.add_argument(arg,type=Path)
    args = p.parse_args()
    stats = audit(args.mod,args.save,args.out)
    print(json.dumps(stats,ensure_ascii=False))
    raise SystemExit(int(bool(stats["mismatches"] or not stats["tree_voxels"])))
