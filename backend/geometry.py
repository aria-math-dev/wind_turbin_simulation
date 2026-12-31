from base64 import b64decode
from io import BytesIO
from typing import Literal

import numpy as np
import trimesh
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.spatial import ConvexHull


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Building(Inputs):
    width: float = Field(20, ge=1, le=500)
    depth: float = Field(16, ge=1, le=500)
    height: float = Field(12, ge=1, le=500)
    corner_chamfer: float = Field(0, ge=0)
    taper_ratio: float = Field(0, ge=0, le=0.45)
    roof_pitch: float = Field(0, ge=0, le=60)
    roof_type: Literal["flat", "flat_parapet", "gable", "hip"] = "gable"
    stilt_height: float = Field(0, ge=0, le=30)
    stilt_shape: Literal["square", "circular"] = "square"
    stilt_count: int = Field(4, ge=2, le=64)
    dead_load_kpa: float | None = Field(None, gt=0, le=100)

    @model_validator(mode="after")
    def check_chamfer(self):
        if self.corner_chamfer >= min(self.width, self.depth) / 2:
            raise ValueError("Chamfer must be below half the smaller plan dimension")
        return self

    @property
    def column_width(self):
        return min(0.5, 0.08 * min(self.width, self.depth))


class Upload(Inputs):
    format: Literal["stl", "obj"]
    data_base64: str = Field(min_length=1, max_length=2_000_000)


def rotate_mesh_z(mesh: trimesh.Trimesh, angle_deg: float) -> trimesh.Trimesh:
    """Return a copy of mesh rotated around the vertical Z axis by angle_deg."""
    rad = np.radians(angle_deg)
    if abs(rad) < 1e-12:
        return mesh.copy()
    rot = np.eye(4)
    c, s = float(np.cos(rad)), float(np.sin(rad))
    rot[0, 0], rot[0, 1] = c, -s
    rot[1, 0], rot[1, 1] = s, c
    rotated = mesh.copy()
    rotated.apply_transform(rot)
    return rotated


def _stilt_positions(b: Building) -> list[tuple[float, float]]:
    """Distribute stilt_count columns symmetrically across the building footprint."""
    hx, hy = b.depth * 0.25, b.width * 0.25
    if b.stilt_count == 4:
        return [(i * hx, j * hy) for i in (-1, 1) for j in (-1, 1)]
    nx = max(2, int(round(np.sqrt(b.stilt_count * b.depth / b.width))))
    ny = max(2, int(np.ceil(b.stilt_count / nx)))
    xs = np.linspace(-b.depth * 0.35, b.depth * 0.35, nx)
    ys = np.linspace(-b.width * 0.35, b.width * 0.35, ny)
    coords = [(float(px), float(py)) for px in xs for py in ys]
    return coords[: b.stilt_count]


def generate_mesh(b: Building):
    x, y, c = b.depth / 2, b.width / 2, b.corner_chamfer
    plan = np.array([(i * a, j * d) for i in (-1, 1) for j in (-1, 1)
                     for a, d in ((x - c, y), (x, y - c))])
    scale, base = 1 - b.taper_ratio, b.stilt_height
    eave = base + b.height
    effective_pitch = 0.0 if b.roof_type in ("flat", "flat_parapet") else b.roof_pitch
    rise = x * scale * np.tan(np.radians(effective_pitch))
    if b.roof_type == "hip" and effective_pitch > 0:
        ridge_half_y = max(0.0, y * scale - x * scale)
        ridge = [[0.0, -ridge_half_y, eave + rise], [0.0, ridge_half_y, eave + rise]]
        if ridge_half_y < 1e-6:
            ridge = [[0.0, 0.0, eave + rise]]
    else:
        ridge = [[0.0, j * y * scale, eave + rise] for j in (-1, 1)]
    points = np.vstack([np.column_stack([plan, np.full(8, base)]),
                        np.column_stack([plan * scale, np.full(8, eave)]),
                        ridge])
    hull = ConvexHull(points)
    faces = hull.simplices.copy()
    a, d, e = points[faces].transpose(1, 0, 2)
    flip = np.sum(np.cross(d - a, e - a) * hull.equations[:, :3], axis=1) < 0
    faces[flip] = faces[flip, ::-1]
    body = trimesh.Trimesh(points, faces)
    body.remove_unreferenced_vertices()
    if not base:
        return body
    parts = [body]
    for px, py in _stilt_positions(b):
        if b.stilt_shape == "circular":
            leg = trimesh.creation.cylinder(radius=b.column_width / 2, height=base, sections=16)
        else:
            leg = trimesh.creation.box([b.column_width, b.column_width, base])
        leg.apply_translation([px, py, base / 2])
        parts.append(leg)
    return trimesh.util.concatenate(parts)


def load_mesh(upload: Upload):
    try:
        data = b64decode(upload.data_base64, validate=True)
        if len(data) > 1_400_000:
            raise ValueError("Upload exceeds 1.4 MB")
        mesh = trimesh.load_mesh(BytesIO(data), file_type=upload.format,
                                 skip_materials=True, resolver=None)
        if not 4 <= len(mesh.faces) <= 5000 or not np.isfinite(mesh.vertices).all():
            raise ValueError
        mesh.fix_normals(multibody=True)
        if not mesh.is_volume or np.any(mesh.extents < 1) or np.any(mesh.extents > 500):
            raise ValueError
        mesh.apply_translation([-mesh.bounds[:, 0].mean(), -mesh.bounds[:, 1].mean(),
                                -mesh.bounds[0, 2]])
        depth, width, height = mesh.extents
        return mesh, Building(width=width, depth=depth, height=height)
    except Exception as exc:
        raise ValueError("Expected a closed STL/OBJ in metres, 1–500 m, up to 5000 faces") from exc


def solid_grid(mesh, x, y, z):
    # Odd/even ray intersections along x. Offset rays off shared edges.
    y = y + 1.37e-8 * np.ptp(y)
    z = z + 2.71e-8 * np.ptp(z)
    hits = np.zeros((len(x) + 1, len(y), len(z)), dtype=bool)
    for a, b, c in mesh.triangles:
        u, v = b - a, c - a
        det = u[1] * v[2] - u[2] * v[1]
        if abs(det) < 1e-12:
            continue
        j = np.flatnonzero((y >= min(a[1], b[1], c[1])) & (y <= max(a[1], b[1], c[1])))
        k = np.flatnonzero((z >= min(a[2], b[2], c[2])) & (z <= max(a[2], b[2], c[2])))
        if not j.size or not k.size:
            continue
        dy, dz = y[j, None] - a[1], z[k] - a[2]
        s, t = (dy * v[2] - dz * v[1]) / det, (dz * u[1] - dy * u[2]) / det
        p, q = np.nonzero((s >= 0) & (t >= 0) & (s + t <= 1))
        i = np.searchsorted(x, a[0] + s[p, q] * u[0] + t[p, q] * v[0])
        hits[i, j[p], k[q]] ^= True
    return np.cumsum(hits[:-1], axis=0, dtype=np.uint16) % 2 == 1
