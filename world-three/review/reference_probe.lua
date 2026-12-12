-- Disposable local screenshot instrumentation. Never ship in world.pack.
local a = core.parse_json([==[POSE]==])
local initialized, t, cadence = false, 0, 0
core.register_globalstep(function(dt)
    local p = core.get_connected_players()[1]
    if not p then return end
    if not initialized then
        p:set_physics_override({gravity=0})
        p:set_pos({x=a.xyz[1], y=a.xyz[2], z=a.xyz[3]})
        p:set_look_vertical(a.pitch_rad)
        p:set_look_horizontal(a.yaw_rad)
        p:set_fov(a.vfov, false, 0)
        p:hud_set_flags({hotbar=false,wielditem=false,healthbar=false,crosshair=false})
        core.set_timeofday(.42)
        initialized = true
    end
    t=t+dt; cadence=cadence+dt
    if cadence<.25 then return end
    cadence=0
    local hidden=0
    for id,h in pairs(p:hud_get_all()) do
        if h.position and math.abs(h.position.x-.5)<.001 and math.abs(h.position.y-.04)<.001 then
            p:hud_change(id,"position",{x=.5,y=-2})
            hidden=hidden+1
        end
    end
    print("REFERENCE_POSE "..core.write_json({position=p:get_pos(),yaw=p:get_look_horizontal(),
      pitch=p:get_look_vertical(),eye_height=p:get_properties().eye_height,requested_fov=p:get_fov(),
      time=t,hidden=hidden}))
end)
