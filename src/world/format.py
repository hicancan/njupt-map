"""Little-endian, row-major column contract shared with world/mods/campus/init.lua."""
import numpy as np
import zstandard


FORMAT = "njupt-campus-columns"
VERSION = 1
MISSING = -32768
SURFACES = ("grass", "green", "paving", "concrete", "asphalt", "path", "steps", "water")
ARRAYS = (("ground", "i16", "<i2"), ("water", "i16", "<i2"), ("surf", "u8", "u1"),
          ("building", "u16", "<u2"), ("base", "i16", "<i2"), ("top", "i16", "<i2"),
          ("colour", "u8", "u1"))



def read_planes(path, width, height):
    """Return the named immutable raster views used by generated overlays."""
    raw = zstandard.ZstdDecompressor().decompress(path.read_bytes())
    planes, offset = {}, 0
    for name, _, dtype in ARRAYS:
        plane = np.frombuffer(raw, dtype=dtype, count=width*height, offset=offset).reshape(height, width)
        planes[name] = plane
        offset += plane.nbytes
    if offset != len(raw):
        raise ValueError("unexpected campus column byte count")
    return planes
