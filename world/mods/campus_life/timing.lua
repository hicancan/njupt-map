-- UTC epoch + the fixed legal Shanghai offset; never read the viewer's device's local timezone.
-- Returns 0 when there is no local building match, no snapshot for the day, or no class change.
return function(profile)
    local function daynum(y,m,d)
        if m<3 then y,m=y-1,m+12 end
        return 365*y+math.floor(y/4)-math.floor(y/100)+math.floor(y/400)+math.floor((153*(m-3)+2)/5)+d
    end
    local y,m,d=profile.first:match('^(%d+)%-(%d+)%-(%d+)$')
    local first=daynum(tonumber(y),tonumber(m),tonumber(d))
    return function(building,epoch)
        if building~=profile.building then return 0 end
        local t=os.date('!*t',epoch+8*3600);local k=daynum(t.year,t.month,t.day)-first+1
        local index=profile.days[k];if not index then return 0 end
        local bands=profile.bands[index+1];local now=t.hour*60+t.min;local level=0
        for i,s in ipairs(profile.periods) do
            -- Soft interpretation of class schedules, not measured pedestrian counts.
            if now>=s[1]-12 and now<s[1]+2 then level=math.max(level,tonumber(bands:sub(2*i-1,2*i-1))) end
            if now>=s[2] and now<s[2]+12 then level=math.max(level,tonumber(bands:sub(2*i,2*i))) end
        end
        return level
    end
end
