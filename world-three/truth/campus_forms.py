"""Campus-wide procedural massing. Work in map ENU; stream by actual E/S bounds.

Forms are *not* separate buildings: a cap, an elevated link and its supporting
body can have the same owner.  Never extrude the union footprint to one height.
A hand-built asset takes precedence only over the particular forms it covers.
The South Gate portal itself is registered under Round Hall.
"""
from collections import defaultdict
import json
from math import dist, floor, isfinite

import shapely as sh

from context import Mesh, FLOOR_BAND, FLOOR_BAND_WIDTH_M, triangulate
from src.map.authored import ROOT
from src.map.storey_levels import storey_layout

WALL = "concrete-light"
GLASS = "glass-blue"
CAP = "roof-membrane"


def _external_aprons():
    """Only explicit apron bindings suppress inferred storeys, never a height guess."""
    aprons = set()
    for path in (ROOT / "twin/buildings").glob("*.json"):
        record = json.loads(path.read_bytes())
        for form in record.get("observation_parts", {}).get("external-apron", ()):
            aprons.add((record["id"], form))
    return aprons


def _stripes(props):
    """Shared floor heights across adjoining forms. Colours are guides, not observations."""
    levels = props.get("levels")
    if type(levels) is not int or levels < 1:
        return []
    spans = storey_layout(levels, props["height_m"], authored=props.get("storey_heights_m"))
    bands = []
    for i, (z, height) in enumerate(spans):
        # No guess about actual mullions. Leave a solid sill and a head rail.
        bands.append((z + height * .32, z + height * .77, GLASS))
        if i + 1 < levels:
            half = min(FLOOR_BAND_WIDTH_M / 2, height * .06)
            bands.append((z + height - half, z + height + half, FLOOR_BAND))
    return bands


def _sections(low, high, seat, bands):
    # Raised thin slabs are roof edges, not a partial window on the next storey.
    if high - low < 1.2:
        yield CAP, round(seat + low, 3), round(seat + high, 3)
        return
    z = low
    for bottom, top, finish in bands:
        if top <= low or bottom >= high:
            continue
        if z < bottom:
            yield WALL, round(seat + z, 3), round(seat + bottom, 3)
        z_next = min(top, high)
        yield finish, round(seat + max(z, bottom), 3), round(seat + z_next, 3)
        z = z_next
    if z < high:
        yield WALL, round(seat + z, 3), round(seat + high, 3)


def _emit(mesh, scene, shape, low, high, seat, bands, primary=False, *, elevation=None, form_id=None):
    cuts = tuple(_sections(low, high, seat, bands))
    plain = tuple(_sections(low, high, seat, ()))
    for poly in sh.get_parts(sh.orient_polygons(shape)):
        if poly.geom_type != "Polygon" or not poly.is_valid or not poly.area:
            raise ValueError("invalid campus building form")
        for tri in triangulate(poly):
            mesh.face(CAP, *((x, y, round(seat + high, 3)) for x, y in tri))
        for ix, ring in enumerate((poly.exterior, *poly.interiors)):
            edges = list(zip(ring.coords, list(ring.coords)[1:]))
            # Recesses and courtyard returns account for most map edges. In
            # compact mode batch the long exterior runs, with four leading
            # spans for faceted fronts that have no four-metre straight.
            selected = None
            if primary and bands:
                selected = set()
                if ix == 0:
                    ordered = sorted(range(len(edges)), key=lambda i: -dist(*edges[i]))
                    selected.update(i for rank, i in enumerate(ordered)
                                    if rank < 4 or dist(*edges[i]) >= 4)
            for i, (a, b) in enumerate(edges):
                sections = cuts if selected is None or i in selected else plain
                if elevation and ix == 0 and low == 0 and elevation.draw(
                        mesh, a, b, form_id, seat, high, poly.bounds[2]):
                    sections = ()
                for material, bottom, top in sections:
                    if bottom < top:
                        mesh.face(material, (*a, bottom), (*b, bottom), (*b, top))
                        mesh.face(material, (*a, bottom), (*b, top), (*a, top))
                # Only a ground-bearing mass gets a buried skirt. Never fill an arcade.
                if low == 0:
                    bottom = round(min(seat, scene.grade(*a), scene.grade(*b)) - 1., 3)
                    mesh.face(WALL, (*a, bottom), (*b, bottom), (*b, seat))
                    mesh.face(WALL, (*a, bottom), (*b, seat), (*a, seat))


def _claims(scene, authored_hosts, forms):
    """Explicit ownership, including hand replacements of obsolete support prisms.

    Mirrors library_sw._corner/_setbacks, library_west._curtain/_wings and
    library_west_canopy.build_canopy. Do not extrude the solid canopy back over
    the entrance, the stair apron, or the intentionally open crown screen.
    """
    from round_hall import HALL, SHELLS
    from south_gate import GATE
    from teach1_south import TEACH1
    from teach2_south import TEACH2, BODY_IDS, ROOF_IDS

    claims = {}
    owners = set(authored_hosts)

    def claim(owner, label, ids):
        if owner in owners:
            for i in ids:
                claims[f"form/{owner}/{i}"] = label

    # bookshop.dorm builds the complete backdrop in addition to the shop row.
    dorm = scene.hosts["bookshop"]
    if dorm in owners:
        for f in forms:
            if f["properties"]["building"] == dorm:
                claims[f["properties"]["id"]] = "bookshop"
    lib = scene.hosts["library-sw"]
    claim(lib, "library-sw", (46, 63, 49, 53, 59, 66, 70, 76, 77, 47, 64, 50, 67, 60))
    claim(lib, "library-canopy", (45, 62))
    if lib in owners:
        for entry in scene.entries:
            if entry.owner == lib:
                for k in entry.replace_forms:
                    claims[k] = "library-steps"
    claim(TEACH1, "teach1-south", (174, 175))
    claim(TEACH2, "teach2-south", (*BODY_IDS, *ROOF_IDS))
    claim(HALL, "round-hall", SHELLS)
    if GATE in owners:
        for suffix in ("南门方柱", "南门柱头", "南门门廊板"):
            claims[f"form/{HALL}/{suffix}"] = "south-gate"
    return claims


def campus_chunks(scene, out, write, *, authored_hosts, forms=None, size=64, bands=False,
                  teaching_identity=False):
    """Return (loadable context refs, provenance ledger). Never mutate scene.layers."""
    if bands not in (False, True, "primary"):
        raise ValueError("bands must be False, True, or 'primary'")
    if teaching_identity:
        if not bands:
            raise ValueError("teaching identity needs the window-band pass")
        from teaching_street import Elevation, STREET
    forms = scene.layers["building_forms"] if forms is None else forms
    owners = {f["properties"]["id"]: f for f in scene.layers["buildings"]}
    batches = defaultdict(list)
    seen = set()
    for feature in forms:
        p = feature["properties"]
        key, owner = p["id"], p["building"]
        if key in seen or owner not in owners:
            raise ValueError(f"duplicate or unowned form: {key}")
        seen.add(key)
        batches[owner].append(feature)
    if set(batches) != set(owners):
        raise ValueError(f"buildings without forms: {sorted(set(owners)-set(batches))}")
    claims = _claims(scene, authored_hosts, forms)
    if set(claims) - seen:
        raise ValueError(f"hand-built forms missing from source: {sorted(set(claims)-seen)}")
    aprons = _external_aprons() if bands else set()
    bins = defaultdict(list)
    ledger = {}
    for key in sorted(batches):
        props = owners[key]["properties"]
        rows = sorted(batches[key], key=lambda f: f["properties"]["id"])
        ids = [f["properties"]["id"] for f in rows]
        replaced = {k: claims[k] for k in ids if k in claims}
        kind = "authored" if len(replaced) == len(ids) else ("mixed" if replaced else "skeleton")
        ledger[key] = {"kind": kind, "levels": props.get("levels"), "authored": replaced,
                       "skeleton": [k for k in ids if k not in claims]}
        if kind == "authored":
            continue
        centre = scene.polygon(owners[key]).centroid
        bins[floor(centre.x/size), floor(-centre.y/size)].append(key)
    chunks = []
    for (col, row), keys in sorted(bins.items()):
        mesh = Mesh()
        name = f"blocks/{col}_{row}.json"
        for key in keys:
            seat = scene.seat(key)
            finishes = _stripes(owners[key]["properties"]) if bands else ()
            ledger[key]["file"] = name
            elevation = (Elevation(scene, owners[key]["properties"], batches[key])
                         if teaching_identity and finishes and key in STREET["buildings"] else None)
            for f in batches[key]:
                p = f["properties"]
                if p["id"] in claims:
                    continue
                low, high = p["base"], p["top"]
                if not isfinite(low) or not isfinite(high) or low >= high:
                    raise ValueError(f"invalid form heights: {p['id']}")
                source = scene.polygon(f if f["geometry"] else owners[key])
                shape = sh.set_precision(source, .001)
                if shape.is_empty:
                    raise ValueError(f"campus form lost at millimetre precision: {p['id']}")
                apron = (key, p["id"]) in aprons
                _emit(mesh, scene, shape, low, high, seat, () if apron else finishes,
                      primary=bands == "primary", elevation=None if apron else elevation,
                      form_id=p["id"])
            if elevation:
                ledger[key]["street_elevation"] = elevation.receipt()
        payload = {
            "schema": "world-three-context/v1",
            "positions_enu": [c for xyz in mesh.positions for c in xyz],
            "groups": [
                {"id": mat, "color": scene.materials[mat]["base_color"],
                 "roughness": scene.materials[mat]["roughness"], "indices": idx, "support": False}
                for mat, idx in sorted(mesh.groups.items())
            ],
        }
        east, north, _ = zip(*mesh.positions)
        ref = write(out, name, payload)
        chunks.append({**ref, "kind": "skeleton",
                       "bounds": [min(east), -max(north), max(east), -min(north)]})
    hand_count = len(claims)
    coverage = {"buildings": len(owners), "forms": len(seen), "authored_forms": hand_count,
                "skeleton_forms": len(seen) - hand_count, "bands": bands, "owners": ledger}
    return chunks, coverage
