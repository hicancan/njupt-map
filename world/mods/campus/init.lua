-- NJUPT Xianlin campus, one node per metre, generated from njupt-map's authored layers.
-- campus.json is the header, campus.bin the zstd column arrays written by src/world/columns.py.
local path = core.get_modpath("campus")
local function slurp(name)
	local f = assert(io.open(path .. "/" .. name, "rb")); local s = f:read("*a"); f:close(); return s
end
local H = core.parse_json(slurp("campus.json"))
assert(type(H) == "table" and H.format == "njupt-campus-columns" and H.version == 1, "unsupported campus column contract")
local function exact(values, expected)
	if type(values) ~= "table" or #values ~= #expected then return false end
	for i, v in ipairs(expected) do if values[i] ~= v then return false end end
	return true
end
local function integer(v) return type(v) == "number" and v == math.floor(v) end
assert(integer(H.w) and H.w > 0 and integer(H.h) and H.h > 0 and integer(H.x0) and integer(H.z0),
	"invalid campus grid")
assert(exact(H.arrays, {"ground:i16", "water:i16", "surf:u8", "building:u16", "base:i16", "top:i16", "colour:u8"}),
	"unexpected campus plane layout")
assert(exact(H.surfaces, {"grass", "green", "paving", "concrete", "asphalt", "path", "steps", "water"}),
	"unexpected campus surface codes")
assert(H.crs == "EPSG:32650" and type(H.building_ids) == "table" and H.building_ids[1] == ""
	and type(H.names) == "table" and H.names[1] == "" and #H.names == #H.building_ids
	and #H.building_ids <= 65536 and type(H.palette) == "table" and #H.palette <= 256,
	"invalid campus lookup tables")
local B = assert(core.decompress(slurp("campus.bin"), "zstd"), "cannot decompress campus columns")
local W, D, X0, Z0 = H.w, H.h, H.x0, H.z0
local N = W * D
assert(#B == N * 12, "unexpected campus column payload length")
local byte = string.byte

local OFF = { ground = 0, water = 2 * N, surf = 4 * N, bld = 5 * N, base = 7 * N, top = 9 * N, col = 11 * N }
local function u8(off, i) return byte(B, off + i + 1) end
local function u16(off, i) local a, b = byte(B, off + 2 * i + 1, off + 2 * i + 2); return a + 256 * b end
local function i16(off, i) local v = u16(off, i); return v >= 32768 and v - 65536 or v end
local function cell(x, z)
	local i, j = x - X0, z - Z0
	if i < 0 or j < 0 or i >= W or j >= D then return nil end
	return j * W + i
end

-- nodes: original flat textures derived from the twin material colours
local function reg(name, desc, extra)
	local def = { description = desc, tiles = { "campus_" .. name .. ".png" }, groups = { cracky = 3 },
		is_ground_content = false, sounds = default.node_sound_stone_defaults() }
	for k, v in pairs(extra or {}) do def[k] = v end
	core.register_node("campus:" .. name, def)
end
-- Preserve visually identical turf while retaining the authored green semantic in the map.
local turf = assert(core.registered_nodes["default:dirt_with_grass"])
core.register_node("campus:green", { description = "校园绿地", tiles = turf.tiles, groups = turf.groups,
	drop = turf.drop, sounds = turf.sounds, is_ground_content = false })
reg("paving", "铺地"); reg("concrete", "水泥地"); reg("asphalt", "沥青路"); reg("path", "步道")
reg("steps", "台阶石"); reg("slab", "楼板")
reg("glass", "窗玻璃", { drawtype = "glasslike", paramtype = "light", sunlight_propagates = true,
	use_texture_alpha = "clip", sounds = default.node_sound_glass_defaults() })
for i = 0, #H.palette - 1 do reg("wall_" .. i, "外墙") end

local C = {
	air = core.get_content_id("air"), stone = core.get_content_id("default:stone"),
	dirt = core.get_content_id("default:dirt"), grass = core.get_content_id("default:dirt_with_grass"),
	water = core.get_content_id("default:water_source"), glass = core.get_content_id("campus:glass"),
	slab = core.get_content_id("campus:slab"),
}
local SURF = {}
for k, n in ipairs(H.surfaces) do
	SURF[k - 1] = ({ grass = C.grass, green = core.get_content_id("campus:green"), water = C.dirt })[n] or core.get_content_id("campus:" .. n)
end
local WALL = {}
for i = 0, #H.palette - 1 do WALL[i] = core.get_content_id("campus:wall_" .. i) end

local DOOR = {}
for _, d in ipairs(H.doors) do
	for dx = -1, 1 do for dz = -1, 1 do DOOR[(d[1] + dx) .. "," .. (d[2] + dz)] = true end end
end

local STOREY = 4
local TREE = core.get_modpath("default") .. "/schematics/apple_tree.mts"
local trees = {}

-- beyond the raster the ground continues at the nearest edge cell's height, as plain grass
local function column(x, z)
	local i = cell(x, z)
	if not i then
		local e = (math.min(math.max(z - Z0, 0), D - 1)) * W + math.min(math.max(x - X0, 0), W - 1)
		return i16(OFF.ground, e), nil, 0, 0, 0, 0, 0
	end
	return i16(OFF.ground, i), i16(OFF.water, i), u8(OFF.surf, i), u16(OFF.bld, i), i16(OFF.base, i), i16(OFF.top, i), u8(OFF.col, i)
end

-- is (x,y,z) on the outside of building k? true when a horizontal neighbour is not k at height y
local function edge(k, x, y, z)
	for _, d in ipairs({ { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } }) do
		local i = cell(x + d[1], z + d[2])
		if not i or u16(OFF.bld, i) ~= k or i16(OFF.top, i) <= y or i16(OFF.base, i) > y then return true end
	end
	return false
end

core.register_on_generated(function(minp, maxp, seed)
	local vm, emin, emax = core.get_mapgen_object("voxelmanip")
	local area = VoxelArea:new({ MinEdge = emin, MaxEdge = emax })
	local data = vm:get_data()
	for z = minp.z, maxp.z do
		for x = minp.x, maxp.x do
			local g, wl, s, k, base, top, col = column(x, z)
			local floor = g + 1
			for y = minp.y, maxp.y do
				local id = C.air
				if y < g - 3 then id = C.stone
				elseif y < g then id = C.dirt
				elseif y == g then id = SURF[s] or C.grass
				elseif wl and wl > -32768 and y <= wl then id = C.water
				elseif k > 0 and y >= base and y < top then
					local h = y - floor
					if y == top - 1 or (y >= floor and h % STOREY == 0) then id = C.slab
					elseif edge(k, x, y, z) then
						if h >= 0 and h < 3 and DOOR[x .. "," .. z] then id = C.air
						elseif h % STOREY >= 1 and h % STOREY <= 2 and (x + z) % 3 ~= 0 then id = C.glass
						else id = WALL[col] end
					end
				end
				data[area:index(x, y, z)] = id
			end
			-- sparse trees on authored greens, deterministic per column
			if s == 1 and k == 0 and g >= minp.y and g < maxp.y - 8 and PcgRandom(x * 65536 + z):next(0, 89) == 0 then
				trees[#trees + 1] = vector.new(x - 2, g + 1, z - 2)
			end
		end
	end
	vm:set_data(data)
	for _, p in ipairs(trees) do core.place_schematic_on_vmanip(vm, p, TREE, "random", nil, false) end
	trees = {}
	vm:set_lighting({ day = 0, night = 0 })
	vm:calc_lighting()
	vm:write_to_map()
end)

-- arrive at the south gate
local function spawn_pos()
	local x, z = math.floor(H.spawn[1]), math.floor(H.spawn[2])
	return vector.new(x, column(x, z) + 2, z)
end
core.register_on_newplayer(function(p) p:set_pos(spawn_pos()); p:set_look_horizontal(0) end)
core.register_on_respawnplayer(function(p) p:set_pos(spawn_pos()); return true end)

-- where am I: the building you stand in, else the nearest named place within 40 m
local NAMES = H.names
local hud = {}
local function where(pos)
	local x, z = math.floor(pos.x + 0.5), math.floor(pos.z + 0.5)
	local i = cell(x, z)
	if i then
		local k = u16(OFF.bld, i)
		if k > 0 then return NAMES[k + 1] end
	end
	local best, bd = nil, 40 * 40
	for _, p in ipairs(H.places) do
		local d = (p[1] - pos.x) ^ 2 + (p[2] - pos.z) ^ 2
		if d < bd then best, bd = p[3], d end
	end
	return best and ("近 " .. best) or "南京邮电大学 仙林校区"
end
local acc = 0
core.register_globalstep(function(dt)
	acc = acc + dt
	if acc < 0.5 then return end
	acc = 0
	for _, p in ipairs(core.get_connected_players()) do
		local n, text = p:get_player_name(), where(p:get_pos())
		if not hud[n] then
			hud[n] = { id = p:hud_add({ type = "text", position = { x = 0.5, y = 0.04 }, text = text,
				number = 0xFFFFFF, size = { x = 2, y = 2 }, style = 1, alignment = { x = 0, y = 1 } }), text = text }
		elseif hud[n].text ~= text then
			p:hud_change(hud[n].id, "text", text); hud[n].text = text
		end
	end
end)
core.register_on_leaveplayer(function(p) hud[p:get_player_name()] = nil end)
