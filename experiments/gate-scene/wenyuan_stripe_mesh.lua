-- A local QA world only. Never register an unverified collision sidecar.
return function(root)
    local function read(file)
        local f = assert(io.open(file, "rb"))
        local data = f:read("*a"); f:close()
        return data
    end
    local snapshot = assert(core.parse_json(read(root .. "/stripe-check.json")))
    local function check(path,key)
        local data = read(path .. "/" .. key)
        assert(core.sha1(data) == snapshot[key], "unverified crossing support: " .. key)
        return data
    end
    for _, name in ipairs({"campus.json","campus.bin","finished.json","finished.lua","stripe-fixture.lua"}) do
        check(root,name)
    end
    check(assert(core.get_modpath("campus_life")),"tracks.json")
    local h = assert(core.parse_json(check(root,"stripe-fixture.json")))
    assert(h.schema == "wenyuan-mesh-fixture/1")
    local ids, index = {}, {}
    for name, shape in pairs(h.nodes) do
        core.register_node("campus:stripe_fixture_" .. name, {
            description = "Wenyuan test-only asphalt support",
            drawtype = shape.mesh and "mesh" or "airlike",
            mesh = shape.mesh,
            tiles = shape.tiles,
            walkable = true,
            pointable = true,
            diggable = false,
            selection_box = {type = "fixed", fixed = shape.boxes},
            collision_box = {type = "fixed", fixed = shape.boxes},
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
