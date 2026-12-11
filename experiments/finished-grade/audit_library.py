"""Compare the cold narrow/wide library packs without trusting planner metadata."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile

import zstandard

from src.world.format import read_planes


CAMPUS = "luanti/games/njupt/mods/campus/"


def files(path):
    with path.open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as plain:
        with tarfile.open(fileobj=plain, mode="r|") as ar:
            return {row.name: ar.extractfile(row).read() for row in ar if row.isfile()}


def report(narrow, wide, previous):
    a, b, c = map(files, (narrow, wide, previous))
    expected = {CAMPUS + k for k in ("finished.json", "facilities.json")}
    changed = {k for k in a.keys() & b if a[k] != b[k]}
    added = b.keys() - a
    assert changed <= expected and not (a.keys() - b), changed
    assert all(k.startswith(CAMPUS + "textures/campus_fgr_") for k in added), added

    def load(contents, name):
        return json.loads(contents[CAMPUS + name])

    def caps(contents):
        return {(x, z): (y, style) for x, z, y, style in contents["columns"]}

    old, new = map(lambda data: load(data, "finished.json"), (a, b))
    oldcap, newcap = map(caps, (old, new))
    other = caps(load(c, "finished.json"))
    assert all(oldcap[k] == value == newcap[k] for k, value in other.items())
    assert all(old["nodes"][style] == new["nodes"][style] for _, style in other.values())

    def units(cap, k):
        y, style = cap[k]
        return y * 8 - 4 + new["nodes"][style][1]

    prior, current = map(lambda data: load(data, "facilities.json"), (a, b))
    assert {k: v for k, v in prior.items() if k != "tiles"} == {
        k: v for k, v in current.items() if k != "tiles"}

    def fixtures(data):
        return {tuple(row) for rows in data["tiles"].values() for row in rows}

    pa, pb = map(fixtures, (prior, current))
    assert pb <= pa
    for x, _, z, i in pa - pb:
        name = prior["names"][i - 1]
        assert name.startswith("ink_") and newcap[x, z][1].split("_")[-1] == name[4:]

    # This cross section is wholly within the mapped paving in front of
    # the flight. Use physical tops, including the untouched legacy cells.
    meta = load(b, "campus.json")
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "campus.bin"
        data.write_bytes(b[CAMPUS + "campus.bin"])
        ground = read_planes(data, meta["w"], meta["h"])["ground"]
        def top(x, z):
            if (x, z) in newcap:
                return units(newcap, (x, z))
            return int(ground[z - meta["z0"], x - meta["x0"]]) * 8 + 4
        maxima = [abs(top(x, z) - top(x, z + 1))
                  for x in range(38, 51) for z in range(-207, -179)]
        profile = [top(x, -194) / 8 for x in range(23, 51)]
    assert max(maxima) <= 1
    return {
        "narrow_pack_sha256": hashlib.sha256(narrow.read_bytes()).hexdigest(),
        "wide_pack_sha256": hashlib.sha256(wide.read_bytes()).hexdigest(),
        "wide_pack_bytes": wide.stat().st_size,
        "previous_grade_caps_unchanged": len(other),
        "local_grade_caps_narrow": len(oldcap) - len(other),
        "local_grade_caps_wide": len(newcap) - len(other),
        "retained_paint_masks": len(pa - pb),
        "new_paint_textures": len(added),
        "cross_paving_checks": len(maxima),
        "max_lateral_step_m": max(maxima) / 8,
        "x23_to_50_support_top_m": profile,
    }


if __name__ == "__main__":
    main = argparse.ArgumentParser(description=__doc__)
    for name in ("narrow", "wide", "previous"):
        main.add_argument(name, type=Path)
    print(json.dumps(report(**vars(main.parse_args())), indent=2))
