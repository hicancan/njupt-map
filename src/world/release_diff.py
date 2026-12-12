"""Inspect the published world baseline and candidate without extracting either."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import tarfile

import zstandard

CAMPUS = "luanti/games/njupt/mods/campus/"
KNOWN_DATA = frozenset(CAMPUS + name for name in (
    "campus.bin", "facades.json", "landmarks.json", "curtain.json",
))
REGULAR = "file"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def members(path):
    result, seen = {}, set()
    with path.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as src:
        with tarfile.open(fileobj=src, mode="r|") as archive:
            for member in archive:
                name = member.name
                posix = PurePosixPath(name)
                if (name != str(posix) or posix.parts[:1] != ("luanti",)
                        or ".." in posix.parts or name in seen):
                    raise ValueError(f"{path}: invalid or duplicate archive path {name!r}")
                seen.add(name)
                if member.isdir():
                    continue
                if member.isfile():
                    with archive.extractfile(member) as body:
                        data = hashlib.file_digest(body, "sha256").hexdigest()
                    result[name] = (REGULAR, data, member.mode)
                elif member.issym() or member.islnk():
                    result[name] = ("symlink" if member.issym() else "hardlink", member.linkname, member.mode)
                else:
                    raise ValueError(f"{path}: unsupported archive member {name!r}")
    return result


def diff(old, new):
    return {
        "removed": sorted(old.keys() - new.keys()),
        "added": sorted(new.keys() - old.keys()),
        "changed": sorted(p for p in old.keys() & new.keys() if old[p] != new[p]),
    }


def source_diff(root, ref):
    git = lambda *args: subprocess.check_output(["git", "-C", str(root), *args])
    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("review a clean tracked checkout before sealing a release")
    base, head = (git("rev-parse", "--verify", token + "^{commit}").decode().strip()
                  for token in (ref, "HEAD"))
    if subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", base, head]).returncode:
        raise ValueError(f"candidate {head} does not descend from required baseline {base}")
    fields = git("diff", "--no-renames", "--name-status", "-z", base, head, "--").split(b"\0")
    result = {key: [] for key in ("removed", "added", "changed")}
    for status, path in zip(fields[:-1:2], fields[1:-1:2], strict=True):
        result[{b"A": "added", b"D": "removed"}.get(status, "changed")].append(path.decode())
    return base, head, {k: sorted(v) for k, v in result.items()}


def review(base, candidate, expected_base, changes, notes=None):
    notes = notes if notes is not None else {}
    if not isinstance(notes, dict) or notes.keys() - {"source", "archive"}:
        raise ValueError("deletion notes use only source and archive objects")
    prior_sha = digest(base)
    if prior_sha != expected_base:
        raise ValueError(f"untrusted base pack: expected {expected_base}, got {prior_sha}")
    old, new = members(base), members(candidate)
    archive_diff = diff(old, new)
    # A critical data file must remain a real, nonempty member. A name retained
    # as a symlink or empty file is not continuity. Curtain is required once
    # present in the published base; older versions did not have one.
    required = KNOWN_DATA & old.keys()
    empty = hashlib.sha256(b"").hexdigest()
    broken = sorted(name for name in required
                    if name not in new or new[name][0] != REGULAR or new[name][1] == empty)
    errors = [f"required world data missing or not a nonempty regular file: {name}" for name in broken]
    for kind, ch in (("source", changes), ("archive", archive_diff)):
        justification = notes.get(kind, {})
        if not isinstance(justification, dict) or any(
                not isinstance(reason, str) or not reason.strip() for reason in justification.values()):
            raise ValueError(f"{kind} deletion notes must give one nonempty reason per path")
        removed = set(ch["removed"])
        errors.extend(f"{kind}: unaccounted removal: {path}" for path in sorted(removed - justification.keys()))
        errors.extend(f"{kind}: note is not for a removed file: {path}" for path in sorted(justification.keys() - removed))
    return {"status": "blocked" if errors else "passed",
            "base_sha256": prior_sha, "candidate_sha256": digest(candidate),
            "file_counts": {"base": len(old), "candidate": len(new)},
            "protected": sorted(required), "source": changes, "archive": archive_diff,
            "deletion_reasons": notes, "errors": errors}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--base-ref", required=True, help="source commit of the last published world")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--base-sha256", required=True)
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--deletion-reasons", type=Path, help="JSON with source/archive objects mapping exact paths to reasons")
    a = p.parse_args()
    base, candidate, changes = source_diff(a.root, a.base_ref)
    notes = json.loads(a.deletion_reasons.read_bytes()) if a.deletion_reasons else None
    data = review(a.base, a.candidate, a.base_sha256, changes, notes)
    data.update(base_source=base, candidate_source=candidate)
    a.receipt.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if data["errors"]:
        p.exit(1, "\n".join(data["errors"]) + "\n")
    print(f"{data['status']}: {data['file_counts']['candidate']} archive files; "
          f"{len(data['archive']['removed'])} archive and {len(changes['removed'])} source removals")


if __name__ == "__main__":
    main()
