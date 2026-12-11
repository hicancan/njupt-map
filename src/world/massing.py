"""Interpret the shared construction profile without spatial or terrain policy."""


def gallery_finish(spec, props):
    """Open galleries have explicit finished volumes instead of facade infill."""
    return (props.get("category") == "连廊" and props.get("min_height_m", 0) >= 2.5
            and bool(spec.get("mass_finishes")) and not spec.get("facades"))
