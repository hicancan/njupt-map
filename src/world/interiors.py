"""Voxel interiors on evidenced above-ground plates. No inferred outside doors or lifts."""
from collections import Counter, defaultdict
import json
from math import ceil, floor
from pathlib import Path

import numpy as np
from scipy import ndimage
from shapely.geometry import shape
from shapely.ops import unary_union
import zstandard

from src.map.authored import load_layers, origin_of, project_local
from src.map.openings import opening
from src.map.storey_levels import floor_index, storey_layout
from .format import read_planes
from .grid import Grid

VOID, COMMON, ROOM, WALL, DOOR_X, DOOR_Z, STAIR, WC, LIFT = range(9)
DIRS = ((0, 1), (1, 0), (0, -1), (-1, 0))  # (dz, dx)
LAYERS = ('campuses', 'buildings', 'building_forms', 'floor_plates', 'cores', 'rooms', 'room_doors')


def neighbour(a, dz, dx):
    """Read the adjacent cell with no wrap across raster edges."""
    out = np.zeros_like(a)
    h, w = a.shape
    if abs(dz) >= h or abs(dx) >= w:
        return out
    out[max(0,-dz):min(h,h-dz), max(0,-dx):min(w,w-dx)] = a[max(0,dz):min(h,h+dz), max(0,dx):min(w,w+dx)]
    return out


def connected_base(selected, owner, intervals):
    """Only join touching intervals to the topmost selected solid (never bridge clear space)."""
    base = selected.copy()
    for _ in range(len(intervals)):
        changed = False
        for mask, bottom, top in intervals:
            hit = mask & owner & (bottom < base) & (top >= base)
            if hit.any():
                base[hit] = bottom
                changed = True
        if not changed:
            break
    return base


def room_layout(plate, room_masks, core_masks, points, grid):
    """Leave a passable corridor-side and room-side witness for every generated doorway."""
    deck = np.where(plate, COMMON, VOID).astype('u1')
    for kind, mask in core_masks:
        deck[mask & plate] = {'stairs': STAIR, 'wc': WC, 'lift': LIFT}[kind]
    owners = np.zeros(plate.shape, 'i4')
    for i, (_, mask) in enumerate(room_masks, 1):
        owners[(owners == 0) & plate & mask] = i
    core = owners != 0
    for dz, dx in DIRS:
        core &= (neighbour(owners, dz, dx) == owners)
    deck[(owners != 0) & ~core] = WALL
    deck[core] = ROOM
    common = (deck == COMMON) | (deck == STAIR)
    labels, _ = ndimage.label(common)
    sizes = np.bincount(labels.ravel())
    doors, skipped = [], {}
    for i, (rid, _) in enumerate(room_masks, 1):
        mask = owners == i
        candidates = []
        center = ndimage.center_of_mass(mask) if mask.any() else (0, 0)
        for dz, dx in DIRS:
            adjacent = neighbour(labels, dz, dx)
            through = neighbour(core & mask, -dz, -dx)
            js, is_ = np.where(mask & ~core & (adjacent != 0) & through)
            for j, k in zip(js, is_, strict=True):
                candidates.append((int(j), int(k), dz, dx, int(sizes[adjacent[j,k]])))
        # An explicit point suppresses inference, even when closed, outside the
        # raster tolerance, or only a navigation label (no opening dimensions).
        reqs = points.get(rid)
        if not candidates:
            skipped[rid] = 'no supported room/corridor threshold'
            continue
        if reqs is None:
            reqs = [(None, None, None)]
        got = 0
        for point, desc, did in reqs:
            if point is not None and (desc is None or desc.get('closed', False) or desc['width_m'] < .75):
                continue
            pool = candidates
            if point is not None:
                cz, cx = point.y-grid.z0-.5, point.x-grid.x0-.5
                pool = [v for v in pool if (v[0]-cz)**2+(v[1]-cx)**2 <= 1.5**2]
                score = lambda v: ((v[0]-cz)**2+(v[1]-cx)**2, -v[4], v[:4])
            else:
                cz, cx = center
                score = lambda v: (-v[4], (v[0]-cz)**2+(v[1]-cx)**2, v[:4])
            if not pool:
                continue
            j, k, dz, dx, _ = min(pool, key=score)
            deck[j,k] = DOOR_X if dx else DOOR_Z
            doors.append(dict(room=rid, x=grid.x0+k, z=grid.z0+j, dx=dx, dz=dz,
                              source='authored' if did else 'inferred', **({'id':did} if did else {})))
            got += 1
        if not got:
            skipped[rid] = 'no passable authored opening at supported threshold'
    return deck, doors, skipped


def choose_run(overlap, free_lo, free_hi, rise):
    """Fit two half-block treads per metre of rise, bounded by real landings."""
    # free_* excludes earlier flights so an arriving actor never steps into a hole.
    for dz, dx in DIRS:
        valid = overlap & free_lo & free_hi
        # At least one full horizontal metre on each landing, and a way off it.
        for step in range(-1, rise+1):
            valid &= neighbour(overlap & free_lo & free_hi, dz*step, dx*step)
        landable = []
        js, ks = np.where(valid)
        for j,k in zip(js,ks,strict=True):
            # Disallow dead-end side: require another clear cell besides the tread.
            def side(j,k,a,b,free):
                return any(0 <= j+v < free.shape[0] and 0 <= k+w < free.shape[1]
                           and free[j+v,k+w] for v,w in DIRS if (v,w)!=(a,b))
            if (side(j-dz,k-dx,dz,dx,free_lo) and
                    side(j+dz*rise,k+dx*rise,-dz,-dx,free_hi)):
                landable.append((int(j), int(k)))
        if landable:
            j,k = min(landable)
            return j,k,dz,dx
    return None


def grouped(features, key='parent'):
    groups = defaultdict(list)
    for feature in features:
        groups[feature['properties'][key]].append(feature)
    return groups


def build_interiors(root: Path, mod: Path):
    root, mod = Path(root), Path(mod)
    header = json.loads((mod/'campus.json').read_bytes())
    H,W = header['h'],header['w']
    planes = read_planes(mod/'campus.bin', W, H)
    layers = load_layers(root,names=LAYERS)
    origin = origin_of(layers)
    def local(f):
        return project_local(shape(f['geometry']),origin)
    buildings = {f['properties']['id']:f for f in layers['buildings']}
    forms = grouped(layers['building_forms'],'building')
    plates = grouped(layers['floor_plates'])
    floors = defaultdict(list)
    for fid in plates:
        bid, _, label = fid.rpartition('/')
        level = floor_index(label, buildings[bid]['properties'])
        if level and level>0:
            floors[bid].append((level,fid))
    rooms, cores = (grouped(layers[n]) for n in ('rooms','cores'))
    points = defaultdict(list)
    for f in layers['room_doors']:
        p = f['properties']
        points[p['parent']].append((local(f),opening(f),p['id']))
    stats, levels, flights, doors, skipped = Counter(), [], [], [], {}
    patches = []
    blob = bytearray()
    for bid, records in sorted(floors.items()):
        idx = header['building_ids'].index(bid)
        p = buildings[bid]['properties']
        geoms = {fid:unary_union([local(f) for f in plates[fid]]) for _,fid in records}
        terrain_extent = unary_union([local(buildings[bid]),*geoms.values(),*[local(f) for f in forms[bid]]])
        x0,z0,x1,z1 = terrain_extent.bounds
        x0,z0 = max(header['x0'],floor(x0)-1),max(header['z0'],floor(z0)-1)
        x1,z1 = min(header['x0']+W,ceil(x1)+1),min(header['z0']+H,ceil(z1)+1)
        grid = Grid(x0,z0,x1-x0,z1-z0)
        crop = np.s_[z0-header['z0']:z1-header['z0'],x0-header['x0']:x1-header['x0']]
        owner = planes['building'][crop] == idx
        base, top, ground = (planes[k][crop] for k in ('base','top','ground'))
        seats,counts = np.unique(ground[owner]+1,return_counts=True)
        seat = int(seats[np.argmax(counts)])
        intervals = [(grid.mask(local(f)),seat+round(f['properties']['base']),seat+max(3,round(f['properties']['top'])))
                     for f in forms[bid]]
        new = connected_base(base,owner,intervals)
        stats['joined_roof_cap_columns'] += int(np.count_nonzero(new!=base))
        for j in range(grid.height):
            changed = np.flatnonzero(base[j] != new[j])
            if not len(changed):
                continue
            split = np.flatnonzero((np.diff(changed)!=1) | (np.diff(new[j,changed])!=0))+1
            for run in np.split(changed,split):
                patches.append([z0+j, x0+int(run[0]), x0+int(run[-1]), int(new[j,run[0]])])
        base = new
        layout = storey_layout(p['levels'],p['height_m'],authored=p.get('storey_heights_m'))
        previous = None
        for level,fid in sorted(records):
            start,span = layout[level-1]
            y, height = seat+round(start), round(start+span)-round(start)
            if height<3:
                raise ValueError(f'{fid}: floor lacks player headroom')
            # Keep facade and roof immutable: only edit cells and all cardinal
            # neighbours with a solid shell interval through the storey.
            supported = (owner & (base<=y) & (top>=y+max(4,height)))
            area = grid.mask(geoms[fid]) & ndimage.binary_erosion(supported)
            # Last node at top-1 is the roof, independent of variable building forms.
            full = area & (top>y+height)
            if not area.any():
                continue
            masks = [(f['properties']['id'],grid.mask(local(f))) for f in rooms[fid]]
            cmasks = [(f['properties']['kind'],grid.mask(local(f))) for f in cores[fid]]
            deck,ds,miss = room_layout(area,masks,cmasks,points,grid)
            doors.extend({**d,'floor':fid} for d in ds)
            skipped.update(miss)
            meta = dict(id=fid, x=x0,z=z0,w=grid.width,h=grid.height,y=y,height=height,offset=len(blob))
            # High bit protects the roof node on columns where it meets this storey.
            blob.extend((deck|np.where(area&~full,128,0).astype('u1')).tobytes())
            levels.append(meta)
            stair_cores = [(f['properties']['id'],mask&(deck==STAIR)) for f,(kind,mask) in zip(cores[fid],cmasks,strict=True) if kind=='stairs']
            free = np.isin(deck,[COMMON,STAIR])
            for door in ds:
                free[door['z']-z0+door['dz'],door['x']-x0+door['dx']] = False
            if previous and previous[0]+1 == level:
                _,lo_y,lo_free,lo_cores = previous
                rise = y-lo_y
                sizes = [(np.count_nonzero(lo&hi),lid,hid,lo&hi) for lid,lo in lo_cores for hid,hi in stair_cores if np.any(lo&hi)]
                used_lo,used_hi = set(),set()
                for _,lid,hid,both in sorted(sizes,key=lambda v:(-v[0],v[1],v[2])):
                    if lid in used_lo or hid in used_hi: continue
                    run = choose_run(both,lo_free,free,rise)
                    if not run: continue
                    j,k,dz,dx = run
                    flights.append(dict(x=x0+k,z=z0+j,y=lo_y,rise=rise,dx=dx,dz=dz,lower=lid,upper=hid))
                    used_lo.add(lid); used_hi.add(hid)
                    for step in range(-1,rise+1):
                        lo_free[j+dz*step,k+dx*step] = free[j+dz*step,k+dx*step] = False
            previous = (level,y,free,stair_cores)
    (mod/'interiors.bin').write_bytes(zstandard.ZstdCompressor(level=16).compress(blob))
    stats.update(dict(buildings=len(floors),plates=len(levels),rooms=len(layers['rooms']),
                      doors=len(doors),rooms_with_door=len({d['room'] for d in doors}),stairs=len(flights),
                      room_door_points=len(layers['room_doors']),cores=len(layers['cores'])))
    result = dict(version=1,levels=levels,bases=patches,doors=doors,flights=flights,skipped=skipped,bytes=len(blob),stats=dict(stats))
    (mod/'interiors.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    return result



def reserve_hosts(mod, interior, grid, bases):
    """Conservative forbidden hosts: any interior output or connected exterior shell.

    Even if a floor cell currently emits air above it, keep it reserved: stairs,
    doorway leaves or other later interior edits must never disappear on mesh insertion.
    """
    raw = zstandard.ZstdDecompressor().decompress((mod/'interiors.bin').read_bytes())
    merged = bases.copy()
    for z, first, last, base in interior['bases']:
        merged[z-grid.z0, first-grid.x0:last-grid.x0+1] = base

    stair_cells = set()
    for flight in interior['flights']:
        for step in range(flight['rise']):
            x = flight['x'] + step*flight['dx']
            z = flight['z'] + step*flight['dz']
            y = flight['y'] + step + 1
            stair_cells.update((x, y+offset, z) for offset in range(3))

    def reserved(pos):
        x, y, z = pos
        if pos in stair_cells:
            return True
        for row in interior['levels']:
            if (row['y'] <= y < row['y']+row['height'] and row['x'] <= x < row['x']+row['w']
                    and row['z'] <= z < row['z']+row['h']):
                i = row['offset'] + (z-row['z'])*row['w'] + (x-row['x'])
                if raw[i] & 127:  # reserved authored plate cell; 128 is the roof-protection flag
                    return True
        return False

    return merged, reserved
