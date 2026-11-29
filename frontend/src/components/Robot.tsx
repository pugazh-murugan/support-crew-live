import { Html, RoundedBox } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import type { Group, Mesh, MeshStandardMaterial } from "three";
import type { RobotStatus } from "../types";

interface Props {
  name: string;
  color: string;
  status: RobotStatus;
  message: string;
  position: [number, number, number];
}

const STATUS_GLOW: Record<RobotStatus, string | null> = {
  idle: null,
  working: null, // uses the agent colour
  done: "#3ddc84",
  error: "#ff4d4f",
};

export function Robot({ name, color, status, message, position }: Props) {
  const root = useRef<Group>(null);
  const antenna = useRef<Mesh>(null);
  const leftArm = useRef<Group>(null);
  const rightArm = useRef<Group>(null);
  const bodyMat = useRef<MeshStandardMaterial>(null);
  const eyeMat = useRef<MeshStandardMaterial>(null);

  const glow = STATUS_GLOW[status] ?? color;

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    const working = status === "working";
    if (root.current) {
      const amp = working ? 0.07 : 0.04;
      root.current.position.y = position[1] + Math.sin(t * (working ? 4 : 1.6)) * amp;
      root.current.rotation.y = status === "error" ? Math.sin(t * 25) * 0.05 : Math.sin(t * 0.6) * 0.12;
    }
    if (antenna.current) antenna.current.rotation.y = working ? t * 6 : t * 0.5;
    // typing arms
    if (leftArm.current && rightArm.current) {
      leftArm.current.rotation.x = working ? -0.9 + Math.sin(t * 14) * 0.45 : -0.1;
      rightArm.current.rotation.x = working ? -0.9 + Math.sin(t * 14 + Math.PI) * 0.45 : -0.1;
    }
    if (bodyMat.current) {
      const pulse = working ? 0.35 + (Math.sin(t * 6) + 1) * 0.25 : status === "idle" ? 0.05 : 0.45;
      bodyMat.current.emissiveIntensity = pulse;
    }
    if (eyeMat.current) eyeMat.current.emissiveIntensity = status === "idle" ? 0.9 : 2.2;
  });

  return (
    <group position={[position[0], 0, position[2]]}>
      <group ref={root} position={[0, position[1], 0]}>
        {/* body */}
        <RoundedBox args={[1.5, 1.7, 1]} radius={0.22} smoothness={4} position={[0, 0.85, 0]}>
          <meshStandardMaterial ref={bodyMat} color={color} emissive={glow} roughness={0.35} metalness={0.4} />
        </RoundedBox>
        {/* chest panel */}
        <mesh position={[0, 0.85, 0.51]}>
          <planeGeometry args={[0.8, 0.5]} />
          <meshStandardMaterial color="#0b1220" emissive={glow} emissiveIntensity={status === "idle" ? 0.1 : 0.6} />
        </mesh>
        {/* head */}
        <mesh position={[0, 2.05, 0]}>
          <sphereGeometry args={[0.6, 32, 32]} />
          <meshStandardMaterial color="#e8eef9" roughness={0.3} metalness={0.2} />
        </mesh>
        {/* eyes */}
        {[-0.22, 0.22].map((x) => (
          <mesh key={x} position={[x, 2.1, 0.5]}>
            <sphereGeometry args={[0.1, 16, 16]} />
            <meshStandardMaterial ref={x < 0 ? eyeMat : undefined} color="#000" emissive={glow} emissiveIntensity={1} />
          </mesh>
        ))}
        {/* antenna */}
        <mesh position={[0, 2.8, 0]}>
          <cylinderGeometry args={[0.03, 0.03, 0.45]} />
          <meshStandardMaterial color="#9aa7bd" />
        </mesh>
        <mesh ref={antenna} position={[0, 3.1, 0]}>
          <boxGeometry args={[0.2, 0.2, 0.2]} />
          <meshStandardMaterial color={glow} emissive={glow} emissiveIntensity={status === "idle" ? 0.3 : 2} />
        </mesh>
        {/* arms */}
        <group ref={leftArm} position={[-0.95, 1.4, 0]}>
          <mesh position={[0, -0.45, 0]}>
            <capsuleGeometry args={[0.13, 0.7, 6, 12]} />
            <meshStandardMaterial color="#c8d3e6" metalness={0.3} roughness={0.4} />
          </mesh>
        </group>
        <group ref={rightArm} position={[0.95, 1.4, 0]}>
          <mesh position={[0, -0.45, 0]}>
            <capsuleGeometry args={[0.13, 0.7, 6, 12]} />
            <meshStandardMaterial color="#c8d3e6" metalness={0.3} roughness={0.4} />
          </mesh>
        </group>
        {/* name label */}
        <Html position={[0, -0.25, 0]} center distanceFactor={9} style={{ pointerEvents: "none" }}>
          <div className={`robot-label ${status}`} style={{ borderColor: color }}>
            {name}
            {status === "done" && <span aria-label="done"> ✓</span>}
          </div>
        </Html>
        {/* speech bubble */}
        {message && status !== "idle" && (
          <Html position={[0, 3.7, 0]} center distanceFactor={9} style={{ pointerEvents: "none" }}>
            <div className={`bubble ${status}`} role="status">
              {message}
            </div>
          </Html>
        )}
      </group>
    </group>
  );
}
