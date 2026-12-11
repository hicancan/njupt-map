"""Eighth-metre finished tops for declared passages and optional road grading."""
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

from .grade_mesh import mesh_shape, write_mesh
from .grade_seams import DRY_FINISHES, solve_fields
from .entry_approach import entrance_columns
from .passage_grade import passage_columns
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


def experiment_cells(spec, root, header, grid, p, raw):
    """Preserve the separately tested fractional road scope."""
    if (spec.get('version')!=1 or not 0<spec['blend_m']<spec['outer_half_width_m']
            or not set(spec['surfaces'])<=DRY_FINISHES):
        raise ValueError('invalid finished grade experiment scope')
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

    return cells


def plan(root, mod, header, spec=None):
    root,mod=Path(root),Path(mod)
    layers=load_layers(root,names=('campuses','terrain','buildings','building_forms','sports'))
    o=origin_of(layers)
    grid=Grid(header['x0'],header['z0'],header['w'],header['h'])
    p=read_planes(mod/'campus.bin',grid.width,grid.height)
    g=p['ground']
    landmark=json.loads((mod/'landmarks.json').read_bytes())
    mounts = [a['pos'] for s in landmark['subjects'] for a in s['parts']]
    reserved = landmark['solid'] + mounts
    # Pre-hotfix source packs can carry interior base runs. Clearance uses
    # the actual shell base, not just the outer column interval.
    shell = p['base'].copy()
    for z,x0,x1,y in json.loads((mod/'interiors.json').read_bytes())['bases']:
        shell[z-grid.z0,x0-grid.x0:x1-grid.x0+1] = y
    raw,_,_=terrain(layers,grid,lambda f:project_local(shape(f['geometry']),o))
    passages=passage_columns(root,layers,o,grid,{**p,'base':shell,'ids':header['building_ids']},raw,
                              landmark['solid'],mounts)
    facility=json.loads((mod/'facilities.json').read_bytes())
    v=json.loads((mod/'vegetation.json').read_bytes())
    frozen={(x,z) for x,_,z,*_ in reserved + v['anchors']}
    frozen.update((x,z) for rows in facility['tiles'].values() for x,_,z,k in rows
                  if not facility['names'][k-1].startswith('ink_'))
    entries, ramps=entrance_columns(root,mod,layers,o,grid,p,raw,frozen)
    optional=experiment_cells(spec,root,header,grid,p,raw) if spec is not None else {}
    cells={}
    for section in (passages,entries,optional):
        if cells.keys() & section.keys():
            raise ValueError('overlapping supported ground changes')
        cells.update(section)
    if not cells:
        return None

    # Do not change the support of unrelated facilities. Ground paint
    # is moved from the old node onto the new surface, not discarded.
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
    if any((x,z) in optional for x,_,z,*_ in reserved + v['anchors']):
        raise ValueError('unhandled fractional grade landmark/tree support')
    if any((x,z) in passages for x,_,z,*_ in v['anchors']):
        raise ValueError('declared passage overlaps a tree support')
    if ink:
        (mod/'facilities.json').write_text(json.dumps(facility,separators=(',',':'))+'\n',
                                          encoding='utf-8', newline='\n')
    mats=json.loads((mod/'materials.json').read_bytes())
    rgb=paint_rgb(root)
    keys={}
    out=[]
    for (x,z),(top,s) in sorted(cells.items()):
        ramp=ramps.get((x,z))
        if ramp is not None:
            values, sides=ramp
            if len(set(values)) == 1 and values[0]%4 == 0:
                top=values[0]//4
                ramp=None
        if ramp is None:
            y,h=voxel(top)
        else:
            y, rel, mesh=mesh_shape(values, sides)
            h=8 # Only legacy caps read the flat height slot.
        paint=ink.get((x,z),0)
        ii,jj=x-grid.x0,z-grid.z0
        if ramp is None and y==g[jj,ii] and h==8 and paint==0: continue
        name=f'fgr_{s}_{h}_{paint:04x}' if ramp is None else f'fgrm_{s}_{mesh[13:]}_{paint:04x}'
        if name not in keys:
            texture=mats['materials'][mats['ground'][SURFACES[s]]]['texture']
            top_texture=f'campus_fgr_{s}_{paint:04x}.png' if paint else texture
            target=mod/'textures'/top_texture
            if paint and not target.exists():
                with Image.open(mod/'textures'/texture) as source:
                    ink_texture(source.convert('RGB'),paint,rgb).save(target)
            keys[name]=[s,h,texture,top_texture]
            if ramp is not None:
                model=mod/'models'/f'{mesh}.obj'
                if not model.exists():
                    write_mesh(model, rel, sides)
                keys[name].extend([mesh,rel])
        out.append([x,z,y,name])
    report={'schema':'finished-grade-feasibility/1','units_per_m':UNITS,'nodes':keys,'columns':out}
    (mod/'finished.json').write_text(json.dumps(report,separators=(',',':'))+'\n',
                                     encoding='utf-8', newline='\n')
    return report
