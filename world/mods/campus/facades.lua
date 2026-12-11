-- Render the shared, source-selected metre façade inside the occupied shell.
-- Unlisted surfaces keep the historical renderer; no new walkable cells.
return function(path, material)
    local f = io.open(path .. "/facades.json", "rb")
    if not f then return function() end end
    local spec = assert(core.parse_json(f:read("*a"))); f:close()
    assert(spec.version == 1, "unknown campus facade contract")
    local owners = {}
    for _, p in ipairs(spec.plans) do
        for _, role in ipairs({"glass","pier","band","solid","rim"}) do
            if p[role] then p[role] = material(p[role]) end
        end
        local owner = owners[p.id] or {}; owners[p.id] = owner
        for _, run in ipairs(p.runs) do
            local list = owner[run[1]] or {}; owner[run[1]] = list
            list[#list+1] = {run[2],run[3],p}
        end
    end
    return function(k, x, z)
        local row = owners[k] and owners[k][z]
        if not row then return nil end
        local rules = {}
        for _, interval in ipairs(row) do
            if x >= interval[1] and x < interval[2] then rules[#rules+1] = interval[3] end
        end
        if #rules == 0 then return nil end
        return function(h, below_roof, axis, px, pz, fallback)
            for _, p in ipairs(rules) do
                if h >= p.range[1] and h < p.range[2] then
                    if p.rim and below_roof == 2 then return p.rim end
                    if p.solid then return p.solid end
                    local across = axis == "x" and (px + 0.5 - p.origin[1]) or (pz + 0.5 - p.origin[2])
                    local offset = across % p.bay
                    if offset < p.post/2 or offset >= p.bay-p.post/2 then return p.pier or fallback end
                    local opening = nil
                    for _, level in ipairs(p.storeys) do
                        if h >= math.floor(level+0.5) then opening = h-math.floor(level+0.5) else break end
                    end
                    if opening == 0 then return p.band or fallback end
                    if opening and opening <= 2 then return p.glass or fallback end
                    return fallback
                end
            end
            return nil
        end
    end
end
