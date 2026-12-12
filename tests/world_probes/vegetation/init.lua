-- Install ONLY in a new test world's worldmods/vegetation_probe. Exits after writing a node dump.
local lo = {x=40,y=-24,z=-472}
local hi = {x=149,y=17,z=-352}
if core.settings:get_bool("north_lakepath_probe") then
    lo = {x=69,y=-20,z=-624}
    hi = {x=212,y=4,z=-548}
end
local slot = {}
for i, name in ipairs({"campus:mat_bark", "campus:mat_foliage", "campus:mat_foliage_autumn_gold"}) do
    slot[core.get_content_id(name)] = i
end
core.after(.2, function()
    core.emerge_area(lo, hi, function(_, action, left, state)
        if action == core.EMERGE_CANCELLED or action == core.EMERGE_ERRORED then state.error = true end
        if left ~= 0 then return end
        if state.error then error("vegetation probe: map emerge failed") end
        core.after(.1, function()
            local vm = VoxelManip()
            local mn, mx = vm:read_from_map(lo, hi)
            local area = VoxelArea:new({MinEdge=mn, MaxEdge=mx})
            local nodes, rows = vm:get_data(), {}
            for y=lo.y,hi.y do for z=lo.z,hi.z do
                local row={}
                for x=lo.x,hi.x do row[#row+1] = string.char(slot[nodes[area:index(x,y,z)]] or 0) end
                rows[#rows+1] = table.concat(row)
            end end
            local output = core.get_worldpath()
            local f = assert(io.open(output .. "/vegetation-nodes.raw","wb"))
            f:write(table.concat(rows)); f:close()
            f = assert(io.open(output .. "/vegetation-roi.json","w"))
            f:write(core.write_json({lo=lo,hi=hi})); f:close()
            core.log("action", "vegetation probe: saved native node readback")
            core.request_shutdown("vegetation probe complete", false, 0)
        end)
    end, {})
end)
