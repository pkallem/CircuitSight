import { Circuit, formatValue, KIND_COLOR } from "./api";

/** Net-column schematic: each net is a vertical bus, each part a row between two buses. */
export default function Schematic({ circuit }: { circuit: Circuit }) {
  const parent = new Map<string, string>();
  const strip = (h: string) => { const m = h.match(/^(T\+|T-|B\+|B-|[a-j])(\d+)$/)!; return m[1].length === 2 ? m[1] : `${"abcde".includes(m[1]) ? "top" : "bot"}${m[2]}`; };
  const find = (x: string): string => { if (!parent.has(x)) parent.set(x, x); const p = parent.get(x)!; if (p === x) return x; const r = find(p); parent.set(x, r); return r; };
  circuit.components.forEach((c) => { const [a, b] = c.pins.map((h) => find(strip(h))); if (c.kind === "wire") parent.set(a, b); });
  const parts = circuit.components.filter((c) => c.kind !== "wire");
  const rows = parts.map((c) => ({ id: c.id, kind: c.kind, label: `${c.id}${c.kind === "resistor" || c.kind === "capacitor" ? " " + formatValue(c.kind, c.value) : ""}`, a: find(strip(c.pins[0])), b: find(strip(c.pins[1])) }));
  if (circuit.supply) rows.unshift({ id: "V", kind: "supply", label: `${circuit.supply.volts} V`, a: find(strip(circuit.supply.plus)), b: find(strip(circuit.supply.minus)) });
  const ground = circuit.supply ? find(strip(circuit.supply.minus)) : null;
  const nets = [...new Set(rows.flatMap((r) => [r.a, r.b]))].sort((x, y) => Number(x === ground) - Number(y === ground));
  const X = (n: string) => 70 + nets.indexOf(n) * 130;
  const height = 70 + rows.length * 56;
  return (
    <div className="scroll"><svg width={Math.max(360, nets.length * 130 + 40)} height={height} className="schematic">
      {nets.map((n, i) => <g key={n}>
        <line x1={X(n)} x2={X(n)} y1={28} y2={height - 16} />
        <text x={X(n)} y={18} textAnchor="middle">{n === ground ? "GND" : `N${i + 1}`}</text></g>)}
      {rows.map((r, i) => {
        const y = 55 + i * 56, ax = X(r.a), bx = X(r.b), same = ax === bx;
        // Symbols sit halfway between two neighbouring buses, never on top of one.
        const mid = same ? ax + 45 : Math.min(ax, bx) + 65, d = bx >= ax ? 1 : -1;
        return <g key={r.id} style={{ color: KIND_COLOR[r.kind] ?? "currentColor" }}>
          <path d={same ? `M${ax} ${y} H${mid - 16} M${mid + 16} ${y} q14 0 14 18 H${ax}` : `M${ax} ${y} H${mid - 16 * d} M${mid + 16 * d} ${y} H${bx}`} />
          <circle cx={ax} cy={y} r={3.5} /><circle cx={bx} cy={same ? y + 18 : y} r={3.5} />
          <g transform={`translate(${mid} ${y}) scale(${d} 1)`}>
            {r.kind === "resistor" && <path d="M-16 0 L-12 -7 L-6 7 L0 -7 L6 7 L12 -7 L16 0" />}
            {r.kind === "capacitor" && <path d="M-16 0 H-4 M-4 -10 V10 M4 -10 V10 M4 0 H16" />}
            {(r.kind === "led" || r.kind === "diode") && <path d="M-16 0 H-8 L-8 -9 L8 0 L-8 9 L-8 0 M8 -9 V9 M8 0 H16 M0 -10 l6 -7 M6 -8 l6 -7" />}
            {r.kind === "switch" && <path d="M-16 0 H-8 L10 -10 M8 0 H16" />}
            {r.kind === "supply" && <path d="M-16 0 H-4 M-4 -11 V11 M4 -6 V6 M4 0 H16" />}
          </g>
          <text x={mid} y={y - 14} textAnchor="middle">{r.label}{r.kind === "supply" ? " (+ on long plate)" : ""}</text>
        </g>;
      })}
    </svg></div>
  );
}
