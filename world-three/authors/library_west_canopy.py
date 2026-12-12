"""西入口 · west entrance glazing, in the host's east/north/base frame.

Gallery west-01 gives the span relative to the curtain; west-entry-03 and
the 2016 west stair view both show twelve black cantilevers, clear leading
glass and a transverse bearer inboard of the lip. Ratios are observations,
not survey dimensions. No part of the old massing prism is a supporting wall.
"""
import json
from math import isclose
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Local finishes, not replacements for glass-blue on the atrium. Only the
# closed thin panes are blended; opaque steel still casts a true silhouette.
FINISHES = {
    "canopy-glass": dict(base_color="#87B8C0", roughness=.14, metallic=.12, opacity=.66),
    "canopy-steel": dict(base_color="#20292D", roughness=.39, metallic=.54),
}


def _limits(form):
    x, y, _ = zip(*form["footprint_enu"][0])
    return min(x), min(y), max(x), max(y)


def build_canopy(fabric, spec):
    """Replace the solid 45 + 62 proxy with just its overhead section."""
    profile = json.loads((ROOT / "twin/buildings/图书馆.json").read_bytes())["terraced_atrium"]
    forms = spec["forms"]
    body, cap = forms[profile["canopy"]], forms["form/仙林/图书馆/62"]
    atrium = forms[profile["atrium"]]
    stairs = json.loads((ROOT / "map/terrain-grade.json").read_bytes())["entry_transitions"]
    entry, = (r for r in stairs if r["id"] == profile["entry_transition"])
    if entry["facing"] != "W" or entry["threshold_form"] != profile["atrium"]:
        raise ValueError("Mismatched library west threshold")
    lip, south, bearing, north = _limits(body)
    wall, pane_s, _, pane_n = _limits(atrium)
    low, high = cap["base_m"], cap["top_m"]
    deck = entry["count"] * entry["rise_m"]
    if (not isclose(low, body["top_m"]) or not .36 <= high-low <= .50
            or low-deck < 3.1 or not lip+.50 < bearing < wall-.50):
        raise ValueError("Invalid library canopy section or headroom")

    # Keep reveals beside the glazed screen. The bounding volume of 45
    # includes the jambs; the clear roof spans ~3/4 of the curtain in #1.
    mid, width = (pane_s+pane_n)/2, .75*(pane_n-pane_s)
    start, end = mid-width/2, mid+width/2
    if not south < start < end < north:
        raise ValueError("Library canopy outside the authored bay")
    steel = "canopy-steel"
    glass_z = high-.074
    nose = lip+.35
    # Twelve black I-ribs, not columns. The metal stops short of the leading
    # glass line. Each reaches the curtain plane; nothing touches the steps.
    axes = [start+.12+i*(width-.24)/11 for i in range(12)]
    for n in axes:
        fabric.box(steel, lip+.22, n-.091, low, wall, n+.091, low+.046)
        fabric.box(steel, lip+.22, n-.027, low+.046, wall, n+.027, glass_z-.046)
        fabric.box(steel, lip+.22, n-.091, glass_z-.046, wall, n+.091, glass_z)
    # Front marker seat, panel joints, original rear bearing and wall shoe.
    joints = [nose, (nose+bearing)/2, bearing, wall-.095]
    for x in joints:
        fabric.box(steel, x-.06, start, glass_z-.135, x+.06, end, glass_z-.003)
    fabric.box(steel, nose-.052, start, glass_z+.034, nose+.052, end, high)
    edges = [start, *axes[1:-1], end]
    strip = [lip, joints[1], bearing, wall]
    for a, b in zip(edges, edges[1:]):
        for x, X in zip(strip, strip[1:]):
            # 12 mm panel joints, the outer edge stays at the authored lip.
            fabric.box("canopy-glass", x if x == lip else x+.006, a+.006, glass_z,
                       X if X == wall else X-.006, b-.006, glass_z+.034)
