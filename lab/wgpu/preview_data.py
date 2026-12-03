"""Bundle a pinned twin export plus small browser indices from the corresponding authored layers."""
import hashlib
import json
import shutil
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def index(scene_root, manifest):
    # Import these only when explicitly packaging the scene with the existing Python environment.
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform

    layers = scene_root / "map" / "layers"

    def read(name):
        return {row["properties"]["id"]: row for row in load(layers / f"{name}.geojson")["features"]}

    if manifest["crs"] != "EPSG:32650":
        raise ValueError("preview needs the scene's UTM metre grid")
    ox, oy = manifest["origin_easting_northing"]
    project = Transformer.from_crs("EPSG:4326", manifest["crs"], always_xy=True).transform
    unproject = Transformer.from_crs(manifest["crs"], "EPSG:4326", always_xy=True).transform

    def xy(x, y, _z=None):
        u, v = project(x, y)
        return u - ox, v - oy

    def local(f):
        return transform(xy, shape(f["geometry"]))

    def fl(v):
        return round(float(v), 2)

    def geoxy(x,y):
        return [round(v,8) for v in unproject(x+ox,y+oy)]

    def anchor(x,y,z):
        return [*geoxy(x,y),fl(z)]

    def outline(g, tolerance):
        g = g.simplify(tolerance)
        out = []
        for part in getattr(g, "geoms", [g]):
            for ring in [part.exterior, *part.interiors]:
                points = [geoxy(x,y) for x,y in ring.coords[:-1]]
                if len(points) >= 3:
                    out.append(points)
        return out

    maps, room_map = read("buildings"), read("rooms")
    numbers = {bid: i for i,bid in enumerate(manifest["buildings"])}
    if set(numbers) != set(maps) or set(manifest["rooms"]) != set(room_map):
        raise ValueError("scene and authored building/room identities disagree; compile the same revision first")
    campus = local(read("campuses")["仙林"])
    if abs(campus.centroid.x) > .002 or abs(campus.centroid.y) > .002:
        raise ValueError("scene origin and authored campus do not match")
    top_m = {}
    for row in read("building_forms").values():
        p = row["properties"]
        if p["top"] - p["base"] >= .6:
            top_m[p["building"]] = max(top_m.get(p["building"],0),p["top"])
    grammars = {g["id"]: g for g in (load(p) for p in (scene_root / "twin" / "buildings").glob("*.json"))}
    buildings, rooms = [], []
    building_rank = {"图书馆":5, "行政":4, "食堂":4, "教学楼":4, "体育":3, "场馆":3, "学院":3}
    for bid in manifest["buildings"]:
        f = maps[bid]; p = f["properties"]; geom = local(f)
        point = geom.representative_point()
        x0,y0,x1,y1 = geom.bounds
        name, category = p.get("name",""), p.get("category","建筑")
        buildings.append({"id":bid, "name":name, "category":category,
                          "aliases":p.get("aliases",[]), "levels":p["levels"],
                          "anchor":anchor(point.x,point.y,p["height_m"]+1.05),
                          "outline":outline(geom,.7), "rank":building_rank.get(category,1),
                          "radius":fl(max(48,1.38*max(x1-x0,y1-y0)))})

    for rid in manifest["rooms"]:
        row = room_map[rid]; p = row["properties"]
        bid, _, floor = p["parent"].rpartition("/")
        b = buildings[numbers[bid]]
        name = p.get("name") or rid.rsplit("-",1)[-1]
        room = {"id":rid, "name":name, "titleText":p.get("title",""), "building":numbers[bid], "floor":floor}
        if row.get("geometry") and floor.isascii() and floor.isdecimal() and 1 <= int(floor) <= b["levels"]:
            heights = grammars.get(bid,{}).get("storeys",{})
            levels, top = b["levels"], top_m.get(bid,b["anchor"][2]-1.05)
            ground = heights.get("ground_m",top/levels)
            storeys = heights.get("levels_m",[ground]+[(top-ground)/max(1,levels-1)]*(levels-1))
            n = int(floor) - 1
            if n < len(storeys):
                g = local(row)
                point = g.representative_point()
                z = sum(storeys[:n]) + 1.2   # label above the model floor, not measured indoors
                room.update(anchor=anchor(point.x,point.y,z),outline=outline(g,.23))
        rooms.append(room)
    places = []
    authored = read("places")
    anchors = {p["id"]:p for p in manifest.get("place_anchors",[])}
    place_rank = {"校门":5, "图书馆":4, "地铁站":4, "公交站":3, "景观":3, "体育":3, "场馆":3}
    for pid,row in sorted(authored.items()):
        p = row["properties"]
        if not p.get("name") or not pid.startswith("仙林/") or not row.get("geometry"):
            continue
        point = local(row)
        if point.geom_type != "Point" or not campus.covers(point):
            continue
        category = p.get("category","")
        scope = p.get("position_scope")
        place = {"id":pid,"name":p["name"],"rank":place_rank.get(category,1)}
        if scope == "precinct":
            parent = authored.get(p.get("parent"))
            if parent and parent.get("geometry"):
                zone = local(parent)
                if zone.geom_type == "Point" and campus.covers(zone):
                    place.update(anchor=anchor(zone.x,zone.y,1.1), rank=0)
        elif scope != "address":
            if pid in anchors:
                x,y,z = anchors[pid]["position_m"]
                # Floor-located places retain the authored XY, but an interior
                # label is raised above the roof when seen from outside.
                bid = anchors[pid]["floor"].rpartition("/")[0]
                roof = buildings[numbers[bid]]["anchor"][2] if bid in numbers else z+1.1
                place["anchor"] = anchor(x,y,max(z+1.1,roof))
            else:
                place["anchor"] = anchor(point.x,point.y,1.1)
        places.append(place)
    return {"version":2,"origin":[ox,oy],"buildings":buildings,"rooms":rooms,"places":places}


def bundle(scene_root, source, dest):
    manifest = load(source / "manifest.json")
    if manifest["format"] != "njupt-twin/1" or manifest["pack"] != "twin.pack":
        raise ValueError("unexpected scene contract")
    end = 0
    for s in [manifest["eager"],manifest["palette"],*manifest["chunks"]]:
        if s["offset"] != end or s["length"] < 32:
            raise ValueError("the pack table is not contiguous")
        end += s["length"]
    if (source / "twin.pack").stat().st_size != end:
        raise ValueError("pack length disagrees with manifest")
    labels = index(scene_root,manifest)
    dest.mkdir(parents=True,exist_ok=True)
    for name in ("manifest.json","twin.pack"):
        if (source / name).resolve() != (dest / name).resolve():
            shutil.copyfile(source / name,dest / name)
    (dest / "labels.json").write_bytes(
        json.dumps(labels,ensure_ascii=False,separators=(",", ":")).encode("utf-8"))
    return manifest, {
        "named_buildings":sum(bool(b["name"]) for b in labels["buildings"]),
        "rooms":len(labels["rooms"]), "places_within_campus":len(labels["places"]),
        "spatial_place_labels":sum("anchor" in p for p in labels["places"]),
        "manifest_sha256":hashlib.sha256((dest / "manifest.json").read_bytes()).hexdigest(),
        "pack_sha256":hashlib.sha256((dest / "twin.pack").read_bytes()).hexdigest(),
    }
