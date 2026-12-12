"""Create the browser Luanti data pack, without network access or copying editor files."""
import argparse
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

import zstandard

from src.map.authored import ROOT
from .audit import require_massing
from .bridge import build_bridge
from .columns import compile_columns
from .curtain import build_curtain
from .dining_halls import add_halls
from .facades import compile_plan
from .interiors import build_interiors
from .landmarks import build_landmarks
from .spawn import require_open_spawn

GAME = "luanti/games/njupt"
WORLD = "luanti/worlds/njupt"


def game_files(mtg: Path, revision: str):
    """Package tracked files at the declared commit, never a dirty checkout's contents."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("expected a full SHA in world/minetest-game.rev")
    if not mtg.is_dir():
        raise ValueError(f"Minetest Game checkout not found: {mtg}")
    upstream = subprocess.run(["git", "-C", str(mtg), "archive", "--format=tar", revision],
                              check=True, stdout=subprocess.PIPE).stdout
    files = {}
    with tarfile.open(fileobj=BytesIO(upstream)) as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"unexpected upstream path {path}")
            if member.isdir() or any(p.startswith(".") for p in path.parts) or path.parts[0] == "utils":
                continue
            if not member.isfile():
                raise ValueError(f"unexpected upstream entry {path}")
            files[f"{GAME}/{path}"] = archive.extractfile(member).read()
    if f"{GAME}/mods/default/init.lua" not in files or f"{GAME}/LICENSE.txt" not in files:
        raise ValueError("the pinned source is not a complete Minetest Game checkout")
    return files


def archive_bytes(files):
    """Normalized tar including directory entries; no platform owners, mtimes or modes."""
    directories = {str(p) for name in files for p in PurePosixPath(name).parents if str(p) != "."}
    buf = BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name in sorted(directories | files.keys()):
            info = tarfile.TarInfo(name)
            if name in directories:
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                archive.addfile(info)
            else:
                content = files[name]
                info.size, info.mode = len(content), 0o644
                archive.addfile(info, BytesIO(content))
    data = buf.getbuffer()
    compression = zstandard.ZstdCompressionParameters.from_level(
        22, source_size=len(data), window_log=23, enable_ldm=True, write_checksum=True,
    )
    return zstandard.ZstdCompressor(compression_params=compression).compress(data)


def build(root: Path, output: Path, mtg: Path | None):
    root, output = Path(root).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = root / "world"
    revision = (source / "minetest-game.rev").read_text(encoding="ascii").strip()
    files = game_files(Path(mtg).resolve(), revision) if mtg is not None else None
    with TemporaryDirectory(dir=output, prefix=".stage-") as tmp:
        stage = Path(tmp)
        mod = stage / "campus"
        shutil.copytree(source / "mods/campus", mod)
        meta = compile_columns(root, mod)
        require_massing(root, mod)
        compile_plan(root, mod)
        interiors = build_interiors(root, mod)
        build_landmarks(root, mod, meta, interiors)
        add_halls(root, mod, meta, interiors)
        build_curtain(root, mod, meta, interiors)
        from .passage_grade import write_passages
        write_passages(root, mod, meta)
        from .marked_grade import finish_marked_roads
        finish_marked_roads(root, mod, meta)
        from .entry_steps import finish_entries
        finish_entries(root, mod, meta)
        build_bridge(root, mod, meta)
        require_open_spawn(mod, meta)
        if files is not None:
            files[f"{GAME}/game.conf"] = (source / "game.conf").read_bytes()
            files[f"{GAME}/minetest.conf"] = (source / "minetest.conf").read_bytes()
            files[f"{GAME}/minetest-game.rev"] = (revision + "\n").encode("ascii")
            for file in sorted(mod.rglob("*")):
                if file.is_file():
                    files[f"{GAME}/mods/campus/{file.relative_to(mod).as_posix()}"] = file.read_bytes()
            life = source / "mods/campus_life"
            for file in sorted(life.rglob("*")):
                rel = file.relative_to(life)
                if (file.is_file() and rel.parts[0] != "tools"
                        and file.suffix in {".txt", ".lua", ".conf", ".json", ".glb", ".png", ".ogg"}):
                    files[f"{GAME}/mods/campus_life/{rel.as_posix()}"] = file.read_bytes()
            for name in ("world.mt", "map_meta.txt"):
                files[f"{WORLD}/{name}"] = (source / name).read_bytes()
            packed = archive_bytes(files)
            (stage / "world.pack").write_bytes(packed)
        # Only replace generated data in our output, once compilation/packing has succeeded.
        dest = output / "mods/campus"
        dest.parent.mkdir(exist_ok=True)
        if dest.exists():
            dest.rename(stage / "previous-campus")
        mod.rename(dest)
        if files is not None:
            (stage / "world.pack").replace(output / "world.pack")
    return meta


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT, help="njupt-map checkout")
    p.add_argument("--output", type=Path, help="output directory (default ROOT/build/world)")
    p.add_argument("--mtg", type=Path, default=os.getenv("MTG"),
                   help="local checkout containing the commit in world/minetest-game.rev (or $MTG)")
    p.add_argument("--columns-only", action="store_true", help="generate the campus mod without packing MTG")
    args = p.parse_args()
    if not args.columns_only and args.mtg is None:
        p.error("a local Minetest Game checkout (--mtg or MTG) is required; see world/README.md")
    output = args.output or args.root / "build/world"
    meta = build(args.root, output, None if args.columns_only else args.mtg)
    print(f"{meta['w']}×{meta['h']} columns; {len(meta['building_ids']) - 1} buildings")
    if not args.columns_only:
        data = (output / "world.pack").read_bytes()
        print(f"{output / 'world.pack'}: {len(data)} bytes; sha256:{sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
