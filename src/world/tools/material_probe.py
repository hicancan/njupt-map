"""Build a disposable Luanti worldmod that checks actual mapgen material IDs.

Read the staged campus mod belonging to the pack under test. Do not add this
probe to the game: it shuts its disposable headless server down on completion.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import zstandard


def loci(mod):
    h, m = [json.loads((mod / name).read_text(encoding="utf-8"))
            for name in ("campus.json", "materials.json")]
    if h["version"] != 1 or m["version"] != 1:
        raise ValueError("unsupported column or material version")
    n, shape = h["w"] * h["h"], (h["h"], h["w"])
    raw = zstandard.ZstdDecompressor().decompress((mod / "campus.bin").read_bytes())
    planes, offset = {}, 0
    for name, typename in (field.split(":") for field in h["arrays"]):
        dt = np.dtype({"i16": "<i2", "u16": "<u2", "u8": "u1"}[typename])
        planes[name] = np.frombuffer(raw, dt, n, offset).reshape(shape)
        offset += n * dt.itemsize
    g, wl, surf, bld, base, top = (planes[n] for n in ("ground", "water", "surf", "building", "base", "top"))
    cases = []

    def add(i, y, j, key, label, node=None):
        mat = m["materials"][key]
        ident = node or mat["node"]
        cases.append({"label": label, "expected": ident, "texture": mat["texture"],
                      "pos": {"x": int(i + h["x0"]), "y": int(y), "z": int(j + h["z0"])}})

    for idx, name in enumerate(h["surfaces"]):
        hit = (surf == idx) & (bld == 0)
        if hit.any():
            j, i = (arr[0] for arr in np.where(hit))
            add(i, (wl if name == "water" else g)[j,i], j, m["ground"][name], name, m["surface_nodes"][name])
    seen = set()
    required = {(role, key) for record in m["buildings"].values() for role, key in record.items()}
    for k, bid in enumerate(h["building_ids"][1:], 1):
        record = m["buildings"][bid]
        for role, key in record.items():
            if (role, key) in seen:
                continue
            if role == "roof":
                y = top - 1
                hit = (bld == k) & (y > g) & (y >= base)
            else:
                # The third block above the first floor is neither a door nor glass.
                y = g + 4
                edge = np.zeros(shape, dtype=bool)
                for axis in (0, 1):
                    for step in (-1, 1):
                        edge |= ((np.roll(bld, step, axis) != k) | (np.roll(top, step, axis) <= y)
                                 | (np.roll(base, step, axis) > y))
                hit = (bld == k) & (y >= base) & (y < top-1) & edge
            if hit.any():
                j, i = (arr[0] for arr in np.where(hit))
                add(i, y[j,i], j, key, f"{role} of {bid}")
                seen.add((role, key))
    if seen != required:
        raise ValueError(f"no probe locus for {required - seen}")
    return cases


PROBE = """
local f = assert(io.open(core.get_modpath("materialcheck").."/cases.json", "rb"))
local cases = assert(core.parse_json(f:read("*a"))); f:close()
local function check(i)
    local c = cases[i]
    if not c then
        core.log("action", "MATERIALS_VERIFIED "..#cases)
        core.request_shutdown("probe complete", false, 0)
        return
    end
    core.emerge_area(c.pos, c.pos, function(_, _, remaining)
        if remaining ~= 0 then return end
        core.after(0, function()
            local actual = core.get_node(c.pos).name
            assert(actual == c.expected, c.label..": expected "..c.expected.." got "..actual)
            local tile = core.registered_nodes[actual].tiles[1]
            assert((type(tile) == "table" and tile.name or tile) == c.texture, "wrong texture: "..c.label)
            core.log("action", "MATERIAL_PROBE "..c.label..": "..actual)
            check(i + 1)
        end)
    end)
end
core.register_on_mods_loaded(function() core.after(0, function() check(1) end) end)
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("campus_mod", type=Path)
    p.add_argument("disposable_world", type=Path)
    args = p.parse_args()
    if not (args.disposable_world / "world.mt").is_file():
        p.error("expected an extracted disposable world containing world.mt")
    cases = loci(args.campus_mod)
    dest = args.disposable_world / "worldmods/materialcheck"
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "mod.conf").write_text("name = materialcheck\ndepends = campus\n", encoding="utf-8")
    (dest / "cases.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    (dest / "init.lua").write_text(PROBE, encoding="utf-8")
    print(f"{len(cases)} probe loci in {dest}")


if __name__ == "__main__":
    main()
