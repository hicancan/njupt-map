-- Sparse storey overlay in world coordinates. Cells outside an authored
-- plate, including overhangs, are left entirely to the exterior generator.
return function(path, slab, grid)
    local function read(name)
        local f = assert(io.open(path .. "/" .. name, "rb"))
        local bytes = assert(f:read("*a")); f:close(); return bytes
    end
    local H = assert(core.parse_json(read("interiors.json")))
    local B = core.decompress(read("interiors.bin"), "zstd")
    assert(H.version == 1 and #B == H.bytes, "unsupported interior raster")
    local function register(name, desc, texture, extra)
        local spec = {
            description = desc, tiles = {"campus_mat_" .. texture .. ".png"},
            groups = {cracky = 2}, is_ground_content = false,
            sounds = default.node_sound_stone_defaults(),
        }
        for k,v in pairs(extra or {}) do spec[k] = v end
        core.register_node("campus:" .. name, spec)
        return core.get_content_id("campus:" .. name)
    end
    local function nodebox(box)
        return {drawtype="nodebox", node_box={type="fixed", fixed=box},
                paramtype="light", sunlight_propagates=true}
    end
    local wall = register("partition", "内隔墙", "tile_white")
    local room = register("room_floor", "室内地面", "tile_warm_grey")
    local corridor = register("corridor_floor", "走廊地面", "paving_grey")
    local utility = register("service_floor", "服务核心地面", "concrete_light")
    local doors, steps = {}, {}
    for n,axis in ipairs({"x","z"}) do
        -- The leaf fits in its cell when open. Its upper half uses the SAME
        -- state as the lower node, including after a server save/restart.
        local function box(a,b,c,d)
            if axis=="x" then return {a,-.5,b,c,.5,d} end
            return {b,-.5,a,d,.5,c}
        end
        for _,state in ipairs({"open","shut"}) do
            for _,part in ipairs({"low","high"}) do
                local name = "room_door_"..axis.."_"..state.."_"..part
                local other = "campus:room_door_"..axis.."_"..(state=="open" and "shut" or "open").."_"
                local def = nodebox(state=="open" and box(-.5,.41,.5,.5) or box(-.05,-.5,.05,.5))
                def.on_rightclick = function(pos, node, player)
                    local base = {x=pos.x, y=pos.y-(part=="high" and 1 or 0), z=pos.z}
                    local head = {x=base.x,y=base.y+1,z=base.z}
                    local stem = "campus:room_door_"..axis.."_"..state.."_"
                    if not player or core.is_protected(base,player:get_player_name()) or
                        core.is_protected(head,player:get_player_name()) then return end
                    if core.get_node(base).name==stem.."low" and core.get_node(head).name==stem.."high" then
                        core.swap_node(base,{name=other.."low"})
                        core.swap_node(head,{name=other.."high"})
                    end
                end
                local id = register(name,"房门", "paint_navy",def)
                if state=="open" then
                    doors[n] = doors[n] or {}
                    doors[n][part=="low" and 1 or 2] = id
                end
            end
        end
    end
    for _,d in ipairs({{1,0},{0,1},{-1,0},{0,-1}}) do
        local dx,dz=d[1],d[2]
        local upper = {dx==1 and 0 or -.5,0,dz==1 and 0 or -.5,
                       dx==-1 and 0 or .5,.5,dz==-1 and 0 or .5}
        steps[dx..","..dz] = register("half_flight_"..
              (dx==1 and "east" or dx==-1 and "west" or dz==1 and "north" or "south"),
              "双级踏步","granite_grey",nodebox({{-.5,-.5,-.5,.5,0,.5},upper}))
    end
    local air = core.get_content_id("air")
    -- Sparse [z,xmin,xmax,base] runs; seven legacy column planes stay bit-identical.
    local bases = {}
    for _,run in ipairs(H.bases) do
        local row = (run[1]-grid.z0)*grid.w-grid.x0
        for x=run[2],run[3] do bases[row+x]=run[4] end
    end
    local function apply(minp,maxp,area,data)
        for _,l in ipairs(H.levels) do
            local y0,y1 = math.max(minp.y,l.y),math.min(maxp.y,l.y+l.height-1)
            if y0<=y1 and minp.x<l.x+l.w and maxp.x>=l.x and minp.z<l.z+l.h and maxp.z>=l.z then
                for z=math.max(minp.z,l.z),math.min(maxp.z,l.z+l.h-1) do
                    local row = l.offset + (z-l.z)*l.w - l.x + 1
                    for x=math.max(minp.x,l.x),math.min(maxp.x,l.x+l.w-1) do
                        local kind = B:byte(row+x)
                        local last = y1
                        if kind>=128 then kind=kind-128;last=math.min(last,l.y+l.height-2) end
                        if kind>0 then
                            for y=y0,last do
                                local dy=y-l.y
                                local id = air
                                if dy==0 then
                                    id = kind==2 and room or kind==1 and corridor or kind>=6 and utility or slab
                                elseif kind==3 then id = wall
                                elseif (kind==4 or kind==5) and dy<=2 then id=doors[kind-3][dy] end
                                data[area:index(x,y,z)] = id
                            end
                        end
                    end
                end
            end
        end
        for _,f in ipairs(H.flights) do
            if minp.y<=f.y+f.rise+2 and maxp.y>f.y then
                for s=0,f.rise-1 do
                    local x,z,y=f.x+s*f.dx,f.z+s*f.dz,f.y+s+1
                    if x>=minp.x and x<=maxp.x and z>=minp.z and z<=maxp.z then
                        if y>=minp.y and y<=maxp.y then data[area:index(x,y,z)]=steps[f.dx..","..f.dz] end
                        for cut=math.max(y+1,minp.y),math.min(y+2,maxp.y) do data[area:index(x,cut,z)]=air end
                    end
                end
            end
        end
    end
    return apply, bases
end
