"""Compare the frozen release with a candidate from a different source commit."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile

ORIGINAL = "ce2af678037703fe5bcb06daf43e166639e51345"
ORIGINAL_ARCHIVE = "aa72fef4f878d9cb42fd2655585f5906131bd01c064c2ebf2bf9cb6dda99b09a"


def files(path):
    members = {}
    manifest = None
    with tarfile.open(path, "r:gz") as tar:
        for entry in tar:
            if not entry.isfile() or entry.name in members:
                raise ValueError(f"unexpected or duplicate member: {entry.name}")
            content = tar.extractfile(entry).read()
            members[entry.name] = (entry.size, hashlib.sha256(content).hexdigest())
            if entry.name == "manifest.json":
                manifest = json.loads(content)
    if manifest is None:
        raise ValueError("missing manifest")
    return members, manifest


def check(original, candidate, head):
    with original.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ORIGINAL_ARCHIVE:
            raise ValueError("expected the exact published v0.2.2 archive")
    a, old = files(original)
    b, new = files(candidate)
    if old.pop("ground_source") != ORIGINAL or new.pop("ground_source") != head:
        raise ValueError("manifest producer does not equal its verified source")
    if old != new:
        raise ValueError("manifest changed beyond producer provenance")
    a.pop("manifest.json")
    b.pop("manifest.json")
    if a != b:
        changed = sorted(n for n in a.keys() | b.keys() if a.get(n) != b.get(n))
        raise ValueError(f"archive payload changed: {changed}")
    print(f"{len(a)} identical member payloads; manifest differs only in verified producer")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("head")
    args = p.parse_args()
    check(args.original, args.candidate, args.head)
