"""Checks shared by the lab's preview and offline package builders."""
from struct import unpack_from
import zlib

SECTION_LIMIT = 32 * 1024 * 1024


def sections(manifest, pack_size):
    if manifest.get("format") != "njupt-twin/2" or manifest.get("pack") != "twin.pack":
        raise ValueError("expected only the njupt-twin/2 scene contract")
    if not isinstance(manifest.get("chunks"), list):
        raise ValueError("invalid pack chunk list")
    rows = [("eager", manifest["eager"]), ("palette", manifest["palette"])]
    rows.extend((f"chunk {c['id']}", c) for c in manifest["chunks"])
    end = 0
    for name, span in rows:
        offset, length, raw = (span[k] for k in ("offset", "length", "raw_length"))
        if (not all(type(v) is int for v in (offset, length, raw)) or offset != end
                or not 2 <= length <= SECTION_LIMIT or not 32 <= raw <= SECTION_LIMIT):
            raise ValueError(f"{name}: invalid pack span or section size")
        end += length
    if end != pack_size:
        raise ValueError("pack length disagrees with manifest")
    return rows


def validate_pack(manifest, path):
    """Verify every wire range before bundling it; never recompress the scene."""
    with path.open("rb") as source:
        rows = sections(manifest, path.stat().st_size)
        for name, span in rows:
            wire = source.read(span["length"])
            inflate = zlib.decompressobj(-15)
            try:
                decoded = inflate.decompress(wire, span["raw_length"] + 1)
            except zlib.error as e:
                raise ValueError(f"{name}: invalid raw deflate segment") from e
            if (len(wire) != span["length"] or len(decoded) != span["raw_length"]
                    or not inflate.eof or inflate.unused_data or inflate.unconsumed_tail
                    or not decoded.startswith(b"NJTS")):
                raise ValueError(f"{name}: invalid raw deflate segment or decoded size")
            meshes, instances, vertices, indices = unpack_from("<4I", decoded, 4)
            expected = 32 + 24 * meshes + 32 * instances + 16 * vertices + 4 * indices
            if expected != len(decoded):
                raise ValueError(f"{name}: decoded NJTS section length is invalid")
    return dict(wire_bytes=sum(s["length"] for _, s in rows),
                raw_bytes=sum(s["raw_length"] for _, s in rows))
