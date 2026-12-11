-- Read-only test mod installed separately from the candidate; never included in candidate mods.
local acc,elapsed=0,0
core.register_globalstep(function(dt)
    acc,elapsed=acc+dt,elapsed+dt
    if acc<.75 then return end;acc=0
    local player=core.get_connected_players()[1];if not player then return end
    local rows={}
    for _,e in pairs(core.luaentities) do
        if e.name=='campus_life:walker' or e.name=='campus_life:cycle' then
            local o=e.object;local p=o:get_pos();if p then
                local n=core.get_node_or_nil({x=p.x,y=p.y-.15,z=p.z});local h=core.get_node_or_nil({x=p.x,y=p.y+1.1,z=p.z})
                rows[#rows+1]={kind=e.name,pos=p,yaw=o:get_yaw(),foot=n and n.name,head=h and h.name}
            end
        end
    end
    core.log('action','[life-review] '..core.write_json({clock=elapsed,player=player:get_pos(),player_foot=(core.get_node_or_nil(vector.add(player:get_pos(),{x=0,y=-.12,z=0})) or {}).name,look=player:get_look_dir(),yaw=player:get_look_horizontal(),pitch=player:get_look_vertical(),people=rows},false))
end)
-- Optional photo-only orientation. Never changes feet, clock, residents, or world, and is
-- unreachable outside this separately mounted review mod. Aim is NOT a user-input test.
local function compose(player,kind)
    local here=player:get_pos();local best,dd
    for _,e in pairs(core.luaentities) do if e.name=='campus_life:'..kind then
        local p=e.object:get_pos();local d=p and vector.distance(here,p)
        if d and d>2 and (not dd or d<dd) then best,dd=p,d end
    end end
    if not best then return false,'No nearby real entity' end
    local look={x=best.x-here.x,y=best.y+.98-here.y-1.5,z=best.z-here.z}
    player:set_look_horizontal(core.dir_to_yaw(look));player:set_look_vertical(-math.atan2(look.y,math.sqrt(look.x^2+look.z^2)))
    core.log('action','[life-camera] '..kind);return true
end
for _,pair in ipairs({{'lifewalker','walker'},{'lifecycle','cycle'}}) do local kind=pair[2]
    core.register_chatcommand(pair[1],{func=function(name)local p=core.get_player_by_name(name);if p then return compose(p,kind) end end})
end
-- Optional CAMERA-ONLY retake, not a route pass: the two witness poses were walked in
-- the unmodified route run on 1.0.2. Verify actual loaded support before restoring the camera.
for _,p in ipairs({{'lifepathview',22.73,-792.033,'campus:path'},{'liferoadview',49,-782.985,'campus:asphalt'},{'lifebendview',22.73,-782.088,'campus:asphalt'}}) do
    local command,x,z,node=p[1],p[2],p[3],p[4]
    core.register_chatcommand(command,{func=function(name)
        local who=core.get_player_by_name(name);if not who then return false end
        local n=core.get_node_or_nil({x=x,y=-16.625,z=z});local air=core.get_node_or_nil({x=x,y=-15.5,z=z})
        if not n or n.name~=node or not air or air.name~='air' then return false,'Unloaded/changed witness' end
        who:set_pos({x=x,y=-16.5,z=z});core.log('action','[life-retake] '..command);return true
    end})
end
