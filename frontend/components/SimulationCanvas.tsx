"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Edges, OrbitControls } from "@react-three/drei";
import { useEffect, useMemo, useRef } from "react";
import * as T from "three";
import type { OrbitControls as Controls } from "three-stdlib";
import { buildingGeometry } from "@/lib/building";
import { streamlines } from "@/lib/flow";
import { dimensions, type Design, type Hazard, type Result, type Surface, type Vector } from "@/lib/model";

const empty: Surface[] = [];
type Props = {
  design: Design; hazard: Hazard; result?: Result; paused: boolean; heat: boolean;
  wind: boolean; water: boolean; resetId: number;
};

function Facade({ design }: {design: Design}) {
  const lines = useMemo(() => {
    const { width, depth, height } = dimensions;
    const coords: number[] = [];
    const point = (side: number, t: number, u: number) => {
      const scale = 1-t*design.taper_ratio;
      const x = depth / 2, z = width / 2, c = design.corner_chamfer;
      const sign = side < 2 ? 1 : -1;
      const a = side % 2 ? u*(x-c) : sign*(x+0.015);
      const d = side % 2 ? sign*(z+0.015) : u*(z-c);
      return [a*scale, design.stilt_height + height*t, d*scale];
    };
    for (let side=0; side<4; side++) {
      for (let j=0; j<=4; j++) coords.push(...point(side,j/4,-1),...point(side,j/4,1));
      for (let i=-3; i<=3; i++) coords.push(...point(side,0,i/4),...point(side,1,i/4));
    }
    return new Float32Array(coords);
  }, [design]);
  return <lineSegments>
    <bufferGeometry><bufferAttribute attach="attributes-position" args={[lines,3]}/></bufferGeometry>
    <lineBasicMaterial color="#0b2444" transparent opacity={0.28}/>
  </lineSegments>;
}

function Building({ design, result, heat }: Props) {
  const surfaces = result?.wind.surfaces ?? empty;
  const shape = useMemo(() => buildingGeometry(design, surfaces), [design, surfaces]);
  useEffect(() => () => shape.dispose(), [shape]);
  return <group>
    <mesh geometry={shape}>
      <meshStandardMaterial key={String(heat)} vertexColors={heat} color={heat ? "#ffffff" : "#a6b9cc"}
        roughness={0.75} side={T.DoubleSide} />
      <Edges key={shape.uuid} threshold={12} color="#cdeeff" transparent opacity={0.44}/>
    </mesh>
    <Facade design={design}/>
    {design.stilt_height > 0 && [-4,4].flatMap(x => [-5,5].map(z =>
      <mesh key={x + "/" + z} position={[x,design.stilt_height/2,z]}>
        <boxGeometry args={[0.5,design.stilt_height,0.5]}/>
        <meshStandardMaterial color="#a4b4c7"/>
      </mesh>))}
  </group>;
}

function WindField({ rows, design, speed, paused }: {
  rows: Vector[]; design: Design; speed: number; paused: boolean;
}) {
  const lines = useMemo(() => streamlines(rows, design), [rows, design]);
  useEffect(() => () => lines.dispose(), [lines]);
  const uniforms = useMemo(() => ({ offset: { value: 0 } }), []);
  useFrame((_, dt) => { if (!paused) uniforms.offset.value += Math.min(dt,0.06)*speed/320; });
  return <lineSegments geometry={lines}>
    <shaderMaterial transparent depthWrite={false} blending={T.AdditiveBlending} uniforms={uniforms}
      vertexShader={`
        attribute float phase; varying float t; varying float fade;
        void main(){
          t = phase;
          fade = 1.0-smoothstep(19.0,33.0,abs(position.x));
          gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.);
        }`}
      fragmentShader={`
        uniform float offset; varying float t; varying float fade;
        void main(){
          float tail=fract(t-offset);
          float a=0.075+0.8*pow(tail,5.0)+0.28*step(0.97,tail);
          gl_FragColor=vec4(0.50,0.89,1.0,fade*a);
        }`}/>
  </lineSegments>;
}

function Water({ depth, paused }: {depth: number; paused: boolean}) {
  const uniforms = useMemo(() => ({ time: { value: 0 } }), []);
  useFrame((_,dt) => { if (!paused) uniforms.time.value += dt; });
  return <mesh position={[0,depth,0]} rotation={[-Math.PI/2,0,0]}>
    <planeGeometry args={[160,160,120,120]}/>
    <shaderMaterial transparent depthWrite={false} uniforms={uniforms}
      vertexShader={`
        uniform float time; varying vec2 p;
        void main(){
          p=position.xy;
          float h=.035*sin(p.x*1.4-time*1.7)+.025*sin(p.y*2.1+time);
          gl_Position=projectionMatrix*modelViewMatrix*vec4(p,h,1.);
        }`}
      fragmentShader={`
        varying vec2 p; uniform float time;
        void main(){
          float v=sin(p.x*2.1+sin(p.y*.8)-time)+.6*sin(p.x*4.3+p.y*1.3+time);
          float ripple=sin(p.y*1.42+p.x*6.1+v-time*2.)*.45;
          float crest=pow(max((v+ripple)/2.05,0.),3.);
          float fade=1.-smoothstep(12.,49.,length(p));
          gl_FragColor=vec4(vec3(.035,.35,.57)+vec3(.15,.39,.42)*crest,(.47+.19*crest)*fade);
        }`}/>
  </mesh>;
}

function Camera({ resetId }: {resetId: number}) {
  const controls = useRef<Controls>(null);
  const { camera, size } = useThree();
  useEffect(() => {
    const distance = Math.max(1, 0.98 * size.height / size.width);
    camera.position.set(-33 * distance, 29 * distance, 43 * distance);
    controls.current?.target.set(0,8,0);
    controls.current?.update();
  }, [camera, resetId, size.width, size.height]);
  return <OrbitControls ref={controls} makeDefault enablePan={false} minDistance={24}
    maxDistance={140} maxPolarAngle={Math.PI * 0.488} enableDamping dampingFactor={0.12}/>;
}

export default function SimulationCanvas(props: Props) {
  const { design, hazard, result, paused, wind, water } = props;
  return <Canvas dpr={[1,1.8]} camera={{fov: 39, position:[-33,29,43], near:0.2, far:260}}
    gl={{ antialias: true, toneMapping: T.NoToneMapping }}
    fallback={<p>Enable WebGL to use the 3D view.</p>}>
    <color attach="background" args={["#0e1b2b"]}/>
    <fog attach="fog" args={["#0e1b2b",43,104]}/>
    <hemisphereLight intensity={1.8} color="#ecf8ff" groundColor="#a6bfea"/>
    <directionalLight position={[-20,35,14]} intensity={1.65}/>
    <gridHelper args={[200,100,"#365774","#243e55"]} position={[0,-0.05,0]}/>
    <group rotation={[0, -hazard.angle*Math.PI/180, 0]}>
      <Building {...props}/>
      {wind && !!result?.wind.vectors.length && hazard.speed>0 &&
        <WindField rows={result.wind.vectors} design={design} speed={hazard.speed} paused={paused}/>}
      {water && hazard.depth>0 && <Water depth={hazard.depth} paused={paused}/>}
    </group>
    <Camera resetId={props.resetId}/>
  </Canvas>;
}
