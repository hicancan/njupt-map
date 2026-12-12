-- Optional sidecar. Bulk and final collision share one node-box; paint is texture,
-- not a second gameplay node. Legacy packs do not need or load this sidecar.
return function(path, ground)
    local fd=io.open(path.."/finished.json","rb")
    if not fd then return function() return nil end end
    local h=assert(core.parse_json(fd:read("*a")));fd:close()
    assert(h.schema=="finished-grade-feasibility/1" and h.units_per_m==8)
    local ids, tops = {}, {}
    for key, v in pairs(h.nodes) do
        assert(v[2]>=1 and v[2]<=8)
        -- A cut tread can span several elevations within the same metre.
        local box=v[5] or {-.5,-.5,-.5,.5,v[2]/8-.5,.5}
        local id = not v[5] and v[2] == 8 and v[3] == v[4] and ground[v[1]] or nil
        local name="campus:"..key
        if not id then
        core.register_node(name,{
            description="Experimental dry finished surface",
            drawtype="nodebox", walkable=true, pointable=true, diggable=false,
            node_box={type="fixed",fixed=box}, collision_box={type="fixed",fixed=box},
            paramtype="light", tiles={v[4],v[3],v[3],v[3],v[3],v[3]},
            groups={not_in_creative_inventory=1}, is_ground_content=false,
            sounds=v[1]==0 and default.node_sound_dirt_defaults({
                footstep={name="default_grass_footstep",gain=.25},
            }) or default.node_sound_stone_defaults(),
        })
            id = core.get_content_id(name)
        end
        ids[key]={id,v[2],v[1]}
    end
    for _,row in ipairs(h.columns) do
        local line=tops[row[2]] or {}; tops[row[2]]=line
        local n=assert(ids[row[4]])
        line[row[1]]={row[3],n[1],row[3]-.5+n[2]/8,n[3]}
    end
    return function(x,z)
        local line=tops[z];if line then return line[x] end
    end
end
