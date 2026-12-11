-- Read actual mapnodes, appearance/collision boxes, and exercise native local
-- terrain sweeps with a test-only non-player physical object.
local world=core.get_worldpath()
local f=assert(io.open(world.."/request.json","rb"))
local input=assert(core.parse_json(f:read("*a")));f:close()
local rows, runs={},{}
local runi=0
local function done()
    local o=assert(io.open(world.."/grade-readback.json","wb"))
    o:write(core.write_json({nodes=rows,sweeps=runs,engine=core.get_version().string}));o:close()
    core.request_shutdown("Readback finished",false,0)
end
core.register_entity("grade_probe:sweep",{
    initial_properties={physical=true,collide_with_objects=false,pointable=false,static_save=false,
        collisionbox={-.27,0,-.27,.27,1.65,.27}, stepheight=.4, visual="cube", textures={"blank.png"}},
})
local function sweep()
    runi=runi+1
    local cfg=input.runs[runi]
    if not cfg then done(); return end
    local a,b=vector.new(cfg.a[1],cfg.a[2],cfg.a[3]),vector.new(cfg.b[1],cfg.b[2],cfg.b[3])
    a.y=campus_world.finished_top(math.floor(a.x+.5),math.floor(a.z+.5))+.04
    local direction=vector.normalize({x=b.x-a.x,y=0,z=b.z-a.z})
    local distance=vector.distance(vector.new(a.x,0,a.z),vector.new(b.x,0,b.z))
    local loaded={}
    for i=-1,2 do for j=-1,2 do
        local fpos=vector.new(math.floor(math.min(a.x,b.x)/16)*16+i*16,
            math.floor((a.y+1)/16)*16,math.floor(math.min(a.z,b.z)/16)*16+j*16)
        if core.forceload_block(fpos,true) then table.insert(loaded,fpos) end
    end end
    local obj=assert(core.add_entity(a,"grade_probe:sweep"))
    obj:set_acceleration(vector.new(0,-9.8,0))
    local elapsed=0
    local max_tick_rise=0
    local min_y,max_y,last_y=math.huge,-math.huge,a.y
    local function update()
        local p=obj:get_pos()
        assert(p, "probe entity unloaded during terrain contact test")
        local along=(p.x-a.x)*direction.x+(p.z-a.z)*direction.z
        elapsed=elapsed+.05
        max_tick_rise=math.max(max_tick_rise,p.y-last_y)
        last_y=p.y
        min_y,max_y=math.min(min_y,p.y),math.max(max_y,p.y)
        if elapsed>distance/2+6 or along>=distance-.35 or p.y<a.y-3 then
            table.insert(runs,{label=cfg.label,arrived=along>=distance-.35,requested_m=distance,
                travelled_m=along,ymin=min_y,ymax=max_y,elapsed_s=elapsed,max_tick_rise=max_tick_rise})
            obj:remove();for _,p in ipairs(loaded) do core.forceload_free_block(p,true) end
            core.after(.2,sweep); return
        end
        local velocity=obj:get_velocity()
        obj:set_velocity(vector.new(direction.x*2,velocity.y,direction.z*2))
        core.after(.05,update)
    end
    core.after(.3,update)
end
local function boxes(typ, p)
    return core.get_node_boxes(typ,p)
end
local i=0
local function inspect()
    i=i+1
    local c=input.chunks[i];if not c then core.after(.3,sweep);return end
    local a=vector.new(c.xmin,c.ymin,c.zmin)
    local b=vector.new(c.xmax,c.ymax,c.zmax)
    core.emerge_area(a,b,function(_,status,n)
        assert(status~=core.EMERGE_CANCELLED and status~=core.EMERGE_ERRORED)
        if n>0 then return end
        for _,land in ipairs(c.samples) do
            local l={}
            for y=land[3]-2,land[3]+2 do
                local p=vector.new(land[1],y,land[2])
                local node=core.get_node(p);assert(node.name~="ignore")
                local spec=core.registered_nodes[node.name]
                local entry={node=node.name,y=y,walkable=spec.walkable,
                    texture=type(spec.tiles and spec.tiles[1])=="string" and spec.tiles[1] or "",
                    collision=boxes("collision_box",p),render=boxes("node_box",p)}
                table.insert(l,entry)
            end
            table.insert(rows,{x=land[1],z=land[2],category=land[4],query=campus_world.finished_top(land[1],land[2]),stack=l})
        end
        core.after(0,inspect)
    end)
end
core.after(0,inspect)
