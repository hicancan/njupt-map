-- One author-owned ordinary sky for the published world; no effect particles,
-- cloud meshes, fixed clock, or host bridge overrides are required.
core.register_on_joinplayer(function(player)
    local sky = player:get_sky(true)
    if sky.type ~= "regular" then return end
    local colors = sky.sky_color
    colors.day_sky, colors.day_horizon = "#a8c5d6", "#d5ddde"
    if colors.fog_tint_type == "default" then
        colors.fog_tint_type = "custom"
        colors.fog_sun_tint, colors.fog_moon_tint = "#ffc795", "#9aafc6"
    end
    -- Preserve any already authored fog interval and never change view distance.
    if sky.fog and sky.fog.fog_start == -1 then sky.fog.fog_start = 0.6 end
    sky.clouds = false
    player:set_sky(sky)
end)
