"""Opt-in eighth-metre finished top. No new source grades or topology."""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from shapely import distance, points
from shapely.geometry import LineString, shape

from src.map.authored import origin_of, load_layers, project_local
from src.map.road_markings import paint_rgb
from .columns import terrain
from .format import MISSING, SURFACES, read_planes
from .grid import Grid

from .grade_seams import DRY_FINISHES, solve_fields
UNITS = 8


def target_tops(legacy, raw, weight):
    """Signed eighths; +1/2 transforms grade-centred grid into engine top."""
    return np.rint(UNITS * (.5 + legacy + (raw-legacy)*weight)).astype(np.int32)


def voxel(top_q):
    """Return ground-node centre and filled eighths (8 = full)."""
    return (int(top_q)-5)//8+1, (int(top_q)-5)%8+1


def ink_texture(base, mask, rgb):
    img=base.copy()
    n=img.width
    assert img.size==(n,n) and n%4==0
    p=n//4
    for bit in range(16):
        if mask & (1<<bit):
            v,u=divmod(bit,4)
            # Luanti's +Y face texture: U grows with +X, V grows with -Z.
            img.paste(rgb,(u*p,(3-v)*p,(u+1)*p,(4-v)*p))
    return img


def plan(root, mod, header, spec):
    root,mod=Path(root),Path(mod)
    if (spec.get('version')!=1 or not 0<spec['blend_m']<spec['outer_half_width_m']
            or not set(spec['surfaces'])<=DRY_FINISHES):
        raise ValueError('invalid finished grade experiment scope')
    layers=load_layers(root,names=('campuses','terrain'))
    o=origin_of(layers)
    grid=Grid(header['x0'],header['z0'],header['w'],header['h'])
    p=read_planes(mod/'campus.bin',grid.width,grid.height)
    g=p['ground']
    route=LineString(spec['route_xz'])
    xmin,zmin,xmax,zmax=route.buffer(spec['outer_half_width_m']).bounds
    xi=np.flatnonzero((grid.xs>=xmin)&(grid.xs<=xmax))
    zi=np.flatnonzero((grid.zs>=zmin)&(grid.zs<=zmax))
    J,I=np.meshgrid(zi,xi,indexing='ij')
    dv=distance(points(np.broadcast_to(grid.xs[I],I.shape),grid.zs[J]),route)
    w=np.clip((spec['outer_half_width_m']-dv)/spec['blend_m'],0,1)
    w=w*w*(3-2*w)
    if not w.any(): raise ValueError('empty finished grade domain')
    raw,_,_=terrain(layers,grid,lambda f:project_local(shape(f['geometry']),o))
    elig=(p['building'][J,I]==0) & (p['water'][J,I]==MISSING) & np.isin(
        p['surf'][J,I],[SURFACES.index(t) for t in spec['surfaces']])
    mask = (w>0) & elig
    q=target_tops(g[J,I],raw[J,I],w)
    cells={(grid.x0+int(i),grid.z0+int(j)):[int(t),int(p['surf'][j,i])] for j,i,t in zip(J[mask],I[mask],q[mask],strict=True)}
    if spec.get("constraint") is not None:
        if spec["constraint"] != "fixed-boundary-eighths":
            raise ValueError("unknown finished grade boundary condition")
        summary, settled = solve_fields(header,p,spec,cross_edge_lock=True,root=root)
        if settled is None or set(settled)!=set(cells):
            raise ValueError("no feasible constrained finished grade: "+json.dumps(summary))
        for cell,top in settled.items(): cells[cell][0]=top

    # First iteration cannot fractional-anchor raised fixtures or spanning scenery.
    # Fail if any eligible scoped cell includes one; never move/drop a fixture.
    facility=json.loads((mod/'facilities.json').read_bytes())
    ink={}
    for tile,rows in facility['tiles'].items():
        keep=[]
        for x,y,z,ni in rows:
            if (x,z) not in cells:
                keep.append([x,y,z,ni]);continue
            name=facility['names'][ni-1]
            if not name.startswith('ink_'):
                raise ValueError(f'fractional support not implemented for {name} at {(x,z)}')
            if y!=g[z-grid.z0,x-grid.x0]+1: raise ValueError('non-ground paint')
            ink[x,z]=int(name[4:],16)
        facility['tiles'][tile]=keep
    l=json.loads((mod/'landmarks.json').read_bytes())
    other=[[r[0],r[2]] for r in l['solid']]
    other += [[r['pos'][0],r['pos'][2]] for s in l['subjects'] for r in s['parts']]
    v=json.loads((mod/'vegetation.json').read_bytes())
    other += [[a[0],a[2]] for a in v['anchors']]
    if any(tuple(p) in cells for p in other): raise ValueError('unhandled landmark/tree support')
    (mod/'facilities.json').write_text(json.dumps(facility,separators=(',',':'))+'\n',
                                      encoding='utf-8', newline='\n')
    mats=json.loads((mod/'materials.json').read_bytes())
    rgb=paint_rgb(root)
    keys={}
    out=[]
    for (x,z),(top,s) in sorted(cells.items()):
        y,h=voxel(top)
        paint=ink.get((x,z),0)
        ii,jj=x-grid.x0,z-grid.z0
        if y==g[jj,ii] and h==8 and paint==0: continue
        name=f'fgr_{s}_{h}_{paint:04x}'
        if name not in keys:
            texture=mats['materials'][mats['ground'][SURFACES[s]]]['texture']
            top_texture=f'campus_fgr_{s}_{paint:04x}.png' if paint else texture
            target=mod/'textures'/top_texture
            if paint and not target.exists():
                with Image.open(mod/'textures'/texture) as source:
                    ink_texture(source.convert('RGB'),paint,rgb).save(target)
            keys[name]=[s,h,texture,top_texture]
        out.append([x,z,y,name])
    report={'schema':'finished-grade-feasibility/1','units_per_m':UNITS,'nodes':keys,'columns':out}
    (mod/'finished.json').write_text(json.dumps(report,separators=(',',':'))+'\n',
                                     encoding='utf-8', newline='\n')
    return report
