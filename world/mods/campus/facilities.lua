-- Non-solid scenery is written only into air, never into a ground/indoor/water node.
return function(slurp)
    local h=core.parse_json(slurp("facilities.json"))
    assert(h.version==1 and h.tile_m==16,"unsupported campus facilities")
    local post={{-.08,-.5,-.08,.08,.5,.08}}
    local frames={
        post={"metal",post},frame={"frame",post},
        bar={"frame",{{-.5,.32,-.08,.5,.48,.08},{-.08,.32,-.5,.08,.48,.5}}},
        net={"metal",{{-.5,.23,-.045,.5,.36,.045},{-.045,.23,-.5,.045,.36,.5}}},
        light={"glow",{{-.08,-.5,-.08,.08,-.24,.08},{-.30,-.26,-.22,.30,-.08,.22}}},
        basket={"basket",{{-.45,-.25,-.08,.45,.35,.08},{-.24,-.34,.03,.24,-.22,.23}}},
    }
    for dir=0,1 do
        local a={{-.44,-.5,-.06,-.24,-.17,.06},{.24,-.5,-.06,.44,-.17,.06},
            {-.36,-.22,-.045,.33,-.13,.045},{-.2,-.17,-.045,-.12,.12,.045},
            {-.32,.05,-.085,-.09,.13,.085},{.23,-.18,-.04,.30,.23,.04},
            {.19,.16,-.16,.33,.24,.16}}
        if dir==1 then for _,b in ipairs(a) do b[1],b[3],b[4],b[6]=b[3],b[1],b[6],b[4] end end
        frames["cycle_"..dir]={"cycle",a}
    end
    local ids={}
    for i,n in ipairs(h.names) do
        local f=frames[n]
        if not f then
            local mask=assert(tonumber(assert(n:match("^ink_(%x%x%x%x)$")),16))
            local boxes={}
            for v=0,3 do
                local u=0
                while u<4 do
                    if math.floor(mask/(2^(4*v+u)))%2==0 then u=u+1 else
                        local start=u
                        repeat u=u+1 until u>=4 or math.floor(mask/(2^(4*v+u)))%2==0
                        boxes[#boxes+1]={start/4-.5,-.499,v/4-.5,u/4-.5,-.487,(v+1)/4-.5}
                    end
                end
            end
            f={"ink",boxes}
        end
        local name="campus:fac_"..n
        core.register_node(name,{description="Campus site detail",drawtype="nodebox",
            tiles={"campus_fac_"..f[1]..".png"},paramtype="light",sunlight_propagates=true,
            light_source=n=="light" and 10 or 0,walkable=false,pointable=false,diggable=false,
            groups={not_in_creative_inventory=1},node_box={type="fixed",fixed=f[2]}})
        ids[i]=core.get_content_id(name)
    end
    return function(minp,maxp,data,area,air)
        for z=math.floor(minp.z/16),math.floor(maxp.z/16) do
            for x=math.floor(minp.x/16),math.floor(maxp.x/16) do
                for _,p in ipairs(h.tiles[x..","..z] or {}) do
                    if p[1]>=minp.x and p[1]<=maxp.x and p[2]>=minp.y and p[2]<=maxp.y
                        and p[3]>=minp.z and p[3]<=maxp.z then
                        local k=area:index(p[1],p[2],p[3])
                        if data[k]==air then data[k]=ids[p[4]] end
                    end
                end
            end
        end
    end
end
