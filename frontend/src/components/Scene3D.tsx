import { Grid, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useRunStore } from "../store/runStore";
import { AGENTS, AGENT_META, type AgentName } from "../types";
import { DataPacket } from "./DataPacket";
import { Robot } from "./Robot";

const POSITIONS: Record<AgentName, [number, number, number]> = {
  assistant: [-4.2, 0, 0],
  search: [0, 0, 0],
  entry: [4.2, 0, 0],
};

export function Scene3D() {
  const robots = useRunStore((s) => s.robots);
  const packets = useRunStore((s) => s.packets);
  const packetArrived = useRunStore((s) => s.packetArrived);

  return (
    <div className="scene" aria-label="3D view of the three support agents handing work to each other">
      <Canvas dpr={[1, 1.5]} camera={{ position: [0, 3.2, 11], fov: 45 }} gl={{ antialias: true }}>
        <color attach="background" args={["#0a0f1a"]} />
        <fog attach="fog" args={["#0a0f1a", 14, 30]} />
        <ambientLight intensity={0.55} />
        <directionalLight position={[5, 8, 6]} intensity={1.1} />
        <hemisphereLight args={["#8fb4ff", "#1a1f33", 0.4]} />

        <Grid
          position={[0, -0.01, 0]}
          args={[40, 40]}
          cellColor="#1f2a44"
          sectionColor="#2f4172"
          fadeDistance={26}
          cellSize={1}
          sectionSize={4}
          infiniteGrid
        />

        {AGENTS.map((a) => (
          <Robot
            key={a}
            name={AGENT_META[a].label}
            color={AGENT_META[a].color}
            status={robots[a].status}
            message={robots[a].message}
            position={POSITIONS[a]}
          />
        ))}

        {packets.map((p) => (
          <DataPacket
            key={p.id}
            from={POSITIONS[p.from]}
            to={POSITIONS[p.to]}
            color={AGENT_META[p.from].color}
            onArrive={() => packetArrived(p.id)}
          />
        ))}

        <OrbitControls
          enablePan={false}
          minDistance={7}
          maxDistance={16}
          minPolarAngle={0.9}
          maxPolarAngle={1.5}
          minAzimuthAngle={-0.8}
          maxAzimuthAngle={0.8}
          target={[0, 1.4, 0]}
        />
      </Canvas>
    </div>
  );
}
