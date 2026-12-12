"""Check an isolated upper-eave addition on the actual packed collision grid."""
import argparse
import json
from pathlib import Path

from audit_basin import CAMPUS, unpack
from src.world.audit import read_columns
from src.world.release_diff import digest
from src.world.release_runtime import inspect


def audit(before, after):
    a, b = map(unpack, (before, after))
    manifest = CAMPUS + "landmarks.json"
    old, new = (json.loads(pack[manifest]) for pack in (a, b))
    wing, = [s for s in new["subjects"] if s["subject"] == "upper-eaves/仙林/南门/高门廊"]
    assert old["subjects"] == [s for s in new["subjects"] if s != wing]
    assert all(new[k] == old[k] for k in old if k not in {"subjects", "solid"})
    assert not a.keys()-b.keys()
    assert {k for k in a if a[k] != b[k]} == {manifest}
    additions = {CAMPUS + "models/" + p["model"] + ".obj" for p in wing["parts"]}
    assert b.keys()-a.keys() == additions
    # Mesh anchors may also be full collision cells, never substituting an
    # existing covered node or a partial shape. No anchor can hide a second.
    hosts = [tuple(p["pos"]) for s in new["subjects"] for p in s["parts"]]
    assert len(hosts) == len(set(hosts))
    assert not {tuple(p["pos"]) for p in wing["parts"]} & (
        set(map(tuple, new["covered"])) | {tuple(row[0]) for row in new["shaped"]})
    prior, solid = (set(map(tuple, m["solid"])) for m in (old, new))
    assert prior < solid
    extra = solid-prior
    assert all(-5 <= y <= 2 for _, y, _ in extra)
    header, planes = read_columns(after, is_pack=True)

    def occupied(x, y, z):
        cell = z-header["z0"], x-header["x0"]
        return ((x, y, z) in solid or (planes["building"][cell]
                and planes["base"][cell] <= y < planes["top"][cell]))

    # Short shafts have one or six body cells. The closest contact below
    # and above each must be the plane itself, not a nearby diagonal cell.
    bases = set()
    for x, y, z in extra:
        if y in (-5, 2):
            continue
        assert occupied(x, y-1, z) and occupied(x, y+1, z), (x, y, z)
        if (x, y-1, z) not in extra or y == -4:
            bases.add((x, y, z))
    assert len(bases) == 10 and sum(y == -4 for _, y, _ in bases) == 8
    seated = [(x, z) for x, y, z in extra if y == -5 and occupied(x, -6, z)]
    assert len(seated) >= 2
    _, fingerprints = inspect(after)
    return dict(before_sha256=digest(before), after_sha256=digest(after),
                extra_bytes=after.stat().st_size-before.stat().st_size,
                preserved_subjects=len(old["subjects"]), extra_models=len(additions),
                triangles=sum(p["triangles"] for p in wing["parts"]),
                extra_cells=len(extra), upper_shaft_contacts=sorted(bases),
                lower_east_seats=sorted(seated), verified_inputs=sorted(fingerprints))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2))
