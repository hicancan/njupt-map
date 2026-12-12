"""Translate a measured P17 light rig into linear Cycles source units."""

import json
import math
from pathlib import Path


def read_light(path: Path) -> tuple[dict, tuple, tuple, tuple]:
    rig = json.loads(path.read_bytes())
    if rig["schema"] != "campus-daylight/v1" or rig["sky"]["up_eus"] != [0, 1, 0]:
        raise ValueError("Expected a Y-up campus-daylight/v1 rig")
    sun, sky = rig["sun"], rig["sky"]
    direct = sun["towards_eus"]
    for rgb in (sky["bottom"], sky["top"], sun["rgb"]):
        if len(rgb) != 3 or not all(0 <= v <= 1 for v in rgb):
            raise ValueError("Expected normalized linear RGB")
    if not all(math.isfinite(v) and v >= 0 for v in (sun["intensity"], sky["intensity"])):
        raise ValueError("Expected finite nonnegative irradiance")
    if len(direct) != 3 or not math.isclose(math.hypot(*direct), 1, abs_tol=1e-8):
        raise ValueError("Expected a normalized key direction")
    if math.dist(direct, rig["report"]["lightSource"]["eus"]) > 1e-8:
        raise ValueError("Key direction does not match the recorded solar vector")
    # Three's HemisphereLight gives irradiance E(n)=I*(b+t+(t-b)*n.z)/2.
    # A linear world radiance L(w)=A+B*w.z integrates against the diffuse
    # cosine lobe to E(n)=pi*A+(2*pi/3)*B*n.z. Convert to the two pole
    # radiances, not the original RGB irradiances (which would add a pi).
    def pole(first, second):
        result = tuple(sky["intensity"] * (5*a-b) / (4*math.pi)
                       for a, b in zip(first, second, strict=True))
        if min(result) < 0:
            raise ValueError("Hemispheric contrast not representable by a positive linear dome")
        return result
    lower = pole(sky["bottom"], sky["top"])
    upper = pole(sky["top"], sky["bottom"])
    east, up, south = direct
    # Blender is East/North/Up; a Sun emits along local -Z, away from the sun.
    return rig, (-east, south, -up), lower, upper
