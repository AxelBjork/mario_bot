"""Export the modeled solids as portable glTF binary files in metres."""
from collections import defaultdict
import json
from pathlib import Path
import struct

import numpy as np


def write_glb(path, library, placements):
    groups = defaultdict(list)
    for piece in placements:
        triangles, codes = library.mesh(piece.part)
        posed = (triangles @ piece.r.T + piece.p) * [0.0004, -0.0004, -0.0004]
        codes = np.where(codes == 16, piece.color, codes)
        for color in np.unique(codes):
            groups[int(color)].append(posed[codes == color])

    content = bytearray()
    views, accessors, primitives, materials = [], [], [], []

    def attribute(array, bounds=False):
        data = np.ascontiguousarray(array, dtype="<f4")
        payload = data.tobytes()
        index = len(views)
        views.append({"buffer": 0, "byteOffset": len(content), "byteLength": len(payload), "target": 34962})
        content.extend(payload)
        accessor = {"bufferView": index, "componentType": 5126, "count": len(data), "type": "VEC3"}
        if bounds:
            accessor.update(min=data.min(axis=0).tolist(), max=data.max(axis=0).tolist())
        accessors.append(accessor)
        return index

    for color, chunks in sorted(groups.items()):
        triangles = np.concatenate(chunks)
        normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        size = np.linalg.norm(normals, axis=1)
        keep = size > 1e-14
        if not keep.any():
            continue
        position = attribute(triangles[keep].reshape(-1, 3), bounds=True)
        normal = attribute(np.repeat(normals[keep] / size[keep, None], 3, axis=0))
        name, rgb = library.colors.get(color, (str(color), bytes((134, 145, 160))))
        srgb = np.array(list(rgb)) / 255
        linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
        primitives.append({"attributes": {"POSITION": position, "NORMAL": normal}, "material": len(materials)})
        materials.append({"name": name, "doubleSided": True,
                          "pbrMetallicRoughness": {"baseColorFactor": [*linear.tolist(), 1],
                                                   "metallicFactor": 0, "roughnessFactor": 0.72}})

    document = {"asset": {"version": "2.0", "generator": "Mario Bot CAD"}, "scene": 0, "scenes": [{"nodes": [0]}],
                "nodes": [{"mesh": 0}], "meshes": [{"primitives": primitives}],
                "materials": materials, "accessors": accessors, "bufferViews": views,
                "buffers": [{"byteLength": len(content)}]}
    metadata = json.dumps(document, separators=(",", ":")).encode()
    metadata += b" " * (-len(metadata) % 4)
    with Path(path).open("wb") as stream:
        stream.write(struct.pack("<4sII", b"glTF", 2, 28 + len(metadata) + len(content)))
        stream.write(struct.pack("<I4s", len(metadata), b"JSON"))
        stream.write(metadata)
        stream.write(struct.pack("<I4s", len(content), b"BIN\0"))
        stream.write(content)
