-- Bearing pier feet are the only occupied submerged cells. No invisible
-- colliders: the deck, open balustrades and pale posts use their drawn boxes.
return function(path, material, air, water)
    local f = assert(io.open(path.."/bridge.json","rb"))
    local plan = assert(core.parse_json(f:read("*a"))); f:close()
    assert(plan.version == 1)
    local m, h = plan.materials, plan.rail_h
    local function tile(key)
        return core.registered_nodes[core.get_name_from_content_id(material(key))].tiles[1]
    end
    local deck, road, rail = tile(m.deck), tile(m.road), tile(m.rail)
    local pier = material(m.pier)
    local ids, spans = {}, {}
    local function node(key, boxes, tiles)
        local name = "campus:bridge_"..key
        if not ids[name] then
            local shape = {type="fixed",fixed=boxes}
            core.register_node(name, {
                description="Lake crossing", tiles=tiles,
                drawtype="nodebox", node_box=shape, collision_box=shape, selection_box=shape,
                paramtype="light", walkable=true, diggable=false, is_ground_content=false,
                groups={not_in_creative_inventory=1}, sounds=default.node_sound_stone_defaults(),
            })
            ids[name] = core.get_content_id(name)
        end
        return ids[name]
    end
    local function fence(t, edges, post)
        local low = t/8-1.5
        local boxes = {}
        for side=0,3 do
            if math.floor(edges/2^side)%2 == 1 then
                local origin = side < 2 and .5 or -.5
                local function bar(width, half, y0, y1)
                    local a,b = origin-width, origin+width
                    if side%2 == 0 then
                        boxes[#boxes+1]={a, low+y0, -half, b, low+y1, half}
                    else
                        boxes[#boxes+1]={-half, low+y0, a, half, low+y1, b}
                    end
                end
                bar(.085,.5,0,.13)
                bar(.044,.5,.37,.45)
                bar(.044,.5,.67,.75)
                bar(.065,.5,h-.14,h)
                if post == 1 then
                    bar(.12,.12,0,h)
                    bar(.145,.145,h-.035,h+.035)
                else
                    bar(.043,.04,.13,h-.14)
                end
            end
        end
        return node("rail_"..t.."_"..edges.."_"..post,boxes,{post == 1 and deck or rail})
    end
    local y = plan.datum+1
    local function put(x, level, z, id)
        local list = spans[z] or {}; spans[z]=list
        list[#list+1]={x,level,id}
    end
    for _, r in ipairs(plan.columns) do
        local x,z,t,d,asphalt,edges,post,bed = unpack(r)
        local face = asphalt == 1 and road or deck
        local top = t/8-.5
        local id = node("slab_"..t.."_"..d.."_"..asphalt,
            {{-.5,top-d/8,-.5,.5,top,.5}}, {face,deck,deck,deck,deck,deck})
        put(x,y,z,id)
        if edges ~= 0 then put(x,y+1,z,fence(t,edges,post)) end
        if bed ~= 0 then
            for level=bed+1,y-1 do put(x,level,z,pier) end
        end
    end
    return function(data, area, minp, maxp)
        for z=minp.z,maxp.z do
            local line=spans[z]
            if line then
                for _, entry in ipairs(line) do
                    local x,level,id=entry[1],entry[2],entry[3]
                    if x>=minp.x and x<=maxp.x and level>=minp.y and level<=maxp.y then
                        local i=area:index(x,level,z)
                        assert(data[i]==air or (id==pier and data[i]==water), "obstructed bridge node")
                        data[i]=id
                    end
                end
            end
        end
    end
end
