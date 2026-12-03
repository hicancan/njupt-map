"""Write and read a twin pack of independently compressed single ranges."""
from __future__ import annotations
from dataclasses import dataclass, field
import json
import math
import struct
import zlib

import numpy as np

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .mesh import Part

FORMAT = 'njupt-twin/2'
PACK_NAME = 'twin.pack'
MAGIC = b'NJTS'
HEADER_SIZE = 32
MAX_SECTION_SIZE = 32 * 1024 * 1024
UV_UNIT = 64          # pattern coordinates are stored in 1/64 metre
NONE = 0xFFFF
COARSE = 1
PALETTE = 1


@dataclass
class Mesh:
    material: int
    positions: np.ndarray       # local metres
    normals: np.ndarray
    uvs: np.ndarray
    ao: np.ndarray
    palette: bool = False


@dataclass
class Instance:
    mesh: int                   # global id: palette ids first, then the section's own after P
    x: float
    y: float
    z: float
    yaw: float = 0.
    building: int = NONE
    room: int = NONE
    flags: int = 0


@dataclass
class Section:
    meshes: list = field(default_factory=list)
    instances: list = field(default_factory=list)


def mesh_from(part: Part, material: int, origin=(0., 0., 0.), palette=False, receiver=None) -> Mesh:
    p, n, uv, ao = part.arrays()
    if not palette and len(p):
        if receiver == 'building':
            # Down-facing band/eave soffits receive mostly ground bounce (no direct sky).
            ao = np.minimum(ao, 1. - .36 * np.maximum(0., -n[:, 2]))
        elif receiver == 'window':
            # Local +Y is outward. Recessed jambs and panes near the back of the
            # surround see less sky than the proud front frame. Preserve authored AO.
            depth = p[:, 1].max()
            if depth > 1.e-6:
                ao = np.minimum(ao, .72 + .28 * np.clip(p[:, 1] / depth, 0., 1.))
    return Mesh(material, p - np.asarray(origin), n, uv, ao, palette)


def encode(section: Section) -> bytes:
    """One section. Mesh ids in instances are global: the palette section holds 0..P-1, every other section its own
    meshes from P on."""
    tables, vertices, indices = [], [], []
    first_vertex = first_index = 0
    for mesh in section.meshes:
        count = len(mesh.positions)
        extent = float(np.abs(mesh.positions).max()) if count else 1.
        scale = max(extent / 32000., 1e-4)
        q = np.round(mesh.positions / scale).astype('<i2')
        nrm = np.round(mesh.normals * 127).astype('i1')
        # pattern coordinates relative to the mesh's own lowest corner, so they stay in range
        uv = mesh.uvs - (mesh.uvs.min(axis=0) if count else 0)
        uv = np.clip(np.round(uv * UV_UNIT), -32768, 32767).astype('<i2')
        ao = np.clip(np.round(mesh.ao * 255), 0, 255).astype('u1')
        v = np.zeros(count, dtype=[('p', '<i2', 3), ('n', 'i1', 3), ('ao', 'u1'), ('uv', '<i2', 2), ('r', '<u2')])
        v['p'], v['n'], v['ao'], v['uv'] = q, nrm, ao, uv
        # Weld complete *encoded* vertices, not positions: UV seams, hard normals and AO survive.
        # Number by first use (triangle order); indices remain relative to this mesh's first vertex.
        _, first, inverse = np.unique(v.view('V16'), return_index=True, return_inverse=True)
        order = first.argsort()
        vertices.append(v[first[order]].tobytes())
        indices.append(order.argsort()[inverse].astype('<u4').tobytes())
        tables.append(struct.pack('<IIIIfHH', first_vertex, len(first), first_index, count, scale, mesh.material,
                                  PALETTE if mesh.palette else 0))
        first_vertex += len(first); first_index += count
    inst = []
    for i in section.instances:
        half = i.yaw / 2
        q = [0., 0., math.sin(half), math.cos(half)]
        inst.append(struct.pack('<fff4hHHHHI', i.x, i.y, i.z, *[int(round(c * 32767)) for c in q],
                                i.mesh, i.building, i.room, i.flags, 0))
    header = MAGIC + struct.pack('<IIII3I', len(section.meshes), len(section.instances), first_vertex, first_index, 0, 0, 0)
    return header + b''.join(tables) + b''.join(vertices) + b''.join(indices) + b''.join(inst)


def write(out_dir, manifest: dict, palette: Section, eager: Section, chunks: list):
    """The file is eager, then palette, then chunks. chunks: [(id, bounds, building indices, Section)]."""
    out_dir.mkdir(parents=True, exist_ok=True)
    blob = bytearray()

    def append(section):
        raw = encode(section)
        if len(raw) > MAX_SECTION_SIZE:
            raise ValueError('NJTS section exceeds decoded size limit')
        wire = zlib.compress(raw, level=9, wbits=-zlib.MAX_WBITS)
        if len(wire) > MAX_SECTION_SIZE:
            raise ValueError('DEFLATE section exceeds compressed size limit')
        result = {'offset': len(blob), 'length': len(wire), 'raw_length': len(raw)}
        blob.extend(wire)
        return result

    manifest['format'], manifest['pack'] = FORMAT, PACK_NAME
    manifest['eager'] = append(eager)
    manifest['palette'] = {**append(palette), 'count': len(palette.meshes)}
    manifest['chunks'] = [
        {'id': cid, 'bounds': [round(b, 2) for b in bounds], **append(section), 'buildings': buildings}
        for cid, bounds, buildings, section in chunks
    ]
    (out_dir / PACK_NAME).write_bytes(blob)
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                                           encoding='utf-8', newline='\n')
    return len(blob)


def _wire_range(descriptor):
    try:
        offset, length, raw_length = (descriptor[k] for k in ('offset', 'length', 'raw_length'))
    except (KeyError, TypeError) as exc:
        raise ValueError('section requires offset, length and raw_length') from exc
    if (any(type(v) is not int for v in (offset, length, raw_length))
            or offset < 0 or not 2 <= length <= MAX_SECTION_SIZE
            or not HEADER_SIZE <= raw_length <= MAX_SECTION_SIZE):
        raise ValueError('invalid section offset, length or raw_length')
    return offset, length, raw_length


def validate_pack(manifest, size):
    """Check the wire layout without inflating any sections."""
    if not isinstance(manifest, dict) or manifest.get('format') != FORMAT:
        raise ValueError(f'expected twin pack format {FORMAT}')
    if manifest.get('pack') != PACK_NAME:
        raise ValueError(f'expected pack file {PACK_NAME}')
    if not isinstance(manifest.get('chunks'), list):
        raise ValueError('pack chunks must be a list')
    try:
        sections = (manifest['eager'], manifest['palette'], *manifest['chunks'])
    except KeyError as exc:
        raise ValueError('pack requires eager and palette') from exc
    end = 0
    for descriptor in sections:
        offset, length, _ = _wire_range(descriptor)
        if offset != end:
            raise ValueError('pack section ranges must be contiguous and in order')
        end += length
    if end != size:
        raise ValueError('pack size does not match section ranges')


def load_pack(directory):
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    blob = (directory / PACK_NAME).read_bytes()
    validate_pack(manifest, len(blob))
    return manifest, blob


def decode_section(wire, raw_length):
    """Inflate exactly one complete raw DEFLATE stream without parsing its NJTS result."""
    if not 2 <= len(wire) <= MAX_SECTION_SIZE:
        raise ValueError('invalid compressed section length')
    if type(raw_length) is not int or not HEADER_SIZE <= raw_length <= MAX_SECTION_SIZE:
        raise ValueError('invalid section raw_length')
    decoder = zlib.decompressobj(wbits=-zlib.MAX_WBITS)
    try:
        raw = decoder.decompress(wire, raw_length + 1)
    except zlib.error as exc:
        raise ValueError('invalid raw DEFLATE section') from exc
    if len(raw) > raw_length or decoder.unconsumed_tail:
        raise ValueError('DEFLATE section exceeds raw_length')
    if not decoder.eof:
        raise ValueError('truncated DEFLATE section')
    if decoder.unused_data:
        raise ValueError('trailing bytes after DEFLATE section')
    if len(raw) != raw_length:
        raise ValueError('DEFLATE section does not match raw_length')
    return raw


def read_packed_section(blob, descriptor):
    offset, length, raw_length = _wire_range(descriptor)
    if offset + length > len(blob):
        raise ValueError('section range extends beyond the pack')
    return read_section(decode_section(memoryview(blob)[offset:offset + length], raw_length))


def resolve(palette, count: int, section, ref: int):
    """Where a global mesh id used in `section` lives: (that section's data, its local index)."""
    return (palette, ref) if ref < count else (section, ref - count)


def read_section(data: bytes):
    """The inverse of encode, for checks and previews."""
    if len(data) < HEADER_SIZE or data[:4] != MAGIC:
        raise ValueError('not an NJTS section')
    meshes_n, inst_n, vert_n, idx_n = struct.unpack_from('<IIII', data, 4)
    size = HEADER_SIZE + 24 * meshes_n + 16 * vert_n + 4 * idx_n + 32 * inst_n
    if size != len(data):
        raise ValueError(f'NJTS tables require {size} bytes, got {len(data)}')
    off = HEADER_SIZE
    meshes = [struct.unpack_from('<IIIIfHH', data, off + 24 * k) for k in range(meshes_n)]
    off += 24 * meshes_n
    dt = np.dtype([('p', '<i2', 3), ('n', 'i1', 3), ('ao', 'u1'), ('uv', '<i2', 2), ('r', '<u2')])
    verts = np.frombuffer(data, dtype=dt, count=vert_n, offset=off); off += 16 * vert_n
    idx = np.frombuffer(data, dtype='<u4', count=idx_n, offset=off); off += 4 * idx_n
    inst = [struct.unpack_from('<fff4hHHHHI', data, off + 32 * k) for k in range(inst_n)]
    return meshes, verts, idx, inst
