"""Probe native mapgen in an isolated new world (server path must be executable)."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import time

from PIL import Image, ImageDraw
import zstandard

from src.world.audit import read_columns, COLORS


LUA = """
local f=assert(io.open(core.get_modpath("facility_probe").."/check.json","rb"))
local batches=core.parse_json(f:read("*a")); f:close()
local out={}
local function check(i)
    local batch=batches[i]
    if not batch then
        local w=assert(io.open(core.get_worldpath().."/facility-readback.json","w"))
        w:write(core.write_json(out)); w:close()
        core.request_shutdown("facilities checked", false, 0); return
    end
    core.emerge_area(batch.lo,batch.hi,function(_,action,left,state)
        if action==core.EMERGE_CANCELLED or action==core.EMERGE_ERRORED then state.failed=true end
        if left~=0 then return end
        assert(not state.failed)
        core.after(0,function()
            local rows={}
            for _,v in ipairs(batch.rows) do
                local name=core.get_node({x=v[1],y=v[2],z=v[3]}).name
                rows[#rows+1]={v[1],v[2],v[3],name,core.registered_nodes[name].walkable}
            end
            out[#out+1]=rows; check(i+1)
        end)
    end,{})
end
core.register_on_mods_loaded(function() core.after(0,function() check(1) end) end)
"""


def run(pack, server, output):
    h,planes=read_columns(pack,True)
    output.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output) as td:
        tmp=Path(td)
        with pack.open("rb") as src, zstandard.ZstdDecompressor().stream_reader(src) as inp:
            with tarfile.open(fileobj=inp,mode="r|") as archive:
                archive.extractall(tmp,filter="data")
        lu=tmp/"luanti"
        mod=lu/"games/njupt/mods/campus"
        world=lu/"worlds/njupt"
        probe=world/"worldmods/facility_probe"
        probe.mkdir(parents=True)
        data=json.loads((mod/"facilities.json").read_bytes())
        names=data["names"]
        types=["crossing","court","cycle","light"]
        def score(name,row):
            x,y,z,k=row
            id=names[k-1]
            return {"crossing":id.startswith("ink") and planes["surf"][z-h["z0"],x-h["x0"]]==4,
                    "court":id.startswith("ink") and planes["surf"][z-h["z0"],x-h["x0"]]==3,
                    "cycle":id.startswith("cycle"),"light":id=="light"}[name]
        batches=[]
        for kind in types:
            tile=max(data["tiles"],key=lambda key: sum(score(kind,r) for r in data["tiles"][key]))
            rows=data["tiles"][tile]
            xy=[int(k)*16 for k in tile.split(",")]
            x,z=xy
            batches.append(dict(rows=rows,lo={"x":x,"y":min(r[1] for r in rows),"z":z},
                                hi={"x":x+15,"y":max(r[1] for r in rows),"z":z+15}))
        (probe/"mod.conf").write_text("name = facility_probe\ndepends = campus\n")
        (probe/"init.lua").write_text(LUA)
        (probe/"check.json").write_text(json.dumps(batches))
        (tmp/"test.conf").write_text("bind_address = 127.0.0.1\nserver_announce = false\nport = 33282\n")
        env={**os.environ,"LUANTI_USER_PATH":str(lu),"MINETEST_USER_PATH":str(lu)}
        t=time.monotonic()
        with (output/"server.log").open("w") as log:
            subprocess.run([str(server),"--world",str(world),"--gameid","njupt","--config",
                            str(tmp/"test.conf"),"--logfile",""],env=env,check=True,
                           timeout=120,stdout=log,stderr=subprocess.STDOUT)
        elapsed=time.monotonic()-t
        readback=json.loads((world/"facility-readback.json").read_bytes())
        sheet=Image.new("RGB",(4*208,248),"#172026");label=ImageDraw.Draw(sheet)
        bad=[];actual=Counter()
        for b,(batch,nodes,kind) in enumerate(zip(batches,readback,types,strict=True)):
            x0,z0=batch["lo"]["x"],batch["lo"]["z"]
            tile=Image.new("RGB",(64,64));d=ImageDraw.Draw(tile)
            for j in range(16):
                for i in range(16):
                    col=COLORS[planes["surf"][z0+j-h["z0"],x0+i-h["x0"]]]
                    d.rectangle((i*4,60-j*4,i*4+3,63-j*4),fill=col)
            for (x,y,z,code),(ax,ay,az,name,walkable) in zip(batch["rows"],nodes,strict=True):
                if (x,y,z)!=(ax,ay,az) or walkable or name!="campus:fac_"+names[code-1]:
                    bad.append([x,y,z,names[code-1],name]); continue
                name=name.removeprefix("campus:fac_");actual[name.split("_")[0]]+=1
                u,v=4*(x-x0),60-4*(z-z0)
                if name.startswith("ink_"):
                    mask=int(name[4:],16)
                    for bit in range(16):
                        if (mask>>bit)&1: d.point((u+bit%4,v+3-bit//4), fill="#efeee3")
                else:
                    color={"post":"#54636b","light":"#ffebbb","basket":"#d4884c"}.get(name,"#478388")
                    d.rectangle((u+1,v+1,u+2,v+2),fill=color)
            sheet.paste(tile.resize((192,192),Image.Resampling.NEAREST),(8+208*b,31))
            label.text((8+208*b,9),kind.upper(),fill="white")
            label.text((8+208*b,228),f"x={x0} z={z0}; 16 x 16 m",fill="#c3c9cb")
        sheet.save(output/"facilities-native.png")
        result=dict(native_probes=sum(len(b["rows"]) for b in batches),mismatch=len(bad),
                    details=bad[:20],node_counts=dict(actual),elapsed_s=round(elapsed,3))
        (output/"facilities-native.json").write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
        if bad: raise SystemExit(1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("pack","server","output"): p.add_argument("--"+arg,type=Path,required=True)
    args=p.parse_args()
    run(args.pack.resolve(),args.server.resolve(),args.output.resolve())
