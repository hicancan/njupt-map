-- Optional exterior stair recipe. The original raster and building IDs remain intact.
local path, air = ...
local file = io.open(path .. "/entry_steps.json", "rb")
if not file then return function() end end
local h = assert(core.parse_json(file:read("*a")))
file:close()
assert(h.schema == 1, "unsupported entry steps")
local tiles, kinds = {}, {}
local function key(x, z) return x .. "," .. z end
local function add(x, z, job)
    local k = key(math.floor(x/16), math.floor(z/16))
    if not tiles[k] then tiles[k] = {} end
    table.insert(tiles[k], job)
end
for i,boxes in ipairs(h.boxes) do
    local name = "campus:exterior_step_support_" .. i
    core.register_node(name, {
        description = "Exterior tread", drawtype = "airlike", walkable = true,
        collision_box = {type = "fixed", fixed = boxes}, pointable = false,
        diggable = false, paramtype = "light", sunlight_propagates = true,
        groups = {not_in_creative_inventory = 1},
    })
    kinds[i] = core.get_content_id(name)
end
for _,p in ipairs(h.clearance) do add(p[1],p[2],{p[1],p[2],p[3],p[4],air}) end
for _,p in ipairs(h.solids) do add(p[1],p[3],{p[1],p[3],p[2],p[2],kinds[p[4]]}) end
for _,p in ipairs(h.models) do
    local name = "campus:" .. p[4]
    core.register_node(name, {
        description = "Exterior stair geometry", drawtype = "mesh", mesh = p[4] .. ".obj",
        tiles = {"campus_exterior_steps.png"}, walkable = false, pointable = false,
        diggable = false, paramtype = "light", sunlight_propagates = true,
        groups = {not_in_creative_inventory = 1},
    })
    add(p[1],p[3],{p[1],p[3],p[2],p[2],core.get_content_id(name)})
end
return function(lo, hi, area, data)
    for tz=math.floor(lo.z/16),math.floor(hi.z/16) do
        for tx=math.floor(lo.x/16),math.floor(hi.x/16) do
            for _,p in ipairs(tiles[key(tx,tz)] or {}) do
                local x,z = p[1],p[2]
                if lo.x<=x and x<=hi.x and lo.z<=z and z<=hi.z then
                    for y=math.max(lo.y,p[3]),math.min(hi.y,p[4]) do
                        local i=area:index(x,y,z)
                        data[i]=p[5]
                    end
                end
            end
        end
    end
end
