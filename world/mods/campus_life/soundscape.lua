-- Local ambience for the authored entrance corridor, never a global loop.
return function(ctx)
    assert(type(ctx.near_corridor) == "function", "campus_life needs a corridor predicate")
    local interval, gain, ramp = 0.8, 0.34, 0.22
    local elapsed, clock = 0, 0
    local current = {}
    core.register_globalstep(function(dt)
        elapsed, clock = elapsed + dt, clock + dt
        if elapsed < interval then return end
        elapsed = elapsed % interval
        for _, player in ipairs(core.get_connected_players()) do
            local name, pos = player:get_player_name(), player:get_pos()
            local state = current[name]
            -- Query predicted daylight instead of the current brightness, so this
            -- is an outdoor/shade check rather than a night-time audio cutoff.
            local near = false
            if pos and ctx.near_corridor(pos) then
                local light = core.get_natural_light({x=pos.x,y=pos.y+1,z=pos.z}, 0.5)
                near = light ~= nil and light >= 13
            end
            if near and (not state or (not state.handle and clock >= state.next_start)) then
                local handle = core.sound_play("campus_life_breeze", {
                    gain=gain, fade=ramp, loop=true, to_player=name,
                }, false)
                if handle then
                    current[name] = {handle=handle, next_start=clock}
                else
                    current[name] = {next_start=clock + 2.4}
                end
            elseif not near and state and state.handle then
                core.sound_fade(state.handle, ramp, 0)
                state.handle, state.next_start = nil, clock + gain / ramp
            end
        end
    end)
    core.register_on_leaveplayer(function(player)
        local name = player:get_player_name()
        local state = current[name]
        if state and state.handle then core.sound_stop(state.handle) end
        current[name] = nil
    end)
end
