"""Write the twin pack: a manifest and one file of sections, read with single-range requests."""
from __future__ import annotations
from dataclasses import dataclass, field
import json
import math
import struct

import numpy as np

from .mesh import Part

MAGIC = b'NJTS'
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


def mesh_from(part: Part, material: int, origin=(0., 0., 0.), palette=False) -> Mesh:
    p, n, uv, ao = part.arrays()
    return Mesh(material, p - np.asarray(origin), n, uv, ao, palette)


def encode(section: Section, palette_count: int, local_base: int) -> bytes:
    """local_base: the global id of this section's first mesh (palette_count for chunks, 0 for the eager section)."""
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
        vertices.append(v.tobytes())
        idx = np.arange(count, dtype='<u4')
        indices.append(idx.tobytes())
        tables.append(struct.pack('<IIIIfHH', first_vertex, count, first_index, count, scale, mesh.material,
                                  PALETTE if mesh.palette else 0))
        first_vertex += count; first_index += count
    inst = []
    for i in section.instances:
        half = i.yaw / 2
        q = [0., 0., math.sin(half), math.cos(half)]
        inst.append(struct.pack('<fff4hHHHHI', i.x, i.y, i.z, *[int(round(c * 32767)) for c in q],
                                i.mesh, i.building, i.room, i.flags, 0))
    header = MAGIC + struct.pack('<IIII3I', len(section.meshes), len(section.instances), first_vertex, first_index, 0, 0, 0)
    return header + b''.join(tables) + b''.join(vertices) + b''.join(indices) + b''.join(inst)


def write(out_dir, manifest: dict, eager: Section, chunks: list, palette_count: int):
    """chunks: [(id, bounds, building indices, Section)]."""
    out_dir.mkdir(parents=True, exist_ok=True)
    blob = bytearray()
    head = encode(eager, palette_count, 0)
    blob += head
    manifest['eager'] = {'offset': 0, 'length': len(head)}
    manifest['chunks'] = []
    for cid, bounds, buildings, section in chunks:
        body = encode(section, palette_count, palette_count)
        manifest['chunks'].append({'id': cid, 'bounds': [round(b, 2) for b in bounds], 'offset': len(blob),
                                   'length': len(body), 'buildings': buildings})
        blob += body
    (out_dir / 'twin.pack').write_bytes(bytes(blob))
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    return len(blob)


def read_section(data: bytes):
    """The inverse of encode, for checks and previews."""
    assert data[:4] == MAGIC, 'not a twin section'
    meshes_n, inst_n, vert_n, idx_n = struct.unpack_from('<IIII', data, 4)
    off = 32
    meshes = [struct.unpack_from('<IIIIfHH', data, off + 24 * k) for k in range(meshes_n)]
    off += 24 * meshes_n
    dt = np.dtype([('p', '<i2', 3), ('n', 'i1', 3), ('ao', 'u1'), ('uv', '<i2', 2), ('r', '<u2')])
    verts = np.frombuffer(data, dtype=dt, count=vert_n, offset=off); off += 16 * vert_n
    idx = np.frombuffer(data, dtype='<u4', count=idx_n, offset=off); off += 4 * idx_n
    inst = [struct.unpack_from('<fff4hHHHHI', data, off + 32 * k) for k in range(inst_n)]
    off += 32 * inst_n
    assert off == len(data), f'section has {len(data) - off} stray bytes'
    return meshes, verts, idx, inst
