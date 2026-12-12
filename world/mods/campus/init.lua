-- NJUPT Xianlin campus, one node per metre, generated from njupt-map's authored layers.
-- campus.json is the header, campus.bin the zstd column arrays written by src/world/columns.py.
local path = core.get_modpath("campus")
dofile(path .. "/sky.lua")
local place_landmarks, entry_reveals = dofile(path .. "/landmarks.lua")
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

-- Bind appearance to stable building IDs without changing column geometry.
local finishes = dofile(path .. "/materials.lua")(path, H)
local C = {
    air = core.get_content_id("air"), stone = core.get_content_id("default:stone"),
    dirt = core.get_content_id("default:dirt"), grass = finishes.grass,
    water = finishes.water, glass = finishes.glass, slab = finishes.slab,
}
local curtain = assert(loadfile(path .. "/curtain.lua"))(path, finishes, C.glass, C.slab, C.air)
local bridge = dofile(path .. "/bridge.lua")(path, finishes.material, C.air, C.water)
local SURF = finishes.ground
local finished = dofile(path .. "/finished.lua")(path, SURF)
local facade = dofile(path .. "/facades.lua")(path, finishes.material)

local interiors, interior_base = dofile(path .. "/interiors.lua")(path, C.slab, H)

local DOOR = {}
for _, d in ipairs(H.doors) do
	for dx = -1, 1 do for dz = -1, 1 do DOOR[(d[1] + dx) .. "," .. (d[2] + dz)] = true end end
end

local STOREY = 4

-- beyond the raster the ground continues at the nearest edge cell's height, as plain grass
local function column(x, z)
	local i = cell(x, z)
	if not i then
		local e = (math.min(math.max(z - Z0, 0), D - 1)) * W + math.min(math.max(x - X0, 0), W - 1)
		return i16(OFF.ground, e), nil, 0, 0, 0, 0
	end
	return i16(OFF.ground, i), i16(OFF.water, i), u8(OFF.surf, i), u16(OFF.bld, i), interior_base[i] or i16(OFF.base, i), i16(OFF.top, i)
end

-- is (x,y,z) on the outside of building k? true when a horizontal neighbour is not k at height y
local CARDINAL = { { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } }
local function edge(k, x, y, z)
	for n, d in ipairs(CARDINAL) do
		local i = cell(x + d[1], z + d[2])
		if not i or u16(OFF.bld, i) ~= k or i16(OFF.top, i) <= y or (interior_base[i] or i16(OFF.base, i)) > y then return n <= 2 and "z" or "x" end
	end
	return false
end

local draw_trees = dofile(path .. "/vegetation.lua")(path, column)

core.register_on_generated(function(minp, maxp, seed)
	local vm, emin, emax = core.get_mapgen_object("voxelmanip")
	local area = VoxelArea:new({ MinEdge = emin, MaxEdge = emax })
	local data = vm:get_data()
	local ystride = area.ystride
	for z = minp.z, maxp.z do
		for x = minp.x, maxp.x do
			local g, wl, s, k, base, top = column(x, z)
			local f = finished(x,z)
			local profile = facade(k, x, z)
			if f then g = f[1] end
			local floor = g + 1
			-- The integer voxel column intersects a single X/Z; only its Y index advances.
			local index = area:index(x, minp.y, z)
			for y = minp.y, maxp.y do
				local id = C.air
				if y < g - 3 then id = C.stone
				elseif y < g then id = C.dirt
				elseif y == g then id = f and f[2] or SURF[s] or C.grass
				elseif wl and wl > -32768 and y <= wl then id = C.water
				elseif k > 0 and y >= base and y < top then
					local h = y - floor
					if y == top - 1 then id = finishes.roof[k]
					else
						local has_slab = y >= floor and h % STOREY == 0
						local outside
						if profile or not has_slab then outside = edge(k, x, y, z) end
						local key = outside and h >= 0 and h <= 3 and (x .. "," .. z)
						local portal = key and DOOR[key] and entry_reveals[key]
						local raised = portal and portal.owner == k
						local is_door = key and DOOR[key] and (h < 3 or raised)
						local veneer
						if profile and outside and not is_door then
							veneer = profile(h, top - y, outside, x, z, finishes.wall[k])
						end
						if veneer then id = veneer
						elseif has_slab then id = C.slab
						elseif is_door then id = (raised and h == 1 and portal.sill) or C.air
						elseif outside then
							if h % STOREY >= 1 and h % STOREY <= 2 and (x + z) % 3 ~= 0 then id = C.glass
							else id = finishes.wall[k] end
						end
					end
				end
				data[index] = id
				index = index + ystride
			end
		end
	end
	interiors(minp,maxp,area,data)
	place_landmarks(data, area, minp, maxp, C.air)
	bridge(data, area, minp, maxp)
	draw_trees(data, area, minp, maxp)
	curtain(minp,maxp,area,data)
	vm:set_data(data)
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
