"""Probe nearby ground, real foot support, and generic glass on the two mapped entries.

A one-dimensional collision readback is not a player movement test or an
assignment of an unregistered photo to a particular doorway.
"""
import argparse
from collections import Counter
from hashlib import file_digest
import json
import math
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory

from shapely.geometry import shape

from src.map.authored import load_layers, origin_of, project_local
from src.world.engine_top import unpack

ROOT = Path(__file__).resolve().parents[2]
WAYS = {"01": "仙林/way/4185", "06": "仙林/way/4190"}
STEP = .5
HEAD = 1.8


def queries():
    layers = load_layers(ROOT, names=("campuses", "entrances", "ways"))
    origin = origin_of(layers)
    for door, way_id in WAYS.items():
        enter, = [r for r in layers["entrances"] if r["properties"]["id"] == f"仙林/一食堂/entrance/{door}"]
        path, = [r for r in layers["ways"] if r["properties"]["id"] == way_id]
        at = project_local(shape(enter["geometry"]), origin)
        line = project_local(shape(path["geometry"]), origin)
        if at.distance(line.boundary) > .02:
            raise ValueError(f"{way_id} does not terminate at {door}")
        a, b = sorted(line.coords, key=lambda p: at.distance(shape({"type": "Point", "coordinates": p})), reverse=True)
        length = math.dist(a, b)
        ux, uz = ((b[i]-a[i])/length for i in (0, 1))
        # Node centers use ENU minus half a metre. Continue 2.25 m past the
        # mapped doorway to confirm the interior has a floor rather than a drop.
        samples = [[d/8-length, a[0]+d*ux/8-.5, a[1]+d*uz/8-.5]
                   for d in range(math.ceil((length+2.25)*8)+1)]
        _, xx, zz = zip(*samples, strict=True)
        yield door, dict(way=way_id, samples=samples,
                         bounds=[[math.floor(min(xx))-1, math.floor(min(zz))-1],
                                 [math.ceil(max(xx))+1, math.ceil(max(zz))+1]])


def engine(pack, server, query, log):
    with TemporaryDirectory(prefix="canteen-portal-") as tmp:
        base = Path(tmp)
        unpack(pack, base)
        user = base / "luanti"
        world = user / "worlds/njupt"
        mod = world / "worldmods/portal_readback"
        mod.mkdir(parents=True)
        (mod/"query.json").write_text(json.dumps(query), encoding="utf-8")
        (mod/"mod.conf").write_text("name = portal_readback\ndepends = campus\n", encoding="utf-8")
        (mod/"init.lua").write_bytes(Path(__file__).with_name("probe.lua").read_bytes())
        conf = base/"server.conf"
        conf.write_text("bind_address = 127.0.0.1\nserver_announce = false\n", encoding="utf-8")
        env = dict(os.environ, LUANTI_USER_PATH=str(user), MINETEST_USER_PATH=str(user))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        with log.open("wb") as out:
            subprocess.run([str(server.resolve()), "--world", str(world), "--gameid", "njupt",
                            "--config", str(conf), "--port", port, "--logfile", ""],
                           env=env, stdout=out, stderr=subprocess.STDOUT, timeout=90, check=True)
        return json.loads((world/"portal-receipt.json").read_bytes())


def observe(rows):
    floor = rows[0]["grade"]
    floors, missing, glass, nodes = [], [], set(), {}
    for row in rows:
        blocks = [(a, b, n["name"]) for n in row["rows"] if n["walkable"]
                  for a, b in n.get("hit") or ()]
        viable = [(b, name) for _, b, name in blocks if abs(b-floor) <= STEP and
                  not any(a < b+HEAD and z > b for a, z, _ in blocks)]
        cell = (int(row["i"]), int(row["k"]))
        if viable:
            floor, name = max(viable)
            floors.append(floor)
            nodes[cell] = name
        else:
            missing.append(row["station"])
        glass.update((*cell, int(n["y"]), n["name"]) for n in row["rows"]
                     if n["name"] == "campus:mat_glass_blue")
    return dict(sampled=len(rows), visited_columns=len({(r["i"], r["k"]) for r in rows}),
                unsupported_stations_m=missing, footing_m=[min(floors), max(floors)] if floors else None,
                support_nodes=dict(Counter(nodes.values())), legacy_glass_nodes=sorted(glass))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ("pack", "server", "out"):
        ap.add_argument(f"--{arg}", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    with args.pack.open("rb") as f:
        summary = dict(pack_sha256=file_digest(f, "sha256").hexdigest(), doorways={})
    for door, query in queries():
        rows = engine(args.pack, args.server, query, args.out/f"{door}-server.log")
        (args.out/f"{door}-readback.json").write_text(json.dumps(rows, indent=2)+"\n", encoding="utf-8")
        summary["doorways"][door] = dict(way=query["way"], **observe(rows))
    (args.out/"summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    if any(r["unsupported_stations_m"] for r in summary["doorways"].values()):
        raise SystemExit("a sampled station has no connected point support and standing room")


if __name__ == "__main__":
    main()
