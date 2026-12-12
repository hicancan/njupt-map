"""Blender export of the evidence-bound Zhi Xing south recess."""
from south_gate import emit


def build(spec):
    if spec["schema"] != "world-three-teach2-south/v1":
        raise ValueError("wrong Zhi Xing scene contract")
    emit(spec, "Zhi Xing south")
