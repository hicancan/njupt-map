-- Generated mesh attachments are deterministic and never edit a runtime map after emergence.
local path = core.get_modpath("campus") .. "/landmarks.json"
local f = assert(io.open(path, "rb"))
local h = assert(core.parse_json(f:read("*a")))
f:close()
assert(h.schema == 1)
local solids, blocks, shaped = {}, {}, {}
local function key(x,y,z) return x .. ":" .. y .. ":" .. z end
local function insert(p, id, covers)
	local k = key(math.floor(p[1]/16), math.floor(p[2]/16), math.floor(p[3]/16))
	if not blocks[k] then blocks[k] = {} end
	table.insert(blocks[k], {p[1], p[2], p[3], id, covers})
end
core.register_node("campus:landmark_collision", {
	description = "Campus gateway solid", drawtype = "airlike", walkable = true,
	pointable = false, diggable = false, paramtype = "light", sunlight_propagates = true,
	groups = {not_in_creative_inventory=1},
})
for _, p in ipairs(h.solid) do solids[key(p[1], p[2], p[3])] = p end
for i, q in ipairs(h.shaped or {}) do
	local p = q[1]
	local where = key(p[1], p[2], p[3])
	assert(shaped[where] == nil and solids[where] == nil)
	shaped[where] = {i, p, {type = "fixed", fixed = q[2]}}
end
for _, s in ipairs(h.subjects) do
	for _, part in ipairs(s.parts) do
		local p = part.pos
		local where = key(p[1], p[2], p[3])
		local name = "campus:" .. part.model
		assert(part.blend == nil or part.blend == true)
		assert(part.light == nil or (type(part.light) == "number" and part.light % 1 == 0
			and part.light >= 1 and part.light <= 14 and not part.blend))
		core.register_node(name, {
			description = s.subject, drawtype = "mesh", mesh = part.model .. ".obj",
            tiles = part.tiles or {s.texture or "campus_landmark_palette.png"}, walkable = solids[where] ~= nil or shaped[where] ~= nil,
            collision_box = shaped[where] and shaped[where][3] or nil,
			use_texture_alpha = part.blend and "blend" or nil,
			light_source = part.light,
			pointable = false, diggable = false, paramtype = "light", sunlight_propagates = true,
			groups = {not_in_creative_inventory=1},
		})
		solids[where] = nil
        shaped[where] = nil
		insert(p, core.get_content_id(name))
	end
end
local collision = core.get_content_id("campus:landmark_collision")
for _, p in pairs(solids) do insert(p, collision) end
-- No new collider when a covered old support is air (e.g. an existing opening).
-- The compiler limits these substitutions to the same authored shaft volumes.
for _, p in ipairs(h.covered or {}) do insert(p, collision, true) end
for _, q in pairs(shaped) do
    local name = "campus:landmark_shape_" .. q[1]
    core.register_node(name, {
        description = "Campus landmark solid", drawtype = "airlike", walkable = true,
        collision_box = q[3], pointable = false, diggable = false, paramtype = "light",
        sunlight_propagates = true, groups = {not_in_creative_inventory=1},
    })
    insert(q[2], core.get_content_id(name))
end
return function(data, area, lo, hi, air)
	for bz = math.floor(lo.z/16), math.floor(hi.z/16) do
		for by = math.floor(lo.y/16), math.floor(hi.y/16) do
			for bx = math.floor(lo.x/16), math.floor(hi.x/16) do
				local list = blocks[key(bx,by,bz)]
				if list then
					for _, item in ipairs(list) do
						local x,y,z = item[1],item[2],item[3]
						if x >= lo.x and x <= hi.x and y >= lo.y and y <= hi.y and z >= lo.z and z <= hi.z then
							local i = area:index(x,y,z)
							local empty = data[i] == air
							if (empty and not item[5]) or (not empty and item[5]) then data[i] = item[4] end
						end
					end
				end
			end
		end
	end
end
