-- Optional finished surface. Low slopes use one corner field: the rendered
-- triangles and the quarter-node collision boxes are two views of these heights.
-- Paint remains a texture on that surface, not another gameplay node.
local function ramp_support(c)
    local boxes, centre = {}, -.5
    for j=0,3 do
        local z = 2*j+1
        local first, prior = 0, nil
        for i=0,4 do
            local top
            if i<4 then
                local x = 2*i+1
                local n = z<=x and c[1]*8+x*(c[2]-c[1])+z*(c[3]-c[2])
                    or c[1]*8+x*(c[3]-c[4])+z*(c[4]-c[1])
                top = math.floor((n+4)/8)/32
                if (i==1 or i==2) and (j==1 or j==2) then centre=math.max(centre,top) end
            end
            if top~=prior then
                if prior and prior>-.5 then
                    table.insert(boxes,{first/4-.5,-.5,j/4-.5,i/4-.5,prior,(j+1)/4-.5})
                end
                first,prior=i,top
            end
        end
    end
    return boxes, centre
end

return function(path, ground)
    local fd=io.open(path.."/finished.json","rb")
    if not fd then return function() return nil end end
    local h=assert(core.parse_json(fd:read("*a")));fd:close()
    assert(h.schema=="finished-grade-feasibility/1" and h.units_per_m==8)
    local ids, tops = {}, {}
    for key, v in pairs(h.nodes) do
        assert(v[2]>=1 and v[2]<=8)
        local box={-.5,-.5,-.5,.5,v[2]/8-.5,.5}
        local mesh = v[5]
        local id = not mesh and v[2] == 8 and v[3] == v[4] and ground[v[1]] or nil
        local name="campus:"..key
        local boxes, centre = box, v[2]/8-.5
        if mesh then boxes, centre= ramp_support(v[6]) end
        if not id then
        core.register_node(name,{
            description="Dry finished surface",
            drawtype=mesh and "mesh" or "nodebox", walkable=true, pointable=true, diggable=false,
            mesh=mesh and mesh..".obj" or nil,
            node_box=not mesh and {type="fixed",fixed=box} or nil,
            collision_box={type="fixed",fixed=boxes}, selection_box={type="fixed",fixed=boxes},
            paramtype="light", tiles=mesh and {v[4]} or {v[4],v[3],v[3],v[3],v[3],v[3]},
            groups={not_in_creative_inventory=1}, is_ground_content=false,
            sounds=v[1]==0 and default.node_sound_dirt_defaults({
                footstep={name="default_grass_footstep",gain=.25},
            }) or default.node_sound_stone_defaults(),
        })
            id = core.get_content_id(name)
        end
        ids[key]={id,centre,v[1]}
    end
    for _,row in ipairs(h.columns) do
        local line=tops[row[2]] or {}; tops[row[2]]=line
        local n=assert(ids[row[4]])
        line[row[1]]={row[3],n[1],row[3]+n[2],n[3]}
    end
    return function(x,z)
        local line=tops[z];if line then return line[x] end
    end
end
