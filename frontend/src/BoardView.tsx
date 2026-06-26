import { useEffect, useState } from "react";
import { api, Circuit, KIND_COLOR, leadHole, Point, Probe } from "./api";

export interface BoardSpec { rows: Record<string, number>; rail_columns: number[]; columns: number }
export function useBoard() {
  const [spec, setSpec] = useState<BoardSpec | null>(null);
  useEffect(() => { api<BoardSpec>("/board").then(setSpec).catch(() => setSpec(null)); }, []);
  return spec;
}

const S = 14;
export function holeXY(spec: BoardSpec, hole: string): [number, number] {
  const m = hole.match(/^(T\+|T-|B\+|B-|[a-j])(\d+)$/)!;
  return [Number(m[2]) * S, (spec.rows[m[1]] + 1.5) * S];
}

function markerXY(spec: BoardSpec, circuit: Circuit, p: Point): [number, number] | null {
  if (p[0] === "lead") { const h = leadHole(circuit, p[1], p[2]); return h ? holeXY(spec, h) : null; }
  const s = p[1];
  if (s in spec.rows) return [S * 1.2, (spec.rows[s] + 1.5) * S];
  const col = Number(s.slice(3));
  return [col * S, (spec.rows[s.startsWith("top") ? "c" : "h"] + 1.5) * S];
}

export default function BoardView({ spec, circuit, probe, selected, onSelect, onHole }: {
  spec: BoardSpec; circuit: Circuit; probe?: Probe | null; selected?: string | null;
  onSelect?: (id: string) => void; onHole?: (hole: string) => void;
}) {
  const holes: string[] = [];
  Object.keys(spec.rows).forEach((row) => {
    const cols = row.length === 2 ? spec.rail_columns : Array.from({ length: spec.columns }, (_, i) => i + 1);
    cols.forEach((c) => holes.push(`${row}${c}`));
  });
  return (
    <div className="scroll">
      <svg viewBox={`0 0 ${64 * S} ${20 * S}`} className="board" style={{ minWidth: 820 }}>
        <rect width={64 * S} height={20 * S} rx={8} fill="#f3f1ea" />
        {[0, 16].map((y) => <g key={y}>
          <line x1={S} x2={63 * S} y1={(y + 0.85) * S} y2={(y + 0.85) * S} stroke="#d33" />
          <line x1={S} x2={63 * S} y1={(y + 3.15) * S} y2={(y + 3.15) * S} stroke="#36c" />
        </g>)}
        {holes.map((h) => { const [x, y] = holeXY(spec, h); return (
          <rect key={h} x={x - 2.5} y={y - 2.5} width={5} height={5} fill="#777" className={onHole ? "hole" : ""} onClick={() => onHole?.(h)}>
            <title>{h}</title></rect>); })}
        {[1, 10, 20, 30, 40, 50, 60].map((c) => <text key={c} x={c * S} y={10 * S} fontSize={8} textAnchor="middle" fill="#999">{c}</text>)}
        {circuit.components.map((c) => {
          const [ax, ay] = holeXY(spec, c.pins[0]), [bx, by] = holeXY(spec, c.pins[1]);
          const mx = (ax + bx) / 2, my = (ay + by) / 2;
          const color = c.kind === "wire" ? (c.attrs.color ?? KIND_COLOR.wire) : KIND_COLOR[c.kind];
          return (
            <g key={c.id} onClick={() => onSelect?.(c.id)} className="part">
              <path d={c.kind === "wire" ? `M${ax} ${ay} Q${mx} ${my - 2 * S} ${bx} ${by}` : `M${ax} ${ay} L${bx} ${by}`}
                stroke={color} strokeWidth={selected === c.id ? 6 : 3} fill="none" />
              <circle cx={ax} cy={ay} r={4} fill={color} /><circle cx={bx} cy={by} r={4} fill={color} />
              {c.kind !== "wire" && <text x={mx} y={my - 6} fontSize={11} textAnchor="middle" className="label">{c.id}{c.kind === "led" ? " ▸" : ""}</text>}
            </g>);
        })}
        {circuit.supply && ([["+", circuit.supply.plus], ["−", circuit.supply.minus]] as const).map(([sign, hole]) => {
          const [x, y] = holeXY(spec, hole);
          return <g key={sign}><circle cx={x} cy={y} r={7} fill={sign === "+" ? "#d33" : "#222"} /><text x={x} y={y + 4} fontSize={12} textAnchor="middle" fill="#fff">{sign}</text></g>;
        })}
        {probe && ([["A", probe.a], ["B", probe.b]] as const).map(([name, p]) => {
          const xy = markerXY(spec, circuit, p);
          return xy && <g key={name} className="probe"><circle cx={xy[0]} cy={xy[1]} r={10} /><text x={xy[0]} y={xy[1] + 4} textAnchor="middle" fontSize={11}>{name}</text></g>;
        })}
      </svg>
    </div>
  );
}
