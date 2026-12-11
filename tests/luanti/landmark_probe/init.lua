local f = assert(io.open(core.get_modpath("campus").."/landmarks.json","rb"))
local h=core.parse_json(f:read("*a"));f:close()
core.after(0.1, function()
 local pts={}
 local anchors={}
 local want=0
 for _,s in ipairs(h.subjects) do
  for _,p in ipairs(s.parts) do
   local pos=vector.new(p.pos[1],p.pos[2],p.pos[3])
   pts[#pts+1]={pos,"campus:"..p.model}
   anchors[core.pos_to_string(pos)]=true
  end
 end
 for _,p in ipairs(h.solid) do
  local pos=vector.new(p[1],p[2],p[3])
  if not anchors[core.pos_to_string(pos)] then pts[#pts+1]={pos,"campus:landmark_collision"} end
 end
 local remaining=#pts
 local wrong=0
 for _,p in ipairs(pts) do
  core.emerge_area(p[1],p[1],function(_,_,calls)
   if calls~=0 then return end
   core.after(0,function()
    local actual=core.get_node(p[1]).name
    if actual~=p[2] then wrong=wrong+1;core.log("error",p[2].." at "..core.pos_to_string(p[1]).." is "..actual) end
    remaining=remaining-1
    if remaining==0 then core.log("action","LANDMARK_AUDIT tested="..#pts.." wrong="..wrong);core.request_shutdown("audit finished",false,0) end
   end)
  end)
 end
end)
