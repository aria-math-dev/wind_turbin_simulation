import * as T from "three";
import { ConvexGeometry } from "three/examples/jsm/geometries/ConvexGeometry.js";
import { dimensions, type Design, type Surface } from "./model";

const blue = new T.Color("#167aff"), green = new T.Color("#35e6a1");
const red = new T.Color("#ff364c"), amber = new T.Color("#ffc357");
const { width, depth, height } = dimensions;
const mix = T.MathUtils.lerp;
const smooth = T.MathUtils.smoothstep;

// Three uses y-up. The solver's (x,y,z) corresponds to (x,z,-y).
export function buildingGeometry(b: Design, surfaces: Surface[]) {
  const c = b.corner_chamfer, half = depth / 2, span = width / 2;
  const s = 1 - b.taper_ratio, floor = b.stilt_height, eave = floor + height;
  const rise = Math.tan(b.roof_pitch * Math.PI / 180) * half * s;
  const points: T.Vector3[] = [];
  for (const i of [-1, 1]) {
    for (const j of [-1, 1]) {
      for (const [x,z] of [[half - c, span], [half, span - c]]) {
        points.push(new T.Vector3(i*x, floor, j*z), new T.Vector3(i*x*s, eave, j*z*s));
      }
    }
    if (rise > 0) points.push(new T.Vector3(0, eave + rise, i * span * s));
  }
  const hull = new ConvexGeometry(points);
  const p = Object.fromEntries(surfaces.map(row => [row.zone, row.pressure_kpa]));
  const compression = Math.max(0.55, ...surfaces.map(row => row.pressure_kpa));
  const suction = Math.max(0.55, ...surfaces.map(row => -row.pressure_kpa));
  const strip = Math.max(0.1 * width, c);
  const color = new T.Color();

  function paint(v: T.Vector3, n: T.Vector3, roof: boolean) {
    const t = T.MathUtils.clamp((v.y - floor) / height, 0, 1);
    const scale = 1 - t * b.taper_ratio;
    const dx = half * scale - Math.abs(v.x), dz = span * scale - Math.abs(v.z);
    const corner = 1 - smooth(Math.max(dx, dz), strip * 0.42, strip * 1.6);
    const run = (v.x / (half * scale) + 1) / 2;
    let pressure: number;
    if (roof) {
      const interior = p.roof_interior ?? p.roof_edge ?? 0;
      const field = mix(p.roof_edge ?? interior, interior, smooth(run, 0.1, 0.55));
      pressure = mix(mix(field, p.roof_leeward ?? interior, smooth(run, 0.55, 0.94)),
                     p.roof_corner ?? field, corner);
    } else if (n.x < -0.5) {
      pressure = (p.windward ?? 0) * (0.78 + 0.22 * t);
    } else {
      const field = n.x > 0.5 ? p.leeward : p.side;
      pressure = mix(field ?? 0, p.wall_corner ?? field ?? 0, corner);
    }
    if (!surfaces.length || n.y < -0.5) return color.set("#657c93");
    const k = pressure / (pressure < 0 ? suction : compression);
    if (k >= 0) return color.copy(green).lerp(blue, smooth(k, 0.02, 0.98));
    return k > -0.63 ? color.copy(green).lerp(amber, smooth(-k, 0.32, 0.63))
                     : color.copy(amber).lerp(red, smooth(-k, 0.63, 0.88));
  }

  const pos = hull.getAttribute("position");
  const vertices: number[] = [], colors: number[] = [], indices: number[] = [];
  const divisions = 18;
  for (let f = 0; f < pos.count; f += 3) {
    const [a, d, e] = [0,1,2].map(i => new T.Vector3().fromBufferAttribute(pos, f + i));
    const normal = T.Triangle.getNormal(a, d, e, new T.Vector3());
    const roof = normal.y > 0.1 && Math.min(a.y, d.y, e.y) >= eave - 1e-4;
    for (let i = 0; i <= divisions; i++) {
      for (let j = 0; j <= divisions - i; j++) {
        const v = a.clone().multiplyScalar(1 - (i+j)/divisions)
          .addScaledVector(d, i/divisions).addScaledVector(e, j/divisions);
        const index = vertices.length / 3, next = index + divisions - i + 1;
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
