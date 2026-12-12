-- Geometry and surface classes live in campus.bin; finishes are bound by stable
-- authored feature ID, never by display name, massing colour or global palette.
return function(path, H)
    local f = assert(io.open(path .. "/materials.json", "rb"))
    local M = assert(core.parse_json(f:read("*a"))); f:close()
    assert(M.version == 1, "unknown world material bindings")
    local cid = core.get_content_id
    local function node(key) return cid(assert(M.materials[key], key).node) end
    for key, mat in pairs(M.materials) do
        if mat.kind == "water" then
            -- Keep Minetest Game's liquid propagation, drowning and movement.
            core.override_item("default:water_source", { tiles = {mat.texture}, special_tiles = {mat.texture} })
            core.override_item("default:water_flowing", { tiles = {mat.texture}, special_tiles = {
                { name = mat.texture, backface_culling = false }, { name = mat.texture, backface_culling = true }
            } })
            core.register_alias(mat.node, "default:water_source")
        else
            local def = { description = key, tiles = { mat.texture }, groups = { cracky = 3 },
                is_ground_content = false, sounds = default.node_sound_stone_defaults() }
            if mat.kind == "glass" then
                def.drawtype = "glasslike"; def.paramtype = "light"; def.sunlight_propagates = true
                def.use_texture_alpha = "blend"; def.sounds = default.node_sound_glass_defaults()
            elseif mat.kind == "grass" then
                def.groups = { crumbly = 3 }; def.sounds = default.node_sound_dirt_defaults()
            end
            core.register_node(mat.node, def)
        end
    end
    local wall, roof, ground = {}, {}, {}
    for i, bid in ipairs(H.building_ids) do
        if i > 1 then
            local building = assert(M.buildings[bid], bid)
            wall[i-1], roof[i-1] = node(building.wall), node(building.roof)
        end
    end
    -- Surface class and finish are independent; e.g. greens and background
    -- grass share a texture but must remain distinguishable in a node dump.
    for i, surf in ipairs(H.surfaces) do
        local key = M.ground[surf]
        local mat, semantic = assert(M.materials[key], key), assert(M.surface_nodes[surf], surf)
        if surf == "water" then
            ground[i-1] = cid("default:dirt") -- water plane above the solid lake bed
        elseif surf == "grass" then
            core.override_item(semantic, { tiles = {mat.texture} })
            ground[i-1] = cid(semantic)
        else
            local finish = assert(core.registered_nodes[mat.node], key)
            core.register_node(semantic, { description = surf, tiles = {mat.texture}, groups = finish.groups,
                sounds = finish.sounds, is_ground_content = false })
            ground[i-1] = cid(semantic)
        end
    end
    return {ground = ground, wall = wall, roof = roof, slab = node(M.slab), glass = node(M.glass), material = node,
            water = node(M.ground.water), grass = cid(M.surface_nodes.grass)}
end
