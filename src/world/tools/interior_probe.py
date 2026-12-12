"""Install a disposable headless Luanti verifier or render its sampled, north-up floor slice."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

PROBE = r'''
local root=core.get_worldpath()
local f=assert(io.open(core.get_modpath("campus").."/interiors.json","rb"))
local h=core.parse_json(f:read("*a"));f:close()
local out={checked=0,failures={},floors=0,doors=0,flights=0}
local function node(x,y,z) return core.get_node({x=x,y=y,z=z}).name end
local function check(ok,what,x,y,z)
    out.checked=out.checked+1
    if not ok then
        table.insert(out.failures,{what,x,y,z,node(x,y,z)})
    end
end
local function prefix(s,p) return s:sub(1,#p)==p end
local function sample(l)
    local rows={}
    for z=l.z+l.h-1,l.z,-1 do
        local row={}
        for x=l.x,l.x+l.w-1 do
            local foot,head=node(x,l.y,z),node(x,l.y+1,z)
            local c = head=="campus:partition" and "W" or prefix(head,"campus:room_door") and "D"
                or prefix(head,"campus:half_flight") and "S" or head~="air" and "#"
                or foot=="campus:room_floor" and "R" or foot=="campus:corridor_floor" and "C"
                or foot=="campus:service_floor" and "U" or "."
            table.insert(row,c)
        end
        table.insert(rows,table.concat(row))
    end
    core.safe_file_write(root.."/interior-slice.json",core.write_json({id=l.id,y=l.y,rows=rows}))
end
local process
process=function(i)
    local l=h.levels[i]
    if not l then
        core.safe_file_write(root.."/interior-result.json",core.write_json(out))
        core.log("action","INTERIORS "..out.checked.." checks, "..#out.failures.." failures")
        core.request_shutdown("interior probe complete", false, 0)
        return
    end
    local lo={x=l.x,y=l.y,z=l.z};local hi={x=l.x+l.w-1,y=l.y+l.height+2,z=l.z+l.h-1}
    core.emerge_area(lo,hi,function(_,_,rem)
        if rem~=0 then return end
        core.after(0,function()
            out.floors=out.floors+1
            for _,d in ipairs(h.doors) do if d.floor==l.id then
                out.doors=out.doors+1
                local x,y,z=d.x,l.y,d.z
                local stem="campus:room_door_"..(d.dx~=0 and "x" or "z").."_open_"
                check(node(x,y+1,z)==stem.."low","door low",x,y+1,z)
                check(node(x,y+2,z)==stem.."high","door high",x,y+2,z)
                for s=-1,1,2 do
                    local xx,zz=x+s*d.dx,z+s*d.dz
                    local floor=node(xx,y,zz)
                    local valid=s<0 and floor=="campus:room_floor" or s>0 and
                        (floor=="campus:corridor_floor" or floor=="campus:service_floor")
                    check(valid,"door witness floor",xx,y,zz)
                    for up=1,2 do check(node(xx,y+up,zz)=="air","door approach headroom",xx,y+up,zz) end
                end
            end end
            for _,f in ipairs(h.flights) do if f.lower:sub(1,#l.id+1)==l.id.."/" then
                out.flights=out.flights+1
                for s=-1,f.rise do
                    local x,z=f.x+s*f.dx,f.z+s*f.dz
                    local y=f.y+math.max(0,math.min(s+1,f.rise))
                    local name=node(x,y,z)
                    if s>=0 and s<f.rise then
                        local dir=f.dx==1 and "east" or f.dx==-1 and "west" or f.dz==1 and "north" or "south"
                        check(name=="campus:half_flight_"..dir,"tread",x,y,z)
                    else check(name=="campus:service_floor","landing",x,y,z) end
                    for up=1,2 do check(node(x,y+up,z)=="air","stair headroom",x,y+up,z) end
                end
            end end
            if l.id==core.settings:get("interior_slice_floor") then sample(l) end
            process(i+1)
        end)
    end)
end
core.register_on_mods_loaded(function() core.after(0,function() process(1) end) end)
'''


def install(world):
    dest=world/'worldmods/interiorcheck'
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'mod.conf').write_text('name = interiorcheck\ndepends = campus\n',encoding='utf-8')
    (dest/'init.lua').write_text(PROBE,encoding='utf-8')


def render(world,output):
    s=json.loads((world/'interior-slice.json').read_bytes())
    result=json.loads((world/'interior-result.json').read_bytes())
    rows=s['rows']; w,h=len(rows[0]),len(rows)
    shades={'R':('#d6c4a9','Room'), 'C':('#a7b7bd','Corridor'), 'W':('#493e38','Partition'),
            'D':('#ca613e','Door'), 'U':('#75948a','Service core'), 'S':('#ecbc53','Tread'),
            '#':('#353b40','Other solid'), '.':('#e6e4db','Other / air')}
    raster=Image.new('RGB',(w,h)); raster.putdata([tuple(bytes.fromhex(shades[c][0][1:])) for row in rows for c in row])
    scale=min(8,max(3,1000//w)); canvas=Image.new('RGB',(max(710,w*scale+32),h*scale+106),'#f8f6f0')
    canvas.paste(raster.resize((w*scale,h*scale),Image.Resampling.NEAREST),(16,43))
    draw=ImageDraw.Draw(canvas)
    draw.text((16,7),f"LUANTI / NODE SLICE  |  y = {int(s['y'])} m   |   north up",fill='#31383b')
    draw.text((16,23),f"{w} x {h} real generated columns; test suite: {int(result['checked'])} sampled nodes; {len(result['failures'] or [])} mismatches.",fill='#31383b')
    for i,(color,label) in enumerate(shades.values()):
        x,y=16+(i%4)*160,49+h*scale+(i//4)*21
        draw.rectangle((x,y,x+13,y+13),fill=color);draw.text((x+19,y),label,fill='#31383b')
    output.parent.mkdir(parents=True,exist_ok=True);canvas.save(output)
    if result['failures']:
        raise SystemExit('headless probe reported a node mismatch')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('world',type=Path); p.add_argument('--render',type=Path)
    args=p.parse_args()
    if args.render: render(args.world,args.render)
    else: install(args.world)


if __name__=='__main__': main()
