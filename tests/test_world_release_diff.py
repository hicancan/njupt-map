import io
import subprocess
import tarfile

import pytest
import zstandard

from src.world.release_diff import CAMPUS, digest, review, source_diff


def pack(path, files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as t:
        for name, contents in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(contents)
            t.addfile(entry, io.BytesIO(contents))
    path.write_bytes(zstandard.ZstdCompressor().compress(raw.getvalue()))
    return path


def changes(removed=()):
    return {"added": [], "changed": [], "removed": list(removed)}


def test_prevents_missing_or_empty_facades_even_with_deletion_note(tmp_path):
    name = CAMPUS + "facades.json"
    old = pack(tmp_path/"old", {name: b"{}", CAMPUS+"curtain.json": b"{case}"})
    new = pack(tmp_path/"new", {CAMPUS+"curtain.json": b""})
    result = review(old, new, digest(old), changes(), {"archive": {name: "old builder"}})
    assert result["status"] == "blocked"
    assert result["archive"]["removed"] == [name]
    assert all(any(p in err for err in result["errors"]) for p in (name, CAMPUS+"curtain.json"))


def test_archive_and_source_deletions_have_separate_exact_reasons(tmp_path):
    obsolete, retained = "luanti/old.txt", "luanti/keep.txt"
    old = pack(tmp_path/"old", {obsolete: b"old", retained: b"retained"})
    new = pack(tmp_path/"new", {retained: b"corrected", "luanti/new.txt": b"replacement"})
    source = changes(["world/old.txt"])
    result = review(old, new, digest(old), source)
    assert result["archive"] == {"removed": [obsolete], "added": ["luanti/new.txt"], "changed": [retained]}
    assert len(result["errors"]) == 2
    ok = review(old, new, digest(old), source,
                {"archive": {obsolete: "renamed to new.txt"}, "source": {"world/old.txt": "new source layout"}})
    assert ok["status"] == "passed"
    assert review(old,new,digest(old),changes(),{"archive":{obsolete:"renamed",retained:"stale note"}})["status"]=="blocked"
    with pytest.raises(ValueError, match="untrusted"):
        review(old, new, "0"*64, source)


def test_source_rejects_old_sibling_and_counts_rename_as_removal(tmp_path):
    git = lambda *a: subprocess.check_output(["git", "-C", str(tmp_path), *a]).decode().strip()
    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    (tmp_path/"left").write_text("same")
    git("add","left"); git("commit","-qm","first")
    first = git("rev-parse","HEAD")
    git("mv","left","right"); git("commit","-qm","published")
    base = git("rev-parse","HEAD")
    assert source_diff(tmp_path, first)[2] == {"removed":["left"],"added":["right"],"changed":[]}
    git("checkout","--detach",first)
    with pytest.raises(ValueError, match="does not descend"):
        source_diff(tmp_path, base)
