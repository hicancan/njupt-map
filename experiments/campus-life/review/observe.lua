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
    core.log('action','[life-review] '..core.write_json({clock=elapsed,player=player:get_pos(),look=player:get_look_dir(),yaw=player:get_look_horizontal(),pitch=player:get_look_vertical(),people=rows},false))
end)
