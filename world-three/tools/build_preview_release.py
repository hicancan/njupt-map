"""Build the deterministic South Gate + library + bookshop preview release."""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import copy
import hashlib
import json
from pathlib import Path
from math import floor, isclose
import gzip
import tarfile
import shutil
import subprocess
import sys


def write(root, relative, data):
    contents = (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)
    return {"file": relative, "sha256": hashlib.sha256(contents).hexdigest(), "bytes": len(contents)}


def stage(source, pack, checkpoint, out):
    # The existing appearance compiler owns the surface geometry, datum and
    # materials. This adapter supplies a rectangular extent, not new grades.
    sys.path[:0] = [str(source / "world-three/truth"), str(source)]
    from compile import ROOT, save
    from context import Mesh, proxies, terrain, trees, library_row
    from south_gate import GateScene, GATE, HALL, face_groups, perimeter_grade, registered_trees
    from src.map.basin_aprons import aprons
    from src.map.gateway_scene import basin_walls
    from src.world.spawn import WEST_APPROACH_SPAWN_XZ
    from teach1_south import TEACH1, build_teach1
    from teach2_south import TEACH2, build_teach2
    from round_hall import build_hall
    from plaza import plaza_finishes
    from entries import install
    from riser_paint import bind_risers
    from export import compile_model
    from shapely import set_precision
    from shapely.geometry import box, LineString, Point

    if out.exists() and any(out.iterdir()):
        raise ValueError("stage in a new directory")
    manifest = json.loads((checkpoint / "manifest.json").read_bytes())
    if not isinstance(manifest["cameras"], dict):
        raise ValueError("expected the pinned pilot's keyed camera manifest")
    scene = GateScene(pack)
    specs = [scene.spec(name) for name in ("bookshop", "library-sw")]
    for spec in specs:
        pose = spec["cameras"][0]
        if manifest["cameras"][pose["id"]] != pose or manifest["source_commit"] != spec["map_commit"]:
            raise ValueError("checkpoint and ground do not share pinned camera and source")
    x, n = WEST_APPROACH_SPAWN_XZ
    eye = scene.grade(x,n)+1.6
    spawn = dict(position=[x,eye,-n], target=[x,eye,-n-1], vfov=65)
    manifest["preview_starts"] = {"south-gate": spawn}
    specs.append(dict(site_id="south-gate", cameras=[spawn]))
    size = 64
    area = box(-128, -896, 384, -128)
    ground = Mesh()
    basin, = basin_walls(ROOT, scene.layers, scene.local)
    patches = tuple(aprons(ROOT, scene.layers, scene.local, scene.materials))
    overlays = [("@pool", basin.basin), *((mat, poly) for patch in patches for mat,poly in patch.faces)]
    height, triangles = terrain(scene, specs, ground, area, foreground=overlays, omit={"@pool"},
                                grade_source=perimeter_grade(scene, basin.basin))
    if basin.basin.covers(Point(x,n)):
        raise ValueError("camera starts in the South Gate basin")
    records = face_groups(scene, height, west_booth=True)
    collision = records.pop("collision")
    canopy, exclusions = registered_trees(scene, area.intersection(box(-128,-896,384,-704)), height, collision)
    legacy_trees, _ = trees(scene, box(-128,-704,384,-128), height)
    legacy_trees.extend(library_row(scene, box(-128,-704,384,-128), height, legacy_trees))

    def mesh_data(mesh, is_ground):
        return {
            "schema": "world-three-context/v1",
            "positions_enu": [c for v in mesh.positions for c in v],
            "groups": [
                {"id": mat, "color": scene.materials[mat]["base_color"], "indices": idx,
                 "roughness": scene.materials[mat]["roughness"], "support": is_ground and mat != "water"}
                for mat, idx in sorted(mesh.groups.items())
            ],
        }

    vertices = list(ground.positions)
    edges = defaultdict(int)
    area2 = 0.0
    for indices in ground.groups.values():
        for i in range(0, len(indices), 3):
            a, b, c = indices[i:i + 3]
            ax, ay, _ = vertices[a]
            bx, by, _ = vertices[b]
            cx, cy, _ = vertices[c]
            area2 += (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            for q, r in ((a, b), (b, c), (c, a)):
                edges[tuple(sorted((q, r)))] += 1

    def on_same_border(p, q):
        return any(p[axis] == q[axis] == area.bounds[k] for k, axis in enumerate((0, 1, 0, 1)))

    pool = set_precision(basin.basin, .001)
    pool_border = pool.boundary.buffer(.0015)
    def on_pool_border(a, b):
        return pool_border.covers(LineString([a[:2], b[:2]]))
    # Pool is modeled once at its physical waterline by south-gate.glb.
    # The ground has a hole there; draping an extra water surface at the
    # neighboring dry grade would hide the gold wall and duplicate the water.
    expected_area = area.difference(pool).area
    bad_edges = [(a,b,count) for (a,b),count in edges.items()
                 if count not in (1,2)
                 or (count == 1 and not (on_same_border(vertices[a], vertices[b])
                                         or on_pool_border(vertices[a], vertices[b])))
                 or (count == 2 and on_same_border(vertices[a], vertices[b]))]
    if not isclose(area2 / 2, expected_area, rel_tol=0, abs_tol=.02) or bad_edges:
        raise ValueError(f"ground fails welded area and edge-incidence checks: "
                         f"area delta {area2 / 2 - expected_area}; "
                         f"{len(bad_edges)} edges: "
                         f"{[(vertices[a],vertices[b],c) for a,b,c in bad_edges[:4]]}")


    data = mesh_data(ground, True)
    data["trees"] = [*legacy_trees, *canopy]
    data["tree_style"] = "mixed-campus"
    data["tree_exclusions"] = exclusions
    data["paving_finishes"] = plaza_finishes(scene, patches, basin.basin)
    for g in data["groups"]:
        g["ground_triangles"] = len(g["indices"])//3
    for entry in scene.entries:
        install(data, entry, scene.seat(entry.owner), scene.materials[entry.material])
    bind_risers(data, scene.entries, scene.seat)
    # New entry groups are appended by the transition compiler.
    for g in data["groups"]:
        g["support"] = g["id"] != "water"
    manifest["context"] = write(out, "ground.json", data)
    x0, n0, x1, n1 = area.bounds
    manifest["terrain"] = {"bounds": [x0, -n1, x1, -n0], "minimumUp": min(v[2] for v in vertices)}
    manifest["ground_source"] = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    hosts = {GATE,HALL,TEACH1,TEACH2,*scene.hosts.values()}
    bins = defaultdict(list)
    missing_proxies = []
    for feature in scene.layers["buildings"]:
        if not feature["geometry"] or feature["properties"]["id"] in hosts:
            continue
        footprint = scene.polygon(feature)
        if footprint.intersects(area):
            key = feature["properties"]["id"]
            author_file = source / "twin/buildings" / (key.split("/", 1)[1] + ".json")
            if not author_file.is_file():
                missing_proxies.append(key)
                continue
            c = footprint.centroid
            bins[floor(c.x / size), floor(-c.y / size)].append(feature)

    chunks = []
    background = copy(scene)
    for (col, row), features in sorted(bins.items()):
        # Keep each proxy whole, even when it extends outside its owner cell.
        # Schedule against its actual bounding box, not its centroid cell.
        background.layers = {**scene.layers, "buildings": features}
        mesh = Mesh()
        proxies(background, area, mesh, authored_hosts=hosts)
        if not mesh.positions:
            continue
        xs, ns, _ = zip(*mesh.positions)
        bounds = [min(xs), -max(ns), max(xs), -min(ns)]
        ref = write(out, f"blocks/{col}_{row}.json", mesh_data(mesh, False))
        chunks.append({**ref, "bounds": bounds})
    manifest["chunks"] = chunks
    manifest["missing_proxy_authors"] = sorted(missing_proxies)

    # Two authored assets use a shared bundle and are not tied to camera mode.
    for row in manifest["models"]:
        file = checkpoint / row["file"]
        data = file.read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError("checkpoint model checksum mismatch")
        shutil.copyfile(file, out / row["file"])
        model_pose = manifest["cameras"][row["cameras"][0]]["position"]
        e, _, s = model_pose
        # Keep each authored asset eligible when approaching it from any camera.
        # These are conservative load ranges about the signed pilot cameras,
        # not physical footprint bounds.
        row["bounds"] = [e - 52, s - 52, e + 52, s + 52]
        row["bytes"] = len(data)
    added = [
        ("south-gate", records),
        ("round-hall", build_hall(scene)),
        ("teach1-south", build_teach1(scene, include_west=True)),
        ("teach2-south", build_teach2(scene)),
    ]
    from tempfile import TemporaryDirectory
    from build_checkpoint import BLENDER, sha
    blender = shutil.which("blender")
    if not blender or sha(Path(blender)) != BLENDER:
        raise ValueError("expected the pinned Blender 4.3.2 executable")
    with TemporaryDirectory() as temporary:
        for key, spec in added:
            draft = Path(temporary)/f"{key}.json"
            save(draft, spec)
            p = out/f"{key}.glb"
            report = compile_model(ROOT/"world-three/authors"/(key.replace("-","_")+".py"),
                                   draft, p, blender)
            e, n = zip(*(pos[:2] for group in spec["groups"].values()
                         for row in group for pos in row["positions"]))
            actual = [min(e), -max(n), max(e), -min(n)]
            manifest["models"].append(dict(file=p.name,bytes=p.stat().st_size,sha256=report["sha256"],
                                           bounds=actual, cameras=[]))
    manifest["collision_authoring"] = collision
    shutil.copytree(checkpoint / "basis", out / "basis")
    write(out, "manifest.json", manifest)
    print(json.dumps({"triangles": triangles, "ground_bytes": manifest["context"]["bytes"],
                      "coverage_m2": area.area, "proxy_blocks": len(chunks),
                      "proxy_bytes": sum(c["bytes"] for c in chunks), "missing_proxy_authors": len(missing_proxies)}, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "pack", "checkpoint", "out"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--archive", type=Path, required=True)
    a = p.parse_args()
    stage(a.source.resolve(), a.pack.resolve(), a.checkpoint.resolve(), a.out.resolve())
    with a.archive.open("xb") as fp, gzip.GzipFile(filename="", fileobj=fp, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w|", format=tarfile.USTAR_FORMAT) as tf:
            for member in sorted(a.out.rglob("*")):
                if member.is_file():
                    item = tarfile.TarInfo(member.relative_to(a.out).as_posix())
                    item.mode, item.size = 0o644, member.stat().st_size
                    with member.open("rb") as body:
                        tf.addfile(item, body)
