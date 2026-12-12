-- Short-lived, client-only life along the gate/administration forecourt.
-- No map writes, spawners, Lua entities, physics, ABMs, or global node searches.
return function(ctx)
    -- Source crown faces are hints; acceptance always requires this world's loaded foliage.
    -- {face node x,y,z, exterior z direction}; only actual loaded foliage is eligible.
    local crowns = {
        {7,-11,-801,1}, {1,-10,-795,1}, {-11,-11,-800,1}, {-42,-11,-796,1},
        {-50,-11,-794,1}, {-60,-11,-773,-1}, {-94,-10,-774,-1},
        {-105,-10,-767,-1}, {-130,-11,-773,-1}, {-165,-11,-785,-1},
    }
    -- x,z to x,z, inside the open-sky band; direction alternates, not floating waypoints.
    local sky = {{34,-790,60,-786},{-24,-789,2,-789},{-68,-786,-93,-782},{-132,-795,-106,-795}}
    local leaf = {['campus:mat_foliage']='leaf_green',['campus:mat_foliage_autumn_gold']='leaf_gold'}
    local function p(x,y,z) return {x=x,y=y,z=z} end
    local function dist(a,b)
        return (a.x-b.x)^2+(a.y-b.y)^2+(a.z-b.z)^2
    end
    local function key(i) return 'campus_life_nature_'..i..'.png' end
    local function loaded_air(pos)
        local n=core.get_node_or_nil(pos); return n and n.name=='air'
    end
    local function open_sky(pos)
        if not loaded_air(pos) or (core.get_natural_light(pos,0.5) or 0)~=15 then return false end
        return core.line_of_sight(pos,p(pos.x,pos.y+12,pos.z))
    end
    local function animation(duration)
        return {type='vertical_frames',aspect_w=48,aspect_h=48,length=duration}
    end
    local now,acc,ordinal,round=0,0,0,0
    local people,personal={},{}
    local leases={bird={},leaf={}}
    local caps={bird=ctx.reduced and 1 or 2,leaf=ctx.reduced and 1 or 4}
    local call_at=0
    -- The sounds are optional when the module is being tested by itself.
    local sound={}
    for _,v in ipairs({'a','b'}) do
        local name='campus_life_bird_'..v
        local file=io.open(core.get_modpath('campus_life')..'/sounds/'..name..'.ogg','rb')
        if file then file:close();sound[#sound+1]=name end
    end
    local function emit(kind,spec)
        local l=leases[kind]; if #l>=caps[kind] then return false end
        spec.glow=0;spec.collisiondetection=false;spec.object_collision=false
        core.add_particle(spec);l[#l+1]=now+spec.expirationtime
        return true
    end
    local function birds(who,here,state)
        if now<state.flight or #leases.bird>=caps.bird then return end
        local best,dd
        for _,l in ipairs(sky) do
            local d=dist(here,p((l[1]+l[3])*.5,-3,(l[2]+l[4])*.5))
            if d<=39^2 and (not dd or d<dd) then best,dd=l,d end
        end
        if not best then return end
        local a,b,c,d=best[1],best[2],best[3],best[4]
        local n=state.n
        if n%2==1 then a,b,c,d=c,d,a,b end
        local y=-4+n%3
        local from,to=p(a,y,b),p(c,y+1,d)
        -- Sample 3 open columns and the entire flight segment; unloaded and roofed paths fail closed.
        if not open_sky(from) or not open_sky(to) or not open_sky(p((a+c)*.5,y,(b+d)*.5))
            or not core.line_of_sight(from,to) then return end
        local life=(n%2==0) and 3.8 or 4.1
        local form=(n%3==1) and 'bird_swallow' or 'bird_swift'
        if emit('bird',{pos=from,velocity=p((c-a)/life,1/life,(d-b)/life),
            expirationtime=life,size=6.6+(n%3)*.55,vertical=true,playername=who,
            texture={name=key(form),alpha_tween={0,1,style="pulse"}},
            animation=animation((n%3==1) and .68 or .91)}) then
            state.n=n+1; state.flight=now+10+(state.n*7)%13
            -- One positional, nearby chirp from an actually emitted bird, never an ambient loop.
            if #sound>0 and now>=call_at and n%3==1 and dist(here,from)<=23^2 then
                core.sound_play(sound[1+(math.floor(n/3)%#sound)],{to_player=who,pos=from,
                    gain=.14,max_hear_distance=23,pitch=.97+.02*(n%3)},true)
                call_at=now+32
            end
        end
    end
    local function leaves(who,here)
        if #leases.leaf>=caps.leaf then return end
        local best,dd
        for _,a in ipairs(crowns) do
            local face=p(a[1],a[2],a[3]+a[4]*.55)
            local d=dist(here,face)
            if d<=24^2 and (here.z-a[3])*a[4]>-.2 and (not dd or d<dd) then best,dd=a,d end
        end
        if not best then return end
        local x,y,z,d=best[1],best[2],best[3],best[4]
        local n=core.get_node_or_nil(p(x,y,z))
        if not n or not leaf[n.name] or not loaded_air(p(x,y,z+d)) then return end
        emit('leaf',{pos=p(x,y+.025,z+d*.515),expirationtime=2.35,size=8.0,vertical=true,
            playername=who,texture={name=key(leaf[n.name]),alpha_tween={0,.92,style="pulse"}},
            animation=animation(1.9)})
    end
    core.register_on_joinplayer(function(player)
        local n=player:get_player_name();if personal[n] then return end
        personal[n]={n=ordinal,flight=0};ordinal=ordinal+1;people[#people+1]=n
    end)
    core.register_on_leaveplayer(function(player)
        local n=player:get_player_name();personal[n]=nil
        for i,v in ipairs(people) do if v==n then table.remove(people,i);break end end
    end)
    core.register_globalstep(function(dt)
        now=now+dt;acc=acc+dt
        if acc<2.4 then return end
        acc=0 -- do not burst or replay missed frames after a stall
        for _,l in pairs(leases) do
            for i=#l,1,-1 do if now>=l[i] then table.remove(l,i) end end
        end
        for _=1,math.min(2,#people) do
            round=round%#people+1
            local who=people[round];local player=core.get_player_by_name(who)
            if player then
                local here=player:get_pos()
                if ctx.near_corridor(here) then
                    local eye=p(here.x,here.y+1.5,here.z)
                    if loaded_air(eye) and (core.get_natural_light(eye,.5) or 0)>=13 then
                        birds(who,here,personal[who]);leaves(who,here)
                    end
                end
            end
        end
    end)
end
