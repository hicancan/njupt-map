"""Project one constrained apron field to shared mesh corners and local support."""
from hashlib import sha256
from itertools import product
from statistics import median


# Nodes are metre-centred. Exactly represent the 1/8-m source grade and
# intermediate corners. Runtime support uses 16 small boxes per sloped node.
UNITS = 32
DIVISIONS = 4
OFFSETS = ((0, 0), (1, 0), (1, 1), (0, 1))
EDGES = ((0, 1, 0, -1), (1, 2, 1, 0), (2, 3, 0, 1), (3, 0, -1, 0))
EDGE_SAMPLES = ((0,1,2,3), (3,7,11,15), (12,13,14,15), (0,4,8,12))


def corners(x, z):
    return tuple((x + dx, z + dz) for dx, dz in OFFSETS)


def reconstruct(cells, fixed, locked, pitch):
    """Average solved centres once per vertex, then tie to actual perimeter.

    A locked apron/toe cell defines a flat datum; water, structures and the
    stair prism never become part of the patch. Dry outside anchors are used
    at shared corners without moving original columns. If old neighbours at
    a junction disagree, hold to the median within the solved grades' budget.
    """
    active, locked = dict(cells), set(locked)
    def held(q):
        return cells[q] if q in cells else fixed(q)
    # A pre-existing one-metre step outside the domain can present two
    # conflicting dry anchors at a single vertex. Preserve the old supported
    # cap at the affected perimeter cell if its quarter-edge worsens instead
    # of moving an unobserved kerb or making a new abrupt step.
    for _ in range(16):
        result, unsafe = _reconstruct(active, held, locked, pitch)
        if not unsafe:
            return result
        if locked & unsafe:
            raise ValueError("apron contour would disturb the authored stair toe")
        for q in unsafe:
            del active[q]
        if len(active)*10 < len(cells)*9:
            break
    raise ValueError("could not preserve the existing dry apron perimeter")


def _reconstruct(cells, fixed, locked, pitch):
    around = {}
    for cell in cells:
        for c in corners(*cell):
            around.setdefault(c, []).append(cell)
    height = {}
    for c, inside in around.items():
        x, z = c
        outside = {(x-dx,z-dz):fixed((x-dx,z-dz)) for dx,dz in OFFSETS
                   if (x-dx,z-dz) not in cells}
        outside = {n:y for n,y in outside.items() if y is not None}
        anchors = {cells[q] for q in inside if q in locked}
        if anchors:
            if len(anchors) != 1:
                raise ValueError(f"conflicting stair toe datums at {c}")
            q = anchors.pop() * 4
        else:
            values = [cells[q] * 4 for q in inside]
            q = round(median(outside.values()) * 4) if outside else round(sum(values) / len(values))
            # Keep the blend within the same local walking budget; never
            # pull an apron corner up to the top of a pre-existing ledge.
            limit = pitch * 4
            q = max(max(values) - limit, min(min(values) + limit, q))
            # The vertex also owns every adjoining dry boundary segment.
            # Never grow an old abrupt edge merely because the opposite
            # quadrant has a different fixed height.
            spans = [(v, max(pitch,abs(v-cells[p]))) for n,v in outside.items() for p in inside
                     if abs(n[0]-p[0])+abs(n[1]-p[1]) == 1]
            if spans:
                lo = max(v-gap for v,gap in spans)*4
                hi = min(v+gap for v,gap in spans)*4
                q = max(lo,min(hi,q)) if lo<=hi else (lo+hi)//2
        height[c] = q
    result = {
        (x, z): (
            tuple(height[c] for c in corners(x, z)),
            sum(1 << i for i, (_, _, dx, dz) in enumerate(EDGES) if (x+dx, z+dz) not in cells),
        )
        for x, z in cells
    }
    unsafe=set()
    for (x,z), (points, skirts) in result.items():
        if not skirts:
            continue
        samples=substeps(points)
        for i, (_,_,dx,dz) in enumerate(EDGES):
            if not skirts & (1<<i):
                continue
            old=fixed((x+dx,z+dz))
            if old is None:
                continue
            limit=max(pitch,abs(old-cells[x,z]))*4
            if any(abs(samples[j]-old*4)>limit for j in EDGE_SAMPLES[i]):
                unsafe.add((x,z))
    return result, unsafe


def numerator(values, i, j):
    """32nds times eight at a quarter-cell centre. Diagonal is SW to NE."""
    a, b, c, d = values
    x, z = 2*i + 1, 2*j + 1
    return a*8 + x*(b-a) + z*(c-b) if z <= x else a*8 + x*(c-d) + z*(d-a)


def substeps(values):
    return tuple((numerator(values, i, j) + 4) // 8
                 for j, i in product(range(DIVISIONS), repeat=2))


def mesh_shape(values, sides):
    anchor = (min(*values, *substeps(values)) + UNITS//2) // UNITS
    rel = tuple(y - UNITS*anchor for y in values)
    if max(rel) > UNITS or min(rel) < -UNITS//2:
        raise ValueError("approach mesh extends beyond its supported voxel band")
    shape = f"{','.join(map(str, rel))}/{sides}"
    stem = 'campus_grade_' + sha256(shape.encode('ascii')).hexdigest()[:16]
    return anchor, rel, stem


def write_mesh(path, values, sides):
    """Same axes/winding as the authored exterior stair OBJ adapter."""
    vertices = [(-float(dx-.5), y/UNITS, dz-.5)
                for (dx, dz), y in zip(OFFSETS, values, strict=True)]
    uv = [(dx, dz) for dx, dz in OFFSETS]
    # Irrlicht reads Wavefront texture V downward as (1-v). The shared
    # pavement ink uses +X / -Z for the top texture, matching plain caps.
    faces = [(1, 2, 3), (1, 3, 4)]
    for i, (a,b,_,_) in enumerate(EDGES):
        if not sides & (1 << i):
            continue
        p = len(vertices)
        for j in (a, b):
            x, _, z = vertices[j]
            vertices.append((x, -.5, z))
            uv.append(uv[j])
        faces.extend([(a+1,p+1,p+2), (a+1,p+2,b+1)])
    rows = [f"v {x:.6f} {y:.6f} {z:.6f}" for x,y,z in vertices]
    rows.extend(f"vt {x} {z}" for x,z in uv)
    rows.extend("f " + " ".join(f"{i}/{i}" for i in face) for face in faces)
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(rows)+"\n", encoding="ascii", newline="\n")
