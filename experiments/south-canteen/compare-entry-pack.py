"""Verify that the west-entry visuals preserve the paved baseline's physics and data."""
import json
from pathlib import Path
import sys
import tarfile

import zstandard

PREFIX = "luanti/games/njupt/mods/campus/"
SUBJECTS = {"canopy/仙林/一食堂", "glyph/dining-one-entry"}


def archive(path):
    with Path(path).open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as stream:
        with tarfile.open(fileobj=stream, mode="r|") as tar:
            return {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}


def visual_output(path):
    return (path == PREFIX + "landmarks.json"
            or path.startswith(PREFIX + "models/campus_landmark_")
            or path.startswith(PREFIX + "textures/campus_landmark_palette_"))


def check(old_path, new_path):
    old, new = archive(old_path), archive(new_path)
    assert old.keys() <= new.keys(), sorted(old.keys() - new.keys())
    assert all(new[p] == raw for p, raw in old.items() if p != PREFIX + "landmarks.json"), \
        "entry changed an existing runtime file"
    changed = {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}
    assert changed and all(visual_output(p) for p in changed), sorted(changed)
    prior, current = (json.loads(a[PREFIX + "landmarks.json"]) for a in (old, new))
    prior_subjects, current_subjects = (x.pop("subjects") for x in (prior, current))
    assert prior == current, "landmark collision, coverage, or other runtime metadata changed"
    old_ids = {s["subject"] for s in prior_subjects}
    new_ids = {s["subject"] for s in current_subjects}
    assert old_ids <= new_ids and new_ids - old_ids == SUBJECTS
    targets = {s["subject"]: s for s in current_subjects}
    preserved = 0
    for subject in prior_subjects:
        name = subject["subject"]
        after = targets[name]
        geometry_keys = {"parts", "texture"}
        assert {k: v for k, v in after.items() if k not in geometry_keys} == {
            k: v for k, v in subject.items() if k not in geometry_keys}, name
        if "texture" in subject or "texture" in after:
            assert old[PREFIX + "textures/" + subject["texture"]] == new[
                PREFIX + "textures/" + after["texture"]], name
        for before, part in zip(subject["parts"], after["parts"], strict=True):
            assert before["pos"] == part["pos"] and before["triangles"] == part["triangles"], name
            obj_path = PREFIX + "models/" + before["model"] + ".obj"
            candidate_obj = PREFIX + "models/" + part["model"] + ".obj"
            assert old[obj_path] == new[candidate_obj], name
            preserved += 1
    triangles = sum(part["triangles"] for name in SUBJECTS for part in targets[name]["parts"])
    print(f"{preserved} unchanged mesh parts; 2 new subjects ({triangles} triangles); physics and world data identical")


if __name__ == "__main__":
    check(*sys.argv[1:])
