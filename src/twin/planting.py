"""Deterministic planting beside mapped ways, along banks and inside greens."""
from __future__ import annotations

import hashlib
import math
import random
from collections import defaultdict

from shapely import union_all
from shapely.affinity import translate
from shapely.geometry import Point, Polygon, box, shape

from .landmarks import surface_details


TREE_SIZES = {"camphor": (9, 6), "ginkgo": (10, 5), "willow": (8, 7)}


def planting_zones(layers, local, rules, spec, campus):
    area = campus
    if "bounds_m" in spec:
        area = area.intersection(box(*spec["bounds_m"]))
    if area.is_empty:
        return area, {layer: [] for layer in ("buildings", "waters", "sports", "surfaces", "ways", "greens")}
    extent = area.envelope.buffer(32)
    spatial = {}
    for layer in ("buildings", "waters", "sports", "surfaces", "ways", "greens"):
        spatial[layer] = []
        for f in sorted(layers[layer], key=lambda f: f["properties"]["id"]):
            g = local(shape(f["geometry"]))
            if not g.is_empty and g.intersects(extent):
                spatial[layer].append((f["properties"], g))

    keep_clear = [
        g.buffer(spec["building_clearance_m"])
        for _, g in spatial["buildings"]
    ]
    keep_clear += [
        g.buffer(spec["water_clearance_m"])
        for _, g in spatial["waters"]
    ]
    for layer in ("sports", "surfaces"):
        keep_clear.extend(g.buffer(.4) for _, g in spatial[layer])
    for props, g in spatial["ways"]:
        rule = rules["ways"].get(props["kind"])
        if rule:
            keep_clear.append(g.buffer(rule["width_m"]/2 + spec["way_clearance_m"]))
    # Use the same shape as the authored plaza in the ground pass.
    keep_clear.extend(
        g for material, g, _ in surface_details(layers, local, rules.get("landmark_detail"), area)
        if material == "paving-grey"
    )
    allowed = area.difference(union_all(keep_clear))
    return allowed, spatial


class Spacing:
    """Small spatial hash, with one separation check for all planting styles."""

    def __init__(self, separation):
        self.size = separation
        self.cells = defaultdict(list)

    def cell(self, p):
        return math.floor(p.x/self.size), math.floor(p.y/self.size)

    def add(self, p):
        self.cells[self.cell(p)].append(p)

    def near(self, p):
        i,j = self.cell(p)
        return any(q.distance(p)<self.size
                   for x in range(i-1,i+2) for y in range(j-1,j+2)
                   for q in self.cells[x,y])


def court_polygons(geom, profile):
    min_area = profile.get("min_area_m2", 50.)
    for building in getattr(geom, "geoms", [geom]):
        if building.geom_type != "Polygon":
            continue
        for court in building.interiors:
            poly = Polygon(court).buffer(-profile.get("inset_m", 1.7))
            for patch in getattr(poly, "geoms", [poly]):
                if patch.geom_type == "Polygon" and patch.area >= min_area:
                    yield patch


def plant(layers, local, rules, spec, campus, fixed=(), courtyards=(), front_beds=(), woodlands=(), residence_beds=()):
    if not spec:
        return []
    allowed, spatial = planting_zones(layers, local, rules, spec, campus)
    campus_allowed = None
    separation = Spacing(spec["minimum_spacing_m"])
    for p in fixed:
        separation.add(p)
    trees = []

    def rng(key):
        return random.Random(int.from_bytes(hashlib.blake2s(
            f"{spec['seed']}:{key}".encode("utf8"), digest_size=8,
        ).digest(), "little"))

    def add(p, species, source, gen, zone=None):
        if not (allowed if zone is None else zone).contains(p) or separation.near(p):
            return False
        grade = gen.randrange(3)
        height, crown = TREE_SIZES[species]
        trees.append((p, {
            "species": species, "height_m": height+grade-1,
            "crown_m": crown+grade-1, "seed": grade, "rule": source,
        }))
        separation.add(p)
        return True

    # Courtyards may use a profile outside the initial hero bounds without
    # turning on road and green planting across campus. Use the same spacing
    # hash and instance parameters as every other planting source.
    for ident, geom, profile in sorted(courtyards, key=lambda item: item[0]):
        if campus_allowed is None:
            global_spec = {k:v for k,v in spec.items() if k != "bounds_m"}
            campus_allowed, _ = planting_zones(layers, local, rules, global_spec, campus)
        for i, court in enumerate(court_polygons(geom, profile)):
            zone = court.intersection(campus_allowed)
            if zone.is_empty:
                continue
            species = profile.get("species", "camphor")
            crown = TREE_SIZES[species][1]
            target = math.floor(zone.area*profile.get("coverage", .16)/(math.pi*(crown/2)**2))
            if target < 1:
                continue
            gen = rng(f"{ident}/{i}/court")
            x0,y0,x1,y1 = zone.bounds
            placed = 0
            for j in range(target*30):
                p = zone.representative_point() if j == 0 else Point(gen.uniform(x0,x1),gen.uniform(y0,y1))
                if add(p, species, "courtyard", gen, zone):
                    placed += 1
                if placed == target:
                    break

    # These shore offsets go on the dry side; for concave banks use the
    # polygon buffer, not centroids or normals that may cross back into water.
    shore = spec.get("shore", {})
    for props, g in spatial["waters"]:
        if props["id"] not in shore.get("water_ids", ()):
            continue
        gen = rng(props["id"])
        bank = g.buffer(shore["offset_m"]).boundary
        for line in getattr(bank, "geoms", [bank]):
            for i in range(int(line.length/shore["spacing_m"])):
                t = (i+.5)*shore["spacing_m"]+gen.uniform(-.9,.9)
                p = line.interpolate(t)
                add(p, "willow", "shore", gen)

    for props, geom in spatial["ways"]:
        route = spec["roads"].get(props["kind"])
        if not route:
            continue
        gen = rng(props["id"])
        pitch = route["spacing_m"]
        for line in getattr(geom, "geoms", [geom]):
            if line.length < route.get("min_length_m", 15):
                continue
            # A short secant smooths small turns while retaining the sign of
            # left/right. Consecutive samples on each side are 6–8 m apart.
            for i in range(int(line.length/pitch)):
                t = (i+.5)*pitch
                p, a, b = (line.interpolate(s) for s in (t,t-1,t+1))
                dx,dy = b.x-a.x,b.y-a.y
                length = math.hypot(dx,dy)
                if length < .01:
                    continue
                d = (rules["ways"][props["kind"]]["width_m"]/2 + route["offset_m"])/length
                for side in (-1,1):
                    add(Point(p.x-side*dy*d, p.y+side*dx*d), route["species"], "road", gen)

    # Seed clusters inside individual mapped greens, then accept only samples
    # separated by the disc radius. Small greens still keep their own seed.
    green = spec["greens"]
    for props, g in spatial["greens"]:
        g = g.intersection(allowed)
        gen = rng(props["id"])
        for patch in getattr(g, "geoms", [g]):
            if patch.geom_type != "Polygon" or patch.area < green["minimum_area_m2"]:
                continue
            x0,y0,x1,y1 = patch.bounds
            seeds = [patch.representative_point()]
            count = min(24, max(1, round(patch.area/green["area_per_cluster_m2"])))
            for _ in range(count*14):
                if len(seeds) >= count:
                    break
                p = Point(gen.uniform(x0,x1),gen.uniform(y0,y1))
                if patch.contains(p) and all(p.distance(q) > green["cluster_radius_m"] for q in seeds):
                    seeds.append(p)
            for seed in seeds:
                for i in range(green["attempts_per_cluster"]):
                    if i == 0:
                        p = seed
                    else:
                        a = gen.random()*math.tau
                        r = math.sqrt(gen.random())*green["cluster_radius_m"]
                        p = Point(seed.x+r*math.cos(a),seed.y+r*math.sin(a))
                    if patch.contains(p):
                        add(p, gen.choices(green["species"],weights=green["weights"])[0], "green", gen)
    def plant_beds(entries):
        nonlocal campus_allowed
        for ident, planted, profile in sorted(entries, key=lambda item: item[0]):
            if campus_allowed is None:
                campus_allowed, _ = planting_zones(layers, local, rules,
                    {k:v for k,v in spec.items() if k != "bounds_m"}, campus)
            zone = planted.intersection(campus_allowed).buffer(-profile["setback_m"])
            if zone.is_empty:
                continue
            x0,y0,x1,y1=zone.bounds
            species=profile["species"]
            size=profile["size_factor"]
            count=round(zone.area*profile["coverage"]/(math.pi*(TREE_SIZES[species][1]*size/2)**2))
            source=profile.get("source","forecourt")
            gen=rng(ident+"/"+source)
            placed=0
            for _ in range(35*count):
                pt=Point(gen.uniform(x0,x1),gen.uniform(y0,y1))
                if add(pt,species,source,gen,zone):
                    for prop in ("height_m","crown_m"):
                        trees[-1][1][prop]=max(1,round(trees[-1][1][prop]*size))
                    placed+=1
                    if placed>=count:
                        break
    # Keep existing forecourts, woodland and all older placements unchanged.
    plant_beds(front_beds)
    # Woodlands have their own close spacing, retain existing trees, and stop at
    # the named map green plus the author-selected extent. Distant grounds never
    # turn into woodland merely because an exterior observation exists.
    for profile in sorted(woodlands, key=lambda e:e["id"]):
        from .forecourt import selected
        area, = selected(layers['greens'], [profile['green']], local)
        anchor, = selected(layers['places'], [profile['anchor']], local)
        extent = translate(Polygon(profile["extent_m"]), anchor.x, anchor.y)
        if not extent.is_valid:
            raise ValueError(f"invalid woodland extent: {profile['id']}")
        if campus_allowed is None:
            global_spec = {k:v for k,v in spec.items() if k != "bounds_m"}
            campus_allowed, _ = planting_zones(layers, local, rules, global_spec, campus)
        zone = extent.intersection(area).intersection(campus_allowed).buffer(-profile["setback_m"])
        gen = rng(profile["id"]+"/woodland")
        spacing = Spacing(profile["minimum_spacing_m"])
        for p in fixed:
            spacing.add(p)
        for p,_ in trees:
            spacing.add(p)
        _woodland(trees, zone, spacing, gen, profile)
    if residence_beds:
        for pt,_ in trees:
            separation.add(pt)
        plant_beds(residence_beds)
    return trees


def _woodland(trees, zone, spacing, gen, profile):
    """Poisson-disk stands with a compact palette and a controlled autumn fraction."""
    species = list(profile['species'])
    weights = list(profile['species'].values())
    autumn = profile['autumn_species']
    ratio = profile['autumn_fraction']
    if not 0 <= ratio <= 1 or autumn not in species:
        raise ValueError('invalid woodland autumn profile')
    radius = spacing.size
    sites = []
    skirt = profile.get('edge_m',0.)
    for poly in sorted(getattr(zone,'geoms',(zone,)), key=lambda g:(-g.area,g.bounds)):
        if poly.geom_type != 'Polygon' or poly.area < 32.:
            continue
        goal = round(poly.area*profile['density_per_ha']/10000)
        if goal <= 0:
            continue
        active = []
        placed = 0

        def add_here(p):
            nonlocal placed
            if not poly.contains(p) or spacing.near(p):
                return False
            if skirt:
                cover = min(1.,.18+.82*poly.boundary.distance(p)/skirt)
                if gen.random() > cover:
                    return False
            sites.append(p)
            active.append(p)
            spacing.add(p)
            placed += 1
            return True

        west,south,east,north = poly.bounds
        attempts = 0
        # Try a new seed if clearings or pre-existing trees divide a polygon
        # into disjoint patches for this minimum separation.
        while placed < goal and attempts < 80:
            if not active:
                q = poly.representative_point() if attempts == 0 else Point(
                    gen.uniform(west,east),gen.uniform(south,north))
                attempts += 1
                add_here(q)
                continue
            i = gen.randrange(len(active))
            centre = active[i]
            for _ in range(24):
                ang = gen.uniform(0,math.tau)
                rad = radius*math.sqrt(gen.uniform(1,4))
                if add_here(Point(centre.x+rad*math.cos(ang),centre.y+rad*math.sin(ang))):
                    break
            else:
                active[i] = active[-1]
                active.pop()
    # Slowly varying patches make the colour read at aerial distance. A little
    # independent variation mixes the two leaf states at each patch edge.
    autumn_scale = math.tau/profile.get('autumn_patch_m',47.)
    def tone(i):
        x,y = sites[i].x*autumn_scale,sites[i].y*autumn_scale
        return math.sin(x*.71+y*.36)+.55*math.sin(y*.73-x*.47)+gen.uniform(-.62,.62)

    ranked = sorted(range(len(sites)),key=tone,reverse=True)
    turning = set(ranked[:round(len(ranked)*ratio)])
    for i,p in enumerate(sites):
        tree = autumn if i in turning else gen.choices(species,weights=weights)[0]
        height,crown = TREE_SIZES[tree]
        grade = gen.randrange(3)
        trees.append((p, {'species':tree,'height_m':height+grade-1,'crown_m':crown+grade-1,
                          'seed':grade,'rule':'woodland','autumn':i in turning,
                          'yaw':gen.uniform(0,math.tau)}))
