local path = core.get_modpath("curtain_probe")
local f = assert(io.open(path.."/plan.json","rb"))
local plan = assert(core.parse_json(f:read("*a"))); f:close()
local function v(p) return vector.new(p[1],p[2],p[3]) end
local lo,hi = v(plan.lo),v(plan.hi)
core.after(.1,function()
    core.emerge_area(lo,hi,function(_,_,remain)
        if remain ~= 0 then return end
        core.after(0,function()
            local out = assert(io.open(core.get_worldpath().."/curtain-physical.tsv","wb"))
            local names, veils, mesh, checked = {},0,0,0
            for z=lo.z,hi.z do for y=lo.y,hi.y do for x=lo.x,hi.x do
                local pos = vector.new(x,y,z)
                local n = core.get_node(pos)
                assert(n.name ~= "ignore")
                local def = assert(core.registered_nodes[n.name], n.name)
                local boxes = {}
                if def.walkable then
                    for _,b in ipairs(core.get_node_boxes("collision_box",pos,n)) do
                        boxes[#boxes+1] = table.concat(b,",")
                    end
                end
                table.sort(boxes)
                out:write(x,"\t",y,"\t",z,"\t",table.concat(boxes,";"),"\n")
                if n.name:find("^campus:library_wall_veil_") then veils=veils+1 end
                if n.name:find("^campus:campus_library_west_curtain_") then mesh=mesh+1 end
                names[n.name]=(names[n.name] or 0)+1; checked=checked+1
            end end end
            out:close()
            local r = assert(io.open(core.get_worldpath().."/curtain-probe.json","wb"))
            r:write(core.write_json({checked=checked,veils=veils,mesh=mesh,names=names})); r:close()
            core.log("action","CURTAIN_PROBE checked="..checked..", veils="..veils..", models="..mesh)
            core.request_shutdown("curtain probe complete",false,0)
        end)
    end)
end)
