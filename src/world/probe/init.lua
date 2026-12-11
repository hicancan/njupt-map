-- Test-only worldmod. Read VoxelManip after emerge, never write a map node.
local root = core.get_worldpath()
local function slurp(path)
    local f = assert(io.open(path, "rb")); local s = f:read("*a"); f:close(); return s
end
local q = assert(core.parse_json(slurp(root .. "/probe.json")))
local mod = core.get_modpath("campus")
local h = assert(core.parse_json(slurp(mod .. "/campus.json")))
local columns = core.decompress(slurp(mod .. "/campus.bin"), "zstd")
local n = h.w*h.h
local offsets, count = {}, 0
for _, f in ipairs(h.arrays) do
    local field, size = f:match("^([^:]+):[iu](%d+)$")
    offsets[field], count = count, count+tonumber(size)/8*n
end
assert(count == #columns)
local function i16(field, i)
    local lo, hi = columns:byte(offsets[field] + 2*i + 1, offsets[field] + 2*i + 2)
    return lo + 256*(hi < 128 and hi or hi-256)
end
local function u16(v) return string.char(v%256, math.floor(v/256)%256) end
local air, ignore = core.CONTENT_AIR, core.CONTENT_IGNORE
local x, z = q.x0, q.z0
local names, by_id, invisible = {}, {}, {}
for k, bid in ipairs(h.building_ids) do by_id[bid] = k-1 end
for name, def in pairs(core.registered_nodes) do
    if def.drawtype == "airlike" and name ~= "ignore" then invisible[core.get_content_id(name)] = true end
end
invisible[air] = true
local function finish()
    local rows = {}
    for id, _ in pairs(names) do
        local name = core.get_name_from_content_id(id)
        local def = assert(core.registered_nodes[name], "unregistered node " .. name)
        local tex = def.tiles and def.tiles[1]
        local texture = type(tex) == "string" and tex or type(tex) == "table" and tex.name or ""
        rows[tostring(id)] = {node=name, texture=texture}
    end
    local f = assert(io.open(root .. "/nodes.json", "wb")); f:write(core.write_json(rows)); f:close()
    core.request_shutdown("World node readback complete", false, 0)
end
local function consume(a, b)
    local vm = core.get_voxel_manip()
    local lo, hi = vm:read_from_map(a,b)
    local area = VoxelArea:new({MinEdge=lo, MaxEdge=hi})
    local data = vm:get_data()
    local f = assert(io.open(root .. "/tile_" .. x .. "_" .. z .. ".bin", "wb"))
    for zz=z,b.z do
        local row = {}
        for xx=x,b.x do
            local i = (zz-h.z0)*h.w + xx-h.x0
            local ground, roof = i16("ground",i), i16("top",i)-1
            local id = data[area:index(xx,b.y,zz)]
            local y = b.y
            while y >= a.y and invisible[id] do
                y = y-1
                if y >= a.y then id = data[area:index(xx,y,zz)] end
            end
            assert(y >= a.y and y < b.y and id ~= ignore, "unloaded/empty/truncated column at " .. xx .. "," .. zz)
            -- For a lake, test the actual water surface, not just the submerged dirt bed.
            local surface_y = math.max(ground, i16("water",i))
            if campus_world.finished_top then
                -- A supported fractional cap can be in the node above the
                -- old seating datum. Read the physical top, not its backing
                -- dirt. Subtracting .5 and then ceiling recovers its y.
                surface_y = math.ceil(campus_world.finished_top(xx,zz)-.5)
            end
            local soil = data[area:index(xx,surface_y,zz)]
            local lid = roof >= a.y and data[area:index(xx,roof,zz)] or air
            assert(soil ~= ignore and lid ~= ignore, "unloaded ground or roof")
            names[id], names[soil], names[lid] = true, true, true
            local bid = campus_world.building_at(xx,zz)
            local assigned = bid and assert(by_id[bid], "unknown live building") or 0
            row[#row+1] = u16(id) .. u16(y) .. u16(soil) .. u16(lid) .. u16(assigned)
        end
        f:write(table.concat(row))
    end
    f:close()
end
local function step()
    if z >= q.z0+q.h then finish(); return end
    local a = {x=x,y=q.ymin,z=z}
    local b = {x=math.min(x+q.tile-1,q.x0+q.w-1),y=q.ymax,z=math.min(z+q.tile-1,q.z0+q.h-1)}
    core.emerge_area(a,b,function(_,action,left)
        assert(action ~= core.EMERGE_CANCELLED and action ~= core.EMERGE_ERRORED, "emerge failed")
        if left == 0 then
            consume(a,b)
            x = x+q.tile
            if x >= q.x0+q.w then x=q.x0; z=z+q.tile end
            core.after(0, step)
        end
    end)
end
core.register_on_mods_loaded(function() core.after(0,step) end)
