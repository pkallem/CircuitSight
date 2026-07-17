/** How each part looks on the mat, and where its pins are (relative to the part's centre). */
export interface Pin { name: string; x: number; y: number; side: -1 | 1 }
export interface PartData { id: string; type: string; name?: string; value?: string }

export interface Library {
  boards: Record<string, { name: string; left: string[]; right: string[]; logic: number }>;
  parts: Record<string, { name: string; pins: string[]; category: string }>;
}
let library: Library = { boards: {}, parts: {} };
export const setLibrary = (l: Library) => { library = l; };
export const getLibrary = () => library;
const TWO: Record<string, [string, string]> = {
  resistor: ["1", "2"], photoresistor: ["1", "2"], ceramic_capacitor: ["1", "2"], electrolytic_capacitor: ["+", "-"],
  led: ["A", "K"], diode: ["A", "K"], photodiode: ["A", "K"], pushbutton: ["1", "2"], piezo: ["+", "-"],
};
export const isBoard = (t: string) => t in library.boards;

export function layout(p: PartData, used: string[], facing: -1 | 1): { w: number; h: number; pins: Pin[] } {
  const board = library.boards[p.type];
  if (board) {
    // Pins the headers do not show (such as the Mega's double row) are added when something uses them.
    const extra = used.filter((u) => !board.left.includes(u) && !board.right.includes(u));
    const left = board.left, right = [...board.right, ...extra];
    const rows = Math.max(left.length, right.length), h = rows * 19 + 44, w = 200;
    const place = (names: string[], side: -1 | 1) => names.map((name, i) => ({ name, side, x: side * w / 2, y: -h / 2 + 34 + i * 19 }));
    return { w, h, pins: [...place(left, -1), ...place(right, 1)] };
  }
  if (TWO[p.type]) return { w: 96, h: 40, pins: TWO[p.type].map((name, i) => ({ name, side: (i ? 1 : -1) as -1 | 1, x: i ? 48 : -48, y: 0 })) };
  const known = library.parts[p.type]?.pins ?? [];
  const names = [...known, ...used.filter((u) => !known.includes(u))];
  const list = names.length ? names : ["1", "2"];
  const h = list.length * 20 + 34, w = 150;
  return { w, h, pins: list.map((name, i) => ({ name, side: facing, x: facing * w / 2, y: -h / 2 + 34 + i * 20 })) };
}

const BAND = ["#111", "#7a4a1f", "#d23b2e", "#e8802a", "#e8c42a", "#2e8b4a", "#2b62c4", "#7d4bb0", "#8d8d8d", "#f4f4f4"];
export function ohms(text?: string): number | null {
  const m = (text ?? "").replace(/ohms?|Ω/gi, "").replace(/^(\d+),(\d{1,2})(?=\s*[kKM])/, "$1.$2").trim().match(/^(\d+(?:\.\d+)?)\s*([kKM])?(\d+)?/);
  if (!m) return null;
  const n = m[3] && m[2] ? Number(`${m[1]}.${m[3]}`) : Number(m[1]);
  return n * (m[2] ? (m[2] === "M" ? 1e6 : 1e3) : 1);
}
function bands(value?: string): string[] {
  const r = ohms(value);
  if (!r || r < 10) return [];
  const exp = Math.floor(Math.log10(r)) - 1, digits = Math.round(r / 10 ** exp);
  return [BAND[Math.floor(digits / 10) % 10], BAND[digits % 10], BAND[exp] ?? "#c9a227", "#c9a227"];
}
export const ledColor = (p: PartData) => {
  const words = `${p.value} ${p.name}`.toLowerCase();
  const found = Object.entries({ green: "#3ddc6a", yellow: "#ffd23f", blue: "#4aa8ff", white: "#f5f7ff", red: "#ff4d3d" }).find(([k]) => words.includes(k));
  return found ? found[1] : "#ff4d3d";
};

export function Body({ part, w, h, glow }: { part: PartData; w: number; h: number; glow: number }) {
  const lead = (x1: number, x2: number) => <line x1={x1} x2={x2} y1={0} y2={0} stroke="#cfd3d6" strokeWidth={3} />;
  if (part.type === "resistor") return <>
    {lead(-48, -26)}{lead(26, 48)}
    <rect x={-27} y={-11} width={54} height={22} rx={9} fill="#d8b98a" stroke="#8d6b3f" />
    {bands(part.value).map((c, i) => <rect key={i} x={[-18, -8, 2, 15][i]} y={-11} width={5} height={22} fill={c} />)}
  </>;
  if (part.type === "led") {
    const c = ledColor(part);
    return <>
      {lead(-48, -13)}{lead(13, 48)}
      {glow > 0 && <circle r={14 + 22 * glow} fill={c} opacity={0.18 + 0.3 * glow} className="glow" />}
      <circle r={14} fill={c} opacity={glow > 0 ? 1 : 0.75} stroke="#00000055" strokeWidth={2} />
      <circle cx={-4} cy={-5} r={4} fill="#fff" opacity={0.55} /><line x1={11} x2={11} y1={-9} y2={9} stroke="#00000077" strokeWidth={3} />
    </>;
  }
  if (part.type === "ceramic_capacitor") return <>{lead(-48, -12)}{lead(12, 48)}<ellipse rx={15} ry={16} fill="#d9822b" stroke="#8a4e12" /></>;
  if (part.type === "electrolytic_capacitor") return <>{lead(-48, -18)}{lead(18, 48)}<rect x={-19} y={-15} width={38} height={30} rx={6} fill="#24406e" /><rect x={8} y={-15} width={6} height={30} fill="#c9d3e6" /></>;
  if (part.type === "diode" || part.type === "photodiode") return <>{lead(-48, -20)}{lead(20, 48)}<rect x={-21} y={-9} width={42} height={18} rx={4} fill="#2b2b2b" /><rect x={9} y={-9} width={5} height={18} fill="#d6d6d6" /></>;
  if (part.type === "pushbutton") return <>{lead(-48, -18)}{lead(18, 48)}<rect x={-18} y={-18} width={36} height={36} rx={5} fill="#c7c9cc" stroke="#777" /><circle r={10} fill="#26221d" /></>;
  if (part.type === "piezo") return <>{lead(-48, -20)}{lead(20, 48)}<circle r={21} fill="#c9a44c" /><circle r={13} fill="#ece9df" /></>;
  if (part.type === "photoresistor") return <>{lead(-48, -16)}{lead(16, 48)}<circle r={16} fill="#e9e2c8" stroke="#9b7d2f" /><path d="M-9 -6 H7 V0 H-9 V6 H9" fill="none" stroke="#b5452e" strokeWidth={2.5} /></>;
  const fill = isBoard(part.type) ? (part.type.startsWith("raspberry") || part.type.startsWith("xiao") ? "#1f6b46" : part.type.startsWith("arduino") ? "#0f6f7c" : "#23282f") : part.type === "battery" ? "#2b2b2b" : part.type === "servo" ? "#2b5ea8" : part.type === "i2c_module" ? "#6a3f91" : part.type === "other" ? "#3b3f45" : "#1f4f9a";
  return <>
    <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={isBoard(part.type) ? 14 : 8} fill={fill} stroke="#00000066" strokeWidth={2} />
    {isBoard(part.type) && <>
      <rect x={-34} y={-h / 2 - 9} width={68} height={30} rx={3} fill="#c3c7ca" stroke="#777" />
      <rect x={-21} y={h / 2 - 150} width={42} height={104} rx={3} fill="#1b1d20" />
      <text x={0} y={-h / 2 + 62} textAnchor="middle" fill="#e8f6f7" fontSize={14} fontWeight={700} letterSpacing={2}>{(library.boards[part.type]?.name ?? "").replace(/\s*\(.*$/, "").replace(/^(Arduino|Raspberry Pi) /, "").replace(/[- ]DevKit.*/, "").toUpperCase().slice(0, 12)}</text>
    </>}
    {part.type === "hc_sr04_ultrasonic" && [-24, 24].map((y) => <g key={y} transform={`translate(0 ${y * 0.9})`}><circle r={19} fill="#c9ccd0" /><circle r={12} fill="#3c4046" /></g>)}
    {!isBoard(part.type) && [-1, 1].map((s) => <circle key={s} cx={s * (w / 2 - 9)} cy={h / 2 - 9} r={3.5} fill="#e7e2d4" opacity={0.7} />)}
  </>;
}
