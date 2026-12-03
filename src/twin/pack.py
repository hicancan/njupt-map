"""Write the twin pack: a manifest and one file of sections, read with single-range requests."""
from __future__ import annotations
from dataclasses import dataclass, field
import json
import math
import struct

import numpy as np

from typing import TYPE_CHECKING

if TYPE_CHECKING:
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
    head = encode(eager)
    blob += head
    manifest['eager'] = {'offset': 0, 'length': len(head)}
    shared = encode(palette)
    manifest['palette'] = {'offset': len(blob), 'length': len(shared), 'count': len(palette.meshes)}
    blob += shared
    manifest['chunks'] = []
    for cid, bounds, buildings, section in chunks:
        body = encode(section)
        manifest['chunks'].append({'id': cid, 'bounds': [round(b, 2) for b in bounds], 'offset': len(blob),
                                   'length': len(body), 'buildings': buildings})
        blob += body
    (out_dir / 'twin.pack').write_bytes(bytes(blob))
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    return len(blob)


def resolve(palette, count: int, section, ref: int):
    """Where a global mesh id used in `section` lives: (that section's data, its local index)."""
    return (palette, ref) if ref < count else (section, ref - count)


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
