"""Little-endian, row-major column contract shared with world/mods/campus/init.lua."""
FORMAT = "njupt-campus-columns"
VERSION = 1
MISSING = -32768
SURFACES = ("grass", "green", "paving", "concrete", "asphalt", "path", "steps", "water")
ARRAYS = (("ground", "i16", "<i2"), ("water", "i16", "<i2"), ("surf", "u8", "u1"),
          ("building", "u16", "<u2"), ("base", "i16", "<i2"), ("top", "i16", "<i2"),
          ("colour", "u8", "u1"))
