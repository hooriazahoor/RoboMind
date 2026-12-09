import type { ReactElement } from "react";
import type { Cell, Snapshot, World } from "../api";
import { ACTION_COLOR } from "../api";

const S = 30; // px per 1 m cell

const ZONE_FILL: Record<string, string> = {
  Corridor: "#eef1f5", Aisle: "#f6f3ea", ChargingZone: "#e3f1ef", Intersection: "#e6e9f7",
  PedestrianWalkway: "#fbeee6", HandoverStation: "#efe8f6",
};

interface Props {
  world: World;
  snapshot: Snapshot | null;
  wet: Cell[];
  blocked: Cell[];
  action?: string;
  speed?: number;
}

export function WarehouseMap({ world, snapshot, wet, blocked, action, speed }: Props) {
  const symbolZone = new Map(world.zones.map((z) => [z.symbol, z]));
  const cells: ReactElement[] = [];
  world.grid.forEach((row, y) =>
    [...row].forEach((ch, x) => {
      const z = symbolZone.get(ch);
      const fill = ch === "#" ? "#3a4150" : ch === "S" ? "#9aa3b2" : ZONE_FILL[z?.kind ?? ""] ?? "#fff";
      cells.push(<rect key={`${x},${y}`} x={x * S} y={y * S} width={S} height={S} fill={fill}
        stroke={ch === "#" || ch === "S" ? "none" : "#d9dde4"} strokeWidth={0.5} />);
    }),
  );
  const c = (p: number) => p * S + S / 2;
  const robot = snapshot?.robot.xy;
  const route = snapshot?.route ?? [];
  const color = action ? ACTION_COLOR[action] ?? "#333" : "#333";

  return (
    <svg viewBox={`0 0 ${world.width * S} ${world.height * S}`} className="map" role="img"
      aria-label="Warehouse map with robot, people, forklifts and hazards">
      <defs>
        <pattern id="wet" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="6" height="6" fill="#cfe6fb" /><line x1="0" y1="0" x2="0" y2="6" stroke="#5aa2e0" strokeWidth="2" />
        </pattern>
      </defs>
      {cells}
      {world.zones.map((z) => (
        <text key={z.id} x={c(z.anchor[0])} y={c(z.anchor[1]) + 4} className="zone-label">{z.id}</text>
      ))}
      {wet.map(([x, y]) => <rect key={`w${x},${y}`} x={x * S} y={y * S} width={S} height={S} fill="url(#wet)" opacity={0.85} />)}
      {blocked.map(([x, y]) => (
        <g key={`b${x},${y}`}>
          <rect x={x * S + 2} y={y * S + 2} width={S - 4} height={S - 4} fill="#f6d5d3" stroke="#c8312b" />
          <path d={`M${x * S + 6} ${y * S + 6} L${x * S + S - 6} ${y * S + S - 6} M${x * S + S - 6} ${y * S + 6} L${x * S + 6} ${y * S + S - 6}`} stroke="#c8312b" strokeWidth={2} />
        </g>
      ))}
      {/* charger */}
      <g transform={`translate(${c(world.charger.cell[0])},${c(world.charger.cell[1])})`}>
        <rect x={-10} y={-10} width={20} height={20} rx={3} fill="#0f8a8a" />
        <path d="M2 -7 L-4 1 L0 1 L-2 7 L4 -1 L0 -1 Z" fill="#fff" />
      </g>
      {/* items */}
      {snapshot && Object.entries(snapshot.items).map(([id, cell]) =>
        snapshot.robot.holding === id ? null : (
          <g key={id}>
            <rect x={cell[0] * S + 8} y={cell[1] * S + 8} width={S - 16} height={S - 16} fill="#a26a2a" rx={2} />
            <title>{id}</title>
          </g>
        ))}
      {/* hand-over worker */}
      {Object.entries(world.workers).map(([id, w]) => (
        <g key={id}><circle cx={c(w.cell[0])} cy={c(w.cell[1])} r={7} fill="#7a6cae" /><title>{id} (hand-over recipient)</title></g>
      ))}
      {/* route ahead */}
      {robot && route.length > 0 && (
        <polyline points={[[robot[0], robot[1]], ...route].map(([x, y]) => `${c(x)},${c(y)}`).join(" ")}
          fill="none" stroke={color} strokeWidth={3} strokeDasharray="2 5" strokeLinecap="round" opacity={0.8} />
      )}
      {/* actors */}
      {snapshot?.actors.map((a) => a.type === "Person" ? (
        <g key={a.id}>
          <circle cx={c(a.xy[0])} cy={c(a.xy[1])} r={9} fill="#e8772e" stroke="#fff" strokeWidth={2} />
          <text x={c(a.xy[0])} y={c(a.xy[1]) + 3.5} className="actor-label">P</text>
          <title>Person {a.id} (ground truth position)</title>
        </g>
      ) : (
        <g key={a.id}>
          <rect x={a.xy[0] * S + 3} y={a.xy[1] * S + 5} width={S - 6} height={S - 10} rx={3} fill="#e2b714" stroke="#5b4a00" />
          <text x={c(a.xy[0])} y={c(a.xy[1]) + 3.5} className="actor-label dark">F</text>
          <title>Forklift {a.id} (ground truth position)</title>
        </g>
      ))}
      {/* robot */}
      {robot && (
        <g transform={`translate(${c(robot[0])},${c(robot[1])})`}>
          <circle r={12} fill={color} stroke="#fff" strokeWidth={3} />
          <text y={4} className="actor-label">R</text>
          {speed !== undefined && (
            <text y={-17} className="robot-speed" fill={color}>{speed.toFixed(2)} m/s</text>
          )}
          <title>amr1 — battery {snapshot?.robot.battery_pct}% payload {snapshot?.robot.payload_kg} kg</title>
        </g>
      )}
    </svg>
  );
}

export function MapLegend() {
  return (
    <ul className="legend">
      <li><span className="sw" style={{ background: "#e8772e", borderRadius: 8 }} />person</li>
      <li><span className="sw" style={{ background: "#e2b714" }} />forklift</li>
      <li><span className="sw" style={{ background: "url(#wet) #cfe6fb", borderColor: "#5aa2e0" }} />wet floor</li>
      <li><span className="sw" style={{ background: "#f6d5d3", borderColor: "#c8312b" }} />blocked</li>
      <li><span className="sw" style={{ background: "#0f8a8a" }} />charger</li>
      <li><span className="sw" style={{ background: "#a26a2a" }} />item</li>
      <li><span className="sw" style={{ background: "#9aa3b2" }} />shelving</li>
      <li><span className="dash" />route ahead</li>
    </ul>
  );
}
