"""Verify the pinned external panorama source against the registered controls."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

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
    if git(source, "rev-parse", "HEAD").decode().strip() != revision:
        raise ValueError("source checkout is not at the revision in observations/catalog.json")
    for item in ("tour.xml", "tools/scenes.py"):
        path = source / item
        if path.is_symlink() or (git(source, "hash-object", item).strip() != git(
                source, "rev-parse", revision + ":" + item).strip()):
            raise ValueError(f"source checkout differs from the pinned {item}")
    tour = source / "tour.xml"
    digest = sha256(tour.read_bytes()).hexdigest()
    if digest != registration["external_repository"]["tour_xml_sha256"]:
        raise ValueError("source tour.xml differs from the registered SHA-256")
    scenes = json.loads(subprocess.check_output(
        [sys.executable, "-I", "-B", str(source / "tools/scenes.py")], cwd=source,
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


def legacy_face_bytes(png, width, expected):
    """Re-encode on the same pixel grid, and require exact archival JPEG equality."""
    with Image.open(png) as image:
        if image.format != "PNG" or image.size != (width, width) or image.mode != "RGB":
            raise ValueError(f"PNG differs from registered cube dimensions: {png.name}")
        data = BytesIO()
        image.save(data, format="JPEG", quality=92)
    body = data.getvalue()
    if sha256(body).hexdigest() != expected:
        raise ValueError(f"canonical face cannot reproduce the reviewed JPEG: {png.parent.name}/{png.name}")
    return body


def stage_legacy_review(source, destination, wanted, root=ROOT):
    """Stage previously reviewed view bytes from the lossless private source."""
    archive = json.loads((root / ARCHIVE).read_bytes())
    index = json.loads((root / INDEX).read_bytes())
    names = index["source_name_case_aliases"]
    views = json.loads((root / "bindings/panoramas/views.json").read_bytes())["views"]
    rows = unique(archive["scenes"], "scene")
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to replace an existing review directory: {destination.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as stage:
        out = Path(stage) / "review"
        out.mkdir()
        for name in sorted(wanted):
            width = rows[name]["face"]
            pinned = views[name]["faces_sha256"]
            if set(pinned) != set("frblud"):
                raise ValueError(f"incomplete reviewed face set: {name}")
            original = source / "build" / "faces" / names.get(name, name)
            target = out / name
            target.mkdir()
            for f in sorted(pinned):
                body = legacy_face_bytes(original / f"{f}.png", width, pinned[f])
                (target / f"{f}.jpg").write_bytes(body)
        (out / "scenes.json").write_bytes((root / ARCHIVE).read_bytes())
        out.rename(destination)
    return 6 * len(wanted)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="checkout of the pinned external repository")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--legacy-review-out", type=Path, help="stage exact reviewed JPEGs from the source PNG faces")
    parser.add_argument("--scene", action="append", help="limit staged review views by scene name")
    args = parser.parse_args()
    data = generate(args.source)
    encoded = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    if args.check:
        if (ROOT / INDEX).read_text(encoding="utf-8") != encoded:
            parser.error("derived bindings differ from the pinned source")
    else:
        (ROOT / INDEX).write_text(encoded, encoding="utf-8", newline="\n")
    if args.scene and not args.legacy_review_out:
        parser.error("--scene requires --legacy-review-out")
    if args.legacy_review_out:
        views = json.loads((ROOT / "bindings/panoramas/views.json").read_bytes())["views"]
        count = stage_legacy_review(args.source, args.legacy_review_out, set(args.scene or views))
        data["counts"]["identical_review_face_files"] = count
    print(json.dumps(data["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
