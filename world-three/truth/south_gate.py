"""South entrance Three author inputs: adapt registered shapes, never re-survey them."""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import replace
import hashlib
import json
from math import atan, degrees, floor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.ndimage import distance_transform_edt

from shapely.geometry import Point, shape
from twinview_compile import building, lettering
from twinview_compile.landmarks import colonnade
from twinview_compile.mesh import Part, flat, walls

from compile import ROOT, Scene, save, xyz
from context import Mesh, region, terrain, proxies, trees
from src.map.basin_aprons import aprons
from src.map.gatehouses import gatehouses
from src.map.gateway_scene import basin_walls, canopy_soffit, portal_mesh, portal_specs
from src.map.portal_wings import wing_frames
from src.world.format import MISSING


GATE = "仙林/南门"
HALL = "仙林/圆楼"
OPENING = HALL + "/南门门廊中跨"
SHAPE_PREFIX = "form/" + HALL + "/"
LOCKED_PROFILE_SHA256 = "2eea21ab6f19ee0066865d644fcb587bdc868e8420d579850ac7e8ac78dc3a38"


def face_groups(scene, floor_at, *, west_booth=False):
    land = {**scene.layers, "structure_openings": scene.load_openings()}
    finish = portal_specs(ROOT)[(HALL, "south-gate")]
    registry = {}
    ids = (finish["shafts"], finish["canopy"], SHAPE_PREFIX + "南门柱头",
           finish["wings"]["upper_plate"])
    opened, = [f for f in land["structure_openings"] if f["properties"]["id"] == OPENING]
    passage = scene.polygon(opened)
    for row in land["building_forms"]:
        p = row["properties"]
        if p["id"] in ids:
            parts = scene.polygon(row)
            registry[p["id"]] = [(g, p["base"], p["top"]) for g in getattr(parts, "geoms", (parts,))]
    roof, roof_low, roof_top = registry[finish["canopy"]][0]
    if opened["properties"]["footprint"] != finish["canopy"] or not roof.buffer(.02).covers(passage):
        raise ValueError("the open centre no longer matches its mapped canopy")
    rooms, volumes, wet = {}, [], {}
    group = defaultdict(list)

    def add(entity, result, seat, uv=None):
        for material, vertices in sorted(result.items()):
            if not vertices:
                continue
            coords = uv[material] if uv else [(x, z) for x, _, z in vertices]
            if len(coords) != len(vertices):
                raise ValueError("material coordinates no longer match its triangles")
            group[entity].append(dict(material=material, positions=[xyz(x,y,z+seat)
                                       for x,y,z in vertices], uv=coords))

    def parts(entity, p, seat):
        add(entity, {k: v.positions for k, v in p.items()}, seat, {k: v.uvs for k, v in p.items()})

    def block(entity, mat, poly, lo, hi, seat, *, underside=False):
        if not lo < hi or not poly.is_valid:
            raise ValueError(f"Invalid source solid {entity}")
        part = Part(mat)
        walls(part, poly, lo, hi, occlude_foot=False)
        flat(part, poly, hi)
        if underside:
            flat(part, poly, lo, up=False)
        parts(entity, {mat: part}, seat)
        volume(entity, poly, lo+seat, hi+seat, "solid")

    def volume(entity, poly, bottom, top, role):
        volumes.append(dict(entity_id=entity, plan=poly.__geo_interface__,
                            bottom_m=round(bottom,6), top_m=round(top,6), role=role))

    # This seat is taken from the existing comparison grade (not a new survey
    # or a copy of the standalone Twin physical heightfield's absolute seat).
    # The local cross-road model keeps exactly the heights/rank centres from map.
    shafts = registry[finish["shafts"]]
    elevations = {scene.grade(*p.centroid.coords[0]) for p, _, _ in shafts}
    if len(shafts) != 8 or len(elevations) != 1:
        raise ValueError("mapped portal support heights need independent review")
    seat, = elevations
    output = SimpleNamespace(part=lambda key: rooms.setdefault(key, Part(key)))
    if shafts != portal_mesh(output, HALL, finish, registry):
        raise ValueError("portal did not reuse its mapped supports")
    # Geometry is circular cladding, but publish the unchanged authored support prisms
    # to collision; silhouette is not a revision to the registered footprint.
    parts(finish["shafts"], {finish["shaft_material"]: rooms[finish["shaft_material"]]}, seat)
    parts(finish["canopy"], {finish["reveal_material"]: rooms[finish["reveal_material"]]}, seat)
    for poly, lo, hi in shafts:
        if poly.intersects(passage.buffer(-.04)):
            raise ValueError("column footprint closes the registered passage")
        x, y = poly.centroid.coords[0]
        ground = floor_at(x, y)
        if ground < seat-.05:
            # Invisible through the grade, same physical column footprint; preserve the overhead datum.
            block(finish["shafts"], finish["shaft_material"], poly, ground-seat-.04, 0, seat)
        volume(finish["shafts"], poly, min(ground-.04, seat), seat+hi, "solid")
    for entity in ids[1:]:
        for poly, lo, hi in registry[entity]:
            block(entity, "tile-white" if entity != ids[2] else "alu-grey",
                  poly, lo, hi, seat, underside=True)
    soffit = canopy_soffit(finish, registry)
    add(finish["canopy"], soffit.surfaces(), seat)
    for m in soffit.members:
        volume(finish["canopy"], m.plan, seat+roof_low-m.depth, seat+roof_low, "overhead")
    wing, = [v for v in wing_frames(ROOT, land, scene.local) if v.name == finish["id"]]
    parts(wing.name, wing.parts, seat)
    for poly, lo, hi in wing.bodies:
        volume(wing.name, poly, seat+lo, seat+hi, "overhead")

    # The high sign is distinct from the low gold wall. Use the existing
    # author placement and vector contours; don't bring in the legacy slab.
    hall = json.loads((ROOT/"twin/buildings/圆楼.json").read_bytes())
    feature, = [p for p in hall["features"] if p.get("observation_part") == "south-gate"]
    label = feature["roof_sign"]["sign"]
    roof_sign = lettering.get(lettering.load(ROOT/"twin/vocabulary/glyphs", scene.materials), label)
    glyph_only = "roof-sign-isolation"
    solids = [(poly, row["properties"]["base"], row["properties"]["top"])
              for row in land["building_forms"] if row["properties"]["building"] == HALL
              for poly in (lambda g: getattr(g, "geoms", (g,)))(scene.polygon(row))]
    lettering_output = building.Built(HALL)
    colonnade(lettering_output, feature, solids, {label: replace(roof_sign, material=glyph_only)})
    parts(finish["canopy"], {roof_sign.material: lettering_output.unique[glyph_only]}, seat)

    extra_materials = {}
    for house in gatehouses(ROOT, land, scene.local):
        ground = scene.grade(*house.plan.representative_point().coords[0])
        if west_booth and house.name == GATE+"/西门房":
            from west_gatehouse import west_gatehouse_finish
            surfaces, uv, extra_materials = west_gatehouse_finish(scene, house)
            add(house.name, surfaces, ground, uv)
        else:
            add(house.name, house.surfaces, ground, house.uv_m)
        for poly, lo, hi in house.volumes:
            volume(house.name, poly, ground+lo, ground+hi, "solid")

    wall, = basin_walls(ROOT, land, scene.local)
    water_id = "仙林/waters/003"
    lake_point = wall.plan.representative_point()
    water_cell = scene.water_cell(lake_point.x, lake_point.y)
    if water_cell != round(wall.water_level):
        raise ValueError("registered water level and comparison pack disagree")
    # This fixture's grade is already decoded from the 1.0.26 cell tops
    # (ground = cell centre + .5). Use the same frame for the pool surface
    # and wall, matching the legacy wall attachment at level + .5.
    # The authored level itself is not adjusted.
    surface = water_cell + .5
    add(wall.name, wall.surfaces, surface)
    mesh_bottom, face_top = surface-.14, surface+wall.height
    volume(wall.name, wall.plan, mesh_bottom, face_top, "solid")

    water = wall.basin.buffer(-.20, join_style="mitre")
    coping = wall.basin.difference(water)
    rim_spot = Point(wall.basin.centroid.x, wall.basin.bounds[1]-.75)
    plaza = floor_at(rim_spot.x, rim_spot.y)
    rim_top = plaza+.08
    if not surface < plaza < rim_top < face_top:
        raise ValueError("pool section must show wall above coping; inspect the common datum")
    block(water_id, "shore-masonry", coping, surface-.10, rim_top, 0)
    wet[water_id] = dict(plan=wall.basin.__geo_interface__, water_m=surface)
    part = Part("water")
    flat(part, water.difference(wall.plan), surface)
    parts(water_id, {"water": part}, 0)
    elevation = dict(
        authored_water_m=wall.water_level, packed_water_cell=water_cell, water_surface_m=surface,
        wall_visible_foot_m=surface, wall_mesh_bottom_m=round(mesh_bottom,6),
        wall_top_m=round(face_top,6), coping_top_m=round(rim_top,6), dry_plaza_m=round(plaza,6),
        plaza_sample_en=[rim_spot.x,rim_spot.y])
    probe = passage.representative_point()
    depth = min((v["bottom_m"] for v in volumes
                 if v["top_m"] > seat+2 and shape(v["plan"]).covers(probe)), default=seat+roof_low)
    clearance = depth-floor_at(*probe.coords[0])
    if clearance < 2.5:
        raise ValueError("centre passage has inadequate vertical clearance")
    finishes = {**scene.materials, **extra_materials}
    return dict(schema="world-three-south-gate/v1", groups=dict(group),
                materials={m:finishes[m] for v in group.values() for m in {p["material"] for p in v}},
                collision=dict(volumes=volumes, nonwalkable_water=wet, pool_section=elevation, opening=OPENING,
                               opening_plan=passage.__geo_interface__,
                               centre_preview_clearance_m=round(clearance,6)))


class GateScene(Scene):
    def water_cell(self, east, north):
        i, j = floor(east)-self.header["x0"], floor(north)-self.header["z0"]
        value = int(self.planes["water"][j,i])
        if value == MISSING:
            raise ValueError("wall reference does not fall inside the comparison pool")
        return value

    def load_openings(self):
        from src.map.authored import load_layers
        return load_layers(ROOT, names=("structure_openings",))["structure_openings"]


def perimeter_grade(scene, basin):
    """The submerged depression must not pull the neighbouring dry TIN into a pit."""
    raw = scene.planes["ground"].copy()
    x0, z0 = scene.header["x0"], scene.header["z0"]
    l,b,r,t = basin.bounds
    ix = slice(max(0,int(l)-x0-10), min(raw.shape[1],int(r)-x0+11))
    jx = slice(max(0,int(b)-z0-10), min(raw.shape[0],int(t)-z0+11))
    water = scene.planes["water"][jx,ix] != MISSING
    if not water.any() or water.all():
        raise ValueError("mapped basin has no mixed packed boundary")
    _, indices = distance_transform_edt(water, return_indices=True)
    a = raw[jx,ix]
    a[water] = a[tuple(indices[:,water])]
    return raw


def registered_trees(scene, area, floor_at, collision):
    """Use the actual registered point, with the legacy acceptance as a baseline."""
    layer = json.loads((ROOT/"twin/landscape/trees.geojson").read_bytes())
    ids = {p["id"] for f in layer["features"] if not (p := f["properties"]).get("clipped_hedge")}
    exclusions = []
    solids = [(v["entity_id"],shape(v["plan"])) for v in collision["volumes"]
              if v["role"] == "solid" and v["bottom_m"] < -10]
    pools = [shape(w["plan"]) for w in collision["nonwalkable_water"].values()]

    def accepts(point, properties):
        key = properties.get("id")
        if key not in ids or properties.get("rule", "authored") != "authored":
            return False
        if any(p.covers(point) for p in pools):
            exclusions.append({"source_id": key, "reason": "pool"})
            return False
        if match := next((k for k, p in solids if p.covers(point)), None):
            exclusions.append({"source_id": key, "reason": "solid", "entity_id": match})
            return False
        return True

    rows, _ = trees(scene, area, floor_at, accepts=accepts)
    registered = {f["properties"]["id"] for f in layer["features"] if
                  f["properties"]["id"] in ids and area.covers(scene.polygon(f))}
    joined = {row["source_id"] for row in rows}
    unknown = registered - joined - {row["source_id"] for row in exclusions}
    exclusions.extend(dict(source_id=k, reason="not in 1.0.26 accepted anchors") for k in sorted(unknown))
    if len(joined) != len(rows) or not joined <= registered:
        raise ValueError("tree join is not one-to-one")
    return rows, sorted(exclusions,key=lambda r:r["source_id"])


def build(pack, profile_path, out, *, round_hall=False, plaza_paving=False, teach1_south=False, west_booth=False, teach1_west=False, teach2_south=False, lecture_court=False):
    raw = profile_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != LOCKED_PROFILE_SHA256:
        raise ValueError("expected the unchanged observation-signed fixed regression eye")
    profile = json.loads(raw)
    pos, direction = profile["eye_eus"], profile["forward_eus"]
    extent = 205
    camera = dict(id="nmwai", position=pos, target=[a+b for a,b in zip(pos,direction)],
                  near=.1, far=extent, viewport=profile["viewport"],
                  vfov=degrees(2*atan(profile["viewport"][1]/2/profile["K"][1][1])),
                  crop=[0,0,*profile["viewport"]])
    scene = GateScene(pack)
    # Only an isolated diagnostic, leaving the W1/P4 and shipped package unchanged.
    spec = dict(site_id="south-gate", cameras=[camera])
    area = region([spec])
    if lecture_court:
        import shapely as sh
        from lecture_court import trace
        walk, _, _, _ = trace(scene)
        # The diagnostic extends along the mapped outdoor route; the frozen
        # r10 scene and default extent remain untouched.
        area = sh.set_precision(area.union(walk.buffer(18)), .001)
    mesh = Mesh()
    patches = tuple(aprons(ROOT, scene.layers, scene.local, scene.materials))
    fixes = [(mat, poly) for patch in patches for mat, poly in patch.faces]
    basin, = basin_walls(ROOT, scene.layers, scene.local)
    floor_at, count = terrain(scene, [spec], mesh, area, shop_deck=False,
                              foreground=[("@pool", basin.basin), *fixes], omit={"@pool"},
                              grade_source=perimeter_grade(scene, basin.basin))
    records = face_groups(scene, floor_at, west_booth=west_booth)
    canopy, exclusions = registered_trees(scene, area, floor_at, records["collision"])
    ground_counts = {mat: len(ids)//3 for mat, ids in mesh.groups.items()}
    # This stage loads Gate attachments, but no full building model.
    if round_hall:
        from round_hall import build_hall
        hall = build_hall(scene)
    authored_hosts = [HALL] if round_hall else []
    if teach1_west and not teach1_south:
        raise ValueError("west facade requires the registered teaching wing")
    if teach1_south:
        from teach1_south import TEACH1, build_teach1
        authored_hosts.append(TEACH1)
        teach = build_teach1(scene, include_west=teach1_west)
    if teach2_south:
        from teach2_south import TEACH2, build_teach2
        authored_hosts.append(TEACH2)
        teach2 = build_teach2(scene)
    hosts = proxies(scene, area, mesh, authored_hosts=authored_hosts)
    groups = [dict(id=k, color=scene.materials[k]["base_color"],
                   ground_triangles=ground_counts.get(k,0),
                   roughness=scene.materials[k]["roughness"], indices=v)
              for k,v in sorted(mesh.groups.items())]
    out.mkdir(parents=True, exist_ok=True)
    save(out/"author.json", {k:v for k,v in records.items() if k != "collision"})
    save(out/"collision.json", records["collision"])
    data = dict(schema="world-three-context/v1",
         positions_enu=[c for p in mesh.positions for c in p], groups=groups, trees=canopy, tree_style="registered-gate",
         tree_exclusions=exclusions,
         proxies=hosts, ground_triangles=count, ground_receives_only=True)
    if plaza_paving:
        from plaza import plaza_finishes
        data["paving_finishes"] = plaza_finishes(scene, patches, basin.basin)
    save(out/"context.json", data)
    save(out/"camera.json", camera)
    if round_hall:
        save(out/"round-hall.json", hall)
    if teach1_south:
        save(out/"teach1-south.json", teach)
    if teach2_south:
        save(out/"teach2-south.json", teach2)
    if teach1_west or teach2_south:
        from teach2_south import south_notch_camera
        save(out/"teach2-camera.json", south_notch_camera(scene, floor_at))
    if lecture_court:
        from lecture_court import outline, station
        q = walk.interpolate(walk.length-5)
        focus = scene.polygon(scene.lookup("buildings", outline(scene)["entity"])).centroid
        save(out/"lecture-cameras.json", {
            "lecture-east": station("lecture-east",walk.coords[0],walk.coords[1],floor_at),
            "lecture-court": station("lecture-court",q.coords[0],focus.coords[0],floor_at)})
    if teach1_west:
        from teach1_west import route, west_camera
        save(out/"west-camera.json", west_camera(scene, floor_at))
        save(out/"west-route.json", route(scene, floor_at))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("pack", "profile", "out"):
        p.add_argument("--"+key, required=True, type=Path)
    q = p.parse_args()
    build(q.pack, q.profile, q.out)
