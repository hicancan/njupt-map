-- Optional, separate QA observer. Forward native calls unchanged. Do not synthesize
-- particles/audio, set clocks, seed spawners, move feet, modify a texture or increase density.
if not core.settings:get_bool('campus_life_review_actual_nature',false) then return end
local now,phase,state,held,restore=0,'before',{},0,0
local function log(tag,t)core.log('action','[route-'..tag..'] '..core.write_json(t,false)) end
local particle=core.add_particle;local sound=core.sound_play
core.sound_play=function(name,spec,ephemeral,...)
    local h=sound(name,spec,ephemeral,...);local key=type(name)=='string' and name or type(name)=='table' and name.name or ''
    if key:find('campus_life_',1,true)==1 then log('sound',{at=now,name=key,loop=spec.loop or false,ephemeral=ephemeral==true,handled=h~=nil,gain=spec.gain}) end
    return h
end
core.add_particle=function(spec,...)
    local v=particle(spec,...);local tex=type(spec.texture)=='table' and spec.texture.name or spec.texture
    if type(tex)=='string' and tex:find('campus_life_nature_',1,true)==1 then
        local kind=tex:find('_bird_',1,true) and 'bird' or 'leaf';local p=core.get_player_by_name(spec.playername)
        log('particle',{at=now,kind=kind,name=tex,pos=spec.pos,vel=spec.velocity,size=spec.size,life=spec.expirationtime})
        if p and phase=='look' and not state[kind] and now>=restore then
            local here=p:get_pos();local vel=spec.velocity or {x=0,y=0,z=0};local target=vector.add(spec.pos,vector.multiply(vel,kind=='bird' and 1.45 or .6))
            local dir=vector.subtract(target,{x=here.x,y=here.y+1.5,z=here.z})
            p:set_look_horizontal(core.dir_to_yaw(dir));p:set_look_vertical(-math.atan2(dir.y,math.sqrt(dir.x^2+dir.z^2)))
            state[kind]=true;restore=now+(kind=='bird' and 4.3 or 3.0)
            log('frame',{at=now,kind=kind,player=here,target=target,texture=tex})
        end
    end
    return v
end
local last;local att=0
core.register_globalstep(function(dt)
    now=now+dt;att=att+dt;if att<.22 or phase=='exterior' then return end;local a=att;att=0
    local p=core.get_connected_players()[1];if not p then return end;local loc=p:get_pos()
    if phase=='done' and loc.x< -57.04 and loc.x>=-58.1 and math.abs(loc.z+809)<.52 then
        -- Only face the authored entry after walking is over. No reposition.
        local n=core.get_node_or_nil(vector.add(loc,{x=0,y=-.12,z=0}))
        if n and n.name=='campus:path' then
            local d={x=-66.85228-loc.x,y=0,z=-809.06549-loc.z}
            p:set_look_horizontal(core.dir_to_yaw(d));p:set_look_vertical(0)
            phase='exterior';log('exterior',{at=now,pos=loc,foot=n.name})
        end
    elseif phase=='before' then
        if loc.x> -12 and loc.x< -6 and math.abs(loc.z+783.35)<1.6 and last and vector.distance(last,loc)<.1 then held=held+a else held=0 end
        if held>=1.2 then phase='look';held=now;log('sit',{at=now,player=loc}) end
    elseif phase=='look' and (state.bird and state.leaf and now>restore+1 or now-held>32) then
        p:set_look_horizontal(0);p:set_look_vertical(0);phase='done';log('resume',{at=now,bird=state.bird or false,leaf=state.leaf or false,player=loc})
    end
    last=loc
end)
