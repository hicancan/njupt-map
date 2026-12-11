local p=core.get_modpath("portal_readback")
local f=assert(io.open(p.."/query.json","rb"));local c=assert(core.parse_json(f:read("*a")));f:close()
local function read()
 local out={}
 for _,q in ipairs(c.samples) do
  local x,z=q[2],q[3]
  local i,k=math.floor(x+.5),math.floor(z+.5)
  local src=campus_world.finished_top(i,k)
  local rows={}
  for j=-19,6 do
   local p={x=i,y=j,z=k};local n=core.get_node(p)
   assert(n.name~="ignore")
   local hit={}
   for _,b in ipairs(core.get_node_boxes("collision_box",p,n)) do
    if b[1]<=x-i and b[4]>=x-i and b[3]<=z-k and b[6]>=z-k then hit[#hit+1]={j+b[2],j+b[5]} end
   end
   if n.name~="air" then rows[#rows+1]={name=n.name,walkable=core.registered_nodes[n.name].walkable, y=j, hit=hit} end
  end
  out[#out+1]={station=q[1],x=x,z=z,i=i,k=k,grade=src,rows=rows}
 end
 f=assert(io.open(core.get_worldpath().."/portal-receipt.json","wb"));f:write(core.write_json(out));f:close()
 core.log("action","PORTAL_READBACK ".. #out)
 core.request_shutdown("readback complete",false,0)
end 
core.after(.15,function()
 local a,b=c.bounds[1],c.bounds[2]
 core.emerge_area({x=a[1],y=-21,z=a[2]},{x=b[1],y=6,z=b[2]},function(_,status,n)
  assert(status~=core.EMERGE_CANCELLED and status~=core.EMERGE_ERRORED)
  if n==0 then core.after(0,read) end
 end)
end)
