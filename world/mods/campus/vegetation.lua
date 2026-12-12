-- Draw only the intersecting part of each crown, including trees rooted in a neighbour chunk.
-- No random state, schematic origin, or mapgen-order dependent neighbour writes.
return function(path, column)
    local f = assert(io.open(path .. "/vegetation.json", "rb"))
    local layer = assert(core.parse_json(f:read("*a"))); f:close()
    assert(layer.version == 1, "unsupported campus vegetation")
    local clear, buckets, reach = {}, {}, 0
    for _, s in ipairs(layer.clear_surfaces) do clear[s] = true end
    for _, profile in ipairs(layer.templates) do
        reach = math.max(reach, profile.reach)
        profile.nodes = {}
        for i, material in ipairs(profile.materials) do
            local name = "campus:mat_" .. material:gsub("%-", "_")
            assert(core.registered_nodes[name], "missing vegetation material: " .. name)
            profile.nodes[i] = core.get_content_id(name)
        end
    end
    -- Column v1 surface 5 = path (asserted by campus/init.lua). Only broad
    -- crowns can span a footpath. Reserve the first five metres for movement;
    -- a trunk is never permitted to borrow a neighbouring path column.
    local footpath, crown_reach, headroom = 5, 5, 5
    local side = 32
    local function bucket(x, z) return x .. ":" .. z end
    for _, tree in ipairs(layer.anchors) do
        local k = bucket(math.floor(tree[1]/side), math.floor(tree[3]/side))
        if not buckets[k] then buckets[k] = {} end
        table.insert(buckets[k], tree)
    end
    local air = core.get_content_id("air")
    return function(data, area, minp, maxp)
        for iz = math.floor((minp.z-reach)/side), math.floor((maxp.z+reach)/side) do
            for ix = math.floor((minp.x-reach)/side), math.floor((maxp.x+reach)/side) do
                for _, tree in ipairs(buckets[bucket(ix, iz)] or {}) do
                    local tx, gy, tz = tree[1], tree[2], tree[3]
                    local profile = layer.templates[tree[4]]
                    if gy < maxp.y and gy + profile.height >= minp.y
                        and tx + profile.reach >= minp.x and tx - profile.reach <= maxp.x
                        and tz + profile.reach >= minp.z and tz - profile.reach <= maxp.z then
                        for _, span in ipairs(profile.spans) do
                            local x, z = tx + span[1], tz + span[2]
                            if x >= minp.x and x <= maxp.x and z >= minp.z and z <= maxp.z then
                                local floor, water, surface, building = column(x, z)
                                local overhang = surface == footpath and span[5] == 2
                                    and profile.reach >= crown_reach
                                if water == -32768 and building == 0 and (clear[surface] or overhang) then
                                    local lo = math.max(minp.y, gy + span[3], floor + 1 + (overhang and headroom or 0))
                                    local hi = math.min(maxp.y, gy + span[4])
                                    for y = lo, hi do
                                        local index = area:index(x, y, z)
                                        if data[index] == air then data[index] = profile.nodes[span[5]] end
                                    end
                                end
                            end
                        end
                    end
                end
            end
        end
    end
end
