"""Generate and preflight a release's places.json against the deployed StuDev compiler."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
from zipfile import ZipFile

from .audit import read_columns
from .release_diff import digest
from .release_walk import check

LAYER = "map/layers/places.geojson"
NUMBER = r"(?:0|[1-9][0-9]*)"
TAG = re.compile(rf"world-v{NUMBER}(?:\.{NUMBER}){{2,3}}")
ROUTES = {"axis", "shops", "canteen", "roundhall", "lakepath"}


def tag(value):
    if not TAG.fullmatch(value):
        raise argparse.ArgumentTypeError("expected a full world-vX.Y.Z or world-vX.Y.Z.N release tag")
    return value


def authored(root, source, release_tag):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args])

    check(re.fullmatch(r"[0-9a-f]{40}", source)
          and git("rev-parse", "HEAD").decode().strip() == source, "wrong source commit")
    check(not git("status", "--porcelain", "--untracked-files=no"), "dirty release source")
    ref = f"refs/tags/{release_tag}"
    if git("tag", "--list", release_tag):
        check(git("rev-parse", ref + "^{commit}").decode().strip() == source,
              "existing tag points to a different source")
    layer = json.loads(git("show", f"{source}:{LAYER}"))
    check(layer["type"] == "FeatureCollection" and layer["name"] == "places",
          "unexpected authored place layer")
    return layer


def encode(layer, header, release_tag, source, size, pack_sha):
    grid = {key: header[key] for key in (
        "crs", "datum_height_m", "h", "origin_easting_northing", "w", "x0", "z0")}
    grid.update(axes={"+x": "east", "+y": "up", "+z": "north"}, cell_size_m=1, point_to_cell={
        "bounds": "x0 <= x < x0 + w and z0 <= z < z0 + h", "project_from": "EPSG:4326",
        "x": "floor(easting - origin_easting_northing[0])",
        "z": "floor(northing - origin_easting_northing[1])",
    })
    doc = {
        "format": "njupt-world-places/1", "version": tag(release_tag), "source_commit": source,
        "source_layer": LAYER, "type": layer["type"], "name": layer["name"], "features": layer["features"],
        "coordinates": {"axis_order": ["longitude", "latitude"], "crs": "EPSG:4326",
                        "semantics": "authored-reference-not-navigation", "units": "degrees"},
        "world": {"format": "luanti-world-pack/1", "pack": "world.pack", "bytes": size,
                  "sha256": pack_sha, "grid": grid},
    }
    return (json.dumps(doc, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
            + "\n").encode()


def pinned(path, name, expected):
    check(path.name == name and path.is_file() and not path.is_symlink(), f"expected a regular {name}")
    check(digest(path) == expected, f"wrong checksum: {name}")


def check_walk(path, source, pack_sha):
    """Bind an independently sealed five-route archive; never synthesize a pass."""
    def bound(record):
        return record["source_commit"] == source and record["pack_sha256"] == pack_sha

    with ZipFile(path) as archive:
        names = set(archive.namelist())
        check(len(names) == len(archive.namelist()), "duplicate walk evidence")
        report = json.loads(archive.read("walk-gate.json"))
        plan = json.loads(archive.read("walk-policy.json"))
        check(report["schema"] == "world-walk/v1" and report["pass"] is True
              and plan["schema"] == "world-walk-policy/v1"
              and set(report["routes"]) == set(plan["routes"]) == ROUTES, "five passing walks required")
        check(bound(report), "walk archive belongs to another pack or source")
        expected = {"walk-gate.json", "walk-policy.json"}
        for key, route in report["routes"].items():
            target = plan["routes"][key]["target"]
            check(route["status"] == "PASS" and bound(route)
                  and all(route["target"][k] == target[k] for k in ("id", "x", "z", "radius_m")),
                  f"{key}: wrong route status, endpoint or binding")
            check({"start", "end"} <= {s["kind"] for s in route["shots"]}, f"{key}: missing screenshots")
            for entry in [route["trace"], route["pulse_log"], route["client"], route["raf"], *route["shots"]]:
                name = entry["path"]
                check(name not in expected and re.fullmatch(rf"{key}/[a-zA-Z0-9][a-zA-Z0-9_.-]*", name),
                      f"{key}: unexpected evidence path")
                with archive.open(name) as f:
                    check(hashlib.file_digest(f, "sha256").hexdigest() == entry["sha256"],
                          f"{key}: evidence checksum mismatch")
                expected.add(name)
        check(names == expected, "unexpected walk attachment")


def run(args):
    layer = authored(args.root, args.source, args.release_tag)
    pinned(args.pack, "world.pack", args.pack_sha256)
    diff = json.loads(args.diff.read_bytes())
    check(diff["status"] == "passed" and diff["candidate_source"] == args.source
          and diff["candidate_sha256"] == args.pack_sha256, "release diff does not bind pack and source")
    raw = encode(layer, read_columns(args.pack, is_pack=True)[0], args.release_tag, args.source,
                 args.pack.stat().st_size, args.pack_sha256)
    places_sha = hashlib.sha256(raw).hexdigest()
    if args.action == "verify":
        pinned(args.places, "places.json", args.places_sha256)
        check(args.places.read_bytes() == raw, "places does not match the release tag, pack and source")
        pinned(args.walk, "walk-evidence.zip", args.walk_sha256)
        check_walk(args.walk, args.source, args.pack_sha256)

    # Only execute the explicitly pinned, reviewed consumer, never an import found on sys.path.
    pinned(args.arrivals, "arrivals.py", args.arrivals_sha256)
    compile_index = runpy.run_path(str(args.arrivals))["compile_index"]
    index, spawn = compile_index(json.loads(raw), args.pack.resolve(), args.pack_sha256,
                                 places_sha, with_spawn=True)
    check(spawn is not None and index["source"] == {
        "version": args.release_tag, "commit": args.source,
        "placesSha256": places_sha, "worldSha256": args.pack_sha256,
    }, "deployment does not bind release or has no valid spawn")
    ids = {f["properties"]["id"] for f in layer["features"]}
    check(set(index["places"]) | set(index["unavailable"]) == ids
          and len(index["places"]) + len(index["unavailable"]) == len(ids) == len(layer["features"]),
          "deployment omitted or duplicated place references")

    if args.action == "generate":
        check(args.places.name == "places.json", "expected output named places.json")
        with args.places.open("xb") as out:
            out.write(raw)
    return {"status": "generated" if args.action == "generate" else "passed",
            "release_tag": args.release_tag, "source_commit": args.source,
            "world_sha256": args.pack_sha256, "places_sha256": places_sha,
            "walk_sha256": getattr(args, "walk_sha256", None), "consumer_sha256": args.arrivals_sha256,
            "spawn": spawn, "arrival_count": len(index["places"]), "unavailable_count": len(index["unavailable"])}


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    common.add_argument("--release-tag", type=tag, required=True)
    common.add_argument("--source", required=True, help="approved full njupt-map commit")
    common.add_argument("--root", type=Path, required=True, help="clean asset checkout, not the tools checkout")
    common.add_argument("--diff", type=Path, required=True, help="release_diff receipt")
    common.add_argument("--pack", type=Path, required=True)
    common.add_argument("--pack-sha256", required=True)
    common.add_argument("--places", type=Path, required=True, help="new output for generate, existing file for verify")
    common.add_argument("--arrivals", type=Path, required=True, help="reviewed StuDev scripts/world/arrivals.py")
    common.add_argument("--arrivals-sha256", required=True)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("generate", parents=[common], allow_abbrev=False)
    verify = commands.add_parser("verify", parents=[common], allow_abbrev=False)
    verify.add_argument("--places-sha256", required=True)
    verify.add_argument("--walk", type=Path, required=True)
    verify.add_argument("--walk-sha256", required=True)
    print(json.dumps(run(parser.parse_args(argv)), ensure_ascii=False))


if __name__ == "__main__":
    main()
