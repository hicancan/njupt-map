"""Export the *actual* topmost voxels from a fresh headless Luanti map.

Install luantiserver, then run python -m src.world.engine_top --pack build/world/world.pack.
The shipped game runs unmodified in an isolated temp user directory. A test-only
worldmod emerges it and reads its nodes. This is not a browser screenshot or a
way to recover distinct building IDs from visually identical roof materials;
use src.world.audit for lossless source/pack identity validation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import time

import numpy as np
from PIL import Image
import zstandard

from .audit import ROOT, SURF, read_columns, source_reference


def unpack(pack, dest):
    with pack.open("rb") as src, zstandard.ZstdDecompressor().stream_reader(src) as reader:
        with tarfile.open(fileobj=reader, mode="r|") as tf:
            for item in tf:
                name = PurePosixPath(item.name)
                if (not name.parts or name.parts[0] != "luanti" or ".." in name.parts or
                        any("\\" in p or ":" in p for p in name.parts)):
                    raise ValueError("invalid world member: " + item.name)
                if item.isdir():
                    continue
                if not item.isfile():
                    raise ValueError("unexpected world member type: " + item.name)
                target = dest.joinpath(*name.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as file:
                    shutil.copyfileobj(tf.extractfile(item), file)


def solve(pack, out, server, *, root=ROOT, window=None, timeout=900):
    pack, out = Path(pack).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    h, columns = read_columns(pack, True)
    x0, z0, width, depth = window or [h[k] for k in ["x0", "z0", "w", "h"]]
    if (min(width, depth) < 1 or x0 < h["x0"] or z0 < h["z0"] or
            x0 + width > h["x0"] + h["w"] or z0 + depth > h["z0"] + h["h"]):
        raise ValueError("window lies outside packed campus")
    query = dict(x0=x0, z0=z0, w=width, h=depth, tile=80, ymin=int(columns["ground"].min())-2,
                 ymax=max(int(columns[k].max()) for k in ("ground", "water", "top"))+48)
    with TemporaryDirectory(prefix="campus-readback-") as tmp:
        base = Path(tmp)
        unpack(pack, base)
        user = base / "luanti"
        world = user / "worlds/njupt"
        shutil.copytree(Path(__file__).parent / "probe", world / "worldmods/campus_readback")
        (world / "probe.json").write_text(json.dumps(query), encoding="utf-8")
        cfg = base / "minetest.conf"
        # Keep this unattended test off the network and never write the user's game config.
        cfg.write_text("bind_address = 127.0.0.1\nserver_announce = false\ndedicated_server_step = 0.02\n"
                       "server_map_save_interval = 4\n", encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        executable = shutil.which(server)
        if not executable:
            raise FileNotFoundError(f"native Luanti server not found: {server}")
        env = dict(os.environ, LUANTI_USER_PATH=str(user), MINETEST_USER_PATH=str(user))
        start = time.monotonic()
        with (out / "server.log").open("wb") as log:
            subprocess.run([executable, "--config", str(cfg), "--port", port, "--world", str(world),
                            "--gameid", "njupt", "--logfile", ""], stdout=log, stderr=subprocess.STDOUT,
                           env=env, check=True, timeout=timeout)
        names = {int(k):v for k,v in json.loads((world / "nodes.json").read_text()).items()}
        cube = np.empty((depth,width,5), dtype="<u2")
        for j in range(0,depth,query["tile"]):
            for i in range(0,width,query["tile"]):
                target = cube[j:j+query["tile"],i:i+query["tile"]]
                buf = (world / f"tile_{x0+i}_{z0+j}.bin").read_bytes()
                target[:] = np.frombuffer(buf, "<u2").reshape(target.shape)
        # Extract live IDs through the same selection used by mapgen and HUD.
        # Geometry below trees or overlay meshes is still testable in this plane.
        Image.fromarray(cube[...,4][::-1].copy()).save(out / "engine-buildings.png")
        identity_to_name = {v["node"]:k for k,v in names.items()}
        _, extent, expected_ids, source_s, source_b = source_reference(root)
        if extent != (h["x0"],h["z0"],h["w"],h["h"]):
            raise ValueError("packed extent differs from authored layers")
        j, i = z0-extent[1], x0-extent[0]
        cut = np.s_[j:j+depth,i:i+width]
        if expected_ids != h["building_ids"]:
            raise ValueError("packed building ID codebook differs from authored layers")
        expected_surface, expected_building = source_s[cut], source_b[cut]
        surfaces = {"grass":"default:dirt_with_grass", "water":"default:water_source",
                    **{k:"campus:"+k for k in SURF if k not in {"grass","water"}}}
        surface_classes = np.full(65536, -1, dtype=np.int16)
        for i,k in enumerate(SURF):
            if surfaces[k] in identity_to_name:
                surface_classes[identity_to_name[surfaces[k]]] = i
        for ident, node in names.items():
            m = re.fullmatch(r"campus:fgr_([0-7])_[1-8]_[0-9a-f]{4}", node["node"])
            if m:
                # The fractional top must carry its exact original semantic
                # material, not a generic "accepted finish" exception.
                surface_classes[ident] = int(m[1])
        wrong_ground = surface_classes[cube[...,2]] != expected_surface
        wrong_identity = cube[...,4] != expected_building
        # Verify the actual roof material at each authored building cell, without
        # inferring IDs from it (several buildings intentionally share a finish).
        material_file = user / "games/njupt/mods/campus/materials.json"
        binding = json.loads(material_file.read_bytes()) if material_file.exists() else None
        expected_roof = np.full(len(expected_ids), -1, dtype="i4")
        for k, bid in enumerate(expected_ids[1:], 1):
            mat = binding["buildings"][bid]["roof"] if binding else None
            name = binding["materials"][mat]["node"] if binding else "campus:slab"
            expected_roof[k] = identity_to_name.get(name,-1)
        wrong_roof = (expected_building != 0) & (cube[...,3] != expected_roof[expected_building])
        bad = wrong_ground | wrong_roof | wrong_identity
        diff = np.zeros((depth,width,3),dtype="u1")
        diff[...,0] = wrong_ground*255
        diff[...,1] = wrong_roof*255
        diff[...,2] = wrong_identity*255
        Image.fromarray(diff[::-1]).save(out / "engine-diff.png")
        samples = [dict(x=x0+int(cc), z=z0+int(rr), ground=names[int(cube[rr,cc,2])]["node"],
                        roof=names[int(cube[rr,cc,3])]["node"], expected_building=expected_ids[expected_building[rr,cc]])
                   for rr,cc in np.argwhere(bad)[:12]]
        # Colour the real top node with the mean colour of its shipped top texture.
        # No imagery is sourced from external photos; unknown nodes stay magenta.
        paths = sorted((user / "games/njupt/mods").glob("*/textures/*.png"))
        textures = {p.name:p for p in paths}
        palette = np.full((65536,3), (255,0,255), dtype="u1")
        untextured = []
        histogram = {}
        for k, count in zip(*np.unique(cube[...,0],return_counts=True)):
            info = names[k]
            tokens = re.findall(r"[A-Za-z0-9_-]+\.png", info["texture"])
            path = next((textures[t] for t in tokens if t in textures), None)
            if path is not None:
                with Image.open(path) as tile:
                    rgba = np.asarray(tile.convert("RGBA"), dtype=float)
                weights = rgba[...,3].ravel()
                if weights.any():
                    palette[k] = np.rint(np.average(rgba[...,:3].reshape(-1,3), axis=0, weights=weights))
            else:
                untextured.append(info["node"])
            histogram[info["node"]] = int(count)
        Image.fromarray(palette[cube[...,0]][::-1]).save(out / "engine-top.png")
        Image.fromarray(cube[...,0][::-1].copy()).save(out / "engine-top-ids.png")
        yy = cube[...,1].view("<i2")
        Image.fromarray((yy.astype("i4")+32768).astype("uint16")[::-1].copy()).save(out / "engine-height.png")
        for idx, name in ((2,"ground"),(3,"roof")):
            Image.fromarray(cube[...,idx][::-1].copy()).save(out / f"engine-{name}-ids.png")
        (out/"nodes.json").write_text(json.dumps(names, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        report = dict(passed=not bool(bad.any()), surface_mismatches=int(wrong_ground.sum()),
                      building_id_mismatches=int(wrong_identity.sum()), roof_mismatches=int(wrong_roof.sum()),
                      examples=samples, pack_sha256=hashlib.sha256(pack.read_bytes()).hexdigest(), window=[x0,z0,width,depth],
                      columns=width*depth, elevation_range=[int(yy.min()),int(yy.max())],
                      vertical_scan=[query["ymin"],query["ymax"]], visible_node_types=len(histogram),
                      seconds=round(time.monotonic()-start,3), untextured=untextured,
                      histogram=histogram)
        (out/"engine-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT, help="authored njupt-map checkout")
    p.add_argument("--pack", type=Path, default=Path("build/world/world.pack"))
    p.add_argument("--output", type=Path, default=Path("build/world/engine"))
    p.add_argument("--server", default="luantiserver")
    p.add_argument("--window", nargs=4, type=int, metavar=("X","Z","WIDTH","DEPTH"))
    p.add_argument("--timeout", type=int, default=900)
    args = p.parse_args()
    report = solve(args.pack,args.output,args.server,root=args.root,window=args.window,timeout=args.timeout)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
