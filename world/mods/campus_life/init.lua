local path=core.get_modpath('campus_life')
if not core.settings:get_bool('campus_life_enabled',true) then return end
local function read(file,optional)
    local f=io.open(file,'rb');if not f then if optional then return nil end;error('campus_life file missing') end
    local s=f:read('*a');f:close();return s
end
local tracks=assert(core.parse_json(read(path..'/tracks.json')))
local campus=core.get_modpath('campus')
-- The runtime only owns activity, never world truth. A changed ground pack fails closed.
for _,name in ipairs({'campus.json','campus.bin','finished.json','bridge.json'}) do
    local data=read(campus..'/'..name,true)
    if not data or core.sha1(data)~=tracks.fingerprint[name] then
        core.log('warning','[campus_life] Unreviewed local surface data; ambient activity disabled');return
    end
end
local ctx={path=path,tracks=tracks.tracks,reduced=core.settings:get_bool('campus_life_reduced',false)}
ctx.level=dofile(path..'/timing.lua')(assert(core.parse_json(read(path..'/class-windows.json'))))
-- Use the actual approved segments, not a guessed building enclosure; no second surface or transit graph.
function ctx.near_corridor(p)
    if not p then return false end
    for _,t in ipairs(ctx.tracks) do if not t.building and p.y>=t.search_y[1]-5 and p.y<=t.search_y[2]+14 then
        for i=2,#t.xz do
            local a,b=t.xz[i-1],t.xz[i];local x,z=b[1]-a[1],b[2]-a[2]
            local u=math.max(0,math.min(1,((p.x-a[1])*x+(p.z-a[2])*z)/(x*x+z*z)))
            if (p.x-a[1]-u*x)^2+(p.z-a[2]-u*z)^2<=35^2 then return true end
        end
    end end
    return false
end
dofile(path..'/mobility.lua')(ctx)

dofile(path..'/nature.lua')(ctx)
dofile(path..'/soundscape.lua')(ctx)
