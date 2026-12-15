"""Verify the pinned external panorama source against the registered controls."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys


from src.map.authored import ROOT

SOURCE_ID = "njupt-panorama"
INDEX = Path("bindings/panoramas/source-index.json")
ARCHIVE = Path("observations/panoramas/scenes.json")


def unique(rows, key):
    out = {r[key].casefold(): r for r in rows}
    if len(out) != len(rows):
        raise ValueError("ambiguous panorama scene names")
    return out


def angles(h):
    az, el = float(h["ath"]), float(h["atv"])
    if not (math.isfinite(az) and math.isfinite(el)):
        raise ValueError("nonfinite hotspot direction")
    return az, el


def check_projection(incoming, archived, runtime):
    new, old = unique(incoming, "name"), unique(archived, "scene")
    if new.keys() != old.keys():
        raise ValueError("scene inventory differs")
    labels, links, ground_links = 0, 0, 0
    north = {}
    for sid, scene in new.items():
        row = old[sid]
        if (scene["campus"], scene["aerial"], scene["face"], scene["tiles"]) != (
            row["campus"], row["view"] == "air", row["face"], row["tiles"]
        ):
            raise ValueError(f"cube layout or campus differs: {sid}")
        if scene["aerial"]:
            if (scene["lng"], scene["lat"]) != (row["lng"], row["lat"]):
                raise ValueError(f"aerial geotag differs: {sid}")
            n = float(scene["north"])
            if not math.isfinite(n):
                raise ValueError(f"invalid geographic north: {sid}")
            north[sid] = n
        new_labels = Counter(
            (h["name"], *angles(h), h["label"].strip())
            for h in scene["hotspots"] if h.get("label", "").strip()
        )
        old_labels = Counter(
            (h["name"], *angles(h), h["text"].strip())
            for h in row["links"] if h.get("text", "").strip()
        )
        if new_labels != old_labels:
            raise ValueError(f"identifiable building annotations differ: {sid}")
        labels += new_labels.total()
        new_links = Counter(
            (h["scene"].casefold(), *angles(h)) for h in scene["hotspots"]
            if h.get("scene", "").casefold() in new
        )
        links += new_links.total()
        if scene["aerial"]:
            previous_links = Counter(
                (h["name"].casefold(), *angles(h)) for h in row["links"]
                if h["name"].casefold() in old
            )
            if new_links != previous_links:
                raise ValueError(f"aerial navigation angles differ: {sid}")
        elif scene["campus"] == "仙林":
            previous_links = Counter(
                (h["target"].casefold(), *angles(h))
                for h in runtime[sid]["scene_navigation_icons"]
                if h["target"].casefold() in new
            )
            if new_links != previous_links:
                raise ValueError(f"Xianlin scene-local links differ: {sid}")
            ground_links += new_links.total()
    counts = Counter(
        ("xianlin" if s["campus"] == "仙林" else "sanpailou") + ("_aerial" if s["aerial"] else "_ground")
        for s in new.values()
    )
    aliases = {k: s["name"] for k, s in new.items() if s["name"] != old[k]["scene"]}
    return north, dict(counts, scenes=len(new), named_building_labels=labels,
                       valid_navigation_links=links, xianlin_ground_navigation_links=ground_links), aliases


def git(source, *args):
    # Read only from the existing source clone. This code never fetches or authenticates.
    return subprocess.check_output(["git", "-C", str(source), *args])


def generate(source, root=ROOT):
    source = source.resolve()
    registration = json.loads((root / "observations/catalog.json").read_bytes())["sources"][SOURCE_ID]
    revision = registration["external_repository"]["revision"]
    tour = source / "tour.xml"
    parser = source / "tools/scenes.py"
    digest = sha256(git(source, "show", revision + ":tour.xml")).hexdigest()
    if digest != registration["external_repository"]["tour_xml_sha256"]:
        raise ValueError("registered XML digest differs from the source revision")
    if tour.is_symlink() or sha256(tour.read_bytes()).hexdigest() != digest:
        raise ValueError("source checkout differs from the pinned tour.xml")
    code = git(source, "show", revision + ":tools/scenes.py").decode("utf-8")
    if parser.is_symlink() or parser.read_text(encoding="utf-8") != code.replace("\r\n", "\n"):
        raise ValueError("source checkout differs from the pinned parser")
    scenes = json.loads(subprocess.check_output(
        [sys.executable, "-I", "-B", "-X", "utf8", str(parser)], cwd=source,
    ))
    runtime = json.loads((root / "bindings/panoramas/runtime-reference.json").read_bytes())
    archive = (root / ARCHIVE).read_bytes()
    north, counts, aliases = check_projection(
        scenes, json.loads(archive)["scenes"], runtime["scenes"],
    )
    paths = git(source, "ls-tree", "-r", "-z", "--name-only", revision).split(b"\0")
    counts.update(tiles=sum(p.startswith(b"panos/") and p.endswith(b".jpg") for p in paths),
                  videos=sum(p.endswith((b".mp4", b".webm")) for p in paths))
    return {
        "format": "njupt-panorama-source-index/1",
        "source_id": SOURCE_ID, "revision": revision, "tour_xml_sha256": digest,
        "geotag_reference": registration["external_repository"]["geotag_reference"],
        "archived_observation_projection_sha256": sha256(archive).hexdigest(),
        "north_degrees_definition": "clockwise panorama ath that points to geographic true north",
        "north_deg": north, "counts": counts, "source_name_case_aliases": aliases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="local clone containing the registered XML and parser")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = generate(args.source)
    encoded = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    if args.check:
        if (ROOT / INDEX).read_text(encoding="utf-8") != encoded:
            parser.error("derived bindings differ from the pinned source")
    else:
        (ROOT / INDEX).write_text(encoded, encoding="utf-8", newline="\n")
    print(json.dumps(data["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
