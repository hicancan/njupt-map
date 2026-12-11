-- Test overlay only; fresh in-memory world. Never packaged with the campus.
local cfg = assert(core.parse_json([==[%%CONFIG%%]==]))
local fix = vector.new(cfg.eye_xyz[1], cfg.eye_xyz[2], cfg.eye_xyz[3])
local eye_height = cfg.probe_eye_height or 1.47
local colors = {'pin_a', 'pin_b', 'pin_c'}
local function set(p)
    p:set_physics_override({gravity=0,speed=0,jump=0})
    p:set_properties({physical=false, collide_with_objects=false, collisionbox={0,0,0,0,0,0}, eye_height=eye_height})
    p:set_eye_offset(vector.zero(), vector.zero(), vector.zero())
    p:set_camera({mode='first'})
    p:set_pos(vector.offset(fix,0,-eye_height,0))
    p:set_look_horizontal(cfg.yaw_luanti_rad)
    p:set_look_vertical(cfg.pitch_luanti_rad)
    p:set_fov(cfg.fov_setting,false,0)
    p:hud_set_flags({hotbar=false,healthbar=false,crosshair=false,wielditem=false,breathbar=false,chat=false,minimap=false,basic_debug=false})
    p:set_clouds({density=0,speed={x=0,z=0}})
    core.set_timeofday(.47)
end
core.register_on_joinplayer(function(p)
    local name=p:get_player_name()
    core.after(1,function()
        local p=core.get_player_by_name(name)
        if not p then return end
        set(p)
        core.emerge_area(vector.offset(fix,-32,-16,-32),vector.offset(fix,32,16,32))
    end)
    core.after(6,function()
        local p=core.get_player_by_name(name)
        if not p then return end
        set(p)
        for i,v in ipairs(cfg.pins) do
            p:hud_add({type='image_waypoint',name=colors[i],text=colors[i]..'.png',scale={x=1,y=1},
                world_pos=vector.new(v[1],v[2],v[3]),alignment={x=0,y=0},z_index=999})
        end
        core.log('action','CAMERA_PINS_READY')
    end)
end)
core.register_chatcommand('clearpins',{func=function(name)
    local p=assert(core.get_player_by_name(name))
    for id,s in pairs(p:hud_get_all()) do p:hud_remove(id) end
    local w=assert(core.get_player_window_information(name)).size
    core.log('action','CAMERA_CLEAN '..core.write_json({
        feet=p:get_pos(),eye_height=p:get_properties().eye_height,window={w.x,w.y},
        yaw=p:get_look_horizontal(),pitch=p:get_look_vertical(),fov=p:get_fov()
    }))
    return true
end})
