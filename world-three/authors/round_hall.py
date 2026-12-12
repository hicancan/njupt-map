"""Blender deterministic GLB author for the mapped Round Hall bodies."""
from south_gate import emit


def build(spec):
    if spec["schema"] != "world-three-round-hall/v1":
        raise ValueError("wrong Round Hall scene contract")
    emit(spec, "Round Hall")
