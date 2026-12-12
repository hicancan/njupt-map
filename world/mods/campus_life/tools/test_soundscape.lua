local calls, steps, leave = {}, nil, nil
local inside, light, connected = true, 15, true
local pos = {x=4,y=7,z=9}
local player = {get_player_name=function() return "visitor" end, get_pos=function() return pos end}
local next = 20
local function call(name, value) calls[#calls+1] = {name,value} end
core = {
    register_globalstep=function(fn) steps=fn end,
    register_on_leaveplayer=function(fn) leave=fn end,
    get_connected_players=function() return connected and {player} or {} end,
    get_natural_light=function(p,time)
        assert(p.y==pos.y+1 and time==0.5)
        call("check",time)
        return light
    end,
    sound_play=function(asset,param,ephemeral)
        assert(asset=="campus_life_breeze" and param.loop==true and param.to_player=="visitor")
        assert(not ephemeral and param.gain<0.4 and param.fade>0)
        next=next+1
        call("play",next)
        return next
    end,
    sound_fade=function(id,ramp,target)
        assert(ramp>0 and target==0)
        call("fade",id)
    end,
    sound_stop=function(id) call("stop",id) end,
}
local function count(what)
    local n=0
    for _, test in ipairs(calls) do if test[1]==what then n=n+1 end end
    return n
end
dofile("soundscape.lua")({near_corridor=function(p) assert(p==pos);return inside end})
steps(0.2); assert(#calls==0)
steps(0.7); assert(count("play")==1)
steps(0.9); assert(count("play")==1)
light=3; steps(0.9); assert(count("fade")==1)
light=14; steps(0.9); assert(count("play")==1)
steps(0.9); assert(count("play")==2)
inside=false; steps(1); assert(count("fade")==2); local before=count("check")
steps(1); assert(count("check")==before and count("play")==2)
inside=true; light=nil; steps(1); assert(count("play")==2)
light=15; steps(1); assert(count("play")==3)
leave(player); connected=false; steps(2); assert(count("stop")==1)
connected=true; steps(1); assert(count("play")==4)
leave(player); assert(count("stop")==2)
print("soundscape: cadence, per-player, fade/re-entry, roof/out-of-area, disconnect all pass")
