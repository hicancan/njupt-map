"""Blender export of the registered Qiu Shi south facade."""
from south_gate import emit


def build(spec):
    if spec["schema"] != "world-three-teach1-south/v1":
        raise ValueError("wrong Qiu Shi scene contract")
    emit(spec, "Qiu Shi south")
