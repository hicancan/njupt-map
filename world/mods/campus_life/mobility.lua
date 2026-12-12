-- Temporary, non-interactive scene dressing. No metadata, maps, persistence, HUD, or network traffic outside the local game.
return function(ctx)
    local C=core
    local mx,mn,floor,sqrt=math.max,math.min,math.floor,math.sqrt
    local props={physical=false,collide_with_objects=false,pointable=false,static_save=false,visual='mesh',
        collisionbox={-.18,0,-.13,.18,1.71,.13},selectionbox={0,0,0,0,0,0},makes_footstep_sound=false,
        shaded=true,backface_culling=true,mesh='campus_life_walker.glb',textures={'campus_life_coat_0.png'}}
    for _,kind in ipairs({'walker','cycle'}) do
        local p={};for k,v in pairs(props) do p[k]=v end;p.mesh='campus_life_'..kind..'.glb'
        C.register_entity('campus_life:'..kind,{initial_properties=p,on_punch=function() return true end})
    end
    local lanes={}
    for i,t in ipairs(ctx.tracks) do
        t.allowed={};for _,name in ipairs(t.nodes) do t.allowed[name]=true end
        local l={spec=t,length=0,n=i,seg={},turns=0,cool=0}
        for j=2,#t.xz do local a,b=t.xz[j-1],t.xz[j];local dx,dz=b[1]-a[1],b[2]-a[2];local d=sqrt(dx*dx+dz*dz)
            assert(d>0);l.seg[#l.seg+1]={a=a,dx=dx/d,dz=dz/d,stop=l.length+d,start=l.length};l.length=l.length+d
        end
        lanes[#lanes+1]=l
        if t.building then -- One additional independently phased walker only in the strongest local band.
            lanes[#lanes+1]={spec=t,length=l.length,n=i+9,seg=l.seg,turns=0,cool=0,tier=3}
        end
    end
    local function sample(l,s)
        for _,g in ipairs(l.seg) do if s<=g.stop+.001 then local u=s-g.start;return g.a[1]+u*g.dx,g.a[2]+u*g.dz,g.dx,g.dz end end
    end
    local function ground(l,s)
        local x,z,dx,dz=sample(l,s);local t=l.spec;local bike=t.kind=='cycle';local top,low=-math.huge,math.huge
        local cache={}
        local function foot(px,pz)
            local ix,iz=floor(px+.5),floor(pz+.5);local k=ix..':'..iz
            local q=cache[k]
            if q then return q end
            for y=t.search_y[2]+1,t.search_y[1]-1,-1 do
                local pos={x=ix,y=y,z=iz};local n=C.get_node_or_nil(pos);if not n or n.name=='ignore' then return end
                if n.name~='air' then
                    if not t.allowed[n.name] then return end
                    local boxes=C.get_node_boxes('collision_box',pos,n);local h
                    for _,b in ipairs(boxes) do
                        if px-ix>=b[1]-.0001 and px-ix<=b[4]+.0001 and pz-iz>=b[3]-.0001 and pz-iz<=b[6]+.0001 then h=mx(h or -math.huge,y+b[5]) end
                    end
                    if not h then return end
                    for cy=mx(y+1,floor(h+.51)),floor(h+1.8+.5) do
                        local head=C.get_node_or_nil({x=ix,y=cy,z=iz});if not head or head.name~='air' then return end
                    end
                    -- Current pinned terrain consists of full-width, single-height footing; cache only those exact shapes.
                    if #boxes==1 and boxes[1][1]<=-.5 and boxes[1][3]<=-.5 and boxes[1][4]>=.5 and boxes[1][6]>=.5 then cache[k]=h end
                    return h
                end
            end
        end
        for _,a in ipairs(bike and {-.87,0,.87} or {0}) do
            for _,b in ipairs(bike and {-.36,.36} or {-.28,.28}) do
                local h=foot(x+dx*a-dz*b,z+dz*a+dx*b);if not h then return end;top,low=mx(top,h),mn(low,h)
            end
        end
        if top-low>.126 then return end
        return {x=x,y=top+.006,z=z},dx,dz
    end
    local function advance(l,delta)
        local s=l.s;local sign=delta>=0 and 1 or -1;local last=l.pos;local p,dx,dz
        -- Never bridge an unchecked corner, blocked/replaced pavement or an unloaded mapblock in a long tick.
        for i=1,mx(1,math.ceil(math.abs(delta)/.22)) do
            local u=mn(math.abs(delta),.22*i)*sign
            p,dx,dz=ground(l,s+u);if not p or math.abs(p.y-last.y)>.126 then return end;last=p
        end
        return p,dx,dz
    end
    local function distance2(p,q)return (p.x-q.x)^2+(p.y-q.y)^2+(p.z-q.z)^2 end
    local function nearest(p,list)local d=math.huge;for _,q in ipairs(list) do d=mn(d,distance2(p,q.p)) end;return d end
    local function watching(p,people)
        for _,q in ipairs(people) do
            local dx,dy,dz=p.x-q.p.x,p.y+1-q.p.y-1.5,p.z-q.p.z;local d=sqrt(dx*dx+dy*dy+dz*dz)
            if d<4 or d<40 and (q.dir.x*dx+q.dir.y*dy+q.dir.z*dz)/d>.18 then return true end
        end
        return false
    end
    local clock,period,last_scan,arrival,overrun=0,0,-4,0,0
    local function clear(l,delay)if l.obj then l.obj:remove() end;l.obj=nil;l.cool=clock+(delay or 1.4);l.pos=nil end
    local function animation(l,moving)
        if moving~=l.moving then l.moving=moving
            local rest=not moving and l.spec.kind=='cycle' and 2 or 0
            l.obj:set_animation({x=rest,y=moving and 1 or rest},moving and (l.spec.kind=='cycle' and 1.25 or l.spec.speed*.87)*(1+l.n*.019) or 0,.18,true)
        end
    end
    local function create(l,people,slot)
        l.turns=l.turns+1;local t=l.spec;local phase=l.turns==1 and t.phase or ((t.phase+.381*l.turns)%1)
        if l.tier then phase=(phase+.46)%1 end
        local s=l.length*(.14+.72*phase);local p,dx,dz=ground(l,s);if not p or nearest(p,people)<4^2 then return false end
        local leader
        for _,v in ipairs(lanes) do if v~=l and v.obj and v.spec==t then
            if math.abs(v.s-s)<3.0 then return false end;leader=v
        end end
        local o=C.add_entity(p,'campus_life:'..t.kind);if not o then return false end
        l.s,l.obj,l.pos,l.sign=s,o,p,((l.n+l.turns)%2==0 and 1 or -1);l.base=l.spec.speed*(.94+.035*((l.turns+l.n)%4))
        l.wait=nil;l.turn=nil;l.yield_since=nil;l.moving=nil;if leader then l.sign=leader.sign end
        o:set_properties({textures={'campus_life_coat_'..((l.n+l.turns-2)%3)..'.png'}})
        o:set_yaw(C.dir_to_yaw({x=dx*l.sign,y=0,z=dz*l.sign}));animation(l,true);return true
    end
    local function reverse(l)
        local _,_,dx,dz=sample(l,l.s)
        local from=C.dir_to_yaw({x=dx*l.sign,y=0,z=dz*l.sign})
        l.sign=-l.sign;l.wait=nil;l.yield_since=nil
        l.turn={from=from,at=clock,dir=(l.n%2==0 and 1 or -1)}
    end
    C.register_globalstep(function(dt)
        clock,period=clock+dt,period+dt
        overrun=mx(0,mn(8,overrun+(dt>.19 and dt or -dt*.5)))
        if period<.16 then return end
        local step=mn(.30,period);period=0
        local people={};for _,p in ipairs(C.get_connected_players()) do local q=p:get_pos();if q then people[#people+1]={p=q,dir=p:get_look_dir()} end end
        local reduced=ctx.reduced or overrun>3.5;local cap=reduced and 2 or 4
        local occupied=0
        for _,l in ipairs(lanes) do if l.obj then
            if not l.obj:get_pos() or nearest(l.pos,people)>45^2 then clear(l)
            else occupied=occupied+1
                local t=l.spec;local dist=nearest(l.pos,people)
                local occupied_path=false
                if t.building then for _,q in ipairs(lanes) do
                    if q~=l and q.spec==t and q.obj and (q.s-l.s)*l.sign>0 and math.abs(q.s-l.s)<1.55 then occupied_path=true end
                end end
                local front=false
                if dist<(t.kind=='cycle' and 3.0 or 2.8)^2 then
                    local _,_,dx,dz=sample(l,l.s)
                    for _,q in ipairs(people) do
                        local ox,oz=q.p.x-l.pos.x,q.p.z-l.pos.z
                        if math.abs(q.p.y-l.pos.y)<1.85 and ox^2+oz^2<(t.kind=='cycle' and 3.0 or 2.8)^2
                                and (ox*dx+oz*dz)*l.sign>-.1 then front=true end
                    end
                end
                if l.turn then
                    local u=mn(1,(clock-l.turn.at)/.6);l.obj:set_yaw(l.turn.from+l.turn.dir*math.pi*u)
                    animation(l,false);if u==1 then l.turn=nil end
                elseif front then
                    animation(l,false)
                    if t.kind=='walker' then
                        l.yield_since=l.yield_since or clock
                        if clock-l.yield_since>=1.15 then reverse(l) end
                    end
                elseif occupied_path or l.wait and clock<l.wait then animation(l,false)
                else
                    l.yield_since=nil
                    if l.wait then
                        if t.kind=='cycle' then -- No invented U-turn or disappearing rider in front of a player.
                            if not watching(l.pos,people) then clear(l,7+l.n) end
                        else reverse(l) end
                    end
                    if l.obj and not l.wait and not l.turn then
                        local goal=l.sign>0 and l.length or 0;local left=math.abs(goal-l.s)
                        if left<.018 then l.wait=clock+(t.kind=='cycle' and 4 or 1.7+((l.n+l.turns*1.37)%3.9));animation(l,false)
                        else local speed=l.base*mn(1,.52+left/1.4)
                            local ds=mn(left,step*speed)*l.sign;local p,dx,dz=advance(l,ds)
                            if not p then clear(l,4.3)
                            else l.s,l.pos=l.s+ds,p;l.obj:set_yaw(C.dir_to_yaw({x=dx*l.sign,y=0,z=dz*l.sign}))
                                l.obj:move_to(p,true);animation(l,true)
                            end
                        end
                    end
                end
            end
        end end
        if #people==0 or clock-last_scan<1.05 then return end;last_scan=clock
        local todo={}
        for _,l in ipairs(lanes) do
            local t=l.spec;local x,z=sample(l,l.length*.5);local d=nearest({x=x,y=t.search_y[2],z=z},people)
            -- No invented travel from teaching buildings to the gate. This is one local walkway only.
            local band=t.building and ctx.level(t.building,os.time()) or 0
            if l.obj and not ground(l,l.s) then clear(l,4.3) end
            if t.building and l.obj and (band<(l.tier or 1) or l.tier and reduced) and not watching(l.pos,people) then clear(l,10) end
            if not l.obj and (not t.building or band>=(l.tier or 1) and not (l.tier and reduced)) and d<(reduced and 27 or 40)^2 and clock>=l.cool then
                todo[#todo+1]={l=l,d=d,band=band}
            end
        end
        table.sort(todo,function(a,b)return a.d<b.d end)
        for _,r in ipairs(todo) do if occupied>=cap or clock<arrival then break end
            if create(r.l,people,r.band) then occupied=occupied+1;arrival=clock+(r.band>0 and 4.2/r.band or 1.35) end
        end
    end)
end
