import * as T from "three";
import type { Design, Vector } from "./model";

function rotateVec2(x: number, y: number, cosA: number, sinA: number): [number, number] {
  return [x * cosA - y * sinA, x * sinA + y * cosA];
}

/**
 * Generate 3D animated streamlines from Neon's 360-degree rotated velocity vectors.
 * Backend vectors are [x, y, z, u, v, w] in Z-up world coordinates; output is Three.js Y-up.
 */
export function streamlines(rows: Vector[], b: Design, angleDeg = 0, boxExtents?: [number, number, number]) {
  if (!rows.length) {
    const empty = new T.BufferGeometry();
    empty.setAttribute("position", new T.Float32BufferAttribute([], 3));
    empty.setAttribute("phase", new T.Float32BufferAttribute([], 1));
    return empty;
  }

  // Rotate solver world samples back into wind-aligned (+X) frame so grid indexing is exact for any 360-deg angle.
  const rad = (-angleDeg * Math.PI) / 180;
  const cosN = Math.cos(rad);
  const sinN = Math.sin(rad);
  const cosP = Math.cos(-rad);
  const sinP = Math.sin(-rad);

  const localRows: Array<[number, number, number, number, number, number]> = rows.map((r) => {
    const [lx, ly] = rotateVec2(r[0], r[1], cosN, sinN);
    const [lu, lv] = rotateVec2(r[3], r[4], cosN, sinN);
    return [lx, ly, r[2], lu, lv, r[5]];
  });

  // Bucket near-equal coordinates (rounding guards float drift after rotation).
  const roundKey = (v: number) => Math.round(v * 100) / 100;
  const axes = [0, 1, 2].map((k) =>
    [...new Set(localRows.map((row) => roundKey(row[k])))].sort((a, c) => a - c),
  );
  const origin = axes.map((axis) => axis[0]);
  const span = axes.map((axis) => Math.max(1e-4, axis.at(-1)! - axis[0]));
  const count = axes.map((axis) => Math.max(2, axis.length));
  const step = axes.map((_, i) => span[i] / (count[i] - 1));
  const cell = (v: number, i: number) => (v - origin[i]) / step[i];
  const key = (ix: number, iy: number, iz: number) => (ix * 64 + iy) * 64 + iz;

  const nodes = new Map<number, [number, number, number]>();
  for (const r of localRows) {
    const ix = Math.round(cell(r[0], 0));
    const iy = Math.round(cell(r[1], 1));
    const iz = Math.round(cell(r[2], 2));
    nodes.set(key(ix, iy, iz), [r[3], r[4], r[5]]);
  }

  // Trilinear sampler in wind-aligned solver frame (x, y, z).
  const sampleLocal = (lx: number, ly: number, lz: number): T.Vector3 => {
    const cx = T.MathUtils.clamp(cell(lx, 0), 0, count[0] - 1.0001);
    const cy = T.MathUtils.clamp(cell(ly, 1), 0, count[1] - 1.0001);
    const cz = T.MathUtils.clamp(cell(lz, 2), 0, count[2] - 1.0001);
    const ix = Math.floor(cx), iy = Math.floor(cy), iz = Math.floor(cz);
    const fx = cx - ix, fy = cy - iy, fz = cz - iz;
    const vel = new T.Vector3();
    for (let i = 0; i < 2; i++) {
      for (let j = 0; j < 2; j++) {
        for (let k = 0; k < 2; k++) {
          const val = nodes.get(key(ix + i, iy + j, iz + k));
          if (!val) continue;
          const w = (i ? fx : 1 - fx) * (j ? fy : 1 - fy) * (k ? fz : 1 - fz);
          vel.x += val[0] * w;
          vel.y += val[1] * w;
          vel.z += val[2] * w;
        }
      }
    }
    return vel;
  };

  const effDepth = boxExtents ? boxExtents[0] : b.depth;
  const effWidth = boxExtents ? boxExtents[2] : b.width;
  const effHeight = boxExtents ? boxExtents[1] : b.height;
  const base = boxExtents ? 0 : b.stilt_height;
  const top = base + effHeight;

  const positions: number[] = [];
  const phases: number[] = [];
  const random = T.MathUtils.seededRandom;
  random(713);

  const startX = origin[0] + 0.5;
  const ySpan = Math.max(span[1] * 0.85, effWidth * 1.4);
  const zMax = Math.max(origin[2] + span[2] - 0.5, top + 6);
  const marchStep = Math.max(0.45, Math.min(2.5, span[0] / 88));
  const maxSteps = 98;

  for (let line = 0; line < 170; line++) {
    let lx = startX;
    let ly = (random() - 0.5) * ySpan;
    let lz = Math.max(0.6, random() * zMax);
    const phase = random();

    for (let i = 0; i < maxSteps; i++) {
      const v = sampleLocal(lx, ly, lz);
      if (v.lengthSq() < 1e-4) break;
      v.normalize();
      const nx = lx + v.x * marchStep;
      const ny = ly + v.y * marchStep;
      const nz = lz + v.z * marchStep;

      if (nx > origin[0] + span[0] || nz < 0.1 || nz > origin[2] + span[2]) break;

      // Clip against building volume in world coordinates.
      const [wx, wy] = rotateVec2(nx, ny, cosP, sinP);
      const scale = boxExtents
        ? 1
        : 1 - b.taper_ratio * T.MathUtils.clamp((nz - base) / Math.max(1, effHeight), 0, 1);
      const roof = boxExtents
        ? effHeight
        : top + Math.max(0, (effDepth / 2) * scale - Math.abs(wx)) * Math.tan((b.roof_pitch * Math.PI) / 180);
      if (
        Math.abs(wx) < (effDepth / 2) * scale &&
        Math.abs(wy) < (effWidth / 2) * scale &&
        nz < roof &&
        nz > base
      ) {
        break;
      }

      const [wpx, wpy] = rotateVec2(lx, ly, cosP, sinP);
      // Backend (x, y, z) -> Three.js (x, z, -y)
      positions.push(wpx, lz, -wpy, wx, nz, -wy);
      phases.push(phase + i / 32, phase + (i + 1) / 32);
      lx = nx;
      ly = ny;
      lz = nz;
    }
  }

  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("phase", new T.Float32BufferAttribute(phases, 1));
  return geometry;
}
