"""Opaque west-library pane and a collision-equivalent local shell veil."""
from collections import defaultdict
import json
import math

import numpy as np
from shapely import union_all
from shapely.geometry import Polygon, shape
from twinview_compile import atrium, building, components, lettering
from twinview_compile.entry_transitions import resolve

from src.map.authored import load_layers, project_local
from .format import read_planes
from .grid import Grid
from .interiors import reserve_hosts
from .landmarks import anchors, write_tiled_obj

OWNER = "仙林/图书馆"
SUBJECT = "仙林/图书馆/西入口幕墙"


def read(path):
    return json.loads(path.read_bytes())


def trim(poly, axis, limit, sign):
    """Clip one textured polygon in a plane while keeping affine UVs/positions."""
    if len(poly) == 0:
        return poly
    out = []
    before = poly[-1]
    d = sign*(before[axis]-limit)
    for after in poly:
        t = sign*(after[axis]-limit)
        if (t >= 0) != (d >= 0):
            out.append(before + (after-before)*(d/(d-t)))
        if t >= 0:
            out.append(after)
        before,d = after,t
    return out


def textured_triangles(sources, datum, window):
    """A rectangular aperture in source projection; never hand-create pane data."""
    north0,north1,height0,height1 = window
    for placement,definition in sources:
        args = building.quantize({**definition["defaults"],**placement.params})
        c,s = math.cos(placement.yaw),math.sin(placement.yaw)
        for role,part in components.GENERATORS[definition["generator"]](args).items():
            x,z,y = np.asarray(part.positions).T
            data = np.column_stack((placement.x+c*x-s*z-.5,placement.y+s*x+c*z-.5,
                                    datum+placement.z+y,np.asarray(part.uvs)))
            for tri in data.reshape(-1,3,5):
                poly = tri
                for axis,limit,sign in ((1,north0,1),(1,north1,-1),(2,height0,1),(2,height1,-1)):
                    poly = trim(poly,axis,limit,sign)
                for i in range(1,len(poly)-1):
                    face = np.array((poly[0],poly[i],poly[i+1]))
                    p,q,r = face[:,:3]
                    if np.linalg.norm(np.cross(q-p,r-p)) > 1.e-8:
                        yield definition["materials"][role],face[:,:3],face[:,3:]


def authored_window(root, origin):
    spec = read(root/"twin/buildings/图书馆.json")
    profile = spec["terraced_atrium"]
    faces = load_layers(root,names=("building_forms",))["building_forms"]
    forms,registry = {},{}
    for f in faces:
        props = f["properties"]
        if props["building"] != OWNER:
            continue
        key = props["id"]
        g = project_local(shape(f["geometry"]),origin)
        registry[key] = OWNER,g
        forms[key] = [(p,props["base"],props["top"]) for p in getattr(g,"geoms",(g,))]
    grade = read(root/"map/terrain-grade.json")
    entry, = resolve([q for q in grade["entry_transitions"] if q["building"]==OWNER],registry).values()
    if entry.frame.u != (1.,0.):
        raise ValueError("west curtain needs an axis-aligned shared aperture")
    glass,deck = atrium.front_role_bounds(profile,forms,entry.frame,"atrium")
    crown,_ = atrium.front_role_bounds(profile,forms,entry.frame,"crown")
    hood,hood_eave = atrium.front_role_bounds(profile,forms,entry.frame,"canopy")
    canopy = entry.frame.poly(*hood)
    # The registered cap is a separate shell with the same canopy footprint.
    # Include its actual upper surface without relying on the ID of its file.
    cap = max((hi for rows in forms.values() for plan,lo,hi in rows
               if abs(lo-hood_eave)<.03 and hi>lo
               and plan.intersection(canopy).area/canopy.area>.96),default=hood_eave)
    signs = lettering.load(root/"twin/vocabulary/glyphs",read(root/"twin/vocabulary/materials.json"))
    built = building.Built(OWNER)
    atrium.assemble(built,profile,forms,[],spec["wall"],signs,transition=entry)
    definition = read(root/"twin/vocabulary/components.json")["curtain-wall"]
    placements = [(p,definition) for p in built.placements if p.component=="curtain-wall"]
    if len(placements) != math.prod(profile["glass_grid"]):
        raise ValueError("library author facade lost expected grid placements")
    return glass,crown,deck,cap,placements


def build_curtain(root, mod, h, interior):
    grid = Grid(h["x0"],h["z0"],h["w"],h["h"])
    cells = read_planes(mod/"campus.bin",grid.width,grid.height)
    ground,water,owner,top = (cells[k] for k in ("ground","water","building","top"))
    base,reserved = reserve_hosts(mod,interior,grid,cells["base"])
    ident = h["building_ids"].index(OWNER)
    # Building columns are already seated to the shared map footprint by
    # compile_columns. Require an unambiguous packed datum, not a minimum of
    # present-day ground under a sloped land parcel.
    levels = np.unique(ground[owner==ident])
    if len(levels) != 1:
        raise ValueError("west curtain cannot infer a seat on conflicting library datums")
    datum = int(levels[0])+.5
    if np.min(cells["base"][owner==ident]) != math.ceil(datum):
        raise ValueError("library packed floor and its zero-level structural seat disagree")
    glass,crown,highest,cap,placements = authored_window(root,h["origin_easting_northing"])

    z0,z1 = math.ceil(glass[1]),math.floor(glass[3])
    y0 = math.ceil(datum+cap+.5)
    y1 = math.floor(datum+highest-.5)+1
    if not (z1-z0 > 6 and y1-y0 > 4 and crown[0] < glass[0] < crown[2]):
        raise ValueError("source library curtain no longer fits within the crown")
    window = z0-.5,z1-.5,y0-.5,y1-.5

    def ji(x,z):
        return z-grid.z0,x-grid.x0

    def authored_solid(x,y,z):
        j,i = ji(x,z)
        return owner[j,i]==ident and y>ground[j,i] and water[j,i]<y and base[j,i]<=y<top[j,i]

    veil = set()
    east = math.floor(glass[0]) # Include the cube intersecting the canonical pane.
    for x in range(math.floor(crown[0]),east+1):
        for z in range(z0,z1):
            j,i = ji(x,z)
            for y in range(y0,y1):
                if authored_solid(x,y,z) and y != top[j,i]-1:
                    pos = x,y,z
                    if reserved(pos):
                        raise ValueError("library visual screen overlaps a reserved interior cell")
                    veil.add(pos)
    if not veil:
        raise ValueError("could not identify occluding library shell")

    # A direct west view must have actual depth clearance from the original
    # west edge of the crown through the pane. Outside the aperture nothing is
    # masked. Keep the back opaque rather than showing unknown room interiors.
    mats = read(mod/"materials.json")["materials"]
    rows = defaultdict(lambda:defaultdict(list))
    uvs = defaultdict(lambda:defaultdict(list))
    old_blocks = new_blocks = visible_probes = 0
    pane_patches = []
    for mat,xyz,uv in textured_triangles(placements,datum,window):
        e,n,y = xyz.mean(axis=0)
        key = math.floor(e/8),math.floor(n/8),math.floor(y/8)
        rows[key][mat].append(xyz)
        uvs[key][mat].append(uv)
        if mats[mat]["kind"] == "glass":
            pane_patches.append(Polygon(xyz[:,1:]))
            x0 = math.floor(e+0.5)
            zi,yi = math.floor(n+.5),math.floor(y+.5)
            blockers = {(x,yi,zi) for x in range(x0-12,x0+1) if authored_solid(x,yi,zi)}
            old_blocks += bool(blockers)
            new_blocks += bool(blockers-veil)
            visible_probes += 1
    if not visible_probes or old_blocks != visible_probes or new_blocks:
        raise ValueError("west aperture veil does not exactly uncover shared pane probes")

    sealed = union_all([p for p in pane_patches if p.area>1e-8]).area / ((z1-z0)*(y1-y0))
    if not .97 <= sealed <= 1.001:
        raise ValueError("upper library curtain does not close its visible aperture")

    scene = read(mod/"landmarks.json")
    fixed = {tuple(p["pos"]) for s in scene["subjects"] for p in s["parts"]}
    fixed.update(tuple(q) for k in ("solid","covered") for q in scene.get(k,()))
    fixed.update(tuple(q[0]) for q in scene.get("shaped",()))
    facilities = mod/"facilities.json"
    if facilities.is_file():
        fixed.update((x,y,z) for tiles in read(facilities)["tiles"].values() for x,y,z,_ in tiles)
    plants = read(mod/"vegetation.json")
    fixed.update((x,y+1,z) for x,y,z,*_ in plants["anchors"])
    if fixed & veil:
        raise ValueError("library visual screen would overlap an existing attachment")

    def free(pos):
        x,y,z = pos
        j,i = ji(x,z)
        return (0<=j<grid.height and 0<=i<grid.width and pos not in fixed
                and y>max(ground[j,i],water[j,i]) and not reserved(pos)
                and not (owner[j,i] and base[j,i]<=y<top[j,i]))

    parts = []
    for number,(key,members) in enumerate(sorted(rows.items()),1):
        p = np.concatenate([t for group in members.values() for t in group]).mean(axis=0)
        pos = next((q for q in anchors(*p) if free(q)),None)
        if pos is None:
            raise ValueError("library curtain mesh lacks a free nearby attachment")
        fixed.add(pos)
        name = f"campus_library_west_curtain_{number:02d}"
        count,materials = write_tiled_obj(mod/"models"/f"{name}.obj",members,pos,uvs[key])
        tiles = [mats[k]["texture"]+("^[noalpha" if mats[k]["kind"]=="glass" else "") for k in materials]
        parts.append({"model":name,"pos":pos,"triangles":count,"tiles":tiles})
    report = {"schema":1,"subject":SUBJECT,"owner":ident,"veil":sorted(veil),"parts":parts,
              "source":{"deck_m":datum,"cap_m":cap,"window_m":window,"glass_probes":visible_probes,
                        "blocked_before":old_blocks,"blocked_after":new_blocks,"closed_fraction":sealed}}
    (mod/"curtain.json").write_text(json.dumps(report,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    return report
