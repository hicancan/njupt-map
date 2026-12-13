"""Extend the pinned preview with streamed campus ground and map-derived buildings."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from scene_inputs import isolated_inputs

ROOT = Path(__file__).resolve().parents[2]
BASE_SHA = "fe352273b20c950cb748162d3abbf6dd56db92a5e9dc5b6fb4616d3634b04414"
BASE_SIZE = 965_195
BASE_SOURCE = "40b97ec6d68538f3152b9eef818d354e82c1c848"
FORM_SOURCE = "9be44a3919a0c192086ca6da800a7a5e76a636ba"
FORM_SHA = "b4b4558d21f6699efafe54e0b63b22a599e90978320702c00bb28e7193099054"
SAFE = re.compile(r"(?:[a-z0-9_-]+/)*[a-z0-9_-]+[.](?:json|glb)\Z")
BASIS = {"basis/basis_transcoder.js", "basis/basis_transcoder.wasm"}
MODELS = {"bookshop.glb", "library-sw.glb", "south-gate.glb", "round-hall.glb",
          "teach1-south.glb", "teach2-south.glb"}
MAX_STATIC = 24_000_000
MAX_FILES = 512


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode()


def write(out, relative, data):
    path = out / relative
    payload = json_bytes(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(payload)
    return {"file": relative, "sha256": sha(payload), "bytes": len(payload)}


def read_base(path):
    with path.open("rb") as stream:
        data = stream.read(BASE_SIZE + 1)
    if len(data) != BASE_SIZE or sha(data) != BASE_SHA:
        raise ValueError("expected exact v0.1.2 preview archive")
    files = {}
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive:
            if (not entry.isfile() or entry.name in files or
                    (entry.name not in BASIS and not SAFE.fullmatch(entry.name))):
                raise ValueError("unexpected baseline archive item")
            files[entry.name] = archive.extractfile(entry).read()
    manifest = json.loads(files["manifest.json"])
    if manifest["ground_source"] != BASE_SOURCE or {m["file"] for m in manifest["models"]} != MODELS:
        raise ValueError("unexpected baseline provenance/models")
    expected = {"manifest.json", *BASIS}
    for item in (manifest["context"], *manifest["models"], *manifest["chunks"]):
        name = item["file"]
        if name in expected or sha(files[name]) != item["sha256"] or len(files[name]) != item["bytes"]:
            raise ValueError(f"invalid baseline member: {name}")
        expected.add(name)
    if files.keys() != expected:
        raise ValueError("unaccounted baseline asset")
    return manifest, files


def form_layer():
    body = git("show", f"{FORM_SOURCE}:map/layers/building_forms.geojson")
    if sha(body) != FORM_SHA:
        raise ValueError("unexpected main building forms")
    forms = json.loads(body)["features"]
    if len(forms) != 477 or len({f["properties"]["id"] for f in forms}) != 477:
        raise ValueError("expected all 477 distinct map forms")
    return forms


def model_bounds(data):
    """Manifest culling must follow the frozen geometry, not the old camera fan."""
    from math import ceil, floor

    magic, version, total, size, kind = struct.unpack_from("<4sIIII", data)
    if (magic, version, total, kind) != (b"glTF", 2, len(data), 0x4E4F534A):
        raise ValueError("invalid frozen model")
    d = json.loads(data[20:20+size])
    node, = d["nodes"]
    if set(node) != {"mesh", "scale", "translation"}:
        raise ValueError("the frozen mesh transform no longer has known axes")
    position = [d["accessors"][p["attributes"]["POSITION"]]
                for p in d["meshes"][node["mesh"]]["primitives"]]
    ds, ts = node["scale"], node["translation"]
    if min(ds) <= 0:
        raise ValueError("unexpected frozen model scale")
    low = lambda axis: floor(min(p["min"][axis] for p in position)*ds[axis]*1000 + ts[axis]*1000)/1000
    high = lambda axis: ceil(max(p["max"][axis] for p in position)*ds[axis]*1000 + ts[axis]*1000)/1000
    return [low(0), low(2), high(0), high(2)]

def preview_starts(manifest, ground, *, library_approach=False):
    """Find dry support for public approach points inside the unchanged starter TIN."""
    import numpy as np
    from shapely.geometry import Point, Polygon
    from shapely.strtree import STRtree

    xyz = np.asarray(ground["positions_enu"]).reshape(-1, 3)
    tris = [xyz[np.asarray(group["indices"]).reshape(-1, 3)]
            for group in ground["groups"] if group.get("support") and group["indices"]]
    vertices = np.concatenate(tris, axis=0)
    index = STRtree([Polygon(tri[:, :2]) for tri in vertices])

    def seat(e, n):
        elevations = []
        for i in index.query(Point(e, n), predicate="intersects"):
            tri = vertices[i]
            weights = np.linalg.solve(np.vstack([tri[:, :2].T, np.ones(3)]), [e, n, 1.0])
            elevations.append(float(weights @ tri[:, 2]))
        if not elevations:
            raise ValueError(f"approach point lacks dry support: {e}/{n}")
        return max(elevations)

    def start(e, n, de, dn):
        h = seat(e, n)
        if max(abs(seat(e + x, n + y) - h)
               for x, y in ((.3, 0), (-.3, 0), (0, .3), (0, -.3))) > .18:
            raise ValueError("approach point does not have near-level foot clearance")
        eye = round(h + 1.6, 6)
        return {"position": [e, eye, -n], "target": [round(e + de, 6), eye, round(-n - dn, 6)],
                "vfov": 65}

    meilan = manifest["cameras"]["W1"]["position"]
    if library_approach:
        from library_approach import west_start
        library = west_start(ground, start)
    else:
        library = start(56.16, -193.0, 1.0, 0.0)
    return {**manifest["preview_starts"],
            # 0531 (Teaching 2 east spine).
            "library": library,
            "teaching-area": start(44.19, -630.01, -.81, .59),
            # Public W1 forecourt, not a private observation eye.
            "meiyuan": start(meilan[0], -meilan[2], 1.0, 0.0)}

def pack_archive(out, archive, names):
    with archive.open("xb") as file, gzip.GzipFile(filename="", fileobj=file, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w|", format=tarfile.USTAR_FORMAT) as tar:
            for name in sorted(names):
                p = out / name
                member = tarfile.TarInfo(name)
                member.mode, member.size = 0o644, p.stat().st_size
                with p.open("rb") as payload:
                    tar.addfile(member, payload)


def rebuild_teach2(scene, out):
    BLENDER = "0dfe9af0f3e67643ecf15327fa5e14e7315f61d1a81afdcafe76a71b1918e2b4"
    from compile import save
    from export import compile_model
    from teach2_south import build_teach2

    blender = shutil.which("blender")
    if not blender or sha(Path(blender).read_bytes()) != BLENDER:
        raise ValueError("expected the pinned Blender 4.3.2 executable")
    with TemporaryDirectory() as temp:
        spec = Path(temp) / "teach2-south.json"
        save(spec, build_teach2(scene, teaching_wings=True))
        glb = Path(temp) / "teach2-south.glb"
        compile_model(ROOT / "world-three/authors/teach2_south.py", spec, glb, blender)
        data = glb.read_bytes()
    (out / "teach2-south.glb").write_bytes(data)
    return data


def build(base, packed_world, out, archive, receipt, *, primary_bands=False, campus_trees=False,
          teaching_identity=False, library_approach=False):
    if teaching_identity and not primary_bands:
        raise ValueError("the teaching appearance candidate requires primary window bands")
    sys.path.insert(0, str(ROOT / "world-three/truth"))
    from compile import LOCK
    from campus_forms import campus_chunks
    from campus_overview import overview
    from campus_land import iter_terrain_tiles, campus_bounds
    from south_gate import GateScene, GATE, HALL
    from teach1_south import TEACH1
    from teach2_south import TEACH2

    producer = git("rev-parse", "HEAD").decode().strip()
    git("diff", "--exit-code", "HEAD", "--", "world-three/tools", "world-three/truth")
    if teaching_identity:
        git("diff", "--exit-code", "HEAD", "--", "world-three/authors")
    manifest, files = read_base(base)
    if manifest["source_commit"] != LOCK["map_commit"]:
        raise ValueError("ground and frozen hand models refer to different input sources")
    scene = GateScene(packed_world)
    old_context = json.loads(files[manifest["context"]["file"]])
    old_bounds = list(manifest["terrain"]["bounds"])
    full_bounds = list(campus_bounds(scene, size=128))
    if not (full_bounds[0] <= old_bounds[0] and full_bounds[1] <= old_bounds[1] and
            full_bounds[2] >= old_bounds[2] and full_bounds[3] >= old_bounds[3]):
        raise ValueError("campus bounds no longer cover the existing pilot")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("use a new staging directory")
    for name, payload in files.items():
        if name == "manifest.json" or name.startswith("blocks/"):
            continue  # replace old distant proxy blocks, not the startup ground
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(payload)

    minimum = manifest["terrain"]["minimumUp"]
    ground_refs = []
    for col, row, data in iter_terrain_tiles(scene, old_context, size=128):
        bounds = [128 * col, 128 * row, 128 * (col + 1), 128 * (row + 1)]
        coords = data["positions_enu"]
        if not coords or not data["groups"]:
            raise ValueError(f"empty campus terrain {col}/{row}")
        if any(not (bounds[0] - .01 <= x <= bounds[2] + .01 and
                    bounds[1] - .01 <= -n <= bounds[3] + .01)
               for x, n in zip(coords[::3], coords[1::3], strict=True)):
            raise ValueError(f"terrain lies outside advertised bounds {col}/{row}")
        minimum = min(minimum, min(coords[2::3]))
        ground_refs.append({**write(out, f"terrain/{col}_{row}.json", data),
                            "kind": "terrain", "bounds": bounds})
    hosts = {GATE, HALL, TEACH1, TEACH2, *scene.hosts.values()}
    forms = form_layer()
    appearance = {"teaching_identity": True} if teaching_identity else {}
    refs, cover = campus_chunks(scene, out, write, authored_hosts=hosts, forms=forms,
                                bands="primary" if primary_bands else False, **appearance)
    if teaching_identity:
        files["teach2-south.glb"] = rebuild_teach2(scene, out)
    if not ground_refs or not refs or any(ref["kind"] != "skeleton" for ref in refs):
        raise ValueError("missing campus terrain or building tiles")

    manifest["preview_starts"] = preview_starts(manifest, old_context, library_approach=library_approach)
    manifest["models"] = [
        {**model, "kind": "authored", "bounds": model_bounds(data), "bytes": len(data), "sha256": sha(data)}
        for model in manifest["models"] for data in [files[model["file"]]]
    ]
    coarse = {**write(out, "overview/campus.json", overview(scene, full_bounds)),
              "kind": "overview", "bounds": full_bounds}
    tree_refs, tree_audit = [], None
    if campus_trees:
        from campus_trees import tree_chunks
        tree_refs, tree_audit = tree_chunks(scene, old_context, ground_refs, out, write,
                                            size=128, forms=forms)
        if not tree_refs or any(ref.get("kind") != "trees" for ref in tree_refs):
            raise ValueError("missing deferred campus tree tiles")
    manifest["chunks"] = sorted(ground_refs + refs + tree_refs + [coarse], key=lambda ref: ref["file"])
    manifest["terrain"].update(bounds=full_bounds, starterBounds=old_bounds, minimumUp=minimum)
    manifest["ground_source"] = producer
    if campus_trees:
        manifest["tree_materials"] = {
            k: {f: scene.materials[k][f] for f in ("base_color", "roughness")}
            for k in ("bark", "foliage")
        }
    manifest["campus_skeleton"] = {
        "schema": 1,
        "forms_source": FORM_SOURCE,
        "forms_sha256": FORM_SHA,
        "forms_total": 477,
        "terrain_chunks": len(ground_refs),
        "skeleton_chunks": len(refs),
        "authored_models": len(MODELS),
        "overview": coarse["file"],
        "primary_window_bands": primary_bands,
        "tree_chunks": len(tree_refs),
        "coverage": {"buildings": cover["buildings"], "authored_forms": cover["authored_forms"],
                     "skeleton_forms": cover["skeleton_forms"]},
        "requires_streamed_support": True,
    }
    if teaching_identity:
        manifest["campus_skeleton"]["teaching_identity"] = True
    write(out, "manifest.json", manifest)
    expected = {"manifest.json", *BASIS, manifest["context"]["file"],
                *(m["file"] for m in manifest["models"]), *(c["file"] for c in manifest["chunks"])}
    names = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    if names != expected:
        raise ValueError("staged members do not exactly match declared index")
    size = sum((out / name).stat().st_size for name in names)
    if len(names) > MAX_FILES or size > MAX_STATIC:
        raise ValueError(f"projected deployment budget exceeded: {len(names)} files / {size} B")
    pack_archive(out, archive, names)
    result = {
        "archive_sha256": sha(archive.read_bytes()), "archive_bytes": archive.stat().st_size,
        "static_bytes": size, "files": len(names), "ground_source": producer,
        "map_source": manifest["source_commit"], "building_forms_source": FORM_SOURCE,
        "packed_world_sha256": LOCK["world_pack_sha256"], "initial_ground": manifest["context"],
        "manifest_sha256": sha((out / "manifest.json").read_bytes()),
        "manifest_bytes": (out / "manifest.json").stat().st_size,
        "extent_eus": full_bounds, "campus": manifest["campus_skeleton"], "form_coverage": cover,
    }
    if tree_audit is not None:
        result["tree_coverage"] = tree_audit
    receipt.write_bytes(json_bytes(result))
    print(json_bytes({key: value for key, value in result.items()
                      if key not in {"form_coverage", "tree_coverage"}}).decode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("base", "pack", "out", "archive", "receipt"):
        parser.add_argument(f"--{argument}", type=Path, required=True)
    parser.add_argument("--primary-bands", action="store_true",
                        help="add authored storey guide lines and generic window bands to long exterior runs")
    parser.add_argument("--campus-trees", action="store_true",
                        help="stage the nonduplicate map-derived instances as optional distance tiles")
    parser.add_argument("--teaching-identity", action="store_true",
                        help="build the three building-specific teaching street elevations")
    parser.add_argument("--library-approach", action="store_true",
                        help="start below the west stair on the mapped approach path")
    args = parser.parse_args()
    with isolated_inputs(ROOT):
        build(args.base.resolve(), args.pack.resolve(), args.out.resolve(),
              args.archive.resolve(), args.receipt.resolve(), primary_bands=args.primary_bands,
              campus_trees=args.campus_trees, teaching_identity=args.teaching_identity,
              library_approach=args.library_approach)


if __name__ == "__main__":
    main()
