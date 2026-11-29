import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { QuadraticBezierCurve3, Vector3, type Mesh } from "three";

interface Props {
  from: [number, number, number];
  to: [number, number, number];
  color: string;
  duration?: number;
  onArrive: () => void;
}

const TRAIL = 8;

export function DataPacket({ from, to, color, duration = 1.1, onArrive }: Props) {
  const head = useRef<Mesh>(null);
  const trail = useRef<(Mesh | null)[]>([]);
  const progress = useRef(0);
  const arrived = useRef(false);
  const onArriveRef = useRef(onArrive);
  useEffect(() => {
    onArriveRef.current = onArrive;
  }, [onArrive]);

  const curve = useMemo(() => {
    const a = new Vector3(from[0], from[1] + 1, from[2]);
    const b = new Vector3(to[0], to[1] + 1, to[2]);
    const mid = a.clone().add(b).multiplyScalar(0.5).add(new Vector3(0, 2.2, 0));
    return new QuadraticBezierCurve3(a, mid, b);
  }, [from, to]);

  useFrame((_, delta) => {
    progress.current = Math.min(1, progress.current + delta / duration);
    const eased = progress.current * progress.current * (3 - 2 * progress.current);
    head.current?.position.copy(curve.getPoint(eased));
    trail.current.forEach((m, i) => {
      if (!m) return;
      const p = Math.max(0, eased - (i + 1) * 0.035);
      m.position.copy(curve.getPoint(p));
      const s = 1 - (i + 1) / (TRAIL + 1);
      m.scale.setScalar(s);
    });
    if (progress.current >= 1 && !arrived.current) {
      arrived.current = true;
      onArriveRef.current();
    }
  });

  return (
    <group>
      <mesh ref={head}>
        <sphereGeometry args={[0.22, 20, 20]} />
        <meshStandardMaterial color={color} emissive={color} emissiveIntensity={3} />
        <pointLight color={color} intensity={6} distance={5} />
      </mesh>
      {Array.from({ length: TRAIL }, (_, i) => (
        <mesh key={i} ref={(el) => void (trail.current[i] = el)}>
          <sphereGeometry args={[0.16, 12, 12]} />
          <meshBasicMaterial color={color} transparent opacity={0.5 - i * 0.05} />
        </mesh>
      ))}
    </group>
  );
}
