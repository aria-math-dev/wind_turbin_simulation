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
      <lineBasicMaterial color="#0b2444" transparent opacity={0.28} />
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
      <mesh geometry={shape}>
        <meshStandardMaterial
          key={String(heat)}
          vertexColors={heat}
          color={heat ? "#ffffff" : "#a6b9cc"}
          roughness={0.72}
          side={T.DoubleSide}
        />
        <Edges key={shape.uuid} threshold={12} color="#cdeeff" transparent opacity={0.44} />
      </mesh>
      <Facade design={design} />
      {design.stilt_height > 0 &&
        cols.map(([x, z], idx) => (
          <mesh key={idx} position={[x, design.stilt_height / 2, z]}>
            {design.stilt_shape === "circular" ? (
              <cylinderGeometry args={[colW / 2, colW / 2, design.stilt_height, 16]} />
            ) : (
              <boxGeometry args={[colW, design.stilt_height, colW]} />
            )}
            <meshStandardMaterial color="#a4b4c7" roughness={0.65} />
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
    <mesh geometry={parsed.geometry}>
      <meshStandardMaterial
        key={String(heat)}
        vertexColors={heat}
        color={heat ? "#ffffff" : "#a6b9cc"}
        roughness={0.72}
        side={T.DoubleSide}
      />
      <Edges key={parsed.geometry.uuid} threshold={16} color="#cdeeff" transparent opacity={0.38} />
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
        blending={T.AdditiveBlending}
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
            float a = 0.09 + 0.78 * pow(tail, 5.0) + 0.30 * step(0.96, tail);
            gl_FragColor = vec4(0.42, 0.90, 1.0, fade * a);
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
    const deep = new T.Color("#064572");
    const mid = new T.Color("#0ea5e9");
    const crest = new T.Color("#7ef9e2");
    const col = new T.Color();

    for (let i = 0; i < nx; i++) {
      const lx = grid.x_m[i];
      for (let j = 0; j < ny; j++) {
        const ly = grid.y_m[j];
        const d = grid.depth_m[i]?.[j] ?? 0;
        // Rotate wind-aligned shallow-water grid into solver world (x, y), then Three Y-up (x, d, -y).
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
        // Omit dry solid-interior cells so the water wraps cleanly around the structure.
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

  const uniforms = useMemo(() => ({ time: { value: 0 }, incident: { value: incidentDepth } }), []);
  useEffect(() => {
    uniforms.incident.value = incidentDepth;
  }, [incidentDepth, uniforms]);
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
          opacity={0.78}
          roughness={0.22}
          metalness={0.18}
          side={T.DoubleSide}
        />
      </mesh>
      {/* Subtle outer sea plane extending past the shallow-water solver domain */}
      <mesh position={[0, Math.max(0.02, incidentDepth - 0.03), 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[280, 280, 64, 64]} />
        <shaderMaterial
          transparent
          depthWrite={false}
          uniforms={uniforms}
          vertexShader={`
            uniform float time;
            varying vec2 p;
            void main() {
              p = position.xy;
              float h = 0.03 * sin(p.x * 0.6 - time * 1.4) + 0.02 * sin(p.y * 0.9 + time);
              gl_Position = projectionMatrix * modelViewMatrix * vec4(p, h, 1.0);
            }
          `}
          fragmentShader={`
            varying vec2 p;
            uniform float time;
            void main() {
              float v = sin(p.x * 1.1 - time * 0.9) * 0.5 + sin(p.y * 1.4 + time * 0.7) * 0.5;
              float fade = 1.0 - smoothstep(28.0, 115.0, length(p));
              gl_FragColor = vec4(vec3(0.03, 0.30, 0.52) + vec3(0.06, 0.16, 0.22) * max(v, 0.0), 0.26 * fade);
            }
          `}
        />
      </mesh>
    </group>
  );
}

/** 3D force vector arrows and pulsing critical-zone beacons from real solver output. */
function ForceAndZoneOverlays({
  result,
  design,
  hazard,
  paused,
}: {
  result: Result;
  design: Design;
  hazard: Hazard;
  paused: boolean;
}) {
  const pulseRef = useRef<T.Group>(null);
  const scaleSpan = Math.max(design.width, design.depth, 16);
  const windAngle = ((result.wind.angle_deg ?? hazard.angle) * Math.PI) / 180;
  const surgeAngle = ((result.surge.angle_deg ?? hazard.angle) * Math.PI) / 180;

  const windDir = useMemo(
    () => new T.Vector3(Math.cos(windAngle), 0, -Math.sin(windAngle)).normalize(),
    [windAngle],
  );
  const surgeDir = useMemo(
    () => new T.Vector3(Math.cos(surgeAngle), 0, -Math.sin(surgeAngle)).normalize(),
    [surgeAngle],
  );

  const windOrigin = useMemo(
    () => windDir.clone().multiplyScalar(-(scaleSpan * 0.95 + 10)).setY(design.stilt_height + design.height * 0.6),
    [windDir, scaleSpan, design.stilt_height, design.height],
  );
  const surgeOrigin = useMemo(
    () => surgeDir.clone().multiplyScalar(-(scaleSpan * 0.9 + 8)).setY(Math.max(0.8, hazard.depth * 0.6)),
    [surgeDir, scaleSpan, hazard.depth],
  );

  const windArrowLen = Math.min(20, Math.max(5, (result.wind.base_shear_kn ?? 200) / 120));
  const surgeArrowLen = Math.min(20, Math.max(5, result.surge.base_shear_kn / 150));

  const beacons = useMemo(
    () =>
      (result.risk.critical_zones ?? emptyFailures)
        .filter((z) => Array.isArray(z.point_m) && z.point_m.length === 3)
        .slice(0, 6)
        .map((z) => ({
          key: z.zone,
          pos: solverToThree(z.point_m!),
          color: z.severity === "ultimate" ? "#ff4d63" : "#ffb755",
        })),
    [result.risk.critical_zones],
  );

  useFrame(({ clock }) => {
    if (!pulseRef.current || paused) return;
    const s = 1 + 0.25 * Math.sin(clock.elapsedTime * 4.5);
    pulseRef.current.children.forEach((child) => {
      child.scale.setScalar(s);
    });
  });

  return (
    <group>
      {hazard.speed > 0 && (
        <arrowHelper args={[windDir, windOrigin, windArrowLen, "#56e1c1", 2.1, 1.3]} />
      )}
      {hazard.depth > 0 && result.surge.base_shear_kn > 0 && (
        <arrowHelper args={[surgeDir, surgeOrigin, surgeArrowLen, "#38bdf8", 2.0, 1.3]} />
      )}
      <group ref={pulseRef}>
        {beacons.map((b) => (
          <mesh key={b.key} position={[b.pos.x, b.pos.y + 0.35, b.pos.z]}>
            <sphereGeometry args={[0.55, 16, 16]} />
            <meshBasicMaterial color={b.color} transparent opacity={0.92} />
          </mesh>
        ))}
      </group>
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
    camera.position.set(-34 * factor, 28 * factor, 44 * factor);
    controls.current?.target.set(0, Math.max(6, height * 0.48), 0);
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
      dpr={[1, 1.8]}
      camera={{ fov: 39, position: [-34, 28, 44], near: 0.2, far: Math.max(400, gridSize * 3) }}
      gl={{ antialias: true, toneMapping: T.NoToneMapping }}
      fallback={<p>Enable WebGL to use the 3D view.</p>}
    >
      <color attach="background" args={["#0d1928"]} />
      <fog attach="fog" args={["#0d1928", Math.max(65, span * 2.5, totalH * 2.5), Math.max(180, gridSize * 1.1)]} />
      <hemisphereLight intensity={1.75} color="#ecf8ff" groundColor="#8daed8" />
      <directionalLight position={[-25, 42, 22]} intensity={1.55} />
      <directionalLight position={[28, 22, -18]} intensity={0.45} color="#7dd3fc" />
      <gridHelper args={[gridSize, Math.min(120, Math.round(gridSize / 2)), "#365774", "#20384e"]} position={[0, -0.04, 0]} />

      {/* Building stays anchored in world frame; 360-deg wind, streamlines, and surge rotate around it! */}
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

      {forces && result && (
        <ForceAndZoneOverlays result={result} design={design} hazard={hazard} paused={paused} />
      )}

      <Camera resetId={props.resetId} span={span} height={totalH} />
    </Canvas>
  );
}
