"""Materialize only reviewed historical inputs; never check them out over main."""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

_active = None
DIRECTORIES = ("map/layers/", "twin/buildings/", "twin/landscape/", "twin/vocabulary/", "src/map/", "src/world/")
EXACT = {"map/terrain-grade.json", "pyproject.toml", "uv.lock"}


def root():
    if _active is None:
        raise RuntimeError("use the locked campus build entry point")
    return _active


def verified_inputs(repo, destination):
    lock = json.loads((repo / "world-three/truth/historical-inputs.json").read_bytes())
    source = json.loads((repo / "world-three/truth/sources.json").read_bytes())
    commit = lock["commit"]
    if lock["schema"] != 1 or commit != source["map_commit"]:
        raise ValueError("historical input commit differs from scene pin")
    if "twin/vocabulary/components.json" not in lock["files"]:
        raise ValueError("components.json must be explicitly locked")
    for name, expected in sorted(lock["files"].items()):
        parts = name.split("/")
        if (not all(parts) or set(parts) & {".", ".."} or "\\" in name
                or not (name in EXACT or name.startswith(DIRECTORIES))):
            raise ValueError(f"historical input outside approved paths: {name}")
        blob = subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{name}"])
        if sha256(blob).hexdigest() != expected:
            raise ValueError(f"historical input differs from lock: {name}")
        path = destination.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        path.chmod(0o444)


@contextmanager
def isolated_inputs(repo):
    global _active
    if _active is not None:
        raise RuntimeError("nested historical input root")
    with TemporaryDirectory(prefix="world-three-inputs-") as work:
        snap = Path(work)
        verified_inputs(repo, snap)
        _active = snap
        old_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(snap))
        try:
            yield
        finally:
            sys.path.remove(str(snap))
            sys.dont_write_bytecode = old_bytecode
            _active = None
