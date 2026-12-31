"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Edges, OrbitControls } from "@react-three/drei";
import { useEffect, useMemo, useRef } from "react";
import * as T from "three";
import type { OrbitControls as Controls } from "three-stdlib";
import {
  buildingGeometry,
  columnWidth,
  solverToThree,
  stiltPositions,
  uploadedMeshGeometry,
} from "@/lib/building";
import { streamlines } from "@/lib/flow";
import {
  clampChamfer,
  type Design,
  type Failure,
  type Hazard,
  type MeshUpload,
  type Result,
  type Surface,
  type Vector,
} from "@/lib/model";

const emptySurfaces: Surface[] = [];
const emptyFailures: Failure[] = [];

type Props = {
  design: Design;
  hazard: Hazard;
  result?: Result;
  upload?: MeshUpload | null;
  paused: boolean;
  heat: boolean;
  wind: boolean;
  water: boolean;
  forces: boolean;
  resetId: number;
};

function Facade({ design }: { design: Design }) {
  const lines = useMemo(() => {
    const { width, depth, height } = design;
    const chamfer = clampChamfer(design);
    const coords: number[] = [];
    const point = (side: number, t: number, u: number) => {
      const scale = 1 - t * design.taper_ratio;
      const x = depth / 2;
      const z = width / 2;
      const sign = side < 2 ? 1 : -1;
      const a = side % 2 ? u * (x - chamfer) : sign * (x + 0.02);
      const d = side % 2 ? sign * (z + 0.02) : u * (z - chamfer);
      return [a * scale, design.stilt_height + height * t, d * scale];
    };
    for (let side = 0; side < 4; side++) {
      for (let j = 0; j <= 4; j++) coords.push(...point(side, j / 4, -1), ...point(side, j / 4, 1));
      for (let i = -3; i <= 3; i++) coords.push(...point(side, 0, i / 4), ...point(side, 1, i / 4));
    }
    return new Float32Array(coords);
  }, [design]);
  return (
    <lineSegments>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[lines, 3]} />
      </bufferGeometry>
      <lineBasicMaterial color="#334155" transparent opacity={0.16} />
    </lineSegments>
  );
}

function ParametricBuilding({
  design,
  surfaces,
  angleDeg,
  heat,
}: {
  design: Design;
  surfaces: Surface[];
  angleDeg: number;
  heat: boolean;
}) {
  const shape = useMemo(
    () => buildingGeometry(design, surfaces, angleDeg),
    [design, surfaces, angleDeg],
  );
  useEffect(() => () => shape.dispose(), [shape]);
  const cols = useMemo(() => stiltPositions(design), [design]);
  const colW = columnWidth(design);

  return (
    <group>
      <mesh geometry={shape} castShadow receiveShadow>
        <meshStandardMaterial
          key={String(heat)}
          vertexColors={heat}
          color={heat ? "#ffffff" : "#d8dee7"}
          roughness={0.82}
          metalness={0.04}
          side={T.DoubleSide}
        />
        <Edges key={shape.uuid} threshold={12} color="#1e293b" transparent opacity={0.34} />
      </mesh>
      <Facade design={design} />
      {design.stilt_height > 0 &&
        cols.map(([x, z], idx) => (
          <mesh key={idx} position={[x, design.stilt_height / 2, z]} castShadow receiveShadow>
            {design.stilt_shape === "circular" ? (
              <cylinderGeometry args={[colW / 2, colW / 2, design.stilt_height, 16]} />
            ) : (
              <boxGeometry args={[colW, design.stilt_height, colW]} />
            )}
            <meshStandardMaterial color="#94a3b8" roughness={0.78} />
          </mesh>
        ))}
    </group>
  );
}

function UploadedBuilding({ parsed, heat }: {
  parsed: ReturnType<typeof uploadedMeshGeometry>;
  heat: boolean;
}) {
  return (
    <mesh geometry={parsed.geometry} castShadow receiveShadow>
      <meshStandardMaterial
        key={String(heat)}
        vertexColors={heat}
        color={heat ? "#ffffff" : "#d8dee7"}
        roughness={0.82}
        metalness={0.04}
        side={T.DoubleSide}
      />
      <Edges key={parsed.geometry.uuid} threshold={16} color="#1e293b" transparent opacity={0.32} />
    </mesh>
  );
}

function WindField({
  rows,
  design,
  angleDeg,
  speed,
  paused,
  extents,
}: {
  rows: Vector[];
  design: Design;
  angleDeg: number;
  speed: number;
  paused: boolean;
  extents?: [number, number, number];
}) {
  const lines = useMemo(
    () => streamlines(rows, design, angleDeg, extents),
    [rows, design, angleDeg, extents],
  );
  useEffect(() => () => lines.dispose(), [lines]);
  const uniforms = useMemo(
    () => ({
      offset: { value: 0 },
      rad: { value: (angleDeg * Math.PI) / 180 },
      radius: { value: Math.max(design.width, design.depth, extents?.[0] ?? 0, extents?.[2] ?? 0) * 1.4 },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );
  useEffect(() => {
    uniforms.rad.value = (angleDeg * Math.PI) / 180;
    uniforms.radius.value = Math.max(
      26,
      Math.max(design.width, design.depth, extents?.[0] ?? 0, extents?.[2] ?? 0) * 1.5,
    );
  }, [angleDeg, design.width, design.depth, extents, uniforms]);
  useFrame((_, dt) => {
    if (!paused) uniforms.offset.value += (Math.min(dt, 0.06) * Math.max(10, speed)) / 280;
  });

  return (
    <lineSegments geometry={lines}>
      <shaderMaterial
        transparent
        depthWrite={false}
        uniforms={uniforms}
        vertexShader={`
          attribute float phase;
          uniform float rad;
          uniform float radius;
          varying float t;
          varying float fade;
          void main() {
            t = phase;
            vec2 xz = vec2(position.x, -position.z);
            float along = abs(xz.x * cos(rad) + xz.y * sin(rad));
            fade = 1.0 - smoothstep(radius * 0.65, radius * 1.25, along);
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `}
        fragmentShader={`
          uniform float offset;
          varying float t;
          varying float fade;
          void main() {
            float tail = fract(t - offset);
            float pulse = pow(tail, 5.0);
            vec3 base = vec3(0.14, 0.34, 0.68);
            vec3 tip = vec3(0.02, 0.52, 0.78);
            float a = (0.14 + 0.58 * pulse + 0.18 * step(0.96, tail)) * fade;
            gl_FragColor = vec4(mix(base, tip, pulse), a);
          }
        `}
      />
    </lineSegments>
  );
}

/** Real 2D shallow-water surge run-up mesh driven directly by backend surge.grid.depth_m. */
function SurgeSurface({
  result,
  incidentDepth,
  paused,
}: {
  result?: Result;
  incidentDepth: number;
  paused: boolean;
}) {
  const grid = result?.surge.grid;
  const angleRad = ((grid?.angle_deg ?? result?.surge.angle_deg ?? 0) * Math.PI) / 180;
  const geometry = useMemo(() => {
    if (!grid || !grid.x_m.length || !grid.y_m.length || !grid.depth_m.length) return null;
    const nx = grid.x_m.length;
    const ny = grid.y_m.length;
    const cosA = Math.cos(angleRad);
    const sinA = Math.sin(angleRad);
    const positions = new Float32Array(nx * ny * 3);
    const colors = new Float32Array(nx * ny * 3);
    const indices: number[] = [];

    const maxD = Math.max(incidentDepth * 1.25, grid.max_depth_m, 0.5);
    const deep = new T.Color("#075985");
    const mid = new T.Color("#0284c7");
    const crest = new T.Color("#bae6fd");
    const col = new T.Color();

    for (let i = 0; i < nx; i++) {
      const lx = grid.x_m[i];
      for (let j = 0; j < ny; j++) {
        const ly = grid.y_m[j];
        const d = grid.depth_m[i]?.[j] ?? 0;
        const wx = lx * cosA - ly * sinA;
        const wy = lx * sinA + ly * cosA;
        const idx = i * ny + j;
        positions[idx * 3] = wx;
        positions[idx * 3 + 1] = d;
        positions[idx * 3 + 2] = -wy;

        const norm = T.MathUtils.clamp(d / maxD, 0, 1);
        if (norm < 0.65) {
          col.copy(deep).lerp(mid, norm / 0.65);
        } else {
          col.copy(mid).lerp(crest, (norm - 0.65) / 0.35);
        }
        colors[idx * 3] = col.r;
        colors[idx * 3 + 1] = col.g;
        colors[idx * 3 + 2] = col.b;
      }
    }
    for (let i = 0; i < nx - 1; i++) {
      for (let j = 0; j < ny - 1; j++) {
        const d00 = grid.depth_m[i]?.[j] ?? 0;
        const d10 = grid.depth_m[i + 1]?.[j] ?? 0;
        const d01 = grid.depth_m[i]?.[j + 1] ?? 0;
        const d11 = grid.depth_m[i + 1]?.[j + 1] ?? 0;
        if (d00 < 0.02 && d10 < 0.02 && d01 < 0.02 && d11 < 0.02) continue;
        const a = i * ny + j;
        const b = (i + 1) * ny + j;
        const c = i * ny + (j + 1);
        const e = (i + 1) * ny + (j + 1);
        indices.push(a, b, c, b, e, c);
      }
    }
    const geo = new T.BufferGeometry();
    geo.setAttribute("position", new T.BufferAttribute(positions, 3));
    geo.setAttribute("color", new T.BufferAttribute(colors, 3));
    geo.setIndex(indices);
    geo.computeVertexNormals();
    return geo;
  }, [grid, angleRad, incidentDepth]);

  useEffect(() => () => geometry?.dispose(), [geometry]);

  const uniforms = useMemo(() => ({ time: { value: 0 } }), []);
  useFrame((_, dt) => {
    if (!paused) uniforms.time.value += Math.min(dt, 0.05);
  });

  if (!geometry) return null;

  return (
    <group>
      <mesh geometry={geometry}>
        <meshStandardMaterial
          vertexColors
          transparent
          opacity={0.62}
          roughness={0.28}
          metalness={0.08}
          side={T.DoubleSide}
        />
      </mesh>
      <mesh position={[0, Math.max(0.02, incidentDepth - 0.03), 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[280, 280, 48, 48]} />
        <shaderMaterial
          transparent
          depthWrite={false}
          uniforms={uniforms}
          vertexShader={`
            uniform float time;
            varying vec2 p;
            void main() {
              p = position.xy;
              float h = 0.02 * sin(p.x * 0.6 - time * 1.2) + 0.015 * sin(p.y * 0.9 + time);
              gl_Position = projectionMatrix * modelViewMatrix * vec4(p, h, 1.0);
            }
          `}
          fragmentShader={`
            varying vec2 p;
            void main() {
              float fade = 1.0 - smoothstep(26.0, 110.0, length(p));
              gl_FragColor = vec4(0.05, 0.45, 0.72, 0.20 * fade);
            }
          `}
        />
      </mesh>
    </group>
  );
}

/** Ground-plane CAD azimuth compass ring + clean directional chevron + critical zone pins. */
function CompassAndZoneOverlays({
  result,
  design,
  hazard,
}: {
  result?: Result;
  design: Design;
  hazard: Hazard;
}) {
  const radius = Math.max(design.width, design.depth, 16) * 0.88 + 4;
  const angleRad = ((result?.wind.angle_deg ?? hazard.angle) * Math.PI) / 180;

  const ringPoints = useMemo(() => {
    const pts: number[] = [];
    const segs = 96;
    for (let i = 0; i < segs; i++) {
      const a0 = (i / segs) * Math.PI * 2;
      const a1 = ((i + 1) / segs) * Math.PI * 2;
      pts.push(
        Math.cos(a0) * radius, 0.04, -Math.sin(a0) * radius,
        Math.cos(a1) * radius, 0.04, -Math.sin(a1) * radius,
      );
    }
    // Cardinal tick marks every 45 deg
    for (let deg = 0; deg < 360; deg += 45) {
      const a = (deg * Math.PI) / 180;
      const tick = deg % 90 === 0 ? 1.5 : 0.75;
      pts.push(
        Math.cos(a) * radius, 0.04, -Math.sin(a) * radius,
        Math.cos(a) * (radius + tick), 0.04, -Math.sin(a) * (radius + tick),
      );
    }
    return new Float32Array(pts);
  }, [radius]);

  // Approach chevron positioned upwind at -(radius + 2.5), pointing inward toward building.
  const pointerPos: [number, number, number] = [
    -Math.cos(angleRad) * (radius + 2.2),
    0.08,
    Math.sin(angleRad) * (radius + 2.2),
  ];

  const pins = useMemo(
    () =>
      (result?.risk.critical_zones ?? emptyFailures)
        .filter((z) => Array.isArray(z.point_m) && z.point_m.length === 3)
        .slice(0, 6)
        .map((z) => ({
          key: z.zone,
          pos: solverToThree(z.point_m!),
          color: z.severity === "ultimate" ? "#dc2626" : "#d97706",
        })),
    [result?.risk.critical_zones],
  );

  return (
    <group>
      <lineSegments>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[ringPoints, 3]} />
        </bufferGeometry>
        <lineBasicMaterial color="#64748b" transparent opacity={0.55} />
      </lineSegments>

      {/* Directional wind approach pointer on the ground plane */}
      <group position={pointerPos} rotation={[0, angleRad - Math.PI / 2, 0]}>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <coneGeometry args={[0.9, 2.6, 4]} />
          <meshStandardMaterial color="#1d4ed8" roughness={0.5} />
        </mesh>
      </group>

      {/* Pinpoint critical zone markers */}
      {pins.map((p) => (
        <group key={p.key} position={[p.pos.x, p.pos.y, p.pos.z]}>
          <mesh position={[0, 0.35, 0]}>
            <sphereGeometry args={[0.32, 14, 14]} />
            <meshStandardMaterial color={p.color} roughness={0.4} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

function Camera({
  resetId,
  span,
  height,
}: {
  resetId: number;
  span: number;
  height: number;
}) {
  const controls = useRef<Controls>(null);
  const { camera, size } = useThree();
  useEffect(() => {
    const aspectPad = Math.max(1, (0.98 * size.height) / Math.max(1, size.width));
    const factor = Math.max(1, Math.max(span / 22, height / 16)) * aspectPad;
    camera.position.set(-34 * factor, 26 * factor, 42 * factor);
    controls.current?.target.set(0, Math.max(6, height * 0.45), 0);
    controls.current?.update();
  }, [camera, resetId, size.width, size.height, span, height]);

  const maxDist = Math.max(140, span * 4.5, height * 4.5);
  return (
    <OrbitControls
      ref={controls}
      makeDefault
      enablePan
      minDistance={12}
      maxDistance={maxDist}
      maxPolarAngle={Math.PI * 0.488}
      enableDamping
      dampingFactor={0.12}
    />
  );
}

export default function SimulationCanvas(props: Props) {
  const { hazard, result, upload, paused, heat, wind, water, forces } = props;
  const parsed = useMemo(() => {
    if (!upload || !result) return null;
    try { return uploadedMeshGeometry(upload, result.wind.surfaces); }
    catch { return null; }
  }, [upload, result]);
  useEffect(() => () => parsed?.geometry.dispose(), [parsed]);
  // Three.js uses X, height, -Y. Fit the scene and overlays to the accepted file.
  const design = useMemo(() => parsed ? {
    ...props.design, depth: parsed.extents[0], height: parsed.extents[1],
    width: parsed.extents[2], stilt_height: 0,
  } : props.design, [parsed, props.design]);
  if (upload && result && !parsed) {
    return <p role="alert">3D preview unavailable for this file. Check its coordinates and format.</p>;
  }
  const angleDeg = result?.wind.angle_deg ?? hazard.angle;
  const span = Math.max(design.width, design.depth, 16);
  const totalH = design.stilt_height + design.height;
  const gridSize = Math.max(200, span * 6, totalH * 6);

  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ fov: 38, position: [-34, 26, 42], near: 0.2, far: Math.max(400, gridSize * 3) }}
      gl={{ antialias: true, toneMapping: T.NoToneMapping }}
      fallback={<p>Enable WebGL to use the 3D view.</p>}
    >
      <color attach="background" args={["#e8ecf1"]} />
      <fog attach="fog" args={["#e8ecf1", Math.max(75, span * 3, totalH * 3), Math.max(210, gridSize * 1.15)]} />

      <hemisphereLight intensity={1.35} color="#ffffff" groundColor="#cbd5e1" />
      <directionalLight
        position={[-32, 54, 28]}
        intensity={1.25}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-left={-span * 2}
        shadow-camera-right={span * 2}
        shadow-camera-top={span * 2}
        shadow-camera-bottom={-span * 2}
        shadow-bias={-0.0004}
      />
      <directionalLight position={[26, 20, -24]} intensity={0.35} color="#e2e8f0" />

      {/* Matte architectural site plinth receiving soft shadows */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.04, 0]} receiveShadow>
        <planeGeometry args={[gridSize * 1.4, gridSize * 1.4]} />
        <meshStandardMaterial color="#e2e7ee" roughness={0.95} metalness={0} />
      </mesh>
      <gridHelper
        args={[gridSize, Math.min(100, Math.round(gridSize / 2)), "#b6c2d1", "#cfd7e2"]}
        position={[0, -0.02, 0]}
      />

      {upload ? parsed && (
        <UploadedBuilding parsed={parsed} heat={heat} />
      ) : (
        <ParametricBuilding
          design={design}
          surfaces={result?.wind.surfaces ?? emptySurfaces}
          angleDeg={angleDeg}
          heat={heat}
        />
      )}

      {wind && !!result?.wind.vectors.length && hazard.speed > 0 && (
        <WindField
          rows={result.wind.vectors}
          design={design}
          angleDeg={angleDeg}
          speed={hazard.speed}
          paused={paused}
          extents={parsed?.extents}
        />
      )}

      {water && hazard.depth > 0 && (
        <SurgeSurface result={result} incidentDepth={hazard.depth} paused={paused} />
      )}

      {forces && <CompassAndZoneOverlays result={result} design={design} hazard={hazard} />}

      <Camera resetId={props.resetId} span={span} height={totalH} />
    </Canvas>
  );
}
