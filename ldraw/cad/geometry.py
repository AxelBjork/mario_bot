"""Read type 1/3/4 LDraw records, flatten meshes, and inspect connection primitives."""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import re

import numpy as np

I = np.eye(3)
O = np.zeros(3)
X, Y, Z = I


def rotation(axis, degrees):
    angle = np.deg2rad(degrees)
    axis = np.asarray(axis, dtype=float)
    cross = np.cross(axis, I).T
    return np.cos(angle) * I + np.sin(angle) * cross + (1 - np.cos(angle)) * np.outer(axis, axis)


def axes(x, y, z):
    return np.column_stack((x, y, z))


@dataclass
class Placement:
    name: str
    part: str
    color: int
    p: np.ndarray
    r: np.ndarray = field(default_factory=lambda: I)
    motion: str = ""

    def turned(self, center, angle):
        matrix = rotation(Y, angle)
        return Placement(self.name, self.part, self.color, center + matrix @ (self.p - center),
                         matrix @ self.r, self.motion)

    def line(self):
        transform = " ".join(f"{v:.7g}" if abs(v) > 1e-8 else "0"
                             for v in (*self.p, *self.r.flatten()))
        return f"1 {self.color} {transform} {self.part}"


@dataclass(frozen=True)
class Reference:
    part: str
    color: int
    p: np.ndarray
    r: np.ndarray
    inverted: bool


class Library:
    def __init__(self, root):
        self.root = Path(root)
        config = (self.root / "LDConfig.ldr").read_text(encoding="utf-8-sig")
        self.colors = {}
        self.edge_colors = {}
        for line in config.splitlines():
            match = re.search(r"!COLOUR (.*?) CODE\s+(\d+)\s+VALUE #(\w{6})", line)
            if match:
                name, code, rgb = match.groups()
                self.colors[int(code)] = (name.replace("_", " "), bytes.fromhex(rgb))
                edge_match = re.search(r"EDGE #(\w{6})", line)
                if edge_match:
                    self.edge_colors[int(code)] = bytes.fromhex(edge_match.group(1))

    @lru_cache(maxsize=None)
    def path(self, part):
        part = part.lower().replace("\\", "/")
        for directory in ("parts", "p", "models"):
            path = self.root / directory / part
            if path.is_file():
                return path
        raise FileNotFoundError(part)

    @lru_cache(maxsize=None)
    def records(self, part):
        lines = self.path(part).read_text(encoding="utf-8-sig", errors="replace").splitlines()
        inverted = False
        ccw = True
        records = []
        for line in lines:
            fields = line.split()
            if not fields:
                continue
            if fields[0] == "0":
                if fields[1:3] == ["BFC", "INVERTNEXT"]:
                    inverted = True
                elif len(fields) >= 3 and fields[1] == "BFC" and fields[-1] in ("CW", "CCW"):
                    ccw = fields[-1] == "CCW"
            elif fields[0] == "1":
                values = np.array(fields[2:14], dtype=float)
                records.append(Reference(" ".join(fields[14:]).lower().replace("\\", "/"),
                                         int(fields[1], 0), values[:3], values[3:].reshape(3, 3),
                                         inverted))
                inverted = False
            elif fields[0] in ("3", "4"):
                vertices = np.array(fields[2:], dtype=float).reshape(-1, 3)
                triangles = vertices[[[0, 1, 2]] if len(vertices) == 3 else [[0, 1, 2], [0, 2, 3]]]
                if not ccw:
                    triangles = triangles[:, ::-1]
                records.append((triangles, int(fields[1], 0)))
        return records

    @lru_cache(maxsize=None)
    def mesh(self, part):
        faces, colors = [], []
        for record in self.records(part):
            if isinstance(record, Reference):
                vertices, child_colors = self.mesh(record.part)
                if (np.linalg.det(record.r) < 0) != record.inverted:
                    vertices = vertices[:, ::-1]
                faces.append(vertices @ record.r.T + record.p)
                colors.append(np.where(child_colors == 16, record.color, child_colors))
            else:
                faces.append(record[0])
                colors.append(np.full(len(record[0]), record[1], dtype=int))
        if not faces:
            return np.empty((0, 3, 3)), np.empty(0, dtype=int)
        return np.concatenate(faces), np.concatenate(colors)

    @lru_cache(maxsize=None)
    def edges(self, part):
        """Recursively flatten LDraw type-2 edge segments and color codes (24 = parent edge, <= -1000 = -(ref_color + 1000))."""
        lines = self.path(part).read_text(encoding="utf-8-sig", errors="replace").splitlines()
        segs, cols = [], []
        for line in lines:
            fields = line.split()
            if not fields:
                continue
            if fields[0] == "1":
                values = np.array(fields[2:14], dtype=float)
                child = " ".join(fields[14:]).lower().replace("\\", "/")
                ref_color = int(fields[1], 0)
                cs, cc = self.edges(child)
                if len(cs):
                    segs.append(cs @ values[3:].reshape(3, 3).T + values[:3])
                    if ref_color != 16:
                        cc = np.where(cc == 24, -(ref_color + 1000), np.where(cc == 16, ref_color, cc))
                    cols.append(cc)
            elif fields[0] == "2" and len(fields) >= 8:
                segs.append(np.array(fields[2:8], dtype=float).reshape(1, 2, 3))
                cols.append(np.array([int(fields[1], 0)], dtype=int))
        if not segs:
            return np.empty((0, 2, 3)), np.empty(0, dtype=int)
        return np.concatenate(segs), np.concatenate(cols)

    @lru_cache(maxsize=None)
    def bounds(self, part):
        faces, _ = self.mesh(part)
        return faces.min(axis=(0, 1)), faces.max(axis=(0, 1))

    @lru_cache(maxsize=None)
    def smooth_shell_normals(self, part):
        """Shade the molded nose smoothly while retaining its mesh and hard edges."""
        if part != "7256.dat":
            return None
        triangles, _ = self.mesh(part)
        normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = np.divide(normals, lengths, out=np.zeros_like(normals), where=lengths > 0)
        _, vertex_ids = np.unique(triangles.reshape(-1, 3).round(3), axis=0, return_inverse=True)
        vertex_ids = vertex_ids.reshape(-1, 3)
        neighbors = {}
        for i, ids in enumerate(vertex_ids):
            for vertex_id in ids:
                neighbors.setdefault(vertex_id, []).append(i)

        smoothed = np.repeat(normals[:, None, :], 3, axis=1)
        crease = np.cos(np.deg2rad(40))
        for i, ids in enumerate(vertex_ids):
            for j, vertex_id in enumerate(ids):
                nearby = normals[neighbors[vertex_id]]
                similar = (nearby @ normals[i]) >= crease
                normal = nearby[similar].sum(axis=0)
                length = np.linalg.norm(normal)
                if length > 0:
                    smoothed[i, j] = normal / length
        return smoothed

    def references(self, part, feature, p=O, r=I, trail=()):
        """Yield all references whose basename matches, with composed placements."""
        for record in self.records(part):
            if not isinstance(record, Reference):
                continue
            child_p = p + r @ record.p
            child_r = r @ record.r
            child_trail = (*trail, record.part)
            if feature(record.part):
                yield child_p, child_r, child_trail
            else:
                yield from self.references(record.part, feature, child_p, child_r, child_trail)
