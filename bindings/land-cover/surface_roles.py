"""Role selection for eager physical/visible geometry audits, never for drawing.

Mask value 4 is the contract's non-rendered authoritative outdoor/entry
support instance (bit 2); it cannot simultaneously denote a coarse building.
An unmarked pack is still a valid visual reference, never physical evidence.
"""
COARSE = 1
PHYSICAL_SUPPORT = 4


def is_authoritative(manifest):
    contract = manifest.get("ground_support")
    return isinstance(contract, dict) and contract.get("format") == "heightfield-walk/1"


def surface_role(flags, manifest):
    if flags & PHYSICAL_SUPPORT:
        if flags != PHYSICAL_SUPPORT or not is_authoritative(manifest):
            raise ValueError("invalid non-visual ground support flag or declaration")
        return "physical"
    return "coarse" if flags & COARSE else "visual"
