-- Non-engine contract tests; the native walkthrough is a separate receipt.
local src=assert(arg[1],'mod path required')
for _,f in ipairs({'init.lua','mobility.lua','timing.lua'}) do assert(loadfile(src..'/'..f)) end
local level=dofile(src..'/timing.lua')({first='2026-08-31',building='仙林/教1',days={0},bands={'23'},periods={{480,525}}})
assert(level('仙林/教1',1788134400)==2) -- 2026-08-31 08:00 Asia/Shanghai
assert(level('仙林/行政楼',1788134400)==0);assert(level('仙林/教1',1788134400-20*60)==0)
assert(level('仙林/教1',1788134400+46*60)==3);assert(level('仙林/教1',1788134400+86400)==0)
local function run(building,band,low,breakage)
 local entities,sim= {}, {};local people={{p={x=12,y=.5,z=-7},get_pos=function(self) return self.p end,get_look_dir=function() return {x=1,y=0,z=0} end}}
 local blocked=false
 core={
  get_connected_players=function() return people end,dir_to_yaw=function(d)return math.atan(d.x,d.z) end,
  get_node_or_nil=function(p) if blocked and breakage=='unload' then return nil end
    if blocked and breakage=='ceiling' and p.y==2 then return {name='campus:stone'} end
    return {name=p.y==0 and (blocked and breakage=='wet' and 'default:water_source' or p.z==2 and 'campus:asphalt' or 'campus:path') or 'air'} end,
  get_node_boxes=function(k,p,n)assert(k=='collision_box');return {{-.5,-.5,-.5,.5,.5,.5}} end,
  register_entity=function(k,v)entities[k]=v;assert(not v.initial_properties.static_save and not v.initial_properties.pointable and not v.initial_properties.physical) end,
  register_globalstep=function(f)sim.step=f end,
  add_entity=function(pos,name)
   assert(entities[name]);local o={p=pos,name=name,initial=pos};function o:set_properties(t)self.texture=t.textures[1] end
   function o:set_animation(range,s)self.speed=s end;function o:set_yaw(y)self.yaw=y end;function o:get_pos()return self.p end
   function o:move_to(p,cont) assert(cont and p.y==.506);self.p=p end;function o:remove() self.del=true;self.p=nil end
   sim[#sim+1]=o;return o end
 }
 local function active()local n=0;for _,v in ipairs(sim)do if not v.del then n=n+1 end end;return n end
 local function loop(n)for i=1,n do sim.step(.16) end end
 dofile(src..'/mobility.lua')({reduced=low,tracks={
 {kind='walker',nodes={'campus:path'},building=building,search_y={0,1},xz={{0,0},{24,0}},phase=.35,speed=1.07},
 {kind='cycle',nodes={'campus:asphalt'},search_y={0,1},xz={{0,2},{24,2}},phase=.84,speed=2.75}},level=function()return band end})
 loop(38);print('active',building,band,low,active())
 if building and band==0 then assert(active()==1) elseif building and band==3 and not low then assert(active()==3) else assert(active()==2) end
 local seen=false;for _,o in ipairs(sim) do if not o.del and o.p.x~=o.initial.x then seen=true end end;assert(seen)
 if building==nil then
    local w;for _,o in ipairs(sim) do if o.name=='campus_life:walker' and not o.del then w=o end end
    assert(w);local x=w.p.x;people[1].p={x=x+2.2,y=.506,z=0}
    loop(5);assert(w.p.x==x,'walker did not yield when facing the real player')
    loop(24);assert(w.p.x<x-1 and w.p.z==0,'walker did not retreat along the same path')
 end
 blocked=true;loop(12);assert(active()==0,'blocked/unloaded surface accepted')
 people={};loop(40);assert(active()==0)
end
run(nil,0,false,'ceiling');run('school',3,false,'unload');run('school',0,false,'wet');run('school',3,true,'ceiling')
print('timing boundaries, area isolation, class bands, trusted ground, headroom, unload, culling, caps: ok')
