import * as T from "three";
import type { Design, Vector } from "./model";
import { dimensions } from "./model";

// Interpolate the sparse, axis-aligned solver lattice. Missing samples lie in solids.
function sampler(rows: Vector[]) {
  const axes = [0,1,2].map(k => [...new Set(rows.map(row => row[k]))].sort((a,b) => a-b));
  const origin = axes.map(axis => axis[0]);
  const step = axes.map(axis => (axis.at(-1)! - axis[0]) / (axis.length - 1));
  const index = (x: number, y: number, z: number) => (x*64 + y)*64 + z;
  const nodes = new Map<number, Vector>();
  const cell = (v: number, i: number) => (v-origin[i])/step[i];
  for (const r of rows) {
    const [x,y,z] = [0,1,2].map(i => Math.round(cell(r[i],i)));
    nodes.set(index(x,y,z), r);
  }
  return (point: T.Vector3) => {
    const coords = [point.x, -point.z, point.y].map((v,i) =>
      T.MathUtils.clamp(cell(v,i), 0, axes[i].length-1.00001));
    const [x,y,z] = coords.map(Math.floor);
    const [a,b,c] = coords.map(v => v-Math.floor(v));
    const vel = new T.Vector3();
    for (let i=0;i<2;i++) for (let j=0;j<2;j++) for (let k=0;k<2;k++) {
      const r = nodes.get(index(x+i,y+j,z+k));
      if (!r) continue;
      const w = (i?a:1-a)*(j?b:1-b)*(k?c:1-c);
      vel.x += r[3]*w; vel.y += r[5]*w; vel.z -= r[4]*w;
    }
    return vel;
  };
}

export function streamlines(rows: Vector[], b: Design) {
  const sample = sampler(rows);
  const positions: number[] = [], phases: number[] = [];
  const top = b.stilt_height + dimensions.height;
  const random = T.MathUtils.seededRandom;
  random(713);
  for (let line=0; line<150; line++) {
    const p = new T.Vector3(-32, 1.5 + random()*(top+8), (random()-0.5)*42);
    const phase = random();
    for (let i=0; i<104; i++) {
      const velocity = sample(p);
      if (velocity.lengthSq() < 0.00001) break;
      const next = p.clone().addScaledVector(velocity.normalize(), 0.65);
      const scale = 1 - b.taper_ratio*T.MathUtils.clamp((next.y-b.stilt_height)/dimensions.height,0,1);
      const roof = top + Math.max(0, 8*scale-Math.abs(next.x))*Math.tan(b.roof_pitch*Math.PI/180);
      if (Math.abs(next.x)<8*scale && Math.abs(next.z)<10*scale &&
          next.y < roof && next.y > b.stilt_height) break;
      positions.push(p.x,p.y,p.z,next.x,next.y,next.z);
      phases.push(phase+i/34,phase+(i+1)/34);
      p.copy(next);
    }
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.Float32BufferAttribute(positions,3));
  geometry.setAttribute("phase", new T.Float32BufferAttribute(phases,1));
  return geometry;
}
