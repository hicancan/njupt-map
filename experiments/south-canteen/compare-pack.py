"""Check that the forecourt changes only formerly grassy columns in the authored apron."""
import argparse
import hashlib
from pathlib import Path
import tarfile

import numpy as np
from shapely import contains_xy
from shapely.geometry import shape
import zstandard

from src.map.authored import load_layers, project_local
from src.world.audit import MEMBER, SURF, read_columns


def file_digests(path):
    with path.open("rb") as stream, zstandard.ZstdDecompressor().stream_reader(stream) as decoded:
        with tarfile.open(fileobj=decoded, mode="r|") as tar:
            return {m.name: hashlib.sha256(tar.extractfile(m).read()).digest()
                    for m in tar if m.isfile()}


def check(base, candidate):
    header, old = read_columns(base, True)
    other, new = read_columns(candidate, True)
    assert header == other, "column headers differ"
    assert old.keys() == new.keys()
    for key in old.keys() - {"surf"}:
        assert np.array_equal(old[key], new[key]), f"{key} changed"
    changed = old["surf"] != new["surf"]
    assert changed.any(), "the author patch did not change the pack"
    assert np.all(old["surf"][changed] == SURF.index("grass")), "a non-grass finish changed"
    assert np.all(new["surf"][changed] == SURF.index("paving")), "non-paving finish added"
    src = next(f for f in load_layers(names=("surfaces",))["surfaces"]
               if f["properties"]["id"] == "仙林/surfaces/一食堂西门前场")
    apron = project_local(shape(src["geometry"]), header["origin_easting_northing"])
    row, col = np.where(changed)
    assert contains_xy(apron, header["x0"] + col + .5, header["z0"] + row + .5).all()
    files_old, files_new = file_digests(base), file_digests(candidate)
    assert files_old.keys() == files_new.keys()
    assert {p for p in files_old if files_old[p] != files_new[p]} == {MEMBER + "campus.bin"}
    print(f"{int(changed.sum())} grass-to-paving cells; no other changes; "
          f"{candidate.stat().st_size - base.stat().st_size:+d} pack bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("baseline", type=Path)
    cli.add_argument("candidate", type=Path)
    args = cli.parse_args()
    check(args.baseline, args.candidate)
