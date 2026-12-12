-- Upper library glass is rendered separately, existing full-cube collision remains.
local path, finishes, glass, slab, air = ...
local f = assert(io.open(path .. "/curtain.json", "rb"))
local data = assert(core.parse_json(f:read("*a"))); f:close()
assert(data.schema == 1)
local indexed, veil_ids = {}, {}
local function key(x,y,z) return x .. ":" .. y .. ":" .. z end
local function insert(pos, value, mask)
    local bx,by,bz = math.floor(pos[1]/16),math.floor(pos[2]/16),math.floor(pos[3]/16)
    local k = key(bx,by,bz)
    if not indexed[k] then indexed[k] = {} end
    table.insert(indexed[k],{pos,value,mask})
end
for _,id in ipairs({finishes.wall[data.owner],glass,slab}) do
    if not veil_ids[id] then
        local material_name = core.get_name_from_content_id(id)
        local def = assert(core.registered_nodes[material_name])
        assert(def.walkable ~= false and (not def.collision_box or def.collision_box.type == "regular"),
            "curtain may only substitute existing full cubes")
        local suffix = material_name:gsub("[^%w_]", "_")
        local name = "campus:library_wall_veil_" .. suffix
        core.register_node(name, {
            description = "Library solid behind shared glazing", drawtype = "airlike",
            walkable = true, collision_box = {type = "regular"},
            paramtype = def.paramtype, sunlight_propagates = def.sunlight_propagates,
            pointable = def.pointable, diggable = def.diggable, groups = def.groups, sounds = def.sounds,
            is_ground_content = false,
        })
        veil_ids[id] = core.get_content_id(name)
    end
end
for _,p in ipairs(data.veil) do insert(p,veil_ids,true) end
for _,p in ipairs(data.parts) do
    local name = "campus:" .. p.model
    core.register_node(name,{
        description = data.subject, drawtype = "mesh", mesh = p.model .. ".obj", tiles = p.tiles,
        walkable = false, pointable = false, diggable = false, paramtype = "light",
        sunlight_propagates = true, groups = {not_in_creative_inventory=1},
    })
    insert(p.pos,core.get_content_id(name),false)
end
return function(lo,hi,area,nodes)
    for z=math.floor(lo.z/16),math.floor(hi.z/16) do
        for y=math.floor(lo.y/16),math.floor(hi.y/16) do
            for x=math.floor(lo.x/16),math.floor(hi.x/16) do
                for _,p in ipairs(indexed[key(x,y,z)] or {}) do
                    local i,j,k = p[1][1],p[1][2],p[1][3]
                    if lo.x<=i and i<=hi.x and lo.y<=j and j<=hi.y and lo.z<=k and k<=hi.z then
                        local at = area:index(i,j,k)
                        if p[3] then
                            -- Existing air/door, foreign material, partitions and nodeboxes do not change.
                            nodes[at] = p[2][nodes[at]] or nodes[at]
                        elseif nodes[at] == air then
                            nodes[at] = p[2]
                        end
                    end
                end
            end
        end
    end
end
