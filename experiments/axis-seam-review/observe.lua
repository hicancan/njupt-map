-- A disposable worldmod mounted separately from the exact release. It can only
-- observe the engine and point the camera. Browser key events do the walking.
local route = core.parse_json([==[WAYPOINTS]==])
local stage, seq, walked = 1, 0, false
local function node(x,y,z)
  local pos={x=x,y=y,z=z}
  local t=core.get_node(pos)
  local d=core.registered_nodes[t.name]
  return t.name, d and d.liquidtype~="none",
    d and d.walkable and core.get_node_boxes("collision_box",pos,t) or {}
end
local function read(q,box,dx,dz,ceiling)
  local best,material,liquid,unknown=-1000,"",false,false
  local collision_boxes, obstacle = {}, false
  local x1,x2,z1,z2=q.x+box[1],q.x+box[4],q.z+box[3],q.z+box[6]
  local feet,head=q.y+box[2],q.y+box[5]
  local function overlaps(l,r,n,f) return l<f-.0005 and r>n+.0005 end
  for x=math.floor(x1+.5-.11),math.floor(x2+.5+.11) do
    for z=math.floor(z1+.5-.11),math.floor(z2+.5+.11) do
      for y=math.floor(feet-1),math.floor(head+.5) do
        local name,wet,boxes=node(x,y,z)
        if name=="ignore" then unknown=true end
        if wet and y+.5>feet+.01 and y-.5<head and
          overlaps(x1,x2,x-.5,x+.5) and overlaps(z1,z2,z-.5,z+.5) then liquid=true end
        for _,b in ipairs(boxes) do
          local top=y+b[5]
          if top>=feet-.75 and y+b[2]<head then
            local under=overlaps(x1,x2,x+b[1],x+b[4]) and overlaps(z1,z2,z+b[3],z+b[6])
            local forward=overlaps(x1+dx,x2+dx,x+b[1],x+b[4]) and overlaps(z1+dz,z2+dz,z+b[3],z+b[6])
            if under or forward then
              collision_boxes[#collision_boxes+1]={x,y,z,name,b}
              if under and top<=feet+(ceiling or .06) and top>best then best,material=top,name end
              if forward and top>feet+.06 then obstacle=true end
            end
          end
        end
      end
    end
  end
  return {material=material,top=best>-1000 and best or false},collision_boxes,liquid,unknown,obstacle
end
-- These are separate queries of loaded collision boxes, not synthetic player frames.
-- Probe at most half a node apart between successive reported centres. Do not
-- infer y between samples: follow only the actual supported top on each probe.
local previous
local buffer,bytes,age={},0,0
local function flush()
  if #buffer>0 then print("WALK_BATCH ["..table.concat(buffer,",").."]") end
  buffer,bytes,age={},0,0
end
local function send(entry)
  if bytes+#entry>3000 then flush() end
  buffer[#buffer+1]=entry
  bytes=bytes+#entry+1
end
local function sweep(q,box)
  if not previous then return end
  local u=previous
  local dx,dz=q.x-u.x,q.z-u.z
  local n=math.ceil(math.sqrt(dx*dx+dz*dz)*2)
  if n>64 then return -1 end
  local y=u.y
  for j=1,n-1 do
    local cell={x=u.x+j*dx/n,y=y,z=u.z+j*dz/n}
    local support,boxes,wet,unknown=read(cell,box,0,0,.50)
    send(core.write_json({kind="sweep",
      frame=seq,index=j,x=cell.x,z=cell.z,support=support,
      collision_boxes=boxes,wet=wet,unknown=unknown
    }))
    if support.top then y=support.top-box[2] end
  end
  return math.max(0,n-1)
end
core.register_globalstep(function(dt)
  local player=core.get_connected_players()[1]
  if not player then return end
  local q=player:get_pos()
  local k=player:get_player_control()
  local v=player:get_velocity()
  local box=player:get_properties().collisionbox
  local target=route[stage]
  if not target then return end
  local function distance() return math.sqrt((q.x-target[1])^2+(q.z-target[2])^2) end
  if k.up then walked=true end
  if stage<#route and distance()<2 then
    stage=stage+1;target=route[stage]
  end
  local yaw=math.atan2(q.x-target[1],target[2]-q.z)
  -- Keep the door ahead after key-up, even when inertial travel carries the
  -- player's centre slightly beyond the authored anchor. Never move the feet.
  if (stage<#route or distance()>2.8) and math.abs((yaw-player:get_look_horizontal()+math.pi)%(math.pi*2)-math.pi)>.011 then
    player:set_look_horizontal(yaw)
  end
  local heading=player:get_look_horizontal()
  local support,boxes,wet,unknown,barrier=read(q,box,-.10*math.sin(heading),.10*math.cos(heading))
  if not walked and seq==0 and (not support.top or math.abs(q.y+box[2]-support.top)>.04 or unknown) then return end
  seq=seq+1
  local count=sweep(q,box) or 0
  previous=q
  send(core.write_json({kind="step",
    frame=seq,sweep_count=count,dt=dt,time=core.get_us_time()/1000000,pos={q.x,q.y,q.z},velocity={v.x,v.y,v.z},
    player_box=box,collision_boxes=boxes,heading=heading,phase=stage,final=stage==#route,
    support=support,wet=wet,unknown=unknown,collision=k.up and barrier,
    free_move=core.settings:get_bool("free_move",false),
    controls={up=k.up,down=k.down,left=k.left,right=k.right,jump=k.jump,sneak=k.sneak,aux=k.aux1}
  }))
  age=age+dt
  if age>=.12 or stage==#route then flush() end
end)
