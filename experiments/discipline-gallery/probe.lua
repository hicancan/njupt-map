-- Test-only overlay. Spawn once at the authored path, then leave movement to the engine.
local c = assert(core.parse_json([==[%%CONFIG%%]==]))
local start = vector.new(c.start[1], c.start[2], c.start[3])
local p, elapsed, ledger = nil, 0, 0
local function receipt(label)
    local q = p:get_pos()
    local x,z = math.floor(q.x+.5),math.floor(q.z+.5)
    local top = campus_world.finished_top(x,z)
    local t = vector.new(x, math.floor(top+.49), z)
    local under = core.get_node(t).name
    core.log('action',label .. ' ' .. core.write_json({
        x=q.x,y=q.y,z=q.z,yaw=p:get_look_horizontal(),pitch=p:get_look_vertical(),
        eye=p:get_properties().eye_height, support=under, grade_top=top,
        walkable=core.registered_nodes[under].walkable,paced=p:get_player_control().up,
        t=elapsed
    }))
end
core.register_on_joinplayer(function(pl)
    local name=pl:get_player_name()
    core.after(1,function()
        local here=core.get_player_by_name(name)
        local privileges=core.get_player_privs(name)
        privileges.fly=nil; privileges.fast=nil; privileges.noclip=nil
        core.set_player_privs(name,privileges)
        core.set_timeofday(.47)
        here:set_clouds({density=0,speed={x=0,z=0}})
        here:hud_set_flags({hotbar=false,healthbar=false,crosshair=false,wielditem=false,
                           breathbar=false,chat=false,minimap=false,basic_debug=false})
        core.emerge_area(vector.offset(start,-28,-7,-31),vector.offset(start,28,10,10),
            function(_,_,remaining)
                if remaining ~= 0 then return end
                core.after(.15,function()
                    here:set_pos(start)
                    here:set_look_horizontal(c.yaw)
                    here:set_look_vertical(0)
                    here:set_fov(c.fov,false,0)
                    core.after(1,function()
                        p=here
                        here:set_look_horizontal(c.yaw)
                        here:set_look_vertical(0)
                        receipt('GALLERY_READY')
                    end)
                end)
            end)
    end)
end)
core.register_globalstep(function(dt)
    if not p then return end
    elapsed = elapsed + dt
    ledger = ledger + dt
    if ledger >= .15 then
        ledger=0
        receipt('GALLERY_STEP')
    end
end)

-- Enable declared exploration capabilities only after the ordinary W route.
-- All movement and turning still come from client input.
core.register_chatcommand('gallery_explore',{func=function(name, step)
    local here=assert(core.get_player_by_name(name))
    local privileges=core.get_player_privs(name)
    privileges.fast=true
    privileges.fly=true
    core.set_player_privs(name,privileges)
    if step == 'reverse' then
        -- Match the marked axis from the opposite end for the speed test.
        here:set_look_horizontal((c.yaw+math.pi)%(2*math.pi))
        here:set_look_vertical(0)
    end
    receipt('GALLERY_EXPLORE')
    return true
end})
