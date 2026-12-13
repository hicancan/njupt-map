"""Small frozen-view context; no invented building locations, terrain or tree rows."""
from __future__ import annotations

from collections import defaultdict
from functools import cache
import json
from math import atan, ceil, cos, floor, hypot, radians, sin, tan

import numpy as np
from scipy.ndimage import gaussian_filter
import shapely as sh
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import polygonize
from twinview_compile.forecourt import layout

from src.map.authored import ROOT
from compile import CODE_ROOT
from src.world.vegetation import candidates


LAND = ROOT / "twin/landscape"
RULES = json.loads((LAND / "ground.json").read_bytes())
# A millimetre overlay grid avoids near-zero slivers at independently surveyed joins.
EPS = .001
PITCH = 7


def region(specs):
    views = []
    for spec in specs:
        c, = spec["cameras"]
        e, _, s = c["position"]
        de, _, ds = np.subtract(c["target"], c["position"])
        w, h = c["viewport"]
        half = atan(tan(radians(c["vfov"] / 2)) * w / h)
        fan = [(e, -s)] + [(e + (de*cos(a) + ds*sin(a))*c["far"],
                            -s + (de*sin(a) - ds*cos(a))*c["far"])
                           for a in np.linspace(-half, half, 25)]
        # Keep nearby casters and the ground immediately behind the station.
        views.append(Polygon(fan).buffer(10, quad_segs=4))
    return sh.set_precision(sh.union_all(views), EPS)


def coverages(scene, area):
    """Resolve materials in one welded surface. No overlapping asphalt decals."""
    masks = defaultdict(list)
    for layer in ("surfaces", "sports", "waters"):
        for row in scene.layers[layer]:
            p = scene.polygon(row)
            if p.intersects(area):
                masks[100 if layer == "waters" else 0, RULES["layers"][layer]].append(p)
    for row in scene.layers["ways"]:
        rule = RULES["ways"].get(row["properties"]["kind"])
        if not rule or not row["geometry"]:
            continue
        line = scene.polygon(row)
        r = rule["width_m"] / 2
        if line.dwithin(area, r):
            masks[rule["priority"], rule["material"]].append(
                line.buffer(r, cap_style="flat", quad_segs=4))
    forecourts, _ = layout(scene.layers, scene.local, json.loads(
        (LAND / "forecourts.json").read_bytes()), RULES)
    for mat, patch, _ in forecourts:
        if patch.intersects(area):
            masks[36, mat].append(patch)
    result = []
    for (_, mat), patches in sorted(masks.items(), reverse=True):
        poly = sh.union_all(sh.set_precision(patches, EPS)).intersection(area)
        if not poly.is_empty and poly.area:
            sh.prepare(poly)
            result.append((mat, poly))
    return result


def controls(area, layers, pads):
    """Node all road, building-pad and tile boundaries before triangulation."""
    lines = [area.boundary]
    for _, patch in layers:
        for part in sh.get_parts(patch):
            if part.geom_type == "Polygon":
                lines.append(part.boundary)
    lines.extend(pad.boundary for pad in pads)
    # Drape a sparse grid, not a one-metre voxel contour, over the shared street layout.
    for component in sh.get_parts(area):
        w, s, e, n = component.bounds
        def ticks(lo, hi):
            return range(floor(lo/PITCH) * PITCH, ceil(hi/PITCH) * PITCH + 1, PITCH)
        lines.extend(LineString([(x, s-1), (x, n+1)]) for x in ticks(w, e))
        lines.extend(LineString([(w-1, y), (e+1, y)]) for y in ticks(s, n))
        # x-y is constant on the southwest/northeast diagonal of each tile.
        # Split before sampling height: even thin clipped road edges stay coplanar.
        lines.extend(LineString([(w-1, w-1-k), (e+1, e+1-k)]) for k in ticks(w-n, e-s))
    graph = sh.union_all(lines, grid_size=EPS)
    sh.prepare(area)
    for part in polygonize(graph):
        pt = part.representative_point()
        if area.covers(pt):
            mat = next((mat for mat, shape_ in layers if shape_.covers(pt)), RULES["layers"]["campuses"])
            yield mat, part


def triangulate(p):
    for t in sh.constrained_delaunay_triangles(p).geoms:
        a, b, c = list(t.exterior.coords)[:3]
        if not t.exterior.is_ccw:
            b, c = c, b
        yield a, b, c


class Mesh:
    def __init__(self):
        self.positions = {}
        self.groups = defaultdict(list)

    def face(self, mat, *points):
        indices = self.groups[mat]
        for v in points:
            indices.append(self.positions.setdefault(v, len(self.positions)))


def terrain(scene, specs, mesh, area, *, shop_deck=True, foreground=(), omit=(), grade_source=None):
    # The 1.0.26 grade is already derived from map/layers/terrain and paved
    # support. Filter the one-metre quantization before draping the vector TIN.
    raw_grade = scene.planes["ground"] if grade_source is None else grade_source
    grade = gaussian_filter(raw_grade.astype(float), sigma=2.0)
    circles = []
    for spec in specs:
        e, _, s = spec["cameras"][0]["position"]
        circles.append((e, -s, scene.grade(e, -s)))

    deck = scene.shop.plan.buffer(PITCH * 2**.5) if shop_deck else None
    street = next(s["ground_m"] for s in specs if s["site_id"] == "bookshop") if shop_deck else None

    @cache
    def sample(e, n):
        i = floor(e) - scene.header["x0"]
        j = floor(n) - scene.header["z0"]
        if not (0 <= j < grade.shape[0] and 0 <= i < grade.shape[1]):
            raise ValueError("checkpoint projects outside published grade")
        for x, y, floor_m in circles:
            if hypot(e-x, n-y) <= PITCH * 2**.5:
                return floor_m
        if deck is not None and deck.covers(Point(e, n)):
            return street
        return float(grade[j-1:j+1, i-1:i+1].mean()) + .5

    @cache
    def height(e, n):
        x, y = floor(e/PITCH) * PITCH, floor(n/PITCH) * PITCH
        u, v = (e-x)/PITCH, (n-y)/PITCH
        diag = sample(x+PITCH, y+PITCH)
        edge = sample(x+PITCH, y) if u > v else sample(x, y+PITCH)
        h = sample(x, y)*(1-max(u, v)) + edge*abs(u-v) + diag*min(u, v)
        return round(h, 6)

    polygons, tris = [], []
    pads = (scene.shop.plan,) if shop_deck else ()
    masks = [*foreground, *coverages(scene, area)]
    for mat, part in controls(area, masks, pads):
        if mat in omit:
            continue
        for tri in triangulate(part):
            points = [(x, y, height(x, y)) for x, y in tri]
            mesh.face(mat, *points)
            polygons.append(Polygon(tri))
            tris.append(points)
    index = sh.STRtree(polygons)

    def on_mesh(e, n):
        pt = Point(e, n)
        ids = index.query(pt, predicate="intersects")
        if not len(ids):
            raise ValueError(f"no ground under {e}, {n}")
        a, b, c = np.array(tris[min(ids)])
        normal = np.cross(b-a, c-a)
        return round(float(a[2] - np.dot(normal[:2], [e-a[0], n-a[1]]) / normal[2]), 6)

    for e, n, target in circles:
        if abs(on_mesh(e, n) - target) > .001:
            raise ValueError("checkpoint eye height changed")
    return on_mesh, len(tris)


FLOOR_BAND = "proxy-floor-band"
FLOOR_BAND_WIDTH_M = .18


def floor_band_centres(properties, seat, top):
    """Use the raw map count only; these evenly spaced guides are not surveyed slabs."""
    count = properties.get("levels")
    if type(count) is not int or count < 2:
        return ()
    return tuple(round(seat + (top - seat)*i/count, 6) for i in range(1, count))


def floor_band_segments(material, lo, top, centres):
    """Tessellate the original plane rather than add overlapping strips or decals."""
    half_width = min(FLOOR_BAND_WIDTH_M/2, (top - centres[-1])/4) if centres else 0
    y = lo
    for centre in centres:
        low, high = (round(centre + offset, 6)
                     for offset in (-half_width, half_width))
        yield material, y, low
        yield FLOOR_BAND, low, high
        y = high
    yield material, y, top


def proxy_wall(mesh, wall, a, b, lo, top, centres):
    for material, low, high in floor_band_segments(wall, lo, top, centres):
        mesh.face(material, (*a, low), (*b, low), (*b, high))
        mesh.face(material, (*a, low), (*b, high), (*a, high))


def proxy_features(scene, area, *, authored_hosts=None):
    """Select only placed map shells, independent of optional legacy colors."""
    owners = set(scene.hosts.values() if authored_hosts is None else authored_hosts)
    for feature in scene.layers["buildings"]:
        if feature["properties"]["id"] in owners or not feature.get("geometry"):
            continue
        footprint = scene.polygon(feature)
        if footprint.intersects(area):
            yield feature, footprint


def proxies(scene, area, mesh, *, authored_hosts=None):
    """Build all intersecting campus shells not replaced by full Three models."""
    profiles = json.loads((ROOT / "twin/buildings/_profiles/residences.json").read_bytes())
    out = []
    for f, shape_ in proxy_features(scene, area, authored_hosts=authored_hosts):
        p = f["properties"]
        key = p["id"]
        out.append(key)
        record_path = ROOT / "twin/buildings" / (key.split("/", 1)[1] + ".json")
        record = json.loads(record_path.read_bytes()) if record_path.is_file() else {}
        profile = profiles.get(record.get("residence_profile"), {})
        wall = record.get("wall", profile.get("wall", "concrete-light"))
        roof = record.get("roof", {}).get("material", profile.get("roof_material", "roof-membrane"))
        seat = scene.seat(key)
        top = round(seat + p["height_m"], 5)
        centres = floor_band_centres(p, seat, top)
        for poly in sh.get_parts(sh.orient_polygons(shape_)):
            for tri in triangulate(poly):
                mesh.face(roof, *((round(x, 6), round(y, 6), top) for x, y in tri))
            for ring in (poly.exterior, *poly.interiors):
                path = [(round(x, 6), round(y, 6)) for x, y in ring.coords]
                for a, b in zip(path, path[1:]):
                    # A buried skirt prevents a visible gap where the smoothed grade falls away.
                    lo = min(seat, scene.grade(*a), scene.grade(*b)) - 1.
                    proxy_wall(mesh, wall, a, b, lo, top, centres)
    return out


def trees(scene, area, on_mesh, *, accepts=None):
    # Use unsnapped source locations, but require the corresponding approved .26 anchor.
    points, attr = candidates(ROOT, scene.layers, tuple(scene.origin))
    records = defaultdict(list)
    for pt, props in points:
        records[floor(pt.x), floor(pt.y), props.get("rule", "authored"), props.get("id", "")].append((pt, props))
    result = []
    for e, _, n, index, rule, key in scene.vegetation["anchors"]:
        (point, props), = records[e, n, rule, key]
        if not area.covers(point) or (accepts is not None and not accepts(point, props)):
            continue
        template = scene.vegetation["templates"][index - 1]
        if template["height"] != round(props["height_m"]) or template["diameter"] != round(props["crown_m"]):
            raise ValueError("vegetation changed since publication")
        x, y = round(point.x, 6), round(point.y, 6)
        result.append(dict(position_enu=[x, y, on_mesh(x, y)], height_m=props["height_m"],
                           crown_m=props["crown_m"], species=props["species"],
                           source_id=key, rule=rule))
    return result, attr


def library_row(scene, area, on_mesh, existing):
    """Resolve the observed bearings on the far verge, not at an arbitrary depth."""
    source = json.loads((CODE_ROOT / "world-three/authors/library_row.json").read_bytes())
    host = source["support"]
    green = scene.polygon(scene.lookup("greens", host))
    (x, y), (end_x, end_y) = [green.exterior.coords[i] for i in source["edge_enu_indices"]]
    if end_x-x < 30 or abs(end_y-y) > 1:
        raise ValueError("changed southern planting edge")
    y += source["inset_north_m"]
    end_y += source["inset_north_m"]
    east, north = source["origin_en"]
    result = []
    for tree in source["row"]:
        slope = tree["east_per_north"]
        k = (east - x + slope*(y - north)) / (end_x - x - slope*(end_y - y))
        pt = Point(round(x+k*(end_x-x), 6), round(y+k*(end_y-y), 6))
        if not (0 < k < 1 and pt.y > north and green.contains(pt)):
            raise ValueError(f"bearing off mapped planting strip: {tree['id']}")
        if not area.covers(pt):
            continue
        for seat in [*existing, *result]:
            e, n, _ = seat["position_enu"]
            if hypot(pt.x-e, pt.y-n) < .5*(seat["crown_m"] + tree["crown_m"]):
                raise ValueError(f"review overlapping planting: {tree['id']} / {seat['source_id']}")
        result.append(dict(position_enu=[pt.x, pt.y, on_mesh(pt.x, pt.y)],
                           height_m=tree["height_m"], crown_m=tree["crown_m"],
                           species="broadleaf", source_id=host+"/south/"+tree["id"],
                           rule="forecourt"))
    return result


def shop_apron(scene):
    """Appearance mask in the ENU plane; no duplicate grade or road mesh."""
    key = scene.row["apron"]
    feature = scene.lookup("surfaces", key)
    if not feature.get("geometry"):
        raise ValueError(f"missing shop apron geometry: {key}")
    poly = scene.polygon(feature)
    if (not isinstance(poly, Polygon) or not poly.is_valid
            or poly.is_empty or len(poly.interiors)):
        raise ValueError(f"expected one simple shop apron ring: {key}")
    mat = RULES["layers"]["surfaces"]
    pattern = scene.materials[mat]["pattern"]
    if pattern["kind"] != "paving":
        raise ValueError(f"missing shop apron paving profile: {mat}")
    return dict(source_id=key, material_id=mat, pattern=pattern,
                ring_en=[[round(e, 6), round(n, 6)] for e, n in list(poly.exterior.coords)[:-1]])


def compile_context(scene, specs):
    area = region(specs)
    mesh = Mesh()
    on_mesh, count = terrain(scene, specs, mesh, area)
    ground_counts = {mat: len(ids) // 3 for mat, ids in mesh.groups.items()}
    hosts = proxies(scene, area, mesh)
    rows, credits = trees(scene, area, on_mesh)
    rows.extend(library_row(scene, area, on_mesh, rows))
    groups = [dict(id=mat, color=scene.materials[mat]["base_color"],
                   ground_triangles=ground_counts.get(mat, 0),
                   roughness=scene.materials[mat]["roughness"], indices=indices)
              for mat, indices in sorted(mesh.groups.items())]
    data = dict(schema="world-three-context/v1", positions_enu=[c for v in mesh.positions for c in v],
                groups=groups, trees=rows, proxies=hosts, ground_triangles=count,
                shop_apron_enu=shop_apron(scene),
                attribution=credits + [json.loads((LAND / "vertical-datum.json").read_bytes())])
    from entries import install
    from riser_paint import bind_risers
    for entry in scene.entries:
        install(data, entry, scene.seat(entry.owner), scene.materials[entry.material])
    bind_risers(data, scene.entries, scene.seat)
    return data
