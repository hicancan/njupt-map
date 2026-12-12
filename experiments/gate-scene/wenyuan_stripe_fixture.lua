-- Only loaded into an explicitly stamped, isolated QA world. Never installed by src.world.
return function(root)
    local input = assert(io.open(root .. "/stripe-fixture.json", "rb"))
    local h = assert(core.parse_json(input:read("*a")))
    input:close()
    assert(h.schema == "wenyuan-nodebox-fixture/1")
    local ids, index = {}, {}
    for name, shape in pairs(h.nodes) do
        local outside = shape.asphalt
        local top = shape.paint and outside .. "^" .. shape.paint or outside
        core.register_node("campus:stripe_fixture_" .. name, {
            description = "Wenyuan test-only asphalt support",
            drawtype = "nodebox",
            walkable = true,
            pointable = true,
            diggable = false,
            node_box = {type = "fixed", fixed = shape.boxes},
            collision_box = {type = "fixed", fixed = shape.boxes},
            tiles = {top, outside, outside, outside, outside, outside},
            paramtype = "light",
            groups = {not_in_creative_inventory = 1},
            is_ground_content = false,
            sounds = default.node_sound_stone_defaults(),
        })
        ids[name] = core.get_content_id("campus:stripe_fixture_" .. name)
    end
    for _, rec in ipairs(h.columns) do
        local x, z, y, box_top, key = unpack(rec)
        local row = index[z] or {}
        row[x] = {y, assert(ids[key]), box_top, 4}
        index[z] = row
    end
    return function(x,z)
        local row = index[z]
        return row and row[x]
    end
end
