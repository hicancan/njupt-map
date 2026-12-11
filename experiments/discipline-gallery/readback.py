"""Read actual support and collision inside the authored gallery from a packaged world."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile

from shapely.geometry import shape

from src.map.authored import load_layers, origin_of, project_local
from src.world.audit import read_columns
from src.world.engine_top import unpack
from src.world.grid import Grid


ROOT = Path(__file__).resolve().parents[2]
OPENING = "仙林/学科楼长廊/中通道"

PROBE = """
local path=core.get_modpath("gallery_check")
local fp=assert(io.open(path.."/columns.json","rb"))
local cfg=assert(core.parse_json(fp:read("*a")));fp:close()
local function read()
    local result={}
    for _,q in ipairs(cfg.columns) do
        local x,z=unpack(q)
        local top=campus_world.finished_top(x,z)
        local support=core.get_node({x=x,y=math.floor(top+.49),z=z})
        local def=assert(core.registered_nodes[support.name])
        local clearance, hit
        local glass=0
        for y=math.floor(top+.49)+1,cfg.ymax do
            local pos={x=x,y=y,z=z}
            local n=core.get_node(pos)
            if n.name:find("glass",1,true) then glass=glass+1 end
            if n.name=="ignore" then error("ungenerated gallery node") end
            local d=assert(core.registered_nodes[n.name])
            if d.walkable then
                for _,b in ipairs(core.get_node_boxes("collision_box",pos,n)) do
                    if b[1]<=0 and b[4]>=0 and b[3]<=0 and b[6]>=0 then
                        local span=y+b[2]-top
                        if not clearance or span<clearance then clearance,hit=span,n.name end
                    end
                end
            end
        end
        local actual
        for _,b in ipairs(core.get_node_boxes("collision_box",{x=x,y=math.floor(top+.49),z=z},support)) do
            if b[1]<=0 and b[4]>=0 and b[3]<=0 and b[6]>=0 then
                local s=math.floor(top+.49)+b[5]
                if not actual or s>actual then actual=s end
            end
        end
        result[#result+1]={x=x,z=z,top=top,collision=actual,support=support.name,
                           walkable=def.walkable,clearance=clearance,ceiling=hit,glass=glass}
    end
    core.log("action","GALLERY_READBACK "..core.write_json(result))
    core.request_shutdown("gallery verification complete",false,0)
end
core.after(.1,function()
    core.emerge_area({x=cfg.bounds[1],y=cfg.ymin,z=cfg.bounds[2]},
                     {x=cfg.bounds[3],y=cfg.ymax,z=cfg.bounds[4]},
        function(_,status,left)
            assert(status~=core.EMERGE_ERRORED and status~=core.EMERGE_CANCELLED)
            if left==0 then core.after(0,read) end
        end)
end)
"""


def columns(header):
    layers = load_layers(ROOT, names=("campuses", "structure_openings"))
    source, = [r for r in layers["structure_openings"] if r["properties"]["id"] == OPENING]
    local = project_local(shape(source["geometry"]), origin_of(layers))
    grid = Grid(header["x0"], header["z0"], header["w"], header["h"])
    jj, ii = grid.mask(local).nonzero()
    return [[int(x + grid.x0), int(z + grid.z0)] for z, x in zip(jj, ii, strict=True)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pack", required=True, type=Path)
    ap.add_argument("--server", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    header, planes = read_columns(args.pack, True)
    loc = columns(header)
    xx, zz = zip(*loc, strict=True)
    expected = {(x, z): int(planes["top"][z-header["z0"], x-header["x0"]])-1 for x, z in loc}
    expected_owner = header["building_ids"].index("仙林/学科楼长廊")
    if not all(planes["building"][z-header["z0"], x-header["x0"]]==expected_owner for x,z in loc):
        raise ValueError("declared opening includes an unowned roof cell")
    spec = dict(columns=loc, bounds=[min(xx), min(zz), max(xx), max(zz)],
                ymin=-19, ymax=max(expected.values())+1)
    args.out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="gallery-native-") as tmp:
        base = Path(tmp)
        unpack(args.pack, base)
        root = base / "luanti"
        world = root / "worlds/njupt"
        mod = world / "worldmods/gallery_check"
        mod.mkdir(parents=True)
        (mod / "mod.conf").write_text("name = gallery_check\ndepends = campus\n", encoding="utf-8")
        (mod / "columns.json").write_text(json.dumps(spec), encoding="utf-8")
        (mod / "init.lua").write_text(PROBE, encoding="utf-8")
        conf = base / "luanti.conf"
        conf.write_text("bind_address = 127.0.0.1\nserver_announce = false\n", encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = str(sock.getsockname()[1])
        env = dict(os.environ, LUANTI_USER_PATH=str(root), MINETEST_USER_PATH=str(root))
        log = args.out / "server.log"
        with log.open("wb") as out:
            subprocess.run([str(args.server.resolve()), "--world", str(world), "--gameid", "njupt",
                            "--config", str(conf), "--port", port, "--logfile", ""],
                           stdout=out, stderr=subprocess.STDOUT, check=True, timeout=90, env=env)
    receipt, = [json.loads(l.split("GALLERY_READBACK ",1)[1])
                for l in log.read_text().splitlines() if "GALLERY_READBACK " in l]
    if sorted((r["x"],r["z"]) for r in receipt) != sorted(map(tuple,loc)):
        raise ValueError("server did not read back each declared opening column")
    for r in receipt:
        roof = expected[r["x"], r["z"]] - .5
        clearance = r.get("clearance", 0.)
        if not (r["walkable"] and r.get("collision") == r["top"] and clearance >= 2.
                and r["glass"] == 0 and r.get("ceiling", "").startswith("campus:mat_")
                and clearance + r["top"] == roof):
            raise ValueError(f"unusable support or unexpected roof at {r}")
    by = {(r["x"],r["z"]):r["top"] for r in receipt}
    adjacent = [abs(y-by[p]) for (x,z),y in by.items() for p in ((x+1,z),(x,z+1)) if p in by]
    with args.pack.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    summary=dict(pack_sha256=digest,checked_columns=len(receipt),glass_nodes=0,
                 min_clearance_m=min(r["clearance"] for r in receipt),
                 support_nodes=dict(Counter(r["support"] for r in receipt)),
                 max_neighbor_step_m=max(adjacent, default=0.),
                 min_ground_m=min(r["top"] for r in receipt),
                 max_ground_m=max(r["top"] for r in receipt))
    print(json.dumps(summary, ensure_ascii=False))
    (args.out/"receipt.json").write_text(json.dumps(dict(summary,rows=receipt),
                                                   ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
