import * as T from "three";
import { ConvexGeometry } from "three/examples/jsm/geometries/ConvexGeometry.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { OBJLoader } from "three/examples/jsm/loaders/OBJLoader.js";
import { clampChamfer, type Design, type MeshUpload, type Surface } from "./model";

const blueDeep = new T.Color("#1d4ed8");
const blueMid = new T.Color("#93c5fd");
const neutral = new T.Color("#f1f5f9");
const redMid = new T.Color("#fca5a5");
const redDeep = new T.Color("#dc2626");

const mix = T.MathUtils.lerp;
const smooth = T.MathUtils.smoothstep;

/** Convert backend (x, y, z) Z-up coordinates to Three.js (x, z, -y) Y-up coordinates. */
export function solverToThree(p: [number, number, number]): T.Vector3 {
  return new T.Vector3(p[0], p[2], -p[1]);
}

/** Perceptually balanced diverging RdBu CFD scale centered at 0 kPa (blue = push, red = suction). */
function pressureColor(
  pressure: number,
  compressionMax: number,
  suctionMax: number,
  target: T.Color,
): T.Color {
  const k = pressure / (pressure < 0 ? suctionMax : compressionMax);
  if (k >= 0) {
    return k < 0.45
      ? target.copy(neutral).lerp(blueMid, k / 0.45)
      : target.copy(blueMid).lerp(blueDeep, Math.min(1, (k - 0.45) / 0.55));
  }
  const a = -k;
  return a < 0.45
    ? target.copy(neutral).lerp(redMid, a / 0.45)
    : target.copy(redMid).lerp(redDeep, Math.min(1, (a - 0.45) / 0.55));
}

/** Match backend/geometry.py::_stilt_positions in Three.js Y-up (x, y, z=-solver_y). */
export function stiltPositions(b: Design): Array<[number, number]> {
  const hx = b.depth * 0.25;
  const hy = b.width * 0.25;
  if (b.stilt_count === 4) {
    return [
      [-hx, -hy],
      [-hx, hy],
      [hx, -hy],
      [hx, hy],
    ];
  }
  const nx = Math.max(2, Math.round(Math.sqrt((b.stilt_count * b.depth) / b.width)));
  const ny = Math.max(2, Math.ceil(b.stilt_count / nx));
  const out: Array<[number, number]> = [];
  for (let i = 0; i < nx; i++) {
    const px = nx === 1 ? 0 : -b.depth * 0.35 + (i / (nx - 1)) * (b.depth * 0.7);
    for (let j = 0; j < ny; j++) {
      const py = ny === 1 ? 0 : -b.width * 0.35 + (j / (ny - 1)) * (b.width * 0.7);
      out.push([px, -py]);
      if (out.length >= b.stilt_count) return out;
    }
  }
  return out;
}

export function columnWidth(b: Design): number {
  return Math.min(0.5, 0.08 * Math.min(b.width, b.depth));
}

function paintIdw(
  v: T.Vector3,
  samples: Array<{ pos: T.Vector3; p: number; isRoof: boolean }>,
  isRoof: boolean,
  compressionMax: number,
  suctionMax: number,
  out: T.Color,
): T.Color {
  let wSum = 0;
  let pSum = 0;
  for (const s of samples) {
    const distSq = v.distanceToSquared(s.pos);
    const roofBias = s.isRoof === isRoof ? 1.0 : 0.12;
    const w = roofBias / Math.pow(distSq + 1.5, 1.35);
    wSum += w;
    pSum += w * s.p;
  }
  const p = wSum > 1e-9 ? pSum / wSum : 0;
  return pressureColor(p, compressionMax, suctionMax, out);
}

/** Build parametric building BufferGeometry painted directly from 360-degree backend surface pressures. */
export function buildingGeometry(b: Design, surfaces: Surface[], angleDeg = 0): T.BufferGeometry {
  const c = clampChamfer(b);
  const half = b.depth / 2;
  const span = b.width / 2;
  const s = 1 - b.taper_ratio;
  const floor = b.stilt_height;
  const eave = floor + b.height;
  const effPitch = b.roof_type === "flat" || b.roof_type === "flat_parapet" ? 0 : b.roof_pitch;
  const rise = Math.tan((effPitch * Math.PI) / 180) * half * s;

  const points: T.Vector3[] = [];
  for (const i of [-1, 1]) {
    for (const j of [-1, 1]) {
      for (const [x, z] of [
        [half - c, span],
        [half, span - c],
      ]) {
        points.push(new T.Vector3(i * x, floor, j * z), new T.Vector3(i * x * s, eave, j * z * s));
      }
    }
  }
  if (rise > 0) {
    if (b.roof_type === "hip") {
      const ridgeHalf = Math.max(0, span * s - half * s);
      if (ridgeHalf < 1e-5) {
        points.push(new T.Vector3(0, eave + rise, 0));
      } else {
        points.push(new T.Vector3(0, eave + rise, -ridgeHalf), new T.Vector3(0, eave + rise, ridgeHalf));
      }
    } else {
      points.push(new T.Vector3(0, eave + rise, -span * s), new T.Vector3(0, eave + rise, span * s));
    }
  }

  const hull = new ConvexGeometry(points);
  const pMap = Object.fromEntries(surfaces.map((row) => [row.zone, row.pressure_kpa]));
  const compression = Math.max(0.55, ...surfaces.map((row) => row.pressure_kpa));
  const suction = Math.max(0.55, ...surfaces.map((row) => -row.pressure_kpa));
  const strip = Math.max(0.1 * b.width, c);
  const color = new T.Color();

  // Precompute local wind direction in solver frame (+x rotated by angleDeg).
  const rad = (angleDeg * Math.PI) / 180;
  const cosA = Math.cos(rad);
  const sinA = Math.sin(rad);

  const idwSamples = surfaces.map((row) => ({
    pos: solverToThree(row.point_m),
    p: row.pressure_kpa,
    isRoof: row.zone.startsWith("roof"),
  }));

  function paint(v: T.Vector3, n: T.Vector3, roof: boolean): T.Color {
    if (!surfaces.length || n.y < -0.5) return color.set("#cbd5e1");
    const t = T.MathUtils.clamp((v.y - floor) / b.height, 0, 1);
    const scale = 1 - t * b.taper_ratio;
    const dx = half * scale - Math.abs(v.x);
    const dz = span * scale - Math.abs(v.z);
    const corner = 1 - smooth(Math.max(dx, dz), strip * 0.42, strip * 1.6);

    // Express normal & position in wind-aligned coordinates (solver x' along wind).
    const sx = v.x;
    const sy = -v.z;
    const snx = n.x;
    const sny = -n.z;
    const nDotWind = snx * cosA + sny * sinA;
    const proj = sx * cosA + sy * sinA;
    const maxProj = Math.abs(half * scale * cosA) + Math.abs(span * scale * sinA);
    const run = maxProj > 1e-6 ? (proj + maxProj) / (2 * maxProj) : 0.5;

    let pressure: number;
    if (roof) {
      const interior = pMap.roof_interior ?? pMap.roof_edge ?? 0;
      const field = mix(pMap.roof_edge ?? interior, interior, smooth(run, 0.1, 0.55));
      pressure = mix(
        mix(field, pMap.roof_leeward ?? interior, smooth(run, 0.55, 0.94)),
        pMap.roof_corner ?? field,
        corner,
      );
      if (idwSamples.length) {
        const local = new T.Color();
        paintIdw(v, idwSamples, true, compression, suction, local);
        pressureColor(pressure, compression, suction, color);
        return color.lerp(local, 0.35);
      }
    } else if (nDotWind < -0.5) {
      pressure = (pMap.windward ?? 0) * (0.78 + 0.22 * t);
    } else {
      const field = nDotWind > 0.5 ? pMap.leeward : pMap.side;
      pressure = mix(field ?? 0, pMap.wall_corner ?? field ?? 0, corner);
    }
    return pressureColor(pressure, compression, suction, color);
  }

  const pos = hull.getAttribute("position");
  const vertices: number[] = [];
  const colors: number[] = [];
  const indices: number[] = [];
  const divisions = 14;
  const a = new T.Vector3();
  const d = new T.Vector3();
  const e = new T.Vector3();
  const normal = new T.Vector3();

  for (let f = 0; f < pos.count; f += 3) {
    a.fromBufferAttribute(pos, f);
    d.fromBufferAttribute(pos, f + 1);
    e.fromBufferAttribute(pos, f + 2);
    T.Triangle.getNormal(a, d, e, normal);
    const roof = normal.y > 0.1 && Math.min(a.y, d.y, e.y) >= eave - 1e-4;
    for (let i = 0; i <= divisions; i++) {
      for (let j = 0; j <= divisions - i; j++) {
        const v = a
          .clone()
          .multiplyScalar(1 - (i + j) / divisions)
          .addScaledVector(d, i / divisions)
          .addScaledVector(e, j / divisions);
        const index = vertices.length / 3;
        const next = index + divisions - i + 1;
        vertices.push(v.x, v.y, v.z);
        const rgb = paint(v, normal, roof);
        colors.push(rgb.r, rgb.g, rgb.b);
        if (i + j < divisions) indices.push(index, next, index + 1);
        if (i + j < divisions - 1) indices.push(index + 1, next, next + 1);
      }
    }
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.Float32BufferAttribute(vertices, 3));
  geometry.setAttribute("color", new T.Float32BufferAttribute(colors, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  hull.dispose();
  return geometry;
}

function base64ToBytes(b64: string): Uint8Array {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

/** Parse an uploaded STL or OBJ file into Three.js Y-up geometry aligned to backend load_mesh, painted via IDW. */
export function uploadedMeshGeometry(
  upload: MeshUpload,
  surfaces: Surface[],
): { geometry: T.BufferGeometry; extents: [number, number, number] } {
  const bytes = base64ToBytes(upload.data_base64);
  let raw: T.BufferGeometry;

  if (upload.format === "stl") {
    raw = new STLLoader().parse(bytes.buffer as ArrayBuffer);
  } else {
    const text = new TextDecoder().decode(bytes);
    const obj = new OBJLoader().parse(text);
    const posList: number[] = [];
    obj.traverse((child) => {
      if (child instanceof T.Mesh && child.geometry instanceof T.BufferGeometry) {
        const g = child.geometry.index ? child.geometry.toNonIndexed() : child.geometry;
        const attr = g.getAttribute("position");
        if (attr) {
          for (let i = 0; i < attr.count; i++) {
            posList.push(attr.getX(i), attr.getY(i), attr.getZ(i));
          }
        }
        if (g !== child.geometry) g.dispose();
      }
    });
    raw = new T.BufferGeometry();
    raw.setAttribute("position", new T.Float32BufferAttribute(posList, 3));
  }

  // Convert Z-up (x, y, z) to Y-up (x, z, -y), center X/Z at 0, place lowest Y at 0.
  const pos = raw.getAttribute("position");
  const outPos = new Float32Array(pos.count * 3);
  let minX = Infinity, maxX = -Infinity;
  let minY = Infinity, maxY = -Infinity;
  let minZ = Infinity, maxZ = -Infinity;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getZ(i);
    const z = -pos.getY(i);
    outPos[i * 3] = x;
    outPos[i * 3 + 1] = y;
    outPos[i * 3 + 2] = z;
    if (x < minX) minX = x; if (x > maxX) maxX = x;
    if (y < minY) minY = y; if (y > maxY) maxY = y;
    if (z < minZ) minZ = z; if (z > maxZ) maxZ = z;
  }
  const cx = (minX + maxX) / 2;
  const cz = (minZ + maxZ) / 2;
  for (let i = 0; i < pos.count; i++) {
    outPos[i * 3] -= cx;
    outPos[i * 3 + 1] -= minY;
    outPos[i * 3 + 2] -= cz;
  }

  raw.dispose();
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.Float32BufferAttribute(outPos, 3));
  geometry.computeVertexNormals();

  const normals = geometry.getAttribute("normal");
  const colors = new Float32Array(pos.count * 3);
  const compression = Math.max(0.55, ...surfaces.map((row) => row.pressure_kpa));
  const suction = Math.max(0.55, ...surfaces.map((row) => -row.pressure_kpa));
  const idwSamples = surfaces.map((row) => ({
    pos: solverToThree(row.point_m),
    p: row.pressure_kpa,
    isRoof: row.zone.startsWith("roof"),
  }));
  const v = new T.Vector3();
  const col = new T.Color();
  for (let i = 0; i < pos.count; i++) {
    if (!idwSamples.length) {
      col.set("#7a95b0");
    } else {
      v.set(outPos[i * 3], outPos[i * 3 + 1], outPos[i * 3 + 2]);
      const isRoof = normals.getY(i) >= 0.49;
      paintIdw(v, idwSamples, isRoof, compression, suction, col);
    }
    colors[i * 3] = col.r;
    colors[i * 3 + 1] = col.g;
    colors[i * 3 + 2] = col.b;
  }
  geometry.setAttribute("color", new T.Float32BufferAttribute(colors, 3));
  return {
    geometry,
    extents: [Math.max(1, maxX - minX), Math.max(1, maxY - minY), Math.max(1, maxZ - minZ)],
  };
}
